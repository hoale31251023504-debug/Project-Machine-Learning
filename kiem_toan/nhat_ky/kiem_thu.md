| Test ID | Nội dung | Expected | Actual | Status |
| --- | --- | --- | --- | --- |
| A1 | Bộ v2.1 đúng bản đã chốt | 5.000 × 116, SHA-256 4b81ce43…f02b, building_id duy nhất | 5000 × 116, 4b81ce43…f02b | PASS |
| A2 | Bảng cho mô hình: kích thước, khoá, nguồn | 4.980 × 52; WB 485, OSM HCM 2.260, OSM ĐN 2.235 | 4980 × 52; 485, 2260, 2235 | PASS |
| A3 | Kiểu số và ô thiếu ở biến mô hình và nhãn | 14 cột kiểu số, 0 ô thiếu hoặc vô hạn | 14 cột kiểu số, 0 ô lỗi | PASS |
| A4 | Bảng mô hình khớp bộ v2.1 (lọc eligible) | 0 ô khác nhau ở các cột chung | 0 ô khác, 49 cột chung | PASS |
| A5 | Fold sinh lại từ seed khớp folds.csv | 10/10 cột fold | 10/10 cột fold | PASS |
| B1 | Công suất = 0,7 × 0,2 × diện tích polygon | lệch ≤ 0,005 kWp (làm tròn 2 chữ số) | lệch lớn nhất 0.0050 kWp | PASS |
| B2 | Nhãn = kWp × PVOUT ngày × 365 (kWh/năm) | sai số tương đối ≤ 1e-4; so với 0,14·A·PVOUT·365 ≤ 1,2e-3 | 4.33e-05; 1.17e-03 | PASS |
| B3 | Giá trị âm, bằng 0 hoặc ngoài khoảng hợp lý | diện tích ≥ 30 m²; PVOUT trong 3–5 kWh/kWp/ngày; nhãn > 0 | diện tích 30.1–41685; PVOUT 3.355–4.202; nhãn nhỏ nhất 5508 | PASS |
| B4 | PVOUT ngày khớp trung bình 12 tháng theo số ngày | lệch tương đối < 0,05% | 0.027% | PASS |
| B5 | Diện tích tính lại từ polygon ở UTM 48N/49N | lệch tương đối < 0,02% | 0.0162% | PASS |
| B6 | Không có công trình bị tính hai lần giữa các nguồn | 0 cặp polygon chồng nhau trên 5% diện tích | 59 cặp chạm cạnh, chồng lớn nhất 0.03% | PASS |
| B7 | Đặc trưng hình học tính lại đúng định nghĩa | log, độ đặc, tỷ lệ cạnh, độ chữ nhật lệch < 2e-4 | lệch lớn nhất 1.8e-04 | PASS |
| C1 | Tập E2 không chứa PVOUT, nhãn, toạ độ, định danh | 12 biến, 0 biến cấm | 12 biến, 0 biến cấm | PASS |
| C2 | Nhóm không gian và pixel PVOUT không bị chia giữa train và test | 147 nhóm, 0 nhóm và 0 pixel bị chia ở 5 seed | 147 nhóm; 0 nhóm, 0 pixel bị chia | PASS |
| C3 | Quy tắc lấy log không phụ thuộc dữ liệu test | cùng quyết định khi chỉ nhìn tập train ở cả 35 lần chia | 0 lần khác | PASS |
| C4 | Mỗi công trình được dự đoán ngoài fold đúng một lần ở mỗi cấu hình | 75 cấu hình × 4.980 | 75 cấu hình, nhãn khớp 100%, fold khớp: True | PASS |
| C5 | R² chia khối tính lại từ dự đoán ngoài fold | LR log E1 0,9997; LightGBM E2 0,956; khớp ml_benchmark.csv | 0.99969; 0.95595; lệch bảng 5e-09 | PASS |
| C6 | Huấn luyện lại HCMC → Đà Nẵng, chỉ OSM, chỉ diện tích | LightGBM 0,639; LR log 0,997 | 0.6394; 0.9971 | PASS |
| C7 | Đối chứng rò rỉ: xáo nhãn trong tập train | R² ≤ 0,05 khi nhãn train bị xáo | R² lớn nhất 0.004 | PASS |
| C8 | Regret ở 500 tỷ (so với sản lượng công thức) | 2,37% / 1,99% / 0,0001%; 15/15 lần giải OPTIMAL | 2.369 ± 0.133; 1.988 ± 0.085; 0.00006 ± 0.00004; 15/15 OPTIMAL | PASS |
| D1 | Giải lại MILP ở 500 tỷ | OPTIMAL, 231 mái, 57,912 GWh, chi ≤ 500 tỷ | OPTIMAL, 231 mái, 57.912386 GWh, 500.0000 tỷ, gap 7.8e-10 | PASS |
| D2 | Mức hơn so với xếp theo diện tích và theo lợi ích/chi phí | +2,62%; +0,0025% | +2.620%; +0.00245% | PASS |
| D3 | Cận trên độc lập với solver (nới lỏng liên tục, Dantzig) | tham lam ≤ MILP ≤ cận trên | MILP thấp hơn cận trên 0.000080% | PASS |
| D4 | MILP đúng trên bài nhỏ, so với liệt kê hết | 20/20 bài 12 mái trùng giá trị tối ưu | 20/20 | PASS |
| D5 | Phân biệt vô nghiệm với hết giờ | INFEASIBLE khi ràng buộc mâu thuẫn; TIME_LIMIT… khi giới hạn rất ngắn | INFEASIBLE; TIME_LIMIT_NO_SOLUTION | PASS |
| D6 | 28 danh mục đã lưu: nhị phân, trong ngân sách, khớp bảng tổng hợp | 28/28 | 28/28 | PASS |
| E1 | Dữ liệu trong demo khớp bảng mô hình | 4.980 mái, cùng thứ tự; diện tích, kWp, sản lượng, nguồn, công trình công khớp | 4980 mái, khớp: True | PASS |
| E2 | docs/index.html được ghép từ đúng mã nguồn demo | giống từng ký tự, trừ phần phông chữ | khớp: True | PASS |
| E3 | Danh mục MILP và điểm số trong demo khớp results/ | 7 mức ngân sách; R² và regret trùng CSV | sản lượng lệch 3.4e-06%; R² lệch 1e-16; regret lệch 4e-16 | PASS |
| E4 | Chạy lại bộ giải nhanh ở mọi vị trí thanh kéo, tính lại ràng buộc từ dữ liệu | 7.938/7.938 đạt; số mái và sản lượng trùng bằng chứng đã lưu | 7938/7938 đạt; 7938/7938 trùng | PASS |
| E5 | Khoảng cách bộ giải nhanh với MILP trong bằng chứng đã lưu | 244 tổ hợp; kém nghiệm MILP ≤ 0,21%, kém cận trên ≤ 0,21% | 244; 0.194% (trung bình 0.019%); 0.201% | PASS |
| E6 | Cách nói trong demo | không còn câu dễ hiểu sai; có ghi bộ giải nhanh không phải MILP | còn 0 câu cần sửa, thiếu 0 câu cảnh báo | PASS |

32 PASS, 0 FAIL, 0 ERROR, 0 SKIP / 32 test
