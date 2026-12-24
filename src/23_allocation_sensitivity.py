"""Ràng buộc phân bổ, tập ứng viên, đơn giá và độ nhạy (Bảng 4.14, 4.15, 4.17, I.1).

Cùng mô hình với notebooks/run_task2.ipynb nhưng chỉ cần dữ liệu trong kho. Kết quả được đối chiếu
với bảng của Phương trong results/doi_chieu/task2/.

python src/23_allocation_sensitivity.py
"""
import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from scipy import sparse
from scipy.optimize import Bounds, LinearConstraint, milp

from common import RESULTS, ROOT, TARGET, load, milp_selection, milp_status

REF = ROOT / "results/doi_chieu/task2"
df = load()
N = len(df)
G = df[TARGET].to_numpy()
CAP = df.potential_capacity_kwp_formula.to_numpy()
AREA, PVOUT = df.roof_area_m2.to_numpy(), df.pvout_daily.to_numpy()
WB = (df.source == "survey_wb").to_numpy()
DN = (df.source == "osm_danang").to_numpy()
PUB = df.is_public_facility.to_numpy(bool)
WARD, WARDS = pd.factorize(df.ward_code, sort=True)
W = len(WARDS)
B500, LIMIT = 500_000.0, 60  # triệu VND, giây
COST = np.rint(CAP * 12.5e6) / 1e6


def solve(value, cost, budget, cap=None, pub=None, danang=None, min_wards=None):
    """Knapsack 0/1. cap, pub, danang là tỷ lệ của ngân sách; min_wards là số phường tối thiểu."""
    n, m = len(value), W if min_wards else 0
    rows, lo, hi = [cost], [-np.inf], [budget]
    if cap:
        for w in range(W):
            c = np.where(WARD == w, cost, 0)
            if c.sum() > cap * budget:
                rows.append(c), lo.append(-np.inf), hi.append(cap * budget)
    for share, mask in ((pub, PUB), (danang, DN)):
        if share:
            rows.append(np.where(mask, cost, 0)), lo.append(share * budget), hi.append(np.inf)
    A = sparse.csr_matrix(np.array(rows))
    if m:  # y_w = 1 khi và chỉ khi phường w có mái được chọn
        member = sparse.csr_matrix((np.ones(n), (WARD, np.arange(n))), (W, n))
        A = sparse.bmat([[A, None], [member, -sparse.eye(W)], [sparse.eye(n), -member.T],
                         [None, sparse.csr_matrix(np.ones((1, W)))]]).tocsr()
        lo = np.r_[lo, np.zeros(W), np.full(n, -np.inf), min_wards]
        hi = np.r_[hi, np.full(W, np.inf), np.zeros(n), np.inf]
    constrained = len(rows) > 1 or m
    r = milp(np.r_[-value / 1e6, np.zeros(m)], integrality=np.ones(n + m), bounds=Bounds(0, 1),
             constraints=LinearConstraint(A, lo, hi),
             options=dict(mip_rel_gap=1e-6 if constrained else 0.0, time_limit=LIMIT))
    return milp_selection(r, n), milp_status(r), r.mip_gap


def pct(a, b):
    return 100 * (a / b - 1)


# Phân bổ không gian ở 500 tỷ
SPATIAL = {"S0_Unconstrained": {}, "S_WardCap_10pct": dict(cap=.10), "S_WardCap_15pct": dict(cap=.15),
           "S_WardCap_20pct": dict(cap=.20), "S_WardCap_30pct": dict(cap=.30), "S_WardCap_40pct": dict(cap=.40),
           "S_MinWards_20": dict(min_wards=20), "S_MinWards_30": dict(min_wards=30), "S_MinWards_40": dict(min_wards=40),
           "S_MinWards_50": dict(min_wards=50), "S_PublicMin_10pct": dict(pub=.10), "S_PublicMin_20pct": dict(pub=.20),
           "S_PublicMin_30pct": dict(pub=.30), "S_Combined_Diversified": dict(cap=.20, min_wards=20, pub=.10),
           "S_Combined_Strict": dict(cap=.15, min_wards=40, pub=.20), "S_CityFloor_Danang20pct": dict(danang=.20)}

# Độ nhạy: đơn giá (triệu/kWp), tỷ lệ diện tích dùng được, mật độ công suất, hệ số PVOUT, hệ số sản lượng OSM
SENS = {"capex_base": (12.5, .7, .2, 1, 1), "capex_low_11m": (11, .7, .2, 1, 1), "capex_high_14m": (14, .7, .2, 1, 1),
        "usable_low_0.60": (12.5, .6, .2, 1, 1), "usable_high_0.80": (12.5, .8, .2, 1, 1),
        "density_low_0.18": (12.5, .7, .18, 1, 1), "density_high_0.22": (12.5, .7, .22, 1, 1),
        "pvout_low_-8pct": (12.5, .7, .2, .92, 1), "pvout_high_+8pct": (12.5, .7, .2, 1.08, 1),
        "combined_conservative": (12.5, .6, .18, .92, 1), "combined_optimistic": (12.5, .8, .22, 1.08, 1),
        "asymmetric_wb_ok_osm_haircut": (12.5, .7, .2, 1, .8)}


def scenario(name):
    capex, usable, density, pv, osm = SENS[name]
    if name == "capex_base":
        return G, COST
    k = np.round(AREA * usable * density, 2)
    g = np.round(k * PVOUT * pv * 365, 2)
    return np.where(WB, g, np.round(g * osm, 2)), np.rint(k * capex * 1e6) / 1e6


def run_spatial(name):
    x, status, gap = solve(G, COST, B500, **SPATIAL[name])
    spent, by_ward = COST[x].sum(), np.bincount(WARD[x], COST[x], W)
    return dict(scenario_id=name, n=int(x.sum()), wards=int((by_ward > 0).sum()), cost_ty=spent / 1e3, gen_gwh=G[x].sum() / 1e6,
                max_ward_pct=100 * by_ward.max() / spent, public_pct=100 * COST[x & PUB].sum() / spent,
                danang_pct=100 * COST[x & DN].sum() / spent, status=status, mip_gap=gap)


def run_sens(name, b):
    g, c = scenario(name)
    x, status, gap = solve(g, c, b * 1e3)
    return dict(scenario_id=name, budget_ty=b, n=int(x.sum()), n_wb=int((x & WB).sum()), n_osm_hcmc=int((x & ~WB & ~DN).sum()),
                n_osm_danang=int((x & DN).sum()), cost_ty=c[x].sum() / 1e3, gen_gwh=g[x].sum() / 1e6, status=status, mip_gap=gap), x


def run_pool(pool, b):
    keep = np.flatnonzero({"P1_WB_HCMC": WB, "P2_OSM_HCMC_Danang": ~WB, "P3_Combined_WB_OSM": np.ones(N, bool)}[pool])
    x, status, gap = solve(G[keep], COST[keep], b * 1e3)
    s = keep[x]
    return dict(scope=pool, budget_ty=b, n=len(s), median_area_m2=np.median(AREA[s]), gen_gwh=G[s].sum() / 1e6,
                wards=len(set(WARD[s])), hcmc_pct=100 * COST[s][~DN[s]].sum() / COST[s].sum(), status=status, mip_gap=gap)


BUDGETS = (100, 500, 1500)
par = Parallel(4)
spatial = pd.DataFrame(par(delayed(run_spatial)(s) for s in SPATIAL))
spatial["delta_gen_pct"] = pct(spatial.gen_gwh, spatial.gen_gwh[0])
out = par(delayed(run_sens)(s, b) for b in BUDGETS for s in SENS)
sens, picks = pd.DataFrame([o[0] for o in out]), {(o[0]["scenario_id"], o[0]["budget_ty"]): o[1] for o in out}
sens["jaccard_vs_base_pct"] = [100 * (x & (y := picks["capex_base", b])).sum() / (x | y).sum() for (_, b), x in picks.items()]
pools = pd.DataFrame(par(delayed(run_pool)(p, b) for b in BUDGETS for p in ("P1_WB_HCMC", "P2_OSM_HCMC_Danang", "P3_Combined_WB_OSM")))

# Đối chiếu sản lượng với bảng của Phương. Nhiều danh mục gần tương đương nên số mái có thể lệch.
ref = pd.read_csv(REF / "spatial_diversification_results.csv", encoding="utf-8-sig")
spatial = spatial.merge(ref[["scenario_id", "selected_count", "generation_kwh_year_formula_sum"]], on="scenario_id", validate="1:1")
ref = pd.read_csv(REF / "generation_sensitivity_v2.csv", encoding="utf-8-sig")
ref["budget_ty"] = ref.budget_vnd // 10**9
sens = sens.merge(ref[["scenario_id", "budget_ty", "selected_count", "generation_kwh_year_sum"]], on=["scenario_id", "budget_ty"], validate="1:1")
ref = pd.read_csv(REF / "source_scenario_comparison.csv", encoding="utf-8-sig").query("method == 'Knapsack_MILP'")
ref = ref.assign(budget_ty=ref.budget_vnd // 10**9, selected_count=ref.candidate_count)
pools = pools.merge(ref[["scope", "budget_ty", "selected_count", "generation_kwh_year_formula_sum"]], on=["scope", "budget_ty"], validate="1:1")

worst = 0
for t, f in ((spatial, "allocation_constraints"), (sens, "sensitivity_scenarios"), (pools, "source_pools")):
    t.columns = ["ref_n" if c == "selected_count" else "ref_gen_gwh" if c.startswith("generation_kwh") else c for c in t]
    t["ref_gen_gwh"] /= 1e6
    t["diff_vs_ref_pct"] = pct(t.gen_gwh, t.ref_gen_gwh)
    t.to_csv(RESULTS / f"{f}.csv", index=False)
    print(t.round(5).to_string(), "\n")
    worst = max(worst, t.diff_vs_ref_pct.abs().max())
print(f"Lệch sản lượng lớn nhất so với bảng của Phương: {worst:.6f}%")
assert (len(spatial), len(sens), len(pools)) == (16, 36, 9) and worst < 2e-4
