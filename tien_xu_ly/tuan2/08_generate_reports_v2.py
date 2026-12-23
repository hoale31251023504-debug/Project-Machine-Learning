"""
08_generate_reports_v2.py
-------------------------
Task A - Tuần 2: Sinh tự động các báo cáo nghiệm thu và đóng gói bàn giao:
1. results/features_v2_report.md  (Báo cáo Markdown chi tiết theo đúng cấu trúc đề tài)
2. BaoCao_TaskA_Tuan2.docx        (Báo cáo Microsoft Word đồng bộ định dạng với Tuần 1)
3. README.md                      (Hướng dẫn tổng thể thư mục TaskA_Tuan2)
4. CHAY_LAI_TUAN2.bat             (Batch script chạy lại toàn bộ pipeline Tuần 2)
"""

import io
import os
import time
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import pandas as pd

SRC_DIR = Path(__file__).resolve().parent
BASE_DIR = SRC_DIR.parent
DATA_DIR = BASE_DIR / "data"
RESULTS_DIR = BASE_DIR / "results"
MAPS_DIR = RESULTS_DIR / "maps"
DOCS_DIR = BASE_DIR / "docs"
ACCEPTANCE_SUMMARY = RESULTS_DIR / "acceptance_test_summary.csv"

ACCEPTANCE_LABELS = {
    "unique_ids_sources": "ID duy nhất và cấu trúc nguồn/thành phố",
    "columns_dictionary_consistency": "Đối chiếu cột CSV/Parquet/từ điển",
    "numeric_feature_completeness": "Độ đầy đủ các đặc trưng số",
    "geometry_recomputed_from_shapes": "Đối chiếu hình học tính lại từ geometry",
    "solar_seasonality_consistency": "Nhất quán bức xạ và mùa vụ",
    "wb_candidate_pairs_and_spatial_leakage": "Cặp WB ứng viên và rò rỉ không gian/cơ sở",
    "artifact_content_and_presence": "Nội dung và sự hiện diện của sản phẩm",
}


def acceptance_status_xml():
    if not ACCEPTANCE_SUMMARY.exists():
        intro = "Chưa có acceptance_test_summary.csv từ lần chạy thành công; không khẳng định trạng thái PASS."
        return intro, ""
    summary = pd.read_csv(ACCEPTANCE_SUMMARY)
    if len(summary) != len(ACCEPTANCE_LABELS) or not summary["status"].eq("PASS").all():
        intro = "Acceptance summary không đầy đủ hoặc có kiểm tra thất bại; xem acceptance_test_summary.csv và log lần chạy."
    else:
        intro = f"Acceptance test đã chạy thành công: {len(summary)}/{len(ACCEPTANCE_LABELS)} nhóm kiểm tra PASS."
    details = "".join(
        '<w:p><w:r><w:t>' + escape(ACCEPTANCE_LABELS.get(row.check, str(row.check)) + ": " + str(row.status)) + "</w:t></w:r></w:p>"
        for row in summary.itertuples(index=False)
    )
    return intro, details


def acceptance_status_markdown():
    if not ACCEPTANCE_SUMMARY.exists():
        return "Chưa có acceptance summary từ lần chạy thành công; không khẳng định trạng thái PASS.", ""
    summary = pd.read_csv(ACCEPTANCE_SUMMARY)
    intro = (
        f"Acceptance test đã chạy: {int(summary['status'].eq('PASS').sum())}/{len(ACCEPTANCE_LABELS)} nhóm PASS."
        if len(summary) == len(ACCEPTANCE_LABELS)
        else "Acceptance summary không đầy đủ; xem CSV và log lần chạy."
    )
    lines = "\n".join(
        f"- {ACCEPTANCE_LABELS.get(row.check, row.check)}: **{row.status}**"
        for row in summary.itertuples(index=False)
    )
    return intro, lines

OUT_MD = RESULTS_DIR / "features_v2_report.md"
OUT_DOCX = BASE_DIR / "BaoCao_TaskA_Tuan2.docx"
OUT_REVIEW_GUIDE_DOCX = BASE_DIR / "HUONG_DAN_REVIEW_TUAN2.docx"
OUT_README = BASE_DIR / "README.md"
OUT_BAT = BASE_DIR / "CHAY_LAI_TUAN2.bat"

FEATURE_SUMMARY_CSV = RESULTS_DIR / "feature_summary_v2.csv"
FEATURE_BY_SOURCE_CSV = RESULTS_DIR / "feature_by_city_source_v2.csv"
POLICY_SUMMARY_CSV = RESULTS_DIR / "policy_priority_summary.csv"
WARD_SUMMARY_CSV = RESULTS_DIR / "ward_summary_v2.csv"
BLOCKS_SUMMARY_CSV = RESULTS_DIR / "spatial_blocks_summary.csv"


def resolve_week1_docx() -> Path | None:
    """Tìm file BaoCao_TaskA_Tuan1.docx linh hoạt hoặc trích xuất từ TaskA_Tuan1_nop.zip."""
    env_dir = os.environ.get("PRJ_ML_RAW_DIR")
    if env_dir:
        p = Path(env_dir) / "BaoCao_TaskA_Tuan1.docx"
        if p.exists():
            return p
    candidates = [
        BASE_DIR.parent / "TaskA_Tuan1_nop" / "BaoCao_TaskA_Tuan1.docx",
        BASE_DIR.parent / "PrJ ML moi nhat" / "BaoCao_TaskA_Tuan1.docx",
        Path(r"C:\prj ML\BaoCao_TaskA_Tuan1.docx"),
    ]
    for c in candidates:
        if c.exists():
            return c

    configured_zip = os.environ.get("PRJ_ML_TASKA1_ZIP")
    zip_candidates = ([Path(configured_zip).expanduser()] if configured_zip else []) + [
        BASE_DIR.parent / "TaskA_Tuan1_nop.zip",
        BASE_DIR.parent / "PrJ ML moi nhat.zip",
        BASE_DIR.parent / "PrJ_ML_moi_nhat.zip",
    ]
    for zp in zip_candidates:
        if zp.exists():
            try:
                with zipfile.ZipFile(zp, "r") as z:
                    for member in z.namelist():
                        if member.lower().endswith("baocao_taska_tuan1.docx"):
                            extracted = BASE_DIR / ".cache_tuan1.docx"
                            extracted.write_bytes(z.read(member))
                            return extracted
            except Exception:
                pass
    return None


def build_markdown_report():
    feat_src = pd.read_csv(FEATURE_BY_SOURCE_CSV).set_index("source")
    wb_matches = pd.read_csv(RESULTS_DIR / "wb_top150_match_summary.csv")
    wb022 = wb_matches.loc[wb_matches["building_id"].eq("BLD_022")].iloc[0]
    wb030 = wb_matches.loc[wb_matches["building_id"].eq("BLD_030")].iloc[0]
    pol_sum = pd.read_csv(POLICY_SUMMARY_CSV)
    blk_sum = pd.read_csv(BLOCKS_SUMMARY_CSV).set_index("province")
    # Tính động CV mùa cho HCM và Đà Nẵng từ buildings_v2.parquet
    df_bld = pd.read_parquet(DATA_DIR / "buildings_v2.parquet")
    hcm_cv = df_bld[df_bld["province"] == "TP. Hồ Chí Minh"]["pvout_cv_monthly"].mean()
    dn_cv = df_bld[df_bld["province"] == "Đà Nẵng"]["pvout_cv_monthly"].mean()
    acceptance_intro, acceptance_details_md = acceptance_status_markdown()

    md = f"""# Báo cáo Tuần 2: Bổ sung đặc trưng, bản đồ, từ điển biến (`buildings_v2`)

**Đồ án:** *Which Roofs First?* – Ưu tiên đầu tư điện mặt trời mái nhà tại TP.HCM và Đà Nẵng dưới ràng buộc ngân sách và bất định  
**Phân công:** Người A (Dữ liệu 1) – Tuần 2: **"Bổ sung đặc trưng, bản đồ, từ điển biến"**  
**Tập dữ liệu đầu ra:** `data/buildings_v2.{{parquet, gpkg, csv, xlsx}}` (5.000 công trình; 97 cột trong Parquet/GPKG, 96 cột trong CSV/XLSX)  
**Thời điểm hoàn thành:** 19/11/2026 (trước cổng G3: 22/11/2026)  
**Tái lập:** Chạy `CHAY_LAI_TUAN2.bat` hoặc thực thi tuần tự:  
`python src/05_enrich_features_v2.py` &rarr; `python src/06_build_data_dictionary_v2.py` &rarr; `python src/07_build_maps_v2.py` &rarr; `python src/acceptance_test_v2.py` &rarr; `python src/08_generate_reports_v2.py`.

---

## 0. Bốn điều cần biết trước khi dùng `buildings_v2` (Gửi Người B & Người C)

1. **Tương thích ngược 100% với Tuần 1:** Bảng `buildings_v2` giữ nguyên vẹn 5.000 dòng, đúng thứ tự `building_id` và toàn bộ 64 cột của `buildings_v1`. Code hiện có của Người B (ML) và Người C (Tối ưu) chạy trên `buildings_v1` hoàn toàn chạy được trên `buildings_v2` mà không cần chỉnh sửa schema cũ.
2. **Nhãn là ước tính theo công thức với giả định và làm tròn trung gian:** `usable_roof_area_m2 = round(roof_area_m2 × 0,70, 2)`; `potential_capacity_kwp_formula = round(usable_roof_area_m2 × 0,20, 2)`; sản lượng năm dùng `round(potential_capacity_kwp_formula × round(pvout_daily × 365, 1), 1)`. Hai hệ số 70% và 0,20 kWp/m² kế thừa từ code Tuần 1 và là giả định, không phải số đo. Tuyệt đối **KHÔNG** đưa các biến nhãn `*_formula` vào ma trận đặc trưng đầu vào X.
3. **Đặc trưng mùa vụ dùng để giải thích, không dùng trong X RQ2 cốt lõi:** CV mùa vụ phân tách rõ hai thành phố (TP.HCM: {hcm_cv:.3f}; Đà Nẵng: {dn_cv:.3f}). Các biến mùa vụ được giữ cho RQ1/RQ4 và phân tích độ nhạy; không dùng để mô hình nhận diện thành phố trong đánh giá chuyển giao.
4. **Chống rò rỉ kép bằng `cv_group_site_block`:** Gom cả ô lưới không gian 2 km lẫn 55 cơ sở nhiều mái (`site_group` từ Bước 1, ví dụ Công ty may Huê Phong – SITE_190, 12 mái) vào cùng một thành phần liên thông ({blk_sum.loc['TỔNG CỘNG', 'n_cv_group_site_block']} nhóm). Điều này triệt tiêu hoàn toàn cả rò rỉ không gian (spatial autocorrelation) lẫn rò rỉ cơ sở (facility-level leakage) khi Người B chạy GroupKFold CV.

---

## 1. Chi tiết 33 đặc trưng mới bổ sung trong Tuần 2

Toàn bộ 33 đặc trưng mới được chia thành 5 nhóm chuyên biệt:

### 1.1. Nhóm A: Hình học mái nâng cao (10 cột)
Tính từ đa giác mái chiếu trên hệ tọa độ mét UTM chuẩn của từng thành phố (**EPSG:32648 cho TP.HCM; EPSG:32649 cho Đà Nẵng**):
- `log_roof_area_m2`: Logarit tự nhiên ln(roof_area_m2), kéo dải diện tích từ lệch dương nặng về phân bố gần chuẩn, hỗ trợ Linear Regression, MLP và giải quyết rủi ro ngoại lai mái siêu lớn.
- `mrr_length_m`, `mrr_width_m`: Chiều dài và chiều rộng của hình chữ nhật bao quanh nhỏ nhất (Minimum Rotated Rectangle - MRR).
- `aspect_ratio`: Tỷ số dài/rộng = length / width >= 1.0. Trung vị WB = {feat_src.loc['survey_wb', 'aspect_ratio_median']:.2f}; OSM TP.HCM = {feat_src.loc['osm_hcmc', 'aspect_ratio_median']:.2f}; OSM Đà Nẵng = {feat_src.loc['osm_danang', 'aspect_ratio_median']:.2f}.
- `rectangularity`: Độ vuông vức của mái = Area / Area_MRR, xấp xỉ (0; 1]; sai số tái chiếu EPSG:4326 có thể làm giá trị vượt 1 dưới 2e-5 (acceptance test đối chiếu độc lập với dung sai 3e-5). Trung vị: WB = {feat_src.loc['survey_wb', 'rectangularity_median']:.2f}, OSM TP.HCM = {feat_src.loc['osm_hcmc', 'rectangularity_median']:.2f}, OSM Đà Nẵng = {feat_src.loc['osm_danang', 'rectangularity_median']:.2f}.
- `solidity`: Độ lồi = Area / Area_ConvexHull trong (0; 1]. Phản ánh mái hình chữ L, U, hoặc có phần khuyết.
- `num_vertices`: Tổng số đỉnh trên chu vi đa giác ngoài của mái.
- `orientation_deg`: Góc phương vị của cạnh dài nhất so với hướng Bắc theo chiều kim đồng hồ, trong [0; 180) độ (0° = Bắc-Nam, 90° = Đông-Tây).
- `orientation_sin2`, `orientation_cos2`: Mã hóa tuần hoàn góc quay sin(2θ), cos(2θ) đảm bảo sin²(2θ) + cos²(2θ) = 1.0 không bị gián đoạn tại biên 0°/180° khi đưa vào mô hình ML.

### 1.2. Nhóm B: Bức xạ & Chu kỳ mùa vụ (8 cột)
Trích xuất từ 12 GeoTIFF tháng của Global Solar Atlas v2 (0 ô thiếu):
- `pvout_std_monthly`, `pvout_cv_monthly`: Độ lệch chuẩn và hệ số biến thiên sản lượng giữa 12 tháng.
- `pvout_max_min_ratio`: Tỷ số giữa tháng cực đại và tháng cực tiểu trong năm. Tại TP.HCM tỷ số này là {feat_src.loc['osm_hcmc', 'pvout_max_min_ratio_median']:.2f}; tại Đà Nẵng lên tới {feat_src.loc['osm_danang', 'pvout_max_min_ratio_median']:.2f} do tháng 12 có mưa dầm.
- `pvout_peak_month`, `pvout_trough_month`: Tháng đạt sản lượng cao nhất và thấp nhất.
- `pvout_h1_h2_ratio`: Tỷ số PVOUT trung bình 6 tháng đầu năm chia cho 6 tháng cuối năm.
- `diffuse_fraction`: Tỷ lệ bức xạ khuếch tán DIF / GHI (độ mây mù trung bình năm).
- `pvout_per_ghi`: Hiệu suất chuyển đổi quang điện tại vị trí PVOUT / GHI.

### 1.3. Nhóm C: Ngữ cảnh đô thị, hạ tầng & không gian (7 cột)
Trích xuất từ các lớp vector OSM Việt Nam và Ranh giới phường mới sau sáp nhập:
- `dist_to_city_center_km`: Khoảng cách tới tâm đô thị OSM (Trung vị: TP.HCM = {feat_src.loc['osm_hcmc', 'dist_to_city_center_km_median']:.2f} km; Đà Nẵng = {feat_src.loc['osm_danang', 'dist_to_city_center_km_median']:.2f} km).
- `dist_to_major_road_m`: Khoảng cách tới trục đường giao thông chính gần nhất (motorway, trunk, primary, secondary). Trung vị: TP.HCM = {feat_src.loc['osm_hcmc', 'dist_to_major_road_m_median']:.1f} m; Đà Nẵng = {feat_src.loc['osm_danang', 'dist_to_major_road_m_median']:.1f} m.
- `osm_landuse_class`: Sử dụng đất OSM chứa công trình (residential, industrial, commercial, retail, park, farmland...). Bổ sung ngữ cảnh phân vùng cho các tòa OSM thiếu tag loại công trình.
- `neighbor_count_250m`: Đếm từ lớp footprint OSM toàn khu vực (cộng mái WB tại TP.HCM), không phải từ 5.000 dòng mẫu. Khác biệt thống kê theo nguồn vẫn chịu ảnh hưởng của phạm vi và độ phủ dữ liệu; dùng cho mô tả/độ nhạy, không thuộc X RQ2 cốt lõi.
- `building_coverage_250m`: Tỷ lệ che phủ mái (Building Coverage Ratio) trong bán kính 250 m.
- `ward_area_km2`: Diện tích phường/xã sau sáp nhập chứa tòa nhà.
- `block_building_count_sample`: Số dòng mẫu thuộc cùng khối 2 km; phụ thuộc cách lấy mẫu, chỉ mô tả mật độ của mẫu, không phải mật độ thực.

### 1.4. Nhóm D: Phân chia tập dữ liệu & Chống rò rỉ kép (4 cột)
- `spatial_block_1km_id`: Ô lưới khối không gian 1 km × 1 km ({blk_sum.loc['TỔNG CỘNG', 'n_blocks_1km']} khối), phục vụ phân tích độ nhạy kích thước khối (1 km so với 2 km theo Quy tắc 3 trong PDF).
- `site_group`: Mã cơ sở kế thừa từ kết quả rà soát trùng lặp Bước 1 (site_groups.csv), gom 146 tòa World Bank thuộc 55 cơ sở có nhiều khối nhà (ví dụ Công ty may Huê Phong – SITE_190, 12 mái).
- `site_size`: Số lượng mái trong cùng cơ sở (1–12 ở WB; 1 ở OSM).
- `cv_group_site_block`: Mã nhóm chia GroupKFold CV hợp nhất bằng thuật toán Connected Components ({blk_sum.loc['TỔNG CỘNG', 'n_cv_group_site_block']} nhóm). Đảm bảo mái cùng khối không gian 2 km và mái cùng cơ sở luôn nằm chung fold.

### 1.5. Nhóm E: Phân khúc chính sách 2026 & Mốc đối chiếu RQ3 (4 cột)
- `is_public_facility`: Cờ Boolean xác định công trình công cộng (công sở, giáo dục, y tế, văn hóa, thể thao). Gồm **121 công trình eligible** (110 ở TP.HCM, 11 ở Đà Nẵng), phục vụ trực tiếp ràng buộc công trình công theo **Chỉ thị 10/CT-TTg** và **Công văn 7404/BCT-ĐL** trong RQ3.
- `policy_segment`: Phân khúc chính sách gồm 4 nhóm: `public_facility`, `industrial_commercial` (theo **Nghị định 135/2024/NĐ-CP**), `residential`, và `other_unknown`.
- `size_tier`: Tầng quy mô mái (`small_30_100m2`, `medium_100_500m2`, `large_500_2000m2`, `xlarge_>=2000m2`).
- `in_wb_top150_ref`: Cờ cho **ứng viên ghép hình học theo overlap**, không xác nhận định danh độc lập; không dùng như nhãn chuẩn để đánh giá ML. Kiểm tra `overlap_ratio`, `ref_area_to_roof_area_ratio` và `manual_review` trước khi sử dụng.

---

## 2. Thống kê so sánh giữa các nguồn trong `buildings_v2`

| Chỉ số thống kê (Trung vị / Tỷ lệ) | World Bank TP.HCM (`survey_wb`) | OSM TP.HCM (`osm_hcmc`) | OSM Đà Nẵng (`osm_danang`) |
|---|---:|---:|---:|
| **Số lượng công trình** | 499 | 2.261 | 2.240 |
| **Số công trình đủ điều kiện (Eligible)** | **485** | **2.261** | **2.240** |
| **Công trình công (Chỉ thị 10, eligible)** | **71** | **39** | **11** |
| **Công trình thuộc mốc 150 mái WB** | **150** | 0 | 0 |
| **Diện tích mái trung vị (m²)** | {feat_src.loc['survey_wb', 'roof_area_m2_median']:,.1f} | {feat_src.loc['osm_hcmc', 'roof_area_m2_median']:,.1f} | {feat_src.loc['osm_danang', 'roof_area_m2_median']:,.1f} |
| **Tỷ số dài/rộng (aspect_ratio)** | {feat_src.loc['survey_wb', 'aspect_ratio_median']:.2f} | {feat_src.loc['osm_hcmc', 'aspect_ratio_median']:.2f} | {feat_src.loc['osm_danang', 'aspect_ratio_median']:.2f} |
| **Độ vuông vức (rectangularity)** | {feat_src.loc['survey_wb', 'rectangularity_median']:.2f} | {feat_src.loc['osm_hcmc', 'rectangularity_median']:.2f} | {feat_src.loc['osm_danang', 'rectangularity_median']:.2f} |
| **Độ lồi mái (solidity)** | {feat_src.loc['survey_wb', 'solidity_median']:.2f} | {feat_src.loc['osm_hcmc', 'solidity_median']:.2f} | {feat_src.loc['osm_danang', 'solidity_median']:.2f} |
| **Hệ số biến thiên mùa vụ (pvout_cv)** | {feat_src.loc['survey_wb', 'pvout_cv_monthly_median']:.3f} | {feat_src.loc['osm_hcmc', 'pvout_cv_monthly_median']:.3f} | **{feat_src.loc['osm_danang', 'pvout_cv_monthly_median']:.3f}** |
| **Tỷ số tháng max/min (pvout_ratio)** | {feat_src.loc['survey_wb', 'pvout_max_min_ratio_median']:.2f} | {feat_src.loc['osm_hcmc', 'pvout_max_min_ratio_median']:.2f} | **{feat_src.loc['osm_danang', 'pvout_max_min_ratio_median']:.2f}** |
| **Tỷ lệ bức xạ khuếch tán (diffuse)** | {feat_src.loc['survey_wb', 'diffuse_fraction_median']:.3f} | {feat_src.loc['osm_hcmc', 'diffuse_fraction_median']:.3f} | {feat_src.loc['osm_danang', 'diffuse_fraction_median']:.3f} |
| **Cách tâm đô thị trung vị (km)** | {feat_src.loc['survey_wb', 'dist_to_city_center_km_median']:.2f} | {feat_src.loc['osm_hcmc', 'dist_to_city_center_km_median']:.2f} | {feat_src.loc['osm_danang', 'dist_to_city_center_km_median']:.2f} |
| **Cách đường chính trung vị (m)** | {feat_src.loc['survey_wb', 'dist_to_major_road_m_median']:.1f} | {feat_src.loc['osm_hcmc', 'dist_to_major_road_m_median']:.1f} | {feat_src.loc['osm_danang', 'dist_to_major_road_m_median']:.1f} |
| **Mật độ lân cận 250 m (tòa)** | {feat_src.loc['survey_wb', 'neighbor_count_250m_median']:.0f} | {feat_src.loc['osm_hcmc', 'neighbor_count_250m_median']:.0f} | {feat_src.loc['osm_danang', 'neighbor_count_250m_median']:.0f} |
| **Tỷ lệ có thông tin landuse OSM (%)** | {feat_src.loc['survey_wb', 'pct_osm_landuse_known']:.1f}% | {feat_src.loc['osm_hcmc', 'pct_osm_landuse_known']:.1f}% | {feat_src.loc['osm_danang', 'pct_osm_landuse_known']:.1f}% |

*(Toàn bộ các số liệu trên được truy vết từ file `results/feature_by_city_source_v2.csv` theo Quy tắc 1 & 4. Riêng tổng số is_public_facility tính cả 3 tòa WB không eligible trong feature_by_city_source_v2.csv là 74 tòa: 71 eligible + 3 non-eligible)*

---

## 3. Bộ bản đồ Tuần 2 (`results/maps/`)

Đã xuất đầy đủ 4 bản đồ tĩnh chất lượng cao (300 DPI, chuẩn hóa nhãn chỉ dẫn, la bàn hướng Bắc) và bản đồ tương tác Leaflet:

1. `map_01_hcmc_overview_blocks.png`: Toàn cảnh TP.HCM với 102 phường mới, phân bố 499 mái WB (phân tách 146 mái mốc 150 WB đủ điều kiện, 339 mái eligible khác, và 14 mái loại/phỏng đoán – trong đó có 4 mái thuộc mốc 150), 2.261 tòa OSM và 152 ô lưới khối 2 km.
2. `map_02_danang_overview_blocks.png`: Toàn cảnh 15 phường đất liền Đà Nẵng, hiển thị 2.240 công trình OSM phân theo 4 tầng quy mô mái trên nền màu bức xạ PVOUT của 94 khối không gian 2 km.
3. `map_03_ward_potential_choropleth.png`: Bản đồ Choropleth so sánh tổng sản lượng điện tiềm năng ước tính theo phường/xã sau sáp nhập ở cả 2 thành phố (kèm đường chỉ dẫn Top 3 phường cao nhất mỗi thành phố).
4. `map_04_policy_priority_map.png`: Bản đồ phân khúc chính sách 2026 nhấn mạnh vị trí các cơ quan công sở (Chỉ thị 10) và cụm công nghiệp–thương mại (Nghị định 135) tại TP.HCM và Đà Nẵng.
5. `ban_do_tuong_tac_tuan2.html`: Bản đồ tương tác HTML/Leaflet đa lớp, render mượt mà toàn bộ 5.000 công trình trên Canvas, cho phép chuyển đổi 3 chế độ tô màu, bật/tắt từng lớp và tra cứu thông tin chi tiết từng công trình. Cần Internet để tải Leaflet từ unpkg và tile nền ArcGIS.
6. `xem_ban_do_tuan2.html`: Trang thư viện xem nhanh cả 4 bản đồ tĩnh kèm liên kết mở bản đồ tương tác.

---

## 4. Hướng dẫn sử dụng cho Người B (Machine Learning) và Người C (Tối ưu hóa)

### 4.1. Hướng dẫn dành cho Người B (Mô hình hóa & Đánh giá)
- **Baseline hình học 13 biến là kết quả RQ2 chính và bắt buộc phải báo cáo:** `roof_area_m2`, `perimeter_m`, `compactness`, `log_roof_area_m2`, `mrr_length_m`, `mrr_width_m`, `aspect_ratio`, `rectangularity`, `solidity`, `num_vertices`, `orientation_deg`, `orientation_sin2`, `orientation_cos2`.
- **Bảy biến mở rộng để phân tích độ nhạy, không dùng làm kết quả chính:** `pvout_daily`, `ghi_daily`, `dni_daily`, `dif_daily`, `gti_daily`, `temp_c`, `dist_to_major_road_m`. Mô hình mở rộng 20 biến gồm 13 biến hình học cộng 7 biến này; phải trình bày tách biệt với baseline.
- **Cảnh báo nhãn công thức và tín hiệu thành phố:** nhãn sản lượng tính bằng công suất đã làm tròn × PVOUT năm đã làm tròn; trước làm tròn, biểu thức xấp xỉ `0.14 × roof_area_m2 × pvout_daily × 365`. Hệ số 0,14 là tích hai giả định của Tuần 1 (70% mái có thể lắp × 0,20 kWp/m²), không phải hằng số đo thực nghiệm. Đưa PVOUT cùng diện tích vào X cho phép mô hình học lại công thức, nên R² cao không phải bằng chứng dự báo độc lập. Dải PVOUT/GHI gần phân tách hai thành phố; phải báo cáo sai số theo thành phố, dùng spatial-block split và coi baseline hình học là bắt buộc. CV mùa vụ HCM {df_bld[df_bld['province'] == 'TP. Hồ Chí Minh']['pvout_cv_monthly'].min():.3f}–{df_bld[df_bld['province'] == 'TP. Hồ Chí Minh']['pvout_cv_monthly'].max():.3f}; Đà Nẵng {df_bld[df_bld['province'] == 'Đà Nẵng']['pvout_cv_monthly'].min():.3f}–{df_bld[df_bld['province'] == 'Đà Nẵng']['pvout_cv_monthly'].max():.3f}.
- **Các biến mùa vụ, annual PVOUT, `dist_to_city_center_km`, OSM/mật độ, `ward_area_km2`, `size_tier` và `block_building_count_sample`:** chỉ giải thích hoặc phân tích độ nhạy; không thuộc X chính.
- **Chia tập kiểm định (Quy tắc 3):**
  - Kết quả chính: Dùng `cv_group = df['cv_group_site_block']` với `GroupKFold(n_splits=5)` trên seeds 0–4.
  - Phân tích độ nhạy kích thước khối: So sánh giữa `spatial_block_id` (2 km) và `spatial_block_1km_id` (1 km).
  - Lưới khối chung dùng tọa độ EPSG:32648 cho cả hai thành phố; diện tích/khoảng cách ở Đà Nẵng vẫn dùng EPSG:32649. Tọa độ lưới 32648 của Đà Nẵng chỉ để chia nhóm, không phải UTM địa phương.
- **Tuyệt đối không đưa vào $X$:**
  - Nhãn: `potential_capacity_kwp_formula`, `potential_generation_kwh_year_formula`, `usable_roof_area_m2`, `generation_kwh_m01..12_formula`.
  - Các cột đặc thù của WB không có ở Đà Nẵng: `roof_type`, `district_name`, `ward_name_2017`, `in_wb_top150_ref`.
  - Tọa độ tuyệt đối (`centroid_x_utm48n`, `centroid_y_utm48n`, `centroid_lon`, `centroid_lat`, `repr_lon`, `repr_lat`) và `block_building_count_sample`: Chỉ dùng cho định vị GIS, vẽ bản đồ và phân chia khối không gian; KHÔNG đưa vào ma trận đặc trưng $X$ khi chuyển giao liên thành phố giữa TP.HCM và Đà Nẵng.

### 4.2. Hướng dẫn dành cho Người C (Tối ưu hóa danh mục & Bất định)
- **Lọc danh mục ứng viên:** Luôn lọc `df['eligible_for_portfolio'] == True` (4.986 công trình).
- **Ràng buộc công bằng địa lý (RQ3):** Nhóm theo `ward_code` (hoặc `district_name` nếu chỉ tối ưu trên WB). Dùng bảng tổng hợp `results/ward_summary_v2.csv` để xác định cận dưới số công trình tối thiểu cho mỗi phường/quận.
- **Ràng buộc công trình công (Chỉ thị 10):** Đặt điều kiện số công trình hoặc công suất tối thiểu cho nhóm `is_public_facility == True` (TP.HCM có 110 công trình, Đà Nẵng có 11 công trình).
- **Đối chiếu tham khảo:** Chỉ dùng ứng viên `in_wb_top150_ref == True` sau khi rà soát `manual_review`; BLD_030 hiện vẫn True nhưng bị gắn cờ, nên Người C phải kiểm tra hoặc loại khỏi mốc RQ3. Không gọi các cặp này là ground truth/benchmark định danh nếu chưa xác minh độc lập.
  - Đây chỉ là danh sách ứng viên ghép hình học, không phải ground truth định danh. BLD_022 có tỷ lệ diện tích tham khảo/mái = {wb022['ref_area_to_roof_area_ratio']:.3f} và overlap = {wb022['overlap_ratio']:.6f}; BLD_030 có tỷ lệ = {wb030['ref_area_to_roof_area_ratio']:.3f}, overlap = {wb030['overlap_ratio']:.6f}, `manual_review={str(wb030['manual_review']).lower()}`. BLD_030 cần rà soát thủ công; BLD_022 có diện tích gần khớp nhưng vẫn chỉ là ứng viên.

---

## 5. Bộ kiểm định nghiệm thu (`src/acceptance_test_v2.py`)

{acceptance_intro}
{acceptance_details_md}
"""
    OUT_MD.write_text(md, encoding="utf-8")
    print(f" -> Đã xuất: {OUT_MD.relative_to(BASE_DIR)}")


def build_word_document():
    """Build the Week 2 report using the section order and tables of the Week 1 report."""
    week1_docx_path = resolve_week1_docx()
    df = pd.read_parquet(DATA_DIR / "buildings_v2.parquet")
    sources = df["source"].value_counts().to_dict()
    cities = df["province"].value_counts().to_dict()
    matches = pd.read_csv(RESULTS_DIR / "wb_top150_match_summary.csv")
    bld022 = matches.loc[matches["building_id"].eq("BLD_022")].iloc[0]
    bld030 = matches.loc[matches["building_id"].eq("BLD_030")].iloc[0]
    cv_hcm = df.loc[df["province"].eq("TP. Hồ Chí Minh"), "pvout_cv_monthly"].mean()
    cv_dn = df.loc[df["province"].eq("Đà Nẵng"), "pvout_cv_monthly"].mean()
    rect_over1 = int((df["rectangularity"] > 1.0).sum())
    rect_max = float(df["rectangularity"].max())
    blocks = pd.read_csv(BLOCKS_SUMMARY_CSV).set_index("province")
    acceptance = pd.read_csv(ACCEPTANCE_SUMMARY) if ACCEPTANCE_SUMMARY.exists() else pd.DataFrame()
    acceptance_all_pass = not acceptance.empty and acceptance["status"].eq("PASS").all()

    def fmt_int(value):
        return f"{int(value):,}".replace(",", ".")

    def fmt_num(value, digits=3):
        return f"{float(value):,.{digits}f}".replace(",", "X").replace(".", ",").replace("X", ".")

    def p(text, style="Normal", centered=False):
        style_xml = f'<w:pStyle w:val="{style}"/>' if style else ""
        jc_xml = '<w:jc w:val="center"/>' if centered else ""
        return (
            f'<w:p><w:pPr>{style_xml}{jc_xml}</w:pPr><w:r><w:t xml:space="preserve">'
            f'{escape(str(text))}</w:t></w:r></w:p>'
        )

    def table(headers, rows):
        ncols = len(headers)
        widths = [9360 // ncols] * ncols
        widths[-1] += 9360 - sum(widths)

        def cell(value, width, is_header=False):
            shade = '<w:shd w:fill="D9EAF7"/>' if is_header else ""
            bold = "<w:b/>" if is_header else ""
            return (
                '<w:tc><w:tcPr><w:tcW w:w="' + str(width) + '" w:type="dxa"/>' + shade + '</w:tcPr>'
                '<w:p><w:r><w:rPr>' + bold + '<w:sz w:val="18"/></w:rPr><w:t xml:space="preserve">'
                + escape(str(value)) + '</w:t></w:r></w:p></w:tc>'
            )

        all_rows = [headers] + list(rows)
        tr_xml = "".join(
            '<w:tr>' + "".join(cell(value, widths[i], row_i == 0) for i, value in enumerate(row)) + '</w:tr>'
            for row_i, row in enumerate(all_rows)
        )
        borders = (
            '<w:tblBorders><w:top w:val="single" w:sz="4" w:color="7F8C8D"/>'
            '<w:left w:val="single" w:sz="4" w:color="7F8C8D"/>'
            '<w:bottom w:val="single" w:sz="4" w:color="7F8C8D"/>'
            '<w:right w:val="single" w:sz="4" w:color="7F8C8D"/>'
            '<w:insideH w:val="single" w:sz="4" w:color="B7C9D6"/>'
            '<w:insideV w:val="single" w:sz="4" w:color="B7C9D6"/></w:tblBorders>'
        )
        grid = ''.join(f'<w:gridCol w:w="{width}"/>' for width in widths)
        return f'<w:tbl><w:tblPr><w:tblW w:w="9360" w:type="dxa"/>{borders}</w:tblPr><w:tblGrid>{grid}</w:tblGrid>{tr_xml}</w:tbl>'

    parts = [
        p("BÁO CÁO CÔNG VIỆC – NGƯỜI A, TUẦN 2", "Title", True),
        p("Đồ án Machine Learning: Ưu tiên đầu tư điện mặt trời mái nhà tại TP.HCM và Đà Nẵng dưới ràng buộc ngân sách và bất định", centered=True),
        p("Ngày cập nhật: 19/11/2026", centered=True),
        p("1. Nhiệm vụ", "Heading1"),
        p("Theo kế hoạch 4 tuần của nhóm (cổng G3), Người A trong tuần 2 phụ trách bổ sung đặc trưng, bản đồ và từ điển biến cho buildings_v2. Công việc tiếp tục dùng phạm vi địa lý đã chốt: bản đồ phường/xã sau sáp nhập 2025 nhưng chỉ phân tích địa bàn TP.HCM và Đà Nẵng trước sáp nhập; không mở rộng sang Bình Dương cũ, Bà Rịa – Vũng Tàu cũ hoặc Quảng Nam cũ."),
        p("2. Dữ liệu sử dụng", "Heading1"),
        table(["Dữ liệu", "Nguồn", "Dùng để làm gì"], [
            ["buildings_v1.parquet và site_groups.csv", "TaskA_Tuan1_nop.zip", "Kế thừa 5.000 tòa, 64 cột gốc và mã nhóm cơ sở; không sửa sản phẩm Tuần 1."],
            ["Ranh giới phường/xã TP.HCM và Đà Nẵng", "HCMC_Wards_Clean (1).gpkg; DaNang_Wards_Clean.gpkg", "Gán phường mới và giữ phạm vi trước sáp nhập theo thống nhất của nhóm."],
            ["OSM Việt Nam, vietnam.gpkg", "Geofabrik; OpenStreetMap contributors, ODbL; bản 06/11/2026 theo báo cáo Tuần 1", "Đo khoảng cách đường, landuse và mật độ từ footprint OSM toàn khu vực."],
            ["150 mái tham khảo", "pv-solar-data/du lieu ban do/150 mai nha (tham khao).shp", "Ghép các cặp ứng viên hình học để Người C rà soát; không xem là nhãn định danh đã xác minh."],
            ["PVOUT, GHI, DNI, DIF, GTI, nhiệt độ và PVOUT tháng", "Global Solar Atlas v2 (Solargis / World Bank, CC BY 4.0), kế thừa từ buildings_v1; Tuần 2 không trích raster lại", "Bổ sung đặc trưng bức xạ và mùa vụ; giữ riêng khỏi baseline RQ2 chính."],
        ]),
        p("3. Những việc đã làm", "Heading1"),
        p("3.1. Tạo buildings_v2", "Heading2"),
        p("Giữ nguyên 5.000 dòng và 64 cột gốc; bổ sung 33 cột chia thành 5 nhóm: hình học mái (10), bức xạ/mùa vụ (8), ngữ cảnh đô thị (7), chia khối và cơ sở để chống rò rỉ (4), phân khúc chính sách và ứng viên WB (4). Xuất Parquet, GeoPackage, CSV và Excel."),
        p("3.2. Từ điển, bản đồ và kiểm tra", "Heading2"),
        p("Sinh từ điển 97 cột và data_schema.md; xuất 4 bản đồ PNG 300 DPI cùng bản đồ Leaflet và trang xem nhanh. Acceptance test kiểm tra ID/nguồn, schema, dữ liệu thiếu, tính toán hình học, mùa vụ, ghép WB/chia fold và sản phẩm đầu ra."),
        p("3.3. Hướng dẫn cho Người B và Người C", "Heading2"),
        p("Đề xuất baseline RQ2 bắt buộc cho Người B gồm 13 biến hình học. Mô hình mở rộng 20 biến chỉ dùng độ nhạy, không thay thế kết quả baseline. Người C cần rà soát các cặp WB được gắn manual_review trước khi dùng làm mốc RQ3."),
        p("4. Kết quả chính", "Heading1"),
        table(["Chỉ số", "Kết quả"], [
            ["Bảng buildings_v2", f"{fmt_int(len(df))} tòa; {len(df.columns)} cột trong Parquet/GPKG; {len(df.columns)-1} cột phẳng."],
            ["Phân bố nguồn", f"World Bank {fmt_int(sources.get('survey_wb', 0))}; OSM TP.HCM {fmt_int(sources.get('osm_hcmc', 0))}; OSM Đà Nẵng {fmt_int(sources.get('osm_danang', 0))}."],
            ["Đặc trưng mùa vụ", f"PVOUT CV trung bình: TP.HCM {fmt_num(cv_hcm)}; Đà Nẵng {fmt_num(cv_dn)}. Khác biệt này là tín hiệu thành phố, không dùng trong X chính."],
            ["Khối không gian và chia fold", f"{blocks.loc['TỔNG CỘNG', 'n_blocks_2km']} khối 2 km; {blocks.loc['TỔNG CỘNG', 'n_cv_group_site_block']} nhóm CV gộp khối/cơ sở."],
            ["rectangularity", f"{rect_over1} dòng lớn hơn 1; lớn nhất {fmt_num(rect_max, 7)}. Acceptance test đối chiếu độc lập với dung sai tái chiếu 3e-5."],
            ["Cặp WB ứng viên", f"{fmt_int(len(matches))} cặp overlap. BLD_022 tỷ lệ diện tích tham khảo/mái {fmt_num(bld022['ref_area_to_roof_area_ratio'])}; BLD_030 {fmt_num(bld030['ref_area_to_roof_area_ratio'])}, manual_review={str(bld030['manual_review']).lower()}."],
            ["Acceptance test", f"{int(acceptance['status'].eq('PASS').sum())}/{len(acceptance)} nhóm PASS." if not acceptance.empty else "Chưa có kết quả acceptance test."],
        ]),
        p("5. Mô tả các file nộp", "Heading1"),
        table(["File / thư mục", "Nội dung"], [
            ["data/buildings_v2.*", "Bảng dữ liệu chính ở Parquet, GPKG, CSV, Excel."],
            ["results/maps/", "4 bản đồ PNG 300 DPI, bản đồ HTML tương tác và trang xem nhanh."],
            ["results/*.csv", "Thống kê đặc trưng, theo nguồn/thành phố, chính sách, phường, khối, cặp WB và acceptance summary."],
            ["docs/ và results/data_dictionary_buildings_v2.*", "Data schema và từ điển biến đồng bộ với bảng dữ liệu."],
            ["src/, requirements.txt, CHAY_LAI_TUAN2.bat, README.md", "Mã pipeline, thư viện cần cài và hướng dẫn dữ liệu đầu vào/cách chạy lại."],
            ["BaoCao_TaskA_Tuan2.docx", "Báo cáo công việc Tuần 2 này."],
            ["HUONG_DAN_REVIEW_TUAN2.docx", "Hướng dẫn kiểm tra từng sản phẩm trong gói theo từng bước."],
        ]),
        p("6. Hạn chế và việc nhóm cần lưu ý", "Heading1"),
        p("Nhãn trong bảng là ước tính theo công thức, không phải sản lượng đo thực tế: usable_roof_area_m2 = round(roof_area_m2 × 0,70, 2); potential_capacity_kwp_formula = round(usable_roof_area_m2 × 0,20, 2); annual_pvout_kwh_kwp = round(pvout_daily × 365, 1); potential_generation_kwh_year_formula = round(potential_capacity_kwp_formula × annual_pvout_kwh_kwp, 1). Hệ số 70% và 0,20 kWp/m² là giả định từ code Tuần 1; công thức xấp xỉ 0,14 × roof_area_m2 × pvout_daily × 365 trước làm tròn. PVOUT và diện tích xuất hiện trực tiếp trong nhãn, nên R² cao từ mô hình dùng các biến này không chứng minh dự báo độc lập. Người B cần báo cáo baseline 13 biến hình học, dùng spatial-block split làm kết quả chính và báo sai số riêng theo thành phố. Mô hình 20 biến có PVOUT/bức xạ chỉ là phân tích độ nhạy."),
        p("Dữ liệu OSM có độ phủ và cách lấy mẫu khác nhau giữa nguồn và thành phố. neighbor_count_250m và block_building_count_sample có thể phản ánh độ phủ/cách lấy mẫu, không chỉ mật độ thật; cần giải thích giới hạn hoặc loại khỏi X."),
        p(f"Cờ in_wb_top150_ref là ghép ứng viên theo overlap, không xác nhận cùng một mái. BLD_030 vẫn True nhưng manual_review=True và tỷ lệ diện tích lệch {bld030['ref_area_to_roof_area_ratio']:.3f}; Người C cần kiểm tra hoặc loại khỏi đối chiếu RQ3. BLD_022 gần khớp diện tích ({bld022['ref_area_to_roof_area_ratio']:.3f}) nhưng vẫn chỉ là ứng viên."),
        p(f"Do geometry được lưu ở EPSG:4326 rồi chiếu lại, rectangularity có {rect_over1} giá trị hơi lớn hơn 1 (max {rect_max:.7f}); đây là sai số số học dưới 2e-5, được acceptance test chấp nhận với dung sai 3e-5. Nếu cần giới hạn miền cho mô hình, Người B có thể chặn giá trị ở 1 trong pipeline huấn luyện và ghi rõ bước đó."),
        p("Lưới chia khối dùng tọa độ EPSG:32648 chung để có mã lưới thống nhất; tọa độ này ở Đà Nẵng chỉ dùng để chia nhóm. Các phép đo hình học và khoảng cách của Đà Nẵng vẫn dùng UTM 49N (EPSG:32649). Bản đồ Leaflet cần Internet; bản đồ PNG dùng được ngoại tuyến."),
        p("Để chạy lại trên máy khác cần cài requirements.txt, có TaskA_Tuan1_nop.zip và các tệp ranh giới, OSM, WB theo README; Tuần 2 không đóng gói các dữ liệu thô dung lượng lớn. Chưa chạy mô hình RQ2, tối ưu danh mục RQ3 hoặc phân tích bất định RQ4 trong phạm vi báo cáo Tuần 2."),
    ]

    if not acceptance.empty:
        parts += [p("Chi tiết acceptance test", "Heading2"), table(["Kiểm tra", "Trạng thái", "Chi tiết"], [
            [row.check, row.status, row.detail] for row in acceptance.itertuples(index=False)
        ])]

    body_xml = "\n".join(parts)
    if week1_docx_path and week1_docx_path.exists():
        with zipfile.ZipFile(week1_docx_path, "r") as z_in:
            template_xml = z_in.read("word/document.xml").decode("utf-8")
            sect_start = template_xml.rfind("<w:sectPr")
            sect_xml = template_xml[sect_start:template_xml.rfind("</w:body>")] if sect_start != -1 else ""
            full_doc_xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
                'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                f'<w:body>{body_xml}{sect_xml}</w:body></w:document>'
            )
            with zipfile.ZipFile(OUT_DOCX, "w", compression=zipfile.ZIP_DEFLATED) as z_out:
                for item in z_in.infolist():
                    z_out.writestr(item, full_doc_xml.encode("utf-8") if item.filename == "word/document.xml" else z_in.read(item.filename))
    else:
        raise FileNotFoundError("Không tìm thấy BaoCao_TaskA_Tuan1.docx để dùng styles và cấu trúc báo cáo mẫu.")
    cached_template = BASE_DIR / ".cache_tuan1.docx"
    if cached_template.exists():
        cached_template.unlink()
    print(f" -> Đã xuất: {OUT_DOCX.relative_to(BASE_DIR)}")


def build_review_guide_docx():
    """Create a beginner-friendly DOCX checklist for reviewing the Week 2 package."""
    template = resolve_week1_docx()
    if not template or not template.exists():
        raise FileNotFoundError("Cần TaskA_Tuan1_nop.zip hoặc BaoCao_TaskA_Tuan1.docx để giữ cùng bộ styles Word.")

    def para(text, style="Normal", centered=False):
        style_xml = f'<w:pStyle w:val="{style}"/>' if style else ""
        jc_xml = '<w:jc w:val="center"/>' if centered else ""
        return f'<w:p><w:pPr>{style_xml}{jc_xml}</w:pPr><w:r><w:t xml:space="preserve">{escape(str(text))}</w:t></w:r></w:p>'

    def table(headers, rows):
        n = len(headers)
        widths = [9360 // n] * n
        widths[-1] += 9360 - sum(widths)

        def cell(value, width, header=False):
            shade = '<w:shd w:fill="D9EAF7"/>' if header else ""
            bold = '<w:b/>' if header else ""
            return f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/>{shade}</w:tcPr><w:p><w:r><w:rPr>{bold}<w:sz w:val="18"/></w:rPr><w:t xml:space="preserve">{escape(str(value))}</w:t></w:r></w:p></w:tc>'

        tr = "".join('<w:tr>' + "".join(cell(v, widths[i], ri == 0) for i, v in enumerate(row)) + '</w:tr>' for ri, row in enumerate([headers] + list(rows)))
        borders = '<w:tblBorders><w:top w:val="single" w:sz="4" w:color="7F8C8D"/><w:left w:val="single" w:sz="4" w:color="7F8C8D"/><w:bottom w:val="single" w:sz="4" w:color="7F8C8D"/><w:right w:val="single" w:sz="4" w:color="7F8C8D"/><w:insideH w:val="single" w:sz="4" w:color="B7C9D6"/><w:insideV w:val="single" w:sz="4" w:color="B7C9D6"/></w:tblBorders>'
        grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in widths)
        return f'<w:tbl><w:tblPr><w:tblW w:w="9360" w:type="dxa"/>{borders}</w:tblPr><w:tblGrid>{grid}</w:tblGrid>{tr}</w:tbl>'

    parts = [
        para("HƯỚNG DẪN REVIEW GÓI TASK A – TUẦN 2", "Title", True),
        para("Làm theo thứ tự dưới đây. Mở thư mục đã giải nén có README.md; giữ nguyên ZIP gốc để có thể quay lại.", centered=True),
        para("1. Kiểm tra gói ZIP", "Heading1"),
        para("Giải nén TaskA_Tuan2.zip vào một thư mục riêng. Mở thư mục TaskA_Tuan2 bên trong và kiểm tra có README.md, requirements.txt, BaoCao_TaskA_Tuan2.docx, data, docs, results và src. ZIP hiện không chứa __pycache__."),
        para("2. Đọc báo cáo trước", "Heading1"),
        para("Mở BaoCao_TaskA_Tuan2.docx bằng Word. Báo cáo nên có sáu phần: nhiệm vụ, dữ liệu, việc đã làm, kết quả, file nộp và hạn chế. Xác nhận phạm vi chỉ gồm địa bàn TP.HCM và Đà Nẵng trước sáp nhập. Báo cáo cần nói rõ tuần này làm dữ liệu/bản đồ/từ điển; chưa chạy mô hình RQ2, tối ưu RQ3 hoặc bất định RQ4."),
        para("3. Kiểm tra bảng dữ liệu", "Heading1"),
        table(["Mở file", "Cách xem nhanh", "Điều cần khớp"], [
            ["data/buildings_v2.xlsx", "Mở bằng Excel; xem dòng tiêu đề và cuối bảng.", "5.000 dòng; 96 cột phẳng; building_id duy nhất."],
            ["data/buildings_v2.csv", "Mở bằng Excel hoặc trình soạn thảo CSV.", "Có 5.000 dòng và không có cột geometry; UTF-8."],
            ["data/buildings_v2.parquet", "Đây là định dạng cho Python, không cần mở bằng Excel.", "Có geometry và 97 cột; dùng acceptance test để kiểm tra."],
            ["data/buildings_v2.gpkg", "Mở bằng QGIS để xem hình học và vị trí.", "Có thể bật/tắt lớp, kiểm tra tọa độ và thuộc tính."],
        ]),
        para("Số công trình dự kiến: World Bank 499, OSM TP.HCM 2.261, OSM Đà Nẵng 2.240. Nếu số khác, đừng sửa số bằng tay; chạy acceptance test và xem log để tìm nguyên nhân."),
        para("4. So từ điển với dữ liệu", "Heading1"),
        para("Mở docs/TuDien_Bien.md, docs/data_schema.md hoặc results/data_dictionary_buildings_v2.xlsx. Tên cột phải khớp bảng dữ liệu. Nhớ rằng X chính của Người B là 13 biến hình học; bộ 20 biến chỉ là phân tích độ nhạy. Nhãn sản lượng là công thức từ diện tích và PVOUT, không phải số điện đo thực tế."),
        para("5. Xem các bảng kết quả", "Heading1"),
        table(["File", "Câu hỏi để tự review"], [
            ["results/acceptance_test_summary.csv", "Có 7 dòng PASS và cột detail giải thích từng kiểm tra không? PASS chỉ xác nhận các kiểm tra trong script đã qua."],
            ["results/feature_summary_v2.csv và feature_by_city_source_v2.csv", "Thống kê có theo đặc trưng và tách nguồn/thành phố không? Các chênh lệch có được giải thích thay vì xem là quan hệ nhân quả không?"],
            ["results/spatial_blocks_summary.csv", "Có số khối và nhóm dùng cho chia không gian không? Đà Nẵng dùng EPSG:32648 chỉ để mã hóa khối chung."],
            ["results/wb_top150_match_summary.csv", "Đây là cặp ứng viên theo overlap, không phải xác nhận đúng mái. BLD_030 cần review; BLD_022 vẫn là ứng viên dù tỷ lệ diện tích gần 1."],
            ["results/policy_priority_summary.csv, ward_summary_v2.csv", "Các thống kê chính sách/phường có được đọc như đầu vào cho Người C, không phải danh mục tối ưu cuối cùng?"],
        ]),
        para("6. Kiểm tra bản đồ", "Heading1"),
        para("Mở bốn file PNG trong results/maps để xem phạm vi và chú giải. PNG xem được ngoại tuyến. Mở ban_do_tuong_tac_tuan2.html khi có Internet; lớp Leaflet và nền bản đồ trực tuyến có thể không hiện nếu mất mạng."),
        para("7. Chạy acceptance test (nếu muốn tự xác minh)", "Heading1"),
        para("Mở PowerShell tại thư mục có README.md rồi chạy: py -m pip install -r requirements.txt (chỉ khi chưa cài thư viện), sau đó py src\\acceptance_test_v2.py. Kết quả mong đợi là 7/7 PASS. Nếu thiếu thư viện, thiếu dữ liệu hoặc sai đường dẫn, xem lỗi đầu tiên trong cửa sổ thay vì đổi dữ liệu thủ công."),
        para("8. Các giới hạn cần giữ khi nộp", "Heading1"),
        para("• Nhãn là ước tính theo công thức; R² cao không chứng minh mô hình dự báo điện thực tế. Người B cần dùng baseline hình học 13 biến và chia theo khối không gian cho kết quả chính."),
        para("• 16 giá trị rectangularity lớn hơn 1 rất ít (cao nhất 1,0000197) do sai số tái chiếu; acceptance test dùng dung sai 3e-5. Người B có thể chặn ở 1 trong khâu huấn luyện nếu ghi rõ."),
        para("• BLD_030 còn True trong cờ ứng viên WB nhưng manual_review=True. Người C cần kiểm tra hoặc loại khỏi mốc RQ3; không gọi 150 cặp là ground truth đã xác minh."),
        para("• neighbor_count_250m và block_building_count_sample chịu ảnh hưởng độ phủ/cách lấy mẫu OSM. Bản đồ HTML cần Internet. Dữ liệu thô và TaskA_Tuan1_nop.zip không nằm trong ZIP Tuần 2."),
        para("Checklist cuối", "Heading1"),
        table(["Đánh dấu", "Mục cần xác nhận"], [
            ["☐", "Báo cáo đúng phạm vi và mô tả đúng giới hạn."],
            ["☐", "Bảng có 5.000 công trình, ID duy nhất, schema khớp từ điển."],
            ["☐", "Acceptance test đạt 7/7 trên bản đang review."],
            ["☐", "Người B đã nhận lưu ý về baseline 13 biến và nhãn công thức."],
            ["☐", "Người C đã biết BLD_030 cần kiểm tra/loại khỏi mốc RQ3."],
        ]),
        para("Không thể cam kết điểm số hay mức chấp nhận của giảng viên chỉ từ acceptance test; hãy đối chiếu thêm với yêu cầu môn học và phân công nhóm."),
    ]

    body = "\n".join(parts)
    with zipfile.ZipFile(template, "r") as z_in:
        template_xml = z_in.read("word/document.xml").decode("utf-8")
        sect_start = template_xml.rfind("<w:sectPr")
        sect_xml = template_xml[sect_start:template_xml.rfind("</w:body>")] if sect_start != -1 else ""
        document = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                    '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
                    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                    f'<w:body>{body}{sect_xml}</w:body></w:document>')
        with zipfile.ZipFile(OUT_REVIEW_GUIDE_DOCX, "w", compression=zipfile.ZIP_DEFLATED) as z_out:
            for item in z_in.infolist():
                z_out.writestr(item, document.encode("utf-8") if item.filename == "word/document.xml" else z_in.read(item.filename))
    cached_template = BASE_DIR / ".cache_tuan1.docx"
    if cached_template.exists():
        cached_template.unlink()
    print(f" -> Đã xuất: {OUT_REVIEW_GUIDE_DOCX.relative_to(BASE_DIR)}")


def build_readme_and_bat():
    readme = r"""# Task A – Tuần 2: Bổ sung đặc trưng, bản đồ, từ điển biến (`buildings_v2`)

Đồ án Machine Learning: *Which Roofs First?* – Ưu tiên đầu tư điện mặt trời mái nhà tại TP.HCM và Đà Nẵng dưới ràng buộc ngân sách và bất định.

Theo kế hoạch tuần 2 (Cổng G3, 16–22/11/2026), Người A phụ trách: **Bổ sung đặc trưng, bản đồ, từ điển biến**.

Toàn bộ công việc được thực hiện độc lập, khép kín bên trong thư mục `TaskA_Tuan2/`, **không chỉnh sửa bất kỳ file nào của Tuần 1 hay dữ liệu gốc**.

## Sản phẩm bàn giao

| Yêu cầu | Tập tin |
|---|---|
| **Bảng đặc trưng nâng cao** | `data/buildings_v2.parquet`, `data/buildings_v2.gpkg`, `data/buildings_v2.csv`, `data/buildings_v2.xlsx` (5.000 công trình, 97 cột) |
| **Bản đồ tĩnh 300 DPI** | `results/maps/map_01_hcmc_overview_blocks.png`, `map_02_danang_overview_blocks.png`, `map_03_ward_potential_choropleth.png`, `map_04_policy_priority_map.png` |
| **Bản đồ tương tác web** | `results/maps/ban_do_tuong_tac_tuan2.html`, `results/maps/xem_ban_do_tuan2.html` |
| **Từ điển biến đầy đủ 97 cột** | `results/data_dictionary_buildings_v2.xlsx`, `results/data_dictionary_buildings_v2.csv` |
| **Tài liệu Schema & Từ điển** | `docs/TuDien_Bien.md`, `docs/data_schema.md` |
| **Bảng thống kê phục vụ RQ** | `results/feature_summary_v2.csv`, `feature_by_city_source_v2.csv`, `policy_priority_summary.csv`, `ward_summary_v2.csv`, `spatial_blocks_summary.csv`, `wb_top150_match_summary.csv` |
| **Báo cáo nghiệm thu** | `results/features_v2_report.md` (Markdown), `BaoCao_TaskA_Tuan2.docx` (Word) |
| **Bộ kiểm định độc lập** | `src/acceptance_test_v2.py` (7 nhóm kiểm tra; cần chạy lại sau khi tái tạo dữ liệu) |

## Cấu trúc thư mục

```
TaskA_Tuan2/
  README.md                           (Hướng dẫn này)
  BaoCao_TaskA_Tuan2.docx             (Báo cáo Microsoft Word)
  CHAY_LAI_TUAN2.bat                  (File chạy lại toàn bộ quy trình Tuần 2)
  data/
    buildings_v2.parquet              (Bảng chính 5.000 dòng, 97 cột)
    buildings_v2.gpkg                 (GeoPackage xem trên QGIS)
    buildings_v2.csv                  (Bảng phẳng UTF-8 BOM)
    buildings_v2.xlsx                 (Excel xem trực tiếp)
  docs/
    TuDien_Bien.md                    (Từ điển chi tiết 97 cột)
    data_schema.md                    (Mô tả schema và phân nhóm biến cho B & C)
  results/
    features_v2_report.md             (Báo cáo Markdown Tuần 2)
    data_dictionary_buildings_v2.*    (Excel & CSV từ điển biến)
    feature_summary_v2.csv            (Thống kê phân vị 25 đặc trưng số mới)
    feature_by_city_source_v2.csv     (Thống kê tách riêng 3 nguồn)
    policy_priority_summary.csv       (Tổng hợp phân khúc chính sách 2026)
    ward_summary_v2.csv               (Tổng hợp cấp phường sau sáp nhập)
    spatial_blocks_summary.csv        (Tổng hợp khối không gian 1km, 2km và CV kép)
    wb_top150_match_summary.csv       (Khớp 150 mái tham khảo World Bank)
    osm_landuse_crosstab.csv          (Bảng chéo landuse OSM x building_type)
    maps/
      map_01_hcmc_overview_blocks.png (Bản đồ 1: Tổng quan TP.HCM & khối CV 2 km)
      map_02_danang_overview_blocks.png (Bản đồ 2: Tổng quan Đà Nẵng & tầng quy mô mái)
      map_03_ward_potential_choropleth.png (Bản đồ 3: Choropleth tiềm năng theo phường)
      map_04_policy_priority_map.png  (Bản đồ 4: Phân khúc chính sách 2026)
      ban_do_tuong_tac_tuan2.html     (Bản đồ tương tác đa lớp Leaflet)
      xem_ban_do_tuan2.html           (Trang xem nhanh bộ bản đồ)
  src/
    05_enrich_features_v2.py          (Code bổ sung 33 đặc trưng)
    06_build_data_dictionary_v2.py   (Code sinh từ điển biến & schema)
    07_build_maps_v2.py               (Code vẽ 4 bản đồ tĩnh 300 DPI + Leaflet)
    acceptance_test_v2.py             (Code kiểm định chất lượng 7 test)
    08_generate_reports_v2.py         (Code sinh báo cáo & đóng gói)
```

## Cách chạy lại từ đầu

Python 3.10 trở lên. Cài thư viện từ `requirements.txt` (nếu chưa cài):
```powershell
py -m pip install -r requirements.txt
```

Trong PowerShell Windows, đặt mã hóa đầu ra để log tiếng Việt không lỗi:
```powershell
$env:PYTHONIOENCODING = "utf-8"
```

Chạy kiểm tra các sản phẩm hiện có trước:
```powershell
py src\acceptance_test_v2.py
```

Để tái tạo dữ liệu và bản đồ, chạy lần lượt:
```bash
py src\05_enrich_features_v2.py
py src\06_build_data_dictionary_v2.py
py src\07_build_maps_v2.py
py src\acceptance_test_v2.py
py src\08_generate_reports_v2.py
```

## Dữ liệu thô cần có và vị trí đặt

Tuần 2 không đóng gói các nguồn dung lượng lớn. Mặc định đặt `TaskA_Tuan1_nop.zip` cạnh thư mục Tuần 2 bên ngoài cùng; nếu khác vị trí, đặt `PRJ_ML_TASKA1_ZIP` tới ZIP. Mặc định thư mục dữ liệu gốc là `C:\prj ML`; trên máy khác, đặt `PRJ_ML_RAW_DIR` tới thư mục chứa các nguồn sau (hoặc đặt chúng trong thư mục `raw/` cạnh gói Tuần 2): `HCMC_Wards_Clean (1).gpkg`, `DaNang_Wards_Clean.gpkg`, `vietnam-261106-free.gpkg\vietnam.gpkg`, và shapefile `pv-solar-data\du lieu ban do\150 mai nha (tham khao).shp` cùng sidecar `.dbf`, `.shx`, `.prj`. Tên và cấu trúc thư mục phải khớp chính xác.

Chạy lại Tuần 1 từ dữ liệu gốc cần thêm raster Global Solar Atlas và các tệp WB theo manifest Tuần 1; pipeline Tuần 2 dùng trường PVOUT đã có trong `buildings_v1`, không trích raster lại. Leaflet/ArcGIS trong HTML cần Internet; PNG tĩnh mở ngoại tuyến.
"""
    OUT_README.write_text(readme, encoding="utf-8")
    print(f" -> Đã xuất: {OUT_README.relative_to(BASE_DIR)}")

    bat = """@echo off
chcp 65001 > nul
echo =====================================================================
echo CHAY LAI TOAN BO QUY TRINH TASK A - TUAN 2 (buildings_v2)
echo =====================================================================

cd /d "%~dp0"

echo.
echo [1/5] Dang chay 05_enrich_features_v2.py (Bo sung dac trung)...
python src/05_enrich_features_v2.py
if %ERRORLEVEL% neq 0 ( echo LOI O BUOC 1 & pause & exit /b 1 )

echo.
echo [2/5] Dang chay 06_build_data_dictionary_v2.py (Tu dien bien & Schema)...
python src/06_build_data_dictionary_v2.py
if %ERRORLEVEL% neq 0 ( echo LOI O BUOC 2 & pause & exit /b 1 )

echo.
echo [3/5] Dang chay 07_build_maps_v2.py (Bo ban do tinh 300 DPI va Leaflet)...
python src/07_build_maps_v2.py
if %ERRORLEVEL% neq 0 ( echo LOI O BUOC 3 & pause & exit /b 1 )

echo.
echo [4/5] Dang chay acceptance_test_v2.py (Kiem dinh 7 test)...
python src/acceptance_test_v2.py
if %ERRORLEVEL% neq 0 ( echo LOI O BUOC 4 & pause & exit /b 1 )

echo.
echo [5/5] Dang chay 08_generate_reports_v2.py (Bao cao Markdown va Word)...
python src/08_generate_reports_v2.py
if %ERRORLEVEL% neq 0 ( echo LOI O BUOC 5 & pause & exit /b 1 )

echo.
echo =====================================================================
echo HOAN TAT 100%% QUY TRINH TASK A - TUAN 2!
echo =====================================================================
pause
"""
    OUT_BAT.write_text(bat, encoding="utf-8")
    print(f" -> Đã xuất: {OUT_BAT.relative_to(BASE_DIR)}")


def main():
    t0 = time.time()
    print("=" * 85)
    print("TASK A - TUẦN 2: SINH BÁO CÁO NGHIỆM THU VÀ ĐÓNG GÓI BÀN GIAO")
    print("=" * 85)

    build_markdown_report()
    build_word_document()
    build_review_guide_docx()
    build_readme_and_bat()

    print(f"\nHOÀN TẤT 08_generate_reports_v2.py trong {time.time() - t0:.1f} giây!")


if __name__ == "__main__":
    main()
