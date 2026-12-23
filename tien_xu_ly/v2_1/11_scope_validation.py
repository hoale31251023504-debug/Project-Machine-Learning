"""
11_scope_validation.py  (Nhiệm vụ 1 - Kiểm định phạm vi địa lý)
------------------------------------------------------------------
Kiểm chứng ĐỘC LẬP phạm vi nghiên cứu bằng phép toán không gian, không dựa vào ngưỡng ID:
  - TP.HCM: chỉ địa bàn TP.HCM cũ; Đà Nẵng: chỉ địa bàn Đà Nẵng cũ (đất liền, theo quyết định nhóm).
  - Dùng đơn vị phường/xã mới năm 2025 để phân tích.
  - Không mở rộng sang Bình Dương cũ, Bà Rịa - Vũng Tàu cũ, Quảng Nam cũ.
Nguồn kiểm chứng: ranh giới tỉnh cũ của OSM (boundary=historic) - xem 10_extract_reference_boundaries.py.

Đầu ra:
  results/scope_ward_check.csv         262 phường/xã mới: tỷ lệ diện tích nằm trong từng tỉnh cũ, so với quy tắc ID
  results/scope_building_check.csv     5.000 công trình: điểm đại diện, footprint, phường tính lại, khoảng cách tới ranh
  results/scope_population_counts.csv  Số footprint OSM giữ / loại / không gán được phường (bằng chứng toàn tập)
  results/scope_flags_for_v2_1.parquet Cờ để ghép vào buildings_v2_reviewed
  outputs/scope_validation_report.md
"""
import time

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio

from common import (DN, HCM, LOCAL_UTM, OSM_GPKG, OUT_DIR, RESULTS_DIR, id_threshold_selected,
                    load_all_wards, load_buildings_v2, load_old_boundaries, md_table, write_csv)

OLD_KEYS = ["old_hcmc", "old_danang", "old_binhduong", "old_bariavungtau", "old_quangnam"]
CITY_KEY = {HCM: "old_hcmc", DN: "old_danang"}
NEAR_BOUNDARY_M = 100.0
HOANG_SA_ID = 20333   # Đặc khu Hoàng Sa: nhóm đã chốt chỉ lấy Đà Nẵng cũ phần đất liền


def ward_level(wards, old):
    rows = []
    for prov, crs in LOCAL_UTM.items():
        w = wards[wards["province_new"] == prov].to_crs(crs)
        o = old[old["key"].isin(OLD_KEYS)].to_crs(crs)
        for _, r in w.iterrows():
            a = r.geometry.area
            rec = {"id": r["id_int"], "code": r["code"], "name": r["name"], "province_new": prov,
                   "ward_area_km2": a / 1e6}
            for _, ob in o.iterrows():
                rec[f"share_in_{ob['key']}"] = r.geometry.intersection(ob.geometry).area / a
            rows.append(rec)
    df = pd.DataFrame(rows).fillna(0.0)
    df["id_rule_selected"] = id_threshold_selected(df.rename(columns={"id": "id_int"}))
    city_share = np.where(df["province_new"] == HCM, df["share_in_old_hcmc"], df["share_in_old_danang"])
    df["share_in_old_city"] = city_share
    df["spatial_in_old_city"] = df["share_in_old_city"] >= 0.5
    df["spatial_selected"] = df["spatial_in_old_city"] & (df["id"] != HOANG_SA_ID)
    df["boundary_ward"] = (df["share_in_old_city"] > 0.005) & (df["share_in_old_city"] < 0.995)
    df["agree_id_vs_spatial"] = df["id_rule_selected"] == df["spatial_selected"]
    excl_cols = ["share_in_old_binhduong", "share_in_old_bariavungtau", "share_in_old_quangnam"]
    df["dominant_old_unit"] = df[[f"share_in_{k}" for k in OLD_KEYS]].idxmax(axis=1).str.replace("share_in_", "")
    df.loc[df[[f"share_in_{k}" for k in OLD_KEYS]].max(axis=1) < 0.5, "dominant_old_unit"] = "none_>=50%"
    df["max_share_excluded_province"] = df[excl_cols].max(axis=1)
    return df


def building_level(b, wards, old):
    pts = gpd.GeoDataFrame({"building_id": b["building_id"].values},
                           geometry=gpd.points_from_xy(b["repr_lon"], b["repr_lat"]), crs=4326)
    # (1) phường tính lại từ TOÀN BỘ 262 phường (không lọc ID)
    j = gpd.sjoin(pts, wards[["code", "name", "province_new", "id_int", "geometry"]], how="left", predicate="within")
    j = j[~j.index.duplicated(keep="first")]
    out = pd.DataFrame({
        "building_id": b["building_id"].values, "source": b["source"].values, "province": b["province"].values,
        "ward_code": b["ward_code"].astype(str).values, "ward_name_new": b["ward_name_new"].values,
        "ward_code_recomputed": j["code"].values, "ward_name_recomputed": j["name"].values,
        "province_recomputed": j["province_new"].values, "ward_id_recomputed": j["id_int"].values,
    })
    out["ward_code_match"] = out["ward_code"] == out["ward_code_recomputed"].astype(str)
    out["ward_name_match"] = out["ward_name_new"].astype(str).str.strip() == out["ward_name_recomputed"].astype(str).str.strip()
    out["province_match"] = out["province"] == out["province_recomputed"]

    # (2) điểm đại diện trong ranh tỉnh/thành cũ, khoảng cách tới ranh, footprint cắt ranh
    out["repr_in_old_city"] = False
    out["repr_in_excluded_province"] = False
    out["dist_repr_to_old_boundary_m"] = np.nan
    out["footprint_within_old_city"] = False
    out["footprint_share_in_old_city"] = np.nan
    for prov, crs in LOCAL_UTM.items():
        m = (b["province"] == prov).values
        city = old[old["key"] == CITY_KEY[prov]].to_crs(crs).geometry.iloc[0]
        excl = old[old["key"].isin(["old_binhduong", "old_bariavungtau", "old_quangnam"])].to_crs(crs).geometry.union_all()
        p = pts[m].to_crs(crs).geometry
        fp = b[m].to_crs(crs).geometry
        out.loc[m, "repr_in_old_city"] = p.within(city).values
        out.loc[m, "repr_in_excluded_province"] = p.within(excl).values
        out.loc[m, "dist_repr_to_old_boundary_m"] = p.distance(city.boundary).values
        out.loc[m, "footprint_within_old_city"] = fp.within(city).values
        out.loc[m, "footprint_share_in_old_city"] = (fp.intersection(city).area / fp.area).values
    out["near_old_boundary_100m"] = out["dist_repr_to_old_boundary_m"] < NEAR_BOUNDARY_M
    out["footprint_crosses_old_boundary"] = out["repr_in_old_city"] & ~out["footprint_within_old_city"]
    out["ward_in_id_rule"] = id_threshold_selected(pd.DataFrame({
        "province_new": out["province_recomputed"], "id_int": out["ward_id_recomputed"].fillna(-1)}))
    out["scope_status"] = np.select(
        [out["province_recomputed"].isna(),
         out["repr_in_excluded_province"] | ~out["repr_in_old_city"],
         out["ward_id_recomputed"] == HOANG_SA_ID],
        ["unassignable_no_ward", "outside_old_city", "excluded_hoang_sa"], default="in_scope")
    return out


def population_counts(wards, old, ward_df):
    """Bằng chứng toàn tập: footprint OSM trong bbox mỗi thành phố được giữ/loại/không gán phường."""
    rows = []
    sel_codes = set(ward_df.loc[ward_df["spatial_selected"], "code"])
    for prov, crs in LOCAL_UTM.items():
        w = wards[wards["province_new"] == prov]
        osm = pyogrio.read_dataframe(OSM_GPKG, layer="gis_osm_buildings_a_free",
                                     bbox=tuple(w.total_bounds), columns=["osm_id"])
        osm = osm[osm.geometry.notna() & ~osm.geometry.is_empty].drop_duplicates("osm_id")
        rp = gpd.GeoDataFrame({"osm_id": osm["osm_id"].values},
                              geometry=osm.to_crs(crs).geometry.representative_point().to_crs(4326).values, crs=4326)
        j = gpd.sjoin(rp, wards[["code", "province_new", "geometry"]], how="left", predicate="within")
        j = j[~j.index.duplicated(keep="first")]
        city = old[old["key"] == CITY_KEY[prov]].geometry.iloc[0]
        in_old = rp.within(city).values
        excl = old[old["key"].isin(["old_binhduong", "old_bariavungtau", "old_quangnam"])].geometry.union_all()
        in_excl = rp.within(excl).values
        code = j["code"].values
        in_sel = pd.Series(code).isin(sel_codes).values
        no_ward = pd.isna(code)
        same_prov = (j["province_new"] == prov).values
        rows += [
            {"province": prov, "category": "1_osm_footprints_in_bbox", "n": len(rp)},
            {"province": prov, "category": "2_unassignable_no_new_ward (biển/ngoài ranh phường)", "n": int(no_ward.sum())},
            {"province": prov, "category": "3_in_other_new_province", "n": int((~no_ward & ~same_prov).sum())},
            {"province": prov, "category": "4_excluded_old_province (BD/BRVT/QN cũ)", "n": int((~no_ward & same_prov & ~in_sel & in_excl).sum())},
            {"province": prov, "category": "5_excluded_other (Hoàng Sa / ngoài ranh cũ)", "n": int((~no_ward & same_prov & ~in_sel & ~in_excl).sum())},
            {"province": prov, "category": "6_kept_in_scope_spatial_wards", "n": int((in_sel & same_prov).sum())},
            {"province": prov, "category": "6a_kept_and_repr_inside_old_city_polygon", "n": int((in_sel & same_prov & in_old).sum())},
            {"province": prov, "category": "6b_kept_but_repr_outside_old_city_polygon", "n": int((in_sel & same_prov & ~in_old).sum())},
        ]
    return pd.DataFrame(rows)


def main():
    t0 = time.time()
    b = load_buildings_v2()
    wards = load_all_wards()
    old = load_old_boundaries()

    print("[1] Phường/xã mới so với ranh tỉnh cũ...")
    wd = ward_level(wards, old)
    write_csv(wd, RESULTS_DIR / "scope_ward_check.csv")
    conf = pd.crosstab([wd["province_new"], wd["id_rule_selected"]], wd["spatial_selected"])
    print(conf)

    print("[2] 5.000 công trình...")
    bd = building_level(b, wards, old)
    write_csv(bd, RESULTS_DIR / "scope_building_check.csv")

    print("[3] Bằng chứng toàn tập footprint OSM...")
    pop = population_counts(wards, old, wd)
    write_csv(pop, RESULTS_DIR / "scope_population_counts.csv")

    flags = bd[["building_id", "scope_status", "repr_in_old_city", "dist_repr_to_old_boundary_m",
                "near_old_boundary_100m", "footprint_crosses_old_boundary", "ward_code_match"]].rename(columns={
        "repr_in_old_city": "scope_repr_in_old_city", "dist_repr_to_old_boundary_m": "scope_dist_to_old_boundary_m",
        "near_old_boundary_100m": "scope_near_old_boundary_100m",
        "footprint_crosses_old_boundary": "scope_footprint_crosses_old_boundary",
        "ward_code_match": "scope_ward_code_recheck_ok"})
    flags["in_study_scope"] = flags["scope_status"] == "in_scope"
    flags.to_parquet(RESULTS_DIR / "scope_flags_for_v2_1.parquet", index=False)

    # ---------- báo cáo ----------
    def n(x):
        return f"{int(x):,}".replace(",", ".")
    by_prov = wd.groupby("province_new").agg(
        n_wards=("id", "count"), id_rule=("id_rule_selected", "sum"), spatial=("spatial_selected", "sum"),
        agree=("agree_id_vs_spatial", "sum"), boundary=("boundary_ward", "sum"))
    disagree = wd[~wd["agree_id_vs_spatial"]]
    bdry = wd[wd["boundary_ward"]].sort_values("share_in_old_city")
    stat = bd.groupby(["source", "scope_status"]).size().unstack(fill_value=0)
    chk = bd.groupby("source").agg(
        n=("building_id", "count"), ward_code_ok=("ward_code_match", "sum"), ward_name_ok=("ward_name_match", "sum"),
        province_ok=("province_match", "sum"), repr_in_old=("repr_in_old_city", "sum"),
        in_excl=("repr_in_excluded_province", "sum"), fp_within=("footprint_within_old_city", "sum"),
        fp_cross=("footprint_crosses_old_boundary", "sum"), near100=("near_old_boundary_100m", "sum"),
        min_dist=("dist_repr_to_old_boundary_m", "min"))
    mism = bd[~(bd["ward_code_match"] & bd["province_match"])]
    hs = wd[wd["id"] == HOANG_SA_ID]

    L = []
    L.append("# Báo cáo xác minh phạm vi địa lý và đơn vị hành chính (scope_validation_report)\n")
    L.append("*Task A – sửa theo feedback Tuần 1 & Tuần 2, phiên bản dữ liệu kiểm định: buildings_v2 → buildings_v2_reviewed (v2.1). "
             "Sinh tự động bởi `src/11_scope_validation.py`; mọi số liệu truy về `results/scope_*.csv`.*\n")
    L.append("## 1. Phạm vi đã chốt và cách kiểm chứng\n")
    L.append("| Thành phố | Phạm vi phân tích | Đơn vị phân tích | Không mở rộng sang |\n|---|---|---|---|")
    L.append("| TP.HCM | Địa bàn TP.HCM cũ (trước 01/07/2025) | Phường/xã mới 2025 | Bình Dương cũ, Bà Rịa – Vũng Tàu cũ |")
    L.append("| Đà Nẵng | Địa bàn Đà Nẵng cũ, phần đất liền | Phường/xã mới 2025 | Quảng Nam cũ (và Đặc khu Hoàng Sa theo quyết định nhóm) |\n")
    L.append("Quyết định phạm vi được nhóm chốt (tin nhắn nhóm của Hòa): *vẫn dùng bản đồ phường/xã sau sáp nhập nhưng chỉ phân tích "
             "phần địa lý có dữ liệu trước sáp nhập*, vì Bình Dương, Bà Rịa – Vũng Tàu, Quảng Nam cũ không có dữ liệu WB/khảo sát.\n")
    L.append("**Nguồn kiểm chứng độc lập (không dùng mã ID):** ranh giới tỉnh/thành cũ trong OpenStreetMap "
             "(`vietnam-261105.osm.pbf`, các quan hệ `boundary=historic`, `end_date=2025-06-30`): "
             "*Thành phố Hồ Chí Minh cũ* (r19267904), *Thành phố Đà Nẵng cũ* (r19297407), *Tỉnh Bình Dương* (r1906037), "
             "*Tỉnh Bà Rịa – Vũng Tàu* (r1904296), *Tỉnh Quảng Nam* (r1891352). Lưu tại `data/reference/old_province_boundaries_osm.gpkg`.\n")
    L.append("Cách làm: (a) tính tỷ lệ diện tích mỗi phường/xã mới nằm trong từng tỉnh cũ (đo ở UTM 48N/49N); "
             "(b) phường được coi là *thuộc phạm vi* nếu ≥ 50% diện tích nằm trong thành phố cũ; "
             "(c) đối chiếu với quy tắc ID trong `load_scoped_wards()` (TP.HCM `id ≥ 26737`, Đà Nẵng `id ≤ 20332`); "
             "(d) kiểm tra lại từng công trình bằng điểm đại diện và footprint.\n")
    L.append("> Lưu ý: acceptance test 7/7 của Tuần 2 **không** được dùng làm bằng chứng ranh giới đúng; báo cáo này chỉ dựa trên phép giao không gian.\n")
    L.append("## 2. Kiểm tra ngưỡng ID trong `load_scoped_wards()`\n")
    L.append("| Thành phố | Số phường/xã mới | Chọn theo ID | Chọn theo không gian | Trùng khớp | Phường vắt ranh tỉnh cũ (0,5–99,5%) |\n|---|---|---|---|---|---|")
    for p, r in by_prov.iterrows():
        L.append(f"| {p} | {n(r.n_wards)} | {n(r.id_rule)} | {n(r.spatial)} | {n(r.agree)}/{n(r.n_wards)} | {n(r.boundary)} |")
    L.append("")
    if disagree.empty:
        L.append("**Kết luận:** quy tắc ID chọn **đúng và đủ** tập phường/xã mà phép giao không gian chọn; không có phường nào bị chọn nhầm hay bỏ sót.\n")
    else:
        L.append(f"**Có {len(disagree)} phường không khớp giữa ID và không gian:**\n")
        L.append(disagree[["province_new", "id", "name", "share_in_old_city", "id_rule_selected", "spatial_selected", "dominant_old_unit"]].pipe(md_table))
        L.append("")
    if not hs.empty:
        r = hs.iloc[0]
        L.append(f"Đặc khu Hoàng Sa (id {HOANG_SA_ID}): {r.share_in_old_city:.1%} diện tích polygon trong file phường nằm trong "
                 "ranh Đà Nẵng cũ của OSM (OSM không vẽ quần đảo trong quan hệ này). Đơn vị này bị loại theo quyết định "
                 "*chỉ phân tích phần đất liền*; không có công trình mẫu nào ở đây.\n")
    L.append(f"Phường/xã vắt ranh tỉnh cũ (0,5–99,5% diện tích trong TP cũ): **{len(bdry)}**. "
             "Một phường được chọn đúng theo đa số diện tích vẫn có thể chứa một phần nhỏ đất của tỉnh cũ bị loại "
             "(do phường mới ghép từ hai tỉnh, hoặc do hai bộ ranh số hóa lệch nhau). Vì vậy **lọc theo phường là chưa đủ**: "
             "mục 4 kiểm tra thêm từng công trình:\n")
    if not bdry.empty:
        L.append(bdry[["province_new", "id", "name", "share_in_old_city", "max_share_excluded_province", "id_rule_selected"]]
                 .rename(columns={"share_in_old_city": "tỷ lệ trong TP cũ", "max_share_excluded_province": "tỷ lệ trong tỉnh bị loại"})
                 .pipe(md_table, floatfmt=".4f"))
        L.append("")
    L.append("Tỷ lệ diện tích lớn nhất của một phường *được chọn* nằm trong tỉnh bị loại (BD/BRVT/QN cũ): "
             f"**{wd.loc[wd['spatial_selected'], 'max_share_excluded_province'].max():.4%}**.\n")
    L.append("## 3. Kiểm tra `province`, `ward_code`, `ward_name_new` của 5.000 công trình\n")
    L.append("Phường được tính lại bằng điểm đại diện (`repr_lon`, `repr_lat`) trên **toàn bộ 262 phường/xã mới chưa lọc**, "
             "rồi so với giá trị đang lưu.\n")
    L.append("| Nguồn | N | ward_code khớp | ward_name_new khớp | province khớp | Điểm trong TP cũ | Điểm trong tỉnh bị loại | Footprint nằm trọn trong TP cũ | Footprint cắt ranh TP cũ | Điểm cách ranh < 100 m | Khoảng cách nhỏ nhất tới ranh (m) |\n|---|---|---|---|---|---|---|---|---|---|---|")
    for s, r in chk.iterrows():
        L.append(f"| {s} | {n(r.n)} | {n(r.ward_code_ok)} | {n(r.ward_name_ok)} | {n(r.province_ok)} | {n(r.repr_in_old)} | {n(r.in_excl)} | {n(r.fp_within)} | {n(r.fp_cross)} | {n(r.near100)} | {r.min_dist:,.1f} |")
    L.append("")
    if mism.empty:
        L.append("Không có công trình nào lệch mã phường hoặc tỉnh.\n")
    else:
        L.append(f"Có {len(mism)} công trình lệch mã phường/tỉnh - chi tiết trong `results/scope_building_check.csv`.\n")
    L.append("## 4. Polygon sát ranh giới hoặc ngoài phạm vi\n")
    L.append("| Nguồn | " + " | ".join(stat.columns) + " |\n|---|" + "---|" * len(stat.columns))
    for s, r in stat.iterrows():
        L.append(f"| {s} | " + " | ".join(n(v) for v in r.values) + " |")
    L.append("")
    nb = bd[bd["near_old_boundary_100m"] | bd["footprint_crosses_old_boundary"]]
    L.append(f"Công trình sát ranh (< {NEAR_BOUNDARY_M:.0f} m) hoặc có footprint cắt ranh TP cũ: **{len(nb)}**. "
             "Các công trình này vẫn giữ (điểm đại diện nằm trong TP cũ) nhưng được gắn cờ `scope_near_old_boundary_100m`, "
             "`scope_footprint_crosses_old_boundary` trong `buildings_v2_reviewed` để Hào/Phương có thể chạy độ nhạy loại bỏ.\n")
    if len(nb):
        L.append(nb[["building_id", "source", "ward_name_new", "dist_repr_to_old_boundary_m", "footprint_share_in_old_city"]]
                 .sort_values("dist_repr_to_old_boundary_m").head(20).pipe(md_table, floatfmt=".3f"))
        L.append("")
    L.append("## 5. Bằng chứng số lượng công trình được giữ, bị loại và không thể gán phường\n")
    L.append("Đếm trên **toàn bộ footprint OSM** trong khung bao (bbox) của mỗi thành phố, gán phường bằng điểm đại diện "
             "(trước bộ lọc diện tích 30–25.000 m² và trước khi lấy mẫu):\n")
    L.append("| Thành phố | Hạng mục | Số footprint |\n|---|---|---|")
    for _, r in pop.iterrows():
        L.append(f"| {r.province} | {r.category} | {n(r.n)} |")
    L.append("")
    out_scope = bd[bd["scope_status"] != "in_scope"]
    L.append("Ở cấp mẫu 5.000 công trình (bảng mục 4): "
             f"**{n((bd['scope_status'] == 'in_scope').sum())} giữ**, **{n(len(out_scope))} nằm ngoài TP cũ**, "
             f"**{n((bd['scope_status'] == 'unassignable_no_ward').sum())} không gán được phường**.\n")
    if len(out_scope):
        L.append("Danh sách công trình nằm ngoài TP cũ (điểm đại diện rơi vào tỉnh cũ bị loại, dù phường mới của nó được chọn):\n")
        L.append(out_scope[["building_id", "source", "ward_code", "ward_name_new", "repr_in_excluded_province",
                            "dist_repr_to_old_boundary_m", "footprint_share_in_old_city"]].pipe(md_table, floatfmt=".1f"))
        L.append("")
        L.append("**Xử lý trong v2.1:** không xóa dòng (giữ 5.000 `building_id` để code của Hào/Phương không lệch chỉ số); "
                 "gắn `in_study_scope = False` và `scope_status = outside_old_city`. Mọi phân tích chính phải lọc "
                 "`in_study_scope == True`. Các dòng này cũng bị đặt `eligible_for_portfolio_v2_1 = False`.\n")
    L.append("## 6. Kết luận nghiệm thu Nhiệm vụ 1\n")
    L.append("- Phạm vi được kiểm chứng bằng **phép giao không gian độc lập** với ranh tỉnh cũ trong OSM (không dựa vào mã ID).")
    L.append("- Quy tắc ID trong `load_scoped_wards()` chọn đúng tập phường/xã theo đa số diện tích "
             f"({'trùng khớp 100%' if disagree.empty else f'{len(disagree)} phường lệch'}). ID được giữ lại chỉ để đối chiếu.")
    L.append(f"- `province`, `ward_code`, `ward_name_new`: {'khớp toàn bộ 5.000 dòng' if mism.empty else f'{len(mism)} dòng lệch'} khi tính lại từ 262 phường chưa lọc.")
    L.append(f"- Phát hiện **{len(out_scope)} công trình** nằm trong phần đất tỉnh cũ bị loại của các phường vắt ranh; "
             "đã gắn cờ loại khỏi phạm vi phân tích (không mở rộng sang Bình Dương cũ, Bà Rịa – Vũng Tàu cũ, Quảng Nam cũ).")
    L.append(f"- Thời gian chạy: {time.time() - t0:.0f} giây.\n")
    (OUT_DIR / "scope_validation_report.md").write_text("\n".join(L), encoding="utf-8")
    print(stat)
    print(chk.T)
    print(pop)
    print(f"Xong {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
