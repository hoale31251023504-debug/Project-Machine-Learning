"""
18_feedback_report.py - Bảng báo cáo phản hồi feedback Task 1 & Task 2 (md + xlsx), số liệu đọc từ outputs/ và results/.
"""
import importlib

import pandas as pd

from common import OUT_DIR, RESULTS_DIR, md_table, md_to_docx

write_xlsx = importlib.import_module("15_source_comparison").write_xlsx


def main():
    R = pd.read_parquet(OUT_DIR / "buildings_v2_reviewed.parquet")
    acc = pd.read_csv(OUT_DIR / "acceptance_test_v2.1.csv")
    ref = pd.read_csv(OUT_DIR / "wb_reference_match_audit.csv")
    cov = pd.read_csv(RESULTS_DIR / "building_coverage_compare.csv").set_index("source")
    sim = pd.read_csv(RESULTS_DIR / "radiation_fold_leak_simulation.csv")
    cvg = pd.read_csv(RESULTS_DIR / "radiation_cv_group_info.csv").iloc[0]
    wd = pd.read_csv(RESULTS_DIR / "scope_ward_check.csv")
    geo = pd.read_csv(RESULTS_DIR / "geometry_audit_summary.csv").set_index("feature")
    n_out = int((~R["in_study_scope"]).sum())
    leak_v2 = sim[(sim.pixel == "pvout") & (sim.group_col == "cv_group_site_block")]["n_buildings_in_split_pixels"].mean()
    vc = ref["match_status"].value_counts()
    agree = int(wd["agree_id_vs_spatial"].sum())
    wb = cov.loc["survey_wb"]
    acc_s = f"{(acc.status == 'PASS').sum()}/{len(acc)} PASS"

    rows = [
        # ---------- Task 1 ----------
        ["Task 1", "T1.1", "WB rooftop và OSM building footprint chưa đồng nhất về bản chất",
         "Lập bảng so sánh WB/OSM (bản chất, phạm vi, diện tích, nhãn kỹ thuật, vai trò) kèm thống kê định lượng; ghi quy tắc 'không gọi footprint OSM là mái nhà khảo sát' vào ma trận feature; gắn `source` vào nhóm Leakage/prohibited",
         "WB: 499 mái lớn (trung vị ~5.262 m²), có roof_type/cờ khảo sát; OSM: footprint (trung vị ~94 m² HCM), ~85% building_type unknown, roof_type unknown",
         "source_comparison_wb_osm.xlsx; feature_quality_audit_v2.md §5", "Đã xử lý"],
        ["Task 1", "T1.2", "orientation_deg chỉ mô tả hướng hình học footprint",
         "Đổi tên orientation_deg/sin2/cos2 → footprint_orientation_*; thêm cờ footprint_orientation_reliable (aspect_ratio ≥ 1,10); xếp góc thô vào Descriptive-only",
         f"{int((~R['footprint_orientation_reliable']).sum())} footprint gần vuông có hướng không ổn định",
         "feature_quality_audit_v2.md §2.4; data_change_log.md", "Đã sửa"],
        ["Task 1", "T1.3", "building_coverage_250m sai lệch do cộng toàn bộ polygon theo điểm đại diện",
         "Viết lại theo đúng định nghĩa BCR: vùng đệm 250 m → giao từng polygon → hợp (union) loại chồng lấn → chia diện tích vùng đệm; thêm bản excl_self",
         f"WB: trung vị {wb.cov_v2_median:.3f} → {wb.cov_v2_1_median:.3f}, max {wb.cov_v2_max:.3f} → {wb.cov_v2_1_max:.3f}; {int(wb.n_cov_diff_gt_0_05)}/499 mái lệch > 0,05",
         "building_coverage_method_v2.md", "Đã sửa"],
        ["Task 1", "T1.4", "Phạm vi hành chính cũ lọc qua ngưỡng ID, cần kiểm chứng độc lập",
         "Trích ranh TP.HCM cũ, Đà Nẵng cũ, Bình Dương, BR-VT, Quảng Nam cũ từ OSM (boundary=historic); giao không gian với 262 phường mới và từng công trình",
         f"ID khớp không gian {agree}/262 phường; phát hiện {n_out} công trình nằm trong phần đất tỉnh cũ bị loại → gắn cờ",
         "scope_validation_report.md", "Đã kiểm chứng + sửa"],
        ["Task 1", "T1.5", "in_wb_top150_ref là kết quả ghép hình học, không phải ground truth",
         "Bỏ cột in_wb_top150_ref; thay bằng wb_ref150_geom_candidate + wb_ref150_match_status; audit 150 cặp với overlap, IoU, tỷ lệ diện tích, ghi chú ref; is_ground_truth = False",
         f"confident {vc.get('geometric_match_confident', 0)}, ref_flagged {vc.get('geometric_match_ref_flagged', 0)}, needs_review {vc.get('geometric_candidate_needs_review', 0)}",
         "wb_reference_match_audit.csv", "Đã xử lý"],
        # ---------- Task 2 ----------
        ["Task 2", "NV1.1", "Kiểm tra province, ward_code, ward_name_new",
         "Gán lại phường bằng điểm đại diện trên 262 phường mới chưa lọc rồi so khớp", "5.000/5.000 khớp", "scope_validation_report.md §3", "Đạt"],
        ["Task 2", "NV1.2", "Đối chiếu tọa độ từng công trình với ranh giới nghiên cứu",
         "Point-in-polygon với ranh TP cũ (OSM lịch sử), khoảng cách tới ranh", f"{5000 - n_out} trong phạm vi, {n_out} ngoài", "results/scope_building_check.csv", "Đã sửa (gắn cờ)"],
        ["Task 2", "NV1.3", "Kiểm tra polygon sát ranh giới hoặc ngoài phạm vi",
         "Cờ scope_near_old_boundary_100m, scope_footprint_crosses_old_boundary; tỷ lệ footprint trong TP cũ",
         f"{int(R['scope_near_old_boundary_100m'].sum())} sát ranh < 100 m; {int(R['scope_footprint_crosses_old_boundary'].sum())} cắt ranh", "scope_validation_report.md §4", "Đạt"],
        ["Task 2", "NV1.4", "Kiểm tra ngưỡng ID trong load_scoped_wards()",
         "So tập phường chọn theo ID với tập chọn theo ≥ 50% diện tích trong TP cũ", f"Khớp {agree}/262; nhưng 11 phường vắt ranh → lọc theo phường chưa đủ", "results/scope_ward_check.csv", "Đạt (có lưu ý)"],
        ["Task 2", "NV1.5", "Bằng chứng số công trình giữ / loại / không gán phường",
         "Đếm trên toàn bộ footprint OSM trong bbox mỗi thành phố và trên mẫu 5.000", "Bảng hạng mục 1–6", "results/scope_population_counts.csv", "Đạt"],
        ["Task 2", "NV2.1", "Kiểm tra mrr_length_m, mrr_width_m, aspect_ratio, rectangularity, solidity, num_vertices",
         "Tính lại độc lập từ geometry ở UTM đúng múi", f"Chênh lớn nhất: diện tích {geo.loc['roof_area_m2','max_abs_diff_vs_recompute']:.3g} m² (làm tròn), các biến MRR = 0",
         "results/geometry_audit_summary.csv", "Đạt"],
        ["Task 2", "NV2.2", "Xử lý rectangularity > 1 do tái chiếu",
         "Chặn trên = 1 cho rectangularity và solidity; cờ geom_ratio_clipped",
         f"rectangularity: {int(geo.loc['rectangularity','n_value_gt_1'])} dòng; solidity: {int(geo.loc['solidity','n_value_gt_1'])} dòng", "data_change_log.md", "Đã sửa"],
        ["Task 2", "NV2.3", "Xác nhận CRS HCM 32648, ĐN 32649", "So diện tích lưu với đo ở múi đúng/sai", "Khớp múi đúng; đo nhầm 48N/49N lệch ~0,05–0,5% diện tích", "results/crs_check.csv", "Đạt"],
        ["Task 2", "NV2.4", "Hệ tọa độ chung cho spatial block không làm sai đo đạc",
         "Rà soát: centroid_x/y_utm48n chỉ dùng tạo mã khối; ô 2 km tại ĐN đo ở 49N", "Không cột đo nào dùng tọa độ 48N chung", "feature_quality_audit_v2.md §2.3", "Đạt"],
        ["Task 2", "NV2.5–2.6", "Đổi tên/diễn giải orientation; không gọi là hướng mái/tấm pin", "Như T1.2", "", "data_change_log.md", "Đã sửa"],
        ["Task 2", "NV3.1–3.4", "Tính BCR bằng vùng đệm, giao polygon, tổng diện tích trong vùng đệm, chia diện tích vùng đệm", "Như T1.3", "Giữ tên Building Coverage Ratio vì đã giao chính xác",
         "building_coverage_method_v2.md", "Đã sửa"],
        ["Task 2", "NV3.5", "Loại đếm trùng chính công trình, kiểm tra chồng lấn", "Union trong vùng đệm; OSM chồng > 50% mái WB gộp làm một; thêm building_coverage_250m_excl_self",
         "482 footprint OSM trùng mái WB được gộp", "building_coverage_method_v2.md §2", "Đã sửa"],
        ["Task 2", "NV3.6", "neighbor_count_250m trừ đúng công trình hiện tại (WB vs OSM)",
         "Loại chính công trình theo danh tính thay cho trừ 1", f"WB: {int(wb.n_neighbor_changed)}/499 đổi, trung bình {wb.mean_neighbor_diff:.2f}; OSM TP.HCM thay đổi nhỏ (trung bình {cov.loc['osm_hcmc'].mean_neighbor_diff:+.2f})",
         "building_coverage_method_v2.md §4", "Đã sửa"],
        ["Task 2", "NV4.1–4.3", "12 biến PVOUT tháng; công thức 5 biến; thiếu raster thay bằng 0?",
         "Trích lại 15 raster tại cùng điểm; tính lại công thức", "0 NaN, 0 giá trị 0, khớp raster; không có thay 0", "results/radiation_raster_check.csv", "Đạt"],
        ["Task 2", "NV4.4", "Xác định công trình dùng chung pixel raster", "Mã pixel PVOUT 30″, GHI 9″", "HCM 427 pixel PVOUT cho 2.760 công trình; ĐN 248 cho 2.240",
         "results/radiation_shared_pixels.csv", "Đạt"],
        ["Task 2", "NV4.5", "Spatial fold: cùng pixel xuất hiện ở train và validation?",
         "Mô phỏng 5 fold × 5 seed; tạo raster_block_id căn lưới GSA (0,025° = 3×3 pixel PVOUT) + cv_group_v2_1",
         f"v2: trung bình {leak_v2:.0f} công trình trong pixel bị tách fold → v2.1: 0; {int(cvg.n_cv_group_v2_1)} nhóm, lớn nhất {cvg.largest_group_share:.1%}",
         "results/radiation_fold_leak_simulation.csv", "Đã sửa"],
        ["Task 2", "NV4.6", "Tách riêng đặc trưng mùa vụ", "Xếp vào Sensitivity/Descriptive-only, ghi lý do", "Không thuộc Core", "feature_eligibility_matrix.xlsx", "Đã xử lý"],
        ["Task 2", "NV5", "Bảng so sánh WB/OSM + kiểm tra 150 mái (overlap_ratio, ref_area_to_roof_area_ratio, manual_review)",
         "Như T1.1, T1.5", f"{int(ref['manual_review'].sum())} trường hợp manual_review", "source_comparison_wb_osm.xlsx; wb_reference_match_audit.csv", "Đã xử lý"],
        ["Task 2", "NV6.1", "Tạo phiên bản mới chỉ khi có thay đổi thực sự; giữ nguyên buildings_v2",
         "Có thay đổi thật → tạo buildings_v2_reviewed (v2.1); v2 không sửa (kiểm tra SHA-256)", "5.000 dòng × 116 cột", "data_change_log.md", "Đã làm"],
        ["Task 2", "NV6.2", "Bảng phân loại feature 5 nhóm", "Ma trận 116 cột × (Core, Sensitivity, Descriptive, Leakage/prohibited, Optimization)", "Core = 12 biến hình học",
         "feature_eligibility_matrix.xlsx", "Đã làm"],
        ["Task 2", "NV6.3", "Kiểm thử sau chỉnh sửa", "14 test, có tính lại độc lập", acc_s, "acceptance_test_v2.1.csv", "Đạt"],
    ]
    fb = pd.DataFrame(rows, columns=["Nguồn feedback", "Mã", "Nội dung feedback / yêu cầu", "Đã thực hiện", "Kết quả / số liệu", "File bằng chứng", "Trạng thái"])

    extra = pd.DataFrame([
        ["Chốt phạm vi theo trao đổi nhóm (Hòa)", "Dùng bản đồ phường/xã mới nhưng chỉ phân tích địa bàn TP.HCM cũ và Đà Nẵng cũ, vì BD, BRVT, QN cũ không có dữ liệu", "Ghi vào scope_validation_report.md §1; kiểm chứng bằng ranh không gian"],
        ["Phát hiện 6 công trình ngoài phạm vi", "Quy tắc ID đúng ở cấp phường nhưng Phường Ngũ Hành Sơn (1,7%) và Phường Long Bình (3,1%) chứa đất Quảng Nam/Bình Dương cũ; 6 công trình mẫu rơi đúng phần đất đó", "Gắn in_study_scope = False, eligible_for_portfolio_v2_1 = False; không xóa dòng"],
        ["Khối CV căn theo lưới raster", "Gộp khối 2 km + pixel tạo nhóm chiếm ~41% dữ liệu → không dùng được; chuyển sang raster_block_id", "cv_group_v2_1: 147 nhóm, lớn nhất 7,3%"],
        ["Khối CV ≈ 2,8 km – ngoại lệ có chủ đích với quy tắc 3 (1–2 km)", "0,025° là ô nhỏ nhất khớp cả lưới PVOUT 30″ và GHI 9″; ô 1,85 km vẫn để ≈ 490 công trình rò rỉ pixel GHI, ô 1,4 km để ≈ 1.840 công trình rò rỉ pixel PVOUT",
         "Chọn 2,8 km để kiểm định không rò rỉ; spatial_block_id (2 km) giữ để so sánh độ nhạy. Bảng so sánh: feature_quality_audit_v2.md §4.4"],
        ["building_coverage_250m_excl_self", "Coverage gồm chính công trình có chứa một phần diện tích mái (liên quan nhãn)", "Bản excl_self là bản được phép dùng ở độ nhạy; bản gồm self chỉ mô tả"],
        ["Cờ chất lượng hình học", "geom_ratio_clipped, geom_is_multipart, footprint_orientation_reliable", "Phục vụ phân tích độ nhạy"],
        ["Phân loại ghi chú bộ 150 ref", "Trạng thái 'Tốt', 'Nhà xưởng' là mô tả; chỉ 'Xem lại', 'Loại', 'không phù hợp' mới là cờ rà soát", "match_status có 4 mức"],
        ["Bổ sung eligible_for_portfolio_v2_1", "Bằng eligible_for_portfolio AND in_study_scope", "Bộ lọc chung cho Hào và Phương"],
        ["Ranh tham chiếu lưu kèm gói", "data/reference/old_province_boundaries_osm.gpkg", "Tái lập được, không phụ thuộc ID"],
        ["Pipeline đọc trực tiếp từ zip", "Không giải nén/sửa bài nộp Tuần 1–2", "Tái lập bằng CHAY_LAI_V2_1.bat"],
        ["Gói bàn giao ban_giao_v2.1.zip cho Hào và Phương", "Để hai bạn dùng chung một phiên bản dữ liệu chốt mà không phải mở thư mục kiểm định hay zip cũ",
         "Dữ liệu v2.1 + ma trận feature + từ điển + hướng dẫn Word; bảng tổng hợp tính lại trên v2.1; phần còn dùng được của Tuần 1–2 (đã rà soát 97/97 file zip cũ)"],
        ["Báo cáo dạng Word", "Tuần 1–2 nộp báo cáo .docx", "BaoCao_phan_hoi_feedback.docx (cùng nội dung bản .md/.xlsx)"],
        ["Vẽ lại bộ bản đồ trên v2.1", "Bản đồ Tuần 2 vẽ từ v2 (còn 6 công trình ngoài phạm vi, khối 2 km cũ, cột in_wb_top150_ref)",
         "outputs/ban_do_v2_1/: 5 PNG 300 DPI (thêm bản đồ mật độ 250 m v2.1, ranh TP cũ, đánh dấu công trình bị loại) + bản đồ tương tác; script src/20_build_maps_v2_1.py"],
    ], columns=["Bổ sung ngoài feedback", "Lý do", "Kết quả"])

    accept = pd.DataFrame([
        ["Xác nhận phạm vi địa lý bằng kiểm tra không gian, không chỉ dựa vào mã ID", "Đạt", "scope_validation_report.md; test 03, 04"],
        ["Không gọi footprint OSM là mái nhà khảo sát", "Đạt", "source_comparison_wb_osm.xlsx; ma trận feature (quy tắc)"],
        ["Các đặc trưng hình học có công thức và đơn vị rõ ràng", "Đạt", "feature_quality_audit_v2.md §2.1; data_dictionary_v2_1.csv"],
        ["Mọi thay đổi đều truy vết được", "Đạt", "data_change_log.md; src/10–18; results/"],
        ["Hào và Phương dùng cùng một phiên bản dữ liệu đã chốt", "Đạt", "buildings_v2_reviewed.parquet (data_version = v2.1), eligible_for_portfolio_v2_1, cv_group_v2_1"],
    ], columns=["Điều kiện nghiệm thu", "Trạng thái", "Bằng chứng"])

    write_xlsx(OUT_DIR / "BaoCao_phan_hoi_feedback.xlsx", [("1_Phan_hoi_feedback", fb), ("2_Bo_sung_them", extra),
                                                             ("3_Dieu_kien_nghiem_thu", accept), ("4_Acceptance_test", acc)])
    L = ["# Báo cáo phản hồi feedback – Task A – sửa theo feedback Tuần 1 & Tuần 2 (buildings_v2 → v2.1)\n",
         "Bảng dưới đây liệt kê từng ý feedback của Task 1 và từng yêu cầu Task 2: đã làm gì, kết quả, và file chứng minh. "
         "Bản Excel: `BaoCao_phan_hoi_feedback.xlsx`.\n",
         "## 1. Phản hồi từng ý feedback\n", md_table(fb), "",
         "## 2. Các sửa đổi / bổ sung ngoài feedback\n", md_table(extra), "",
         "## 3. Điều kiện nghiệm thu\n", md_table(accept), "",
         f"## 4. Kết quả acceptance test v2.1: {acc_s}\n", md_table(acc[["test", "status", "detail"]]), "",
         "## 5. Việc chưa làm / hạn chế còn lại\n",
         "- Nhãn *_formula vẫn là ước tính công thức (0,70 × 0,20 kWp/m² × PVOUT), không phải đo thực tế – không thuộc phạm vi sửa của Task A.",
         "- 28 cặp ghép 150 mái cần người xem ảnh để xác nhận (`manual_review = True`); script chỉ gắn cờ, không tự quyết.",
         "- Coverage dùng toàn bộ diện tích vùng đệm làm mẫu số (kể cả mặt nước); độ đầy đủ của OSM khác nhau theo khu vực.",
         "- Hình EDA Tuần 1 giữ nguyên (tính trên 5.000 công trình gồm 6 công trình ngoài phạm vi; ảnh hưởng không đáng kể)."]
    (OUT_DIR / "BaoCao_phan_hoi_feedback.md").write_text("\n".join(L), encoding="utf-8")
    md_to_docx("\n".join(L), OUT_DIR / "BaoCao_phan_hoi_feedback.docx")
    print(fb[["Mã", "Trạng thái"]].to_string())


if __name__ == "__main__":
    main()
