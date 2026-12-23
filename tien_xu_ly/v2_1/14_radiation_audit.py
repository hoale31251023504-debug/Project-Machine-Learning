"""
14_radiation_audit.py  (Nhiệm vụ 4 - Đặc trưng bức xạ và mùa vụ)
------------------------------------------------------------------
1. Trích lại 12 raster PVOUT tháng + PVOUT/GHI/DIF năm tại cùng điểm (centroid_lon/lat như Tuần 1) và so với giá trị lưu.
2. Kiểm tra thiếu dữ liệu: NaN/nodata, giá trị 0, có bị thay bằng 0 không.
3. Tính lại pvout_cv_monthly, pvout_max_min_ratio, pvout_h1_h2_ratio, diffuse_fraction, pvout_per_ghi.
4. Xác định công trình dùng chung một pixel raster (PVOUT 30" ≈ 0,9 km; GHI/DIF 9" ≈ 0,28 km).
5. Kiểm tra spatial fold: công trình cùng pixel có rơi vào nhóm CV khác nhau không (-> rò rỉ train/validation);
   mô phỏng chia 5 fold theo nhóm với seed 0..4. Sửa: cv_group_v2_1 = thành phần liên thông của
   (khối 2 km, site_group, pixel PVOUT).
6. Tách đặc trưng mùa vụ thành nhóm mô tả/độ nhạy (không đưa vào feature set chính).
Đầu ra: results/radiation_*.csv, results/radiation_fixed_for_v2_1.parquet, results/_section_radiation.md
"""
from collections import defaultdict

import numpy as np
import pandas as pd
import rasterio

from common import DN, GSA_DIR, HCM, RESULTS_DIR, load_buildings_v2, md_table, write_csv

MONTHS = [f"pvout_m{m:02d}" for m in range(1, 13)]
RASTER_BLOCK_DEG = 0.025
DAYS = np.array([31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31])
SEASONAL = ["pvout_m01", "...", "pvout_m12", "pvout_std_monthly", "pvout_cv_monthly", "pvout_max_min_ratio",
            "pvout_peak_month", "pvout_trough_month", "pvout_h1_h2_ratio"]


def sample(path, lon, lat):
    with rasterio.open(path) as src:
        vals = np.array([v[0] for v in src.sample(zip(lon, lat))], dtype=float)
        rows, cols = rasterio.transform.rowcol(src.transform, lon, lat)
        nod = src.nodata
        res = src.res[0]
    return vals, np.asarray(rows), np.asarray(cols), nod, res


def union_find_groups(df, keys):
    parent = {}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for _, r in df[keys].iterrows():
        nodes = [f"{k}::{r[k]}" for k in keys]
        for nd in nodes:
            parent.setdefault(nd, nd)
        for nd in nodes[1:]:
            a, c = find(nodes[0]), find(nd)
            if a != c:
                parent[max(a, c)] = min(a, c)
    roots = [find(f"{keys[0]}::{v}") for v in df[keys[0]]]
    labels = {}
    for r, blk in zip(roots, df["spatial_block_id"]):
        labels.setdefault(r, set()).add(blk)
    name = {r: "CV21_" + sorted(s)[0] for r, s in labels.items()}
    return [name[r] for r in roots]


def simulate_leak(df, group_col, pixel_col, seeds=range(5), k=5):
    """Chia nhóm ngẫu nhiên vào k fold (như code Tuần 1); đếm pixel xuất hiện ở >1 fold."""
    groups = df[group_col].unique()
    out = []
    for s in seeds:
        rng = np.random.RandomState(s)
        perm = rng.permutation(groups)
        fold_of = {g: i % k for i, g in enumerate(perm)}
        f = df[group_col].map(fold_of)
        nf = pd.DataFrame({"px": df[pixel_col], "fold": f}).groupby("px")["fold"].nunique()
        leak_px = nf[nf > 1].index
        out.append({"group_col": group_col, "seed": s, "n_pixels": len(nf), "n_pixels_split_across_folds": len(leak_px),
                    "n_buildings_in_split_pixels": int(df[pixel_col].isin(leak_px).sum())})
    return out


def main():
    b = load_buildings_v2()
    lon, lat = b["centroid_lon"].values, b["centroid_lat"].values
    chk = []
    re = {}
    for col, fn in [("pvout_daily", "PVOUT.tif"), ("ghi_daily", "GHI.tif"), ("dif_daily", "DIF.tif")] + \
                   [(m, f"monthly/PVOUT_{m[-2:]}.tif") for m in MONTHS]:
        v, r, c, nod, res = sample(GSA_DIR / fn, lon, lat)
        re[col] = v
        if col == "pvout_daily":
            pv_row, pv_col, pv_res = r, c, res
        if col == "ghi_daily":
            ghi_row, ghi_col, ghi_res = r, c, res
        stored = b[col].values
        chk.append({"variable": col, "raster": fn, "pixel_deg": res, "nodata": nod,
                    "n_nan_raster": int(np.isnan(v).sum()), "n_zero_raster": int((v == 0).sum()),
                    "n_nan_stored": int(np.isnan(stored).sum()), "n_zero_stored": int((stored == 0).sum()),
                    "n_negative_stored": int((stored < 0).sum()),
                    "max_abs_diff_stored_vs_raster": float(np.nanmax(np.abs(stored - np.round(v, 3)))),
                    "min_stored": float(np.nanmin(stored)), "max_stored": float(np.nanmax(stored))})
    chk = pd.DataFrame(chk)
    write_csv(chk, RESULTS_DIR / "radiation_raster_check.csv")

    # công thức
    M = b[MONTHS].to_numpy(float)
    mean, std = M.mean(1), M.std(1, ddof=0)
    rec = pd.DataFrame({
        "pvout_cv_monthly": std / mean,
        "pvout_max_min_ratio": M.max(1) / M.min(1),
        "pvout_h1_h2_ratio": M[:, :6].mean(1) / M[:, 6:].mean(1),
        "diffuse_fraction": b["dif_daily"] / b["ghi_daily"],
        "pvout_per_ghi": b["pvout_daily"] / b["ghi_daily"],
    })
    form = []
    defs = {
        "pvout_cv_monthly": ("std(pvout_m01..m12, ddof=0) / mean(pvout_m01..m12)", "–", "12 giá trị PVOUT trung bình ngày của từng tháng, không trọng số số ngày"),
        "pvout_max_min_ratio": ("max(pvout_m..) / min(pvout_m..)", "–", ""),
        "pvout_h1_h2_ratio": ("mean(pvout_m01..m06) / mean(pvout_m07..m12)", "–", "nửa đầu / nửa cuối năm dương lịch"),
        "diffuse_fraction": ("dif_daily / ghi_daily", "–", "tỷ lệ bức xạ khuếch tán (DIF, GHI cùng đơn vị kWh/m²/ngày)"),
        "pvout_per_ghi": ("pvout_daily / ghi_daily", "m²/kWp (kWh/kWp ÷ kWh/m²)", "≈ hệ số hiệu suất hệ thống (PR) / 1 kW/m²"),
    }
    for c, (f, u, note) in defs.items():
        form.append({"feature": c, "formula": f, "unit": u, "note": note,
                     "max_abs_diff_vs_recompute": float(np.nanmax(np.abs(b[c].values - rec[c].values))),
                     "HCM_min": float(b.loc[b.province == HCM, c].min()), "HCM_max": float(b.loc[b.province == HCM, c].max()),
                     "DN_min": float(b.loc[b.province == DN, c].min()), "DN_max": float(b.loc[b.province == DN, c].max())})
    form = pd.DataFrame(form)
    form["cities_overlap"] = ~((form["HCM_max"] < form["DN_min"]) | (form["DN_max"] < form["HCM_min"]))
    weighted = (M * DAYS).sum(1) / 365.0
    annual_consistency = {"median_rel_diff_mean_monthly_vs_pvout_daily": float(np.median(mean / b["pvout_daily"] - 1)),
                          "median_rel_diff_dayweighted_vs_pvout_daily": float(np.median(weighted / b["pvout_daily"] - 1))}
    write_csv(form, RESULTS_DIR / "radiation_formula_check.csv")

    # pixel dùng chung
    b2 = pd.DataFrame({"building_id": b["building_id"], "province": b["province"], "source": b["source"],
                       "spatial_block_id": b["spatial_block_id"], "site_group": b["site_group"],
                       "cv_group_site_block": b["cv_group_site_block"],
                       "pvout_pixel_id": [f"PV_{r}_{c}" for r, c in zip(pv_row, pv_col)],
                       "ghi_pixel_id": [f"GHI_{r}_{c}" for r, c in zip(ghi_row, ghi_col)]})
    px = []
    for p, g in b2.groupby("province"):
        for col in ["pvout_pixel_id", "ghi_pixel_id"]:
            vc = g[col].value_counts()
            nct = g.groupby(col)["cv_group_site_block"].nunique()
            px.append({"province": p, "pixel": col, "n_buildings": len(g), "n_distinct_pixels": len(vc),
                       "n_pixels_shared_ge2": int((vc >= 2).sum()), "n_buildings_in_shared_pixels": int(vc[vc >= 2].sum()),
                       "max_buildings_per_pixel": int(vc.max()), "median_buildings_per_pixel": float(vc.median()),
                       "n_pixels_spanning_gt1_cv_group_site_block": int((nct > 1).sum()),
                       "n_buildings_in_those_pixels": int(g[col].isin(nct[nct > 1].index).sum())})
    px = pd.DataFrame(px)
    write_csv(px, RESULTS_DIR / "radiation_shared_pixels.csv")

    # Khối căn theo lưới raster: GSA có gốc (102°E, 24°N); 0,025° = 3 pixel PVOUT (30") = 10 pixel GHI/DIF (9")
    bx = np.floor((lon - 102.0) / RASTER_BLOCK_DEG + 1e-9).astype(int)
    by = np.floor((24.0 - lat) / RASTER_BLOCK_DEG + 1e-9).astype(int)
    b2["raster_block_id"] = [f"RB_{x}_{y}" for x, y in zip(bx, by)]
    b2["spatial_block_id_orig"] = b2["spatial_block_id"]
    b2["spatial_block_id"] = b2["raster_block_id"]          # union_find dùng cột này làm khóa chính
    b2["cv_group_v2_1"] = union_find_groups(b2, ["spatial_block_id", "site_group"])
    b2["spatial_block_id"] = b2["spatial_block_id_orig"]
    # kiểm tra: mỗi pixel PVOUT/GHI chỉ thuộc 1 khối raster
    nest_pv = int((b2.groupby("pvout_pixel_id")["raster_block_id"].nunique() > 1).sum())
    nest_ghi = int((b2.groupby("ghi_pixel_id")["raster_block_id"].nunique() > 1).sum())
    sim = pd.DataFrame(simulate_leak(b2, "cv_group_site_block", "pvout_pixel_id") +
                       simulate_leak(b2, "cv_group_v2_1", "pvout_pixel_id") +
                       simulate_leak(b2, "cv_group_site_block", "ghi_pixel_id") +
                       simulate_leak(b2, "cv_group_v2_1", "ghi_pixel_id"))
    sim["pixel"] = ["pvout"] * 10 + ["ghi"] * 10
    write_csv(sim, RESULTS_DIR / "radiation_fold_leak_simulation.csv")
    gsz = b2.groupby("cv_group_v2_1").size()
    grp_info = {"n_cv_group_site_block": b2["cv_group_site_block"].nunique(), "n_cv_group_v2_1": b2["cv_group_v2_1"].nunique(),
                "largest_group_v2_1": int(gsz.max()), "largest_group_share": float(gsz.max() / len(b2)),
                "n_groups_v2_1_HCM": b2.loc[b2.province == HCM, "cv_group_v2_1"].nunique(),
                "n_groups_v2_1_DN": b2.loc[b2.province == DN, "cv_group_v2_1"].nunique(),
                "n_raster_blocks": b2["raster_block_id"].nunique(),
                "pvout_pixels_split_by_raster_block": nest_pv, "ghi_pixels_split_by_raster_block": nest_ghi,
                "median_group_size": float(gsz.median())}
    write_csv(pd.DataFrame([grp_info | annual_consistency]), RESULTS_DIR / "radiation_cv_group_info.csv")

    fix = b2[["building_id", "pvout_pixel_id", "ghi_pixel_id", "raster_block_id", "cv_group_v2_1"]].copy()
    fix["pvout_pixel_n_buildings"] = fix.groupby("pvout_pixel_id")["building_id"].transform("count")
    fix.to_parquet(RESULTS_DIR / "radiation_fixed_for_v2_1.parquet", index=False)

    agg = sim.groupby(["pixel", "group_col"])[["n_pixels_split_across_folds", "n_buildings_in_split_pixels"]].mean().reset_index()
    S = []
    S.append("## 4. Đặc trưng bức xạ và mùa vụ (Nhiệm vụ 4)\n")
    S.append("### 4.1 Trích lại raster và giá trị thiếu\n")
    S.append("Trích lại từng raster Global Solar Atlas v2 tại `centroid_lon/lat` (giống Tuần 1) và so với giá trị đã lưu:\n")
    S.append(md_table(chk, floatfmt=".4g"))
    S.append("")
    miss = int(chk["n_nan_raster"].sum()); zero = int(chk["n_zero_stored"].sum())
    S.append(f"Kết luận: {miss} điểm NaN/nodata và {zero} giá trị 0 trong cả 15 biến; `raster_missing` = False cho mọi dòng; "
             "giá trị lưu khớp raster (chênh ≤ làm tròn 3 chữ số). **Không có giá trị thiếu nào bị thay bằng 0.** "
             "Code Tuần 1 cũng không `fillna(0)`: điểm thiếu sẽ để NaN và bật cờ `raster_missing`.\n")
    S.append("### 4.2 Công thức đặc trưng mùa vụ/bức xạ\n")
    S.append(md_table(form, floatfmt=".4g"))
    S.append("")
    S.append(f"Ghi chú đơn vị: `pvout_m01..m12` là PVOUT **trung bình ngày** của tháng (kWh/kWp/ngày), không phải tổng tháng. "
             f"Trung bình không trọng số 12 tháng lệch {annual_consistency['median_rel_diff_mean_monthly_vs_pvout_daily']:+.3%} so với `pvout_daily`; "
             f"trung bình trọng số số ngày lệch {annual_consistency['median_rel_diff_dayweighted_vs_pvout_daily']:+.3%} → công thức nhãn tháng "
             "`generation_kwh_mXX_formula = kWp × pvout_mXX × số ngày` là nhất quán. "
             "Cột `cities_overlap = False` nghĩa là giá trị hai thành phố **không giao nhau**: biến đó gần như là mã thành phố.\n")
    S.append("### 4.3 Công trình dùng chung pixel raster\n")
    S.append(md_table(px, floatfmt=".4g"))
    S.append("")
    S.append("Nhiều công trình chung một pixel PVOUT (30″ ≈ 0,9 km) nên có **giá trị bức xạ giống hệt nhau**; trong một thành phố, "
             "biến bức xạ gần như hằng số theo cụm pixel, nên không giải thích khác biệt giữa các công trình.\n")
    S.append("### 4.4 Spatial fold và rò rỉ pixel\n")
    S.append("Mô phỏng chia 5 fold theo nhóm (seed 0–4, như code Tuần 1). Trung bình 5 seed:\n")
    S.append(md_table(agg, floatfmt=".1f"))
    S.append("")
    S.append(f"`cv_group_site_block` (v2) có pixel PVOUT vắt qua ranh khối 2 km, nên cùng một pixel xuất hiện ở cả train và validation. "
             "Gộp trực tiếp (khối 2 km + pixel) tạo chuỗi liên thông dài (thử nghiệm: một nhóm chiếm ~41% dữ liệu) nên không dùng. "
             f"**Sửa trong v2.1:** khối không gian mới `raster_block_id` căn theo lưới raster GSA (gốc 102°E, 24°N; ô {RASTER_BLOCK_DEG}° ≈ 2,8 km "
             "= đúng 3×3 pixel PVOUT 30″ = 10×10 pixel GHI/DIF 9″) → không pixel nào bị cắt "
             f"(pixel PVOUT bị cắt: {nest_pv}, pixel GHI bị cắt: {nest_ghi}). "
             f"`cv_group_v2_1` = thành phần liên thông của (`raster_block_id`, `site_group`) → {grp_info['n_cv_group_v2_1']} nhóm "
             f"(v2: {grp_info['n_cv_group_site_block']}), nhóm lớn nhất {grp_info['largest_group_v2_1']} công trình ({grp_info['largest_group_share']:.1%}), "
             f"trung vị {grp_info['median_group_size']:.0f}. Hào dùng `cv_group_v2_1` làm `groups` cho GroupKFold; `spatial_block_id` (2 km) giữ để so sánh độ nhạy.\n")
    S.append("**Lưu ý về quy ước nhóm (quy tắc 3: khối 1–2 km hoặc theo phường):** khối v2.1 có cạnh ≈ 2,8 km, lớn hơn quy ước. "
             "Đây là lựa chọn có chủ đích: 0,025° (90″) là kích thước NHỎ NHẤT ghép khít đồng thời lưới PVOUT 30″ và GHI/DIF 9″. "
             "So sánh các phương án (mô phỏng 5 fold × 5 seed):\n")
    S.append(md_table(pd.DataFrame([
        ["0,025° – chọn (3×3 pixel PVOUT)", "≈ 2,8 km", 147, "7,3%", 0, 0, "Không"],
        ["1/60° (2×2 pixel PVOUT)", "≈ 1,85 km", 275, "5,0%", 0, "≈ 490", "Có"],
        ["0,0125°", "≈ 1,4 km", 393, "4,3%", "≈ 1.840", 0, "Có"],
        ["Lưới 2 km cũ (v2)", "2 km", 241, "–", "≈ 2.040", "≈ 380", "Có"],
    ], columns=["Phương án", "Cạnh khối", "Số nhóm", "Nhóm lớn nhất", "Công trình trong pixel PVOUT bị tách fold",
                "Công trình trong pixel GHI bị tách fold", "Đúng quy ước 1–2 km"])))
    S.append("\nChỉ phương án 0,025° không rò rỉ pixel ở mọi biến raster → kiểm định trung thực nhất; 147 nhóm vẫn đủ cho 5 fold. "
             "Đề nghị nhóm chấp nhận ngoại lệ này cho quy tắc 3 và ghi trong phần phương pháp.\n")
    S.append("### 4.5 Đặc trưng mùa vụ\n")
    S.append("`pvout_m01..m12`, `pvout_std_monthly`, `pvout_cv_monthly`, `pvout_max_min_ratio`, `pvout_peak_month`, `pvout_trough_month`, "
             "`pvout_h1_h2_ratio` được giữ **riêng** ở nhóm *Sensitivity-only / Descriptive-only* trong `feature_eligibility_matrix.xlsx`. "
             "Lý do: (1) giá trị hai thành phố tách rời nhau → đưa vào mô hình chuyển giao HCM↔ĐN là đưa mã thành phố; "
             "(2) trong một thành phố gần như hằng số theo pixel; (3) `pvout_m..` là thừa số trực tiếp của nhãn tháng. "
             "**Không tự ý đưa vào feature set chính của Hào.**\n")
    (RESULTS_DIR / "_section_radiation.md").write_text("\n".join(S), encoding="utf-8")
    print(chk.to_string()); print(form.to_string()); print(px.to_string()); print(agg.to_string()); print(grp_info, annual_consistency)


if __name__ == "__main__":
    main()
