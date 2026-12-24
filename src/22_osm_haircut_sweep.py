"""Trừ hao sản lượng mái OSM bao nhiêu thì danh mục 500 tỷ đổi? Xếp theo lợi ích/chi phí và knapsack."""
import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from scipy.optimize import Bounds, LinearConstraint, milp

from common import RESULTS, TARGET, load, milp_selection, milp_status

df = load()
g, ids = df[TARGET].to_numpy(), df.building_id.to_numpy()
c, b = np.rint(df.potential_capacity_kwp_formula.to_numpy() * 12_500_000), 5e11
osm = (df.source != "survey_wb").to_numpy()


def run(h):
    v = g * np.where(osm, 1 - h, 1)
    x, left = np.zeros(len(g), bool), b
    for i in np.lexsort((ids, -v / c)):
        if c[i] <= left:
            x[i], left = True, left - c[i]
    r = milp(-v / 1e6, integrality=np.ones(len(g)), bounds=Bounds(0, 1), options=dict(mip_rel_gap=1e-7, time_limit=60),
             constraints=LinearConstraint(c[None, :] / 1e6, -np.inf, b / 1e6))
    return h, x, milp_selection(r), milp_status(r)


out = Parallel(4)(delayed(run)(h) for h in (0, .0025, .005, .01, .015, .02, .03, .05, .1, .2))
rows = []
for k, name in ((1, "benefit_cost"), (2, "knapsack")):
    x0 = out[0][k]
    for o in out:
        x = o[k]
        rows.append(dict(method=name, osm_haircut_pct=100 * o[0], n=int(x.sum()), n_wb=int((x & ~osm).sum()), kept=int((x & x0).sum()),
                         jaccard_pct=100 * (x & x0).sum() / (x | x0).sum(), formula_gen_loss_pct=100 * (1 - g[x].sum() / g[x0].sum()),
                         status="GREEDY" if k == 1 else o[3]))
r = pd.DataFrame(rows)
r.to_csv(RESULTS / "osm_haircut_sweep.csv", index=False)
print(r.round(3).to_string())
