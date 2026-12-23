"""
13_building_coverage_v2.py  (Nhiệm vụ 3 - Sửa building_coverage_250m, kiểm tra neighbor_count_250m)
-----------------------------------------------------------------------------------------------------
Cách cũ (v2): cộng TOÀN BỘ diện tích polygon có điểm đại diện nằm trong vòng 250 m, chia πr², clip [0,1]
  -> sai khi polygon lớn chỉ nằm một phần trong vòng, và đếm trùng khi footprint OSM chồng lên mái WB.
Cách mới (v2.1) - Building Coverage Ratio đúng nghĩa:
  1. Vùng đệm 250 m quanh điểm đại diện công trình (UTM đúng múi; buffer 256 đoạn/vòng).
  2. Giao từng footprint nền (toàn bộ footprint OSM + 499 mái WB ở TP.HCM) với vùng đệm.
  3. HỢP (union) các phần giao -> loại chồng lấn (OSM trùng WB, OSM chồng nhau) -> không đếm trùng.
  4. Chia cho diện tích vùng đệm.
  -> building_coverage_250m (gồm chính công trình) và building_coverage_250m_excl_self (bỏ footprint của chính nó).
neighbor_count_250m (v2.1): số công trình KHÁC (footprint ≥ 10 m², điểm đại diện trong 250 m), trong đó
  footprint OSM chồng lên mái WB được coi là cùng công trình với mái WB đó, và loại trừ chính công trình theo ID
  (không trừ 1 máy móc như v2).
Đầu ra: results/building_coverage_v2_1.csv, results/building_coverage_compare.csv,
        results/coverage_fixed_for_v2_1.parquet, outputs/building_coverage_method_v2.md, results/_section_coverage.md
"""
import math
import time

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import shapely

from common import HCM, LOCAL_UTM, OSM_GPKG, OUT_DIR, RESULTS_DIR, load_buildings_v2, md_table, write_csv

R = 250.0
QUAD = 64            # 64 đoạn / 1/4 vòng -> 256 đoạn
MIN_NEIGHBOR_AREA = 10.0


def run_city(b, prov, crs):
    sub = b[b["province"] == prov]
    sub_utm = sub.to_crs(crs)
    pts = gpd.GeoSeries(gpd.points_from_xy(sub["repr_lon"], sub["repr_lat"]), crs=4326).to_crs(crs).values
    buffers = shapely.buffer(pts, R, quad_segs=QUAD)
    area_buf = shapely.area(buffers)

    bbox = tuple(gpd.GeoSeries(buffers, crs=crs).to_crs(4326).total_bounds)
    osm = pyogrio.read_dataframe(OSM_GPKG, layer="gis_osm_buildings_a_free", bbox=bbox, columns=["osm_id"])
    osm = osm[osm.geometry.notna() & ~osm.geometry.is_empty].drop_duplicates("osm_id").to_crs(crs)
    osm["geometry"] = shapely.make_valid(osm.geometry.values)
    osm = osm[shapely.area(osm.geometry.values) > 0].reset_index(drop=True)
    bg_geom = list(osm.geometry.values)
    bg_kind = ["osm"] * len(osm)
    bg_id = list(osm["osm_id"].astype(str))

    wb_idx = {}
    if prov == HCM:
        wb = sub_utm[sub_utm["source"] == "survey_wb"]
        for bid, g in zip(wb["building_id"], wb.geometry.values):
            wb_idx[bid] = len(bg_geom)
            bg_geom.append(shapely.make_valid(g))
            bg_kind.append("wb")
            bg_id.append(bid)
    bg_geom = np.array(bg_geom, dtype=object)
    bg_kind = np.array(bg_kind)
    bg_id = np.array(bg_id)
    tree = shapely.STRtree(bg_geom)

    # OSM chồng lên mái WB -> cùng công trình (gán "chủ" = WB)
    owner = bg_id.copy()
    n_osm_on_wb = 0
    if wb_idx:
        wb_pos = np.array(list(wb_idx.values()))
        qi, qj = tree.query(bg_geom[wb_pos], predicate="intersects")
        for a, j in zip(qi, qj):
            if bg_kind[j] == "osm":
                inter = shapely.area(shapely.intersection(bg_geom[j], bg_geom[wb_pos[a]]))
                if inter > 0.5 * shapely.area(bg_geom[j]) or inter > 0.5 * shapely.area(bg_geom[wb_pos[a]]):
                    owner[j] = bg_id[wb_pos[a]]
                    n_osm_on_wb += 1
    rep = shapely.point_on_surface(bg_geom)
    big = shapely.area(bg_geom) >= MIN_NEIGHBOR_AREA

    # danh tính "chính công trình" của từng dòng mẫu
    self_key = np.where(sub["source"].values == "survey_wb", sub["building_id"].values, sub["source_id"].astype(str).values)

    cov, cov_ex, ncount, nfp, self_found = [], [], [], [], []
    old_sum = []
    for k in range(len(sub)):
        buf = buffers[k]
        cand = tree.query(buf, predicate="intersects")
        is_self = owner[cand] == self_key[k]
        clips = shapely.intersection(bg_geom[cand], buf)
        u_all = shapely.union_all(clips)
        u_oth = shapely.union_all(clips[~is_self]) if (~is_self).any() else shapely.Polygon()
        self_u = shapely.union_all(bg_geom[cand][is_self]) if is_self.any() else shapely.Polygon()
        u_oth_ex = shapely.difference(u_oth, self_u)
        cov.append(shapely.area(u_all) / area_buf[k])
        cov_ex.append(shapely.area(u_oth_ex) / area_buf[k])
        self_found.append(bool(is_self.any()))
        # neighbor: chủ thể khác nhau, rep point trong buffer, footprint >= 10 m2
        inside = shapely.contains_xy(buf, shapely.get_x(rep[cand]), shapely.get_y(rep[cand])) & big[cand]
        owners = set(owner[cand][inside & ~is_self])
        ncount.append(len(owners))
        nfp.append(int(len(cand)))
        # tái lập cách cũ (v2) để so sánh: tổng DT polygon có rep point trong vòng / πr², clip 1
        old_sum.append(float(shapely.area(bg_geom[cand][inside]).sum()))
    out = pd.DataFrame({
        "building_id": sub["building_id"].values, "province": prov, "source": sub["source"].values,
        "roof_area_m2": sub["roof_area_m2"].values,
        "building_coverage_250m_v2": sub["building_coverage_250m"].values,
        "neighbor_count_250m_v2": sub["neighbor_count_250m"].values,
        "building_coverage_250m": cov, "building_coverage_250m_excl_self": cov_ex,
        "neighbor_count_250m": ncount, "n_footprints_intersecting_buffer": nfp, "self_footprint_found": self_found,
        "buffer_area_m2": area_buf, "old_method_replay_ratio": np.array(old_sum) / (math.pi * R * R),
    })
    meta = {"province": prov, "n_background_footprints": len(bg_geom), "n_osm_merged_into_wb_roof": n_osm_on_wb}
    return out, meta


def main():
    t0 = time.time()
    b = load_buildings_v2()
    res, metas = [], []
    for prov, crs in LOCAL_UTM.items():
        print(f"{prov} ...")
        o, m = run_city(b, prov, crs)
        res.append(o)
        metas.append(m)
        print(f"  {time.time() - t0:.0f}s", m)
    df = pd.concat(res, ignore_index=True).set_index("building_id").loc[b["building_id"]].reset_index()
    df["coverage_diff_v2_1_minus_v2"] = df["building_coverage_250m"] - df["building_coverage_250m_v2"]
    df["neighbor_diff_v2_1_minus_v2"] = df["neighbor_count_250m"] - df["neighbor_count_250m_v2"]
    write_csv(df, RESULTS_DIR / "building_coverage_v2_1.csv")

    comp = df.groupby("source").agg(
        n=("building_id", "count"),
        cov_v2_median=("building_coverage_250m_v2", "median"), cov_v2_1_median=("building_coverage_250m", "median"),
        cov_excl_self_median=("building_coverage_250m_excl_self", "median"),
        cov_v2_max=("building_coverage_250m_v2", "max"), cov_v2_1_max=("building_coverage_250m", "max"),
        n_v2_clipped_at_1=("building_coverage_250m_v2", lambda s: int((s >= 1 - 1e-12).sum())),
        mean_abs_cov_diff=("coverage_diff_v2_1_minus_v2", lambda s: float(s.abs().mean())),
        max_abs_cov_diff=("coverage_diff_v2_1_minus_v2", lambda s: float(s.abs().max())),
        n_cov_diff_gt_0_05=("coverage_diff_v2_1_minus_v2", lambda s: int((s.abs() > 0.05).sum())),
        nb_v2_median=("neighbor_count_250m_v2", "median"), nb_v2_1_median=("neighbor_count_250m", "median"),
        n_neighbor_changed=("neighbor_diff_v2_1_minus_v2", lambda s: int((s != 0).sum())),
        mean_neighbor_diff=("neighbor_diff_v2_1_minus_v2", "mean"),
        min_neighbor_diff=("neighbor_diff_v2_1_minus_v2", "min"), max_neighbor_diff=("neighbor_diff_v2_1_minus_v2", "max"),
        self_found=("self_footprint_found", "sum"),
    ).reset_index()
    corr = []
    for s, g in df.groupby("source"):
        corr.append({"source": s,
                     "spearman_cov_v2_1_vs_log_area": g["building_coverage_250m"].rank().corr(np.log(g["roof_area_m2"]).rank()),
                     "spearman_cov_excl_self_vs_log_area": g["building_coverage_250m_excl_self"].rank().corr(np.log(g["roof_area_m2"]).rank())})
    comp = comp.merge(pd.DataFrame(corr), on="source")
    write_csv(comp, RESULTS_DIR / "building_coverage_compare.csv")
    write_csv(pd.DataFrame(metas), RESULTS_DIR / "building_coverage_background_meta.csv")

    fix = df[["building_id", "building_coverage_250m", "building_coverage_250m_excl_self", "neighbor_count_250m"]]
    fix.to_parquet(RESULTS_DIR / "coverage_fixed_for_v2_1.parquet", index=False)

    # sanity: tái lập cách cũ phải gần v2 (khác ở chỗ v2 lọc <10 m² cho cả tổng diện tích -> giống)
    replay = df["old_method_replay_ratio"].clip(upper=1)
    replay_err = float((replay - df["building_coverage_250m_v2"]).abs().median())

    ex = df.loc[df["coverage_diff_v2_1_minus_v2"].abs().sort_values(ascending=False).index].head(10)
    M = []
    M.append("# Phương pháp tính mật độ xây dựng 250 m (building_coverage_method_v2)\n")
    M.append("*Sinh bởi `src/13_building_coverage_v2.py`. Số liệu: `results/building_coverage_v2_1.csv`, `results/building_coverage_compare.csv`.*\n")
    M.append("## 1. Vấn đề của công thức v2\n")
    M.append("Ở v2: `building_coverage_250m = min(1, Σ diện tích TOÀN BỘ polygon có điểm đại diện nằm trong vòng 250 m / (π·250²))`. Hai sai lệch:\n")
    M.append("1. **Không giao hình học:** polygon lớn có điểm đại diện trong vòng nhưng chỉ một phần nằm trong vòng vẫn bị cộng toàn bộ diện tích; "
             "polygon có điểm đại diện nằm ngoài nhưng một phần lấn vào vòng thì bị bỏ qua. Vì vậy chỉ số không phải tỷ lệ diện tích thật trong vùng đệm, "
             "và phải cắt ngọn bằng `clip(0,1)`.")
    M.append("2. **Đếm trùng ở TP.HCM:** nền mật độ gộp footprint OSM *và* 499 mái WB; footprint OSM nằm chồng lên mái WB "
             f"({metas[0]['n_osm_merged_into_wb_roof']} footprint) bị cộng hai lần.\n")
    M.append("## 2. Công thức v2.1 (giữ đúng tên Building Coverage Ratio)\n")
    M.append("Với mỗi công trình *i* (đo ở UTM đúng múi: TP.HCM EPSG:32648, Đà Nẵng EPSG:32649):\n")
    M.append("1. Tạo vùng đệm `B_i` = hình tròn bán kính 250 m quanh điểm đại diện (`repr_lon`, `repr_lat`), xấp xỉ 256 đoạn (diện tích ≈ 196.346 m²).")
    M.append("2. Nền footprint `F` = toàn bộ footprint OSM (`gis_osm_buildings_a_free`, không lọc diện tích) trong vùng; ở TP.HCM thêm 499 polygon mái WB.")
    M.append("3. Giao từng footprint với vùng đệm: `F_k ∩ B_i`.")
    M.append("4. Hợp các phần giao: `U_i = ∪_k (F_k ∩ B_i)` — phép hợp loại phần chồng lấn, nên mái WB và footprint OSM trùng nó, "
             "hoặc hai footprint OSM chồng nhau, chỉ được tính diện tích một lần.")
    M.append("5. `building_coverage_250m = area(U_i) / area(B_i)` (không cần clip; luôn trong [0, 1]).")
    M.append("6. Biến phụ `building_coverage_250m_excl_self = area(U_i \\ S_i) / area(B_i)`, với `S_i` = footprint của chính công trình "
             "(mái WB kèm các footprint OSM chồng > 50% lên nó, hoặc footprint OSM có cùng `osm_id`). Biến này tránh việc diện tích mái của chính công trình "
             "đi vào đặc trưng ngữ cảnh — nên dùng biến này nếu đưa mật độ vào mô hình dự đoán.\n")
    M.append("`neighbor_count_250m` (v2.1) = số công trình **khác** có footprint ≥ 10 m² và điểm đại diện trong `B_i`; "
             "footprint OSM chồng > 50% lên mái WB được gộp vào mái WB (đếm 1 lần); chính công trình bị loại theo danh tính "
             "(`building_id` với WB, `osm_id` với OSM) thay vì trừ 1.\n")
    M.append("## 3. Kiểm chứng\n")
    M.append(f"- Tái lập công thức cũ trên cùng nền dữ liệu cho chênh lệch trung vị {replay_err:.4f} so với giá trị v2 → hiểu đúng cách v2 đã tính.")
    M.append(f"- Footprint của chính công trình được tìm thấy trong nền ở {int(df['self_footprint_found'].sum())}/5.000 dòng "
             "(điều kiện để `excl_self` và loại trừ hàng xóm theo danh tính hoạt động đúng).")
    M.append("- So sánh v2 và v2.1 theo nguồn:\n")
    M.append(md_table(comp, floatfmt=".4f"))
    M.append("")
    M.append("10 công trình thay đổi coverage nhiều nhất:\n")
    M.append(md_table(ex[["building_id", "source", "roof_area_m2", "building_coverage_250m_v2", "building_coverage_250m",
                          "building_coverage_250m_excl_self", "neighbor_count_250m_v2", "neighbor_count_250m"]], floatfmt=".4f"))
    M.append("")
    M.append("## 4. Kiểm tra `neighbor_count_250m` có trừ đúng công trình hiện tại không\n")
    wbc = comp[comp["source"] == "survey_wb"].iloc[0]
    oh = comp[comp["source"] == "osm_hcmc"].iloc[0]
    M.append(f"- v2 trừ 1 cho mọi dòng. Với **OSM**, cách này về cơ bản đúng (footprint mẫu có mặt một lần trong nền); thay đổi nhỏ "
             f"(OSM TP.HCM trung bình {oh.mean_neighbor_diff:+.2f}) đến từ việc gộp footprint OSM trùng mái WB thành một công trình "
             "và tính lại điểm đại diện của footprint nền.")
    M.append(f"- Với **WB**, mái WB và các footprint OSM vẽ cùng tòa nhà đều nằm trong nền → v2 chỉ trừ mái WB, còn footprint OSM trùng vẫn bị tính là hàng xóm. "
             f"v2.1 sửa: {int(wbc.n_neighbor_changed)}/{int(wbc.n)} mái WB đổi giá trị, chênh trung bình {wbc.mean_neighbor_diff:.2f} "
             f"(từ {int(wbc.min_neighbor_diff)} đến {int(wbc.max_neighbor_diff)}).")
    M.append("- Khác biệt WB/OSM còn lại phản ánh **độ phủ dữ liệu khác nhau** (WB chỉ có 499 mái khảo sát; OSM thiếu nhiều nhà ở khu dân cư), "
             "không phải khác biệt đô thị thật → giữ hai biến mật độ ở nhóm *mô tả/độ nhạy*, không so sánh trực tiếp giữa nguồn.\n")
    M.append("## 5. Hạn chế\n")
    M.append("- Mẫu số là toàn bộ diện tích vùng đệm, kể cả sông/biển; công trình ven sông/biển có coverage thấp hơn do mặt nước.")
    M.append("- Độ đầy đủ của OSM khác nhau giữa khu vực; coverage là **mật độ footprint đã số hóa**, không phải mật độ xây dựng chính thức.")
    M.append("- Ranh vùng đệm ở rìa phạm vi có thể chứa footprint ngoài TP cũ; giữ nguyên vì đó là bối cảnh vật lý thật.")
    (OUT_DIR / "building_coverage_method_v2.md").write_text("\n".join(M), encoding="utf-8")

    S = ["## 3. Mật độ xây dựng 250 m (Nhiệm vụ 3)\n",
         "Chi tiết phương pháp: `outputs/building_coverage_method_v2.md`. Tóm tắt thay đổi v2 → v2.1:\n",
         md_table(comp[["source", "n", "cov_v2_median", "cov_v2_1_median", "cov_excl_self_median", "n_v2_clipped_at_1",
                        "mean_abs_cov_diff", "n_cov_diff_gt_0_05", "n_neighbor_changed", "mean_neighbor_diff"]], floatfmt=".4f"), ""]
    (RESULTS_DIR / "_section_coverage.md").write_text("\n".join(S), encoding="utf-8")
    print(comp.T.to_string())
    print(f"replay median err {replay_err:.5f}; {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
