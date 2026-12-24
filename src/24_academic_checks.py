"""Bốn phép đối chứng cho phần thảo luận: không thêm mô hình, không sửa bảng kết quả đã có.

1. transfer_same_testset.csv: chuyển giao so với kiểm định trong cùng thành phố, trên cùng tập kiểm tra OSM.
2. transfer_error_concentration.csv: sai số bình phương khi chuyển giao dồn vào bao nhiêu mái.
3. decision_random_baseline.csv: mức mất khi chọn mái ngẫu nhiên, để có thang đọc regret.
   specific_yield_skill.csv: dự đoán có xếp đúng sản lượng trên mỗi kWp hay không.
4. capital_overlap.csv: danh mục trùng bao nhiêu theo vốn, bên cạnh Jaccard đếm theo số mái.

python src/24_academic_checks.py
"""
import warnings

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from lightgbm import LGBMRegressor
from scipy.optimize import Bounds, LinearConstraint, milp
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import r2_score
from xgboost import XGBRegressor

from common import EXPERIMENTS, K, RESULTS, ROOT, SEEDS, TARGET, block_folds, load, milp_selection, milp_status

warnings.filterwarnings("ignore")
df = load()
y = df[TARGET].to_numpy()
CAP, AREA = df.potential_capacity_kwp_formula.to_numpy(), df.roof_area_m2.to_numpy()
SRC, IDS = df.source.to_numpy(), df.building_id.to_numpy()
WB, DN = SRC == "survey_wb", SRC == "osm_danang"
COST = np.rint(CAP * 12.5e6) / 1e6  # triệu VND
CITY = {"osm_hcmc": SRC == "osm_hcmc", "osm_danang": DN}


def make(name, seed):  # cùng siêu tham số với src/10_ml_benchmark.py
    if name == "LR_log":
        return LinearRegression()
    if name == "RandomForest":
        return RandomForestRegressor(300, min_samples_leaf=2, random_state=seed, n_jobs=1)
    if name == "LightGBM":
        return LGBMRegressor(n_estimators=300, learning_rate=0.05, num_leaves=31, subsample=0.8, subsample_freq=1,
                             colsample_bytree=0.8, random_state=seed, n_jobs=1, verbose=-1)
    return XGBRegressor(n_estimators=300, learning_rate=0.05, max_depth=6, subsample=0.8, colsample_bytree=0.8,
                        random_state=seed, n_jobs=1)


def fit_predict(exp, name, seed, tr, te):
    X = df[EXPERIMENTS[exp]].astype(float).copy()
    if name == "LR_log":
        for c in X:
            if not c.startswith("log_") and X[c].min() > 0:
                X[c] = np.log(X[c])
    return np.exp(make(name, seed).fit(X.iloc[tr], np.log(y[tr])).predict(X.iloc[te]))


def same_testset(exp, name, seed, target):
    """Cùng tập kiểm tra là toàn bộ footprint OSM của một thành phố, chỉ đổi nơi huấn luyện."""
    te = np.flatnonzero(CITY[target])
    other = np.flatnonzero(CITY["osm_hcmc" if target == "osm_danang" else "osm_danang"])
    fold = block_folds(df.cv_group_v2_1.iloc[te].reset_index(drop=True), seed)
    inside = np.zeros(len(te))
    for i in range(K):
        inside[fold == i] = fit_predict(exp, name, seed, te[fold != i], te[fold == i])
    t, rows, conc = y[te], [], []
    for setting, p in (("cung_thanh_pho", inside), ("chuyen_giao", fit_predict(exp, name, seed, other, te))):
        rows.append(dict(test_set=target, experiment=exp, model=name, setting=setting, seed=seed, R2=r2_score(t, p),
                         MAPE_pct=100 * np.mean(np.abs(p / t - 1)), bias_pct=100 * np.mean(p / t - 1)))
        if setting == "chuyen_giao":
            sse, big = np.sort((t - p) ** 2)[::-1], np.argsort(-AREA[te])
            conc.append(dict(test_set=target, experiment=exp, model=name, seed=seed, **{f"top{k}_sse_pct": 100 * sse[:k].sum() / sse.sum()
                        for k in (1, 5, 10)}, **{f"R2_drop{k}_largest": r2_score(t[big[k:]], p[big[k:]]) for k in (1, 5, 10)}))
    return rows, conc


def mean_std(d, key):
    a = d.drop(columns="seed").groupby(key).agg(["mean", "std"])
    a.columns = ["_".join(c) for c in a.columns]
    return a.reset_index()


out = Parallel(4)(delayed(same_testset)(e, m, s, t) for t in CITY for e in EXPERIMENTS
                  for m in ("LR_log", "RandomForest", "LightGBM", "XGBoost") for s in SEEDS)
same = mean_std(pd.DataFrame([r for o in out for r in o[0]]), ["test_set", "experiment", "model", "setting"])
same.to_csv(RESULTS / "transfer_same_testset.csv", index=False)
conc = mean_std(pd.DataFrame([r for o in out for r in o[1]]), ["test_set", "experiment", "model"])
conc.to_csv(RESULTS / "transfer_error_concentration.csv", index=False)


def knap(value, cost, budget):
    r = milp(-value / 1e6, integrality=np.ones(len(value)), bounds=Bounds(0, 1),
             constraints=LinearConstraint(cost[None, :], -np.inf, budget), options=dict(mip_rel_gap=0.0, time_limit=60))
    return milp_selection(r), milp_status(r)


def greedy(score, budget):
    x, left = np.zeros(len(score), bool), budget
    for i in np.lexsort((IDS, -score)):
        if COST[i] <= left:
            x[i], left = True, left - COST[i]
    return x


tier = CAP * np.select([CAP < 50, CAP <= 500], [14.0, 12.5], 11.0)
CASES = {"co_so": (y, COST), "osm_giam_20": (np.where(WB, y, .8 * y), COST), "don_gia_theo_quy_mo": (y, tier)}
runs = Parallel(4)(delayed(knap)(*CASES[c], b * 1e3) for b in (100, 500, 1500) for c in CASES)
sol = dict(zip([(b, c) for b in (100, 500, 1500) for c in CASES], runs))
rows = []
for (b, c), (x, status) in sol.items():
    base = sol[b, "co_so"][0]
    both = x & base
    rows.append(dict(budget_ty=b, scenario=c, status=status, n=int(x.sum()), n_common=int(both.sum()),
                     jaccard_count_pct=100 * both.sum() / (x | base).sum(), jaccard_kwp_pct=100 * CAP[both].sum() / CAP[x | base].sum(),
                     base_capital_kept_pct=100 * COST[both].sum() / COST[base].sum()))
overlap = pd.DataFrame(rows)
overlap.to_csv(RESULTS / "capital_overlap.csv", index=False)

# Mức mất khi không dùng thông tin nào: xếp mái ngẫu nhiên rồi lấp ngân sách 500 tỷ
opt, rng, N_DRAW = y[sol[500, "co_so"][0]].sum(), np.random.default_rng(0), 1000


def loss(score):
    return 100 * (1 - y[greedy(score, 500e3)].sum() / opt)


rand = {"ngau_nhien_toan_bo": [loss(rng.random(len(y))) for _ in range(N_DRAW)],
        "ngau_nhien_chi_tphcm": [loss(np.where(DN, -1, rng.random(len(y)))) for _ in range(N_DRAW)],
        "xep_theo_dien_tich": [loss(AREA)], "pvout_thap_nhat_truoc": [loss(-df.pvout_daily.to_numpy())]}
base = pd.DataFrame([dict(rule=k, n_draw=len(v), regret_pct_mean=np.mean(v), regret_pct_std=np.std(v, ddof=1) if len(v) > 1 else np.nan,
                          p05=np.quantile(v, .05), p95=np.quantile(v, .95)) for k, v in rand.items()])
base.to_csv(RESULTS / "decision_random_baseline.csv", index=False)

pred = pd.read_parquet(ROOT / "results/oof_predictions_block.parquet")
truth, rows = y / CAP, []
for (e, m, s), g in pred.groupby(["experiment", "model", "seed"]):
    p = g.set_index("building_id").y_pred.loc[IDS].to_numpy() / CAP
    rows.append(dict(experiment=e, model=m, seed=s, R2_kwh_per_kwp=r2_score(truth, p),
                     spearman=pd.Series(p).corr(pd.Series(truth), method="spearman"),
                     spearman_tphcm=pd.Series(p[~DN]).corr(pd.Series(truth[~DN]), method="spearman")))
skill = mean_std(pd.DataFrame(rows), ["experiment", "model"])
skill.to_csv(RESULTS / "specific_yield_skill.csv", index=False)
for t in (same, conc, base, skill, overlap):
    print(t.round(3).to_string(index=False), "\n")
