"""Kiểm thử dữ liệu, mô hình, tối ưu và demo. Mỗi dòng PASS là một phép tính vừa chạy, không đọc lại kết luận có sẵn.

python tests/kiem_thu.py [file.md]     Bảng: Test ID | Nội dung | Expected | Actual | Status
Test cần Node.js sẽ ghi SKIP nếu máy không có Node, không ghi PASS.
"""
import hashlib
import itertools
import json
import shutil
import subprocess
import sys
import tempfile
import warnings
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from scipy.optimize import Bounds, LinearConstraint, milp
from sklearn.linear_model import LinearRegression
from sklearn.metrics import r2_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from common import (CORE, DATA, EXPERIMENTS, K, RESULTS, SEEDS, TARGET, block_folds, load, milp_selection,  # noqa: E402
                    milp_status, random_folds)

warnings.filterwarnings("ignore")
SHA_V21 = "4b81ce4329e7bdec34c0435d063ef2f4fb18f3d65e56798079e2905b57b1f02b"
ROWS = []


class Skip(Exception):
    pass


def test(tid, name, expected):
    """Hàm trả về (đạt hay không, giá trị thực tế)."""
    def deco(fn):
        try:
            ok, actual = fn()
            status = "PASS" if ok else "FAIL"
        except Skip as e:
            status, actual = "SKIP", str(e)
        except Exception as e:
            status, actual = "ERROR", f"{type(e).__name__}: {e}"
        ROWS.append((tid, name, expected, actual, status))
        print(f"{status:5} {tid} {name}: {actual}", flush=True)
        return fn
    return deco


d = load()
full = gpd.read_parquet(DATA / "buildings_v2_reviewed.parquet")
folds = pd.read_csv(DATA / "folds.csv")
y, area, pvout = d[TARGET].to_numpy(), d.roof_area_m2.to_numpy(), d.pvout_daily.to_numpy()
cap, ids = d.potential_capacity_kwp_formula.to_numpy(), d.building_id.to_numpy()
cost = np.rint(cap * 12.5e6)
wb = (d.source == "survey_wb").to_numpy()

# ---------- A. Cấu trúc dữ liệu ----------


@test("A1", "Bộ v2.1 đúng bản đã chốt", "5.000 × 116, SHA-256 4b81ce43…f02b, building_id duy nhất")
def _():
    sha = hashlib.sha256((DATA / "buildings_v2_reviewed.parquet").read_bytes()).hexdigest()
    return sha == SHA_V21 and full.shape == (5000, 116) and full.building_id.is_unique, f"{full.shape[0]} × {full.shape[1]}, {sha[:8]}…{sha[-4:]}"


@test("A2", "Bảng cho mô hình: kích thước, khoá, nguồn", "4.980 × 52; WB 485, OSM HCM 2.260, OSM ĐN 2.235")
def _():
    n = d.source.value_counts().to_dict()
    return (d.shape == (4980, 52) and d.building_id.is_unique and n == {"survey_wb": 485, "osm_hcmc": 2260, "osm_danang": 2235},
            f"{d.shape[0]} × {d.shape[1]}; {n['survey_wb']}, {n['osm_hcmc']}, {n['osm_danang']}")


@test("A3", "Kiểu số và ô thiếu ở biến mô hình và nhãn", "14 cột kiểu số, 0 ô thiếu hoặc vô hạn")
def _():
    X = d[CORE + ["pvout_daily", TARGET]]
    bad = int((~np.isfinite(X.to_numpy(float))).sum())
    num = sum(pd.api.types.is_numeric_dtype(t) for t in X.dtypes)
    return num == 14 and bad == 0, f"{num} cột kiểu số, {bad} ô lỗi"


@test("A4", "Bảng mô hình khớp bộ v2.1 (lọc eligible)", "0 ô khác nhau ở các cột chung")
def _():
    f = full[full.eligible_for_portfolio_v2_1.astype(bool)].reset_index(drop=True)
    common = [c for c in d if c in f]
    diff = sum(int((~((f[c] == d[c]) | (f[c].isna() & d[c].isna()))).sum()) for c in common)
    return len(f) == len(d) and diff == 0, f"{diff} ô khác, {len(common)} cột chung"


@test("A5", "Fold sinh lại từ seed khớp folds.csv", "10/10 cột fold")
def _():
    g = d.cv_group_v2_1.astype(str)
    ok = sum(int((block_folds(g, s) == folds[f"block_seed{s}"]).all()) + int((random_folds(len(d), s) == folds[f"random_seed{s}"]).all())
             for s in SEEDS)
    return ok == 10 and (folds.building_id == d.building_id).all(), f"{ok}/10 cột fold"


# ---------- B. Logic nghiệp vụ ----------


@test("B1", "Công suất = 0,7 × 0,2 × diện tích polygon", "lệch ≤ 0,005 kWp (làm tròn 2 chữ số)")
def _():
    e = np.abs(cap - .7 * .2 * area).max()
    return e <= .005 + 1e-9, f"lệch lớn nhất {e:.4f} kWp"


@test("B2", "Nhãn = kWp × PVOUT ngày × 365 (kWh/năm)", "sai số tương đối ≤ 1e-4; so với 0,14·A·PVOUT·365 ≤ 1,2e-3")
def _():
    a, b = np.abs(y / (cap * pvout * 365) - 1).max(), np.abs(y / (.14 * area * pvout * 365) - 1).max()
    return a <= 1e-4 and b <= 1.2e-3, f"{a:.2e}; {b:.2e}"


@test("B3", "Giá trị âm, bằng 0 hoặc ngoài khoảng hợp lý", "diện tích ≥ 30 m²; PVOUT trong 3–5 kWh/kWp/ngày; nhãn > 0")
def _():
    return area.min() >= 30 and 3 < pvout.min() and pvout.max() < 5 and y.min() > 0, \
        f"diện tích {area.min():.1f}–{area.max():.0f}; PVOUT {pvout.min():.3f}–{pvout.max():.3f}; nhãn nhỏ nhất {y.min():.0f}"


@test("B4", "PVOUT ngày khớp trung bình 12 tháng theo số ngày", "lệch tương đối < 0,05%")
def _():
    m = d[[f"pvout_m{i:02d}" for i in range(1, 13)]].to_numpy() @ np.array([31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]) / 365
    e = np.abs(m / pvout - 1).max()
    return e < 5e-4, f"{100 * e:.3f}%"


@test("B5", "Diện tích tính lại từ polygon ở UTM 48N/49N", "lệch tương đối < 0,02%")
def _():
    f = full.set_index("building_id").loc[ids]
    e = max(np.abs(f[f.province == p].to_crs(c).area / f[f.province == p].roof_area_m2 - 1).max()
            for p, c in (("TP. Hồ Chí Minh", 32648), ("Đà Nẵng", 32649)))
    return e < 2e-4, f"{100 * e:.4f}%"


@test("B6", "Không có công trình bị tính hai lần giữa các nguồn", "0 cặp polygon chồng nhau trên 5% diện tích")
def _():
    f = full[full.eligible_for_portfolio_v2_1.astype(bool)][["building_id", "geometry"]].to_crs(32648).reset_index(drop=True)
    j = gpd.sjoin(f, f, predicate="intersects").reset_index()
    j = j[j["index"] < j.index_right]
    a, b = f.geometry.iloc[j["index"]].reset_index(drop=True), f.geometry.iloc[j.index_right].reset_index(drop=True)
    over = (a.intersection(b).area / np.minimum(a.area, b.area)).max()
    return over <= .05, f"{len(j)} cặp chạm cạnh, chồng lớn nhất {100 * over:.2f}%"


@test("B7", "Đặc trưng hình học tính lại đúng định nghĩa", "log, độ đặc, tỷ lệ cạnh, độ chữ nhật lệch < 2e-4")
def _():
    e = [np.abs(d.log_roof_area_m2 - np.log(area)).max(), np.abs(d.compactness - 4 * np.pi * area / d.perimeter_m**2).max(),
         np.abs(d.aspect_ratio - d.mrr_length_m / d.mrr_width_m).max(), np.abs(d.rectangularity - area / (d.mrr_length_m * d.mrr_width_m)).max()]
    return max(e) < 2e-4, f"lệch lớn nhất {max(e):.1e}"


# ---------- C. Mô hình ----------


@test("C1", "Tập E2 không chứa PVOUT, nhãn, toạ độ, định danh", "12 biến, 0 biến cấm")
def _():
    bad = [c for c in CORE if any(p in c for p in ("pvout", "formula", "usable", "ghi", "lon", "lat", "ward", "_id", "group"))]
    return len(CORE) == 12 and not bad, f"{len(CORE)} biến, {len(bad)} biến cấm"


@test("C2", "Nhóm không gian và pixel PVOUT không bị chia giữa train và test", "147 nhóm, 0 nhóm và 0 pixel bị chia ở 5 seed")
def _():
    n = [sum(int((folds[f"block_seed{s}"].groupby(d[c]).nunique() > 1).sum()) for s in SEEDS) for c in ("cv_group_v2_1", "pvout_pixel_id")]
    return d.cv_group_v2_1.nunique() == 147 and n == [0, 0], f"{d.cv_group_v2_1.nunique()} nhóm; {n[0]} nhóm, {n[1]} pixel bị chia"


@test("C3", "Quy tắc lấy log không phụ thuộc dữ liệu test", "cùng quyết định khi chỉ nhìn tập train ở cả 35 lần chia")
def _():
    X = d[CORE + ["pvout_daily"]]
    whole = X.min() > 0
    train = [folds[f"block_seed{s}"] != i for s in SEEDS for i in range(K)] + [d.source == s for s in ("osm_hcmc", "osm_danang") for _ in SEEDS]
    bad = sum(not ((X[t].min() > 0) == whole).all() for t in train)
    return bad == 0, f"{bad} lần khác"


oof = pd.read_parquet(RESULTS / "oof_predictions_block.parquet")
bench = pd.read_csv(RESULTS / "ml_benchmark.csv").set_index(["split", "experiment", "model"])


@test("C4", "Mỗi công trình được dự đoán ngoài fold đúng một lần ở mỗi cấu hình", "75 cấu hình × 4.980")
def _():
    n = oof.groupby(["experiment", "model", "seed"]).building_id.agg(["size", "nunique"])
    lab = oof.y_formula.to_numpy() == d.set_index("building_id")[TARGET].loc[oof.building_id].to_numpy()
    f = oof.merge(folds, on="building_id")
    right = all((f.loc[f.seed == s, "fold"] == f.loc[f.seed == s, f"block_seed{s}"]).all() for s in SEEDS)
    return len(n) == 75 and (n == 4980).all().all() and lab.all() and right, f"{len(n)} cấu hình, nhãn khớp {lab.mean():.0%}, fold khớp: {right}"


@test("C5", "R² chia khối tính lại từ dự đoán ngoài fold", "LR log E1 0,9997; LightGBM E2 0,956; khớp ml_benchmark.csv")
def _():
    r = oof.groupby(["experiment", "model", "seed", "fold"])[["y_formula", "y_pred"]].apply(lambda q: r2_score(q.y_formula, q.y_pred))
    r = r.groupby(["experiment", "model", "seed"]).mean().groupby(["experiment", "model"]).mean()
    e = max(abs(v - bench.R2_mean["block", ex, m]) for (ex, m), v in r.items())
    a, b = r["E1", "LR_log"], r["E2", "LightGBM"]
    return round(a, 4) == .9997 and round(b, 3) == .956 and e < 1e-7, f"{a:.5f}; {b:.5f}; lệch bảng {e:.0e}"  # XGBoost trả về float32


@test("C6", "Huấn luyện lại HCMC → Đà Nẵng, chỉ OSM, chỉ diện tích", "LightGBM 0,639; LR log 0,997")
def _():
    tr, te = d[d.source == "osm_hcmc"], d[d.source == "osm_danang"]
    c = EXPERIMENTS["E1"]
    lg = [r2_score(te[TARGET], np.exp(LGBMRegressor(n_estimators=300, learning_rate=.05, num_leaves=31, subsample=.8, subsample_freq=1,
                                                   colsample_bytree=.8, random_state=s, n_jobs=1, verbose=-1)
                                     .fit(tr[c], np.log(tr[TARGET])).predict(te[c]))) for s in SEEDS]
    lr = r2_score(te[TARGET], np.exp(LinearRegression().fit(np.log(tr[c]), np.log(tr[TARGET])).predict(np.log(te[c]))))
    return round(np.mean(lg), 3) == .639 and round(lr, 3) == .997, f"{np.mean(lg):.4f}; {lr:.4f}"


@test("C7", "Đối chứng rò rỉ: xáo nhãn trong tập train", "R² ≤ 0,05 khi nhãn train bị xáo")
def _():
    f = folds.block_seed0.to_numpy()
    r = []
    for i in range(K):
        t = np.log(y[f != i])
        p = LGBMRegressor(n_estimators=100, random_state=0, n_jobs=1, verbose=-1).fit(d.loc[f != i, CORE], np.random.default_rng(i).permutation(t))
        r.append(r2_score(np.log(y[f == i]), p.predict(d.loc[f == i, CORE])))
    return max(r) <= .05, f"R² lớn nhất {max(r):.3f}"


@test("C8", "Regret ở 500 tỷ (so với sản lượng công thức)", "2,37% / 1,99% / 0,0001%; 15/15 lần giải OPTIMAL")
def _():
    q = pd.read_csv(RESULTS / "e2_decision_regret_runs.csv")
    q = q[q.budget_ty == 500].set_index(["experiment", "model"]).sort_index()
    h = [q.loc[k] for k in (("E1", "LR_log"), ("E2", "LightGBM"), ("E4", "LR_log"))]
    m, sd, n = [x.regret_pct.mean() for x in h], [x.regret_pct.std() for x in h], sum((x.status == "OPTIMAL").sum() for x in h)
    ok = round(m[0], 2) == 2.37 and round(m[1], 2) == 1.99 and round(m[2], 4) == .0001 and n == 15
    return ok, f"{m[0]:.3f} ± {sd[0]:.3f}; {m[1]:.3f} ± {sd[1]:.3f}; {m[2]:.5f} ± {sd[2]:.5f}; {n}/15 OPTIMAL"


# ---------- D. Tối ưu ----------


def knap(v, c, b, limit=60, lo=None):
    A, low, high = [c / 1e6], [-np.inf], [b / 1e6]
    if lo is not None:
        A.append(lo[0]), low.append(lo[1]), high.append(np.inf)
    return milp(-v / 1e6, integrality=np.ones(len(v)), bounds=Bounds(0, 1), constraints=LinearConstraint(np.array(A), low, high),
                options=dict(mip_rel_gap=0, time_limit=limit))


def rank(score, b):
    x, left = np.zeros(len(y), bool), b
    for i in np.lexsort((ids, -score)):
        if cost[i] <= left:
            x[i], left = True, left - cost[i]
    return x


B = 5e11
best = knap(y, cost, B)
xb = milp_selection(best)
xa, xr = rank(area, B), rank(y / cost, B)


@test("D1", "Giải lại MILP ở 500 tỷ", "OPTIMAL, 231 mái, 57,912 GWh, chi ≤ 500 tỷ")
def _():
    g = y[xb].sum() / 1e6
    return milp_status(best) == "OPTIMAL" and xb.sum() == 231 and round(g, 3) == 57.912 and cost[xb].sum() <= B, \
        f"{milp_status(best)}, {xb.sum()} mái, {g:.6f} GWh, {cost[xb].sum() / 1e9:.4f} tỷ, gap {best.mip_gap:.1e}"


@test("D2", "Mức hơn so với xếp theo diện tích và theo lợi ích/chi phí", "+2,62%; +0,0025%")
def _():
    a, r = 100 * (y[xb].sum() / y[xa].sum() - 1), 100 * (y[xb].sum() / y[xr].sum() - 1)
    return round(a, 2) == 2.62 and round(r, 4) == .0025, f"+{a:.3f}%; +{r:.5f}%"


@test("D3", "Cận trên độc lập với solver (nới lỏng liên tục, Dantzig)", "tham lam ≤ MILP ≤ cận trên")
def _():
    o = np.argsort(-y / cost, kind="stable")
    c = np.cumsum(cost[o])
    k = np.searchsorted(c, B, side="right")
    ub = y[o[:k]].sum() + (B - (c[k - 1] if k else 0)) / cost[o[k]] * y[o[k]]
    return y[xr].sum() <= y[xb].sum() <= ub + 1e-3, f"MILP thấp hơn cận trên {100 * (1 - y[xb].sum() / ub):.6f}%"


@test("D4", "MILP đúng trên bài nhỏ, so với liệt kê hết", "20/20 bài 12 mái trùng giá trị tối ưu")
def _():
    ok, X = 0, np.array(list(itertools.product((0, 1), repeat=12)))
    for s in range(20):
        i = np.random.default_rng(s).choice(np.flatnonzero(area < 2000), 12, replace=False)
        b = .4 * cost[i].sum()
        true = (X @ y[i])[X @ cost[i] <= b].max()
        ok += abs(y[i][milp_selection(knap(y[i], cost[i], b))].sum() - true) < 1e-3
    return ok == 20, f"{ok}/20"


@test("D5", "Phân biệt vô nghiệm với hết giờ", "INFEASIBLE khi ràng buộc mâu thuẫn; TIME_LIMIT… khi giới hạn rất ngắn")
def _():
    a = milp_status(knap(y, cost, B, lo=(cost / 1e6 * wb, 2 * B / 1e6)))
    b = milp_status(knap(y * np.random.default_rng(0).normal(1, .3, len(y)), cost, B, limit=.001))
    return a == "INFEASIBLE" and b.startswith("TIME_LIMIT"), f"{a}; {b}"


@test("D6", "28 danh mục đã lưu: nhị phân, trong ngân sách, khớp bảng tổng hợp", "28/28")
def _():
    p, s = pd.read_csv(RESULTS / "portfolios_selected.csv"), pd.read_csv(RESULTS / "portfolios_summary.csv")
    ok = 0
    for r in s.itertuples():
        x = p[f"{r.method}_{r.budget_ty}ty"].to_numpy()
        ok += set(np.unique(x)) <= {0, 1} and cost @ x <= r.budget_ty * 1e9 and x.sum() == r.n and abs(y @ x / 1e6 - r.generation_gwh) < 1e-6
    return (p.building_id == ids).all() and ok == len(s) == 28, f"{ok}/{len(s)}"


# ---------- E. Demo ----------
DEMO, EVI = ROOT / "demo/ma_nguon", ROOT / "demo/bang_chung_kiem_thu"
J = json.loads((DEMO / "data.json").read_text(encoding="utf-8"))
page = (ROOT / "docs/index.html").read_text(encoding="utf-8")


@test("E1", "Dữ liệu trong demo khớp bảng mô hình", "4.980 mái, cùng thứ tự; diện tích, kWp, sản lượng, nguồn, công trình công khớp")
def _():
    ok = (J["id"] == d.building_id.tolist() and np.allclose(J["a"], area, atol=.0051) and np.allclose(J["k"], cap) and np.allclose(J["g"], y)
          and J["s"] == d.source.map({"survey_wb": 0, "osm_hcmc": 1, "osm_danang": 2}).tolist() and J["p"] == d.is_public_facility.astype(int).tolist())
    return ok, f"{len(J['id'])} mái, khớp: {ok}"


@test("E2", "docs/index.html được ghép từ đúng mã nguồn demo", "giống từng ký tự, trừ phần phông chữ")
def _():
    t = (DEMO / "tpl.html").read_text(encoding="utf-8").replace("/*SOLVER*/", (DEMO / "solver.js").read_text(encoding="utf-8"))
    a, b = t.replace("/*DATA*/", (DEMO / "data.json").read_text(encoding="utf-8").replace("</", "<\\/")).split("/*FONT*/")
    ok = page.startswith(a) and page.endswith(b)
    return ok, f"khớp: {ok}"


@test("E3", "Danh mục MILP và điểm số trong demo khớp results/", "7 mức ngân sách; R² và regret trùng CSV")
def _():
    pub = ROOT / "results"  # demo dựng từ bảng đã công bố, không phải từ lần chạy lại
    s = pd.read_csv(pub / "portfolios_summary.csv").query("method == 'knapsack'").set_index("budget_ty")
    e = max(abs(y[J["milp"][str(b)]].sum() / 1e6 / s.generation_gwh[b] - 1) for b in s.index)
    over = max(cost[J["milp"][str(b)]].sum() - b * 1e9 for b in s.index)
    ref = pd.read_csv(pub / "ml_benchmark.csv").set_index(["split", "experiment", "model"]).R2_mean
    split = ["random", "block", "osm_danang->osm_hcmc", "osm_hcmc->osm_danang"]
    r2 = max(abs(v - ref[sp, ex, m]) for ex, q in J["r"]["r2"].items() for m, w in q.items() for sp, v in zip(split, w))
    g = pd.read_csv(pub / "e2_decision_regret.csv").query("budget_ty == 500").set_index(["experiment", "model"]).regret_pct_mean
    rg = max(abs(v[0] - g[tuple(k.split("|"))]) for k, v in J["r"]["reg"].items())
    return e < 1e-6 and over <= 0 and r2 < 1e-9 and rg < 1e-9, f"sản lượng lệch {100 * e:.1e}%; R² lệch {r2:.0e}; regret lệch {rg:.0e}"


@test("E4", "Chạy lại bộ giải nhanh ở mọi vị trí thanh kéo, tính lại ràng buộc từ dữ liệu", "7.938/7.938 đạt; số mái và sản lượng trùng bằng chứng đã lưu")
def _():
    if not shutil.which("node"):
        raise Skip("máy không có Node.js, chưa chạy")
    with tempfile.TemporaryDirectory() as t:
        for f in ("solver.js", "data.json", "kiem_thu_tat_ca.js"):
            shutil.copy(DEMO / f, t)
        subprocess.run(["node", "kiem_thu_tat_ca.js"], cwd=t, check=True, capture_output=True)
        out = json.loads((Path(t) / "kiem_thu_picks.json").read_text())["o"]
    c, w, pub, dn = cap * 12.5, pd.factorize(d.ward_code)[0], d.is_public_facility.to_numpy(bool), (d.source == "osm_danang").to_numpy()
    ev = pd.read_csv(EVI / "kiem_thu_7938_to_hop.csv", encoding="utf-8-sig")
    ok = same = 0
    for (a, lim, p, _, _, s), n, g in zip(out, ev.so_mai, ev.san_luong_cong_thuc_gwh):
        s = np.array(s)
        cs, B5 = c[s], 5e5
        ok += (len(set(s)) == len(s) and cs.sum() <= B5 + 1e-3 and cs[dn[s]].sum() >= a / 100 * B5 - 1e-3 and cs[pub[s]].sum() >= p / 100 * B5 - 1e-3
               and (lim >= 30 or np.bincount(w[s], cs).max() <= lim / 100 * B5 + 1e-3))
        same += len(s) == n and abs(y[s].sum() / 1e6 - g) < 1e-5
    return ok == same == len(out) == 7938, f"{ok}/{len(out)} đạt; {same}/{len(ev)} trùng"


@test("E5", "Khoảng cách bộ giải nhanh với MILP trong bằng chứng đã lưu", "244 tổ hợp; kém nghiệm MILP ≤ 0,21%, kém cận trên ≤ 0,21%")
def _():
    m = pd.read_csv(EVI / "so_voi_milp_244_to_hop.csv", encoding="utf-8-sig")
    a, b = 100 * (1 - m.nhanh_gwh_sau_dieu_chinh / m.milp_gwh_sau_dieu_chinh), 100 * (1 - m.nhanh_gwh_sau_dieu_chinh / m.can_tren_milp_gwh)
    return len(m) == 244 and a.max() <= .21 and b.max() <= .21, f"{len(m)}; {a.max():.3f}% (trung bình {a.mean():.3f}%); {b.max():.3f}%"


@test("E6", "Cách nói trong demo", "không còn câu dễ hiểu sai; có ghi bộ giải nhanh không phải MILP")
def _():
    bad = [p for p in ("sẽ được lắp pin", "thành phố được đoán", "Số mái được lắp", "sản lượng thực tế", "gần tối ưu trong mọi",
                         "Sang thành phố khác, điểm mới tách ra") if p in page]
    need = [p for p in ("không phải MILP", "không phải điện đo thật", "Kết quả không đại diện cho mọi tổ hợp") if p not in page]
    return not bad and not need, f"còn {len(bad)} câu cần sửa, thiếu {len(need)} câu cảnh báo"


count = pd.Series([r[4] for r in ROWS]).value_counts()
total = ", ".join(f"{count.get(s, 0)} {s}" for s in ("PASS", "FAIL", "ERROR", "SKIP")) + f" / {len(ROWS)} test"
table = ["| Test ID | Nội dung | Expected | Actual | Status |", "| --- | --- | --- | --- | --- |"]
table += ["| " + " | ".join(str(c).replace("|", "/") for c in r) + " |" for r in ROWS]
print("\n" + total)
if len(sys.argv) > 1:
    Path(sys.argv[1]).write_text("\n".join(table) + f"\n\n{total}\n", encoding="utf-8")
raise SystemExit(bool(count.get("FAIL", 0) + count.get("ERROR", 0)))
