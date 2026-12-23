# Kiểm định nhãn trước khi tối ưu danh mục đầu tư điện mặt trời mái nhà

Mã nguồn đồ án học phần **Máy học căn bản** (26C1TEC55005102), Đại học Kinh tế TP. Hồ Chí Minh.
Giảng viên: TS. Nguyễn Thiên Bảo.
Nhóm: Lê Thị Minh Hoà, Trần Trí Hào, Võ Châu Bảo Như, Hồ Lê Minh Phương.

Đề tài xét 4.980 công trình ở TP.HCM và Đà Nẵng và hỏi ba điều: nhãn sản lượng còn gì để mô hình học, mô hình có giữ được kết quả khi đổi thành phố không, và dự đoán có giúp chọn mái tốt hơn không. Sau đó bài toán knapsack chọn danh mục theo ngân sách.

## Kết quả chính

| Nội dung | Kết quả |
|---|---|
| Hồi quy log chỉ dùng diện tích, chia theo khối không gian | R² = 0,9997 |
| LightGBM, 12 đặc trưng hình học, chia theo khối | R² = 0,956 |
| LightGBM chỉ dùng diện tích, học TP.HCM, dự đoán Đà Nẵng | R² = 0,64 |
| Knapsack so với xếp theo diện tích, 500 tỷ đồng | +2,62% sản lượng (231 mái, 57,912 GWh/năm) |
| Knapsack so với xếp theo lợi ích/chi phí, 500 tỷ đồng | +0,0025% |

**Đọc đúng các con số này:** nhãn sản lượng do nhóm tính bằng công thức `0,14 × diện tích × PVOUT × 365`, không phải điện đo thật. R² gần 1 nghĩa là mô hình học lại công thức. Đơn giá 12,5 triệu đồng/kWp và các mức ngân sách là giả định minh hoạ.

## Cấu trúc

| Thư mục | Nội dung |
|---|---|
| `src/` | Chương trình chính: benchmark ML, SHAP, K-means, tối ưu, kiểm tra |
| `data/` | Dữ liệu chốt v2.1: bảng 4.980 công trình cho mô hình, bản đầy đủ 5.000 dòng × 116 cột, từ điển, nguồn và giấy phép |
| `results/` | Bảng kết quả do `src/` tạo ra |
| `tien_xu_ly/` | Script làm sạch và tạo đặc trưng: `tuan1`, `tuan2`, `v2_1` |
| `notebooks/` | Notebook benchmark ML v2.1 và notebook tối ưu |
| `toi_uu_v1/` | Script tối ưu bản đầu |
| `demo/` | Mã nguồn trang demo và bằng chứng kiểm thử |
| `docs/index.html` | Trang demo hoàn chỉnh, dùng cho GitHub Pages |

## Chạy lại

Đã kiểm tra bằng Python 3.13.

```bash
pip install -r requirements.txt
python src/99_verify.py                    # 9 kiểm tra dữ liệu, vài giây
python src/10_ml_benchmark.py              # 5 mô hình x 3 tập biến x 5 seed, khoảng 3 phút trên 4 nhân
python src/11_shap_kmeans_rooftype.py
python src/20_extended_optimization.py     # E2-E6, chạy lâu
python src/21_portfolios.py results/doi_chieu/budget_scenarios_4methods_full_v3.csv
python src/22_osm_haircut_sweep.py
```

`src/01_build_data.py` và `src/30_external_check.py` cần thêm dữ liệu gốc; cách truyền file ghi ở đầu mỗi script. Chạy lại sẽ ghi đè file trong `results/`.

Các script trong `tien_xu_ly/`, `notebooks/` và `toi_uu_v1/` được giữ nguyên như lúc nhóm chạy, nên còn đường dẫn riêng của máy hoặc Google Drive. Muốn chạy lại phải sửa đường dẫn và tải dữ liệu gốc (OpenStreetMap, Global Solar Atlas).

## Phần chưa có trong kho

- Hai script `11_task1_formula_models.py` và `12_task1_shortlist_classifier.py` của lần chạy v1 (Bảng 4.3, 4.6 và 4.7 trong báo cáo). Kết quả của lần chạy này được báo cáo nguyên trạng.
- Các tệp OpenStreetMap gốc, do dung lượng lớn.

## Demo

Bản chạy trên web: https://hoale31251023504-debug.github.io/Project-Machine-Learning/

Hoặc tải `docs/index.html` về và mở bằng Chrome, không cần mạng. Danh sách mái ở màn "Yêu cầu riêng" do bộ giải nhanh chọn, không phải MILP. Kết quả kiểm thử ở `demo/bang_chung_kiem_thu/`.
