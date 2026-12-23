"""RQ2 trên v2.1: chia ngẫu nhiên, chia khối và chuyển giao; 5 mô hình x 3 tập biến x 5 seed."""
import warnings

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from lightgbm import LGBMRegressor
from sklearn.compose import TransformedTargetRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBRegressor

from common import DATA, EXPERIMENTS, K, RESULTS, SEEDS, TARGET, load

warnings.filterwarnings("ignore")
df = load()
folds = pd.read_csv(DATA / "folds.csv")
y = df[TARGET].to_numpy()


def design(cols, log):
    X = df[cols].astype(float).copy()
    if log:
        for c in cols:
            if not c.startswith("log_") and X[c].min() > 0:
                X[c] = np.log(X[c])
    return X


def make(name, seed):
    if name == "LR_log":
        return LinearRegression()
    if name == "RandomForest":
        return RandomForestRegressor(300, min_samples_leaf=2, random_state=seed, n_jobs=1)
    if name == "LightGBM":
        return LGBMRegressor(n_estimators=300, learning_rate=0.05, num_leaves=31, subsample=0.8, subsample_freq=1,
                             colsample_bytree=0.8, random_state=seed, n_jobs=1, verbose=-1)
    if name == "XGBoost":
        return XGBRegressor(n_estimators=300, learning_rate=0.05, max_depth=6, subsample=0.8,
                            colsample_bytree=0.8, random_state=seed, n_jobs=1)
    net = MLPRegressor(hidden_layer_sizes=(64, 32), alpha=1e-3, early_stopping=True, max_iter=500, random_state=seed)
    return TransformedTargetRegressor(make_pipeline(StandardScaler(), net), transformer=StandardScaler())


def run(split, seed, fold, exp, name, tr, te):
    X = design(EXPERIMENTS[exp], name in ("LR_log", "MLP"))
    p = np.exp(make(name, seed).fit(X[tr], np.log(y[tr])).predict(X[te]))
    t = y[te]
    row = dict(split=split, experiment=exp, model=name, seed=seed, fold=fold, n_train=tr.sum(), n_test=te.sum(),
               MAE=mean_absolute_error(t, p), RMSE=mean_squared_error(t, p) ** .5, R2=r2_score(t, p),
               MAPE_pct=100 * np.mean(np.abs(p / t - 1)))
    return row, pd.DataFrame(dict(building_id=df.building_id[te], split=split, experiment=exp, model=name,
                                  seed=seed, fold=fold, y_formula=t, y_pred=p))


jobs = []
for s in SEEDS:
    for sp in ("random", "block"):
        f = folds[f"{sp}_seed{s}"].to_numpy()
        jobs += [(sp, s, i, f != i, f == i) for i in range(K)]
    for a, b in [("osm_hcmc", "osm_danang"), ("osm_danang", "osm_hcmc")]:
        jobs.append((f"{a}->{b}", s, 0, (df.source == a).to_numpy(), (df.source == b).to_numpy()))
out = Parallel(n_jobs=4)(delayed(run)(sp, s, i, e, m, tr, te) for sp, s, i, tr, te in jobs for e in EXPERIMENTS
                         for m in ["LR_log", "RandomForest", "LightGBM", "XGBoost", "MLP"])
raw = pd.DataFrame([o[0] for o in out])
raw.to_csv(RESULTS / "ml_folds.csv", index=False)
key, met = ["split", "experiment", "model"], ["R2", "MAPE_pct", "MAE", "RMSE"]
a = raw.groupby(key + ["seed"])[met].mean().groupby(key).agg(["mean", "std"])
a.columns = ["_".join(c) for c in a.columns]
a.reset_index().to_csv(RESULTS / "ml_benchmark.csv", index=False)
r = a.R2_mean.unstack("split")
(r["random"] - r["block"]).rename("R2_random_minus_block").reset_index().to_csv(RESULTS / "ml_random_vs_block.csv", index=False)

pred = pd.concat(o[1] for o in out)
pred = pred[pred.split == "block"]
pred.to_parquet(RESULTS / "oof_predictions_block.parquet", index=False)

# Sai số theo nhóm
e = pred.merge(df[["building_id", "source", "province", "size_tier"]], on="building_id")
e["APE_pct"] = 100 * (e.y_pred / e.y_formula - 1).abs()
e["bias_pct"] = 100 * (e.y_pred / e.y_formula - 1)
parts = []
for g in ["source", "province", "size_tier"]:
    q = e.groupby(["experiment", "model", g]).agg(n=("building_id", "nunique"), MAPE_pct=("APE_pct", "mean"),
                                                  bias_pct=("bias_pct", "mean")).reset_index()
    parts.append(q.rename(columns={g: "group"}).assign(group_by=g))
pd.concat(parts).to_csv(RESULTS / "ml_residual_analysis.csv", index=False)

# Khoảng dự đoán 90% kiểu cross-conformal: ngưỡng cho fold i lấy từ các fold còn lại
rows = []
for (ex, m, s), g in pred.groupby(["experiment", "model", "seed"]):
    res = np.abs(np.log(g.y_pred / g.y_formula)).to_numpy()
    f = g.fold.to_numpy()
    q = np.array([np.quantile(res[f != i], .9) for i in range(K)])
    rows.append(dict(experiment=ex, model=m, seed=s, coverage_pct=100 * np.mean(res <= q[f]),
                     half_width_pct=100 * (np.exp(q.mean()) - 1)))
pd.DataFrame(rows).groupby(["experiment", "model"])[["coverage_pct", "half_width_pct"]].mean().reset_index().to_csv(
    RESULTS / "ml_interval90.csv", index=False)
print(r.round(4).to_string())
