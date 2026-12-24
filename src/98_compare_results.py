"""So hai thư mục kết quả, mặc định là results/ trong kho với một lần chạy lại.

python src/98_compare_results.py <thư mục chạy lại> [thư mục gốc]

Bảng tất định phải khớp tới 1e-6 (tương đối). Bảng có MILP dừng theo thời gian (E2, E5, E6) hoặc chọn
trong các danh mục gần tương đương chỉ được so với ngưỡng rộng hơn, ghi rõ ở cột "nguong".
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from common import ROOT

new, old = Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "results"
# Ngưỡng tuyệt đối theo cột: điểm phần trăm, trừ n_optimal là số lần giải
TIMED = {"e2_decision_regret.csv": dict(regret_pct_mean=.03, regret_pct_std=.03, regret_greedy_pct_mean=1e-6, regret_greedy_pct_std=1e-6,
                                        jaccard_pct_mean=1, jaccard_pct_std=1, n_optimal=5),
         "e5_robust.csv": dict(gen_gwh=.02, worst_gwh=.02, price_of_robustness_pct=.03, worst_gain_pct=.03, jaccard_vs_base_pct=2),
         "e6_pvout_noise.csv": dict(jaccard_pct_mean=1, gen_loss_pct_mean=.02, cost_overlap_pct_mean=1)}
SKIP = {"e2_decision_regret_runs.csv", "e2_solver_diagnostics.csv", "e6_pvout_noise_runs.csv", "e6_selection_frequency.csv"}

bad, rows = 0, []
for f in sorted(old.glob("*.csv")) + sorted(old.glob("*.parquet")):
    if f.name in SKIP:
        rows.append((f.name, "từng lần giải, xem bảng tổng hợp", "", "BỎ QUA"))
        continue
    if not (new / f.name).exists():
        rows.append((f.name, "không có trong lần chạy lại", "", "CHƯA CHẠY"))
        continue
    a, b = [pd.read_parquet(p) if p.suffix == ".parquet" else pd.read_csv(p) for p in (f, new / f.name)]
    limits = TIMED.get(f.name)
    if a.shape[0] != b.shape[0] or not set(a) <= set(b):
        rows.append((f.name, f"khác kích thước {a.shape} và {b.shape}", "", "KHÁC"))
        bad += 1
        continue
    worst, col, ok = 0, "", True
    for c in limits or a.columns:
        if pd.api.types.is_numeric_dtype(a[c]) and not pd.api.types.is_bool_dtype(a[c]):
            x, z = a[c].to_numpy(float), b[c].to_numpy(float)
            same = (x == z) | (np.isnan(x) & np.isnan(z))
            with np.errstate(invalid="ignore"):
                e = np.where(same, 0, np.abs(x - z))
            e = e.max() if limits else (e / np.maximum(np.where(np.isfinite(x), np.abs(x), 1), 1e-3)).max()
            ok &= bool(e <= (limits[c] if limits else 1e-6))
        else:
            e = float((a[c].astype("string").fillna("") != b[c].astype("string").fillna("")).mean())
            ok &= e == 0
        if e > worst:
            worst, col = e, c
    bad += not ok
    rows.append((f.name, f"{worst:.1e} {col}".strip(), "theo cột" if limits else "1e-6 tương đối", "KHỚP" if ok else "KHÁC"))
print(pd.DataFrame(rows, columns=["tep", "lech_lon_nhat", "nguong", "ket_qua"]).to_string(index=False))
raise SystemExit(bool(bad))
