"""
06_build_data_dictionary_v2.py
------------------------------
Task A - Tuần 2: Sinh tự động Từ điển biến và Tài liệu Schema cho buildings_v2 (97 cột).

Đầu ra (đúng Quy ước chung của nhóm - PDF trang 8):
- results/data_dictionary_buildings_v2.csv
- results/data_dictionary_buildings_v2.xlsx  (2 sheet: TuDien_Bien_v2, TomTat_NhomBien)
- docs/TuDien_Bien.md
- docs/data_schema.md

Kiểm tra tự động: báo lỗi ngay nếu danh sách cột thực tế của buildings_v2.parquet
không khớp 100% với từ điển.
"""

import io
import os
import zipfile
from pathlib import Path

import geopandas as gpd
import openpyxl
import pandas as pd
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

SRC_DIR = Path(__file__).resolve().parent
BASE_DIR = SRC_DIR.parent
DATA_DIR = BASE_DIR / "data"
RESULTS_DIR = BASE_DIR / "results"
DOCS_DIR = BASE_DIR / "docs"
DOCS_DIR.mkdir(parents=True, exist_ok=True)
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

WEEK1_ZIP = Path(os.environ.get("PRJ_ML_TASKA1_ZIP", BASE_DIR.parent / "TaskA_Tuan1_nop.zip")).expanduser().resolve()
V2_PARQUET = DATA_DIR / "buildings_v2.parquet"

# X chính cho RQ2 là hình học mái; các biến nắng/bức xạ và ngữ cảnh đô thị
# chỉ dùng ở mô hình mở rộng/độ nhạy vì có thể nhận diện thành phố hoặc trùng công thức Y.
TRANSFERABLE_FEATURES_RQ2 = [
    "roof_area_m2", "perimeter_m", "compactness",
    "log_roof_area_m2", "mrr_length_m", "mrr_width_m", "aspect_ratio",
    "rectangularity", "solidity", "num_vertices", "orientation_deg",
    "orientation_sin2", "orientation_cos2",
]
EXPLANATORY_ONLY_SHARED = {
    "pvout_daily", "ghi_daily", "dni_daily", "dif_daily", "gti_daily", "temp_c",
    "dist_to_major_road_m", "annual_pvout_kwh_kwp", "opta_deg", "pvout_m01", "pvout_m02", "pvout_m03",
    "pvout_m04", "pvout_m05", "pvout_m06", "pvout_m07", "pvout_m08",
    "pvout_m09", "pvout_m10", "pvout_m11", "pvout_m12", "pvout_std_monthly",
    "pvout_cv_monthly", "pvout_max_min_ratio", "pvout_peak_month",
    "pvout_trough_month", "pvout_h1_h2_ratio", "diffuse_fraction", "pvout_per_ghi",
    "dist_to_city_center_km", "osm_landuse_class", "neighbor_count_250m",
    "building_coverage_250m", "ward_area_km2", "size_tier",
    "block_building_count_sample", "building_type", "raw_tag",
}

# Metadata cho 33 cột mới của Tuần 2:
# (unit, group, source_origin, transferable_hcm_dn, rq_usage, meaning)
NEW_COL_META = {
    # Nhóm A: Hình học mái nâng cao (10)
    "log_roof_area_m2": (
        "ln(m²)",
        "Hình học (v2)",
        "Tính từ roof_area_m2",
        "Có (cả 2 TP)",
        "RQ1, RQ2",
        "Logarit tự nhiên của diện tích mái ln(roof_area_m2); giảm độ lệch phân bố cho hồi quy và cây quyết định",
    ),
    "mrr_length_m": (
        "m",
        "Hình học (v2)",
        "Hình học đa giác (UTM đúng)",
        "Có (cả 2 TP)",
        "RQ1, RQ2",
        "Chiều dài cạnh lớn hơn của hình chữ nhật bao nhỏ nhất (minimum rotated rectangle), tính ở UTM 48N (HCM) / 49N (Đà Nẵng)",
    ),
    "mrr_width_m": (
        "m",
        "Hình học (v2)",
        "Hình học đa giác (UTM đúng)",
        "Có (cả 2 TP)",
        "RQ1, RQ2",
        "Chiều rộng cạnh nhỏ hơn của hình chữ nhật bao nhỏ nhất, tính ở UTM chuẩn từng thành phố",
    ),
    "aspect_ratio": (
        "-",
        "Hình học (v2)",
        "Hình học đa giác (UTM đúng)",
        "Có (cả 2 TP)",
        "RQ1, RQ2",
        "Tỷ số dài/rộng = mrr_length_m / mrr_width_m (>= 1). Phân biệt nhà ống hẹp dài với nhà xưởng/khối vuông",
    ),
    "rectangularity": (
        "-",
        "Hình học (v2)",
        "Hình học đa giác (UTM đúng)",
        "Có (cả 2 TP)",
        "RQ1, RQ2, RQ3",
        "Độ vuông vức = roof_area_m2 / diện tích MRR, xấp xỉ (0; 1]; sai số tái chiếu EPSG:4326 có thể làm giá trị vượt 1 dưới 2e-5. Giá trị gần 1 cho thấy mái phẳng chữ nhật thuận lợi xếp dãy pin",
    ),
    "solidity": (
        "-",
        "Hình học (v2)",
        "Hình học đa giác (UTM đúng)",
        "Có (cả 2 TP)",
        "RQ1, RQ2",
        "Độ lồi = roof_area_m2 / diện tích bao lồi (convex hull), trong (0; 1]. Giá trị thấp biểu thị mái chữ L/U hoặc có giếng trời/khuyết",
    ),
    "num_vertices": (
        "đỉnh",
        "Hình học (v2)",
        "Hình học đa giác",
        "Có (cả 2 TP)",
        "RQ1, RQ2",
        "Tổng số đỉnh trên đường biên ngoài của đa giác mái; phản ánh mức độ phức tạp hình học",
    ),
    "orientation_deg": (
        "độ",
        "Hình học (v2)",
        "Hình học đa giác (UTM đúng)",
        "Có (cả 2 TP)",
        "RQ1, RQ2",
        "Góc phương vị trục dài nhất của mái so với trục Bắc theo chiều kim đồng hồ, trong [0; 180) độ (0° = Bắc-Nam, 90° = Đông-Tây)",
    ),
    "orientation_sin2": (
        "-",
        "Hình học (v2)",
        "Tính từ orientation_deg",
        "Có (cả 2 TP)",
        "RQ2",
        "sin(2 × orientation_rad): mã hóa tuần hoàn cho góc [0; 180) để mô hình ML không bị đứt gãy tại biên 0°/180°",
    ),
    "orientation_cos2": (
        "-",
        "Hình học (v2)",
        "Tính từ orientation_deg",
        "Có (cả 2 TP)",
        "RQ2",
        "cos(2 × orientation_rad): đi cặp cùng orientation_sin2 để biểu diễn hướng trục mái liên tục trong ML",
    ),
    # Nhóm B: Mùa vụ & bức xạ (8)
    "pvout_std_monthly": (
        "kWh/kWp/ngày",
        "Bức xạ & Mùa vụ (v2)",
        "Global Solar Atlas v2 (12 tháng)",
        "Có (cả 2 TP)",
        "RQ1, RQ2, RQ4",
        "Độ lệch chuẩn PVOUT trung bình ngày giữa 12 tháng; đo biên độ dao động sản lượng theo mùa",
    ),
    "pvout_cv_monthly": (
        "-",
        "Bức xạ & Mùa vụ (v2)",
        "Global Solar Atlas v2 (12 tháng)",
        "Có (cả 2 TP)",
        "RQ1, RQ2, RQ4",
        "Hệ số biến thiên mùa vụ = pvout_std_monthly / trung bình 12 tháng. Đà Nẵng cao hơn TP.HCM rõ rệt do mùa mưa bão miền Trung",
    ),
    "pvout_max_min_ratio": (
        "-",
        "Bức xạ & Mùa vụ (v2)",
        "Global Solar Atlas v2 (12 tháng)",
        "Có (cả 2 TP)",
        "RQ1, RQ2, RQ4",
        "Tỷ số giữa tháng PVOUT cao nhất và tháng PVOUT thấp nhất trong năm (max / min)",
    ),
    "pvout_peak_month": (
        "tháng (1–12)",
        "Bức xạ & Mùa vụ (v2)",
        "Global Solar Atlas v2 (12 tháng)",
        "Có (cả 2 TP)",
        "RQ1, RQ2",
        "Tháng đạt PVOUT trung bình ngày cao nhất trong năm (TP.HCM thường tháng 2–3; Đà Nẵng thường tháng 5)",
    ),
    "pvout_trough_month": (
        "tháng (1–12)",
        "Bức xạ & Mùa vụ (v2)",
        "Global Solar Atlas v2 (12 tháng)",
        "Có (cả 2 TP)",
        "RQ1, RQ2",
        "Tháng có PVOUT trung bình ngày thấp nhất trong năm (TP.HCM thường tháng 6–7; Đà Nẵng thường tháng 12)",
    ),
    "pvout_h1_h2_ratio": (
        "-",
        "Bức xạ & Mùa vụ (v2)",
        "Global Solar Atlas v2 (12 tháng)",
        "Có (cả 2 TP)",
        "RQ1, RQ2, RQ4",
        "Tỷ số PVOUT trung bình 6 tháng đầu năm (T1–T6) chia cho 6 tháng cuối năm (T7–T12)",
    ),
    "diffuse_fraction": (
        "-",
        "Bức xạ & Mùa vụ (v2)",
        "Global Solar Atlas v2",
        "Có (cả 2 TP)",
        "RQ1, RQ2",
        "Tỷ lệ bức xạ khuếch tán = dif_daily / ghi_daily; phản ánh mức độ che phủ mây trung bình năm",
    ),
    "pvout_per_ghi": (
        "(kWh/kWp)/(kWh/m²)",
        "Bức xạ & Mùa vụ (v2)",
        "Global Solar Atlas v2",
        "Có (cả 2 TP)",
        "RQ1, RQ2",
        "Hiệu suất chuyển đổi bức xạ ngang thành điện quang điện tại vị trí = pvout_daily / ghi_daily (phản ánh tác động nhiệt độ và góc nghiêng)",
    ),
    # Nhóm C: Ngữ cảnh đô thị & không gian (7)
    "dist_to_city_center_km": (
        "km",
        "Ngữ cảnh đô thị (v2)",
        "OSM gis_osm_places_free (UTM đúng)",
        "Có (cả 2 TP)",
        "RQ1, RQ2, RQ3",
        "Khoảng cách từ điểm đại diện tòa nhà đến tâm đô thị theo OSM (TP.HCM: 106,7166°E, 10,7737°N; Đà Nẵng: 108,2240°E, 16,0685°N)",
    ),
    "dist_to_major_road_m": (
        "m",
        "Ngữ cảnh đô thị (v2)",
        "OSM gis_osm_roads_free (UTM đúng)",
        "Có (cả 2 TP)",
        "RQ1, RQ2, RQ3",
        "Khoảng cách tới trục đường chính gần nhất (motorway, trunk, primary, secondary); đại diện khả năng tiếp cận thi công và lưới điện",
    ),
    "osm_landuse_class": (
        "-",
        "Ngữ cảnh đô thị (v2)",
        "OSM gis_osm_landuse_a_free",
        "Có (cả 2 TP)",
        "RQ1, RQ2, RQ3",
        "Loại sử dụng đất OSM chứa điểm đại diện công trình (residential, industrial, commercial, retail, park, ... hoặc 'none'). Bổ sung ngữ cảnh cho các tòa OSM thiếu tag building_type",
    ),
    "neighbor_count_250m": (
        "tòa",
        "Ngữ cảnh đô thị (v2)",
        "Toàn bộ footprint OSM + WB (UTM đúng)",
        "Có (cả 2 TP)",
        "RQ1, RQ2, RQ4",
        "Số công trình lân cận (>=10 m²) có điểm đại diện nằm trong bán kính 250 m (không tính bản thân tòa); phản ánh mật độ xây dựng và nguy cơ che bóng",
    ),
    "building_coverage_250m": (
        "-",
        "Ngữ cảnh đô thị (v2)",
        "Toàn bộ footprint OSM + WB (UTM đúng)",
        "Có (cả 2 TP)",
        "RQ1, RQ2, RQ4",
        "Tỷ lệ che phủ mái xây dựng (Building Coverage Ratio) trong bán kính 250 m = tổng diện tích mái / (π × 250²), cắt ngưỡng [0; 1]",
    ),
    "ward_area_km2": (
        "km²",
        "Ngữ cảnh đô thị (v2)",
        "GPKG phường mới (UTM đúng)",
        "Có (cả 2 TP)",
        "RQ2, RQ3",
        "Diện tích của phường/xã sau sáp nhập chứa tòa nhà, tính ở múi UTM chuẩn của từng thành phố",
    ),
    "block_building_count_sample": (
        "tòa",
        "Ngữ cảnh đô thị (v2)",
        "Tổng hợp theo spatial_block_id",
        "Phụ thuộc tỷ lệ mẫu (không khuyến nghị đưa vào X)",
        "RQ2",
        "Số công trình trong mẫu 5.000 tòa thuộc cùng ô lưới khối không gian 2 km (spatial_block_id); phụ thuộc tỷ lệ lấy mẫu, không khuyến nghị đưa vào ma trận X chuyển giao",
    ),
    # Nhóm D: Chia dữ liệu & chống rò rỉ (4)
    "spatial_block_1km_id": (
        "-",
        "Chia dữ liệu (v2)",
        "Tính từ centroid_x/y_utm48n",
        "Có (cả 2 TP)",
        "RQ2",
        "Mã ô lưới không gian 1 km × 1 km (BLK1K_x_y); dùng kiểm tra độ nhạy kích thước khối CV (1 km vs 2 km theo Quy tắc 3)",
    ),
    "site_group": (
        "-",
        "Chia dữ liệu (v2)",
        "Bước 1 results/site_groups.csv",
        "Có (WB gom cơ sở; OSM = building_id)",
        "RQ2",
        "Mã cơ sở gom các mái thuộc cùng một khu/nhà máy (WB: 55 cơ sở nhiều mái gồm 146 tòa; OSM: mỗi tòa 1 mã riêng)",
    ),
    "site_size": (
        "tòa",
        "Chia dữ liệu (v2)",
        "Bước 1 results/site_groups.csv",
        "Có (OSM = 1)",
        "RQ1, RQ2",
        "Số lượng mái nhà trong cùng cơ sở site_group (WB: 1–12; OSM: 1)",
    ),
    "cv_group_site_block": (
        "-",
        "Chia dữ liệu (v2)",
        "Connected components (khối 2 km + site_group)",
        "Có (cả 2 TP)",
        "RQ2",
        "Nhóm chia GroupKFold chống rò rỉ kép: đảm bảo cả mái cùng khối 2 km lẫn mái cùng cơ sở (site_group) luôn nằm chung một fold",
    ),
    # Nhóm E: Chính sách 2026 & mốc RQ3 (4)
    "is_public_facility": (
        "bool",
        "Chính sách & RQ3 (v2)",
        "Suy từ building_type",
        "Có (cả 2 TP; lưu ý OSM thiếu tag)",
        "RQ3, RQ4",
        "True nếu công trình thuộc nhóm công sở, giáo dục, y tế, văn hóa, thể thao công cộng (phục vụ ràng buộc công trình công theo Chỉ thị 10/CT-TTg & Công văn 7404/BCT-ĐL)",
    ),
    "policy_segment": (
        "-",
        "Chính sách & RQ3 (v2)",
        "Suy từ building_type",
        "Có (cả 2 TP; OSM nhiều other_unknown)",
        "RQ3, RQ4",
        "Phân khúc chính sách 2026: public_facility (Chỉ thị 10), industrial_commercial (NĐ 135/2024), residential, other_unknown",
    ),
    "size_tier": (
        "-",
        "Chính sách & RQ3 (v2)",
        "Phân ngưỡng roof_area_m2",
        "Có (cả 2 TP)",
        "RQ1, RQ3, RQ4",
        "Phân tầng quy mô diện tích mái: small_30_100m2 (<100), medium_100_500m2 [100;500), large_500_2000m2 [500;2000), xlarge_>=2000m2 (>=2000 m²)",
    ),
    "in_wb_top150_ref": (
        "bool",
        "Chính sách & RQ3 (v2)",
        "150 mai nha (tham khao).shp (WB)",
        "Chỉ WB TP.HCM (OSM luôn False)",
        "RQ3",
        "True nếu có cặp ứng viên theo giao hình học >= 50% diện tích polygon nhỏ hơn; không xác nhận định danh chính xác hoặc diện tích thuộc tính tương đương. Rà soát ref_area_to_roof_area_ratio/manual_review trước khi dùng làm mốc RQ3",
    ),
}


def infer_v1_transferability_and_rq(col, group):
    """Phân loại rõ cột v1 nào dùng được khi chuyển giao HCM <-> Đà Nẵng và phục vụ RQ nào."""
    if col in TRANSFERABLE_FEATURES_RQ2:
        return "X RQ2 cốt lõi", "RQ1, RQ2"
    if col in EXPLANATORY_ONLY_SHARED:
        return "Có ở cả 2 TP; chỉ giải thích/độ nhạy", "RQ1, RQ2, RQ4"
    if col in {"district_name", "ward_name_2017", "roof_type", "fragment_count", "is_fragment", "surveyor_excluded", "survey_note_uncertain"}:
        return "Chỉ WB TP.HCM", "RQ1, RQ3 (lọc WB)"
    if col in {"building_id", "source", "source_id"}:
        return "Định danh (không đưa vào X)", "Tất cả RQ"
    if col in {"province", "ward_code", "ward_name_new"}:
        return "Phân nhóm hành chính", "RQ2, RQ3"
    if col in {"spatial_block_id", "cv_group"}:
        return "Chia fold không gian", "RQ2"
    if col in {"centroid_x_utm48n", "centroid_y_utm48n", "centroid_lon", "centroid_lat", "repr_lon", "repr_lat"}:
        return "Tọa độ tuyệt đối (chỉ dùng GIS/khối, KHÔNG đưa vào X chuyển giao)", "Bản đồ, chia khối"
    if col == "eligible_for_portfolio":
        return "Cờ lọc mẫu đầu tư", "RQ1, RQ2, RQ3, RQ4"
    if col == "raster_missing":
        return "Cờ kiểm tra chất lượng", "RQ2"
    if "Nhãn" in group:
        return "Biến mục tiêu Y (KHÔNG đưa vào X)", "RQ1, RQ2, RQ3, RQ4"
    if col == "geometry":
        return "Hình học bản đồ (không đưa vào X)", "Bản đồ, GIS"
    if col in {"building_type", "raw_tag"}:
        return "Cả 2 TP (lưu ý 83–88% OSM unknown)", "RQ1, RQ2, RQ3"
    return "Có ở cả 2 TP; không mặc định đưa vào X", "RQ1, RQ2"


def infer_v1_origin(col, group):
    if "Bức xạ" in group or "Khí hậu" in group:
        return "Global Solar Atlas v2 (GeoTIFF)"
    if "Nhãn" in group:
        return "Công thức kỹ thuật (0,70 × 0,20 × diện tích × PVOUT)"
    if col in {"ward_code", "ward_name_new"}:
        return "GPKG phường sau sáp nhập 2025"
    if col in {"district_name", "ward_name_2017", "roof_type", "surveyor_excluded", "survey_note_uncertain", "fragment_count", "is_fragment"}:
        return "World Bank (Bước 1 rooftop_clean_v1)"
    if col in {"spatial_block_id", "cv_group"}:
        return "Lưới không gian 2 km (UTM 48N)"
    return "Hợp nhất WB (Bước 1) + OSM (Tuần 1)"


def format_example(val):
    if pd.isna(val):
        return ""
    if hasattr(val, "geom_type"):
        return f"{val.geom_type}(...)"
    if isinstance(val, float):
        return f"{val:.6g}"
    return str(val)


def save_dict_excel(dict_df, summary_df, out_path):
    wb = openpyxl.Workbook()

    # Sheet 1: TuDien_Bien_v2
    ws = wb.active
    ws.title = "TuDien_Bien_v2"
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    v2_fill = PatternFill(start_color="EAF4FF", end_color="EAF4FF", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=10)
    thin = Side(border_style="thin", color="D0D7DE")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    cols = list(dict_df.columns)
    ws.append(cols)
    for idx in range(1, len(cols) + 1):
        c = ws.cell(row=1, column=idx)
        c.fill = header_fill
        c.font = header_font
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = border

    for r_idx, row in enumerate(dict_df.itertuples(index=False), start=2):
        ws.append(list(row))
        is_v2 = row.version == "v2 (Tuần 2)"
        for c_idx in range(1, len(cols) + 1):
            cell = ws.cell(row=r_idx, column=c_idx)
            cell.border = border
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if is_v2:
                cell.fill = v2_fill

    ws.freeze_panes = "A2"
    widths = {
        "column": 34,
        "version": 13,
        "dtype": 11,
        "unit": 18,
        "group": 22,
        "source_origin": 30,
        "transferable_hcm_dn": 28,
        "rq_usage": 18,
        "meaning": 62,
        "example": 22,
        "n_missing": 11,
        "pct_missing": 12,
        "n_unique": 11,
    }
    for i, col in enumerate(cols, start=1):
        ws.column_dimensions[get_column_letter(i)].width = widths.get(col, 16)

    # Sheet 2: TomTat_NhomBien
    ws2 = wb.create_sheet("TomTat_NhomBien")
    s_cols = list(summary_df.columns)
    ws2.append(s_cols)
    for idx in range(1, len(s_cols) + 1):
        c = ws2.cell(row=1, column=idx)
        c.fill = header_fill
        c.font = header_font
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border = border
    for r_idx, row in enumerate(summary_df.itertuples(index=False), start=2):
        ws2.append(list(row))
        for c_idx in range(1, len(s_cols) + 1):
            cell = ws2.cell(row=r_idx, column=c_idx)
            cell.border = border
    ws2.freeze_panes = "A2"
    for i, col in enumerate(s_cols, start=1):
        ws2.column_dimensions[get_column_letter(i)].width = max(len(col) + 6, 18)

    wb.save(out_path)


def write_tudien_md(dict_df, summary_df, out_path):
    lines = [
        "# TỪ ĐIỂN BIẾN – `buildings_v2` (Task A – Tuần 2)",
        "",
        "- **Tập dữ liệu:** `data/buildings_v2.parquet` (GeoPackage: `.gpkg`; bảng phẳng bỏ `geometry`: `.csv`, `.xlsx`)",
        "- **Quy mô:** **5.000 công trình** (499 World Bank TP.HCM + 2.261 OSM TP.HCM + 2.240 OSM Đà Nẵng), **97 cột** (64 cột Tuần 1 + **33 cột bổ sung Tuần 2**).",
        "- **Khớp tự động:** Sinh trực tiếp từ `src/06_build_data_dictionary_v2.py`, kiểm tra khớp 100% với schema thực tế của `buildings_v2.parquet`.",
        "",
        "## 1. Tóm tắt số lượng biến theo nhóm",
        "",
        "| Nhóm biến | Số cột | Phiên bản | Số cột có thiếu > 0 |",
        "|---|---:|---|---:|",
    ]
    for r in summary_df.itertuples(index=False):
        lines.append(f"| {r.group} | {r.n_columns} | {r.versions} | {r.n_cols_with_missing} |")

    lines += [
        "",
        "## 2. Danh sách 33 biến bổ sung trong Tuần 2 (`v2`)",
        "",
        "| Tên cột | Kiểu | Đơn vị | Nhóm | Dùng chuyển giao HCM ↔ Đà Nẵng | Phục vụ RQ | Ý nghĩa | Thiếu |",
        "|---|---|---|---|---|---|---|---:|",
    ]
    v2_only = dict_df[dict_df["version"] == "v2 (Tuần 2)"]
    for r in v2_only.itertuples(index=False):
        lines.append(
            f"| `{r.column}` | `{r.dtype}` | {r.unit} | {r.group} | {r.transferable_hcm_dn} | {r.rq_usage} | {r.meaning} | {r.n_missing} |"
        )

    lines += [
        "",
        "## 3. Toàn bộ 64 biến kế thừa từ Tuần 1 (`v1`)",
        "",
        "| Tên cột | Kiểu | Đơn vị | Nhóm | Dùng chuyển giao HCM ↔ Đà Nẵng | Phục vụ RQ | Ý nghĩa | Thiếu |",
        "|---|---|---|---|---|---|---|---:|",
    ]
    v1_only = dict_df[dict_df["version"] == "v1 (Tuần 1)"]
    for r in v1_only.itertuples(index=False):
        lines.append(
            f"| `{r.column}` | `{r.dtype}` | {r.unit} | {r.group} | {r.transferable_hcm_dn} | {r.rq_usage} | {r.meaning} | {r.n_missing} |"
        )

    lines += [
        "",
        "## 4. Lưu ý bắt buộc cho Người B (ML) và Người C (Tối ưu hóa)",
        "",
        "1. **Không rò rỉ nhãn (Leakage guard):** Các cột thuộc nhóm `Nhãn (công thức)` (`usable_roof_area_m2`, `potential_capacity_kwp_formula`, `potential_generation_kwh_year_formula`, `generation_kwh_m01..12_formula`) là **biến mục tiêu Y hoặc hàm trực tiếp của Y**, tuyệt đối KHÔNG đưa vào ma trận đặc trưng đầu vào X.",
        "2. **Chuyển giao TP.HCM ↔ Đà Nẵng (RQ2):** `Có ở cả 2 TP` chỉ biểu thị mức độ sẵn có, không phải chỉ định đưa vào X. Dùng baseline hình học 13 biến trong `data_schema.md` §3.1 làm kết quả chính; 7 biến PVOUT/bức xạ/nhiệt độ/đường lớn chỉ đưa vào mô hình mở rộng và báo riêng. PVOUT là thừa số trực tiếp của nhãn sản lượng nên không dùng trong X chính. `neighbor_count_250m` dựa trên footprint OSM đầy đủ (cộng mái WB tại HCM), nhưng độ phủ nguồn khác nhau; `block_building_count_sample` phụ thuộc mẫu và không được dùng làm X. Không đưa tọa độ tuyệt đối hay nhãn/biến dẫn xuất trực tiếp từ mục tiêu vào X.",
        "3. **Chia tập kiểm định (Quy tắc 3):** Kết quả chính dùng `cv_group_site_block` (gom cả khối không gian 2 km lẫn cơ sở nhiều mái `site_group`) hoặc `spatial_block_id` (2 km) / `spatial_block_1km_id` (1 km) / `ward_code`. Chia ngẫu nhiên chỉ dùng để so sánh.",
        "4. **Lọc danh mục đầu tư (RQ3):** Luôn lọc `eligible_for_portfolio == True` (4.986 tòa: 485 WB + 2.261 OSM HCM + 2.240 OSM Đà Nẵng). Dùng `is_public_facility`, `policy_segment`, `ward_code` cho ràng buộc công bằng. Cờ `in_wb_top150_ref` chỉ là ứng viên ghép hình học; trước khi dùng làm mốc RQ3, Người C cần kiểm tra các dòng `manual_review == True` hoặc loại khỏi đối chiếu. Cụ thể BLD_030 đang True nhưng bị gắn cờ rà soát; không tính là đối chiếu đã xác minh.",
    ]
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_data_schema_md(gdf, dict_df, out_path):
    v2_features_x_transfer = TRANSFERABLE_FEATURES_RQ2

    lines = [
        "# DATA SCHEMA – `buildings_v2` (Task A – Tuần 2)",
        "",
        "## 1. Tổng quan tập dữ liệu",
        "",
        "- **Tên bảng chính:** `data/buildings_v2.parquet` (kèm `.gpkg`, `.csv`, `.xlsx`)",
        f"- **Số dòng:** **{len(gdf):,}** công trình (mỗi dòng = 1 tòa nhà duy nhất theo `building_id`).",
        f"- **Số cột:** **{len(gdf.columns)}** cột trong Parquet/GPKG (gồm `geometry`), **{len(gdf.columns) - 1}** cột trong CSV/XLSX.",
        "- **Phân bổ nguồn:** `survey_wb` = 499 tòa (485 eligible, 14 không eligible); `osm_hcmc` = 2.261 tòa; `osm_danang` = 2.240 tòa.",
        "- **Phạm vi địa lý (đã chốt của nhóm):** Sử dụng bản đồ phường/xã **sau sáp nhập 2025** (`HCMC_Wards_Clean.gpkg`, `DaNang_Wards_Clean.gpkg`) nhưng **chỉ phân tích địa bàn trước sáp nhập**:",
        "  - TP.HCM: 102 phường/xã (`id >= 26737`, loại Bình Dương cũ và Bà Rịa – Vũng Tàu cũ).",
        "  - Đà Nẵng: 15 phường/xã đất liền (`id <= 20332`, loại Quảng Nam cũ và Đặc khu Hoàng Sa).",
        "",
        "## 2. Hệ tọa độ (CRS) và Đơn vị đo",
        "",
        "- **Lưu trữ hình học (`geometry`, `centroid_lon/lat`, `repr_lon/lat`):** `EPSG:4326` (WGS 84, độ thập phân).",
        "- **Đo diện tích, chu vi, hình chữ nhật bao, hướng mái, khoảng cách, bán kính 250 m:** tính theo đúng múi UTM của từng thành phố:",
        "  - TP.HCM: **WGS 84 / UTM zone 48N (`EPSG:32648`)**, đơn vị mét.",
        "  - Đà Nẵng: **WGS 84 / UTM zone 49N (`EPSG:32649`)**, đơn vị mét.",
        "- **Lưới khối không gian (`spatial_block_id` 2 km, `spatial_block_1km_id` 1 km):** tính trên `centroid_x_utm48n`, `centroid_y_utm48n` để thống nhất một hệ mã lưới duy nhất toàn quốc.",
        "- **Lưu ý riêng về Đà Nẵng:** tọa độ EPSG:32648 trong các cột centroid dùng riêng để gán mã/chia nhóm lưới không gian chung; các phép đo hình học và khoảng cách của Đà Nẵng vẫn tính đúng trên EPSG:32649. Không diễn giải tọa độ lưới 32648 là tọa độ UTM địa phương của Đà Nẵng.",
        "",
        "## 3. Phân nhóm biến đề xuất cho Người B (ML) & Người C (Tối ưu hóa)",
        "",
        "### 3.1. X RQ2 chính: baseline hình học (13 biến)",
        "",
        f"Gồm **{len(v2_features_x_transfer)}** biến hình học, dùng làm baseline bắt buộc cho Người B khi dự đoán và chuyển giao. Nhãn `Có ở cả 2 TP` trong từ điển chỉ nói biến có mặt ở cả hai thành phố, không tự động có nghĩa là biến được đưa vào X chính.",
        "",
        "```python",
        "TRANSFERABLE_FEATURES = [",
    ]
    for col in v2_features_x_transfer:
        lines.append(f'    "{col}",')
    lines += [
        "]",
        "```",
        "",
        "### 3.1.1. Mô hình mở rộng 20 biến và giới hạn diễn giải",
        "",
        "Bảy biến có thể thêm vào baseline để làm mô hình mở rộng/độ nhạy là `pvout_daily`, `ghi_daily`, `dni_daily`, `dif_daily`, `gti_daily`, `temp_c`, `dist_to_major_road_m` (tổng cộng 20 biến ứng viên). Không gọi mô hình mở rộng là kết quả chính: dải `pvout_daily`/`ghi_daily` gần phân tách theo thành phố; PVOUT còn là thừa số trực tiếp trong nhãn sản lượng. Bắt buộc Người B báo cáo baseline hình học riêng, mô hình mở rộng riêng và sai số theo từng thành phố dưới spatial-block split.",
        "Nhãn trong bảng là công thức, không phải đo độc lập: `usable_roof_area_m2 = round(roof_area_m2 × 0.70, 2)`; `potential_capacity_kwp_formula = round(usable_roof_area_m2 × 0.20, 2)`; `annual_pvout_kwh_kwp = round(pvout_daily × 365, 1)`; `potential_generation_kwh_year_formula = round(potential_capacity_kwp_formula × annual_pvout_kwh_kwp, 1)`. Hệ số 70% diện tích mái dùng được và 0,20 kWp/m² là giả định kế thừa từ code Tuần 1; biểu thức xấp xỉ `0.14 × roof_area_m2 × pvout_daily × 365` trước các bước làm tròn. Nếu đưa diện tích và PVOUT vào X, mô hình có thể học lại công thức; R² cao không chứng minh dự báo điện thực tế.",
        "Các biến mùa vụ (`pvout_m01..m12`, `pvout_cv_monthly`, `pvout_max_min_ratio`, `pvout_peak_month`, `pvout_trough_month`, `pvout_h1_h2_ratio`, `pvout_std_monthly`), annual PVOUT, quy mô, diện tích phường và ngữ cảnh/mật độ đô thị chỉ dùng giải thích hoặc độ nhạy. CV mùa vụ hai thành phố không giao nhau trong dữ liệu hiện tại, nên không dùng nó làm tín hiệu phân loại thành phố.",
        "`neighbor_count_250m` được tính từ lớp footprint OSM toàn khu vực (cộng mái WB ở TP.HCM), không phải từ 5.000 dòng mẫu. Tuy nhiên, so sánh trực tiếp giữa các nguồn WB/OSM chịu khác biệt về phạm vi, loại và độ phủ dữ liệu; giữ biến này cho mô tả/độ nhạy. `block_building_count_sample` đếm số dòng của mẫu trong khối 2 km, phụ thuộc cách lấy mẫu và tuyệt đối không đưa vào X.",
        "",
        "### 3.2. Biến chia nhóm kiểm định không gian (RQ2)",
        "",
        "- `cv_group_site_block` *(khuyến nghị chính)*: gộp khối không gian 2 km và `site_group` (chống rò rỉ cả không gian lẫn cụm mái cùng cơ sở).",
        "- `spatial_block_id` (lưới 2 km) và `spatial_block_1km_id` (lưới 1 km): dùng kiểm tra độ nhạy kích thước khối.",
        "- `ward_code`: chia khối theo ranh giới phường/xã sau sáp nhập (111 phường có mẫu).",
        "",
        "### 3.3. Biến mục tiêu Y (nhãn công thức – KHÔNG đưa vào X)",
        "",
        "- `usable_roof_area_m2` = `round(roof_area_m2 × 0,70, 2)`; 70% là giả định diện tích mái có thể lắp đặt.",
        "- `potential_capacity_kwp_formula` = `round(usable_roof_area_m2 × 0,20, 2)` kWp; 0,20 kWp/m² là giả định mật độ công suất (xấp xỉ `0,14 × roof_area_m2` trước làm tròn).",
        "- `annual_pvout_kwh_kwp` = `round(pvout_daily × 365, 1)`; `potential_generation_kwh_year_formula` = `round(potential_capacity_kwp_formula × annual_pvout_kwh_kwp, 1)` kWh/năm.",
        "- `generation_kwh_m01_formula` .. `generation_kwh_m12_formula` (kWh/tháng).",
        "",
        "### 3.4. Biến ràng buộc và đối chiếu cho bài toán tối ưu (RQ3–RQ4)",
        "",
        "- Lọc ứng viên: `eligible_for_portfolio == True` (4.986 tòa; riêng tập WB có 485 tòa eligible và 3 tòa `survey_note_uncertain == True` cho phân tích độ nhạy).",
        "- Ràng buộc công bằng địa lý: `province`, `ward_code`, `ward_name_new`.",
        "- Ràng buộc công trình công & phân khúc chính sách: `is_public_facility`, `policy_segment`, `size_tier`.",
        "- Mốc đối chiếu: `in_wb_top150_ref` là các cặp ứng viên ghép theo giao hình học; không khẳng định độc lập hoặc chính xác tuyệt đối. Xem `wb_top150_match_summary.csv`, cột `ref_area_to_roof_area_ratio` và `manual_review` để rà soát chênh lệch diện tích.",
        "",
        "## 4. Các nâng cấp từ `buildings_v1` (Tuần 1) lên `buildings_v2` (Tuần 2)",
        "",
        "- Giữ nguyên 100% số dòng (5.000), thứ tự `building_id` và toàn bộ 64 cột gốc của `buildings_v1` (tương thích ngược hoàn toàn với code của Người B & Người C).",
        "- Bổ sung 33 đặc trưng mới chia làm 5 nhóm: Hình học mái nâng cao (10), Mùa vụ & bức xạ (8), Ngữ cảnh đô thị OSM & phường (7), Chia dữ liệu chống rò rỉ kép (4), Chính sách 2026 & mốc 150 mái WB (4).",
        "- Toàn bộ số liệu tổng hợp được truy vết về `results/*.csv` và không làm tròn trước khi vào bảng (Quy tắc 1 & 4).",
    ]
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    print("=" * 85)
    print("TASK A - TUẦN 2: TẠO TỪ ĐIỂN BIẾN & DATA SCHEMA (buildings_v2)")
    print("=" * 85)

    if not V2_PARQUET.exists():
        raise FileNotFoundError(f"Chưa có {V2_PARQUET}. Hãy chạy 05_enrich_features_v2.py trước.")

    gdf = gpd.read_parquet(V2_PARQUET)
    with zipfile.ZipFile(WEEK1_ZIP, "r") as z:
        members = {name.replace("\\", "/").casefold(): name for name in z.namelist()}
        member = "PrJ ML moi nhat/buoc2_features_buildings_v1/results/data_dictionary_buildings_v1.csv"
        key = member.replace("\\", "/").casefold()
        if key not in members:
            raise KeyError(f"Không tìm thấy {member} trong {WEEK1_ZIP}")
        v1_dict = pd.read_csv(io.BytesIO(z.read(members[key])))
    v1_meta = v1_dict.set_index("column").to_dict(orient="index")

    rows = []
    missing_meta = []
    for col in gdf.columns:
        s = gdf[col]
        n_miss = int(s.isna().sum())
        pct_miss = float(n_miss / len(gdf) * 100.0)
        if col == "geometry":
            n_uniq = int(len(gdf))
            ex = format_example(s.iloc[0])
            dtype_str = "geometry"
        else:
            n_uniq = int(s.nunique(dropna=True))
            first_valid = s.dropna().iloc[0] if s.notna().any() else None
            ex = format_example(first_valid)
            dtype_str = str(s.dtype)

        if col in NEW_COL_META:
            unit, group, origin, transf, rq, meaning = NEW_COL_META[col]
            version = "v2 (Tuần 2)"
        elif col in v1_meta:
            m = v1_meta[col]
            unit = m["unit"]
            group = m["group"]
            meaning = m["meaning"]
            origin = infer_v1_origin(col, group)
            transf, rq = infer_v1_transferability_and_rq(col, group)
            version = "v1 (Tuần 1)"
        else:
            missing_meta.append(col)
            continue

        # Keep the exact Week 1 formulas, explicit assumptions, and intermediate rounding.
        if col == "usable_roof_area_m2":
            meaning = "round(roof_area_m2 × 0,70, 2). Hệ số 70% là giả định tỷ lệ diện tích mái có thể lắp đặt, không phải kết quả đo riêng từng mái."
        elif col == "potential_capacity_kwp_formula":
            meaning = "round(usable_roof_area_m2 × 0,20, 2) kWp; 0,20 kWp/m² là giả định mật độ công suất. Xấp xỉ 0,14 × roof_area_m2 trước khi làm tròn trung gian. Nhãn công thức, không phải công suất đo."
        elif col == "annual_pvout_kwh_kwp":
            meaning = "round(pvout_daily × 365, 1); quy đổi suất phát điện riêng trung bình ngày từ Global Solar Atlas sang năm 365 ngày."
        elif col == "potential_generation_kwh_year_formula":
            meaning = "round(potential_capacity_kwp_formula × annual_pvout_kwh_kwp, 1). Nhãn công thức, không phải sản lượng điện đo thực tế; các giá trị trung gian đã được làm tròn."
        elif col.startswith("generation_kwh_m") and col.endswith("_formula"):
            meaning = "round(potential_capacity_kwp_formula × pvout_mXX × số ngày trong tháng, 1). Nhãn công thức, không phải sản lượng điện đo thực tế."

        # Nhãn trong từ điển phân biệt khả năng hiện diện ở hai thành phố với
        # việc có nên dùng làm X chuyển giao hay không.
        if col in TRANSFERABLE_FEATURES_RQ2:
            transf = "X RQ2 cốt lõi"
        elif col in EXPLANATORY_ONLY_SHARED:
            transf = "Có ở cả 2 TP; chỉ giải thích/độ nhạy"

        rows.append(
            {
                "column": col,
                "version": version,
                "dtype": dtype_str,
                "unit": unit,
                "group": group,
                "source_origin": origin,
                "transferable_hcm_dn": transf,
                "rq_usage": rq,
                "meaning": meaning,
                "example": ex,
                "n_missing": n_miss,
                "pct_missing": pct_miss,
                "n_unique": n_uniq,
            }
        )

    if missing_meta:
        raise ValueError(f"Có cột chưa có mô tả trong từ điển: {missing_meta}")

    dict_df = pd.DataFrame(rows)
    assert list(dict_df["column"]) == list(gdf.columns), "Danh sách cột không khớp 100%!"

    summary_df = (
        dict_df.groupby("group", as_index=False, sort=False)
        .agg(
            n_columns=("column", "count"),
            versions=("version", lambda s: ", ".join(sorted(set(s)))),
            n_cols_with_missing=("n_missing", lambda s: int((s > 0).sum())),
        )
    )

    dict_df.to_csv(RESULTS_DIR / "data_dictionary_buildings_v2.csv", index=False, encoding="utf-8-sig")
    save_dict_excel(dict_df, summary_df, RESULTS_DIR / "data_dictionary_buildings_v2.xlsx")
    write_tudien_md(dict_df, summary_df, DOCS_DIR / "TuDien_Bien.md")
    write_data_schema_md(gdf, dict_df, DOCS_DIR / "data_schema.md")

    print(f" -> Đã xác thực khớp 100%: {len(dict_df)} cột (64 v1 + 33 v2).")
    print(f" -> Đã xuất: results/data_dictionary_buildings_v2.{{csv,xlsx}}, docs/TuDien_Bien.md, docs/data_schema.md.")


if __name__ == "__main__":
    main()
