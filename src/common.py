"""Hàm và hằng số dùng chung cho bộ data chốt."""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA, RESULTS = ROOT / "data", ROOT / "results"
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
