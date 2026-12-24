# Báo cáo kiểm toán code và khả năng tái lập

Ngày 24/12/2026. Phạm vi: toàn bộ kho tại commit `50596f2` và các sửa đổi trong lần kiểm toán này. Nhật ký chạy nằm ở `kiem_toan/nhat_ky/`.

**Kết luận.** Không tìm thấy lỗi P0: công thức nhãn, cách chia dữ liệu, ràng buộc và các kết quả chính đều đúng và chạy lại được. Không số nào trong `results/` bị sửa. Có 9 vấn đề P1 về tái lập và cách diễn giải, trong đó 7 đã sửa và 2 còn mở. Phần tiền xử lý từ dữ liệu OpenStreetMap thô chưa chạy lại được từ đầu.

## A. Kiểm toán kho

```
Dữ liệu thô (World Bank, OSM, Global Solar Atlas, ranh giới)       không có đủ trong kho
   │  tien_xu_ly/tuan1 → tuan2 → v2_1 (10 đến 20)
   ▼
data/buildings_v2_reviewed.parquet   5.000 × 116                   chốt bằng SHA-256
   │  src/01_build_data.py
   ▼
data/buildings_model_ready.parquet   4.980 × 52,  data/folds.csv
   ├─ src/10_ml_benchmark.py ─► ml_*.csv, oof_predictions_block.parquet ─┐
   ├─ src/11_shap_kmeans_rooftype.py ─► shap, kmeans, roof_type          │ dự đoán ngoài fold
   ├─ src/20_extended_optimization.py ◄──────────────────────────────────┘ chỉ dùng để đo regret
   ├─ src/21_portfolios.py, 22_osm_haircut_sweep.py, 23_allocation_sensitivity.py
   │        hệ số mục tiêu là sản lượng công thức, không phải dự đoán ML
   ▼
results/*.csv ─► demo/ma_nguon (prep, ml, data, mlres → data.json → build.py) ─► docs/index.html
```

| Script | Đọc | Ghi | Lần này |
| --- | --- | --- | --- |
| `src/01_build_data.py` | bộ v2.1, 2 CSV và 2 GPKG gốc của nhóm | `buildings_model_ready.*`, `folds.csv`, `wards_demo.geojson` | Chạy lại, mọi tệp giống từng byte |
| `src/10`, `11`, `21`, `22` | `data/`, bảng đối chiếu | `results/` | Chạy lại, xem mục D |
| `src/20_extended_optimization.py` | `data/`, `oof_predictions_block.parquet` | `e2_*` đến `e6_*`, `base_500ty.csv` | Chạy lại, xem mục D |
| `src/23_allocation_sensitivity.py` | `data/`, `results/doi_chieu/task2/` | `allocation_constraints`, `sensitivity_scenarios`, `source_pools` | Mới |
| `src/30_external_check.py` | raster Global Solar Atlas | `external_check_dai_nam.csv` | Chạy lại, giống từng byte |
| `tien_xu_ly/v2_1/17_…py` | gói v2 và v2.1, ranh giới, OSM | `acceptance_test_v2.1.csv` | Chạy lại, 13/14 (mục D) |
| `tien_xu_ly/` còn lại, `toi_uu_v1/`, hai notebook | tệp trên máy từng thành viên | tệp riêng | Không chạy lại, giữ làm hồ sơ |

`toi_uu_v1/run_task1_fix.py` đã được `run_task2.ipynb` thay thế. Không script nào bị xoá.

## B. Kiểm toán code

### Những điểm đã kiểm và đúng

- **Nhãn.** `kWp = 0,7 × 0,2 × diện tích`, `kWh/năm = kWp × PVOUT ngày × 365`. Tính lại từ polygon và raster PVOUT gốc, nhãn lệch tối đa 0,31% (làm tròn và một mái nằm sát mép pixel). Không có nhãn thiếu, âm hoặc bằng 0.
- **Trùng công trình.** Không cặp mái nào giữa hay trong các nguồn chồng nhau quá 0,03% diện tích, nên không mái nào bị chọn hai lần.
- **Rò rỉ.** 147 nhóm và 675 pixel PVOUT không bị chia giữa train và test. Chuẩn hoá của MLP nằm trong pipeline nên chỉ fit trên train. Siêu tham số đặt cố định, không chỉnh theo test. Khi xáo nhãn train, R² về gần 0.
- **Mô hình học lại công thức.** Đúng như báo cáo nói: log nhãn bằng log diện tích cộng log PVOUT cộng hằng số. Trong 12 đặc trưng, `roof_area_m2` và `log_roof_area_m2` là cùng một thông tin.
- **Regret.** Dự đoán ngoài fold chỉ thay hệ số mục tiêu khi chọn mái. Chi phí, ngân sách và tập ứng viên giữ nguyên, còn phần hụt đo bằng sản lượng công thức.
- **MILP.** Biến 0/1, ràng buộc ngân sách đúng đơn vị. Bài nhỏ 12 mái trùng với liệt kê hết ở 20/20 lần. Nghiệm 500 tỷ chỉ kém cận trên Dantzig 0,00008%.

### Vấn đề

Mức P0 là sai tính toán hoặc kết quả, P1 là tái lập và diễn giải, P2 là dọn dẹp. **P0: không có.**

| Mã | Vị trí | Vấn đề | Trạng thái |
| --- | --- | --- | --- |
| P1-1 | `src/20`, `21`, `22` | Mọi trạng thái khác tối ưu đều bị ghi là `TIME_LIMIT`, kể cả vô nghiệm; solver không có nghiệm thì script dừng với lỗi khó hiểu | Đã sửa |
| P1-2 | `notebooks/run_task2.ipynb` | Bảng 4.14, 4.15, 4.17 và I.1 chỉ có trong notebook dùng đường dẫn máy cá nhân, kho không có script lẫn CSV | Đã sửa: `src/23` |
| P1-3 | `run_all.sh` | Ghi đè bảng dùng trong báo cáo, không so với bản cũ | Đã sửa: ghi ra `results_chay_lai/`, so bằng `src/98` |
| P1-4 | `demo/ma_nguon/*.py` | Đường dẫn `/root/…`, `/mnt/…`; `build.py` cần phông không có trong kho | Đã sửa: `duong_dan.py`, `build.py` |
| P1-5 | `demo/ma_nguon/tpl.html` | "sẽ được lắp pin", "nhãn của thành phố được đoán", "số mái được lắp", "lắp được N mái" dễ làm người xem hiểu là mái đã hoặc chắc chắn được lắp | Đã sửa câu chữ |
| P1-6 | `demo/bang_chung_kiem_thu/README.md` | "Kém MILP trung bình 0,019%" đẹp hơn thực chất: 86/244 lần MILP hết 8 giây, có 3 tổ hợp nghiệm MILP kém cả bộ giải nhanh (tới 4,36%) | Đã sửa: dùng cận trên, trung bình 0,043%, lớn nhất 0,201% |
| P1-7 | cả kho | 9 kiểm tra chỉ bao phủ dữ liệu, không có kiểm thử mô hình, tối ưu và demo | Đã sửa: `tests/` |
| P1-8 | `notebooks/benchmark_v21.ipynb` | Thiếu ô định nghĩa `QUICK`, `OUT_DIR`, `GROUP_COL`, `E2_COLS` nên không chạy được từ đầu | Còn mở: giữ nguyên hồ sơ, dùng `src/10` |
| P1-9 | `tien_xu_ly/v2_1/17_…py`, test 05 | Yêu cầu khớp 1e-9 với hình chữ nhật bao nhỏ nhất, nhưng GEOS tính số này khác nhau theo phiên bản (tới 3,4e-5) | Còn mở: xem mục D |
| P2-1 | `src/99_verify.py` | "CSV khớp parquet" chỉ so cột nhãn | Đã sửa: so mọi cột |
| P2-2 | `src/10_ml_benchmark.py`, XGBoost | `colsample_bytree=0,8` với 2 biến của E4 khiến mỗi cây chỉ thấy một biến, MAPE 7,70%. Thử với 1,0 thì MAPE 0,97%, R² 0,934 lên 0,938 | Không sửa, vì đổi kết quả đã báo cáo mà không đổi kết luận |
| P2-3 | `src/10` | LR trên thang gốc chỉ có ở lần chạy v1, chưa có trên v2.1 | Không sửa, ghi giới hạn |
| P2-4 | `src/20`, regret | Dự đoán ngoài fold ghép từ 5 mô hình, nên chênh lệch hệ số giữa các fold cũng góp vào regret | Không sửa, là đặc điểm của thiết kế |

## C. Nhật ký thay đổi

| Tệp | Sửa | Kết quả có đổi không | Kiểm tra |
| --- | --- | --- | --- |
| `src/common.py` | Thêm `RESULTS_DIR`, `milp_status`, `milp_selection` | Không | D5, so bảng |
| `src/20`, `21`, `22` | Dùng hai hàm trên; `20` ghi thêm `e2_solver_diagnostics.csv` và dừng nếu mốc so sánh chưa tối ưu; `21` có đường dẫn mặc định | Không | So bảng |
| `src/23_allocation_sensitivity.py` | Mới. Cùng mô hình với `run_task2.ipynb` | Thêm 3 bảng | Lệch bảng của Phương tối đa 0,0001% |
| `src/98_compare_results.py`, `tests/`, `run_all.sh` | Mới | Không | Đã chạy trọn |
| `src/99_verify.py` | So mọi cột CSV và parquet | Không | 9/9 |
| `results/doi_chieu/task2/` | Thêm 5 bảng gốc của Phương | Không | Bản sao |
| `demo/ma_nguon/` | Đường dẫn chung, `build.py` tự lấy phông, `chk2.py` ghi trạng thái solver | Không | Bản ghép từ mẫu cũ trùng SHA-256 của bản FINAL |
| `demo/ma_nguon/tpl.html`, `docs/index.html` | Sửa câu chữ ở P1-5 | Không, chỉ chữ | E1–E6, thử giao diện 6/6 |
| `README.md`, `data/README.md`, `demo/bang_chung_kiem_thu/README.md`, `notebooks/README.md` | Cập nhật | Không | Đối chiếu mục G |

## D. Bằng chứng kiểm thử

| Bộ kiểm thử | Kiểm gì | Kết quả lần này | Nhật ký |
| --- | --- | --- | --- |
| `src/99_verify.py` | 9 kiểm tra nhanh trên bộ 4.980 mái | 9/9 đạt | `run_all.log` |
| `tests/kiem_thu.py` | 32 test: dữ liệu, nghiệp vụ, mô hình, tối ưu, demo | 32/32 PASS | `kiem_thu.md` |
| `tests/demo_ui.js` | Màn hình, đề xuất và CSV của demo | 6/6 PASS | `demo_ui.log` |
| `17_acceptance_test_v2_1.py` | 14 kiểm tra nghiệm thu trên bộ v2.1 gồm 5.000 dòng | **13/14 PASS, test 05 FAIL** | `nghiem_thu_14_chay_lai.csv` |
| `chk2.py` | 244 tổ hợp so với MILP | Kém nghiệm MILP tối đa 0,194%, kém cận trên tối đa 0,201% | `so_voi_milp_244_chay_lai.csv` |

**9 và 14 là hai bộ khác nhau.** 14 kiểm tra nghiệm thu bộ v2.1 trước khi lọc, do Như viết, cần dữ liệu gốc. 9 kiểm tra dành cho bảng 4.980 mái và chỉ cần dữ liệu trong kho. Lần chạy ban đầu của nhóm đạt 14/14 (Phụ lục C).

**Vì sao test 05 không đạt ở đây.** Phần không đạt là `rectangularity` tính lại từ polygon: lệch tối đa 2,8e-5 với GEOS 3.13 và 3.14, 3,4e-5 với GEOS 3.11, trong khi ngưỡng là 1e-9. Diện tích, `solidity` và mọi điều kiện về khoảng giá trị đều đạt. Đây là khác biệt giữa phiên bản thư viện, không phải sai dữ liệu. Ngưỡng được giữ nguyên để không nới test cho đẹp. Trong lần chạy này, lớp công trình OSM lấy từ bản shapefile của nhóm thay cho `vietnam.gpkg`.

### So kết quả chạy lại với `results/`

Chạy trọn `run_all.sh` vào thư mục trống, bằng code sau khi sửa. Lần đầu dừng ở `tests/kiem_thu.py` với 31/32: test E3 so demo với lần chạy lại thay vì với bảng gốc mà demo dùng. Sau khi sửa nguồn so sánh trong test, chỉ chạy lại phần kiểm thử và phần so bảng; cả hai lần đều có trong `run_all.log`.

| Nhóm bảng | Kết quả so với `results/` |
| --- | --- |
| 18 bảng tất định: ML, SHAP, K-means, kiểu mái, E3, E4, 28 danh mục, giảm sản lượng OSM | Khớp, lệch tương đối tối đa 2e-16 |
| `e2_decision_regret.csv` (MILP giới hạn 20 giây) | Ở 500 tỷ, lệch 0 ở bốn dòng và 0,0002 điểm phần trăm ở LR log E2; ba con số chính không đổi |
| `e5_robust.csv`, `e6_pvout_noise.csv` | Khớp |
| `source_pools`, `allocation_constraints`, `sensitivity_scenarios` | Mới, 61 dòng khớp bảng của Phương, lệch sản lượng tối đa 0,0001% |
| `external_check_dai_nam.csv` | Chạy riêng bằng `src/30`, giống từng byte |
| `so_du_doan_vs_so_that.csv` | Tổng hợp tay, không có script |

Kiểm tra thêm: mã trong `benchmark_v21.ipynb`, sau khi bổ sung bốn biến còn thiếu, cho R² chia khối trùng hoàn toàn với `src/10`. Dựng lại `data.json` của demo từ bộ v2.1 cũng ra cùng dữ liệu, cùng danh mục MILP.

**Những lần giải dừng theo thời gian.** Ở regret, lần chạy gốc có 4/75 lần giải dừng ở 20 giây: LR log E1 ở 1.500 tỷ (2 lần), LR log E2 ở 100 và 500 tỷ (mỗi mức 1 lần). Nghiệm vẫn khả thi nhưng chưa chứng minh tối ưu. Không lần nào thuộc ba con số 2,37%, 1,99% và 0,0001%, cả 15 lần giải của ba số này đều `OPTIMAL`. Ở lần chạy cuối, chỉ còn 2/75 lần dừng vì máy nhanh hơn lúc đó (`e2_solver_diagnostics_chay_lai.csv`). Ở tối ưu bền vững, 4/5 lần giải dừng ở 100 giây. Các số này có thể đổi nhẹ theo tốc độ máy.

**7.938/7.938** là số vị trí thanh kéo mà danh sách của bộ giải nhanh đạt ràng buộc. Con số này không nói gì về mức tối ưu. **244** là số tổ hợp được so với MILP, không phải bảo đảm cho các tổ hợp còn lại.

### Độ lệch chuẩn của regret

Mục 4.3.4 của báo cáo viết là chưa có độ lệch chuẩn giữa các seed. Số này tính được từ `e2_decision_regret_runs.csv` có sẵn, không cần chạy thêm (500 tỷ, 5 seed):

| Dự đoán | Regret trung bình | Độ lệch chuẩn |
| --- | --- | --- |
| LR log, chỉ diện tích | 2,37% | 0,13 |
| LightGBM, 12 đặc trưng | 1,99% | 0,09 |
| LR log, diện tích và PVOUT | 0,0001% | 0,00004 |

LightGBM có regret thấp hơn ở cả 5 seed, chênh trung bình 0,38 điểm phần trăm (độ lệch chuẩn 0,19). Các seed dùng chung dữ liệu, nên đây là mức ổn định theo cách chia, không phải khoảng tin cậy.

## E. Hướng dẫn tái lập

```bash
git clone https://github.com/hoale31251023504-debug/Project-Machine-Learning.git
cd Project-Machine-Learning
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python src/99_verify.py        # vài giây
python tests/kiem_thu.py       # khoảng 1 phút, test E4 cần Node.js
bash run_all.sh                # khoảng 20 phút trên máy 4 nhân, ghi vào results_chay_lai/
```

Môi trường đã dùng: Linux, Python 3.13, 4 nhân, thư viện đúng `requirements.txt`. Trên Windows, chạy `run_all.sh` bằng Git Bash.

| Phần | Tái lập được đến đâu |
| --- | --- |
| Mô hình, tối ưu, độ nhạy, demo | Đủ dữ liệu trong kho |
| `src/01`, `src/30` | Cần thêm tệp gốc của nhóm và raster Global Solar Atlas |
| `tien_xu_ly/` từ OSM thô | Chưa chạy lại: thiếu `vietnam.gpkg` (1,4 GB) |
| Bảng 4.3, 4.6, 4.7 | Không tái lập được: thiếu hai script của lần chạy v1 và siêu tham số RF, XGBoost v1 |

## F. Cập nhật README

`README.md` ở thư mục gốc đã được viết lại: quy trình bốn bước, cách chạy, bảng nối script với bảng trong báo cáo, kết quả theo câu hỏi nghiên cứu và giới hạn.

## G. Đối chiếu báo cáo, code, CSV, demo và README

| Kết quả | Báo cáo | CSV và tính lại | Demo | README | Khớp |
| --- | --- | --- | --- | --- | --- |
| Số công trình đủ điều kiện | 4.980 | 4.980 | 4.980 | 4.980 | Có |
| R² LR log, chỉ diện tích, chia khối | 0,9997 | 0,99969 | 0,9997 | 0,9997 | Có |
| R² LightGBM, 12 đặc trưng, chia khối | 0,956 | 0,95595 | 0,9560 | 0,956 | Có |
| R² LightGBM, chỉ diện tích, HCMC → Đà Nẵng, chỉ OSM | 0,6394 | 0,63944 | 0,6394 | 0,64 | Có |
| Regret 500 tỷ | 2,37 / 1,99 / 0,0001% | 2,369 / 1,988 / 0,00006% | 2,37 / 1,99 / dưới 0,01% | 2,37 / 1,99% | Có |
| MILP 500 tỷ | 231 mái, 57,912 GWh | 231; 57,912386 | 231; 57,9 | 231; 57,912 | Có |
| Hơn xếp theo diện tích | 2,62% | 2,620% | – | 2,62% | Có |
| Hơn xếp theo lợi ích/chi phí | 0,0025% | 0,00245% | 0,0025% | 0,0025% | Có |
| Trần 10% mỗi phường | −0,161% | −0,1609% | – | 0,16% | Có |
| Sàn 20% cho Đà Nẵng | −0,637% | −0,6369% | – | 0,64% | Có |
| OSM giảm 20% | 39 mái, Jaccard 10,2% | 39; 10,2% | – | 39 mái | Có |
| Nhiễu PVOUT 1% | Jaccard 32,0% | 32,0% | – | 32% | Có |
| Đại Nam, 6 tháng | −1,35% | −1,35% | 1,3% | – | Có |
| PVOUT của hai cụm K-means | "trung bình 3,84 và 3,87" | Đó là trung vị; trung bình là 3,81 và 3,82 | – | – | **Sửa báo cáo** |
| Độ lệch chuẩn của regret | "chưa có" | Có trong CSV | – | Mục D | **Nên bổ sung** |
| Nghiệm thu v2.1 | 14/14 | 14/14 lần gốc, 13/14 lần này | – | Có ghi | Nên thêm chú thích |

Bốn cách gọi cần tách bạch khi trình bày: *ứng viên* (4.980 công trình), *đủ điều kiện dữ liệu* (qua bộ lọc phạm vi và khảo sát, chưa phải thẩm định kết cấu), *được chọn trong mô phỏng* (ví dụ 231 mái), và *đã lắp thực tế* (dự án không có dữ liệu này).

## H. Đánh giá cuối

**Tin được:** các con số chính của báo cáo, quan hệ giữa chúng và khả năng chạy lại từ bộ v2.1.

**Chưa chứng minh được:** sản lượng thật. Nhãn là công thức, nên R² cao chỉ cho thấy mô hình học lại công thức. Phép đối chiếu với hệ Đại Nam mới có một hệ trong sáu tháng.

**Còn phụ thuộc máy:** 2 đến 4 lần giải regret và 4 lần giải tối ưu bền vững dừng theo thời gian.

**Còn thiếu:** hai script v1, dữ liệu OSM thô, và giấy phép cho mã nguồn.
