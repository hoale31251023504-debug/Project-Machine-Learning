"""
ve_5_hinh_eda.py
----------------
Sinh 5 hình EDA cho data/buildings_v1.parquet (results/eda_plots/) và bảng số
tương ứng (results/eda_tables/) để mọi con số trên hình truy được về CSV.

1. eda_01_area_distribution.png   : Phân bố diện tích theo NGUỒN (WB vs OSM HCM vs OSM Đà Nẵng)
2. eda_02_solar_profile_seasonal.png: PVOUT 12 tháng theo thành phố (đỉnh/đáy tính từ dữ liệu)
3. eda_03_climate_within_city.png  : Biến khí hậu gần như hằng số TRONG thành phố, khác GIỮA hai thành phố
4. eda_04_spatial_density.png      : Vị trí công trình và khối 2 km, tô màu theo nguồn
5. eda_05_potential_by_building_type.png: Diện tích/sản lượng trung vị theo loại công trình, tách nguồn

Chỉ dùng tòa eligible_for_portfolio == True cho hình 1, 3, 5.
"""
import os
import tempfile
from pathlib import Path
import numpy as np
import pandas as pd

os.environ.setdefault("MPLCONFIGDIR", tempfile.gettempdir())
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

BASE_DIR = Path(__file__).resolve().parent
DATA_PARQUET = BASE_DIR / "data" / "buildings_v1.parquet"
OUT = BASE_DIR / "results" / "eda_plots"
TAB = BASE_DIR / "results" / "eda_tables"
OUT.mkdir(parents=True, exist_ok=True)
TAB.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({"font.family": "DejaVu Sans", "axes.spines.top": False,
                     "axes.spines.right": False, "axes.grid": True, "grid.alpha": 0.3})

SRC_LABEL = {"survey_wb": "Khảo sát WB (TP.HCM)", "osm_hcmc": "OSM TP.HCM", "osm_danang": "OSM Đà Nẵng"}
SRC_COLOR = {"survey_wb": "#b45309", "osm_hcmc": "#1d4ed8", "osm_danang": "#059669"}
CITY_COLOR = {"TP. Hồ Chí Minh": "#1d4ed8", "Đà Nẵng": "#059669"}
TYPE_VN = {
    "industrial": "Công nghiệp", "commercial_services": "Thương mại/dịch vụ", "residential": "Nhà ở",
    "education_healthcare": "Giáo dục & y tế", "public_administrative": "Hành chính/an ninh",
    "cultural_public": "Văn hóa/tôn giáo", "transport_infrastructure": "Giao thông",
    "sports_recreation": "Thể thao", "agricultural_open": "Đất nông nghiệp", "other": "Khác",
    "unknown": "Không rõ (OSM thiếu tag)",
}
GEN = "potential_generation_kwh_year_formula"


def save(fig, name):
    fig.tight_layout()
    fig.savefig(OUT / name, dpi=200)
    plt.close(fig)
    print(f"   -> results/eda_plots/{name}")


def main():
    df = pd.read_parquet(DATA_PARQUET)
    el = df[df["eligible_for_portfolio"]].copy()
    print(f"Đã nạp {len(df):,} tòa ({len(el):,} eligible).")

    # 1. Diện tích theo nguồn ---------------------------------------------------
    t1 = el.groupby("source")["roof_area_m2"].describe(percentiles=[.25, .5, .75]).reindex(SRC_LABEL)
    t1.to_csv(TAB / "eda_01_area_by_source.csv", encoding="utf-8-sig")
    fig, ax = plt.subplots(figsize=(10, 5.5))
    bins = np.logspace(np.log10(30), np.log10(50000), 45)
    for s in SRC_LABEL:
        a = el.loc[el["source"] == s, "roof_area_m2"]
        ax.hist(a, bins=bins, alpha=0.6, color=SRC_COLOR[s], edgecolor="white",
                label=f"{SRC_LABEL[s]} (n={len(a):,}; trung vị {a.median():,.0f} m²)")
    ax.set_xscale("log")
    ax.set_xlabel("Diện tích mặt bằng mái (m², thang log)")
    ax.set_ylabel("Số công trình")
    ax.set_title("Hình 1. Diện tích mái theo nguồn: mẫu WB là mái lớn, OSM chủ yếu nhà nhỏ")
    ax.legend()
    save(fig, "eda_01_area_distribution.png")

    # 2. PVOUT theo tháng ---------------------------------------------------------
    mcols = [f"pvout_m{i:02d}" for i in range(1, 13)]
    t2 = df.groupby("province")[mcols].mean().T
    t2.index = range(1, 13)
    t2.index.name = "month"
    t2.to_csv(TAB / "eda_02_pvout_monthly_by_city.csv", encoding="utf-8-sig")
    fig, ax = plt.subplots(figsize=(10, 5.5))
    for city, col in CITY_COLOR.items():
        y = t2[city]
        ax.plot(t2.index, y, marker="o", lw=2.2, color=col,
                label=f"{city}: cao nhất T{y.idxmax()} ({y.max():.2f}), thấp nhất T{y.idxmin()} ({y.min():.2f})")
    ax.set_xticks(range(1, 13))
    ax.set_xlabel("Tháng")
    ax.set_ylabel("PVOUT trung bình (kWh/kWp/ngày)")
    ax.set_title("Hình 2. Hồ sơ PVOUT theo tháng (Global Solar Atlas)")
    ax.legend()
    save(fig, "eda_02_solar_profile_seasonal.png")

    # 3. Khí hậu trong và giữa thành phố ------------------------------------------
    t3 = el.groupby("province")[["pvout_daily", "temp_c"]].agg(["mean", "std", "min", "max"])
    t3.columns = ["_".join(c) for c in t3.columns]
    t3["pvout_cv_pct"] = t3["pvout_daily_std"] / t3["pvout_daily_mean"] * 100
    t3.to_csv(TAB / "eda_03_climate_within_city.csv", encoding="utf-8-sig")
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    for city, col in CITY_COLOR.items():
        sub = el[el["province"] == city]
        axes[0].hist(sub["pvout_daily"], bins=40, alpha=0.6, color=col,
                     label=f"{city}: TB {sub['pvout_daily'].mean():.2f}, độ lệch chuẩn {sub['pvout_daily'].std():.3f}")
        axes[1].hist(sub["temp_c"], bins=40, alpha=0.6, color=col,
                     label=f"{city}: TB {sub['temp_c'].mean():.1f}°C, độ lệch chuẩn {sub['temp_c'].std():.2f}")
    lo = el["temp_c"].quantile(0.005)
    axes[1].set_xlim(lo - 0.3, el["temp_c"].max() + 0.3)
    n_cut = int((el["temp_c"] < lo).sum())
    axes[0].set_xlabel("PVOUT (kWh/kWp/ngày)")
    axes[1].set_xlabel(f"Nhiệt độ trung bình năm (°C) - ẩn {n_cut} tòa vùng núi < {lo:.1f}°C")
    for a in axes:
        a.set_ylabel("Số công trình")
        a.legend(fontsize=8.5)
    fig.suptitle("Hình 3. Bức xạ và nhiệt độ gần như không đổi trong một thành phố, khác rõ giữa hai thành phố")
    save(fig, "eda_03_climate_within_city.png")

    # 4. Phân bố không gian -------------------------------------------------------
    t4 = df.groupby(["province", "source"]).agg(n=("building_id", "size"),
                                                n_blocks=("spatial_block_id", "nunique"),
                                                n_wards=("ward_code", "nunique")).reset_index()
    t4.to_csv(TAB / "eda_04_spatial_coverage.csv", index=False, encoding="utf-8-sig")
    fig, axes = plt.subplots(1, 2, figsize=(14, 6.5))
    for ax, city in zip(axes, CITY_COLOR):
        sub = df[df["province"] == city]
        for s in SRC_LABEL:
            ss = sub[sub["source"] == s]
            if len(ss):
                ax.scatter(ss["centroid_lon"], ss["centroid_lat"], s=12 if s == "survey_wb" else 6,
                           alpha=0.6, color=SRC_COLOR[s], label=f"{SRC_LABEL[s]} ({len(ss):,})")
        ax.set_title(f"{city}: {len(sub):,} công trình, {sub['spatial_block_id'].nunique()} khối 2 km")
        ax.set_xlabel("Kinh độ (°E)")
        ax.set_ylabel("Vĩ độ (°N)")
        ax.set_aspect("equal", adjustable="datalim")
        ax.legend(fontsize=8.5, loc="best")
    fig.suptitle("Hình 4. Vị trí công trình theo nguồn")
    save(fig, "eda_04_spatial_density.png")

    # 5. Theo loại công trình ------------------------------------------------------
    t5 = el.groupby(["source", "building_type"]).agg(
        n=("building_id", "size"),
        median_area_m2=("roof_area_m2", "median"),
        median_gen_mwh=(GEN, lambda s: s.median() / 1000),
        total_gen_gwh=(GEN, lambda s: s.sum() / 1e6),
    ).reset_index()
    t5.to_csv(TAB / "eda_05_by_building_type.csv", index=False, encoding="utf-8-sig")
    MIN_N = 5  # bỏ nhóm quá ít tòa để trung vị không gây hiểu nhầm (vẫn có trong CSV)
    fig, axes = plt.subplots(1, 3, figsize=(17, 6), sharex=False)
    for ax, s in zip(axes, SRC_LABEL):
        sub = t5[(t5["source"] == s) & (t5["n"] >= MIN_N)].sort_values("median_gen_mwh")
        labels = [f"{TYPE_VN.get(t, t)} (n={n})" for t, n in zip(sub["building_type"], sub["n"])]
        ax.barh(labels, sub["median_gen_mwh"], color=SRC_COLOR[s], alpha=0.85)
        ax.set_title(SRC_LABEL[s])
        ax.set_xlabel("MWh/năm/tòa (trung vị)")
    fig.suptitle(f"Hình 5. Sản lượng tiềm năng trung vị theo loại công trình (nhãn công thức, tòa eligible, nhóm n ≥ {MIN_N})")
    save(fig, "eda_05_potential_by_building_type.png")

    print("Bảng số kèm hình: results/eda_tables/*.csv")


if __name__ == "__main__":
    main()
