"""RQ3-RQ4 mở rộng: chất lượng quyết định, đơn giá theo quy mô, NPV, tối ưu bền vững, nhiễu PVOUT.

python src/20_extended_optimization.py [E2 E3 E4 E5 E6]
"""
import sys

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from scipy import sparse
from scipy.optimize import Bounds, LinearConstraint, milp

from common import DATA, RESULTS, SEEDS, TARGET, load, milp_selection, milp_status

df = load()
G = df[TARGET].to_numpy()
CAP = df.potential_capacity_kwp_formula.to_numpy()
WB = (df.source == "survey_wb").to_numpy()
UNIT, B500 = 12.5, 500_000.0  # triệu VND/kWp, triệu VND
COST = CAP * UNIT
IDS = df.building_id.to_numpy()


def knap(value, cost, budget, gap=0.0, limit=60):
    r = milp(-value / 1e6, integrality=np.ones(len(value)), bounds=Bounds(0, 1),
             constraints=LinearConstraint(cost[None, :], -np.inf, budget), options=dict(mip_rel_gap=gap, time_limit=limit))
    return milp_selection(r), milp_status(r), r.mip_gap


def greedy(value, cost, budget):
    x, left = np.zeros(len(value), bool), budget
    for i in np.lexsort((IDS, -value / cost)):
        if cost[i] <= left + 1e-9:
            x[i], left = True, left - cost[i]
    return x


def jac(a, b):
    return 100 * (a & b).sum() / (a | b).sum()


def info(x, cost=COST):
    return dict(n=int(x.sum()), n_wb=int((x & WB).sum()), cost_ty=cost[x].sum() / 1e3, gen_gwh=G[x].sum() / 1e6,
                wb_cost_pct=100 * cost[x & WB].sum() / cost[x].sum(),
                danang_cost_pct=100 * cost[x & df.province.eq("Đà Nẵng").to_numpy()].sum() / cost[x].sum())


todo = sys.argv[1:] or ["E2", "E3", "E4", "E5", "E6"]
base, st, _ = knap(G, COST, B500)
pd.DataFrame([dict(status=st, **info(base))]).to_csv(RESULTS / "base_500ty.csv", index=False)
print("Cơ sở:", st, info(base), "| Jaccard với tham lam:", round(jac(base, greedy(G, COST, B500)), 1))

if "E2" in todo:  # regret khi thay sản lượng công thức bằng dự đoán ngoài fold
    pred = pd.read_parquet(RESULTS / "oof_predictions_block.parquet")
    pick = [("E1", "LR_log"), ("E2", "LR_log"), ("E2", "LightGBM"), ("E2", "MLP"), ("E4", "LR_log")]
    best = {}
    for b in (100e3, 500e3, 1500e3):
        best[b], ref_status, _ = knap(G, COST, b)
        assert ref_status == "OPTIMAL", f"Mốc so sánh ở {b / 1e3:.0f} tỷ chưa tối ưu: {ref_status}"

    def one(ex, m, s, b):
        q = pred[(pred.experiment == ex) & (pred.model == m) & (pred.seed == s)].set_index("building_id").y_pred
        v = q.loc[IDS].to_numpy()
        x, status, mip_gap = knap(v, COST, b, gap=1e-6, limit=20)
        g = greedy(v, COST, b)
        opt = G[best[b]].sum()
        return dict(experiment=ex, model=m, seed=s, budget_ty=b / 1e3, status=status, regret_pct=100 * (1 - G[x].sum() / opt),
                    regret_greedy_pct=100 * (1 - G[g].sum() / opt), jaccard_pct=jac(x, best[b]), n=int(x.sum()), mip_gap=mip_gap)
    r = pd.DataFrame(Parallel(4)(delayed(one)(*p, s, b) for p in pick for s in SEEDS for b in best))
    r.drop(columns="mip_gap").to_csv(RESULTS / "e2_decision_regret_runs.csv", index=False)
    # Lần giải nào dừng ở 20 giây tuỳ tốc độ máy, nên ghi riêng để đọc cùng bảng regret
    r[["experiment", "model", "seed", "budget_ty", "status", "mip_gap"]].to_csv(RESULTS / "e2_solver_diagnostics.csv", index=False)
    a = r.groupby(["experiment", "model", "budget_ty"])[["regret_pct", "regret_greedy_pct", "jaccard_pct"]].agg(["mean", "std"])
    a.columns = ["_".join(c) for c in a.columns]
    a["n_optimal"] = r.status.eq("OPTIMAL").groupby([r.experiment, r.model, r.budget_ty]).sum()
    a.reset_index().to_csv(RESULTS / "e2_decision_regret.csv", index=False)
    print(a.round(3).to_string())

if "E3" in todo:  # đơn giá theo quy mô
    unit = np.select([CAP < 50, CAP <= 500], [14.0, 12.5], 11.0)
    c = CAP * unit
    rows = []
    for b in (100e3, 500e3, 1500e3):
        b0 = knap(G, COST, b)[0]
        x, status, _ = knap(G, c, b)
        g = greedy(G, c, b)
        area = greedy(df.roof_area_m2.to_numpy() * c, c, b)
        rows.append(dict(budget_ty=b / 1e3, status=status, **info(x, c), base_wb_cost_pct=info(b0)["wb_cost_pct"],
                         jaccard_vs_base_pct=jac(x, b0), milp_vs_greedy_pct=100 * (G[x].sum() / G[g].sum() - 1),
                         milp_vs_area_pct=100 * (G[x].sum() / G[area].sum() - 1)))
    r = pd.DataFrame(rows)
    r.to_csv(RESULTS / "e3_tiered_capex.csv", index=False)
    print(r.round(3).to_string())

if "E4" in todo:  # NPV 25 năm
    T = pd.read_csv(DATA / "electricity_tariffs.csv").set_index("customer_group")
    P = pd.read_csv(DATA / "assumptions.csv").set_index("parameter")["base"].astype(float)
    grp = df.building_type.map({"industrial": "san_xuat", "commercial_services": "kinh_doanh",
                                "transport_infrastructure": "kinh_doanh", "sports_recreation": "kinh_doanh",
                                "education_healthcare": "y_te_giao_duc", "public_administrative": "hanh_chinh",
                                "cultural_public": "hanh_chinh", "residential": "sinh_hoat"}).fillna("chua_ro")
    big = CAP >= P["medium_voltage_threshold_kwp"]
    tariff = np.where(big, T.medium_voltage.loc[grp], T.low_voltage.loc[grp]).astype(float)
    yrs = np.arange(1, 26)
    decay, disc = (1 - P["degradation"]) ** (yrs - 1), (1 + P["discount_rate"]) ** -yrs
    rows, blist = [], []
    for label, tar in [("gia_chung", np.full(len(df), P["average_retail_tariff"])), ("gia_theo_nhom", tariff)]:
        for su in (.5, .65, .8):
            price = su * tar + (1 - su) * P["surplus_price"]
            rev = G * price / 1e6
            opex = P["om_share"] * COST
            npv = rev * (decay * disc).sum() - opex * disc.sum() - COST
            cum = np.cumsum(rev[:, None] * decay - opex[:, None], 1) - COST[:, None]
            pb = np.where((cum > 0).any(1), (cum > 0).argmax(1) + 1, np.inf)
            x, status, _ = knap(npv, COST, B500, gap=1e-7)
            pub = df.is_public_facility.to_numpy()
            rows.append(dict(tariff=label, self_use=su, status=status, **info(x), npv_ty=npv[x].sum() / 1e3,
                             jaccard_vs_base_pct=jac(x, base), gen_loss_pct=100 * (1 - G[x].sum() / G[base].sum()),
                             public_cost_pct=100 * COST[x & pub].sum() / COST[x].sum(), pct_npv_positive=100 * (npv > 0).mean(),
                             payback_public_median=np.median(pb[pub]), payback_all_median=np.median(pb),
                             payback_portfolio_median=np.median(pb[x])))
            if su == .65:
                blist.append(pd.DataFrame({"building_id": IDS, "tariff": label, "customer_group": grp, "price_vnd_kwh": price.round(1),
                                           "capex_million": COST.round(2), "npv_million": npv.round(2), "payback_year": pb, "selected_500ty": x}))
    r = pd.DataFrame(rows)
    r.to_csv(RESULTS / "e4_npv.csv", index=False)
    pd.concat(blist).to_csv(RESULTS / "e4_npv_buildings.csv", index=False)
    print(r.round(2).to_string())

if "E5" in todo:  # Bertsimas-Sim: tối đa Gamma footprint OSM cùng hụt 20%
    osm = np.flatnonzero(~WB)
    n, m = len(G), len(osm)
    d = .2 * G[osm] / 1e6
    n_osm_base = int(base[osm].sum())

    def robust(pct):
        gam = round(pct * n_osm_base) if pct < 1 else n_osm_base
        c = np.concatenate([-G / 1e6, [gam], np.ones(m)])
        A = sparse.vstack([sparse.csr_matrix(np.concatenate([COST, np.zeros(m + 1)])),
                           sparse.hstack([sparse.csr_matrix((-d, (range(m), osm)), (m, n)), np.ones((m, 1)), sparse.eye(m)])]).tocsc()
        lo, hi = np.r_[-np.inf, np.zeros(m)], np.r_[B500, np.full(m, np.inf)]
        r = milp(c, integrality=np.r_[np.ones(n), np.zeros(m + 1)], bounds=Bounds(0, np.r_[np.ones(n), np.full(m + 1, np.inf)]),
                 constraints=LinearConstraint(A, lo, hi), options=dict(mip_rel_gap=1e-6, time_limit=100))
        x = milp_selection(r, n)

        def worst(z):
            return (G[z].sum() - np.sort(.2 * G[z & ~WB])[::-1][:gam].sum()) / 1e6
        return dict(gamma_pct=100 * pct, gamma=gam, status=milp_status(r), mip_gap=r.mip_gap, **info(x),
                    price_of_robustness_pct=100 * (1 - G[x].sum() / G[base].sum()), worst_gwh=worst(x), base_worst_gwh=worst(base),
                    worst_gain_pct=100 * (worst(x) / worst(base) - 1), jaccard_vs_base_pct=jac(x, base))
    r = pd.DataFrame(Parallel(4)(delayed(robust)(p) for p in (0, .05, .1, .25, 1)))
    r.to_csv(RESULTS / "e5_robust.csv", index=False)
    print(r.round(4).to_string())

if "E6" in todo:  # nhiễu PVOUT độc lập theo pixel
    pix, npx = pd.factorize(df.pvout_pixel_id)

    def draw(sd, i):
        f = np.random.default_rng([int(sd * 1000), i]).normal(1, sd, len(npx))[pix]
        x, status, _ = knap(G * f, COST, B500, gap=1e-5, limit=30)
        return sd, i, status, jac(x, base), 100 * (1 - G[x].sum() / G[base].sum()), 100 * COST[x & base].sum() / B500, x
    out = Parallel(4)(delayed(draw)(sd, i) for sd in (.01, .02, .04) for i in range(100))
    r = pd.DataFrame([o[:6] for o in out], columns=["sd", "draw", "status", "jaccard_pct", "gen_loss_pct", "cost_overlap_pct"])
    r.to_csv(RESULTS / "e6_pvout_noise_runs.csv", index=False)
    a = r.groupby("sd")[["jaccard_pct", "gen_loss_pct", "cost_overlap_pct"]].agg(["mean", "std", "min", "max"])
    a.columns = ["_".join(c) for c in a.columns]
    a["n_optimal"] = r.status.eq("OPTIMAL").groupby(r.sd).sum()
    a.reset_index().to_csv(RESULTS / "e6_pvout_noise.csv", index=False)
    freq = pd.DataFrame({"building_id": IDS, "selected_base": base})
    for sd in (.01, .02, .04):
        freq[f"freq_sd{int(sd * 100)}pct"] = np.mean([o[6] for o in out if o[0] == sd], axis=0)
    freq[(freq.iloc[:, 1:] > 0).any(axis=1)].to_csv(RESULTS / "e6_selection_frequency.csv", index=False)
    print(a.round(3).T.to_string())
