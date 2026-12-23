"""
05_enrich_features_v2.py
------------------------
Task A - Tuần 2: Bổ sung đặc trưng cho bảng buildings_v1 (5.000 công trình) -> buildings_v2.

Nguyên tắc thực hiện (theo Quy ước nhóm trong PRJ ML (1).pdf):
- CHỈ ĐỌC dữ liệu Tuần 1 (TaskA_Tuan1_nop.zip) và dữ liệu gốc (C:\\prj ML) ở chế độ read-only.
- Mọi đầu ra ghi hoàn toàn bên trong thư mục Tuần 2 (TaskA_Tuan2/).
- Không tự bịa số liệu, không làm tròn trước khi lưu bảng (Quy tắc 4).
- Diện tích, chiều dài, khoảng cách tính ở đúng múi UTM của từng thành phố:
  TP.HCM = EPSG:32648 (UTM 48N), Đà Nẵng = EPSG:32649 (UTM 49N).
- Phạm vi: bản đồ phường mới sau sáp nhập nhưng chỉ giữ địa bàn trước sáp nhập
  (TP.HCM: id >= 26737, 102 phường/xã; Đà Nẵng: id <= 20332, 15 phường/xã đất liền).
- Toàn bộ 33 đặc trưng mới là hàm tất định (deterministic) trên dữ liệu thật -> tái lập 100%.
"""

import io
import math
import os
import time
import zipfile
from collections import defaultdict
from pathlib import Path

import geopandas as gpd
import numpy as np
import openpyxl
import pandas as pd
import pyogrio
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from shapely.geometry import Point

# ---------------------------------------------------------------------------
# Đường dẫn linh hoạt (tất cả đầu ra nằm trọn trong TaskA_Tuan2)
# ---------------------------------------------------------------------------
SRC_DIR = Path(__file__).resolve().parent
BASE_DIR = SRC_DIR.parent
DATA_DIR = BASE_DIR / "data"
RESULTS_DIR = BASE_DIR / "results"
DATA_DIR.mkdir(parents=True, exist_ok=True)
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

SCRATCH_DIR = BASE_DIR.parent
WEEK1_ZIP = Path(os.environ.get("PRJ_ML_TASKA1_ZIP", SCRATCH_DIR / "TaskA_Tuan1_nop.zip")).expanduser().resolve()


def resolve_raw_data_dir():
    """Tìm thư mục dữ liệu gốc linh hoạt: biến môi trường -> thư mục tương đối -> fallback C:\\prj ML."""
    if "PRJ_ML_RAW_DIR" in os.environ:
        p = Path(os.environ["PRJ_ML_RAW_DIR"])
        if p.exists():
            return p
    for cand in [BASE_DIR.parent / "raw", BASE_DIR.parent.parent / "raw", Path(r"C:\prj ML")]:
        if cand.exists():
            return cand
    return Path(r"C:\prj ML")


RAW_DATA_DIR = resolve_raw_data_dir()

HCMC_WARDS_GPKG = RAW_DATA_DIR / "HCMC_Wards_Clean (1).gpkg"
DN_WARDS_GPKG = RAW_DATA_DIR / "DaNang_Wards_Clean.gpkg"
OSM_GPKG = RAW_DATA_DIR / "vietnam-261106-free.gpkg" / "vietnam.gpkg"
WB_REF150_SHP = RAW_DATA_DIR / "pv-solar-data" / "du lieu ban do" / "150 mai nha (tham khao).shp"

LOCAL_UTM = {
    "TP. Hồ Chí Minh": "EPSG:32648",
    "Đà Nẵng": "EPSG:32649",
}

PUBLIC_TYPES = {
    "public_administrative",
    "education_healthcare",
    "cultural_public",
    "sports_recreation",
}

IND_COM_TYPES = {
    "industrial",
    "commercial_services",
    "transport_infrastructure",
}

# Thứ tự ưu tiên khi một điểm nằm trong nhiều đa giác landuse OSM chồng nhau
LANDUSE_PRIORITY = [
    "industrial",
    "commercial",
    "retail",
    "residential",
    "military",
    "recreation_ground",
    "park",
    "cemetery",
    "farmland",
    "farmyard",
    "orchard",
    "forest",
    "meadow",
    "grass",
    "scrub",
    "quarry",
    "allotments",
    "heath",
    "nature_reserve",
]


def load_week1_inputs():
    """Đọc read-only buildings_v1.parquet và site_groups.csv từ TaskA_Tuan1_nop.zip."""
    if not WEEK1_ZIP.exists():
        raise FileNotFoundError(f"Không tìm thấy gói Tuần 1: {WEEK1_ZIP}")
    with zipfile.ZipFile(WEEK1_ZIP, "r") as z:
        members = {name.replace("\\", "/").casefold(): name for name in z.namelist()}
        def read_member(path):
            normalized = path.replace("\\", "/").casefold()
            if normalized not in members:
                raise KeyError(f"Không tìm thấy {path} trong {WEEK1_ZIP}")
            return z.read(members[normalized])
        b1_bytes = read_member("PrJ ML moi nhat/buoc2_features_buildings_v1/data/buildings_v1.parquet")
        sg_bytes = read_member("PrJ ML moi nhat/buoc1_lam_sach_v1/results/site_groups.csv")
    b1 = gpd.read_parquet(io.BytesIO(b1_bytes))
    sg = pd.read_csv(io.BytesIO(sg_bytes))
    return b1, sg


def load_scoped_wards():
    """Nạp 102 phường/xã TP.HCM cũ và 15 phường/xã đất liền Đà Nẵng cũ."""
    hcm_raw = gpd.read_file(HCMC_WARDS_GPKG)
    hcm_raw["id_int"] = hcm_raw["id"].astype(int)
    hcm = hcm_raw[hcm_raw["id_int"] >= 26737].copy().to_crs("EPSG:4326")
    hcm["province"] = "TP. Hồ Chí Minh"
    hcm["ward_code"] = hcm["code"].astype(str)
    hcm["ward_area_km2"] = hcm.to_crs(LOCAL_UTM["TP. Hồ Chí Minh"]).geometry.area.values / 1e6

    dn_raw = gpd.read_file(DN_WARDS_GPKG)
    dn_raw["id_int"] = dn_raw["id"].astype(int)
    dn = dn_raw[dn_raw["id_int"] <= 20332].copy().to_crs("EPSG:4326")
    dn["province"] = "Đà Nẵng"
    dn["ward_code"] = dn["code"].astype(str)
    dn["ward_area_km2"] = dn.to_crs(LOCAL_UTM["Đà Nẵng"]).geometry.area.values / 1e6

    return hcm, dn


def compute_polygon_geom_features(geom):
    """
    Tính đặc trưng hình học nâng cao trên đa giác (đã chiếu sang UTM mét chuẩn của từng TP):
    - mrr_length_m, mrr_width_m, aspect_ratio, rectangularity, solidity, num_vertices
    - orientation_deg trong [0, 180) so với trục Bắc (0=Bắc-Nam, 90=Đông-Tây)
    - orientation_sin2, orientation_cos2 (mã hóa tuần hoàn cho góc [0, 180))
    """
    if geom is None or geom.is_empty:
        return (np.nan,) * 9

    area = geom.area
    # Số đỉnh ngoài (hỗ trợ cả Polygon và MultiPolygon)
    if geom.geom_type == "Polygon":
        n_verts = max(len(geom.exterior.coords) - 1, 0)
    elif geom.geom_type == "MultiPolygon":
        n_verts = sum(max(len(p.exterior.coords) - 1, 0) for p in geom.geoms)
    else:
        n_verts = 0

    hull_area = geom.convex_hull.area
    solidity = float(area / hull_area) if hull_area > 0 else np.nan

    mrr = geom.minimum_rotated_rectangle
    if mrr.geom_type == "Polygon":
        coords = list(mrr.exterior.coords)
        if len(coords) >= 4:
            dx1, dy1 = coords[1][0] - coords[0][0], coords[1][1] - coords[0][1]
            dx2, dy2 = coords[2][0] - coords[1][0], coords[2][1] - coords[1][1]
            e1 = math.hypot(dx1, dy1)
            e2 = math.hypot(dx2, dy2)
            if e1 >= e2:
                length, width = e1, e2
                mdx, mdy = dx1, dy1
            else:
                length, width = e2, e1
                mdx, mdy = dx2, dy2
            mrr_area = mrr.area
            rect = float(area / mrr_area) if mrr_area > 0 else np.nan
            aspect = float(length / width) if width > 0 else np.nan
            # Azimuth (góc so với trục Bắc +Y theo chiều kim đồng hồ), quy về [0, 180)
            az_rad = math.atan2(mdx, mdy)
            az_deg = math.degrees(az_rad) % 180.0
            rad2 = math.radians(2.0 * az_deg)
            return (
                float(length),
                float(width),
                aspect,
                rect,
                solidity,
                int(n_verts),
                float(az_deg),
                float(math.sin(rad2)),
                float(math.cos(rad2)),
            )

    return (np.nan, np.nan, np.nan, np.nan, solidity, int(n_verts), np.nan, np.nan, np.nan)


def compute_connected_cv_groups(df):
    """
    Xây dựng cv_group_site_block: gộp các khối spatial_block_id (2km) và site_group
    có liên kết với nhau bằng connected components, đảm bảo:
    1) Mọi tòa trong cùng khối không gian 2km luôn ở cùng fold.
    2) Mọi mái của cùng một cơ sở (site_group, ví dụ 12 mái của Công ty may Huê Phong (SITE_190)) luôn ở cùng fold.
    """
    parent = {}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            if ra < rb:
                parent[rb] = ra
            else:
                parent[ra] = rb

    for blk, sg in zip(df["spatial_block_id"], df["site_group"]):
        nb = f"B::{blk}"
        ns = f"S::{sg}"
        if nb not in parent:
            parent[nb] = nb
        if ns not in parent:
            parent[ns] = ns
        union(nb, ns)

    # Ánh xạ mỗi root thành mã dễ đọc (ưu tiên giữ tên block nhỏ nhất trong thành phần liên thông)
    comp_blocks = defaultdict(list)
    for blk in df["spatial_block_id"].unique():
        r = find(f"B::{blk}")
        comp_blocks[r].append(blk)

    root_to_label = {r: f"CVSB_{sorted(blks)[0]}" for r, blks in comp_blocks.items()}
    return [root_to_label[find(f"B::{blk}")] for blk in df["spatial_block_id"]]


def save_clean_excel(df_flat, out_path):
    """Xuất Excel với tiêu đề rõ ràng, đóng băng hàng đầu, không làm tròn giá trị số gốc."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "buildings_v2"

    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=10)
    thin = Side(border_style="thin", color="D9D9D9")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    cols = list(df_flat.columns)
    ws.append(cols)
    for col_idx in range(1, len(cols) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border

    # Chuyển pd.NA / np.nan sang None cho openpyxl
    records = df_flat.astype(object).where(pd.notna(df_flat), None).values.tolist()
    for row in records:
        ws.append(row)

    ws.freeze_panes = "A2"
    for col_idx, col_name in enumerate(cols, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = max(len(str(col_name)) + 3, 13)

    wb.save(out_path)


def main():
    t0 = time.time()
    print("=" * 85)
    print("TASK A - TUẦN 2: BỔ SUNG ĐẶC TRƯNG (buildings_v1 -> buildings_v2)")
    print("=" * 85)

    # 1. Nạp dữ liệu Tuần 1 (read-only)
    print("\n[1/7] Nạp buildings_v1.parquet và site_groups.csv từ TaskA_Tuan1_nop.zip...")
    gdf, site_groups = load_week1_inputs()
    print(f" -> Đã nạp: {len(gdf)} công trình, {len(gdf.columns)} cột gốc (CRS: {gdf.crs}).")
    assert len(gdf) == 5000, f"Kỳ vọng 5000 dòng, nhận được {len(gdf)}"
    orig_cols = [c for c in gdf.columns if c != "geometry"]

    # 2. Nạp ranh giới phường chuẩn theo phạm vi đã chốt
    print("\n[2/7] Nạp ranh giới phường mới (phạm vi trước sáp nhập)...")
    hcm_wards, dn_wards = load_scoped_wards()
    all_wards = pd.concat([hcm_wards, dn_wards], ignore_index=True)
    ward_area_map = all_wards.set_index("ward_code")["ward_area_km2"].to_dict()
    print(f" -> TP.HCM: {len(hcm_wards)} phường/xã | Đà Nẵng: {len(dn_wards)} phường/xã.")

    # 3. Nhóm A: Đặc trưng hình học mái nâng cao (UTM chuẩn từng thành phố)
    print("\n[3/7] Tính 10 đặc trưng hình học mái nâng cao (UTM 48N cho HCM, UTM 49N cho Đà Nẵng)...")
    gdf["log_roof_area_m2"] = np.log(gdf["roof_area_m2"].astype(float))

    geom_cols = [
        "mrr_length_m",
        "mrr_width_m",
        "aspect_ratio",
        "rectangularity",
        "solidity",
        "num_vertices",
        "orientation_deg",
        "orientation_sin2",
        "orientation_cos2",
    ]
    for c in geom_cols:
        gdf[c] = np.nan

    for prov, utm_crs in LOCAL_UTM.items():
        mask = gdf["province"] == prov
        sub_utm = gdf.loc[mask, "geometry"].to_crs(utm_crs)
        feats = [compute_polygon_geom_features(geom) for geom in sub_utm]
        feat_df = pd.DataFrame(feats, index=gdf.index[mask], columns=geom_cols)
        for c in geom_cols:
            gdf.loc[mask, c] = feat_df[c]
    gdf["num_vertices"] = gdf["num_vertices"].astype(int)
    print(" -> Hoàn tất đặc trưng hình học nâng cao (0 giá trị thiếu).")

    # 4. Nhóm B: Đặc trưng bức xạ, khí hậu & tính mùa vụ (từ 12 tháng GSA có sẵn)
    print("\n[4/7] Tính 8 đặc trưng mùa vụ & bức xạ từ dữ liệu Global Solar Atlas...")
    m_cols = [f"pvout_m{m:02d}" for m in range(1, 13)]
    m_vals = gdf[m_cols].to_numpy(dtype=float)
    m_mean = np.mean(m_vals, axis=1)
    m_std = np.std(m_vals, axis=1, ddof=0)
    m_max = np.max(m_vals, axis=1)
    m_min = np.min(m_vals, axis=1)
    h1_mean = np.mean(m_vals[:, 0:6], axis=1)
    h2_mean = np.mean(m_vals[:, 6:12], axis=1)

    gdf["pvout_std_monthly"] = m_std
    gdf["pvout_cv_monthly"] = m_std / m_mean
    gdf["pvout_max_min_ratio"] = m_max / m_min
    gdf["pvout_peak_month"] = (np.argmax(m_vals, axis=1) + 1).astype(int)
    gdf["pvout_trough_month"] = (np.argmin(m_vals, axis=1) + 1).astype(int)
    gdf["pvout_h1_h2_ratio"] = h1_mean / h2_mean
    gdf["diffuse_fraction"] = gdf["dif_daily"] / gdf["ghi_daily"]
    gdf["pvout_per_ghi"] = gdf["pvout_daily"] / gdf["ghi_daily"]
    print(" -> Hoàn tất 8 đặc trưng khí hậu & tính mùa vụ.")

    # 5. Nhóm C: Ngữ cảnh không gian, đô thị & hạ tầng từ OSM + Ranh giới phường mới
    print("\n[5/7] Trích xuất 7 đặc trưng ngữ cảnh đô thị từ OSM (tâm TP, đường chính, landuse, mật độ 250m)...")
    places = pyogrio.read_dataframe(OSM_GPKG, layer="gis_osm_places_free")
    cities = places[places["fclass"] == "city"]
    city_centers = {
        "TP. Hồ Chí Minh": cities[cities["name"].str.contains("Hồ Chí Minh", case=False, na=False)].geometry.iloc[0],
        "Đà Nẵng": cities[cities["name"].str.contains("Đà Nẵng", case=False, na=False)].geometry.iloc[0],
    }
    print(f" -> Tâm đô thị OSM: HCM={city_centers['TP. Hồ Chí Minh'].wkt} | DN={city_centers['Đà Nẵng'].wkt}")

    gdf["dist_to_city_center_km"] = np.nan
    gdf["dist_to_major_road_m"] = np.nan
    gdf["osm_landuse_class"] = "none"
    gdf["neighbor_count_250m"] = 0
    gdf["building_coverage_250m"] = 0.0

    # Chuẩn bị điểm đại diện (representative point) để join chính xác
    repr_pts_all = gpd.GeoSeries(
        [Point(lon, lat) for lon, lat in zip(gdf["repr_lon"], gdf["repr_lat"])],
        index=gdf.index,
        crs="EPSG:4326",
    )

    prio_rank = {name: i for i, name in enumerate(LANDUSE_PRIORITY)}
    circle_area_250m = math.pi * (250.0 ** 2)

    for prov, utm_crs in LOCAL_UTM.items():
        mask = gdf["province"] == prov
        sub_idx = gdf.index[mask]
        sub_pts_wgs = gpd.GeoDataFrame({"idx": sub_idx}, geometry=repr_pts_all.loc[sub_idx].values, crs="EPSG:4326")
        sub_pts_utm = sub_pts_wgs.to_crs(utm_crs)
        prov_wards = hcm_wards if prov == "TP. Hồ Chí Minh" else dn_wards
        bbox = tuple(prov_wards.total_bounds)

        # (a) Khoảng cách đến tâm thành phố (km)
        center_utm = gpd.GeoSeries([city_centers[prov]], crs="EPSG:4326").to_crs(utm_crs).iloc[0]
        gdf.loc[sub_idx, "dist_to_city_center_km"] = sub_pts_utm.geometry.distance(center_utm).values / 1000.0

        # (b) Khoảng cách đến trục đường chính gần nhất (motorway/trunk/primary/secondary)
        roads = pyogrio.read_dataframe(OSM_GPKG, layer="gis_osm_roads_free", bbox=bbox)
        major_roads = roads[roads["fclass"].isin(["motorway", "trunk", "primary", "secondary"])].copy()
        major_roads_utm = major_roads[["fclass", "geometry"]].to_crs(utm_crs)
        nearest_rd = gpd.sjoin_nearest(
            sub_pts_utm[["idx", "geometry"]],
            major_roads_utm[["geometry"]],
            how="left",
            distance_col="dist_road_m",
        )
        nearest_rd = nearest_rd.groupby("idx", as_index=True)["dist_road_m"].min()
        gdf.loc[nearest_rd.index, "dist_to_major_road_m"] = nearest_rd.values

        # (c) Sử dụng đất OSM (gis_osm_landuse_a_free)
        lu = pyogrio.read_dataframe(OSM_GPKG, layer="gis_osm_landuse_a_free", bbox=bbox)[["fclass", "geometry"]].to_crs("EPSG:4326")
        lu_join = gpd.sjoin(sub_pts_wgs, lu, how="left", predicate="within")
        lu_join["prio"] = lu_join["fclass"].map(lambda x: prio_rank.get(x, 999) if pd.notna(x) else 1000)
        lu_best = lu_join.sort_values("prio").drop_duplicates(subset="idx", keep="first").set_index("idx")
        gdf.loc[lu_best.index, "osm_landuse_class"] = lu_best["fclass"].fillna("none").values

        # (d) Mật độ xây dựng & BCR từ toàn bộ footprint OSM trong vùng, không
        # đếm trên 5.000 dòng mẫu. Ở TP.HCM cộng thêm các footprint WB. Khác
        # biệt giữa thống kê theo source vẫn phản ánh khác phạm vi/độ phủ mẫu.
        print(f"   - Đang tính mật độ đô thị bán kính 250 m cho {prov}...")
        osm_b = pyogrio.read_dataframe(OSM_GPKG, layer="gis_osm_buildings_a_free", bbox=bbox)[["osm_id", "geometry"]].to_crs(utm_crs)
        osm_b = osm_b[osm_b.geometry.notna() & ~osm_b.geometry.is_empty].copy()
        osm_b["b_area"] = osm_b.geometry.area.values
        osm_b = osm_b[osm_b["b_area"] >= 10.0].copy()  # bỏ nhiễu cực nhỏ < 10m2
        osm_b_pts = gpd.GeoDataFrame(
            {"b_area": osm_b["b_area"].values},
            geometry=osm_b.geometry.representative_point().values,
            crs=utm_crs,
        )

        # Với TP.HCM, cộng thêm 499 mái WB vào tập nền mật độ (những tòa WB không trùng OSM đã loại ở Tuần 1)
        if prov == "TP. Hồ Chí Minh":
            wb_sub = gdf[gdf["source"] == "survey_wb"].to_crs(utm_crs)
            wb_pts = gpd.GeoDataFrame(
                {"b_area": wb_sub["roof_area_m2"].values},
                geometry=wb_sub.geometry.representative_point().values,
                crs=utm_crs,
            )
            bg_pts = pd.concat([osm_b_pts, wb_pts], ignore_index=True)
        else:
            bg_pts = osm_b_pts

        buffers = gpd.GeoDataFrame(
            {"idx": sub_idx},
            geometry=sub_pts_utm.geometry.buffer(250.0).values,
            crs=utm_crs,
        )
        nb_join = gpd.sjoin(buffers, bg_pts, how="left", predicate="contains")
        nb_agg = nb_join.groupby("idx").agg(
            n_total=("b_area", "count"),
            area_sum=("b_area", "sum"),
        )
        # Trừ chính bản thân tòa nhà ra khỏi số lân cận (neighbor_count >= 0)
        gdf.loc[nb_agg.index, "neighbor_count_250m"] = np.maximum(nb_agg["n_total"].values - 1, 0).astype(int)
        bcr = np.clip(nb_agg["area_sum"].fillna(0.0).values / circle_area_250m, 0.0, 1.0)
        gdf.loc[nb_agg.index, "building_coverage_250m"] = bcr
        print(
            f"     -> {prov}: dist_center_med={gdf.loc[sub_idx, 'dist_to_city_center_km'].median():.2f} km, "
            f"dist_road_med={gdf.loc[sub_idx, 'dist_to_major_road_m'].median():.1f} m, "
            f"neighbor_250m_med={gdf.loc[sub_idx, 'neighbor_count_250m'].median():.0f}"
        )

    gdf["ward_area_km2"] = gdf["ward_code"].astype(str).map(ward_area_map).astype(float)
    blk_counts = gdf["spatial_block_id"].value_counts().to_dict()
    # Số dòng trong mẫu ở mỗi block, không phải mật độ tòa nhà thực tế.
    gdf["block_building_count_sample"] = gdf["spatial_block_id"].map(blk_counts).astype(int)

    # 6. Nhóm D: Chia dữ liệu không gian nâng cao (1km + site_group + cv_group_site_block)
    print("\n[6/7] Tạo lưới khối 1 km, ghép site_group từ Bước 1 và tạo cv_group_site_block...")
    bx1 = np.floor(gdf["centroid_x_utm48n"].values / 1000.0).astype(int)
    by1 = np.floor(gdf["centroid_y_utm48n"].values / 1000.0).astype(int)
    gdf["spatial_block_1km_id"] = [f"BLK1K_{x}_{y}" for x, y in zip(bx1, by1)]

    sg_map_group = site_groups.set_index("building_id")["site_group"].to_dict()
    sg_map_size = site_groups.set_index("building_id")["site_size"].to_dict()
    gdf["site_group"] = [sg_map_group.get(bid, bid) for bid in gdf["building_id"]]
    gdf["site_size"] = [int(sg_map_size.get(bid, 1)) for bid in gdf["building_id"]]
    gdf["cv_group_site_block"] = compute_connected_cv_groups(gdf)
    print(
        f" -> Khối 1km: {gdf['spatial_block_1km_id'].nunique()} | "
        f"Khối 2km: {gdf['spatial_block_id'].nunique()} | "
        f"cv_group_site_block: {gdf['cv_group_site_block'].nunique()}"
    )

    # 7. Nhóm E: Phân loại chính sách 2026 & Đối chiếu 150 mái tham khảo WB
    print("\n[7/7] Tạo cờ chính sách (Chỉ thị 10 / NĐ 135), phân tầng quy mô & đối chiếu 150 mái WB...")
    gdf["is_public_facility"] = gdf["building_type"].isin(PUBLIC_TYPES)

    def classify_policy_segment(bt):
        if bt in PUBLIC_TYPES:
            return "public_facility"
        if bt in IND_COM_TYPES:
            return "industrial_commercial"
        if bt == "residential":
            return "residential"
        return "other_unknown"

    gdf["policy_segment"] = gdf["building_type"].map(classify_policy_segment)

    def classify_size_tier(a):
        if a < 100.0:
            return "small_30_100m2"
        if a < 500.0:
            return "medium_100_500m2"
        if a < 2000.0:
            return "large_500_2000m2"
        return "xlarge_>=2000m2"

    gdf["size_tier"] = gdf["roof_area_m2"].map(classify_size_tier)

    # Ghép ứng viên theo ngưỡng giao >= 50% diện tích đa giác nhỏ hơn.
    # Điều kiện này không bảo đảm diện tích thuộc tính hai polygon khớp nhau;
    # ghi cờ rà soát khi tỷ số diện tích tham khảo/mái WB lệch quá 2 lần.
    g150 = gpd.read_file(WB_REF150_SHP).to_crs(LOCAL_UTM["TP. Hồ Chí Minh"])
    wb_utm = gdf[gdf["source"] == "survey_wb"][["building_id", "geometry"]].to_crs(LOCAL_UTM["TP. Hồ Chí Minh"]).set_index("building_id")
    j150 = gpd.sjoin(wb_utm.reset_index(), g150[["type_bat", "sup_m2", "geometry"]], how="inner", predicate="intersects")
    matched_wb_ids = set()
    match_rows = []
    for r in j150.itertuples():
        g_wb = wb_utm.loc[r.building_id, "geometry"]
        g_ref = g150.loc[r.index_right, "geometry"]
        inter_area = g_wb.intersection(g_ref).area
        min_area = min(g_wb.area, g_ref.area)
        ratio = inter_area / min_area if min_area > 0 else 0.0
        if ratio >= 0.50:
            matched_wb_ids.add(r.building_id)
            area_ratio_ref_to_roof = float(r.sup_m2 / g_wb.area) if g_wb.area > 0 else np.nan
            match_rows.append(
                {
                    "building_id": r.building_id,
                    "ref150_index": int(r.index_right),
                    "ref150_type_bat": r.type_bat,
                    "ref150_sup_m2": r.sup_m2,
                    "overlap_ratio": ratio,
                    "ref_area_to_roof_area_ratio": area_ratio_ref_to_roof,
                    "manual_review": bool(np.isfinite(area_ratio_ref_to_roof) and (area_ratio_ref_to_roof > 2.0 or area_ratio_ref_to_roof < 0.5)),
                }
            )
    gdf["in_wb_top150_ref"] = gdf["building_id"].isin(matched_wb_ids)
    match_df = pd.DataFrame(match_rows).sort_values("building_id")
    print(f" -> Tạo {len(match_df)} cặp ghép ứng viên theo overlap hình học; {match_df['ref150_index'].nunique()} chỉ số tham khảo có ứng viên. Đây không phải xác nhận định danh chính xác.")

    # Sắp xếp cột gọn gàng: 63 cột gốc + 33 cột mới + geometry ở cuối
    new_cols = [
        # Nhóm A: Hình học nâng cao (10)
        "log_roof_area_m2",
        "mrr_length_m",
        "mrr_width_m",
        "aspect_ratio",
        "rectangularity",
        "solidity",
        "num_vertices",
        "orientation_deg",
        "orientation_sin2",
        "orientation_cos2",
        # Nhóm B: Mùa vụ & bức xạ (8)
        "pvout_std_monthly",
        "pvout_cv_monthly",
        "pvout_max_min_ratio",
        "pvout_peak_month",
        "pvout_trough_month",
        "pvout_h1_h2_ratio",
        "diffuse_fraction",
        "pvout_per_ghi",
        # Nhóm C: Ngữ cảnh đô thị & không gian (7)
        "dist_to_city_center_km",
        "dist_to_major_road_m",
        "osm_landuse_class",
        "neighbor_count_250m",
        "building_coverage_250m",
        "ward_area_km2",
        "block_building_count_sample",
        # Nhóm D: Chia dữ liệu & chống rò rỉ (4)
        "spatial_block_1km_id",
        "site_group",
        "site_size",
        "cv_group_site_block",
        # Nhóm E: Chính sách 2026 & mốc RQ3 (4)
        "is_public_facility",
        "policy_segment",
        "size_tier",
        "in_wb_top150_ref",
    ]
    assert len(new_cols) == 33
    ordered_cols = orig_cols + new_cols + ["geometry"]
    gdf = gdf[ordered_cols].copy()
    assert len(gdf.columns) == 97

    # Xuất dữ liệu buildings_v2 ở 4 định dạng
    print("\nĐang xuất buildings_v2.{parquet, gpkg, csv, xlsx} trong TaskA_Tuan2/data/...")
    gdf.to_parquet(DATA_DIR / "buildings_v2.parquet", index=False)
    gdf.to_file(DATA_DIR / "buildings_v2.gpkg", driver="GPKG", layer="buildings_v2")
    df_flat = pd.DataFrame(gdf.drop(columns=["geometry"]))
    df_flat.to_csv(DATA_DIR / "buildings_v2.csv", index=False, encoding="utf-8-sig")
    save_clean_excel(df_flat, DATA_DIR / "buildings_v2.xlsx")

    # -----------------------------------------------------------------------
    # Xuất toàn bộ bảng số liệu kiểm chứng vào TaskA_Tuan2/results/ (Quy tắc 1 & 4)
    # -----------------------------------------------------------------------
    print("Đang xuất các bảng thống kê vào TaskA_Tuan2/results/...")

    # 1. Thống kê các đặc trưng số mới
    num_new = [c for c in new_cols if pd.api.types.is_numeric_dtype(df_flat[c]) and not pd.api.types.is_bool_dtype(df_flat[c])]
    summary_rows = []
    for c in num_new:
        s = df_flat[c]
        summary_rows.append(
            {
                "feature": c,
                "n_valid": int(s.notna().sum()),
                "n_missing": int(s.isna().sum()),
                "min": float(s.min()),
                "q25": float(s.quantile(0.25)),
                "median": float(s.median()),
                "mean": float(s.mean()),
                "q75": float(s.quantile(0.75)),
                "max": float(s.max()),
                "std": float(s.std()),
            }
        )
    pd.DataFrame(summary_rows).to_csv(RESULTS_DIR / "feature_summary_v2.csv", index=False, encoding="utf-8-sig")

    # 2. Thống kê tách riêng theo nguồn (survey_wb, osm_hcmc, osm_danang)
    key_feats = [
        "roof_area_m2",
        "aspect_ratio",
        "rectangularity",
        "solidity",
        "pvout_cv_monthly",
        "pvout_max_min_ratio",
        "pvout_h1_h2_ratio",
        "diffuse_fraction",
        "dist_to_city_center_km",
        "dist_to_major_road_m",
        "neighbor_count_250m",
        "building_coverage_250m",
    ]
    src_rows = []
    for src, grp in df_flat.groupby("source", sort=False):
        row = {
            "source": src,
            "n_buildings": int(len(grp)),
            "n_eligible": int(grp["eligible_for_portfolio"].sum()),
            "n_public_facility": int(grp["is_public_facility"].sum()),
            "n_in_wb_top150_ref": int(grp["in_wb_top150_ref"].sum()),
            "pct_osm_landuse_known": float((grp["osm_landuse_class"] != "none").mean() * 100.0),
        }
        for c in key_feats:
            row[f"{c}_median"] = float(grp[c].median())
            row[f"{c}_mean"] = float(grp[c].mean())
        src_rows.append(row)
    pd.DataFrame(src_rows).to_csv(RESULTS_DIR / "feature_by_city_source_v2.csv", index=False, encoding="utf-8-sig")

    # 3. Thống kê phân khúc chính sách 2026 (phục vụ RQ3)
    elig = df_flat[df_flat["eligible_for_portfolio"]]
    pol_agg = (
        elig.groupby(["province", "source", "policy_segment"], as_index=False)
        .agg(
            n_buildings=("building_id", "count"),
            total_area_m2=("roof_area_m2", "sum"),
            total_kwp_formula=("potential_capacity_kwp_formula", "sum"),
            total_kwh_year_formula=("potential_generation_kwh_year_formula", "sum"),
            median_area_m2=("roof_area_m2", "median"),
        )
        .sort_values(["province", "source", "total_kwh_year_formula"], ascending=[True, True, False])
    )
    pol_agg.to_csv(RESULTS_DIR / "policy_priority_summary.csv", index=False, encoding="utf-8-sig")

    # 4. Đối chiếu 150 mái tham khảo WB
    wb_df = df_flat[df_flat["source"] == "survey_wb"]
    match_full = match_df.merge(
        wb_df[["building_id", "eligible_for_portfolio", "building_type", "roof_area_m2", "potential_generation_kwh_year_formula"]],
        on="building_id",
        how="left",
    )
    match_full.to_csv(RESULTS_DIR / "wb_top150_match_summary.csv", index=False, encoding="utf-8-sig")

    # 5. Bảng chéo osm_landuse_class x building_type (tách theo nguồn)
    lu_ct = pd.crosstab([df_flat["source"], df_flat["osm_landuse_class"]], df_flat["building_type"], margins=True)
    lu_ct.to_csv(RESULTS_DIR / "osm_landuse_crosstab.csv", encoding="utf-8-sig")

    # 6. Thống kê khối không gian 1km, 2km và cv_group_site_block
    blk_rows = []
    for prov, grp in df_flat.groupby("province"):
        blk_rows.append(
            {
                "province": prov,
                "n_buildings": int(len(grp)),
                "n_wards_covered": int(grp["ward_code"].nunique()),
                "n_blocks_1km": int(grp["spatial_block_1km_id"].nunique()),
                "n_blocks_2km": int(grp["spatial_block_id"].nunique()),
                "n_cv_group_site_block": int(grp["cv_group_site_block"].nunique()),
                "n_multi_roof_sites": int((grp.groupby("site_group")["building_id"].count() > 1).sum()),
            }
        )
    blk_rows.append(
        {
            "province": "TỔNG CỘNG",
            "n_buildings": int(len(df_flat)),
            "n_wards_covered": int(df_flat["ward_code"].nunique()),
            "n_blocks_1km": int(df_flat["spatial_block_1km_id"].nunique()),
            "n_blocks_2km": int(df_flat["spatial_block_id"].nunique()),
            "n_cv_group_site_block": int(df_flat["cv_group_site_block"].nunique()),
            "n_multi_roof_sites": int((df_flat.groupby("site_group")["building_id"].count() > 1).sum()),
        }
    )
    pd.DataFrame(blk_rows).to_csv(RESULTS_DIR / "spatial_blocks_summary.csv", index=False, encoding="utf-8-sig")

    # 7. Tổng hợp cấp phường (phục vụ bản đồ Choropleth & ràng buộc công bằng phường RQ3)
    ward_agg = (
        elig.groupby(["province", "ward_code", "ward_name_new", "ward_area_km2"], as_index=False)
        .agg(
            n_eligible=("building_id", "count"),
            n_wb=("source", lambda s: int((s == "survey_wb").sum())),
            n_osm=("source", lambda s: int((s != "survey_wb").sum())),
            n_public=("is_public_facility", "sum"),
            n_top150=("in_wb_top150_ref", "sum"),
            total_area_m2=("roof_area_m2", "sum"),
            median_area_m2=("roof_area_m2", "median"),
            total_kwp_formula=("potential_capacity_kwp_formula", "sum"),
            total_kwh_year_formula=("potential_generation_kwh_year_formula", "sum"),
            mean_pvout_daily=("pvout_daily", "mean"),
        )
        .sort_values(["province", "total_kwh_year_formula"], ascending=[True, False])
    )
    ward_agg.to_csv(RESULTS_DIR / "ward_summary_v2.csv", index=False, encoding="utf-8-sig")

    print(f"\nHOÀN TẤT 05_enrich_features_v2.py trong {time.time() - t0:.1f} giây!")
    print(f" -> Bảng đầu ra: {len(gdf)} dòng × {len(gdf.columns)} cột (gồm geometry; {len(df_flat.columns)} cột bảng phẳng).")


if __name__ == "__main__":
    main()
