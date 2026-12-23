"""
16_build_reviewed_dataset.py  (Nhiệm vụ 6 - Hoàn thiện bộ dữ liệu bàn giao)
---------------------------------------------------------------------------
Ghép các sửa đổi của NV1–NV5 vào buildings_v2 (KHÔNG ghi đè v2) -> buildings_v2_reviewed (v2.1):
  outputs/buildings_v2_reviewed.gpkg, outputs/buildings_v2_reviewed.parquet (+ .csv phẳng trong results/)
  outputs/feature_eligibility_matrix.xlsx
  outputs/data_change_log.md
  outputs/feature_quality_audit_v2.md   (ghép các mục kiểm định)
  results/data_dictionary_v2_1.csv
"""
import hashlib
import io

import numpy as np
import pandas as pd

from common import OUT_DIR, RESULTS_DIR, WEEK1_ZIP, WEEK2_ZIP, _read_zip_member, load_buildings_v2, load_week2_csv, md_table, write_csv

import importlib
xlsx_writer = importlib.import_module("15_source_comparison").write_xlsx

RENAME = {"orientation_deg": "footprint_orientation_deg", "orientation_sin2": "footprint_orientation_sin2",
          "orientation_cos2": "footprint_orientation_cos2"}
MONTH_GEN = [f"generation_kwh_m{m:02d}_formula" for m in range(1, 13)]
MONTH_PV = [f"pvout_m{m:02d}" for m in range(1, 13)]

# ------------------------- phân loại feature -------------------------
CORE = {
    "roof_area_m2": "Diện tích footprint/mái – biến hình học gốc (lưu ý nhãn = 0,14 × diện tích × PVOUT: báo R² chỉ-diện-tích song song)",
    "log_roof_area_m2": "log diện tích",
    "perimeter_m": "Chu vi (UTM đúng múi)", "compactness": "4πA/P²",
    "mrr_length_m": "Cạnh dài MRR", "mrr_width_m": "Cạnh ngắn MRR", "aspect_ratio": "Dài/rộng MRR",
    "rectangularity": "A/A_MRR, đã chặn ≤ 1", "solidity": "A/A_hull, đã chặn ≤ 1", "num_vertices": "Số đỉnh",
    "footprint_orientation_sin2": "Hướng trục dài FOOTPRINT (không phải hướng mái/tấm pin), mã hóa tuần hoàn",
    "footprint_orientation_cos2": "Hướng trục dài FOOTPRINT (không phải hướng mái/tấm pin), mã hóa tuần hoàn",
}
SENS = {
    "pvout_daily": "Bức xạ: gần hằng số trong thành phố, tách rời giữa 2 TP; là thừa số của nhãn sản lượng",
    "ghi_daily": "Như trên", "dni_daily": "Như trên", "dif_daily": "Như trên", "gti_daily": "Như trên",
    "temp_c": "Như trên", "opta_deg": "Góc nghiêng tối ưu GSA (không phải độ dốc mái thật)",
    "diffuse_fraction": "Bức xạ, hằng số theo pixel", "pvout_per_ghi": "Bức xạ, hằng số theo pixel",
    "pvout_std_monthly": "Mùa vụ – tách rời 2 TP (≈ mã thành phố)", "pvout_cv_monthly": "Mùa vụ – tách rời 2 TP (≈ mã thành phố)",
    "pvout_max_min_ratio": "Mùa vụ – tách rời 2 TP", "pvout_h1_h2_ratio": "Mùa vụ",
    "dist_to_city_center_km": "Ngữ cảnh đô thị; phụ thuộc chọn tâm OSM",
    "dist_to_major_road_m": "Ngữ cảnh đô thị; độ phủ đường OSM khác nhau",
    "building_coverage_250m_excl_self": "Mật độ footprint đã số hóa (v2.1, bỏ chính công trình); độ phủ OSM khác nhau theo khu",
    "neighbor_count_250m": "Số công trình khác trong 250 m (v2.1); phụ thuộc độ phủ OSM",
    "osm_landuse_class": "Tag landuse OSM; nhiều 'none'",
    "building_type": "WB: land_use khảo sát; OSM: ≈85% unknown – không tương đương giữa nguồn",
    "ward_area_km2": "Diện tích phường – thuộc tính hành chính, không phải của công trình",
}
for m in MONTH_PV:
    SENS[m] = "PVOUT tháng – mùa vụ; thừa số của nhãn tháng"
DESC = {
    "building_coverage_250m": "Coverage gồm cả chính công trình → chứa một phần diện tích mái (rò rỉ nhẹ về diện tích); chỉ mô tả",
    "footprint_orientation_deg": "Góc thô [0,180) – không dùng trực tiếp trong mô hình (biến tuần hoàn)",
    "footprint_orientation_reliable": "Cờ chất lượng hướng footprint",
    "pvout_peak_month": "Tháng đỉnh – phân loại, gần như theo thành phố", "pvout_trough_month": "Tháng đáy",
    "raw_tag": "Tag gốc", "roof_type": "Chỉ WB có giá trị; OSM = unknown", "district_name": "Quận 2017 (chỉ WB)",
    "ward_name_2017": "Phường 2017 (chỉ WB)", "ward_name_new": "Tên phường mới",
    "fragment_count": "Số mảnh mái WB", "is_fragment": "Mái WB nhiều mảnh", "geom_is_multipart": "Cờ MultiPolygon",
    "geom_ratio_clipped": "Cờ đã chặn rectangularity/solidity", "scope_status": "Trạng thái phạm vi",
    "scope_repr_in_old_city": "Cờ phạm vi", "scope_dist_to_old_boundary_m": "Khoảng cách tới ranh TP cũ",
    "scope_near_old_boundary_100m": "Cờ sát ranh", "scope_footprint_crosses_old_boundary": "Cờ cắt ranh",
    "scope_ward_code_recheck_ok": "Cờ kiểm tra mã phường", "wb_ref150_match_status": "Kết quả ghép hình học 150 mái – KHÔNG phải ground truth",
    "pvout_pixel_n_buildings": "Số công trình chung pixel PVOUT", "data_version": "Phiên bản dữ liệu",
}
PROHIBITED = {
    "usable_roof_area_m2": "Nhãn công thức (0,70 × diện tích)", "potential_capacity_kwp_formula": "NHÃN Y (kWp)",
    "potential_generation_kwh_year_formula": "NHÃN Y (kWh/năm)", "annual_pvout_kwh_kwp": "Thừa số trực tiếp của nhãn",
    "block_building_count_sample": "Đếm dòng mẫu theo khối – phụ thuộc cách lấy mẫu",
    "building_id": "Định danh", "source_id": "Định danh", "source": "Mã nguồn – rò rỉ cách chọn mẫu (WB = mái lớn)",
    "province": "Mã thành phố – cấm trong mô hình chuyển giao", "ward_code": "Mã hành chính (dùng làm nhóm/ràng buộc)",
    "centroid_x_utm48n": "Tọa độ – rò rỉ không gian", "centroid_y_utm48n": "Tọa độ", "centroid_lon": "Tọa độ", "centroid_lat": "Tọa độ",
    "repr_lon": "Tọa độ", "repr_lat": "Tọa độ",
    "spatial_block_id": "Nhóm CV", "spatial_block_1km_id": "Nhóm CV", "cv_group": "Nhóm CV (v1)",
    "cv_group_site_block": "Nhóm CV (v2) – có rò rỉ pixel, thay bằng cv_group_v2_1", "cv_group_v2_1": "Nhóm CV CHÍNH (groups=)",
    "raster_block_id": "Khối căn lưới raster", "pvout_pixel_id": "Định danh pixel", "ghi_pixel_id": "Định danh pixel",
    "site_group": "Nhóm cơ sở", "site_size": "Số mái cùng cơ sở – chỉ có ở WB (rò rỉ nguồn)",
    "eligible_for_portfolio": "Bộ lọc (v2)", "eligible_for_portfolio_v2_1": "Bộ lọc chính v2.1", "in_study_scope": "Bộ lọc phạm vi",
    "surveyor_excluded": "Cờ khảo sát WB", "survey_note_uncertain": "Cờ khảo sát WB", "raster_missing": "Cờ chất lượng",
    "wb_ref150_geom_candidate": "Ghép hình học 150 mái – KHÔNG dùng làm nhãn phân loại chuẩn",
    "is_public_facility": "Ràng buộc tối ưu (từ building_type)", "policy_segment": "Ràng buộc tối ưu", "size_tier": "Phân tầng từ diện tích (= hàm của diện tích)",
}
for m in MONTH_GEN:
    PROHIBITED[m] = "Nhãn tháng (công thức)"
OPTIM = {
    "potential_capacity_kwp_formula": "Công suất (kWp) – quy mô đầu tư/chi phí",
    "potential_generation_kwh_year_formula": "Sản lượng (kWh/năm) – lợi ích",
    "usable_roof_area_m2": "Diện tích lắp đặt", "roof_area_m2": "Baseline xếp theo diện tích",
    "eligible_for_portfolio_v2_1": "Lọc ứng viên (eligible & in_study_scope)", "in_study_scope": "Lọc phạm vi",
    "province": "Ràng buộc/kịch bản theo thành phố", "ward_code": "Ràng buộc công bằng phường", "ward_name_new": "Hiển thị",
    "is_public_facility": "Ràng buộc công trình công (Chỉ thị 10)", "policy_segment": "Phân khúc chính sách", "size_tier": "Phân tầng quy mô",
    "building_type": "Ràng buộc loại công trình", "survey_note_uncertain": "Kịch bản bất định (WB)",
}
for m in MONTH_GEN:
    OPTIM[m] = "Sản lượng tháng (kịch bản mùa vụ)"


def classify(col):
    if col in CORE:
        return "Core ML feature", CORE[col]
    if col in SENS:
        return "Sensitivity-only feature", SENS[col]
    if col in PROHIBITED:
        return "Leakage/prohibited feature", PROHIBITED[col]
    if col in DESC:
        return "Descriptive-only feature", DESC[col]
    if col == "geometry":
        return "Descriptive-only feature", "Hình học EPSG:4326"
    return "Descriptive-only feature", "Mô tả"


def main():
    v2 = load_buildings_v2()
    assert len(v2) == 5000 and v2["building_id"].is_unique
    sha = hashlib.sha256(_read_zip_member(WEEK2_ZIP, "TaskA_Tuan2/data/buildings_v2.parquet")).hexdigest()
    scope = pd.read_parquet(RESULTS_DIR / "scope_flags_for_v2_1.parquet")
    geom = pd.read_parquet(RESULTS_DIR / "geometry_fixed_for_v2_1.parquet")
    cov = pd.read_parquet(RESULTS_DIR / "coverage_fixed_for_v2_1.parquet")
    rad = pd.read_parquet(RESULTS_DIR / "radiation_fixed_for_v2_1.parquet")
    ref = pd.read_parquet(RESULTS_DIR / "ref150_fixed_for_v2_1.parquet")
    for t in (scope, geom, cov, rad, ref):
        assert len(t) == 5000 and set(t["building_id"]) == set(v2["building_id"])

    r = v2.copy()
    old = v2.drop(columns="geometry").copy()
    r = r.drop(columns=["in_wb_top150_ref"]).rename(columns=RENAME)
    idx = r["building_id"]

    def put(df, cols):
        m = df.set_index("building_id").loc[idx]
        for c in cols:
            r[c] = m[c].values
    put(geom, ["rectangularity", "solidity", "geom_ratio_clipped", "footprint_orientation_reliable", "geom_is_multipart"])
    put(cov, ["building_coverage_250m", "building_coverage_250m_excl_self", "neighbor_count_250m"])
    put(scope, ["in_study_scope", "scope_status", "scope_repr_in_old_city", "scope_dist_to_old_boundary_m",
                "scope_near_old_boundary_100m", "scope_footprint_crosses_old_boundary", "scope_ward_code_recheck_ok"])
    put(rad, ["pvout_pixel_id", "ghi_pixel_id", "pvout_pixel_n_buildings", "raster_block_id", "cv_group_v2_1"])
    put(ref, ["wb_ref150_geom_candidate", "wb_ref150_match_status"])
    r["eligible_for_portfolio_v2_1"] = r["eligible_for_portfolio"] & r["in_study_scope"]
    r["data_version"] = "v2.1"

    # thứ tự cột: theo v2 (đã đổi tên), chèn cột mới cạnh cột liên quan, geometry cuối
    base = [RENAME.get(c, c) for c in v2.columns if c not in ("geometry", "in_wb_top150_ref")]
    after = {
        "eligible_for_portfolio": ["eligible_for_portfolio_v2_1", "in_study_scope", "scope_status", "scope_repr_in_old_city",
                                   "scope_dist_to_old_boundary_m", "scope_near_old_boundary_100m",
                                   "scope_footprint_crosses_old_boundary", "scope_ward_code_recheck_ok"],
        "solidity": ["geom_ratio_clipped", "geom_is_multipart"],
        "footprint_orientation_cos2": ["footprint_orientation_reliable"],
        "building_coverage_250m": ["building_coverage_250m_excl_self"],
        "cv_group_site_block": ["raster_block_id", "cv_group_v2_1", "pvout_pixel_id", "ghi_pixel_id", "pvout_pixel_n_buildings"],
        "size_tier": ["wb_ref150_geom_candidate", "wb_ref150_match_status"],
    }
    order = []
    for c in base:
        order.append(c)
        order += after.get(c, [])
    order += ["data_version", "geometry"]
    assert set(order) == set(r.columns), set(r.columns) ^ set(order)
    r = r[order]

    for ext in ("gpkg", "parquet"):
        p = OUT_DIR / f"buildings_v2_reviewed.{ext}"
        if p.exists():
            p.unlink()
    r.to_parquet(OUT_DIR / "buildings_v2_reviewed.parquet", index=False)
    r.to_file(OUT_DIR / "buildings_v2_reviewed.gpkg", driver="GPKG", layer="buildings_v2_reviewed")
    flat = pd.DataFrame(r.drop(columns="geometry"))
    flat.to_csv(RESULTS_DIR / "buildings_v2_reviewed.csv", index=False, encoding="utf-8-sig")

    # ------------------------- thay đổi giá trị -------------------------
    changes = []
    def diff(col_old, col_new, tol=1e-12):
        a, bb = old[col_old].values, flat[col_new].values
        if a.dtype.kind in "fi" and bb.dtype.kind in "fi":
            return int((np.abs(a.astype(float) - bb.astype(float)) > tol).sum())
        return int((pd.Series(a).astype(str).values != pd.Series(bb).astype(str).values).sum())
    unchanged = [c for c in old.columns if c in flat.columns]
    n_unchanged_cols = sum(diff(c, c) == 0 for c in unchanged)

    # ------------------------- từ điển + ma trận -------------------------
    d2 = load_week2_csv("data_dictionary_buildings_v2.csv").set_index("column")
    inv = {v: k for k, v in RENAME.items()}
    rows = []
    new_desc = {
        "eligible_for_portfolio_v2_1": "eligible_for_portfolio AND in_study_scope – bộ lọc ứng viên chính từ v2.1",
        "in_study_scope": "True nếu điểm đại diện nằm trong TP.HCM cũ / Đà Nẵng cũ (ranh OSM lịch sử) – NV1",
        "scope_status": "in_scope / outside_old_city / excluded_hoang_sa / unassignable_no_ward",
        "scope_repr_in_old_city": "Điểm đại diện trong ranh TP cũ", "scope_dist_to_old_boundary_m": "Khoảng cách điểm đại diện tới ranh TP cũ (m, UTM)",
        "scope_near_old_boundary_100m": "Cách ranh TP cũ < 100 m", "scope_footprint_crosses_old_boundary": "Footprint cắt ranh TP cũ",
        "scope_ward_code_recheck_ok": "ward_code khớp khi gán lại bằng phép không gian trên 262 phường chưa lọc",
        "geom_ratio_clipped": "rectangularity hoặc solidity từng > 1 (sai số tái chiếu) và đã chặn về 1",
        "geom_is_multipart": "Geometry là MultiPolygon",
        "footprint_orientation_reliable": "aspect_ratio ≥ 1,10 (trục dài xác định ổn định)",
        "building_coverage_250m_excl_self": "Tỷ lệ diện tích hợp footprint KHÁC trong vùng đệm 250 m (giao hình học) – NV3",
        "raster_block_id": "Khối 0,025° căn theo lưới raster GSA (3×3 pixel PVOUT) – NV4",
        "cv_group_v2_1": "Nhóm CV chính: liên thông (raster_block_id, site_group); không pixel nào vắt qua 2 nhóm",
        "pvout_pixel_id": "Hàng_cột pixel PVOUT 30″", "ghi_pixel_id": "Hàng_cột pixel GHI/DIF 9″",
        "pvout_pixel_n_buildings": "Số công trình mẫu dùng chung pixel PVOUT",
        "wb_ref150_geom_candidate": "Có ứng viên ghép hình học với 150 mái tham khảo (thay in_wb_top150_ref); không phải ground truth",
        "wb_ref150_match_status": "geometric_match_confident / geometric_match_ref_flagged / geometric_candidate_needs_review / not_matched",
        "data_version": "Phiên bản dữ liệu",
        "building_coverage_250m": "v2.1: area(∪(footprint ∩ vùng đệm 250 m)) / area(vùng đệm), gồm cả chính công trình",
        "neighbor_count_250m": "v2.1: số công trình KHÁC (footprint ≥ 10 m², điểm đại diện trong 250 m), OSM trùng mái WB gộp làm một",
        "rectangularity": "A / A_MRR, chặn ≤ 1 (v2.1)", "solidity": "A / A_convex_hull, chặn ≤ 1 (v2.1)",
    }
    for c in r.columns:
        grp, why = classify(c)
        oc = inv.get(c, c)
        src = d2.loc[oc] if oc in d2.index else None
        status = "mới v2.1" if src is None else ("đổi tên" if c in inv else ("sửa giá trị" if c in (
            "rectangularity", "solidity", "building_coverage_250m", "neighbor_count_250m") else "giữ nguyên"))
        rows.append({
            "column": c, "v2_name": oc if src is not None else "", "change_vs_v2": status,
            "dtype": str(r[c].dtype), "unit": (src["unit"] if src is not None else "-"),
            "meaning": new_desc.get(c, src["meaning"] if src is not None else ""),
            "feature_class": grp,
            "core_ml_X": c in CORE, "sensitivity_only": c in SENS, "descriptive_only": grp == "Descriptive-only feature",
            "prohibited_in_X": c in PROHIBITED, "optimization_variable": c in OPTIM,
            "reason_or_note": why, "optimization_role": OPTIM.get(c, ""),
            "n_missing": int(r[c].isna().sum()) if c != "geometry" else 0,
        })
    dd = pd.DataFrame(rows)
    write_csv(dd, RESULTS_DIR / "data_dictionary_v2_1.csv")
    summary = dd.groupby("feature_class").agg(n_columns=("column", "count"), columns=("column", lambda s: ", ".join(s))).reset_index()
    opt = dd[dd["optimization_variable"]][["column", "optimization_role", "feature_class"]]
    summary = pd.concat([summary, pd.DataFrame([{"feature_class": "Optimization variable (cờ riêng, có thể trùng nhóm khác)",
                                                  "n_columns": len(opt), "columns": ", ".join(opt["column"])}])], ignore_index=True)
    rules = pd.DataFrame({"Quy tắc sử dụng": [
        "Lọc dữ liệu phân tích chính: eligible_for_portfolio_v2_1 == True (đã gồm in_study_scope).",
        "Hào (ML, RQ2): X chính = 12 biến 'Core ML feature'. Luôn báo kèm baseline chỉ-diện-tích vì nhãn là công thức 0,14 × diện tích × PVOUT.",
        "Chia CV: groups = cv_group_v2_1 (thay cv_group_site_block). Chia ngẫu nhiên chỉ để so sánh.",
        "Sensitivity-only: chỉ thêm trong mô hình mở rộng/độ nhạy, báo riêng; không dùng biến bức xạ/mùa vụ trong mô hình chuyển giao HCM↔ĐN.",
        "Descriptive-only: chỉ dùng mô tả, bản đồ, EDA.",
        "Leakage/prohibited: không bao giờ đưa vào X (nhãn, thừa số nhãn, định danh, tọa độ, nhóm CV, cờ lọc, ghép 150 mái).",
        "Phương (tối ưu, RQ3–RQ4): dùng các cột 'optimization_variable = True' làm lợi ích, chi phí, ràng buộc; nhãn *_formula là ước tính công thức.",
        "wb_ref150_* là kết quả ghép hình học – không phải nhãn phân loại chuẩn/ground truth.",
        "footprint_orientation_* là hướng footprint – không gọi là hướng mái/hướng tấm pin.",
        "OSM là footprint công trình – không gọi là mái nhà khảo sát.",
    ]})
    xlsx_writer(OUT_DIR / "feature_eligibility_matrix.xlsx", [
        ("1_Ma_tran_feature", dd.drop(columns=["n_missing"])), ("2_Tom_tat_nhom", summary),
        ("3_Bien_toi_uu", opt), ("4_Quy_tac", rules)])

    # ------------------------- change log -------------------------
    n_scope = int((~r["in_study_scope"]).sum())
    ch = [
        ("Đổi tên", "orientation_deg / orientation_sin2 / orientation_cos2", "footprint_orientation_deg / _sin2 / _cos2", "5.000 (chỉ đổi tên, giá trị giữ nguyên)", "NV2 – không gọi là hướng mái/tấm pin"),
        ("Sửa giá trị", "rectangularity", "min(rectangularity, 1)", str(diff("rectangularity", "rectangularity", tol=0)), "NV2 – sai số tái chiếu > 1"),
        ("Sửa giá trị", "solidity", "min(solidity, 1)", f"{diff('solidity', 'solidity', tol=0)} (vượt 1 tối đa 4,4e-16)", "NV2 – sai số dấu phẩy động > 1"),
        ("Sửa công thức", "building_coverage_250m", "Giao hình học + hợp loại trùng / diện tích vùng đệm", f"{diff('building_coverage_250m', 'building_coverage_250m', tol=1e-6)} khác > 1e-6; {diff('building_coverage_250m', 'building_coverage_250m', tol=0.01)} khác > 0,01; {diff('building_coverage_250m', 'building_coverage_250m', tol=0.05)} khác > 0,05", "NV3"),
        ("Sửa công thức", "neighbor_count_250m", "Loại chính công trình theo danh tính; OSM trùng mái WB gộp", str(diff("neighbor_count_250m", "neighbor_count_250m")), "NV3"),
        ("Xóa + thay thế", "in_wb_top150_ref", "wb_ref150_geom_candidate + wb_ref150_match_status", f"{int(old['in_wb_top150_ref'].sum())} → {int(r['wb_ref150_geom_candidate'].sum())} True", "NV5 – ghép hình học, không phải ground truth"),
        ("Thêm cột", "—", "in_study_scope, scope_status, scope_* (6 cột)", f"{n_scope} dòng in_study_scope = False", "NV1"),
        ("Thêm cột", "—", "eligible_for_portfolio_v2_1", f"{int(r['eligible_for_portfolio_v2_1'].sum())} True (v2: {int(old['eligible_for_portfolio'].sum())})", "NV1 – bộ lọc chính"),
        ("Thêm cột", "—", "geom_ratio_clipped, geom_is_multipart, footprint_orientation_reliable", f"{int(r['geom_ratio_clipped'].sum())} clipped; {int((~r['footprint_orientation_reliable']).sum())} hướng không ổn định", "NV2"),
        ("Thêm cột", "—", "building_coverage_250m_excl_self", "5.000", "NV3"),
        ("Thêm cột", "—", "raster_block_id, cv_group_v2_1, pvout_pixel_id, ghi_pixel_id, pvout_pixel_n_buildings", f"{r['cv_group_v2_1'].nunique()} nhóm CV", "NV4 – chống rò rỉ pixel"),
        ("Thêm cột", "—", "data_version", "5.000 = 'v2.1'", "NV6"),
    ]
    ch = pd.DataFrame(ch, columns=["Loại", "Cột v2", "Cột/giá trị v2.1", "Số dòng ảnh hưởng", "Lý do / nhiệm vụ"])
    L = ["# Nhật ký thay đổi dữ liệu so với buildings_v2 (data_change_log)\n",
         "*Sinh bởi `src/16_build_reviewed_dataset.py`.*\n",
         "## 1. Phiên bản\n",
         f"- **Đầu vào (không sửa):** `TaskA_Tuan2_nop.zip → TaskA_Tuan2/data/buildings_v2.parquet`, SHA-256 `{sha}`; 5.000 dòng × {len(v2.columns)} cột.",
         "- **Hai bài nộp cũ chỉ được đọc, không sửa** (đối chiếu SHA-256 để kiểm tra về sau):",
         *[f"  - `{z.name}`: {z.stat().st_size:,} byte, SHA-256 `{hashlib.sha256(z.read_bytes()).hexdigest()}`".replace(",", ".")
           for z in (WEEK1_ZIP, WEEK2_ZIP)],
         f"- **Đầu ra:** `outputs/buildings_v2_reviewed.parquet` / `.gpkg` (layer `buildings_v2_reviewed`), 5.000 dòng × {len(r.columns)} cột (gồm geometry), `data_version = 'v2.1'`.",
         "- buildings_v2 được **giữ nguyên toàn bộ**; v2.1 là bản mới vì có thay đổi thực sự (sửa công thức coverage, phát hiện công trình ngoài phạm vi, rò rỉ pixel trong fold).",
         "- Thứ tự 5.000 `building_id` giữ nguyên; không xóa dòng nào (dòng ngoài phạm vi chỉ bị gắn cờ).\n",
         "## 2. Danh sách thay đổi\n", md_table(ch), "",
         f"Các cột v2 khác ({n_unchanged_cols}/{len(unchanged)} cột trùng tên) **giữ nguyên giá trị** (kiểm tra từng ô).\n",
         "## 3. Hướng dẫn chuyển code từ v2 sang v2.1\n",
         "```python",
         "df = gpd.read_parquet('outputs/buildings_v2_reviewed.parquet')",
         "df = df[df['eligible_for_portfolio_v2_1']]           # thay cho eligible_for_portfolio",
         "groups = df['cv_group_v2_1']                          # thay cho cv_group_site_block",
         "# orientation_deg/_sin2/_cos2 -> footprint_orientation_deg/_sin2/_cos2",
         "# in_wb_top150_ref -> wb_ref150_geom_candidate (chỉ mô tả, không làm nhãn)",
         "```\n",
         "## 4. Các công trình bị loại khỏi phạm vi phân tích\n",
         md_table(flat.loc[~flat["in_study_scope"], ["building_id", "source", "ward_code", "ward_name_new", "scope_status", "scope_dist_to_old_boundary_m"]], floatfmt=".1f"),
         ""]
    (OUT_DIR / "data_change_log.md").write_text("\n".join(L), encoding="utf-8")

    # ------------------------- feature quality audit -------------------------
    sec = lambda n: (RESULTS_DIR / n).read_text(encoding="utf-8")
    cls_tab = summary[["feature_class", "n_columns"]]
    A = ["# Kiểm định chất lượng đặc trưng buildings_v2 → v2.1 (feature_quality_audit_v2)\n",
         "*Sinh bởi `src/12`–`16`. Mọi số liệu truy về `results/`.*\n",
         "## 1. Tóm tắt kết luận\n",
         md_table(pd.DataFrame([
             ["Phạm vi địa lý", "ĐẠT sau sửa", f"Kiểm chứng bằng ranh OSM lịch sử; {n_scope} công trình rơi vào phần đất tỉnh cũ bị loại → in_study_scope = False"],
             ["Hình học", "ĐẠT sau sửa", "Khớp tính lại; chặn rectangularity/solidity > 1; CRS 32648/32649 đúng; orientation đổi tên footprint_orientation_*"],
             ["building_coverage_250m", "ĐÃ SỬA", "Giao hình học + hợp loại trùng; thêm bản excl_self"],
             ["neighbor_count_250m", "ĐÃ SỬA", "Loại chính công trình theo danh tính; WB không còn đếm footprint OSM trùng"],
             ["Bức xạ 12 tháng", "ĐẠT", "0 thiếu, 0 giá trị 0, khớp raster; công thức đúng"],
             ["Spatial fold", "ĐÃ SỬA", "Pixel vắt khối 2 km → cv_group_v2_1 căn lưới raster, 0 rò rỉ pixel"],
             ["Mùa vụ", "TÁCH RIÊNG", "Sensitivity/Descriptive-only, không vào feature set chính"],
             ["150 mái tham khảo", "RÀ SOÁT", "Ghép hình học, có danh sách manual_review; không phải ground truth"],
         ], columns=["Hạng mục", "Kết quả", "Ghi chú"])), "",
         "## 1b. Phân nhóm feature (chi tiết: `feature_eligibility_matrix.xlsx`)\n", md_table(cls_tab), "",
         "Core ML features: " + ", ".join(f"`{c}`" for c in CORE) + ".\n",
         sec("_section_geometry.md"), sec("_section_coverage.md"), sec("_section_radiation.md"), sec("_section_sources.md")]
    (OUT_DIR / "feature_quality_audit_v2.md").write_text("\n".join(A), encoding="utf-8")
    print(ch.to_string()); print(summary[["feature_class", "n_columns"]]); print(r.shape)


if __name__ == "__main__":
    main()
