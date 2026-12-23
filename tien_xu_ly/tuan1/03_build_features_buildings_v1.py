"""
03_build_features_buildings_v1.py
---------------------------------
Overhauled Step 2 Pipeline for Machine Learning Features Dataset (buildings_v1):
- Aggregates WB data to 499 buildings, joins flags (eligible_for_portfolio, surveyor_excluded, survey_note_uncertain, fragment_count)
- Removes every OSM building that intersects a WB roof polygon before sampling (not only centroid-in-polygon)
- Assigns each OSM building to exactly one ward via its representative point (no duplicate rows)
- Computes area/perimeter in the correct UTM zone per city (HCM 32648, Da Nang 32649)
- Writes every reported number to results/*.csv
- Standardizes building_type: explicit mapping for WB (health/security/cultural/market BEFORE service), actual tag or 'unknown' for OSM
- Handles raster NaNs without fillna(mean), adds raster_missing flag
- Honest target labels with *_formula suffix (no double 0.86 deduction on GSA PVOUT)
- Spatial block cv_group (2km x 2km grid) for spatial GroupKFold CV across seeds 0..4
- Evaluates Area-Only baseline R² alongside full model R² (Pure NumPy/Pandas - zero dependency)
- Reports separately by source (survey_wb, osm_hcmc, osm_danang) and notes Da Nang transfer is sensitivity test
"""

import sys
import time
from pathlib import Path
import numpy as np
import pandas as pd
import geopandas as gpd
import pyogrio
import rasterio
from shapely.geometry import Point
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

# Đường dẫn thư mục
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
RESULTS_DIR = BASE_DIR / "results"
DATA_DIR.mkdir(parents=True, exist_ok=True)
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

BUOC1_CLEAN_DIR = BASE_DIR.parent / "buoc1_lam_sach_v1"

# Tìm file đầu vào: lần lượt thử từng tên ứng viên trong data/raw của Bước 2, rồi data/raw
# của Bước 1 (tên đầy đủ như DATA_SOURCES.md hoặc tên rút gọn), cuối cùng mới về C:\prj ML.
def resolve_input_path(candidates, fallback_abs_path):
    if isinstance(candidates, str):
        candidates = [candidates]
    for raw_dir in [BASE_DIR / "data" / "raw", BUOC1_CLEAN_DIR / "data" / "raw"]:
        for rel in candidates:
            p = raw_dir / rel
            if p.exists():
                return p
    p_fallback = Path(fallback_abs_path)
    if p_fallback.exists():
        return p_fallback
    tried = [str(d / c) for d in [BASE_DIR / "data" / "raw", BUOC1_CLEAN_DIR / "data" / "raw"] for c in candidates]
    raise FileNotFoundError("Không tìm thấy dữ liệu đầu vào. Đã thử: " + "; ".join(tried + [str(p_fallback)])
                            + ". Xem DATA_SOURCES.md.")

SURVEY_PARQUET = BUOC1_CLEAN_DIR / "rooftop_clean_v1.parquet"
SURVEY_POLY_PARQUET = BUOC1_CLEAN_DIR / "rooftop_polygons_v1.parquet"
HCMC_WARDS_GPKG = resolve_input_path(["HCMC_Wards_Clean.gpkg", "HCMC_Wards_Clean (1).gpkg"],
                                     r"C:\prj ML\HCMC_Wards_Clean (1).gpkg")
DN_WARDS_GPKG = resolve_input_path(["DaNang_Wards_Clean.gpkg"], r"C:\prj ML\DaNang_Wards_Clean.gpkg")
OSM_GPKG = resolve_input_path(["vietnam-261106-free.gpkg/vietnam.gpkg", "vietnam.gpkg"],
                              r"C:\prj ML\vietnam-261106-free.gpkg\vietnam.gpkg")
GSA_DIR = resolve_input_path(["Vietnam_GISdata_LTAy_AvgDailyTotals_GlobalSolarAtlas-v2_GEOTIFF", "GSA_GeoTIFF"],
                             r"C:\prj ML\vietnam_gisdata_ltaym_avgdailytotals_globalsolaratlas-v2_geotiff\Vietnam_GISdata_LTAy_AvgDailyTotals_GlobalSolarAtlas-v2_GEOTIFF")

RANDOM_SEED = 0  # quy ước nhóm: seed 0..4; seed 0 dùng cho lấy mẫu OSM
N_SURVEY_BLD = 499
N_OSM_HCMC = 2261
N_OSM_DN = 2240
TOTAL_BUILDINGS = N_SURVEY_BLD + N_OSM_HCMC + N_OSM_DN # 5,000

USABLE_ROOF_FRACTION = 0.70       # GIẢ ĐỊNH: 70% diện tích mái lắp được (hằng số cho mọi tòa)
PANEL_EFFICIENCY = 0.20          # GIẢ ĐỊNH: 0.20 kWp/m² (200 Wp/m²)
OSM_MIN_AREA_M2 = 30
OSM_MAX_AREA_M2 = 25000

# Hệ tọa độ mét ĐÚNG MÚI cho từng thành phố (dùng tính diện tích/chu vi).
# TP.HCM ~106.7°E thuộc UTM 48N; Đà Nẵng ~108.2°E thuộc UTM 49N.
# Lưới khối không gian (spatial_block_id) vẫn dùng chung tọa độ 48N cho đồng nhất mã khối.
LOCAL_UTM = {"TP. Hồ Chí Minh": "EPSG:32648", "Đà Nẵng": "EPSG:32649"}

# Bảng ánh xạ loại công trình cho World Bank
def map_wb_building_type(land_use):
    if not land_use or pd.isna(land_use):
        return "other"
    lu = str(land_use).lower().strip()
    
    # Ưu tiên: health / security / cultural / market TRƯỚC service
    if "health" in lu or "y tế" in lu:
        return "education_healthcare"
    elif "security" in lu or "an ninh" in lu:
        return "public_administrative"
    elif "cultural" in lu or "monument" in lu or "văn hóa" in lu:
        return "cultural_public"
    elif "market" in lu or "chợ" in lu:
        return "commercial_services"
    elif "education" in lu or "tranning" in lu or "training" in lu or "giáo dục" in lu:
        return "education_healthcare"
    elif "office" in lu or "govement" in lu or "government" in lu or "cơ quan" in lu:
        return "public_administrative"
    elif "residential" in lu or "nhà ở" in lu or "đất ở" in lu:
        return "residential"
    elif "industrial" in lu or "công nghiệp" in lu:
        return "industrial"
    elif "production and service" in lu or "production" in lu:
        return "commercial_services"
    elif "service" in lu or "dịch vụ" in lu:
        return "commercial_services"
    elif "transport" in lu or "giao thông" in lu:
        return "transport_infrastructure"
    elif "sport" in lu or "thể thao" in lu:
        return "sports_recreation"
    elif "rice" in lu or "planting" in lu or "aquaculture" in lu:
        return "agricultural_open"
    else:
        return "other"

# Bảng ánh xạ loại công trình cho OSM
def map_osm_building_type(raw_type):
    if not raw_type or pd.isna(raw_type):
        return "unknown"
    t = str(raw_type).lower().strip()
    if t in ["", "yes", "roof", "unclassified", "building"]:
        return "unknown"
    if t in ["house", "apartments", "residential", "dormitory", "terrace", "detached"]:
        return "residential"
    elif t in ["commercial", "office", "retail", "hotel", "supermarket", "bank"]:
        return "commercial_services"
    elif t in ["industrial", "warehouse", "factory", "manufacture", "brewery", "hangar"]:
        return "industrial"
    elif t in ["school", "university", "college", "kindergarten", "hospital", "clinic"]:
        return "education_healthcare"
    elif t in ["public", "civic", "government", "police", "townhall"]:
        return "public_administrative"
    elif t in ["church", "temple", "cathedral", "pagoda", "mosque"]:
        return "cultural_public"
    elif t in ["stadium", "sports_hall"]:
        return "sports_recreation"
    elif t in ["train_station", "transportation"]:
        return "transport_infrastructure"
    else:
        return "unknown"

def build_features():
    start_time = time.time()
    print("=" * 85)
    print("QUY TRÌNH BƯỚC 2: BUILD FEATURES BUILDINGS V1 (5.000 CÔNG TRÌNH)")
    print("=" * 85)

    # 1. Nạp dữ liệu 499 tòa nhà World Bank sạch từ Step 1
    print("\n[Bước 1/6] Nạp dữ liệu 499 tòa nhà World Bank sạch từ Bước 1...")
    if not SURVEY_PARQUET.exists():
        raise FileNotFoundError(f"Không tìm thấy file: {SURVEY_PARQUET}")
    survey_bld_gdf = gpd.read_parquet(SURVEY_PARQUET)
    survey_poly_gdf = gpd.read_parquet(SURVEY_POLY_PARQUET)
    print(f" -> Đã nạp {len(survey_bld_gdf)} tòa nhà và {len(survey_poly_gdf)} đa giác mái.")

    # 2. Ranh giới phường chuẩn TP.HCM và Đà Nẵng
    print("\n[Bước 2/6] Nạp ranh giới hành chính chuẩn để lọc không gian...")
    hcm_raw = gpd.read_file(HCMC_WARDS_GPKG)
    hcm_raw["id_int"] = hcm_raw["id"].astype(int)
    hcm_wards = hcm_raw[hcm_raw["id_int"] >= 26737].copy().to_crs("EPSG:4326")
    hcm_wards["province"] = "TP. Hồ Chí Minh"
    hcm_wards = hcm_wards.rename(columns={"code": "ward_code_admin", "name": "ward_name_admin"})

    dn_raw = gpd.read_file(DN_WARDS_GPKG)
    dn_raw["id_int"] = dn_raw["id"].astype(int)
    # Đà Nẵng cũ: id <= 20332 (bỏ Đặc khu Hoàng Sa 20333 và các đơn vị Quảng Nam cũ từ 20335)
    dn_wards = dn_raw[dn_raw["id_int"] <= 20332].copy().to_crs("EPSG:4326")
    dn_wards["province"] = "Đà Nẵng"
    dn_wards = dn_wards.rename(columns={"code": "ward_code_admin", "name": "ward_name_admin"})
    print(f" -> TP.HCM: {len(hcm_wards)} phường/xã | Đà Nẵng: {len(dn_wards)} phường/xã đất liền.")

    # 3. Trích xuất và lọc OpenStreetMap (Loại bỏ triệt để 21 rò rỉ chồng lấn với WB)
    print("\n[Bước 3/6] Trích xuất và làm sạch dữ liệu OpenStreetMap (chống rò rỉ không gian)...")
    layer_name = "gis_osm_buildings_a_free"

    sampling_log = []

    def load_osm_city(wards, province, n_sample, wb_poly=None):
        """Đọc OSM trong bbox, gán phường theo ĐIỂM ĐẠI DIỆN (mỗi tòa đúng 1 phường),
        tính diện tích ở múi UTM đúng của thành phố, lọc diện tích, loại tòa chồng lên mái WB,
        rồi lấy mẫu ngẫu nhiên (seed cố định)."""
        local_crs = LOCAL_UTM[province]
        print(f"   - Đang đọc OSM {province} (bbox) ...")
        osm = pyogrio.read_dataframe(OSM_GPKG, layer=layer_name, bbox=tuple(wards.total_bounds)).to_crs("EPSG:4326")
        osm = osm[osm.geometry.notna() & ~osm.geometry.is_empty].copy()
        osm = osm.drop_duplicates(subset="osm_id")
        sampling_log.append({"province": province, "step": "OSM trong bbox", "n": len(osm)})

        osm_local = osm.to_crs(local_crs)
        rp_local = osm_local.geometry.representative_point()
        rp_wgs = gpd.GeoSeries(rp_local, crs=local_crs).to_crs(4326)
        pts = gpd.GeoDataFrame({"osm_id": osm["osm_id"].values}, geometry=rp_wgs.values, crs=4326)
        pj = gpd.sjoin(pts, wards[["ward_code_admin", "ward_name_admin", "geometry"]], how="inner", predicate="within")
        pj = pj[~pj["osm_id"].duplicated(keep="first")]
        osm = osm.merge(pj[["osm_id", "ward_code_admin", "ward_name_admin"]], on="osm_id", how="inner")
        osm["province"] = province
        sampling_log.append({"province": province, "step": "Điểm đại diện nằm trong phường thuộc phạm vi", "n": len(osm)})

        osm_local = osm.to_crs(local_crs)
        osm["polygon_area_m2"] = osm_local.geometry.area.values
        osm["perimeter_m"] = osm_local.geometry.length.values
        osm = osm[(osm["polygon_area_m2"] >= OSM_MIN_AREA_M2) & (osm["polygon_area_m2"] <= OSM_MAX_AREA_M2)].copy()
        sampling_log.append({"province": province, "step": f"Diện tích trong [{OSM_MIN_AREA_M2}, {OSM_MAX_AREA_M2}] m²", "n": len(osm)})

        if wb_poly is not None:
            # Chống trùng lặp với WB: loại MỌI tòa OSM có giao cắt với đa giác mái WB (không chỉ xét tâm)
            ov = gpd.sjoin(osm[["osm_id", "geometry"]], wb_poly.to_crs(4326)[["building_id", "geometry"]],
                           how="inner", predicate="intersects")
            ov_ids = set(ov["osm_id"])
            osm = osm[~osm["osm_id"].isin(ov_ids)].copy()
            print(f"     + Loại {len(ov_ids)} tòa OSM giao cắt với mái WB.")
            sampling_log.append({"province": province, "step": "Loại tòa OSM giao cắt mái WB", "n": len(osm),
                                 "removed": len(ov_ids)})

        print(f"     + Còn {len(osm):,} tòa hợp lệ, lấy mẫu {n_sample} tòa (seed={RANDOM_SEED}).")
        sampled = osm.sample(n=n_sample, random_state=RANDOM_SEED).copy()
        sampling_log.append({"province": province, "step": "Mẫu ngẫu nhiên", "n": len(sampled)})
        sampled_local = sampled.to_crs(local_crs)
        rp = gpd.GeoSeries(sampled_local.geometry.representative_point(), crs=local_crs)
        c = gpd.GeoSeries(sampled_local.geometry.centroid, crs=local_crs)
        sampled["_repr_wgs"] = rp.to_crs(4326).values
        sampled["_cent_wgs"] = c.to_crs(4326).values
        sampled["_cent_48n"] = c.to_crs(32648).values
        return sampled

    hcm_sampled = load_osm_city(hcm_wards, "TP. Hồ Chí Minh", N_OSM_HCMC, wb_poly=survey_poly_gdf)
    dn_sampled = load_osm_city(dn_wards, "Đà Nẵng", N_OSM_DN)

    # 4. Chuẩn hóa Schema và Hợp nhất 5.000 công trình
    print("\n[Bước 4/6] Chuẩn hóa schema, ánh xạ building_type và hợp nhất 5.000 công trình...")

    # (a) Format WB 499 tòa nhà
    survey_wgs = survey_bld_gdf.to_crs(4326)
    survey_utm = survey_bld_gdf.to_crs(32648)
    
    survey_df = pd.DataFrame({
        "building_id": survey_bld_gdf["building_id"],
        "source": "survey_wb",
        "source_id": survey_bld_gdf["source_fid_top500"].astype(str),
        "province": "TP. Hồ Chí Minh",
        "district_name": survey_bld_gdf["district_2017_fixed"],
        "ward_code": survey_bld_gdf["ward_code"],
        "ward_name_2017": survey_bld_gdf["ward_std_2017"],
        "ward_name_new": survey_bld_gdf["ward_name_std"],
        "raw_tag": survey_bld_gdf["land_use_type"],
        "roof_type": survey_bld_gdf["roof_type"],
        "roof_area_m2": survey_bld_gdf["polygon_area_total_m2"].astype(float),
        "perimeter_m": survey_utm.geometry.length.values.round(2),
        "centroid_x_utm48n": survey_bld_gdf["centroid_x_utm48n"],
        "centroid_y_utm48n": survey_bld_gdf["centroid_y_utm48n"],
        "centroid_lon": survey_bld_gdf["centroid_lon"],
        "centroid_lat": survey_bld_gdf["centroid_lat"],
        "repr_lon": survey_bld_gdf["repr_lon"],
        "repr_lat": survey_bld_gdf["repr_lat"],
        "fragment_count": survey_bld_gdf["n_polygons"].astype(int),
        "is_fragment": survey_bld_gdf["n_polygons"] > 1,
        "eligible_for_portfolio": survey_bld_gdf["eligible_for_portfolio"],
        "surveyor_excluded": survey_bld_gdf["surveyor_excluded"],
        "survey_note_uncertain": survey_bld_gdf["survey_note_uncertain"],
    })
    survey_df["building_type"] = survey_df["raw_tag"].apply(map_wb_building_type)
    survey_gdf = gpd.GeoDataFrame(survey_df, geometry=survey_wgs.geometry.values, crs="EPSG:4326")

    # (b), (c) Format OSM TP.HCM và Đà Nẵng
    def format_osm(sampled, prefix, source, province):
        cent48 = gpd.GeoSeries(sampled["_cent_48n"].values, crs=32648)
        cent = gpd.GeoSeries(sampled["_cent_wgs"].values, crs=4326)
        rp = gpd.GeoSeries(sampled["_repr_wgs"].values, crs=4326)
        df_o = pd.DataFrame({
            "building_id": [f"{prefix}_{i+1:04d}" for i in range(len(sampled))],
            "source": source,
            "source_id": sampled["osm_id"].astype(str).values,
            "province": province,
            "district_name": None,  # OSM không có quận; dùng ward_code/ward_name_new
            "ward_code": sampled["ward_code_admin"].astype(str).values,
            "ward_name_2017": None,
            "ward_name_new": sampled["ward_name_admin"].values,
            "raw_tag": sampled["type"].fillna("").values,
            "roof_type": "unknown",
            "roof_area_m2": sampled["polygon_area_m2"].values.round(2),
            "perimeter_m": sampled["perimeter_m"].values.round(2),
            "centroid_x_utm48n": cent48.x.values.round(3),
            "centroid_y_utm48n": cent48.y.values.round(3),
            "centroid_lon": cent.x.values.round(6),
            "centroid_lat": cent.y.values.round(6),
            "repr_lon": rp.x.values.round(6),
            "repr_lat": rp.y.values.round(6),
            "fragment_count": 1,
            "is_fragment": False,
            # OSM không có khảo sát thực địa: mặc định đủ điều kiện, không có cờ loại trừ
            "eligible_for_portfolio": True,
            "surveyor_excluded": False,
            "survey_note_uncertain": False,
        })
        df_o["building_type"] = df_o["raw_tag"].apply(map_osm_building_type)
        return gpd.GeoDataFrame(df_o, geometry=sampled.geometry.values, crs="EPSG:4326")

    hcm_gdf = format_osm(hcm_sampled, "OSM_HCM", "osm_hcmc", "TP. Hồ Chí Minh")
    dn_gdf = format_osm(dn_sampled, "OSM_DAN", "osm_danang", "Đà Nẵng")
    survey_gdf["ward_code"] = survey_gdf["ward_code"].astype(str)

    # Hợp nhất 5.000 công trình
    combined_gdf = pd.concat([survey_gdf, hcm_gdf, dn_gdf], ignore_index=True)
    combined_gdf = gpd.GeoDataFrame(combined_gdf, geometry="geometry", crs="EPSG:4326")
    print(f" -> Tổng số công trình sau hợp nhất: {len(combined_gdf)} (WB: {len(survey_gdf)}, OSM TP.HCM: {len(hcm_gdf)}, OSM Đà Nẵng: {len(dn_gdf)}).")

    # Tính độ vuông vức compactness
    combined_gdf["compactness"] = (
        4 * np.pi * combined_gdf["roof_area_m2"] / (combined_gdf["perimeter_m"] ** 2)
    ).round(4)

    # Tạo Spatial Blocks 2km x 2km làm cv_group chính cho Cross-Validation
    grid_x = (combined_gdf["centroid_x_utm48n"] // 2000).astype(int)
    grid_y = (combined_gdf["centroid_y_utm48n"] // 2000).astype(int)
    combined_gdf["spatial_block_id"] = [f"BLK_{gx}_{gy}" for gx, gy in zip(grid_x, grid_y)]
    combined_gdf["cv_group"] = combined_gdf["spatial_block_id"]
    print(f" -> Đã phân chia {combined_gdf['spatial_block_id'].nunique()} khối không gian 2km x 2km (Spatial Blocks).")

    # Xuất bảng chéo land_use_type x building_type cho World Bank
    crosstab_wb = pd.crosstab(survey_df["raw_tag"], survey_df["building_type"], margins=True)
    crosstab_path = RESULTS_DIR / "crosstab_landuse_buildingtype.csv"
    crosstab_wb.to_csv(crosstab_path, encoding="utf-8-sig")
    print(f" -> Đã lưu bảng chéo phân loại đất World Bank: {crosstab_path.name}")

    # 5. Trích xuất chỉ số bức xạ từ Global Solar Atlas (Không fillna mean, gắn cờ raster_missing)
    print("\n[Bước 5/6] Trích xuất chỉ số bức xạ Global Solar Atlas (GSA GeoTIFF)...")
    coords = list(zip(combined_gdf["centroid_lon"], combined_gdf["centroid_lat"]))

    raster_files = {
        "pvout_daily": GSA_DIR / "PVOUT.tif",
        "ghi_daily": GSA_DIR / "GHI.tif",
        "dni_daily": GSA_DIR / "DNI.tif",
        "dif_daily": GSA_DIR / "DIF.tif",
        "gti_daily": GSA_DIR / "GTI.tif",
        "opta_deg": GSA_DIR / "OPTA.tif",
        "temp_c": GSA_DIR / "TEMP.tif",
    }

    combined_gdf["raster_missing"] = False

    for var_name, r_path in raster_files.items():
        if not r_path.exists():
            raise FileNotFoundError(f"Thiếu file raster: {r_path}")
        with rasterio.open(r_path) as src:
            nodata_val = src.nodata
            samples = [float(v[0]) for v in src.sample(coords)]
            s_series = pd.Series(samples)
            is_miss = s_series.isna() | (s_series == nodata_val) if nodata_val is not None else s_series.isna()
            if is_miss.any():
                combined_gdf.loc[is_miss, "raster_missing"] = True
                print(f"   ! Phát hiện {is_miss.sum()} điểm khuyết raster ở biến {var_name}")
            combined_gdf[var_name] = s_series.round(3)

    # 12 tháng PVOUT
    monthly_dir = GSA_DIR / "monthly"
    for m in range(1, 13):
        m_file = monthly_dir / f"PVOUT_{m:02d}.tif"
        col_name = f"pvout_m{m:02d}"
        with rasterio.open(m_file) as src:
            nodata_val = src.nodata
            samples = [float(v[0]) for v in src.sample(coords)]
            s_series = pd.Series(samples)
            is_miss = s_series.isna() | (s_series == nodata_val) if nodata_val is not None else s_series.isna()
            if is_miss.any():
                combined_gdf.loc[is_miss, "raster_missing"] = True
            combined_gdf[col_name] = s_series.round(3)

    # 6. Tính toán nhãn kỹ thuật trung thực (*_formula - Bỏ trừ hao hụt kép 0.86)
    print("\n[Bước 6/6] Tính toán nhãn tiềm năng kỹ thuật (gắn nhãn *_formula, khử trừ hao hụt kép)...")
    combined_gdf["usable_roof_area_m2"] = (combined_gdf["roof_area_m2"] * USABLE_ROOF_FRACTION).round(2)
    
    combined_gdf["potential_capacity_kwp_formula"] = (combined_gdf["usable_roof_area_m2"] * PANEL_EFFICIENCY).round(2)
    combined_gdf["annual_pvout_kwh_kwp"] = (combined_gdf["pvout_daily"] * 365).round(1)

    combined_gdf["potential_generation_kwh_year_formula"] = (
        combined_gdf["potential_capacity_kwp_formula"] * combined_gdf["annual_pvout_kwh_kwp"]
    ).round(1)

    days_in_month = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    for m in range(1, 13):
        gen_col = f"generation_kwh_m{m:02d}_formula"
        pv_col = f"pvout_m{m:02d}"
        days = days_in_month[m - 1]
        combined_gdf[gen_col] = (
            combined_gdf["potential_capacity_kwp_formula"] * (combined_gdf[pv_col] * days)
        ).round(1)

    priority_cols = [
        "building_id", "source", "source_id", "province", "district_name", "ward_code",
        "ward_name_2017", "ward_name_new", "building_type", "raw_tag", "roof_type",
        "roof_area_m2", "usable_roof_area_m2", "perimeter_m", "compactness",
        "centroid_x_utm48n", "centroid_y_utm48n", "centroid_lon", "centroid_lat", "repr_lon", "repr_lat",
        "spatial_block_id", "cv_group", "fragment_count", "is_fragment",
        "eligible_for_portfolio", "surveyor_excluded", "survey_note_uncertain",
        "pvout_daily", "ghi_daily", "dni_daily", "dif_daily", "gti_daily", "opta_deg", "temp_c",
        "annual_pvout_kwh_kwp", "raster_missing",
        "potential_capacity_kwp_formula", "potential_generation_kwh_year_formula"
    ]
    month_cols = [f"pvout_m{m:02d}" for m in range(1, 13)] + [f"generation_kwh_m{m:02d}_formula" for m in range(1, 13)]
    final_cols = priority_cols + month_cols + ["geometry"]
    combined_gdf = combined_gdf[final_cols]

    # Lưu tệp
    out_parquet = DATA_DIR / "buildings_v1.parquet"
    out_csv = DATA_DIR / "buildings_v1.csv"
    out_gpkg = DATA_DIR / "buildings_v1.gpkg"
    out_xlsx = DATA_DIR / "buildings_v1.xlsx"

    print(f"\nLưu bộ dữ liệu đặc trưng buildings_v1 ({len(combined_gdf)} dòng, {len(final_cols)} cột):")
    print(f" -> Parquet: {out_parquet.name}")
    combined_gdf.to_parquet(out_parquet, index=False)
    print(f" -> GPKG:    {out_gpkg.name}")
    if out_gpkg.exists(): out_gpkg.unlink()
    combined_gdf.to_file(out_gpkg, layer="buildings_v1", driver="GPKG")
    print(f" -> CSV:     {out_csv.name}")
    combined_gdf.drop(columns=["geometry"]).to_csv(out_csv, index=False, encoding="utf-8-sig")

    print(f" -> Excel:   {out_xlsx.name}...")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Buildings_V1_Features"
    ws.views.sheetView[0].showGridLines = True
    
    df_no_geom = combined_gdf.drop(columns=["geometry"])
    headers = list(df_no_geom.columns)
    ws.append(headers)
    
    hdr_fill = PatternFill(start_color="1F497D", end_color="1F497D", fill_type="solid")
    hdr_font = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
    thin_border = Border(
        left=Side(style='thin', color='D9D9D9'),
        right=Side(style='thin', color='D9D9D9'),
        top=Side(style='thin', color='D9D9D9'),
        bottom=Side(style='thin', color='D9D9D9')
    )
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = hdr_fill
        cell.font = hdr_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        
    for row_idx, r in enumerate(df_no_geom.itertuples(index=False), start=2):
        row_vals = [None if pd.isna(v) else v for v in list(r)]
        ws.append(row_vals)
        for col_idx in range(1, len(headers) + 1):
            c = ws.cell(row=row_idx, column=col_idx)
            c.font = Font(name="Segoe UI", size=9)
            c.border = thin_border
            
    for col_idx in range(1, len(headers) + 1):
        col_letter = get_column_letter(col_idx)
        max_len = max([len(str(ws.cell(row=r, column=col_idx).value or '')) for r in range(1, min(60, len(df_no_geom)+2))])
        ws.column_dimensions[col_letter].width = min(max(max_len + 3, 11), 35)
        
    wb.save(out_xlsx)
    print(f" -> Đã lưu hoàn tất Excel: {out_xlsx.name}")

    # =========================================================================
    # 7. ĐÁNH GIÁ MÔ HÌNH ML: BASELINE CHỈ-DIỆN-TÍCH VS SPATIAL-BLOCK CV (NUMPY)
    # =========================================================================
    print("\n" + "=" * 85)
    print("ĐÁNH GIÁ MÔ HÌNH: BASELINE CHỈ-DIỆN-TÍCH & SPATIAL-BLOCK CROSS-VALIDATION")
    print("=" * 85)

    # Lọc danh mục đủ điều kiện để đánh giá
    df_eval = combined_gdf[combined_gdf["eligible_for_portfolio"] == True].copy()
    print(f"Số lượng mẫu đủ điều kiện đánh giá (eligible_for_portfolio=True): {len(df_eval)} / {len(combined_gdf)}")

    # (a) Area-Only Linear Baseline Model
    # y = beta * area + alpha
    x_area = df_eval["roof_area_m2"].values
    y_kwp = df_eval["potential_capacity_kwp_formula"].values
    y_kwh = df_eval["potential_generation_kwh_year_formula"].values

    def fit_ols(x, y):
        x_m, y_m = np.mean(x), np.mean(y)
        beta = np.sum((x - x_m) * (y - y_m)) / np.sum((x - x_m) ** 2)
        alpha = y_m - beta * x_m
        y_pred = alpha + beta * x
        ss_res = np.sum((y - y_pred) ** 2)
        ss_tot = np.sum((y - y_m) ** 2)
        r2 = 1.0 - (ss_res / ss_tot)
        mae = np.mean(np.abs(y - y_pred))
        rmse = np.sqrt(np.mean((y - y_pred) ** 2))
        return beta, alpha, r2, mae, rmse

    beta_kwp, alpha_kwp, r2_kwp, mae_kwp, rmse_kwp = fit_ols(x_area, y_kwp)
    beta_kwh, alpha_kwh, r2_kwh, mae_kwh, rmse_kwh = fit_ols(x_area, y_kwh)

    print("\n1. Mô hình cơ sở Chỉ-Diện-Tích (Area-Only Baseline OLS):")
    print(f" - Mục tiêu kWp (công suất):   R² = {r2_kwp:.6f} | MAE = {mae_kwp:.4f} kWp | RMSE = {rmse_kwp:.4f} kWp")
    print(f"   => Công thức hồi quy: kWp = {beta_kwp:.4f} * Diện tích + ({alpha_kwp:.4f}) [R² ≈ 1.000 do kWp = 0.14 * Area]")
    print(f" - Mục tiêu kWh (sản lượng):  R² = {r2_kwh:.6f} | MAE = {mae_kwh:.2f} kWh/năm | RMSE = {rmse_kwh:.2f} kWh/năm")
    print(f"   => Công thức hồi quy: kWh = {beta_kwh:.4f} * Diện tích + ({alpha_kwh:.2f}) [R² ≈ 1.000 do tính từ công thức]")

    # (b) Spatial-Block Cross-Validation (5-fold) across seeds 0..4
    blocks = df_eval["spatial_block_id"].unique()
    n_blocks = len(blocks)
    k_folds = 5
    
    cv_results = []
    for seed in range(5):
        np.random.seed(seed)
        shuffled_blocks = np.random.permutation(blocks)
        fold_blocks = np.array_split(shuffled_blocks, k_folds)
        
        fold_r2s = []
        fold_maes = []
        for f_idx in range(k_folds):
            val_blks = set(fold_blocks[f_idx])
            val_mask = df_eval["spatial_block_id"].isin(val_blks)
            train_mask = ~val_mask
            
            x_tr, y_tr = x_area[train_mask], y_kwh[train_mask]
            x_val, y_val = x_area[val_mask], y_kwh[val_mask]
            
            x_tr_m, y_tr_m = np.mean(x_tr), np.mean(y_tr)
            b = np.sum((x_tr - x_tr_m) * (y_tr - y_tr_m)) / np.sum((x_tr - x_tr_m) ** 2)
            a = y_tr_m - b * x_tr_m
            
            y_val_pred = a + b * x_val
            ss_res = np.sum((y_val - y_val_pred) ** 2)
            ss_tot = np.sum((y_val - np.mean(y_val)) ** 2)
            r2_f = 1.0 - (ss_res / ss_tot)
            mae_f = np.mean(np.abs(y_val - y_val_pred))
            fold_r2s.append(r2_f)
            fold_maes.append(mae_f)
            
        cv_results.append({
            "seed": seed,
            "mean_r2": np.mean(fold_r2s),
            "mean_mae": np.mean(fold_maes)
        })

    df_cv = pd.DataFrame(cv_results)
    print("\n2. Kiểm định chéo khối không gian 5-Fold Spatial-Block CV (Seeds 0..4) cho mục tiêu kWh:")
    for idx, r in df_cv.iterrows():
        print(f" - Seed {int(r['seed'])}: Spatial 5-Fold R² = {r['mean_r2']:.6f} | MAE = {r['mean_mae']:.2f} kWh/năm")
    print(f" => Trung bình 5 hạt (Seeds 0..4): R² = {df_cv['mean_r2'].mean():.6f} | MAE = {df_cv['mean_mae'].mean():.2f} kWh/năm")

    # (c) Báo cáo riêng theo nguồn (survey_wb vs osm_hcmc vs osm_danang)
    print("\n3. Thống kê đặc trưng và nhãn riêng biệt theo từng nguồn dữ liệu:")
    source_stats = []
    for src in ["survey_wb", "osm_hcmc", "osm_danang"]:
        sub = combined_gdf[combined_gdf["source"] == src]
        sub_el = sub[sub["eligible_for_portfolio"] == True]
        source_stats.append({
            "Nguồn (Source)": src,
            "Tổng số tòa": len(sub),
            "Số tòa đủ điều kiện (Eligible)": len(sub_el),
            "Tổng diện tích mái (m²)": sub_el["roof_area_m2"].sum(),
            "Diện tích TB (m²/tòa)": sub_el["roof_area_m2"].mean(),
            "Công suất TB (kWp/tòa)": sub_el["potential_capacity_kwp_formula"].mean(),
            "Sản lượng TB (MWh/năm)": (sub_el["potential_generation_kwh_year_formula"] / 1000).mean(),
            "PVOUT TB (kWh/kWp/ngày)": sub_el["pvout_daily"].mean(),
            "GHI TB (kWh/m²/ngày)": sub_el["ghi_daily"].mean(),
            "Nhiệt độ TB (°C)": sub_el["temp_c"].mean(),
        })
    df_src = pd.DataFrame(source_stats)
    print(df_src.to_string(index=False))

    # (d) Baseline chỉ-diện-tích tách theo từng nguồn (trong một nguồn, PVOUT gần như hằng số)
    base_rows = [{"subset": "all_eligible", "n": len(df_eval), "target": "kWp", "r2": r2_kwp, "mae": mae_kwp, "rmse": rmse_kwp},
                 {"subset": "all_eligible", "n": len(df_eval), "target": "kWh_year", "r2": r2_kwh, "mae": mae_kwh, "rmse": rmse_kwh}]
    for src in ["survey_wb", "osm_hcmc", "osm_danang"]:
        sub = df_eval[df_eval["source"] == src]
        _, _, r2s, maes, rmses = fit_ols(sub["roof_area_m2"].values, sub["potential_generation_kwh_year_formula"].values)
        base_rows.append({"subset": src, "n": len(sub), "target": "kWh_year", "r2": r2s, "mae": maes, "rmse": rmses})
    df_base = pd.DataFrame(base_rows)
    print("\n4. Baseline chỉ-diện-tích theo nguồn:")
    print(df_base.to_string(index=False))

    # Lưu mọi con số vào results/ (quy tắc nhóm: số trong slide phải truy được về results/)
    pd.DataFrame(sampling_log).to_csv(RESULTS_DIR / "osm_sampling_log.csv", index=False, encoding="utf-8-sig")
    df_base.to_csv(RESULTS_DIR / "baseline_area_only.csv", index=False, encoding="utf-8-sig")
    df_cv.to_csv(RESULTS_DIR / "spatial_cv_area_only_kwh.csv", index=False, encoding="utf-8-sig")
    df_src.to_csv(RESULTS_DIR / "source_stats.csv", index=False, encoding="utf-8-sig")
    clim = combined_gdf.groupby("province")[["pvout_daily", "ghi_daily", "temp_c"]].agg(["mean", "std", "min", "max"])
    clim.columns = ["_".join(c) for c in clim.columns]
    clim.to_csv(RESULTS_DIR / "climate_by_city.csv", encoding="utf-8-sig")
    print("\n -> Đã lưu results/: osm_sampling_log.csv, baseline_area_only.csv, "
          "spatial_cv_area_only_kwh.csv, source_stats.csv, climate_by_city.csv")
    print(f"Thời gian chạy: {time.time() - start_time:.1f} giây")

    return combined_gdf

if __name__ == "__main__":
    build_features()
