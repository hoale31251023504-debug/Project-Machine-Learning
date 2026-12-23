# Task A – Sửa theo feedback Tuần 1 & Tuần 2: Kiểm định buildings_v2 → `buildings_v2_reviewed` (v2.1)

Thực hiện feedback Task 1 (5 điểm) và yêu cầu Task 2 (Nhiệm vụ 1–6). Bài nộp Tuần 1 và Tuần 2 **không bị sửa**: pipeline đọc trực tiếp từ `TaskA_Tuan1_nop.zip`, `TaskA_Tuan2_nop.zip`.

**Đọc trước:** `outputs/BaoCao_phan_hoi_feedback.docx` (hoặc `.md`, `.xlsx`). File này liệt kê từng ý feedback, việc đã làm, kết quả và file bằng chứng.

## Output bắt buộc (`outputs/`)

| File | Nội dung |
|---|---|
| `scope_validation_report.md` | Xác minh phạm vi địa lý và đơn vị hành chính bằng ranh OSM lịch sử (không dựa vào ID) |
| `feature_quality_audit_v2.md` | Kiểm định đặc trưng: hình học, coverage, bức xạ/mùa vụ, fold, nguồn |
| `building_coverage_method_v2.md` | Giải thích và kiểm chứng cách tính mật độ 250 m |
| `source_comparison_wb_osm.xlsx` | So sánh nguồn WB và OSM |
| `feature_eligibility_matrix.xlsx` | Danh mục 116 cột theo mục đích sử dụng (Core / Sensitivity / Descriptive / Leakage / Optimization) |
| `wb_reference_match_audit.csv` | Kiểm tra 150 mái tham khảo |
| `buildings_v2_reviewed.gpkg` / `.parquet` | Dữ liệu sau kiểm định (5.000 dòng × 116 cột, `data_version = v2.1`) |
| `acceptance_test_v2.1.csv` | Kết quả kiểm thử sau chỉnh sửa (14/14 PASS) |
| `data_change_log.md` | Mọi thay đổi so với v2 |
| `BaoCao_phan_hoi_feedback.docx` / `.md` / `.xlsx` | Bảng phản hồi feedback (thêm theo yêu cầu) |
| `ban_do_v2_1/` | 5 bản đồ PNG 300 DPI + bản đồ tương tác vẽ lại trên v2.1 (thay bộ bản đồ Tuần 2) |

## Gói bàn giao cho thành viên khác

Gửi **`ban_giao_v2.1.zip`** cho Hào và Phương (thư mục `ban_giao_v2.1/` là bản giải nén của cùng nội dung). Gồm:

- dữ liệu v2.1 (parquet, gpkg, csv), `feature_eligibility_matrix.xlsx`, `data_dictionary_v2_1.csv`, `data_change_log.md`;
- `HuongDan_BanGiao_v2.1.docx` (hướng dẫn Word) và `DOC_TRUOC.md` (tóm tắt);
- `ban_do_v2_1/`: bộ bản đồ vẽ lại trên v2.1;
- `bang_tong_hop_v2_1/`: bảng tổng hợp theo phường, phân khúc chính sách, nguồn… tính lại trên v2.1;
- `tham_khao_tuan1_tuan2/`: phần còn dùng được của bài Tuần 1–2 (làm sạch WB, bản đồ kiểm tra WB, tên/địa chỉ mái WB, nguồn dữ liệu, hình EDA); `danh_sach_file_zip_cu.csv` ghi lý do cho từng file trong 2 zip cũ.

Script tạo gói: `src/19_handoff_package.py`.

## Dùng dữ liệu v2.1 (Hào – ML, Phương – tối ưu)

```python
import geopandas as gpd
df = gpd.read_parquet("outputs/buildings_v2_reviewed.parquet")
df = df[df["eligible_for_portfolio_v2_1"]]      # 4.980 dòng; đã loại 6 công trình ngoài TP cũ
groups = df["cv_group_v2_1"]                    # nhóm CV chính, không rò rỉ pixel raster
# X chính: 12 cột feature_class == "Core ML feature" trong feature_eligibility_matrix.xlsx
```

## Cấu trúc

```
src/      10–20: script đánh số theo thứ tự chạy; common.py dùng chung
outputs/  10 output bắt buộc + báo cáo feedback
results/  bảng bằng chứng chi tiết (scope_*, geometry_*, building_coverage_*, radiation_*, data_dictionary_v2_1.csv, ...)
data/reference/old_province_boundaries_osm.gpkg  ranh TP.HCM cũ, Đà Nẵng cũ, BD/BRVT/QN cũ (OSM boundary=historic)
```

## Chạy lại

Python 3.10+, `py -m pip install -r requirements.txt`. Đặt thư mục này trong `C:\prj ML` (cạnh hai file zip và dữ liệu gốc), hoặc đặt biến `PRJ_ML_RAW_DIR`. Sau đó chạy `CHAY_LAI_V2_1.bat` (~10 phút, phần coverage mất lâu nhất).

Dữ liệu gốc cần có: `HCMC_Wards_Clean (1).gpkg`, `DaNang_Wards_Clean.gpkg`, `vietnam-261106-free.gpkg\vietnam.gpkg`, `vietnam-261105.osm.pbf`, `pv-solar-data\du lieu ban do\` (150 mái tham khảo, Ranh gioi quan), raster Global Solar Atlas trong `vietnam_gisdata_ltaym_avgdailytotals_globalsolaratlas-v2_geotiff\`.
