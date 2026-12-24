"""Hàm và hằng số dùng chung cho bộ data chốt."""
import os
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
# Đặt RESULTS_DIR để ghi kết quả ra nơi khác và không đè lên bảng đã dùng trong báo cáo
RESULTS = Path(os.environ.get("RESULTS_DIR", ROOT / "results")).resolve()
RESULTS.mkdir(parents=True, exist_ok=True)
SEEDS, K = [0, 1, 2, 3, 4], 5

TARGET = "potential_generation_kwh_year_formula"
CORE = ["roof_area_m2", "perimeter_m", "compactness", "log_roof_area_m2", "mrr_length_m",
        "mrr_width_m", "aspect_ratio", "rectangularity", "solidity", "num_vertices",
        "footprint_orientation_sin2", "footprint_orientation_cos2"]
EXPERIMENTS = {"E1": ["roof_area_m2"], "E2": CORE, "E4": ["roof_area_m2", "pvout_daily"]}


def load():
    return pd.read_parquet(DATA / "buildings_model_ready.parquet")


def block_folds(groups, seed, k=K):
    """Chia nhóm cân bằng, giống notebook benchmark_v21 của Hào."""
    rng = np.random.default_rng(seed)
    sizes = groups.value_counts()
    order = sorted(rng.permutation(sizes.index.values), key=lambda g: -sizes[g])
    filled, assign = np.zeros(k), {}
    for g in order:
        f = int(np.argmin(filled))
        assign[g] = f
        filled[f] += sizes[g]
    return groups.map(assign).to_numpy()


def random_folds(n, seed, k=K):
    return np.random.default_rng(seed).permutation(np.arange(n) % k)


def milp_status(r):
    """Tên trạng thái của scipy.optimize.milp. Hết giờ không phải là vô nghiệm, và nghiệm khả thi chưa chắc tối ưu."""
    if r.status == 1:
        return "TIME_LIMIT" if r.x is not None else "TIME_LIMIT_NO_SOLUTION"
    return {0: "OPTIMAL", 2: "INFEASIBLE", 3: "UNBOUNDED"}.get(r.status, "SOLVER_ERROR")


def milp_selection(r, n=None):
    """Mái được chọn (bool). Báo lỗi nếu solver không trả về nghiệm nào."""
    if r.x is None:
        raise RuntimeError(f"MILP không có nghiệm: {milp_status(r)} ({r.message})")
    return r.x[:n] > .5
