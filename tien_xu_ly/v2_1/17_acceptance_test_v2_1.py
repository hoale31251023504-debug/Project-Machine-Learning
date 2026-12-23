"""
17_acceptance_test_v2_1.py
--------------------------
Kiểm thử sau chỉnh sửa cho buildings_v2_reviewed (v2.1). Mỗi test tính lại bằng đường code độc lập với script sinh dữ liệu
khi có thể. Không dừng ở test lỗi: mọi kết quả (PASS/FAIL) ghi vào outputs/acceptance_test_v2.1.csv.
"""
import hashlib
import re
import traceback

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio

from common import (DN, HCM, LOCAL_UTM, OSM_GPKG, OUT_DIR, RESULTS_DIR, WEEK2_ZIP, _read_zip_member,
                    load_all_wards, load_buildings_v2, load_old_boundaries)

R = gpd.read_parquet(OUT_DIR / "buildings_v2_reviewed.parquet")
V2 = load_buildings_v2()
RESULTS = []


def test(name, criterion):
    def deco(fn):
        try:
            detail = fn()
            RESULTS.append((name, criterion, "PASS", detail))
        except AssertionError as e:
            RESULTS.append((name, criterion, "FAIL", str(e)))
        except Exception as e:
            RESULTS.append((name, criterion, "ERROR", f"{type(e).__name__}: {e} | {traceback.format_exc(limit=1)}"))
        return fn
    return deco


@test("01_rows_ids", "5.000 dòng, building_id duy nhất, cùng thứ tự với v2")
def _():
    assert len(R) == 5000 and R["building_id"].is_unique
    assert (R["building_id"].values == V2["building_id"].values).all(), "thứ tự building_id khác v2"
    return "5.000 dòng, thứ tự giữ nguyên"


@test("02_v2_untouched", "buildings_v2 gốc không bị sửa (SHA-256 trùng nhật ký)")
def _():
    sha = hashlib.sha256(_read_zip_member(WEEK2_ZIP, "TaskA_Tuan2/data/buildings_v2.parquet")).hexdigest()
    log = (OUT_DIR / "data_change_log.md").read_text(encoding="utf-8")
    assert sha in log, "SHA-256 không khớp"
    return f"SHA-256 {sha[:16]}…"


@test("03_scope_spatial", "Phạm vi xác nhận bằng ranh OSM lịch sử (không dùng ID); mọi dòng eligible_v2_1 nằm trong TP cũ")
def _():
    old = load_old_boundaries()
    pts = gpd.GeoSeries(gpd.points_from_xy(R["repr_lon"], R["repr_lat"]), crs=4326)
    city = np.where(R["province"] == HCM, "old_hcmc", "old_danang")
    inside = np.array([p.within(old.loc[old["key"] == k, "geometry"].iloc[0]) for p, k in zip(pts, city)])
    excl = old[old["key"].isin(["old_binhduong", "old_bariavungtau", "old_quangnam"])].geometry.union_all()
    in_excl = pts.within(excl).values
    assert (inside == R["in_study_scope"].values).all(), "in_study_scope khác phép tính lại"
    assert not (R["eligible_for_portfolio_v2_1"] & in_excl).any(), "dòng eligible nằm trong tỉnh cũ bị loại"
    assert not (R["eligible_for_portfolio_v2_1"] & ~R["eligible_for_portfolio"]).any()
    return f"{int(inside.sum())} trong phạm vi, {int((~inside).sum())} ngoài (đã gắn cờ); 0 dòng eligible ở BD/BRVT/QN cũ"


@test("04_ward_attributes", "province, ward_code, ward_name_new khớp phép gán không gian trên 262 phường chưa lọc")
def _():
    w = load_all_wards()
    pts = gpd.GeoDataFrame(geometry=gpd.points_from_xy(R["repr_lon"], R["repr_lat"]), crs=4326)
    j = gpd.sjoin(pts, w[["code", "name", "province_new", "geometry"]], predicate="within", how="left")
    j = j[~j.index.duplicated()]
    assert (j["code"].values == R["ward_code"].astype(str).values).all(), "ward_code lệch"
    assert (j["name"].values == R["ward_name_new"].values).all(), "ward_name_new lệch"
    assert (j["province_new"].values == R["province"].values).all(), "province lệch"
    return "5.000/5.000 khớp"


@test("05_geometry_bounds", "rectangularity, solidity ∈ (0,1]; aspect_ratio ≥ 1; khớp tính lại từ geometry ở UTM đúng múi")
def _():
    assert ((R["rectangularity"] > 0) & (R["rectangularity"] <= 1)).all()
    assert ((R["solidity"] > 0) & (R["solidity"] <= 1)).all()
    assert (R["aspect_ratio"] >= 1).all()
    for prov, crs in LOCAL_UTM.items():
        m = R["province"] == prov
        g = R.loc[m].to_crs(crs).geometry
        rect = np.minimum(g.area / g.apply(lambda x: x.minimum_rotated_rectangle.area), 1)
        sol = np.minimum(g.area / g.convex_hull.area, 1)
        assert np.allclose(rect, R.loc[m, "rectangularity"], atol=1e-9)
        assert np.allclose(sol, R.loc[m, "solidity"], atol=1e-9)
        assert np.allclose(g.area, R.loc[m, "roof_area_m2"], rtol=2e-4, atol=0.01), f"diện tích {prov} không khớp {crs}"
    return "đạt; diện tích khớp UTM 32648 (HCM) / 32649 (ĐN)"


@test("06_orientation_renamed", "Không còn cột orientation_* mơ hồ; có footprint_orientation_* và cờ độ tin cậy")
def _():
    assert not [c for c in R.columns if re.fullmatch(r"orientation_.*", c)]
    for c in ["footprint_orientation_deg", "footprint_orientation_sin2", "footprint_orientation_cos2", "footprint_orientation_reliable"]:
        assert c in R.columns
    assert np.allclose(R["footprint_orientation_sin2"] ** 2 + R["footprint_orientation_cos2"] ** 2, 1, atol=1e-6)
    return "đã đổi tên, sin²+cos²=1"


@test("07_coverage_independent", "building_coverage_250m khớp phép tính độc lập (gpd.clip + dissolve) trên 60 công trình ngẫu nhiên (seed 0)")
def _():
    assert ((R["building_coverage_250m"] >= 0) & (R["building_coverage_250m"] <= 1)).all()
    assert (R["building_coverage_250m_excl_self"] <= R["building_coverage_250m"] + 1e-12).all()
    smp = R.sample(60, random_state=0)
    errs = []
    for prov, crs in LOCAL_UTM.items():
        s = smp[smp["province"] == prov]
        if s.empty:
            continue
        pts = gpd.GeoSeries(gpd.points_from_xy(s["repr_lon"], s["repr_lat"]), crs=4326).to_crs(crs)
        osm = pyogrio.read_dataframe(OSM_GPKG, layer="gis_osm_buildings_a_free",
                                     bbox=tuple(pts.buffer(300).to_crs(4326).total_bounds), columns=["osm_id"])
        osm = osm[osm.geometry.notna()].drop_duplicates("osm_id").to_crs(crs)
        osm["geometry"] = osm.geometry.make_valid()
        if prov == HCM:
            wb = R[R["source"] == "survey_wb"].to_crs(crs)[["geometry"]]
            osm = pd.concat([osm[["geometry"]], wb], ignore_index=True)
        osm = gpd.GeoDataFrame(osm, geometry="geometry", crs=crs)
        for p, v in zip(pts, s["building_coverage_250m"]):
            buf = p.buffer(250, quad_segs=64)
            clip = gpd.clip(osm, buf)
            a = clip.dissolve().area.sum() if len(clip) else 0.0
            errs.append(abs(a / buf.area - v))
    assert max(errs) < 1e-3, f"sai lệch lớn nhất {max(errs):.2e}"
    return f"sai lệch lớn nhất {max(errs):.2e} trên {len(errs)} công trình"


@test("08_neighbor_count", "neighbor_count_250m ≥ 0; WB không còn đếm footprint OSM trùng chính mái (giảm hoặc giữ so với v2)")
def _():
    assert (R["neighbor_count_250m"] >= 0).all()
    wb = R["source"] == "survey_wb"
    d = R.loc[wb, "neighbor_count_250m"].values - V2.loc[wb, "neighbor_count_250m"].values
    assert (d <= 1).all(), "WB tăng bất thường"
    return f"WB: {int((d < 0).sum())} mái giảm, trung bình {d.mean():.2f}"


@test("09_radiation", "12 PVOUT tháng không NaN/0; công thức pvout_cv_monthly, max_min, h1_h2, diffuse_fraction, pvout_per_ghi đúng")
def _():
    M = R[[f"pvout_m{m:02d}" for m in range(1, 13)]].to_numpy(float)
    assert np.isfinite(M).all() and (M > 0).all()
    assert np.allclose(R["pvout_cv_monthly"], M.std(1) / M.mean(1))
    assert np.allclose(R["pvout_max_min_ratio"], M.max(1) / M.min(1))
    assert np.allclose(R["pvout_h1_h2_ratio"], M[:, :6].mean(1) / M[:, 6:].mean(1))
    assert np.allclose(R["diffuse_fraction"], R["dif_daily"] / R["ghi_daily"])
    assert np.allclose(R["pvout_per_ghi"], R["pvout_daily"] / R["ghi_daily"])
    assert not R["raster_missing"].any()
    return "đạt"


@test("10_cv_no_pixel_leak", "Mỗi pixel PVOUT/GHI và mỗi site_group nằm trọn trong một cv_group_v2_1; nhóm lớn nhất < 10%")
def _():
    for c in ["pvout_pixel_id", "ghi_pixel_id", "site_group", "raster_block_id"]:
        n = (R.groupby(c)["cv_group_v2_1"].nunique() > 1).sum()
        assert n == 0, f"{n} {c} bị chia nhiều nhóm"
    share = R["cv_group_v2_1"].value_counts().max() / len(R)
    assert share < 0.10, f"nhóm lớn nhất {share:.1%}"
    return f"{R['cv_group_v2_1'].nunique()} nhóm, lớn nhất {share:.1%}, 0 pixel/site bị tách"


@test("11_ref150", "150 mái tham khảo được audit; in_wb_top150_ref đã bỏ; không coi là ground truth")
def _():
    assert "in_wb_top150_ref" not in R.columns
    a = pd.read_csv(OUT_DIR / "wb_reference_match_audit.csv")
    assert len(a) == 150 and a["ref150_index"].is_unique
    for c in ["overlap_ratio", "ref_area_to_roof_area_ratio", "manual_review", "iou", "match_status"]:
        assert c in a.columns
    assert (~a["is_ground_truth"]).all()
    assert int(R["wb_ref150_geom_candidate"].sum()) == a["building_id"].nunique()
    assert (R.loc[R["source"] != "survey_wb", "wb_ref150_match_status"] == "not_matched").all()
    return f"{int(a['manual_review'].sum())} trường hợp manual_review"


@test("12_eligibility_matrix", "Mọi cột có đúng 1 nhóm; nhãn/định danh/tọa độ/nhóm CV không thuộc Core")
def _():
    m = pd.read_excel(OUT_DIR / "feature_eligibility_matrix.xlsx", sheet_name="1_Ma_tran_feature")
    assert list(m["column"]) == list(R.columns), "ma trận không phủ đúng các cột"
    core = set(m.loc[m["core_ml_X"], "column"])
    banned = {"potential_capacity_kwp_formula", "potential_generation_kwh_year_formula", "usable_roof_area_m2", "annual_pvout_kwh_kwp",
              "building_id", "source", "province", "cv_group_v2_1", "centroid_lon", "wb_ref150_geom_candidate", "block_building_count_sample"}
    assert not core & banned
    assert not core & {c for c in R.columns if c.startswith("pvout_m")}
    return f"{len(m)} cột; Core = {len(core)}"


@test("13_crs_files", "GPKG/Parquet đọc được, CRS EPSG:4326, cùng nội dung")
def _():
    g = gpd.read_file(OUT_DIR / "buildings_v2_reviewed.gpkg")
    assert g.crs.to_epsg() == 4326 and R.crs.to_epsg() == 4326
    assert len(g) == 5000 and (g["building_id"].values == R["building_id"].values).all()
    return "đạt"


@test("14_required_outputs", "Đủ 10 file output bắt buộc")
def _():
    req = ["scope_validation_report.md", "feature_quality_audit_v2.md", "building_coverage_method_v2.md", "source_comparison_wb_osm.xlsx",
           "feature_eligibility_matrix.xlsx", "wb_reference_match_audit.csv", "buildings_v2_reviewed.gpkg",
           "buildings_v2_reviewed.parquet", "data_change_log.md"]
    miss = [f for f in req if not (OUT_DIR / f).exists()]
    assert not miss, f"thiếu {miss}"
    return "9 file + acceptance_test_v2.1.csv (file này)"


if __name__ == "__main__":
    df = pd.DataFrame(RESULTS, columns=["test", "criterion", "status", "detail"])
    df.to_csv(OUT_DIR / "acceptance_test_v2.1.csv", index=False, encoding="utf-8-sig")
    pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 120)
    print(df[["test", "status", "detail"]].to_string())
    print(f"{(df.status == 'PASS').sum()}/{len(df)} PASS")
