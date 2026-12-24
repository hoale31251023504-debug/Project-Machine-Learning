# Bộ data chốt cho chương trình ML (Project 6)

Chốt ngày 23/12/2026. Nền là v2.1 của Như (`buildings_v2_reviewed.parquet`, SHA-256 `4b81ce43…f02b`), không sửa giá trị nào.
Lọc `eligible_for_portfolio_v2_1` còn **4.980 công trình**: 485 mái World Bank, 2.260 OSM TP.HCM, 2.235 OSM Đà Nẵng.

## Dùng file nào

| File | Nội dung |
|---|---|
| `data/buildings_model_ready.parquet` / `.csv` | Bảng chính: 4.980 dòng × 52 cột, không thiếu ô nào ở biến mô hình |
| `data/folds.csv` | Fold cố định cho 5 seed, chia khối và chia ngẫu nhiên |
| `data/data_dictionary.csv` | Ý nghĩa và vai trò từng cột |
| `data/assumptions.csv`, `data/electricity_tariffs.csv` | Giả định thấp/cơ sở/cao và biểu giá điện từ 01/11/2026, kèm nguồn |
| `data/external_measured.csv` | Số đo công khai của hệ Đại Nam (Bình Dương), chỉ để đối chiếu |
| `data/wards_demo.geojson` | Ranh 111 phường/xã có công trình, đã giản lược để vẽ bản đồ |
| `results/so_du_doan_vs_so_that.csv` | Từng số † trong bài và số chạy thật thay thế |
| `results/ml_*.csv` | RQ2: 5 mô hình × 3 tập biến × 5 seed, chia ngẫu nhiên, chia khối, chuyển giao |
| `results/portfolios_*.csv` | RQ3: mái được chọn ở 7 ngân sách × 4 phương pháp (khớp bảng của Phương) |
| `results/allocation_constraints.csv`, `sensitivity_scenarios.csv`, `source_pools.csv` | RQ3–RQ4: ràng buộc phân bổ, độ nhạy, tập ứng viên (khớp bảng của Phương trong `results/doi_chieu/task2/`) |
| `results/e2_…e6_*.csv`, `osm_haircut_sweep.csv` | RQ3–RQ4 mở rộng |

Trong `ml_*.csv`, E1/E2/E4 là tập biến của Hào (diện tích; 12 biến hình học; diện tích + PVOUT). Trong tên file `e2_…e6_`, E2–E6 là mã phân tích mở rộng ở mục 5.5 của bài.

## Bốn điều phải nói đúng khi trình bày

1. **Nhãn sản lượng là do nhóm tính**: 0,14 × diện tích × PVOUT × 365. File World Bank công khai không có cột kWp hay kWh. R² gần 1 nghĩa là mô hình học lại công thức, không phải dự báo sản lượng thật.
2. **150 mái tư vấn trùng 150/150 với 150 mái lớn nhất theo diện tích World Bank khai báo.** Theo diện tích polygon chỉ khớp 148, vì BLD_022 và BLD_030 có polygon nhỏ hơn diện tích khai báo.
3. **Đơn giá và ngân sách là giả định minh hoạ.** Ngưỡng 100 kWp để dùng giá trung áp, và giá sinh hoạt bậc 3, là giả định do Claude đặt.
4. **Khoảng 90% của mô hình chỉ đo sai số so với công thức**, không phải sai số so với sản lượng thật.

## Hạn chế

- Đối chiếu số đo chỉ có một hệ thống, 6 tháng (05–10/2019), nằm ngoài phạm vi nghiên cứu. PVOUT là trung bình nhiều năm, còn số đo là của một năm.
- Tối ưu bền vững (E5), Γ từ 5% trở lên: solver dừng ở giới hạn 100 giây, MIP gap từ 0,003% đến 0,010%, chưa chứng minh tối ưu. Regret (E2) có 4/75 lần giải dừng ở 20 giây (`e2_decision_regret_runs.csv`, cột `status`). Các nghiệm này khả thi nhưng chưa chứng minh tối ưu, và có thể đổi nhẹ theo tốc độ máy. Không lần nào thuộc ba con số 2,37%, 1,99% và 0,0001%.
- 77% công trình chưa rõ loại (`unknown`) nên NPV của nhóm này dùng giá bán lẻ bình quân.
- Phân loại mái phẳng (`roof_type_classification.csv`) là phần thử thêm: nhãn do người khảo sát gán, chỉ có 50 mái phẳng trong 485 mái.

## Chạy lại

`pip install -r requirements.txt`, rồi `bash run_all.sh`. Kết quả ghi vào `results_chay_lai/` và được so với `results/`. `python src/99_verify.py` kiểm tra nhanh bộ data này; `python tests/kiem_thu.py` kiểm tra thêm mô hình, tối ưu và demo. `so_du_doan_vs_so_that.csv` được tổng hợp từ các file kết quả, không có script riêng.
