"""SHAP, K-means và bài phân loại kiểu mái (nhãn do người khảo sát gán, không phải công thức)."""
import warnings

import numpy as np
import pandas as pd
import shap
from lightgbm import LGBMRegressor
from sklearn.cluster import KMeans
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import adjusted_rand_score, average_precision_score, balanced_accuracy_score, roc_auc_score, silhouette_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from common import CORE, RESULTS, SEEDS, TARGET, load

warnings.filterwarnings("ignore")
df = load()

# SHAP trên thang log của nhãn
rows = []
for ex, cols in {"E2": CORE, "E2+PVOUT": CORE + ["pvout_daily"]}.items():
    m = LGBMRegressor(n_estimators=300, learning_rate=.05, random_state=0, n_jobs=4, verbose=-1)
    m.fit(df[cols], np.log(df[TARGET]))
    v = np.abs(shap.TreeExplainer(m).shap_values(df[cols])).mean(0)
    rows += [dict(experiment=ex, feature=c, mean_abs_shap=x, share_pct=100 * x / v.sum()) for c, x in zip(cols, v)]
pd.DataFrame(rows).sort_values(["experiment", "mean_abs_shap"], ascending=[True, False]).to_csv(RESULTS / "shap_importance.csv", index=False)

# K-means
C = ["log_roof_area_m2", "aspect_ratio", "rectangularity", "solidity", "pvout_daily", "building_coverage_250m_excl_self"]
X = df[C].copy()
X["aspect_ratio"] = np.log(X.aspect_ratio)
Z = StandardScaler().fit_transform(X)
rows, labels = [], {}
for k in range(2, 9):
    L = [KMeans(k, n_init=10, random_state=s).fit(Z) for s in SEEDS]
    labels[k] = L[0].labels_
    rows.append(dict(k=k, inertia=L[0].inertia_, silhouette=silhouette_score(Z, L[0].labels_),
                     min_ARI_vs_seed0=min(adjusted_rand_score(L[0].labels_, x.labels_) for x in L[1:]),
                     smallest_cluster=np.bincount(L[0].labels_).min()))
sel = pd.DataFrame(rows)
sel.to_csv(RESULTS / "kmeans_selection.csv", index=False)
k = int(sel.loc[sel.silhouette.idxmax(), "k"])
df["cluster"] = labels[k]
df[["building_id", "cluster"]].to_csv(RESULTS / "kmeans_labels.csv", index=False)
prof = df.groupby("cluster")[["roof_area_m2"] + C[1:]].median()
prof.insert(0, "n", df.cluster.value_counts())
prof["pct_wb"] = 100 * (df.source == "survey_wb").groupby(df.cluster).mean()
prof["pct_hcmc"] = 100 * df.province.str.contains("Hồ Chí Minh").groupby(df.cluster).mean()
prof.reset_index().to_csv(RESULTS / "kmeans_profile.csv", index=False)

# Kiểu mái: mái phẳng / khác, 485 mái khảo sát
w = df[df.source == "survey_wb"].reset_index(drop=True)
t = w.roof_type.str.startswith("flat").astype(int)
rows = []
for s in SEEDS:
    models = {"Dummy": DummyClassifier(strategy="prior"),
              "Logistic": make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=2000)),
              "RandomForest": RandomForestClassifier(400, min_samples_leaf=3, class_weight="balanced", random_state=s, n_jobs=4)}
    for fs, cols in {"chi_dien_tich": ["roof_area_m2"], "hinh_hoc": CORE}.items():
        for n, m in models.items():
            p = np.zeros(len(w))
            for tr, te in StratifiedGroupKFold(5, shuffle=True, random_state=s).split(w, t, w.cv_group_v2_1):
                p[te] = m.fit(w.loc[tr, cols], t[tr]).predict_proba(w.loc[te, cols])[:, 1]
            rows.append(dict(features=fs, model=n, seed=s, AUC=roc_auc_score(t, p), PR_AUC=average_precision_score(t, p),
                             balanced_acc=balanced_accuracy_score(t, p >= .5)))
r = pd.DataFrame(rows).groupby(["features", "model"])[["AUC", "PR_AUC", "balanced_acc"]].agg(["mean", "std"])
r.columns = ["_".join(c) for c in r.columns]
r.assign(n=len(w), n_flat=int(t.sum())).reset_index().to_csv(RESULTS / "roof_type_classification.csv", index=False)
print(sel.round(3).to_string(), prof.round(2).to_string(), r.round(3).to_string(), sep="\n")
