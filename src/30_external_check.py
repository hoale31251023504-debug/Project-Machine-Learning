"""Đối chiếu PVOUT (thừa số của nhãn) với số công khai. Không dùng để huấn luyện.

python src/30_external_check.py <thư mục GeoTIFF Global Solar Atlas>
"""
import sys
from pathlib import Path

import pandas as pd
import rasterio

from common import DATA, RESULTS

root = Path(sys.argv[1])


def at(f, lon, lat):
    with rasterio.open(root / f) as r:
        return float(next(r.sample([(lon, lat)]))[0])


e = pd.read_csv(DATA / "external_measured.csv")
d = e[e.site == "Đại Nam"].copy()
d["pvout_gsa"] = [at(f"monthly/PVOUT_{m:02d}.tif", d.lon.iloc[0], d.lat.iloc[0]) for m in d.month.astype(int)]
d["formula_mwh"] = d.kwp * d.pvout_gsa * d.days / 1e3
if d.formula_mwh.iloc[0] > 1000:  # raster tháng lưu tổng tháng thay vì trung bình ngày
    d["formula_mwh"] /= d.days
d["formula_vs_measured_pct"] = 100 * (d.formula_mwh / d.measured_mwh - 1)
d.to_csv(RESULTS / "external_check_dai_nam.csv", index=False)
print(d[["month", "measured_mwh", "formula_mwh", "formula_vs_measured_pct"]].round(2).to_string(index=False))
for n, q in [("6 tháng", d), ("bỏ tháng 9 (có bảo trì)", d[d.month != 9])]:
    print(n, round(100 * (q.formula_mwh.sum() / q.measured_mwh.sum() - 1), 2), "%")
