# Bằng chứng kiểm thử bộ giải nhanh trong demo

Chạy ngày 24/12/2026, ngân sách tối đa 500 tỷ đồng, đơn giá giả định 12,5 triệu đồng/kWp, 4.980 mái của data_chot_v2.1.

## 1. kiem_thu_7938_to_hop.csv
Mỗi dòng là một vị trí của bốn thanh kéo: 9 mức Đà Nẵng x 6 mức trần phường x 7 mức công trình công x 21 mức tính bớt = 7.938.
Danh sách do bộ giải nhanh của demo chọn. Các tỷ lệ và điều kiện đạt được tính lại bằng Python từ dữ liệu gốc, không lấy số của trang.
Kết quả: 7.938/7.938 đạt cả bốn điều kiện (ngân sách, Đà Nẵng, trần phường, công trình công), không danh sách nào trùng mái, và khớp kết luận của demo ở mọi dòng.

## 2. so_voi_milp_244_to_hop.csv
244 tổ hợp chọn sẵn: 240 tổ hợp dạng lưới (Đà Nẵng 0/10/20/30/40; trần 5/10/15/không; công 0/15/30; tính bớt 0/1,5/5/10) và 4 tổ hợp thêm vào, đều cho ra 462 mái. Trong lưới có thêm một tổ hợp 462 mái (30-10-15-10), nên bảng có 5 dòng 462 mái.
So sánh theo sản lượng sau điều chỉnh rủi ro. MILP giải bằng HiGHS, giới hạn 8 giây mỗi lần, sai số mục tiêu 0,002%.
Thấp hơn cận trên của MILP nhiều nhất 0,201%, trung bình 0,043%. Demo ghi "tối đa khoảng 0,21%". Đây là cặp số nên dùng.
Thấp hơn nghiệm MILP nhiều nhất 0,194%, trung bình 0,019%. Số trung bình này đẹp hơn thực chất: 86 lần giải MILP dừng ở 8 giây, và ở 3 tổ hợp nghiệm MILP lúc đó còn kém bộ giải nhanh (nhiều nhất 4,36%, ở tổ hợp 20-10-0-10).
Giải lại ngày 24/12/2026 trên máy 4 nhân: lớn nhất 0,194% và 0,201%, không đổi; 119 lần dừng ở 8 giây (kiem_toan/nhat_ky/so_voi_milp_244_chay_lai.csv).
Đây là kết quả thực nghiệm trên 244 tổ hợp, không phải bảo đảm cho mọi tổ hợp.

## 3. Các danh sách cùng có 462 mái
Số 462 không xác định một danh mục. Có bốn danh sách khác nhau cùng 462 mái, đều với Đà Nẵng từ 30% và trần phường 10%. Hai danh sách hay bị nhầm, cùng mức tính bớt 7%:

| Yêu cầu công trình công | Công trình công thực tế | Đà Nẵng | Phường cao nhất | Chi phí (tỷ) | Sau điều chỉnh (GWh) | So với nghiệm MILP cùng yêu cầu |
|---|---|---|---|---|---|---|
| từ 5% | 18,13% | 31,03% | 9,99% | 499,996875 | 55,926024 | thấp hơn 0,134% (bảng 2) |
| từ 25% | 25,62% | 31,03% | 9,99% | 499,988125 | 55,921923 | thấp hơn 0,127% (milp_rieng_30_10_25_7.csv) |

Con số 18,13% thuộc cấu hình từ 5%, không thuộc cấu hình từ 25%.
Cấu hình 30-10-25-7 không nằm trong 244 tổ hợp của bảng 2. Nó được giải MILP riêng, cùng giới hạn 8 giây, dừng khi hết giờ: nghiệm MILP có 440 mái, bộ giải nhanh thấp hơn cận trên 0,133%.

## 4. Định nghĩa tỷ lệ
Cả ba tỷ lệ (Đà Nẵng, công trình công, phường cao nhất) là chi phí lắp chia cho ngân sách tối đa 500 tỷ, không theo số mái và không chia cho chi phí thực tế. Mẫu số cố định nên không có phép chia cho 0. Sai số cho phép khi kiểm tra trong demo là 0,001 triệu đồng.

## Ghi chú
- Đạt ràng buộc không có nghĩa là tối ưu. Bảng 1 kiểm tra ràng buộc, bảng 2 đo khoảng cách với MILP.
- kWp mỗi mái làm tròn 2 chữ số thập phân, giống bảng danh mục của báo cáo.
- Sản lượng là ước tính theo công thức, không phải điện đo thật.

## Chạy lại (mã trong ma_nguon/)
node kiem_thu_tat_ca.js, rồi python kiem_thu_doc_lap.py <thư mục gốc của kho> <thư mục kết quả>. Phần MILP: python chk2.py i 8 với i từ 0 đến 7, chạy trước bước Python trên. Cần data.json (tạo từ data.py và mlres.py) ở cùng thư mục.

Thử giao diện: python final_check.py (hình, số, CSV, giá trị biên, kéo nhanh, không khả thi). Đường dẫn dùng chung nằm ở duong_dan.py. python build.py ghép lại docs/index.html.

Bản FINAL chỉ đổi nhãn, cách xử lý khi không đạt và phần đầu CSV. Bộ giải và dữ liệu không đổi so với lúc giải MILP. Bảng 1 đã chạy lại trên bản FINAL và trùng khớp. 244 lần giải MILP không giải lại; các nghiệm đã lưu được kiểm lại ràng buộc và khoảng cách.

SHA-256 docs/index.html: 0841a856b8d1db188ea5c005d39f0b671a5509a7f5223c2e797a58fc15a99895
Bản này chỉ sửa bốn câu chữ so với FINAL_Demo_Solar_Rooftop_Optimization.html (SHA-256 9e4eabccbbe992a8e3e57c686917773eb380cf8b25aef07c760da54777bbcb4a). Dữ liệu và solver.js không đổi.
SHA-256 solver.js: 8cd0bbf459dd90de5fd885637d089cc23f5e4be3fae1311961c261216bf9cfa5
