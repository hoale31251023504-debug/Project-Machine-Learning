# Hướng dẫn chạy & cấu trúc `task1_fix` (Sửa hoàn chỉnh Task 1)

Thư mục này chứa toàn bộ kết quả sửa đổi cho **Task 1 (`submission_task_optimization`)** dựa trên 6 điểm feedback trong file PDF, sử dụng **duy nhất** dữ liệu nền tảng trong thư mục `tiến độ/` (`TaskA_sua_feedback_v2.1`, `results_task1_part2`, `submission_task_optimization`), không thay đổi bất kỳ tệp gốc nào.

## 1. Cách chạy lại

Từ thư mục gốc dự án:

```bash
python -u "tiến độ\task1_fix\run_task1_fix.py"
```

## 2. Danh mục tệp đầu ra chính

- `data_audit_task1_fix.md`: Kiểm tra & đối chiếu tập `buildings_v2_reviewed.parquet` (`v2.1`, 4.980 ứng viên hợp lệ) với Task 1 cũ (4.986 ứng viên).
- `cost_scenarios.csv` & `cost_assumption_sources.xlsx`: Mô hình chi phí 3 mức (`11 / 12,5 / 14` triệu VND/kWp) kèm nguồn kiểm chứng & phân loại độ tin cậy.
- `baseline_area.csv` & `baseline_generation.csv`: Hai phương pháp đối chứng trên cùng tập 4.980 ứng viên.
- `budget_scenarios.csv` & `optimization_results.csv`: So sánh 3 phương pháp qua 3 đơn giá × 7 mức ngân sách (50–2.000 tỷ VND).
- `solver_diagnostics.csv`: Kiểm định solver MILP (`time_limit=45s`, `mip_rel_gap=0.002`), khắc phục triệt để tình trạng 9/21 greedy fallback ở Task 1 cũ.
- `source_scenario_comparison.csv`: Phân tích tách riêng `P1_WB_HCMC` (485), `P2_OSM_HCMC_Danang` (4.495) và `P3_Combined_WB_OSM` (4.980).
- `fairness_diversification_results.csv`: 9 kịch bản phân bổ không gian theo phường/xã mới 2025, thành phố và công trình công (`is_public_facility`).
- `sensitivity_results.csv`: Độ nhạy theo cả đơn giá CAPEX lẫn bất định sản lượng/kỹ thuật (`usable_area_factor`, `power_density`, `pvout`, phạt bất đối xứng OSM/WB).
- `investment_map/investment_map.png`: Bản đồ cập nhật phân biệt WB (ô vuông) và OSM (tròn), hiển thị ranh giới trước 01/07/2025 và ghi chú `representative point`.
- `Báo cáo tóm tắt_Task1_Fix.docx`: Báo cáo tổng hợp chi tiết từng điểm đã sửa.
