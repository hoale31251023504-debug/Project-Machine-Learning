# Mái nào đáng lắp trước, và khi nào nên tin mô hình?

**Kiểm định nhãn trước khi tối ưu danh mục đầu tư điện mặt trời mái nhà theo ngân sách tại TP. Hồ Chí Minh và Đà Nẵng**

Mã nguồn và dữ liệu đã làm sạch của đồ án học phần Máy học căn bản (26C1TEC55005102), Đại học Kinh tế TP. Hồ Chí Minh.

- **Giảng viên:** TS. Nguyễn Thiên Bảo
- **Nhóm:** Lê Thị Minh Hoà, Trần Trí Hào, Võ Châu Bảo Như, Hồ Lê Minh Phương
- **Demo:** https://hoale31251023504-debug.github.io/Project-Machine-Learning/

Quy trình gồm bốn bước:

1. **Kiểm định nhãn:** xem nhãn sản lượng và danh sách 150 mái tư vấn còn thông tin gì ngoài diện tích và độ nắng (PVOUT);
2. **Dự đoán và chuyển giao:** so sánh năm mô hình khi chia ngẫu nhiên, chia theo khối không gian và khi học ở thành phố này rồi dự đoán thành phố kia;
3. **Tối ưu danh mục:** chọn mái trong ngân sách bằng knapsack (MILP), so với ba cách xếp hạng đơn giản;
4. **Phân tích độ nhạy:** xem giả định nào thật sự làm đổi danh sách mái được chọn.

> **Đọc đúng các con số:** nhãn sản lượng do nhóm tính bằng công thức `0,14 × diện tích × PVOUT × 365`, không phải điện đo thật. R² gần 1 nghĩa là mô hình học lại công thức. Đơn giá 12,5 triệu đồng/kWp và các mức ngân sách là giả định minh hoạ. Mái "được chọn" là kết quả mô phỏng, không phải mái đã lắp.

## Cấu trúc thư mục

```
data/           dữ liệu chốt v2.1: bảng cho mô hình (4.980 dòng × 52 cột), bản đầy đủ (5.000 × 116),
                fold cố định, từ điển biến, nguồn và giấy phép
src/            mã phân tích chính, đánh số theo thứ tự chạy
results/        bảng kết quả (CSV/Parquet)
notebooks/      benchmark ML v2.1 và tối ưu danh mục
tien_xu_ly/     làm sạch và tạo đặc trưng từ dữ liệu gốc (tuan1, tuan2, v2_1)
toi_uu_v1/      script tối ưu bản đầu
demo/           mã nguồn trang demo và bằng chứng kiểm thử
docs/           trang demo hoàn chỉnh (GitHub Pages)
tests/          kiểm thử dữ liệu, mô hình, tối ưu và demo
kiem_toan/      báo cáo kiểm toán và nhật ký chạy lại
run_all.sh      chạy lại toàn bộ phân tích trong src/ rồi so với results/
```

## Chạy nhanh

```bash
pip install -r requirements.txt
python src/99_verify.py      # 9 kiểm tra dữ liệu, vài giây
python tests/kiem_thu.py     # 32 kiểm thử, khoảng 1 phút (một test cần Node.js)
bash run_all.sh              # khoảng 22 phút trên máy 4 nhân
```

`run_all.sh` ghi vào `results_chay_lai/` rồi so từng bảng với `results/`, nên không đè lên số đã dùng trong báo cáo. Có thể chạy từng bước, ví dụ `RESULTS_DIR=thu_muc_moi python src/10_ml_benchmark.py`; bỏ `RESULTS_DIR` thì ghi thẳng vào `results/`. Đã kiểm tra bằng Python 3.13 trên Linux.

Vài lần giải của `20_extended_optimization.py` dừng theo thời gian nên có thể lệch nhẹ giữa các máy. Chi tiết và kết quả chạy lại nằm ở [báo cáo kiểm toán](kiem_toan/BAO_CAO_KIEM_TOAN.md).

## Script và vị trí kết quả trong báo cáo

| Script | Việc làm | Kết quả → báo cáo |
| --- | --- | --- |
| `src/01_build_data.py` | Tạo bảng cho mô hình và fold từ bộ v2.1 (cần thêm dữ liệu gốc) | `data/buildings_model_ready.*`, `data/folds.csv` |
| `src/10_ml_benchmark.py` | 5 mô hình × 3 tập biến × 5 seed: chia ngẫu nhiên, chia khối, chuyển giao | `ml_benchmark.csv` (Bảng 4.5, 4.8; M1 ở Mục 4.6.1), `oof_predictions_block.parquet` |
| `src/11_shap_kmeans_rooftype.py` | SHAP, K-means, thử phân loại kiểu mái | `kmeans_*.csv` (Mục 4.6.1); `shap_importance.csv` và `roof_type_classification.csv` là phần bổ sung |
| `src/20_extended_optimization.py` | Chất lượng quyết định, đơn giá theo quy mô, NPV, tối ưu bền vững, nhiễu PVOUT | `e2_*.csv` (M2, Mục 4.3.4), `e3_*` đến `e6_*` (M3–M6, Bảng 4.18) |
| `src/21_portfolios.py` | 4 phương pháp × 7 mức ngân sách, đối chiếu với lần chạy trước của nhóm | `portfolios_summary.csv` (Bảng 4.10, 4.12), `portfolios_selected.csv` |
| `src/22_osm_haircut_sweep.py` | Giảm dần sản lượng của footprint OSM để tìm điểm danh mục đổi | `osm_haircut_sweep.csv` (mức giảm 20% ứng với kịch bản OSM ở Bảng 4.17) |
| `src/23_allocation_sensitivity.py` | Ràng buộc phân bổ, tập ứng viên, đơn giá và độ nhạy; đối chiếu với bảng của Phương | `source_pools.csv` (Bảng 4.14), `allocation_constraints.csv` (Bảng 4.15), `sensitivity_scenarios.csv` (Bảng 4.17, I.1) |
| `src/24_academic_checks.py` | Đối chứng cho phần thảo luận: chuyển giao trên cùng tập kiểm tra, mốc chọn mái ngẫu nhiên, mức trùng danh mục theo vốn | `transfer_same_testset.csv`, `transfer_error_concentration.csv`, `decision_random_baseline.csv`, `specific_yield_skill.csv`, `capital_overlap.csv` (phần bổ sung, chưa có trong bản PDF ban đầu) |
| `src/30_external_check.py` | So PVOUT với số đo của hệ Đại Nam (cần raster Global Solar Atlas) | `external_check_dai_nam.csv` (Mục 4.6.6) |
| `src/99_verify.py` | Kiểm tra dữ liệu, fold và ngân sách | in ra màn hình |
| `src/98_compare_results.py`, `tests/` | So kết quả chạy lại; kiểm thử | `kiem_toan/nhat_ky/` |
| `notebooks/benchmark_v21.ipynb` | Benchmark ML trên v2.1 | Bảng 4.5, 4.8 |
| `notebooks/run_task2.ipynb` | Tối ưu ba phương pháp (diện tích, sản lượng, knapsack), ràng buộc phân bổ, độ nhạy | Mục 4.4, 4.5 và Phụ lục H, I (chạy lại bằng `src/21`, `src/23`) |

Trong tên tệp, E1 là tập chỉ có diện tích, E2 là 12 đặc trưng hình học, E4 là diện tích và PVOUT. Riêng tiền tố `e2_` đến `e6_` là mã của phân tích M2 đến M6.

## Kết quả chính

- **RQ1, nhãn.** Riêng diện tích đã đạt R² 0,9997 khi chia theo khối. Danh sách 150 mái tư vấn gần như là xếp hạng theo diện tích (AUC 0,993).
- **RQ2, dự đoán.** Chia theo khối gần như bằng chia ngẫu nhiên. Khi học ở TP.HCM rồi dự đoán Đà Nẵng, LightGBM chỉ dùng diện tích đạt R² 0,64, nhưng không nên so thẳng với 0,936 của chia khối vì tập kiểm tra khác nhau: trên cùng tập footprint Đà Nẵng, mô hình học ngay tại Đà Nẵng cũng chỉ đạt 0,52. Ảnh hưởng của việc đổi thành phố thấy rõ ở MAPE (2,2% lên 5,4% với hồi quy trên log). Chọn mái theo hồi quy chỉ dùng diện tích làm mất 2,37% sản lượng công thức, ngang mức chọn ngẫu nhiên (2,47%), nên dự đoán ML không được dùng làm đầu vào tối ưu.
- **RQ3, tối ưu.** Ở 500 tỷ đồng, knapsack chọn 231 mái, đạt 57,912 GWh/năm. Mức này hơn xếp theo diện tích 2,62% nhưng chỉ hơn xếp theo lợi ích/chi phí 0,0025%. Trần 10% ngân sách mỗi phường làm giảm 0,16% sản lượng; sàn 20% cho Đà Nẵng làm giảm 0,64%.
- **RQ4, độ nhạy.** Giảm 20% sản lượng của footprint OSM đưa danh mục từ 231 mái xuống 39 mái, toàn mái World Bank. Đổi PVOUT đồng đều ±8% gần như không đổi danh mục, nhưng nhiễu ngẫu nhiên 1% theo pixel làm danh mục chỉ còn trùng 32%.

## Demo

Mở [trang demo](https://hoale31251023504-debug.github.io/Project-Machine-Learning/), hoặc tải `docs/index.html` về và mở bằng Chrome, không cần mạng. Khi kéo các thanh yêu cầu, danh sách mái do bộ giải nhanh chọn, không phải MILP. Trong 244 tổ hợp yêu cầu đã so với MILP, bộ giải nhanh kém cận trên của MILP nhiều nhất 0,201%; đây là kết quả thử, không phải bảo đảm cho mọi tổ hợp. Bằng chứng nằm ở `demo/bang_chung_kiem_thu/`.

## Giới hạn khi chạy lại

- Bảng 4.3, 4.6 và 4.7 lấy từ lần chạy v1. Hai script của lần chạy này (`11_task1_formula_models.py`, `12_task1_shortlist_classifier.py`) chưa có trong kho.
- Các tệp OpenStreetMap và raster Global Solar Atlas gốc không kèm theo vì dung lượng lớn.
- Mã trong `tien_xu_ly/`, `notebooks/` và `toi_uu_v1/` giữ nguyên như lúc nhóm chạy, nên phải sửa đường dẫn trước khi chạy lại.

## Dữ liệu và giấy phép

- **Mái khảo sát TP.HCM:** World Bank, [Municipal Rooftop Solar Mapping Potential](https://energydata.info/dataset/vietnam-municipal-rooftop-solar-mapping-potential), CC BY 4.0.
- **Footprint công trình:** © OpenStreetMap contributors, bản trích Geofabrik ngày 06/11/2026, ODbL 1.0. Phần dữ liệu dẫn xuất từ nguồn này phải giữ giấy phép ODbL khi chia sẻ lại.
- **Bức xạ và PVOUT:** Global Solar Atlas 2.0 (Solargis, World Bank Group), CC BY 4.0.

Chi tiết ở `data/NGUON_DU_LIEU.md`. Mã nguồn chưa chọn giấy phép.
