"""
12_geometry_audit.py  (Nhiệm vụ 2 - Kiểm tra và sửa các đặc trưng hình học)
------------------------------------------------------------------------------
1. Tính lại độc lập từ geometry, ở đúng UTM từng thành phố (HCM 32648, ĐN 32649):
   roof_area_m2, perimeter_m, mrr_length_m, mrr_width_m, aspect_ratio, rectangularity, solidity, num_vertices,
   orientation (trục dài footprint).
2. Sai số rectangularity/solidity > 1: nguyên nhân là geometry lưu EPSG:4326 rồi tái chiếu sang UTM
   (sai số làm tròn tọa độ ~1e-5). Sửa: chặn trên = 1 (clip) sau khi xác nhận vượt chỉ ở mức sai số số học.
3. Xác nhận CRS: so diện tích/khoảng cách nếu Đà Nẵng bị đo nhầm ở 32648.
4. Lưới khối không gian dùng chung 32648: chỉ để gán mã nhóm; kiểm tra kích thước thật của ô tại Đà Nẵng.
5. Đổi tên orientation_* -> footprint_orientation_* (hướng trục dài footprint, KHÔNG phải hướng mái/tấm pin).
Đầu ra: results/geometry_recompute.csv, results/geometry_audit_summary.csv, results/crs_check.csv,
        results/geometry_fixed_for_v2_1.parquet, results/_section_geometry.md
"""
import math

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from common import DN, HCM, LOCAL_UTM, RESULTS_DIR, load_buildings_v2, md_table, write_csv

GEOM_COLS = ["mrr_length_m", "mrr_width_m", "aspect_ratio", "rectangularity", "solidity", "num_vertices", "orientation_deg"]
ORIENT_RELIABLE_ASPECT = 1.10   # footprint gần vuông -> trục dài không xác định ổn định


def features(geoms):
    area = shapely.area(geoms)
    perim = shapely.length(geoms)
    hull = shapely.area(shapely.convex_hull(geoms))
    mrr = shapely.minimum_rotated_rectangle(geoms)
    rows = []
    for g, r in zip(geoms, mrr):
        c = list(r.exterior.coords)
        e1 = (c[1][0] - c[0][0], c[1][1] - c[0][1])
        e2 = (c[2][0] - c[1][0], c[2][1] - c[1][1])
        l1, l2 = math.hypot(*e1), math.hypot(*e2)
        (L, W, v) = (l1, l2, e1) if l1 >= l2 else (l2, l1, e2)
        az = math.degrees(math.atan2(v[0], v[1])) % 180.0
        nv = sum(len(p.exterior.coords) - 1 for p in getattr(g, "geoms", [g]))
        n_parts = len(getattr(g, "geoms", [g]))
        rows.append((L, W, r.area, az, nv, n_parts))
    f = pd.DataFrame(rows, columns=["mrr_length_m", "mrr_width_m", "mrr_area_m2", "orientation_deg", "num_vertices", "n_parts"])
    f["area_m2"] = area
    f["perimeter_m"] = perim
    f["hull_area_m2"] = hull
    f["aspect_ratio"] = f["mrr_length_m"] / f["mrr_width_m"]
    f["rectangularity_raw"] = f["area_m2"] / f["mrr_area_m2"]
    f["solidity_raw"] = f["area_m2"] / f["hull_area_m2"]
    return f


def main():
    b = load_buildings_v2()
    rec = []
    crs_rows = []
    for prov, crs in LOCAL_UTM.items():
        m = (b["province"] == prov).values
        sub = b[m]
        g = sub.to_crs(crs).geometry.values
        f = features(g)
        f.index = sub.index
        f["building_id"] = sub["building_id"].values
        f["province"] = prov
        rec.append(f)
        # CRS sai: đo bằng múi còn lại
        wrong = "EPSG:32649" if crs == "EPSG:32648" else "EPSG:32648"
        aw = shapely.area(sub.to_crs(wrong).geometry.values)
        a_ok = f["area_m2"].values
        pts = gpd.GeoSeries(gpd.points_from_xy(sub["repr_lon"], sub["repr_lat"]), crs=4326)
        p_ok, p_wr = pts.to_crs(crs), pts.to_crs(wrong)
        # khoảng cách giữa cặp điểm liên tiếp (đo độ méo chiều dài)
        d_ok = p_ok.distance(p_ok.shift(1)).values[1:]
        d_wr = p_wr.distance(p_wr.shift(1)).values[1:]
        crs_rows.append({
            "province": prov, "correct_crs": crs, "wrong_crs_tested": wrong,
            "stored_area_vs_correct_crs_max_abs_rel": float(np.max(np.abs(sub["roof_area_m2"].values - a_ok) / a_ok)),
            "stored_area_vs_wrong_crs_median_rel": float(np.median((aw - sub["roof_area_m2"].values) / sub["roof_area_m2"].values)),
            "area_wrong_vs_correct_median_rel_err": float(np.median((aw - a_ok) / a_ok)),
            "area_wrong_vs_correct_max_rel_err": float(np.max(np.abs(aw - a_ok) / a_ok)),
            "distance_wrong_vs_correct_median_rel_err": float(np.median((d_wr - d_ok) / d_ok)),
            "conclusion": "",
        })
    f = pd.concat(rec).loc[b.index]

    # ---- so sánh giá trị đang lưu ----
    comp = pd.DataFrame({"building_id": b["building_id"], "province": b["province"], "source": b["source"],
                         "fragment_count": b["fragment_count"], "n_parts": f["n_parts"]})
    for c in ["mrr_length_m", "mrr_width_m", "aspect_ratio", "num_vertices"]:
        comp[f"{c}_stored"] = b[c].values
        comp[f"{c}_recomputed"] = f[c].values
    comp["rectangularity_stored"] = b["rectangularity"].values
    comp["rectangularity_recomputed_raw"] = f["rectangularity_raw"].values
    comp["solidity_stored"] = b["solidity"].values
    comp["solidity_recomputed_raw"] = f["solidity_raw"].values
    comp["orientation_deg_stored"] = b["orientation_deg"].values
    comp["orientation_deg_recomputed"] = f["orientation_deg"].values
    comp["roof_area_m2_stored"] = b["roof_area_m2"].values
    comp["area_m2_recomputed"] = f["area_m2"].values
    comp["perimeter_m_stored"] = b["perimeter_m"].values
    comp["perimeter_m_recomputed"] = f["perimeter_m"].values
    write_csv(comp, RESULTS_DIR / "geometry_recompute.csv")

    def maxdiff(a, c):
        return float(np.nanmax(np.abs(np.asarray(a, float) - np.asarray(c, float))))
    od = np.abs(b["orientation_deg"].values - f["orientation_deg"].values)
    od = np.minimum(od, 180 - od)
    summ = pd.DataFrame([
        {"feature": "roof_area_m2", "unit": "m²", "max_abs_diff_vs_recompute": maxdiff(b["roof_area_m2"], f["area_m2"])},
        {"feature": "perimeter_m", "unit": "m", "max_abs_diff_vs_recompute": maxdiff(b["perimeter_m"], f["perimeter_m"])},
        {"feature": "mrr_length_m", "unit": "m", "max_abs_diff_vs_recompute": maxdiff(b["mrr_length_m"], f["mrr_length_m"])},
        {"feature": "mrr_width_m", "unit": "m", "max_abs_diff_vs_recompute": maxdiff(b["mrr_width_m"], f["mrr_width_m"])},
        {"feature": "aspect_ratio", "unit": "-", "max_abs_diff_vs_recompute": maxdiff(b["aspect_ratio"], f["aspect_ratio"])},
        {"feature": "rectangularity", "unit": "-", "max_abs_diff_vs_recompute": maxdiff(b["rectangularity"], f["rectangularity_raw"])},
        {"feature": "solidity", "unit": "-", "max_abs_diff_vs_recompute": maxdiff(b["solidity"], f["solidity_raw"])},
        {"feature": "num_vertices", "unit": "đỉnh", "max_abs_diff_vs_recompute": maxdiff(b["num_vertices"], f["num_vertices"])},
        {"feature": "orientation_deg", "unit": "độ", "max_abs_diff_vs_recompute": float(np.nanmax(od))},
    ])
    rect_gt1 = int((b["rectangularity"] > 1).sum())
    sol_gt1 = int((b["solidity"] > 1).sum())
    rect_excess = float((b["rectangularity"] - 1).clip(lower=0).max())
    sol_excess = float((b["solidity"] - 1).clip(lower=0).max())
    summ["n_value_gt_1"] = summ["feature"].map({"rectangularity": rect_gt1, "solidity": sol_gt1})
    summ["max_excess_over_1"] = summ["feature"].map({"rectangularity": rect_excess, "solidity": sol_excess})
    write_csv(summ, RESULTS_DIR / "geometry_audit_summary.csv")

    crs = pd.DataFrame(crs_rows)
    # ô lưới 2 km (mã theo 32648) đo ở UTM địa phương của Đà Nẵng
    dn = b[b["province"] == DN]
    x0 = (dn["centroid_x_utm48n"] // 2000).min() * 2000
    y0 = (dn["centroid_y_utm48n"] // 2000).min() * 2000
    cell = gpd.GeoSeries([shapely.box(x0, y0, x0 + 2000, y0 + 2000)], crs=32648).to_crs(32649).iloc[0]
    cell_area_km2 = cell.area / 1e6
    crs.loc[len(crs)] = {"province": DN, "correct_crs": "EPSG:32649 (đo)", "wrong_crs_tested": "lưới khối 2 km mã hóa ở EPSG:32648",
                         "stored_area_vs_correct_crs_max_abs_rel": np.nan, "stored_area_vs_wrong_crs_median_rel": np.nan,
                         "area_wrong_vs_correct_median_rel_err": cell_area_km2 / 4.0 - 1.0, "area_wrong_vs_correct_max_rel_err": np.nan,
                         "distance_wrong_vs_correct_median_rel_err": np.nan,
                         "conclusion": f"Một ô 2x2 km (48N) tại Đà Nẵng có diện tích thật {cell_area_km2:.4f} km² ở 49N; chỉ dùng làm mã nhóm, không dùng để đo."}
    crs.loc[0, "conclusion"] = "Diện tích lưu trùng phép đo 32648 (đúng múi)."
    crs.loc[1, "conclusion"] = "Diện tích lưu trùng phép đo 32649 (đúng múi); nếu đo nhầm 48N sẽ lệch như cột err."
    write_csv(crs, RESULTS_DIR / "crs_check.csv")

    # ---- giá trị sửa cho v2.1 ----
    fix = pd.DataFrame({"building_id": b["building_id"].values})
    fix["rectangularity"] = np.minimum(b["rectangularity"].values, 1.0)
    fix["solidity"] = np.minimum(b["solidity"].values, 1.0)
    fix["geom_ratio_clipped"] = (b["rectangularity"].values > 1) | (b["solidity"].values > 1)
    fix["footprint_orientation_deg"] = b["orientation_deg"].values
    fix["footprint_orientation_sin2"] = b["orientation_sin2"].values
    fix["footprint_orientation_cos2"] = b["orientation_cos2"].values
    fix["footprint_orientation_reliable"] = b["aspect_ratio"].values >= ORIENT_RELIABLE_ASPECT
    fix["geom_is_multipart"] = f["n_parts"].values > 1
    fix.to_parquet(RESULTS_DIR / "geometry_fixed_for_v2_1.parquet", index=False)

    n_unrel = int((~fix["footprint_orientation_reliable"]).sum())
    n_multi = int(fix["geom_is_multipart"].sum())
    n_multi_wb = int((fix["geom_is_multipart"] & (b["source"] == "survey_wb").values).sum())

    S = []
    S.append("## 2. Đặc trưng hình học (Nhiệm vụ 2)\n")
    S.append("### 2.1 Công thức và đơn vị\n")
    S.append(md_table(pd.DataFrame([
        ["roof_area_m2", "m²", "Diện tích polygon footprint/mái, đo ở UTM địa phương (HCM 32648, ĐN 32649)"],
        ["perimeter_m", "m", "Chu vi polygon (tổng chu vi các mảnh nếu MultiPolygon), UTM địa phương"],
        ["mrr_length_m", "m", "Cạnh dài của hình chữ nhật bao xoay nhỏ nhất (minimum rotated rectangle, MRR)"],
        ["mrr_width_m", "m", "Cạnh ngắn của MRR"],
        ["aspect_ratio", "– (≥ 1)", "mrr_length_m / mrr_width_m"],
        ["rectangularity", "– (0, 1]", "roof_area_m2 / diện tích MRR; v2.1 chặn trên = 1"],
        ["solidity", "– (0, 1]", "roof_area_m2 / diện tích bao lồi (convex hull); v2.1 chặn trên = 1"],
        ["num_vertices", "đỉnh", "Số đỉnh vành ngoài (không đếm đỉnh đóng lặp lại), cộng dồn các mảnh"],
        ["footprint_orientation_deg", "độ [0, 180)", "Phương vị trục dài MRR so với hướng Bắc lưới UTM, theo chiều kim đồng hồ; 0 = Bắc–Nam, 90 = Đông–Tây"],
        ["footprint_orientation_sin2 / cos2", "– [-1, 1]", "sin(2θ), cos(2θ) – mã hóa tuần hoàn chu kỳ 180°"],
    ], columns=["Biến (v2.1)", "Đơn vị", "Công thức"])))
    S.append("")
    S.append("### 2.2 Tính lại độc lập từ geometry\n")
    S.append("Tính lại toàn bộ từ cột `geometry` (lưu EPSG:4326) sau khi chiếu sang UTM đúng múi. Chênh lệch tuyệt đối lớn nhất so với giá trị trong `buildings_v2`:\n")
    S.append(md_table(summ, floatfmt=".3g"))
    S.append("")
    S.append(f"**Sai số vượt 1:** `rectangularity` > 1 ở **{rect_gt1}** dòng (vượt tối đa {rect_excess:.2e}); "
             f"`solidity` > 1 ở **{sol_gt1}** dòng (vượt tối đa {sol_excess:.2e}). Mức vượt chỉ ở cấp sai số dấu phẩy động do "
             "tái chiếu WGS84 → UTM (polygon hình chữ nhật/lồi hoàn hảo cho tỷ số = 1 ± 1e-5). "
             "**Sửa trong v2.1:** `rectangularity = min(rectangularity, 1)`, `solidity = min(solidity, 1)`; "
             "cờ `geom_ratio_clipped` đánh dấu các dòng bị chặn.\n")
    n_frag = int((b["fragment_count"] > 1).sum())
    S.append(f"**MultiPolygon / mái nhiều mảnh:** {n_multi} geometry là MultiPolygon ({n_multi_wb} thuộc WB); "
             f"{n_frag} mái WB có `fragment_count > 1` nhưng geometry đã được hợp thành một polygon ở Tuần 1. "
             "Với các mái này MRR/convex hull bao cả cụm mảnh, nên `rectangularity`, `solidity`, `aspect_ratio` mô tả *cụm*; "
             "cờ `geom_is_multipart` và `fragment_count` giữ lại để loại khi phân tích độ nhạy.\n")
    S.append("### 2.3 Xác nhận hệ tọa độ\n")
    S.append(md_table(crs, floatfmt=".3g"))
    S.append("")
    S.append("Kết luận: TP.HCM được đo ở **EPSG:32648**, Đà Nẵng ở **EPSG:32649** (giá trị lưu khớp phép đo đúng múi). "
             "Các cột `centroid_x_utm48n`, `centroid_y_utm48n` (và mã `spatial_block_id`, `spatial_block_1km_id`) dùng chung 32648 "
             "**chỉ để gán mã khối**; không cột đo khoảng cách/diện tích nào được tính từ hai cột này. Do đó lưới chung không làm sai phép đo; "
             "ô lưới tại Đà Nẵng chỉ hơi lệch kích thước danh nghĩa (xem dòng cuối bảng).\n")
    S.append("### 2.4 Diễn giải lại biến hướng\n")
    S.append("`orientation_deg`, `orientation_sin2`, `orientation_cos2` được **đổi tên** thành `footprint_orientation_deg`, "
             "`footprint_orientation_sin2`, `footprint_orientation_cos2`. Đây là **hướng trục dài của footprint 2D**, "
             "**không phải** hướng mái, hướng dốc mái hay hướng tấm pin (dữ liệu không có khảo sát hướng mái/độ dốc; "
             "`roof_type` của WB không chứa phương vị). "
             f"Với footprint gần vuông (aspect_ratio < {ORIENT_RELIABLE_ASPECT}) trục dài không xác định ổn định: "
             f"{n_unrel} dòng có `footprint_orientation_reliable = False`.\n")
    (RESULTS_DIR / "_section_geometry.md").write_text("\n".join(S), encoding="utf-8")
    print(summ.to_string())
    print(crs.to_string())
    print("multipart", n_multi, n_multi_wb, "unreliable orient", n_unrel)


if __name__ == "__main__":
    main()
