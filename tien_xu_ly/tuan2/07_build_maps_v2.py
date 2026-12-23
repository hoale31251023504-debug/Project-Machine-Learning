"""
07_build_maps_v2.py
-------------------
Task A - Tuần 2: Xây dựng bộ bản đồ tĩnh 300 DPI (phục vụ Slide & Báo cáo)
và bản đồ tương tác Leaflet (phục vụ kiểm tra không gian & Demo) cho TP.HCM và Đà Nẵng.

Đầu ra (toàn bộ nằm trong TaskA_Tuan2/results/maps/):
- map_01_hcmc_overview_blocks.png       (TP.HCM: 102 phường mới, lưới khối 2 km, WB/OSM, 150 mái WB)
- map_02_danang_overview_blocks.png     (Đà Nẵng: 15 phường mới, lưới khối 2 km, OSM & tầng quy mô)
- map_03_ward_potential_choropleth.png  (Choropleth tiềm năng sản lượng theo phường mới ở 2 TP)
- map_04_policy_priority_map.png        (Phân bố phân khúc chính sách 2026 ở 2 TP)
- ban_do_tuong_tac_tuan2.html           (Bản đồ tương tác Leaflet 2 thành phố, đa lớp, Canvas mượt)
- xem_ban_do_tuan2.html                 (Trang xem nhanh 4 bản đồ tĩnh + liên kết bản đồ tương tác)
"""

import json
import os
import time
from pathlib import Path

import geopandas as gpd
import matplotlib
import matplotlib.colors as mcolors
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from shapely.geometry import box

matplotlib.use("Agg")
plt.rcParams["font.sans-serif"] = ["DejaVu Sans", "Arial", "Segoe UI"]
plt.rcParams["axes.unicode_minus"] = False

SRC_DIR = Path(__file__).resolve().parent
BASE_DIR = SRC_DIR.parent
DATA_DIR = BASE_DIR / "data"
RESULTS_DIR = BASE_DIR / "results"
MAPS_DIR = RESULTS_DIR / "maps"
MAPS_DIR.mkdir(parents=True, exist_ok=True)


def resolve_raw_data_dir():
    """Tìm thư mục dữ liệu gốc linh hoạt: biến môi trường -> thư mục tương đối -> fallback C:\\prj ML."""
    if "PRJ_ML_RAW_DIR" in os.environ:
        p = Path(os.environ["PRJ_ML_RAW_DIR"])
        if p.exists():
            return p
    for cand in [BASE_DIR.parent / "raw", BASE_DIR.parent.parent / "raw", Path(r"C:\prj ML")]:
        if cand.exists():
            return cand
    return Path(r"C:\prj ML")


RAW_DATA_DIR = resolve_raw_data_dir()
HCMC_WARDS_GPKG = RAW_DATA_DIR / "HCMC_Wards_Clean (1).gpkg"
DN_WARDS_GPKG = RAW_DATA_DIR / "DaNang_Wards_Clean.gpkg"
V2_PARQUET = DATA_DIR / "buildings_v2.parquet"
WARD_SUMMARY_CSV = RESULTS_DIR / "ward_summary_v2.csv"


def load_wards():
    hcm_raw = gpd.read_file(HCMC_WARDS_GPKG)
    hcm_raw["id_int"] = hcm_raw["id"].astype(int)
    hcm = hcm_raw[hcm_raw["id_int"] >= 26737].copy().to_crs("EPSG:4326")
    hcm["ward_code"] = hcm["code"].astype(str)
    hcm["province"] = "TP. Hồ Chí Minh"

    dn_raw = gpd.read_file(DN_WARDS_GPKG)
    dn_raw["id_int"] = dn_raw["id"].astype(int)
    dn = dn_raw[dn_raw["id_int"] <= 20332].copy().to_crs("EPSG:4326")
    dn["ward_code"] = dn["code"].astype(str)
    dn["province"] = "Đà Nẵng"
    return hcm, dn


def build_block_grid_gdf(gdf):
    """Tạo đa giác ô lưới 2 km × 2 km (UTM 48N -> WGS84) cho tất cả 246 spatial_block_id."""
    rows = []
    agg = (
        gdf.groupby(["spatial_block_id", "province"], as_index=False)
        .agg(
            n_buildings=("building_id", "count"),
            n_eligible=("eligible_for_portfolio", "sum"),
            mean_pvout=("pvout_daily", "mean"),
            total_mwh=("potential_generation_kwh_year_formula", lambda s: float(s.sum()) / 1000.0),
        )
    )
    geoms = []
    for r in agg.itertuples(index=False):
        parts = r.spatial_block_id.split("_")
        bx, by = int(parts[1]), int(parts[2])
        geoms.append(box(bx * 2000.0, by * 2000.0, (bx + 1) * 2000.0, (by + 1) * 2000.0))
        rows.append(
            {
                "spatial_block_id": r.spatial_block_id,
                "province": r.province,
                "n_buildings": int(r.n_buildings),
                "n_eligible": int(r.n_eligible),
                "mean_pvout": round(float(r.mean_pvout), 3),
                "total_mwh": round(float(r.total_mwh), 1),
            }
        )
    grid_utm = gpd.GeoDataFrame(rows, geometry=geoms, crs="EPSG:32648")
    return grid_utm.to_crs("EPSG:4326")


def add_north_arrow(ax, x=0.95, y=0.93):
    ax.annotate(
        "N",
        xy=(x, y),
        xytext=(x, y - 0.08),
        xycoords="axes fraction",
        textcoords="axes fraction",
        ha="center",
        va="center",
        fontsize=10,
        fontweight="bold",
        color="#1f2937",
        arrowprops=dict(arrowstyle="-|>", color="#1f2937", lw=1.6),
    )


def plot_map_01_hcmc(gdf, hcm_wards, grid_gdf):
    sub = gdf[gdf["province"] == "TP. Hồ Chí Minh"]
    grid_hcm = grid_gdf[grid_gdf["province"] == "TP. Hồ Chí Minh"]

    fig, ax = plt.subplots(figsize=(10.5, 9.5), dpi=300)
    hcm_wards.plot(ax=ax, facecolor="#f8fafc", edgecolor="#94a3b8", linewidth=0.55, zorder=1)
    grid_hcm.plot(ax=ax, facecolor="none", edgecolor="#64748b", linewidth=0.55, linestyle="--", alpha=0.75, zorder=2)

    osm = sub[sub["source"] == "osm_hcmc"]
    wb_elig = sub[(sub["source"] == "survey_wb") & (sub["eligible_for_portfolio"]) & (~sub["in_wb_top150_ref"])]
    wb_150_elig = sub[(sub["source"] == "survey_wb") & (sub["eligible_for_portfolio"]) & (sub["in_wb_top150_ref"])]
    wb_excl = sub[(sub["source"] == "survey_wb") & (~sub["eligible_for_portfolio"])]
    n_150_excl = int((wb_excl["in_wb_top150_ref"]).sum())

    ax.scatter(osm["repr_lon"], osm["repr_lat"], s=7, c="#3b82f6", alpha=0.55, linewidths=0, label=f"OSM TP.HCM (n = {len(osm):,})", zorder=3)
    ax.scatter(wb_elig["repr_lon"], wb_elig["repr_lat"], s=24, c="#059669", edgecolors="white", linewidths=0.35, alpha=0.92, label=f"World Bank eligible khác (n = {len(wb_elig)})", zorder=4)
    ax.scatter(wb_150_elig["repr_lon"], wb_150_elig["repr_lat"], s=34, c="#f59e0b", edgecolors="#78350f", linewidths=0.55, alpha=0.96, label=f"Mốc 150 mái WB – eligible (n = {len(wb_150_elig)})", zorder=5)
    ax.scatter(wb_excl["repr_lon"], wb_excl["repr_lat"], s=36, c="#dc2626", marker="X", edgecolors="white", linewidths=0.4, label=f"WB loại / phỏng đoán (n = {len(wb_excl)}; gồm {n_150_excl} mái thuộc mốc 150)", zorder=6)

    grid_patch = mpatches.Patch(facecolor="none", edgecolor="#64748b", linestyle="--", label=f"Lưới khối không gian 2 km ({len(grid_hcm)} khối)")
    handles, labels = ax.get_legend_handles_labels()
    handles.append(grid_patch)
    ax.legend(handles=handles, loc="lower left", frameon=True, facecolor="white", framealpha=0.94, fontsize=8.8, borderpad=0.7)

    add_north_arrow(ax)
    ax.set_title(
        "Bản đồ 1: Phạm vi nghiên cứu TP.HCM (102 phường mới – địa bàn trước sáp nhập)\n"
        "Phân bố công trình World Bank, OSM, mốc 150 mái tham khảo và lưới khối CV 2 km",
        fontsize=11.5,
        fontweight="bold",
        pad=12,
    )
    ax.set_xlabel("Kinh độ (WGS 84, °E)", fontsize=9.5)
    ax.set_ylabel("Vĩ độ (WGS 84, °N)", fontsize=9.5)
    ax.grid(True, linestyle=":", alpha=0.35)
    ax.set_aspect("equal")
    fig.text(
        0.01,
        0.01,
        "Nguồn: World Bank (500 mái & 150 mái tham khảo), OpenStreetMap (seed 0), HCMC_Wards_Clean (id >= 26737). Bỏ Bình Dương cũ & BR-VT cũ.",
        fontsize=7.8,
        color="#475569",
    )
    plt.tight_layout(rect=[0, 0.025, 1, 1])
    fig.savefig(MAPS_DIR / "map_01_hcmc_overview_blocks.png", dpi=300)
    plt.close(fig)


def plot_map_02_danang(gdf, dn_wards, grid_gdf):
    sub = gdf[gdf["province"] == "Đà Nẵng"]
    grid_dn = grid_gdf[grid_gdf["province"] == "Đà Nẵng"]

    fig, ax = plt.subplots(figsize=(10.5, 7.4), dpi=300)
    dn_wards.plot(ax=ax, facecolor="#f8fafc", edgecolor="#64748b", linewidth=0.75, zorder=1)

    # Tô màu nền nhẹ các ô khối 2 km theo PVOUT trung bình
    vmin, vmax = grid_dn["mean_pvout"].min(), grid_dn["mean_pvout"].max()
    grid_dn.plot(
        ax=ax,
        column="mean_pvout",
        cmap="YlOrRd",
        alpha=0.38,
        edgecolor="#475569",
        linewidth=0.55,
        linestyle="--",
        legend=True,
        legend_kwds={"label": "PVOUT TB khối 2 km (kWh/kWp/ngày)", "shrink": 0.65, "pad": 0.02},
        vmin=vmin,
        vmax=vmax,
        zorder=2,
    )

    tier_cfg = [
        ("small_30_100m2", "Nhỏ: 30–100 m²", "#0ea5e9", 8),
        ("medium_100_500m2", "Trung bình: 100–500 m²", "#2563eb", 15),
        ("large_500_2000m2", "Lớn: 500–2.000 m²", "#7c3aed", 28),
        ("xlarge_>=2000m2", "Rất lớn: >= 2.000 m²", "#be123c", 46),
    ]
    for key, lbl, color, sz in tier_cfg:
        s = sub[sub["size_tier"] == key]
        ax.scatter(s["repr_lon"], s["repr_lat"], s=sz, c=color, alpha=0.82, edgecolors="white", linewidths=0.3, label=f"{lbl} (n = {len(s):,})", zorder=4)

    ax.legend(loc="lower left", frameon=True, facecolor="white", framealpha=0.94, fontsize=8.8, title="Tầng quy mô mái (OSM Đà Nẵng)", title_fontsize=9)
    add_north_arrow(ax)
    ax.set_title(
        "Bản đồ 2: Phạm vi nghiên cứu Đà Nẵng (15 phường/xã đất liền – địa bàn trước sáp nhập)\n"
        "2.240 công trình OSM theo tầng quy mô mái trên nền bức xạ PVOUT của 94 khối CV 2 km",
        fontsize=11.5,
        fontweight="bold",
        pad=12,
    )
    ax.set_xlabel("Kinh độ (WGS 84, °E)", fontsize=9.5)
    ax.set_ylabel("Vĩ độ (WGS 84, °N)", fontsize=9.5)
    ax.grid(True, linestyle=":", alpha=0.35)
    ax.set_aspect("equal")
    fig.text(
        0.01,
        0.01,
        "Nguồn: OpenStreetMap (seed 0), Global Solar Atlas v2, DaNang_Wards_Clean (id <= 20332). Bỏ Quảng Nam cũ & Đặc khu Hoàng Sa. Lưu ý: Đà Nẵng 100% OSM.",
        fontsize=7.8,
        color="#475569",
    )
    plt.tight_layout(rect=[0, 0.025, 1, 1])
    fig.savefig(MAPS_DIR / "map_02_danang_overview_blocks.png", dpi=300, bbox_inches="tight", pad_inches=0.3)
    plt.close(fig)


def plot_map_03_ward_choropleth(hcm_wards, dn_wards, ward_summary):
    ws = ward_summary.copy()
    ws["ward_code"] = ws["ward_code"].astype(str)
    ws["total_gwh"] = ws["total_kwh_year_formula"] / 1e6

    hcm_m = hcm_wards.merge(ws[["ward_code", "n_eligible", "total_gwh", "n_public"]], on="ward_code", how="left")
    dn_m = dn_wards.merge(ws[["ward_code", "n_eligible", "total_gwh", "n_public"]], on="ward_code", how="left")

    n_hcm_cov = int(hcm_m["total_gwh"].notna().sum())
    n_dn_cov = int(dn_m["total_gwh"].notna().sum())

    fig, axes = plt.subplots(1, 2, figsize=(15.0, 7.6), dpi=300)

    # Tọa độ đặt nhãn Top 3 tránh chồng chữ hoàn toàn (dùng mũi tên chỉ vào tâm phường)
    label_offsets = {
        "TP. Hồ Chí Minh": [
            (106.45, 10.90),  # #1
            (106.44, 10.71),  # #2
            (106.88, 10.73),  # #3
        ],
        "Đà Nẵng": [
            (108.28, 15.93),  # #1 Ngũ Hành Sơn
            (107.94, 15.98),  # #2 Cẩm Lệ
            (107.98, 16.17),  # #3 Liên Chiểu
        ],
    }

    for ax, g, prov_label, title in [
        (axes[0], hcm_m, "TP. Hồ Chí Minh", f"TP. Hồ Chí Minh ({len(hcm_m)} phường/xã; {n_hcm_cov} phường có mẫu)"),
        (axes[1], dn_m, "Đà Nẵng", f"Đà Nẵng ({len(dn_m)} phường/xã; {n_dn_cov} phường có mẫu)"),
    ]:
        no_data = g[g["total_gwh"].isna()]
        has_data = g[g["total_gwh"].notna()]
        if len(no_data) > 0:
            no_data.plot(ax=ax, facecolor="#e2e8f0", edgecolor="#94a3b8", linewidth=0.5, hatch="///")

        norm = mcolors.LogNorm(vmin=max(has_data["total_gwh"].min(), 0.05), vmax=has_data["total_gwh"].max())
        has_data.plot(
            ax=ax,
            column="total_gwh",
            cmap="YlGnBu",
            norm=norm,
            edgecolor="#334155",
            linewidth=0.45,
            legend=True,
            legend_kwds={"label": "Tổng sản lượng tiềm năng ước tính (GWh/năm, thang log)", "shrink": 0.72, "pad": 0.02},
        )
        # Ghi top 3 phường có tiềm năng cao nhất với đường dẫn mũi tên sạch sẽ
        top3 = has_data.nlargest(3, "total_gwh")
        offsets = label_offsets[prov_label]
        for idx_rank, r in enumerate(top3.itertuples(), start=1):
            pt = r.geometry.representative_point()
            tx, ty = offsets[idx_rank - 1]
            ax.annotate(
                f"#{idx_rank} {r.name}\n({r.total_gwh:.1f} GWh)",
                xy=(pt.x, pt.y),
                xytext=(tx, ty),
                fontsize=7.6,
                fontweight="bold",
                ha="center",
                va="center",
                color="#0f172a",
                bbox=dict(boxstyle="round,pad=0.28", fc="white", ec="#1e293b", alpha=0.95, lw=0.75),
                arrowprops=dict(arrowstyle="-|>", color="#0f172a", lw=1.0, connectionstyle="arc3,rad=0.08"),
            )

        add_north_arrow(ax, x=0.94, y=0.92)
        ax.set_title(title, fontsize=10.5, fontweight="bold", pad=8)
        ax.set_xlabel("Kinh độ (°E)", fontsize=8.8)
        ax.set_ylabel("Vĩ độ (°N)", fontsize=8.8)
        ax.grid(True, linestyle=":", alpha=0.3)
        ax.set_aspect("equal")

    fig.suptitle(
        "Bản đồ 3: Phân bố tổng sản lượng điện tiềm năng ước tính (công thức) theo phường/xã sau sáp nhập\n"
        "(Tính trên 4.986 công trình đủ điều kiện – phục vụ ràng buộc công bằng địa lý RQ3)",
        fontsize=12,
        fontweight="bold",
        y=0.97,
    )
    fig.text(
        0.015,
        0.015,
        "Lưu ý: Giá trị là tổng trên mẫu (WB + OSM ở TP.HCM; OSM ở Đà Nẵng), không phải tổng toàn thành phố. Ô gạch chéo: phường không có công trình trong mẫu. Nguồn: results/ward_summary_v2.csv.",
        fontsize=8,
        color="#475569",
    )
    plt.tight_layout(rect=[0, 0.09, 1, 0.91])
    fig.savefig(MAPS_DIR / "map_03_ward_potential_choropleth.png", dpi=300)
    plt.close(fig)


def plot_map_04_policy_priority(gdf, hcm_wards, dn_wards):
    elig = gdf[gdf["eligible_for_portfolio"]]
    fig, axes = plt.subplots(1, 2, figsize=(14.5, 7.2), dpi=300)

    seg_cfg = [
        ("other_unknown", "Khác / OSM thiếu tag", "#cbd5e1", 7, 0.55, 2),
        ("residential", "Nhà ở dân cư", "#38bdf8", 12, 0.78, 3),
        ("industrial_commercial", "Công nghiệp & TM-DV (NĐ 135/2024)", "#f59e0b", 22, 0.88, 4),
        ("public_facility", "Công trình công (Chỉ thị 10 / CV 7404)", "#dc2626", 36, 0.96, 5),
    ]

    for ax, prov, wards in [
        (axes[0], "TP. Hồ Chí Minh", hcm_wards),
        (axes[1], "Đà Nẵng", dn_wards),
    ]:
        sub = elig[elig["province"] == prov]
        wards.plot(ax=ax, facecolor="#f8fafc", edgecolor="#94a3b8", linewidth=0.55, zorder=1)
        for seg, lbl, col, sz, alp, zo in seg_cfg:
            s = sub[sub["policy_segment"] == seg]
            ax.scatter(
                s["repr_lon"],
                s["repr_lat"],
                s=sz,
                c=col,
                alpha=alp,
                edgecolors="white" if seg in {"public_facility", "industrial_commercial"} else "none",
                linewidths=0.35,
                label=f"{lbl} (n = {len(s):,})",
                zorder=zo,
            )
        ax.legend(loc="lower left", frameon=True, facecolor="white", framealpha=0.94, fontsize=8.2)
        add_north_arrow(ax, x=0.94, y=0.92)
        ax.set_title(f"{prov} (n = {len(sub):,} công trình eligible)", fontsize=10.5, fontweight="bold", pad=8)
        ax.set_xlabel("Kinh độ (°E)", fontsize=8.8)
        ax.set_ylabel("Vĩ độ (°N)", fontsize=8.8)
        ax.grid(True, linestyle=":", alpha=0.3)
        ax.set_aspect("equal")

    fig.suptitle(
        "Bản đồ 4: Phân bố công trình theo phân khúc chính sách 2026 tại TP.HCM và Đà Nẵng\n"
        "(Nhấn mạnh công trình công theo Chỉ thị 10/CT-TTg & nhóm công nghiệp–thương mại theo NĐ 135/2024)",
        fontsize=12,
        fontweight="bold",
        y=0.98,
    )
    fig.text(
        0.01,
        0.01,
        "Lưu ý trung thực: Nhóm 'OSM thiếu tag' chiếm ~88% mẫu OSM TP.HCM và ~83% mẫu OSM Đà Nẵng vì OSM gốc không gán tag building=*. Nguồn: results/policy_priority_summary.csv.",
        fontsize=8,
        color="#475569",
    )
    plt.tight_layout(rect=[0, 0.03, 1, 0.92])
    fig.savefig(MAPS_DIR / "map_04_policy_priority_map.png", dpi=300)
    plt.close(fig)


def build_interactive_html(gdf, hcm_wards, dn_wards, grid_gdf, ward_summary):
    """Tạo bản đồ tương tác Leaflet gọn nhẹ, mượt với 5.000 công trình, ranh giới phường và lưới 2 km."""
    ws = ward_summary.copy()
    ws["ward_code"] = ws["ward_code"].astype(str)
    wards_all = pd.concat([hcm_wards[["ward_code", "name", "province", "geometry"]], dn_wards[["ward_code", "name", "province", "geometry"]]], ignore_index=True)
    wards_all = wards_all.merge(
        ws[["ward_code", "n_eligible", "n_public", "total_kwp_formula", "total_kwh_year_formula"]],
        on="ward_code",
        how="left",
    )
    wards_all["geometry"] = wards_all["geometry"].simplify(0.00025, preserve_topology=True)
    wards_all["n_eligible"] = wards_all["n_eligible"].fillna(0).astype(int)
    wards_all["n_public"] = wards_all["n_public"].fillna(0).astype(int)
    wards_all["total_mwh"] = (wards_all["total_kwh_year_formula"].fillna(0.0) / 1000.0).round(1)
    wards_all["total_kwp"] = wards_all["total_kwp_formula"].fillna(0.0).round(1)
    wards_geojson = wards_all[["ward_code", "name", "province", "n_eligible", "n_public", "total_kwp", "total_mwh", "geometry"]].to_json()

    grid_geojson = grid_gdf[["spatial_block_id", "province", "n_buildings", "n_eligible", "mean_pvout", "total_mwh", "geometry"]].to_json()

    # Đa giác thật cho 499 tòa World Bank (simplify nhẹ cho dung lượng HTML gọn)
    wb = gdf[gdf["source"] == "survey_wb"].copy()
    wb["geometry"] = wb["geometry"].simplify(0.00003, preserve_topology=True)
    wb_cols = [
        "building_id",
        "ward_name_new",
        "building_type",
        "policy_segment",
        "size_tier",
        "eligible_for_portfolio",
        "surveyor_excluded",
        "survey_note_uncertain",
        "in_wb_top150_ref",
        "roof_area_m2",
        "rectangularity",
        "orientation_deg",
        "pvout_daily",
        "pvout_cv_monthly",
        "dist_to_city_center_km",
        "neighbor_count_250m",
        "osm_landuse_class",
        "cv_group_site_block",
        "site_group",
        "potential_capacity_kwp_formula",
        "potential_generation_kwh_year_formula",
        "geometry",
    ]
    for c in ["roof_area_m2", "rectangularity", "orientation_deg", "pvout_daily", "pvout_cv_monthly", "dist_to_city_center_km", "potential_capacity_kwp_formula", "potential_generation_kwh_year_formula"]:
        wb[c] = wb[c].round(3)
    wb_geojson = wb[wb_cols].to_json()

    # Điểm gọn nhẹ (JSON array) cho 4.501 tòa OSM để render cực nhanh trên Canvas
    osm = gdf[gdf["source"] != "survey_wb"]
    osm_records = []
    for r in osm.itertuples(index=False):
        osm_records.append(
            [
                r.building_id,
                r.source,
                r.ward_name_new,
                r.building_type,
                r.policy_segment,
                r.size_tier,
                r.osm_landuse_class,
                round(float(r.repr_lat), 5),
                round(float(r.repr_lon), 5),
                round(float(r.roof_area_m2), 1),
                round(float(r.rectangularity), 2),
                round(float(r.pvout_daily), 2),
                round(float(r.pvout_cv_monthly), 3),
                round(float(r.dist_to_city_center_km), 2),
                int(r.neighbor_count_250m),
                r.cv_group_site_block,
                round(float(r.potential_capacity_kwp_formula), 1),
                round(float(r.potential_generation_kwh_year_formula) / 1000.0, 2),
            ]
        )
    osm_json = json.dumps(osm_records, ensure_ascii=False, separators=(",", ":"))

    html = f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Bản đồ Tương tác Tuần 2 – buildings_v2 (TP.HCM & Đà Nẵng)</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>
  body {{ margin:0; font-family: 'Segoe UI', Arial, sans-serif; }}
  #map {{ width:100vw; height:100vh; }}
  .panel {{
    position: fixed; top: 12px; left: 54px; z-index: 1000;
    background: rgba(255,255,255,0.96); padding: 12px 14px; border-radius: 10px;
    box-shadow: 0 3px 14px rgba(0,0,0,0.18); max-width: 340px; font-size: 13px;
  }}
  .panel h3 {{ margin: 0 0 6px 0; font-size: 14.5px; color: #0f172a; }}
  .btn-row {{ display: flex; gap: 6px; margin: 8px 0; flex-wrap: wrap; }}
  .btn {{
    padding: 5px 10px; border: 1px solid #cbd5e1; border-radius: 6px;
    background: #f8fafc; cursor: pointer; font-size: 12.5px; font-weight: 600; color: #1e293b;
  }}
  .btn:hover {{ background: #e2e8f0; }}
  .btn.active {{ background: #1d4ed8; color: #fff; border-color: #1d4ed8; }}
  .legend {{ margin-top: 8px; border-top: 1px solid #e2e8f0; padding-top: 8px; font-size: 12px; line-height: 1.65; }}
  .dot {{ display:inline-block; width:10px; height:10px; border-radius:50%; margin-right:6px; vertical-align:middle; }}
  select {{ width: 100%; padding: 5px 8px; border-radius: 6px; border: 1px solid #cbd5e1; margin-top: 4px; }}
</style>
</head>
<body>
<div id="map"></div>
<div class="panel">
  <h3>Bản đồ Tuần 2 – <code>buildings_v2</code> (5.000 công trình)</h3>
  <div style="color:#475569; font-size:12px;">TP.HCM (499 WB + 2.261 OSM) &amp; Đà Nẵng (2.240 OSM)</div>
  <div class="btn-row">
    <button class="btn active" id="btnHCM" onclick="flyCity('hcm')">TP. Hồ Chí Minh</button>
    <button class="btn" id="btnDN" onclick="flyCity('dn')">Đà Nẵng</button>
    <button class="btn" id="btnAll" onclick="flyCity('all')">Cả 2 TP</button>
  </div>
  <label style="font-weight:600; font-size:12px;">Chế độ tô màu công trình:</label>
  <select id="colorMode" onchange="recolorAll()">
    <option value="policy">Phân khúc chính sách 2026 (Chỉ thị 10 / NĐ 135)</option>
    <option value="source">Nguồn dữ liệu (WB / 150 mái tham khảo / OSM)</option>
    <option value="size">Tầng quy mô diện tích mái</option>
  </select>
  <div class="legend" id="legendBox"></div>
</div>

<script>
const map = L.map('map', {{ preferCanvas: true }}).setView([10.775, 106.70], 11);
const osmTile = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{{z}}/{{y}}/{{x}}', {{
  attribution: 'Esri World Street Map', maxZoom: 19
}}).addTo(map);
const satTile = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{{z}}/{{y}}/{{x}}', {{
  attribution: 'Esri World Imagery', maxZoom: 19
}});

const wardsData = {wards_geojson};
const gridData = {grid_geojson};
const wbData = {wb_geojson};
const osmData = {osm_json};

const wardLayer = L.geoJSON(wardsData, {{
  style: f => ({{ color: '#64748b', weight: 1.0, fillColor: f.properties.n_eligible > 0 ? '#bae6fd' : '#e2e8f0', fillOpacity: 0.14 }}),
  onEachFeature: (f, layer) => {{
    const p = f.properties;
    layer.bindPopup(
      `<b>${{p.name}}</b> (${{p.province}})<br/>Mã phường mới: <code>${{p.ward_code}}</code><br/>` +
      `Số tòa eligible trong mẫu: <b>${{p.n_eligible}}</b> (Công trình công: ${{p.n_public}})<br/>` +
      `Tổng công suất mẫu (công thức): <b>${{p.total_kwp}} kWp</b><br/>` +
      `Tổng sản lượng mẫu (công thức): <b>${{p.total_mwh}} MWh/năm</b>`
    );
  }}
}}).addTo(map);

const gridLayer = L.geoJSON(gridData, {{
  style: {{ color: '#475569', weight: 0.85, dashArray: '4 4', fillOpacity: 0.03 }},
  onEachFeature: (f, layer) => {{
    const p = f.properties;
    layer.bindPopup(
      `<b>Khối không gian 2 km:</b> <code>${{p.spatial_block_id}}</code> (${{p.province}})<br/>` +
      `Số tòa: <b>${{p.n_buildings}}</b> (eligible: ${{p.n_eligible}})<br/>` +
      `PVOUT TB: <b>${{p.mean_pvout}}</b> kWh/kWp/ngày<br/>Tổng sản lượng mẫu: <b>${{p.total_mwh}}</b> MWh/năm`
    );
  }}
}});

function getColor(mode, info) {{
  if (mode === 'policy') {{
    if (info.segment === 'public_facility') return '#dc2626';
    if (info.segment === 'industrial_commercial') return '#f59e0b';
    if (info.segment === 'residential') return '#0284c7';
    return '#94a3b8';
  }}
  if (mode === 'source') {{
    if (info.source === 'survey_wb') {{
      if (!info.eligible) return '#dc2626';
      if (info.top150) return '#f59e0b';
      return '#059669';
    }}
    return info.source === 'osm_hcmc' ? '#2563eb' : '#7c3aed';
  }}
  // size
  if (info.size === 'xlarge_>=2000m2') return '#be123c';
  if (info.size === 'large_500_2000m2') return '#7c3aed';
  if (info.size === 'medium_100_500m2') return '#2563eb';
  return '#0ea5e9';
}}

const wbLayer = L.geoJSON(wbData, {{
  style: f => {{
    const p = f.properties;
    const col = getColor('policy', {{ source: 'survey_wb', segment: p.policy_segment, size: p.size_tier, eligible: p.eligible_for_portfolio, top150: p.in_wb_top150_ref }});
    return {{ color: p.in_wb_top150_ref ? '#78350f' : '#0f172a', weight: p.in_wb_top150_ref ? 2.2 : 1.0, fillColor: col, fillOpacity: 0.72 }};
  }},
  onEachFeature: (f, layer) => {{
    const p = f.properties;
    layer.bindPopup(
      `<b>${{p.building_id}}</b> (World Bank TP.HCM)<br/>` +
      `Phường mới: ${{p.ward_name_new}}<br/>` +
      `Loại công trình: <b>${{p.building_type}}</b> | Chính sách: <code>${{p.policy_segment}}</code><br/>` +
      `Eligible: <b>${{p.eligible_for_portfolio}}</b> | Mốc 150 mái WB: <b>${{p.in_wb_top150_ref}}</b><br/>` +
      `Diện tích: <b>${{p.roof_area_m2}} m²</b> | Vuông vức: ${{p.rectangularity}} | Hướng: ${{p.orientation_deg}}°<br/>` +
      `PVOUT: ${{p.pvout_daily}} kWh/kWp/ngày (CV mùa: ${{p.pvout_cv_monthly}})<br/>` +
      `Cách tâm TP: ${{p.dist_to_city_center_km}} km | Lân cận 250m: ${{p.neighbor_count_250m}} tòa | Landuse OSM: ${{p.osm_landuse_class}}<br/>` +
      `Nhóm CV kép: <code>${{p.cv_group_site_block}}</code> (Cơ sở: ${{p.site_group}})<br/>` +
      `Ước tính (công thức): <b>${{p.potential_capacity_kwp_formula}} kWp</b> | <b>${{(p.potential_generation_kwh_year_formula/1000).toFixed(1)}} MWh/năm</b>`
    );
  }}
}}).addTo(map);

const osmMarkers = [];
const osmHcmGroup = L.layerGroup();
const osmDnGroup = L.layerGroup();
const canvasRenderer = L.canvas({{ padding: 0.5 }});

osmData.forEach(r => {{
  const info = {{ source: r[1], segment: r[4], size: r[5], eligible: true, top150: false }};
  const col = getColor('policy', info);
  const m = L.circleMarker([r[7], r[8]], {{
    renderer: canvasRenderer, radius: 4, color: col, fillColor: col, fillOpacity: 0.72, weight: 0.6
  }});
  m._info = info;
  m.bindPopup(
    `<b>${{r[0]}}</b> (${{r[1]}})<br/>Phường mới: ${{r[2]}}<br/>` +
    `Loại công trình: <b>${{r[3]}}</b> | Landuse OSM: <code>${{r[6]}}</code><br/>` +
    `Chính sách: <code>${{r[4]}}</code> | Quy mô: <code>${{r[5]}}</code><br/>` +
    `Diện tích: <b>${{r[9]}} m²</b> | Vuông vức: ${{r[10]}}<br/>` +
    `PVOUT: ${{r[11]}} kWh/kWp/ngày (CV mùa: ${{r[12]}})<br/>` +
    `Cách tâm TP: ${{r[13]}} km | Lân cận 250m: ${{r[14]}} tòa<br/>` +
    `Nhóm CV kép: <code>${{r[15]}}</code><br/>` +
    `Ước tính (công thức): <b>${{r[16]}} kWp</b> | <b>${{r[17]}} MWh/năm</b>`
  );
  osmMarkers.push(m);
  if (r[1] === 'osm_hcmc') m.addTo(osmHcmGroup);
  else m.addTo(osmDnGroup);
}});
osmHcmGroup.addTo(map);
osmDnGroup.addTo(map);

L.control.layers(
  {{ 'Bản đồ đường phố (Esri)': osmTile, 'Ảnh vệ tinh (Esri)': satTile }},
  {{
    'Ranh giới phường mới (117 phường)': wardLayer,
    'Lưới khối không gian 2 km (246 khối)': gridLayer,
    'Mái World Bank TP.HCM (499 đa giác)': wbLayer,
    'Công trình OSM TP.HCM (2.261)': osmHcmGroup,
    'Công trình OSM Đà Nẵng (2.240)': osmDnGroup
  }},
  {{ collapsed: false }}
).addTo(map);

function updateLegend(mode) {{
  const box = document.getElementById('legendBox');
  if (mode === 'policy') {{
    box.innerHTML =
      `<div><span class="dot" style="background:#dc2626"></span>Công trình công (Chỉ thị 10 / CV 7404)</div>` +
      `<div><span class="dot" style="background:#f59e0b"></span>Công nghiệp &amp; TM-DV (NĐ 135/2024)</div>` +
      `<div><span class="dot" style="background:#0284c7"></span>Nhà ở dân cư</div>` +
      `<div><span class="dot" style="background:#94a3b8"></span>Khác / OSM thiếu tag</div>`;
  }} else if (mode === 'source') {{
    box.innerHTML =
      `<div><span class="dot" style="background:#f59e0b"></span>Mốc 150 mái tham khảo WB</div>` +
      `<div><span class="dot" style="background:#059669"></span>World Bank eligible khác</div>` +
      `<div><span class="dot" style="background:#dc2626"></span>World Bank loại / phỏng đoán (14)</div>` +
      `<div><span class="dot" style="background:#2563eb"></span>OSM TP.HCM (2.261)</div>` +
      `<div><span class="dot" style="background:#7c3aed"></span>OSM Đà Nẵng (2.240)</div>`;
  }} else {{
    box.innerHTML =
      `<div><span class="dot" style="background:#be123c"></span>Rất lớn: &ge; 2.000 m²</div>` +
      `<div><span class="dot" style="background:#7c3aed"></span>Lớn: 500–2.000 m²</div>` +
      `<div><span class="dot" style="background:#2563eb"></span>Trung bình: 100–500 m²</div>` +
      `<div><span class="dot" style="background:#0ea5e9"></span>Nhỏ: 30–100 m²</div>`;
  }}
}}

function recolorAll() {{
  const mode = document.getElementById('colorMode').value;
  wbLayer.setStyle(f => {{
    const p = f.properties;
    const col = getColor(mode, {{ source: 'survey_wb', segment: p.policy_segment, size: p.size_tier, eligible: p.eligible_for_portfolio, top150: p.in_wb_top150_ref }});
    return {{ color: p.in_wb_top150_ref ? '#78350f' : '#0f172a', weight: p.in_wb_top150_ref ? 2.2 : 1.0, fillColor: col, fillOpacity: 0.72 }};
  }});
  osmMarkers.forEach(m => {{
    const col = getColor(mode, m._info);
    m.setStyle({{ color: col, fillColor: col }});
  }});
  updateLegend(mode);
}}

function flyCity(which) {{
  ['btnHCM', 'btnDN', 'btnAll'].forEach(id => document.getElementById(id).classList.remove('active'));
  if (which === 'hcm') {{
    document.getElementById('btnHCM').classList.add('active');
    map.setView([10.775, 106.70], 11);
  }} else if (which === 'dn') {{
    document.getElementById('btnDN').classList.add('active');
    map.setView([16.055, 108.18], 11);
  }} else {{
    document.getElementById('btnAll').classList.add('active');
    map.fitBounds([[10.35, 106.35], [16.25, 108.35]]);
  }}
}}

updateLegend('policy');
</script>
</body>
</html>
"""
    (MAPS_DIR / "ban_do_tuong_tac_tuan2.html").write_text(html, encoding="utf-8")


def build_gallery_html():
    html = """<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8" />
<title>Xem nhanh Bộ Bản đồ Tuần 2 – Task A</title>
<style>
  body { font-family: 'Segoe UI', Arial, sans-serif; margin: 24px auto; max-width: 1180px; background: #f8fafc; color: #0f172a; line-height: 1.55; }
  .header { background: #1e3a5f; color: white; padding: 20px 26px; border-radius: 12px; margin-bottom: 24px; }
  .header a { display: inline-block; margin-top: 10px; background: #f59e0b; color: #0f172a; padding: 8px 16px; border-radius: 8px; text-decoration: none; font-weight: 700; }
  .card { background: white; border-radius: 12px; padding: 18px 22px; margin-bottom: 24px; box-shadow: 0 2px 10px rgba(15,23,42,0.08); }
  .card h2 { margin-top: 0; font-size: 18px; color: #1e3a5f; }
  .card img { width: 100%; border: 1px solid #e2e8f0; border-radius: 8px; }
</style>
</head>
<body>
<div class="header">
  <h1 style="margin:0 0 6px 0;">Bộ Bản đồ Tuần 2 – Task A (<code>buildings_v2</code>)</h1>
  <div>Đồ án Machine Learning: Ưu tiên đầu tư điện mặt trời mái nhà tại TP.HCM và Đà Nẵng</div>
  <a href="ban_do_tuong_tac_tuan2.html" target="_blank">Mở Bản đồ Tương tác Leaflet (5.000 công trình) &rarr;</a>
</div>

<div class="card">
  <h2>Bản đồ 1: Tổng quan TP.HCM, lưới khối CV 2 km và mốc 150 mái tham khảo WB</h2>
  <img src="map_01_hcmc_overview_blocks.png" alt="Map 1 HCMC" />
</div>

<div class="card">
  <h2>Bản đồ 2: Tổng quan Đà Nẵng, 94 khối CV 2 km theo bức xạ PVOUT và tầng quy mô mái OSM</h2>
  <img src="map_02_danang_overview_blocks.png" alt="Map 2 Da Nang" />
</div>

<div class="card">
  <h2>Bản đồ 3: Bản đồ Choropleth tổng sản lượng điện tiềm năng ước tính theo phường/xã sau sáp nhập</h2>
  <img src="map_03_ward_potential_choropleth.png" alt="Map 3 Choropleth" />
</div>

<div class="card">
  <h2>Bản đồ 4: Phân bố công trình theo phân khúc chính sách 2026 (Chỉ thị 10 / NĐ 135)</h2>
  <img src="map_04_policy_priority_map.png" alt="Map 4 Policy" />
</div>
</body>
</html>
"""
    (MAPS_DIR / "xem_ban_do_tuan2.html").write_text(html, encoding="utf-8")


def main():
    t0 = time.time()
    print("=" * 85)
    print("TASK A - TUẦN 2: XUẤT BỘ BẢN ĐỒ TĨNH 300 DPI & BẢN ĐỒ TƯƠNG TÁC LEAFLET")
    print("=" * 85)

    gdf = gpd.read_parquet(V2_PARQUET)
    ward_summary = pd.read_csv(WARD_SUMMARY_CSV)
    hcm_wards, dn_wards = load_wards()
    grid_gdf = build_block_grid_gdf(gdf)

    print(" [1/5] Đang vẽ map_01_hcmc_overview_blocks.png ...")
    plot_map_01_hcmc(gdf, hcm_wards, grid_gdf)

    print(" [2/5] Đang vẽ map_02_danang_overview_blocks.png ...")
    plot_map_02_danang(gdf, dn_wards, grid_gdf)

    print(" [3/5] Đang vẽ map_03_ward_potential_choropleth.png ...")
    plot_map_03_ward_choropleth(hcm_wards, dn_wards, ward_summary)

    print(" [4/5] Đang vẽ map_04_policy_priority_map.png ...")
    plot_map_04_policy_priority(gdf, hcm_wards, dn_wards)

    print(" [5/5] Đang tạo ban_do_tuong_tac_tuan2.html & xem_ban_do_tuan2.html ...")
    build_interactive_html(gdf, hcm_wards, dn_wards, grid_gdf, ward_summary)
    build_gallery_html()

    print(f"\nHOÀN TẤT 07_build_maps_v2.py trong {time.time() - t0:.1f} giây!")


if __name__ == "__main__":
    main()
