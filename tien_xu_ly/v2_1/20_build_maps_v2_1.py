"""
20_build_maps_v2_1.py
---------------------
Vẽ lại bộ bản đồ Tuần 2 trên dữ liệu đã chốt buildings_v2_reviewed (v2.1).
Khác bản Tuần 2:
  - Dữ liệu v2.1; lọc eligible_for_portfolio_v2_1 (đã loại 6 công trình ngoài TP cũ).
  - Phường trong phạm vi chọn bằng phép giao không gian (results/scope_ward_check.csv), không dùng ngưỡng ID.
  - Vẽ ranh TP.HCM cũ / Đà Nẵng cũ (OSM boundary=historic) và đánh dấu công trình ngoài phạm vi.
  - Khối hiển thị là raster_block_id (khối CV v2.1, căn lưới GSA 0,025°), thay lưới 2 km cũ.
  - 150 mái tham khảo theo wb_ref150_match_status (kết quả ghép hình học, không phải ground truth).
  - Thêm bản đồ 5: mật độ footprint 250 m theo công thức v2.1 (building_coverage_250m_excl_self).
Đầu ra: outputs/ban_do_v2_1/ (5 PNG 300 DPI, ban_do_tuong_tac_v2_1.html, xem_ban_do_v2_1.html)
"""
import json
import time

import geopandas as gpd
import matplotlib
import matplotlib.colors as mcolors
import matplotlib.patches as mpatches
import matplotlib.lines as mlines
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from shapely.geometry import box

from common import DN, HCM, OUT_DIR, RESULTS_DIR, load_all_wards, load_old_boundaries

matplotlib.use("Agg")
plt.rcParams["font.sans-serif"] = ["DejaVu Sans", "Arial", "Segoe UI"]
plt.rcParams["axes.unicode_minus"] = False

MAPS_DIR = OUT_DIR / "ban_do_v2_1"
MAPS_DIR.mkdir(parents=True, exist_ok=True)
BLOCK_DEG = 0.025
SRC_NOTE = "Dữ liệu: buildings_v2_reviewed (v2.1)."


def load_inputs():
    r = gpd.read_parquet(OUT_DIR / "buildings_v2_reviewed.parquet")
    wards = load_all_wards()
    sc = pd.read_csv(RESULTS_DIR / "scope_ward_check.csv", dtype={"code": str})
    sel = set(sc.loc[sc["spatial_selected"], "code"])
    wards = wards[wards["code"].isin(sel)].rename(columns={"code": "ward_code"})
    hcm = wards[wards["province_new"] == HCM].copy()
    dn = wards[wards["province_new"] == DN].copy()
    old = load_old_boundaries()
    old_city = {HCM: old[old["key"] == "old_hcmc"], DN: old[old["key"] == "old_danang"]}
    return r, hcm, dn, old_city


def ward_summary(r):
    el = r[r["eligible_for_portfolio_v2_1"]]
    return el.groupby("ward_code", as_index=False).agg(
        n_eligible=("building_id", "count"), n_public=("is_public_facility", "sum"),
        total_kwp_formula=("potential_capacity_kwp_formula", "sum"),
        total_kwh_year_formula=("potential_generation_kwh_year_formula", "sum"))


def raster_block_grid(r):
    """Ô khối raster 0,025° (raster_block_id = RB_x_y, gốc 102°E / 24°N) -> polygon EPSG:4326."""
    agg = r.groupby(["raster_block_id", "province"], as_index=False).agg(
        n_buildings=("building_id", "count"), n_eligible=("eligible_for_portfolio_v2_1", "sum"),
        mean_pvout=("pvout_daily", "mean"), n_cv_groups=("cv_group_v2_1", "nunique"),
        total_mwh=("potential_generation_kwh_year_formula", lambda s: float(s.sum()) / 1000.0))
    geoms = []
    for bid in agg["raster_block_id"]:
        _, x, y = bid.split("_")
        x, y = int(x), int(y)
        lon0, lat1 = 102.0 + x * BLOCK_DEG, 24.0 - y * BLOCK_DEG
        geoms.append(box(lon0, lat1 - BLOCK_DEG, lon0 + BLOCK_DEG, lat1))
    agg["mean_pvout"] = agg["mean_pvout"].round(3)
    agg["total_mwh"] = agg["total_mwh"].round(1)
    return gpd.GeoDataFrame(agg, geometry=geoms, crs=4326)


def north(ax, x=0.95, y=0.93):
    ax.annotate("N", xy=(x, y), xytext=(x, y - 0.08), xycoords="axes fraction", textcoords="axes fraction",
                ha="center", va="center", fontsize=10, fontweight="bold", color="#1f2937",
                arrowprops=dict(arrowstyle="-|>", color="#1f2937", lw=1.6))


def frame(ax, wards, pad=0.02):
    xmin, ymin, xmax, ymax = wards.total_bounds
    ax.set_xlim(xmin - pad, xmax + pad)
    ax.set_ylim(ymin - pad, ymax + pad)
    ax.set_aspect("equal")
    ax.grid(True, linestyle=":", alpha=0.35)


def nfmt(x):
    return f"{int(x):,}".replace(",", ".")


def draw_old_boundary(ax, old_city, prov, wards):
    xmin, ymin, xmax, ymax = wards.total_bounds
    clip = box(xmin - 0.004, ymin - 0.004, xmax + 0.004, ymax + 0.004)
    gpd.GeoSeries(old_city[prov].boundary.intersection(clip), crs=4326).plot(ax=ax, color="#111827", linewidth=1.3, zorder=7)
    return mlines.Line2D([], [], color="#111827", lw=1.3, label="Ranh TP cũ (OSM, trước 01/07/2025)")


def draw_out_of_scope(ax, sub):
    o = sub[~sub["in_study_scope"]]
    if len(o):
        ax.scatter(o["repr_lon"], o["repr_lat"], s=70, facecolors="none", edgecolors="#000000", linewidths=1.4,
                   marker="o", zorder=9, label=f"Ngoài phạm vi – đã loại (n = {len(o)})")


def map_01_hcmc(r, hcm, grid, old_city):
    sub = r[r["province"] == HCM]
    g = grid[grid["province"] == HCM]
    fig, ax = plt.subplots(figsize=(10.5, 9.5), dpi=300)
    hcm.plot(ax=ax, facecolor="#f8fafc", edgecolor="#94a3b8", linewidth=0.55, zorder=1)
    g.plot(ax=ax, facecolor="none", edgecolor="#64748b", linewidth=0.55, linestyle="--", alpha=0.75, zorder=2)
    ins = sub[sub["in_study_scope"]]
    osm = ins[ins["source"] == "osm_hcmc"]
    wb = ins[ins["source"] == "survey_wb"]
    wb_ok = wb[wb["eligible_for_portfolio_v2_1"] & ~wb["wb_ref150_geom_candidate"]]
    wb_ref = wb[wb["eligible_for_portfolio_v2_1"] & wb["wb_ref150_geom_candidate"]]
    wb_ex = wb[~wb["eligible_for_portfolio_v2_1"]]
    ax.scatter(osm["repr_lon"], osm["repr_lat"], s=7, c="#3b82f6", alpha=0.55, linewidths=0, label=f"OSM footprint TP.HCM (n = {nfmt(len(osm))})", zorder=3)
    ax.scatter(wb_ok["repr_lon"], wb_ok["repr_lat"], s=24, c="#059669", edgecolors="white", linewidths=0.35, label=f"Mái WB eligible khác (n = {len(wb_ok)})", zorder=4)
    ax.scatter(wb_ref["repr_lon"], wb_ref["repr_lat"], s=34, c="#f59e0b", edgecolors="#78350f", linewidths=0.55, label=f"Mái WB ghép hình học với 150 mái tham khảo (n = {len(wb_ref)})", zorder=5)
    ax.scatter(wb_ex["repr_lon"], wb_ex["repr_lat"], s=36, c="#dc2626", marker="X", edgecolors="white", linewidths=0.4, label=f"Mái WB bị loại khi khảo sát (n = {len(wb_ex)})", zorder=6)
    draw_out_of_scope(ax, sub)
    h, l = ax.get_legend_handles_labels()
    h += [draw_old_boundary(ax, old_city, HCM, hcm),
          mpatches.Patch(facecolor="none", edgecolor="#64748b", linestyle="--", label=f"Khối CV v2.1 – căn lưới raster 0,025° ({len(g)} khối)")]
    ax.legend(handles=h, loc="lower left", frameon=True, facecolor="white", framealpha=0.94, fontsize=8.4, borderpad=0.7)
    north(ax)
    frame(ax, hcm)
    ax.set_title(f"Bản đồ 1: Phạm vi nghiên cứu TP.HCM ({len(hcm)} phường/xã mới thuộc TP.HCM cũ)\n"
                 "WB, OSM, mốc 150 mái tham khảo và khối CV v2.1", fontsize=11.5, fontweight="bold", pad=12)
    ax.set_xlabel("Kinh độ (WGS 84, °E)", fontsize=9.5); ax.set_ylabel("Vĩ độ (WGS 84, °N)", fontsize=9.5)
    fig.text(0.01, 0.01, f"{SRC_NOTE} Phường chọn bằng giao không gian với ranh TP.HCM cũ (OSM). Bỏ Bình Dương cũ, BR-VT cũ. "
             "150 mái tham khảo: ghép hình học, không phải ground truth.", fontsize=7.4, color="#475569")
    plt.tight_layout(rect=[0, 0.025, 1, 1])
    fig.savefig(MAPS_DIR / "map_01_hcmc_overview_v2_1.png", dpi=300)
    plt.close(fig)


def map_02_danang(r, dn, grid, old_city):
    sub = r[r["province"] == DN]
    g = grid[grid["province"] == DN]
    fig, ax = plt.subplots(figsize=(10.5, 6.9), dpi=300)
    dn.plot(ax=ax, facecolor="#f8fafc", edgecolor="#64748b", linewidth=0.75, zorder=1)
    g.plot(ax=ax, column="mean_pvout", cmap="YlOrRd", alpha=0.42, edgecolor="#475569", linewidth=0.55, linestyle="--",
           legend=True, legend_kwds={"label": "PVOUT TB của khối (kWh/kWp/ngày)", "shrink": 0.65, "pad": 0.02}, zorder=2)
    ins = sub[sub["in_study_scope"]]
    for key, lbl, color, sz in [("small_30_100m2", "Nhỏ: 30–100 m²", "#0ea5e9", 8), ("medium_100_500m2", "Trung bình: 100–500 m²", "#2563eb", 15),
                                ("large_500_2000m2", "Lớn: 500–2.000 m²", "#7c3aed", 28), ("xlarge_>=2000m2", "Rất lớn: ≥ 2.000 m²", "#be123c", 46)]:
        s = ins[ins["size_tier"] == key]
        ax.scatter(s["repr_lon"], s["repr_lat"], s=sz, c=color, alpha=0.82, edgecolors="white", linewidths=0.3, label=f"{lbl} (n = {nfmt(len(s))})", zorder=4)
    draw_out_of_scope(ax, sub)
    h, l = ax.get_legend_handles_labels()
    h.append(draw_old_boundary(ax, old_city, DN, dn))
    ax.legend(handles=h, loc="lower left", frameon=True, facecolor="white", framealpha=0.94, fontsize=8.4,
              title="Quy mô footprint OSM Đà Nẵng", title_fontsize=9)
    north(ax)
    frame(ax, dn)
    ax.set_title(f"Bản đồ 2: Phạm vi nghiên cứu Đà Nẵng ({len(dn)} phường/xã đất liền thuộc Đà Nẵng cũ)\n"
                 f"{len(ins):,} footprint OSM theo quy mô trên nền PVOUT của {len(g)} khối CV v2.1".replace(",", "."),
                 fontsize=11.5, fontweight="bold", pad=12)
    ax.set_xlabel("Kinh độ (WGS 84, °E)", fontsize=9.5); ax.set_ylabel("Vĩ độ (WGS 84, °N)", fontsize=9.5)
    fig.text(0.01, 0.01, f"{SRC_NOTE} Khối căn lưới raster Global Solar Atlas nên mỗi khối chứa trọn pixel PVOUT. "
             "Bỏ Quảng Nam cũ và Đặc khu Hoàng Sa. Đà Nẵng chỉ có OSM.", fontsize=7.4, color="#475569")
    plt.tight_layout(rect=[0, 0.025, 1, 1])
    fig.savefig(MAPS_DIR / "map_02_danang_overview_v2_1.png", dpi=300, bbox_inches="tight", pad_inches=0.3)
    plt.close(fig)


def map_03_choropleth(hcm, dn, ws, n_el):
    ws = ws.copy()
    ws["total_gwh"] = ws["total_kwh_year_formula"] / 1e6
    fig, axes = plt.subplots(1, 2, figsize=(15.0, 7.6), dpi=300)
    for ax, wards, label in [(axes[0], hcm, "TP. Hồ Chí Minh"), (axes[1], dn, "Đà Nẵng")]:
        g = wards.merge(ws, on="ward_code", how="left")
        has, no = g[g["total_gwh"].notna()], g[g["total_gwh"].isna()]
        if len(no):
            no.plot(ax=ax, facecolor="#e2e8f0", edgecolor="#94a3b8", linewidth=0.5, hatch="///")
        norm = mcolors.LogNorm(vmin=max(has["total_gwh"].min(), 0.05), vmax=has["total_gwh"].max())
        has.plot(ax=ax, column="total_gwh", cmap="YlGnBu", norm=norm, edgecolor="#334155", linewidth=0.45, legend=True,
                 legend_kwds={"label": "Tổng sản lượng ước tính của mẫu (GWh/năm, thang log)", "shrink": 0.72, "pad": 0.02})
        xmin, ymin, xmax, ymax = wards.total_bounds
        top3 = has.nlargest(3, "total_gwh")
        # đặt nhãn ở góc trống gần điểm nhất (tránh góc trên-phải có mũi tên Bắc, tránh mũi tên cắt nhau)
        slots = [(0.16, 0.93), (0.16, 0.07), (0.84, 0.07), (0.50, 0.97)]
        free = list(slots)
        for k, t in enumerate(top3.itertuples(), 1):
            pt = t.geometry.representative_point()
            fx, fy = (pt.x - xmin) / (xmax - xmin), (pt.y - ymin) / (ymax - ymin)
            sx, sy = min(free, key=lambda s: (s[0] - fx) ** 2 + (s[1] - fy) ** 2)
            free.remove((sx, sy))
            tx, ty = xmin + (xmax - xmin) * sx, ymin + (ymax - ymin) * sy
            ax.annotate(f"#{k} {t.name}\n({t.total_gwh:.1f} GWh)".replace(".", ","), xy=(pt.x, pt.y), xytext=(tx, ty), fontsize=7.6, fontweight="bold",
                        ha="center", va="center", color="#0f172a",
                        bbox=dict(boxstyle="round,pad=0.28", fc="white", ec="#1e293b", alpha=0.95, lw=0.75),
                        arrowprops=dict(arrowstyle="-|>", color="#0f172a", lw=1.0, connectionstyle="arc3,rad=0.08"))
        north(ax, 0.94, 0.92)
        frame(ax, wards)
        ax.set_title(f"{label} ({len(g)} phường/xã; {len(has)} phường có mẫu)", fontsize=10.5, fontweight="bold", pad=8)
        ax.set_xlabel("Kinh độ (°E)", fontsize=8.8); ax.set_ylabel("Vĩ độ (°N)", fontsize=8.8)
    fig.suptitle("Bản đồ 3: Tổng sản lượng điện tiềm năng ước tính (công thức) theo phường/xã sau sáp nhập\n"
                 f"(Tính trên {n_el:,} công trình eligible_for_portfolio_v2_1 – phục vụ ràng buộc công bằng địa lý RQ3)".replace(",", "."),
                 fontsize=12, fontweight="bold", y=0.97)
    fig.text(0.015, 0.015, f"{SRC_NOTE} Giá trị là tổng trên MẪU (WB + OSM ở TP.HCM; OSM ở Đà Nẵng), không phải toàn thành phố. "
             "Ô gạch chéo: phường không có công trình trong mẫu. Số liệu: bang_tong_hop_v2_1/ward_summary_v2_1.csv.", fontsize=8, color="#475569")
    plt.tight_layout(rect=[0, 0.09, 1, 0.91])
    fig.savefig(MAPS_DIR / "map_03_ward_potential_choropleth_v2_1.png", dpi=300)
    plt.close(fig)


def map_04_policy(r, hcm, dn):
    el = r[r["eligible_for_portfolio_v2_1"]]
    fig, axes = plt.subplots(1, 2, figsize=(14.5, 7.2), dpi=300)
    cfg = [("other_unknown", "Khác / OSM thiếu tag", "#cbd5e1", 7, 0.55, 2), ("residential", "Nhà ở dân cư", "#38bdf8", 12, 0.78, 3),
           ("industrial_commercial", "Công nghiệp & TM-DV (NĐ 135/2024)", "#f59e0b", 22, 0.88, 4),
           ("public_facility", "Công trình công (Chỉ thị 10 / CV 7404)", "#dc2626", 36, 0.96, 5)]
    for ax, prov, wards in [(axes[0], HCM, hcm), (axes[1], DN, dn)]:
        sub = el[el["province"] == prov]
        wards.plot(ax=ax, facecolor="#f8fafc", edgecolor="#94a3b8", linewidth=0.55, zorder=1)
        for seg, lbl, col, sz, alp, zo in cfg:
            s = sub[sub["policy_segment"] == seg]
            ax.scatter(s["repr_lon"], s["repr_lat"], s=sz, c=col, alpha=alp,
                       edgecolors="white" if seg in {"public_facility", "industrial_commercial"} else "none",
                       linewidths=0.35, label=f"{lbl} (n = {len(s):,})".replace(",", "."), zorder=zo)
        ax.legend(loc="lower left", frameon=True, facecolor="white", framealpha=0.94, fontsize=8.2)
        north(ax, 0.94, 0.92)
        frame(ax, wards)
        ax.set_title(f"{prov} (n = {len(sub):,} công trình eligible v2.1)".replace(",", "."), fontsize=10.5, fontweight="bold", pad=8)
        ax.set_xlabel("Kinh độ (°E)", fontsize=8.8); ax.set_ylabel("Vĩ độ (°N)", fontsize=8.8)
    fig.suptitle("Bản đồ 4: Công trình theo phân khúc chính sách 2026 tại TP.HCM và Đà Nẵng\n"
                 "(Công trình công theo Chỉ thị 10/CT-TTg; công nghiệp–thương mại theo NĐ 135/2024)", fontsize=12, fontweight="bold", y=0.98)
    oh = el[el["source"] == "osm_hcmc"]; od = el[el["source"] == "osm_danang"]
    fig.text(0.01, 0.01, f"{SRC_NOTE} Nhóm 'OSM thiếu tag' chiếm {100 * (oh['policy_segment'] == 'other_unknown').mean():.0f}% OSM TP.HCM và "
             f"{100 * (od['policy_segment'] == 'other_unknown').mean():.0f}% OSM Đà Nẵng vì OSM không gán tag building. "
             "Số liệu: bang_tong_hop_v2_1/policy_priority_summary_v2_1.csv.", fontsize=8, color="#475569")
    plt.tight_layout(rect=[0, 0.03, 1, 0.92])
    fig.savefig(MAPS_DIR / "map_04_policy_priority_v2_1.png", dpi=300)
    plt.close(fig)


def map_05_coverage(r, hcm, dn):
    el = r[r["eligible_for_portfolio_v2_1"]]
    fig, axes = plt.subplots(1, 2, figsize=(15.0, 7.4), dpi=300)
    vmax = float(el["building_coverage_250m_excl_self"].quantile(0.99))
    for ax, prov, wards in [(axes[0], HCM, hcm), (axes[1], DN, dn)]:
        sub = el[el["province"] == prov].sort_values("building_coverage_250m_excl_self")
        wards.plot(ax=ax, facecolor="#f8fafc", edgecolor="#94a3b8", linewidth=0.5, zorder=1)
        sc = ax.scatter(sub["repr_lon"], sub["repr_lat"], s=np.where(sub["source"] == "survey_wb", 30, 9),
                        c=sub["building_coverage_250m_excl_self"], cmap="magma_r", vmin=0, vmax=vmax,
                        edgecolors=np.where(sub["source"] == "survey_wb", "#0f172a", "none"), linewidths=0.4, zorder=3)
        cb = fig.colorbar(sc, ax=ax, shrink=0.72, pad=0.02)
        cb.set_label("Tỷ lệ diện tích footprint khác trong vùng đệm 250 m")
        north(ax, 0.94, 0.92)
        frame(ax, wards)
        ax.set_title(f"{prov}: trung vị {sub['building_coverage_250m_excl_self'].median():.3f}".replace(".", ","), fontsize=10.5, fontweight="bold", pad=8)
        ax.set_xlabel("Kinh độ (°E)", fontsize=8.8); ax.set_ylabel("Vĩ độ (°N)", fontsize=8.8)
    fig.suptitle("Bản đồ 5: Mật độ footprint 250 m theo công thức v2.1 (building_coverage_250m_excl_self)\n"
                 "Giao hình học với vùng đệm, hợp để loại chồng lấn, không tính chính công trình", fontsize=12, fontweight="bold", y=0.98)
    fig.text(0.01, 0.008, f"{SRC_NOTE} Viền đen = mái WB. Là mật độ footprint OSM đã số hóa (độ phủ OSM khác nhau theo khu), "
             "không phải mật độ xây dựng chính thức. Phương pháp: building_coverage_method_v2.md.", fontsize=8, color="#475569")
    plt.tight_layout(rect=[0, 0.05, 1, 0.92])
    fig.savefig(MAPS_DIR / "map_05_coverage_250m_v2_1.png", dpi=300)
    plt.close(fig)


def interactive(r, hcm, dn, grid, ws, old_city):
    wards = pd.concat([hcm[["ward_code", "name", "province_new", "geometry"]], dn[["ward_code", "name", "province_new", "geometry"]]], ignore_index=True)
    wards = gpd.GeoDataFrame(wards.merge(ws, on="ward_code", how="left"), geometry="geometry", crs=4326)
    wards["geometry"] = wards.geometry.simplify(0.00025, preserve_topology=True)
    wards["n_eligible"] = wards["n_eligible"].fillna(0).astype(int)
    wards["n_public"] = wards["n_public"].fillna(0).astype(int)
    wards["total_mwh"] = (wards["total_kwh_year_formula"].fillna(0) / 1000).round(1)
    wards["total_kwp"] = wards["total_kwp_formula"].fillna(0).round(1)
    wards_js = wards[["ward_code", "name", "province_new", "n_eligible", "n_public", "total_kwp", "total_mwh", "geometry"]].to_json()
    grid_js = grid[["raster_block_id", "province", "n_buildings", "n_eligible", "n_cv_groups", "mean_pvout", "total_mwh", "geometry"]].to_json()
    oldb = pd.concat([old_city[HCM], old_city[DN]])[["name", "geometry"]].copy()
    oldb["geometry"] = oldb.geometry.boundary.simplify(0.0003)
    old_js = gpd.GeoDataFrame(oldb, geometry="geometry", crs=4326).to_json()

    wb = r[r["source"] == "survey_wb"].copy()
    wb["geometry"] = wb.geometry.simplify(0.00003, preserve_topology=True)
    cols = ["building_id", "ward_name_new", "building_type", "policy_segment", "size_tier", "eligible_for_portfolio_v2_1",
            "surveyor_excluded", "survey_note_uncertain", "wb_ref150_geom_candidate", "wb_ref150_match_status", "roof_area_m2",
            "rectangularity", "footprint_orientation_deg", "pvout_daily", "building_coverage_250m_excl_self", "neighbor_count_250m",
            "cv_group_v2_1", "site_group", "potential_capacity_kwp_formula", "potential_generation_kwh_year_formula", "geometry"]
    for c in ["roof_area_m2", "rectangularity", "footprint_orientation_deg", "pvout_daily", "building_coverage_250m_excl_self",
              "potential_capacity_kwp_formula", "potential_generation_kwh_year_formula"]:
        wb[c] = wb[c].round(3)
    wb_js = wb[cols].to_json()
    osm = r[r["source"] != "survey_wb"]
    rec = [[t.building_id, t.source, t.ward_name_new, t.building_type, t.policy_segment, t.size_tier, t.osm_landuse_class,
            round(float(t.repr_lat), 5), round(float(t.repr_lon), 5), round(float(t.roof_area_m2), 1), round(float(t.rectangularity), 2),
            round(float(t.pvout_daily), 2), round(float(t.building_coverage_250m_excl_self), 3), int(t.neighbor_count_250m),
            t.cv_group_v2_1, round(float(t.potential_capacity_kwp_formula), 1),
            round(float(t.potential_generation_kwh_year_formula) / 1000, 2), bool(t.in_study_scope), t.scope_status]
           for t in osm.itertuples(index=False)]
    osm_js = json.dumps(rec, ensure_ascii=False, separators=(",", ":"))
    n_out = int((~r["in_study_scope"]).sum())
    n_oh, n_od = int((osm.source == "osm_hcmc").sum()), int((osm.source == "osm_danang").sum())

    html = """<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>Bản đồ tương tác v2.1 – buildings_v2_reviewed</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>
body{margin:0;font-family:'Segoe UI',Arial,sans-serif}#map{width:100vw;height:100vh}
.panel{position:fixed;top:12px;left:54px;z-index:1000;background:rgba(255,255,255,.96);padding:12px 14px;border-radius:10px;box-shadow:0 3px 14px rgba(0,0,0,.18);max-width:350px;font-size:13px}
.panel h3{margin:0 0 6px;font-size:14.5px;color:#0f172a}.btn-row{display:flex;gap:6px;margin:8px 0;flex-wrap:wrap}
.btn{padding:5px 10px;border:1px solid #cbd5e1;border-radius:6px;background:#f8fafc;cursor:pointer;font-size:12.5px;font-weight:600;color:#1e293b}
.btn.active{background:#1d4ed8;color:#fff;border-color:#1d4ed8}.legend{margin-top:8px;border-top:1px solid #e2e8f0;padding-top:8px;font-size:12px;line-height:1.65}
.dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px;vertical-align:middle}select{width:100%;padding:5px 8px;border-radius:6px;border:1px solid #cbd5e1;margin-top:4px}
.note{color:#475569;font-size:11.5px;margin-top:6px}
</style></head><body><div id="map"></div>
<div class="panel"><h3>Bản đồ v2.1 – <code>buildings_v2_reviewed</code></h3>
<div style="color:#475569;font-size:12px">TP.HCM (499 WB + __NOH__ OSM) &amp; Đà Nẵng (__NOD__ OSM); __NOUT__ công trình ngoài phạm vi (viền đen, đã loại)</div>
<div class="btn-row"><button class="btn active" id="btnHCM" onclick="flyCity('hcm')">TP. Hồ Chí Minh</button>
<button class="btn" id="btnDN" onclick="flyCity('dn')">Đà Nẵng</button><button class="btn" id="btnAll" onclick="flyCity('all')">Cả 2 TP</button></div>
<label style="font-weight:600;font-size:12px">Tô màu công trình theo:</label>
<select id="colorMode" onchange="recolorAll()"><option value="policy">Phân khúc chính sách 2026</option>
<option value="source">Nguồn dữ liệu (WB / 150 mái tham khảo / OSM)</option><option value="size">Quy mô diện tích</option>
<option value="coverage">Mật độ footprint 250 m (v2.1)</option></select>
<div class="legend" id="legendBox"></div>
<div class="note">Sản lượng/công suất là ước tính công thức. 150 mái tham khảo là ghép hình học, không phải ground truth. Cần Internet để tải nền bản đồ.</div></div>
<script>
const map=L.map('map',{preferCanvas:true}).setView([10.775,106.70],11);
const street=L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}',{attribution:'Esri World Street Map',maxZoom:19}).addTo(map);
const sat=L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',{attribution:'Esri World Imagery',maxZoom:19});
const wardsData=__WARDS__;const gridData=__GRID__;const oldData=__OLD__;const wbData=__WB__;const osmData=__OSM__;
const wardLayer=L.geoJSON(wardsData,{style:f=>({color:'#64748b',weight:1,fillColor:f.properties.n_eligible>0?'#bae6fd':'#e2e8f0',fillOpacity:.14}),
 onEachFeature:(f,l)=>{const p=f.properties;l.bindPopup(`<b>${p.name}</b> (${p.province_new})<br/>Mã phường mới: <code>${p.ward_code}</code><br/>Số công trình eligible v2.1: <b>${p.n_eligible}</b> (công trình công: ${p.n_public})<br/>Tổng công suất mẫu: <b>${p.total_kwp} kWp</b><br/>Tổng sản lượng mẫu: <b>${p.total_mwh} MWh/năm</b>`)}}).addTo(map);
const oldLayer=L.geoJSON(oldData,{style:{color:'#111827',weight:2.2}}).addTo(map);
const gridLayer=L.geoJSON(gridData,{style:{color:'#475569',weight:.85,dashArray:'4 4',fillOpacity:.03},
 onEachFeature:(f,l)=>{const p=f.properties;l.bindPopup(`<b>Khối CV v2.1:</b> <code>${p.raster_block_id}</code> (${p.province})<br/>Số công trình: <b>${p.n_buildings}</b> (eligible: ${p.n_eligible}); số nhóm cv_group_v2_1: ${p.n_cv_groups}<br/>PVOUT TB: <b>${p.mean_pvout}</b> kWh/kWp/ngày<br/>Tổng sản lượng mẫu: <b>${p.total_mwh}</b> MWh/năm`)}});
function covColor(v){return v>=.35?'#3b0f70':v>=.25?'#8c2981':v>=.15?'#de4968':v>=.07?'#fe9f6d':'#fcfdbf'}
function getColor(mode,i){
 if(mode==='policy'){if(i.segment==='public_facility')return'#dc2626';if(i.segment==='industrial_commercial')return'#f59e0b';if(i.segment==='residential')return'#0284c7';return'#94a3b8'}
 if(mode==='source'){if(i.source==='survey_wb'){if(!i.eligible)return'#dc2626';if(i.top150)return'#f59e0b';return'#059669'}return i.source==='osm_hcmc'?'#2563eb':'#7c3aed'}
 if(mode==='coverage')return covColor(i.cov);
 if(i.size==='xlarge_>=2000m2')return'#be123c';if(i.size==='large_500_2000m2')return'#7c3aed';if(i.size==='medium_100_500m2')return'#2563eb';return'#0ea5e9'}
function wbInfo(p){return{source:'survey_wb',segment:p.policy_segment,size:p.size_tier,eligible:p.eligible_for_portfolio_v2_1,top150:p.wb_ref150_geom_candidate,cov:p.building_coverage_250m_excl_self}}
function wbStyle(mode){return f=>{const p=f.properties;return{color:p.wb_ref150_geom_candidate?'#78350f':'#0f172a',weight:p.wb_ref150_geom_candidate?2.2:1,fillColor:getColor(mode,wbInfo(p)),fillOpacity:.72}}}
const wbLayer=L.geoJSON(wbData,{style:wbStyle('policy'),onEachFeature:(f,l)=>{const p=f.properties;l.bindPopup(
 `<b>${p.building_id}</b> (mái WB khảo sát, TP.HCM)<br/>Phường mới: ${p.ward_name_new}<br/>Loại: <b>${p.building_type}</b> | Chính sách: <code>${p.policy_segment}</code><br/>`+
 `Eligible v2.1: <b>${p.eligible_for_portfolio_v2_1}</b> | 150 mái tham khảo: <code>${p.wb_ref150_match_status}</code><br/>`+
 `Diện tích: <b>${p.roof_area_m2} m²</b> | Rectangularity: ${p.rectangularity} | Hướng footprint: ${p.footprint_orientation_deg}°<br/>`+
 `PVOUT: ${p.pvout_daily} kWh/kWp/ngày | Mật độ 250 m (v2.1): ${p.building_coverage_250m_excl_self} | Công trình khác trong 250 m: ${p.neighbor_count_250m}<br/>`+
 `Nhóm CV: <code>${p.cv_group_v2_1}</code> (cơ sở: ${p.site_group})<br/>Ước tính: <b>${p.potential_capacity_kwp_formula} kWp</b> | <b>${(p.potential_generation_kwh_year_formula/1000).toFixed(1)} MWh/năm</b>`)}}).addTo(map);
const markers=[];const gH=L.layerGroup(),gD=L.layerGroup(),gOut=L.layerGroup();const cr=L.canvas({padding:.5});
osmData.forEach(r=>{const info={source:r[1],segment:r[4],size:r[5],eligible:r[17],top150:false,cov:r[12]};const c=getColor('policy',info);
 const m=L.circleMarker([r[7],r[8]],{renderer:cr,radius:r[17]?4:7,color:r[17]?c:'#000',fillColor:c,fillOpacity:.72,weight:r[17]?.6:2.4});m._info=info;
 m.bindPopup(`<b>${r[0]}</b> (${r[1]}, footprint OSM)${r[17]?'':' – <b style="color:#b91c1c">NGOÀI PHẠM VI ('+r[18]+'), đã loại</b>'}<br/>Phường mới: ${r[2]}<br/>Loại: <b>${r[3]}</b> | Landuse OSM: <code>${r[6]}</code><br/>`+
 `Chính sách: <code>${r[4]}</code> | Quy mô: <code>${r[5]}</code><br/>Diện tích: <b>${r[9]} m²</b> | Rectangularity: ${r[10]}<br/>PVOUT: ${r[11]} kWh/kWp/ngày | Mật độ 250 m: ${r[12]} | Công trình khác 250 m: ${r[13]}<br/>`+
 `Nhóm CV: <code>${r[14]}</code><br/>Ước tính: <b>${r[15]} kWp</b> | <b>${r[16]} MWh/năm</b>`);
 markers.push(m);if(!r[17])m.addTo(gOut);else if(r[1]==='osm_hcmc')m.addTo(gH);else m.addTo(gD)});
gH.addTo(map);gD.addTo(map);gOut.addTo(map);
L.control.layers({'Bản đồ đường phố (Esri)':street,'Ảnh vệ tinh (Esri)':sat},{
 'Phường/xã mới trong phạm vi':wardLayer,'Ranh TP.HCM cũ / Đà Nẵng cũ (OSM)':oldLayer,'Khối CV v2.1 (raster 0,025°)':gridLayer,
 'Mái WB TP.HCM (499 đa giác)':wbLayer,'Footprint OSM TP.HCM':gH,'Footprint OSM Đà Nẵng':gD,'Ngoài phạm vi – đã loại':gOut},{collapsed:false}).addTo(map);
function updateLegend(mode){const b=document.getElementById('legendBox');const d=(c,t)=>`<div><span class="dot" style="background:${c}"></span>${t}</div>`;
 if(mode==='policy')b.innerHTML=d('#dc2626','Công trình công (Chỉ thị 10 / CV 7404)')+d('#f59e0b','Công nghiệp &amp; TM-DV (NĐ 135/2024)')+d('#0284c7','Nhà ở dân cư')+d('#94a3b8','Khác / OSM thiếu tag');
 else if(mode==='source')b.innerHTML=d('#f59e0b','Mái WB ghép 150 mái tham khảo')+d('#059669','Mái WB eligible khác')+d('#dc2626','Mái WB bị loại khi khảo sát')+d('#2563eb','OSM TP.HCM')+d('#7c3aed','OSM Đà Nẵng');
 else if(mode==='coverage')b.innerHTML=d('#3b0f70','≥ 0,35')+d('#8c2981','0,25–0,35')+d('#de4968','0,15–0,25')+d('#fe9f6d','0,07–0,15')+d('#fcfdbf','< 0,07');
 else b.innerHTML=d('#be123c','Rất lớn: ≥ 2.000 m²')+d('#7c3aed','Lớn: 500–2.000 m²')+d('#2563eb','Trung bình: 100–500 m²')+d('#0ea5e9','Nhỏ: 30–100 m²');
 b.innerHTML+=`<div><span class="dot" style="background:#fff;border:2px solid #000"></span>Ngoài phạm vi (đã loại)</div>`}
function recolorAll(){const mode=document.getElementById('colorMode').value;wbLayer.setStyle(wbStyle(mode));
 markers.forEach(m=>{const c=getColor(mode,m._info);m.setStyle({fillColor:c,color:m._info.eligible?c:'#000'})});updateLegend(mode)}
function flyCity(w){['btnHCM','btnDN','btnAll'].forEach(i=>document.getElementById(i).classList.remove('active'));
 if(w==='hcm'){document.getElementById('btnHCM').classList.add('active');map.setView([10.775,106.70],11)}
 else if(w==='dn'){document.getElementById('btnDN').classList.add('active');map.setView([16.055,108.18],11)}
 else{document.getElementById('btnAll').classList.add('active');map.fitBounds([[10.35,106.35],[16.25,108.35]])}}
updateLegend('policy');
</script></body></html>"""
    for k, v in {"__WARDS__": wards_js, "__GRID__": grid_js, "__OLD__": old_js, "__WB__": wb_js, "__OSM__": osm_js,
                 "__NOH__": f"{n_oh:,}".replace(",", "."), "__NOD__": f"{n_od:,}".replace(",", "."), "__NOUT__": str(n_out)}.items():
        html = html.replace(k, v)
    (MAPS_DIR / "ban_do_tuong_tac_v2_1.html").write_text(html, encoding="utf-8")


def gallery():
    cards = [("map_01_hcmc_overview_v2_1.png", "Bản đồ 1: Phạm vi TP.HCM, WB/OSM, 150 mái tham khảo, khối CV v2.1"),
             ("map_02_danang_overview_v2_1.png", "Bản đồ 2: Phạm vi Đà Nẵng, quy mô footprint OSM trên nền PVOUT khối CV v2.1"),
             ("map_03_ward_potential_choropleth_v2_1.png", "Bản đồ 3: Sản lượng tiềm năng ước tính theo phường/xã"),
             ("map_04_policy_priority_v2_1.png", "Bản đồ 4: Phân khúc chính sách 2026"),
             ("map_05_coverage_250m_v2_1.png", "Bản đồ 5: Mật độ footprint 250 m (công thức v2.1)")]
    body = "\n".join(f'<div class="card"><h2>{t}</h2><img src="{f}" alt="{t}"/></div>' for f, t in cards)
    html = f"""<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"/><title>Bộ bản đồ v2.1 – Task A</title>
<style>body{{font-family:'Segoe UI',Arial,sans-serif;margin:24px auto;max-width:1180px;background:#f8fafc;color:#0f172a;line-height:1.55}}
.header{{background:#1e3a5f;color:#fff;padding:20px 26px;border-radius:12px;margin-bottom:24px}}
.header a{{display:inline-block;margin-top:10px;background:#f59e0b;color:#0f172a;padding:8px 16px;border-radius:8px;text-decoration:none;font-weight:700}}
.card{{background:#fff;border-radius:12px;padding:18px 22px;margin-bottom:24px;box-shadow:0 2px 10px rgba(15,23,42,.08)}}
.card h2{{margin-top:0;font-size:18px;color:#1e3a5f}}.card img{{width:100%;border:1px solid #e2e8f0;border-radius:8px}}</style></head><body>
<div class="header"><h1 style="margin:0 0 6px">Bộ bản đồ v2.1 – <code>buildings_v2_reviewed</code></h1>
<div>Vẽ lại từ dữ liệu đã chốt sau khi sửa theo feedback Tuần 1–2 (thay bộ bản đồ Tuần 2).</div>
<a href="ban_do_tuong_tac_v2_1.html" target="_blank">Mở bản đồ tương tác &rarr;</a></div>
{body}</body></html>"""
    (MAPS_DIR / "xem_ban_do_v2_1.html").write_text(html, encoding="utf-8")


def main():
    t0 = time.time()
    r, hcm, dn, old_city = load_inputs()
    ws = ward_summary(r)
    grid = raster_block_grid(r)
    map_01_hcmc(r, hcm, grid, old_city)
    map_02_danang(r, dn, grid, old_city)
    map_03_choropleth(hcm, dn, ws, int(r["eligible_for_portfolio_v2_1"].sum()))
    map_04_policy(r, hcm, dn)
    map_05_coverage(r, hcm, dn)
    interactive(r, hcm, dn, grid, ws, old_city)
    gallery()
    print(f"Xong {len(list(MAPS_DIR.glob('*.png')))} PNG + 2 HTML trong {time.time() - t0:.0f}s -> {MAPS_DIR}")


if __name__ == "__main__":
    main()
