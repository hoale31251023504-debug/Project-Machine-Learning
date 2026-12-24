"""Kiểm tra bộ data chốt."""
import numpy as np
import pandas as pd

from common import CORE, DATA, RESULTS, SEEDS, TARGET, load

d, f = load(), pd.read_csv(DATA / "folds.csv")
csv = pd.read_csv(DATA / "buildings_model_ready.csv", encoding="utf-8-sig")
p = pd.read_csv(RESULTS / "portfolios_selected.csv")
cost = d.set_index("building_id").potential_capacity_kwp_formula.loc[p.building_id].to_numpy() * 12.5e6


def same(a, b):
    """So một cột giữa CSV và parquet, kể cả ô trống."""
    if pd.api.types.is_numeric_dtype(b) and not pd.api.types.is_bool_dtype(b):
        return np.allclose(a.astype(float), b.astype(float), rtol=1e-9, atol=1e-9, equal_nan=True)
    return (a.astype("string").fillna("") == b.astype("string").fillna("")).all()


checks = {
    "4.980 dòng, building_id không trùng": len(d) == 4980 and d.building_id.is_unique,
    "485 / 2.260 / 2.235 theo nguồn": d.source.value_counts().to_dict() == {"survey_wb": 485, "osm_hcmc": 2260, "osm_danang": 2235},
    "Không thiếu ô ở biến mô hình": not d[CORE + ["pvout_daily", TARGET]].isna().any().any(),
    "Nhãn khớp công thức (< 0,12%)": (d[TARGET] / (.14 * d.roof_area_m2 * d.pvout_daily * 365) - 1).abs().max() < .0012,
    "CSV khớp parquet": list(csv.columns) == list(d.columns) and all(same(csv[c], d[c]) for c in d.columns),
    "Fold đúng thứ tự công trình": (f.building_id == d.building_id).all(),
    "Không nhóm khối nào nằm ở 2 fold": all(f[f"block_seed{s}"].groupby(d.cv_group_v2_1).nunique().max() == 1 for s in SEEDS),
    "Không pixel PVOUT nào nằm ở 2 fold khối": all(f[f"block_seed{s}"].groupby(d.pvout_pixel_id).nunique().max() == 1 for s in SEEDS),
    "Danh mục không vượt ngân sách": all((p[c] * cost).sum() <= int(c.split("_")[-1][:-2]) * 1e9 + 1e3 for c in p.columns[1:]),
}
for k, v in checks.items():
    print("ĐẠT " if v else "LỖI ", k)
raise SystemExit(not all(checks.values()))
