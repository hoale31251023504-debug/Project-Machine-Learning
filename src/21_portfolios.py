"""Danh sách mái được chọn: 7 ngân sách x 4 phương pháp, đơn giá 12,5 triệu/kWp. Đối chiếu với bảng của Phương.

python src/21_portfolios.py [budget_scenarios_4methods_full_v3.csv]
"""
import sys

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from scipy.optimize import Bounds, LinearConstraint, milp

from common import RESULTS, ROOT, TARGET, load, milp_selection, milp_status

df = load()
g, a = df[TARGET].to_numpy(), df.roof_area_m2.to_numpy()
c = np.rint(df.potential_capacity_kwp_formula.to_numpy() * 12_500_000)
ids = df.building_id.to_numpy()


def rank(score, b):
    x, left = np.zeros(len(g), bool), b
    for i in np.lexsort((ids, -score)):
        if c[i] <= left:
            x[i], left = True, left - c[i]
    return x


def solve(b):
    r = milp(-g / 1e6, integrality=np.ones(len(g)), bounds=Bounds(0, 1), options=dict(mip_rel_gap=0, time_limit=60),
             constraints=LinearConstraint(c[None, :] / 1e6, -np.inf, b / 1e6))
    return milp_selection(r), milp_status(r)


B = [50, 100, 250, 500, 1000, 1500, 2000]
K = Parallel(4)(delayed(solve)(b * 1e9) for b in B)
sel, rows = {"building_id": ids}, []
for b, (k, status) in zip(B, K):
    for m, x in dict(area=rank(a, b * 1e9), generation=rank(g, b * 1e9), benefit_cost=rank(g / c, b * 1e9), knapsack=k).items():
        sel[f"{m}_{b}ty"] = x.astype(int)
        rows.append(dict(budget_ty=b, method=m, n=int(x.sum()), cost_ty=c[x].sum() / 1e9, generation_gwh=g[x].sum() / 1e6,
                         status=status if m == "knapsack" else "GREEDY"))
pd.DataFrame(sel).to_csv(RESULTS / "portfolios_selected.csv", index=False)
r = pd.DataFrame(rows)
r["vs_area_pct"] = 100 * (r.generation_gwh / r.budget_ty.map(r[r.method == "area"].set_index("budget_ty").generation_gwh) - 1)
r.to_csv(RESULTS / "portfolios_summary.csv", index=False)

ref = sys.argv[1] if len(sys.argv) > 1 else ROOT / "results/doi_chieu/budget_scenarios_4methods_full_v3.csv"
p = pd.read_csv(ref, encoding="utf-8-sig")
p = p[p.cost_scenario == "base"]
name = {"Baseline_Area": "area", "Baseline_Generation": "generation", "Baseline_Benefit_Cost": "benefit_cost", "Knapsack_MILP": "knapsack"}
p = p.assign(m=p.method.map(name), b=(p.budget_vnd / 1e9).round().astype(int))
q = r.merge(p[["m", "b", "generation_kwh_year_formula_sum"]], left_on=["method", "budget_ty"], right_on=["m", "b"])
d = (q.generation_gwh * 1e6 - q.generation_kwh_year_formula_sum).abs()
print(r.round(3).to_string(), f"\nKhớp bảng của Phương: {len(q)} dòng, lệch lớn nhất {d.max():.2f} kWh")
assert len(q) == 28 and d.max() < 1
