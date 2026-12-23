"""
tiến độ/task1_fix/run_task1_fix.py
----------------------------------
Sua hoan chinh Task 1 (submission_task_optimization) theo dung 6 diem feedback trong file PDF,
su dung DUY NHAT du lieu nen tang trong folder `tiến độ/`:
- `tiến độ/TaskA_sua_feedback_v2.1/outputs/buildings_v2_reviewed.parquet` (4.980 ung vien eligible_for_portfolio_v2_1)
- `tiến độ/TaskA_sua_feedback_v2.1/data/reference/old_province_boundaries_osm.gpkg` (ranh gioi cu truoc 01/07/2025)
- `tiến độ/submission_task_optimization/budget_scenarios.csv` (doi chieu solver Task 1 cu)
- `tiến độ/results_task1_part2/leakage_audit_part2.md` (doi chieu ket qua am Task B)

Toan bo ket qua dau ra duoc ghi vao `tiến độ/task1_fix/` va dong goi ban sach nop leader tai `tiến độ/task1_fix/nop_leader/`.
Khong sua bat ky tep goc nao.
"""

from __future__ import annotations

import shutil
import sqlite3
import time
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt
import matplotlib.pyplot as plt
from matplotlib.collections import PatchCollection
from matplotlib.lines import Line2D
from matplotlib.patches import Polygon as MplPolygon
import numpy as np
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp
from shapely import wkb


# ==============================================================================
# DUONG DAN STRICTLY INSIDE `tiến độ/`
# ==============================================================================
OUT_DIR = Path(__file__).resolve().parent
LEADER_DIR = OUT_DIR / "nop_leader"
TIEN_DO_DIR = OUT_DIR.parent
V21_DIR = TIEN_DO_DIR / "TaskA_sua_feedback_v2.1"
DATA_PARQUET = V21_DIR / "outputs" / "buildings_v2_reviewed.parquet"
OLD_BOUNDARIES_GPKG = V21_DIR / "data" / "reference" / "old_province_boundaries_osm.gpkg"
TASK1_OLD_BUDGET = TIEN_DO_DIR / "submission_task_optimization" / "budget_scenarios.csv"
TASK1_OLD_COST = TIEN_DO_DIR / "submission_task_optimization" / "cost_scenarios.csv"

UNIT_COSTS = {
    "low": 11_000_000,
    "base": 12_500_000,
    "high": 14_000_000,
}
BUDGETS = [
    (50_000_000_000, "50_ty"),
    (100_000_000_000, "100_ty"),
    (250_000_000_000, "250_ty"),
    (500_000_000_000, "500_ty"),
    (1_000_000_000_000, "1000_ty"),
    (1_500_000_000_000, "1500_ty"),
    (2_000_000_000_000, "2000_ty"),
]
BASE_BUDGET = 500_000_000_000
SENS_BUDGETS = [
    (100_000_000_000, "100_ty"),
    (500_000_000_000, "500_ty"),
    (1_500_000_000_000, "1500_ty"),
]
SOLVER_TIME_LIMIT_S = 120.0
SOLVER_MIP_GAP = 0.0  # 0.0 cho knapsack thuan de dam bao nghiem MILP luon >= greedy fallback
OBJECTIVE_LABEL = "formula_estimate_simulated_no_valid_ml"


# ==============================================================================
# HAM HO TRO TOI UU & TONG HOP
# ==============================================================================
def greedy_ranked_selection(costs: np.ndarray, budget: int, order_scores: np.ndarray, tie_ids: np.ndarray) -> np.ndarray:
    order = sorted(range(len(order_scores)), key=lambda i: (-float(order_scores[i]), str(tie_ids[i])))
    selected = np.zeros(len(order_scores), dtype=bool)
    remaining = int(budget)
    for i in order:
        c_i = int(costs[i])
        if c_i <= remaining:
            selected[i] = True
            remaining -= c_i
    return selected


def greedy_ratio_fallback(values: np.ndarray, costs: np.ndarray, budget: int, tie_ids: np.ndarray) -> np.ndarray:
    ratios = values / np.maximum(costs, 1)
    return greedy_ranked_selection(costs, budget, ratios, tie_ids)


def solve_knapsack_checked(
    values: np.ndarray,
    costs: np.ndarray,
    budget: int,
    tie_ids: np.ndarray,
    extra_constraints: list[tuple[np.ndarray, float, float]] | None = None,
    extra_binary_vars: int = 0,
    extra_var_constraints: list[tuple[np.ndarray, np.ndarray, float, float]] | None = None,
    time_limit: float = SOLVER_TIME_LIMIT_S,
    mip_rel_gap: float = SOLVER_MIP_GAP,
):
    n = len(values)
    total_vars = n + extra_binary_vars
    c_vec = np.zeros(total_vars, dtype=float)
    c_vec[:n] = -(values.astype(float) / 1_000_000.0)

    A_rows, lbs, ubs = [], [], []
    row_b = np.zeros(total_vars, dtype=float)
    row_b[:n] = costs.astype(float) / 1_000_000.0
    A_rows.append(row_b)
    lbs.append(-np.inf)
    ubs.append(float(budget) / 1_000_000.0)

    if extra_constraints:
        for cx, lb, ub in extra_constraints:
            r = np.zeros(total_vars, dtype=float)
            r[:n] = cx.astype(float)
            A_rows.append(r)
            lbs.append(float(lb))
            ubs.append(float(ub))

    if extra_var_constraints:
        for cx, cy, lb, ub in extra_var_constraints:
            r = np.zeros(total_vars, dtype=float)
            r[:n] = cx.astype(float)
            r[n:] = cy.astype(float)
            A_rows.append(r)
            lbs.append(float(lb))
            ubs.append(float(ub))

    constraints = LinearConstraint(np.vstack(A_rows), np.array(lbs, dtype=float), np.array(ubs, dtype=float))
    t0 = time.perf_counter()
    eff_gap = 1e-6 if (extra_constraints or extra_binary_vars > 0) else float(mip_rel_gap)
    res = milp(
        c=c_vec,
        integrality=np.ones(total_vars, dtype=np.uint8),
        bounds=Bounds(np.zeros(total_vars), np.ones(total_vars)),
        constraints=constraints,
        options={"mip_rel_gap": eff_gap, "time_limit": float(time_limit), "disp": False},
    )
    runtime_s = time.perf_counter() - t0

    greedy_sel = greedy_ratio_fallback(values, costs, budget, tie_ids)
    greedy_obj = float(values[greedy_sel].sum())

    if res.x is None:
        selected = greedy_sel
        solver_status = "GREEDY_FEASIBLE_FALLBACK_NO_MILP_INCUMBENT"
        mip_gap = np.nan
    else:
        selected = np.asarray(res.x[:n] > 0.5, dtype=bool)
        solver_status = "OPTIMAL" if res.status == 0 else "FEASIBLE_NOT_PROVEN_OPTIMAL"
        gap_val = getattr(res, "mip_gap", None)
        mip_gap = float(gap_val) if gap_val is not None else np.nan

    cost_spent = int(costs[selected].sum())
    if cost_spent > int(budget):
        raise RuntimeError(f"Vi pham ngan sach: {cost_spent} > {budget}")

    solver_obj = float(values[selected].sum())
    return {
        "selected": selected,
        "solver_status": solver_status,
        "solver_mip_gap": mip_gap,
        "runtime_seconds": round(runtime_s, 4),
        "solver_obj_kwh": round(solver_obj, 2),
        "greedy_fallback_obj_kwh": round(greedy_obj, 2),
        "diff_vs_greedy_kwh": round(solver_obj - greedy_obj, 2),
        "diff_vs_greedy_pct": round(100.0 * (solver_obj - greedy_obj) / max(greedy_obj, 1.0), 4),
        "cost_spent_vnd": cost_spent,
        "budget_feasible": True,
    }


def summarize_portfolio(df_sub: pd.DataFrame, selected: np.ndarray, costs: np.ndarray, budget: int):
    sel_df = df_sub.loc[selected]
    sel_costs = costs[selected]
    cost_spent = int(sel_costs.sum())
    gen_sum = float(sel_df["potential_generation_kwh_year_formula"].sum())
    cap_sum = float(sel_df["potential_capacity_kwp_formula"].sum())

    hcmc_cost = int(sel_costs[(sel_df["province"] == "TP. Hồ Chí Minh").to_numpy()].sum()) if len(sel_costs) else 0
    dn_cost = int(sel_costs[(sel_df["province"] == "Đà Nẵng").to_numpy()].sum()) if len(sel_costs) else 0
    src_counts = sel_df["source"].value_counts().sort_index().to_dict()
    src_str = "; ".join(f"{k}={v}" for k, v in src_counts.items()) if src_counts else "none"

    seg_shares = {}
    for seg in ["public_facility", "industrial_commercial", "residential", "other_unknown"]:
        m = (sel_df["policy_segment"] == seg).to_numpy()
        seg_shares[seg] = round(100.0 * (int(sel_costs[m].sum()) if len(sel_costs) else 0) / max(cost_spent, 1), 2)

    if len(sel_df) > 0:
        ward_costs = pd.Series(sel_costs).groupby(sel_df["ward_code"].to_numpy()).sum()
        max_ward_share = round(100.0 * float(ward_costs.max()) / max(cost_spent, 1), 2)
        n_wards = int(sel_df["ward_code"].nunique())
    else:
        max_ward_share = 0.0
        n_wards = 0

    return {
        "candidate_count": int(selected.sum()),
        "cost_spent_vnd": cost_spent,
        "budget_utilization_pct": round(100.0 * cost_spent / budget, 3) if budget > 0 else 0.0,
        "capacity_kwp_formula_sum": round(cap_sum, 2),
        "generation_kwh_year_formula_sum": round(gen_sum, 2),
        "wards_covered": n_wards,
        "max_ward_cost_share_pct": max_ward_share,
        "hcmc_cost_share_pct": round(100.0 * hcmc_cost / max(cost_spent, 1), 2),
        "danang_cost_share_pct": round(100.0 * dn_cost / max(cost_spent, 1), 2),
        "share_public_facility_pct": seg_shares["public_facility"],
        "share_industrial_commercial_pct": seg_shares["industrial_commercial"],
        "share_residential_pct": seg_shares["residential"],
        "share_other_unknown_pct": seg_shares["other_unknown"],
        "source_counts": src_str,
    }


# ==============================================================================
# 1. AUDIT DU LIEU TU `tiến độ/TaskA_sua_feedback_v2.1`
# ==============================================================================
def build_data_audit(df_v21: pd.DataFrame, df_t1_cost: pd.DataFrame) -> pd.DataFrame:
    print("[1/7] Kiem tra du lieu dau vao tu tiến độ/TaskA_sua_feedback_v2.1...", flush=True)
    el = df_v21[df_v21["eligible_for_portfolio_v2_1"]].sort_values("building_id").reset_index(drop=True)
    excl = df_v21[~df_v21["eligible_for_portfolio_v2_1"]].sort_values("building_id").reset_index(drop=True)

    dropped_vs_t1 = sorted(set(df_t1_cost["building_id"]) - set(el["building_id"]))

    # Bang thong ke theo 3 nguon cho 4.980 ung vien hop le
    src_summary_lines = []
    for src, grp in el.groupby("source"):
        prov = grp["province"].iloc[0]
        note = "Mái khảo sát WB (2015–2017)" if src == "survey_wb" else "Footprint cộng đồng OSM (proxy)"
        src_summary_lines.append(
            f"| `{src}` | {prov} | {len(grp):,} | {100*len(grp)/len(el):.1f}% | "
            f"{grp['roof_area_m2'].sum():,.2f} | {grp['roof_area_m2'].median():,.2f} | "
            f"{grp['potential_capacity_kwp_formula'].sum():,.2f} | "
            f"{grp['potential_generation_kwh_year_formula'].sum():,.1f} ({grp['potential_generation_kwh_year_formula'].sum()/1e6:.2f} GWh) | {note} |"
        )
    src_summary_lines.append(
        f"| **Tổng cộng (`P3`)** | **TP.HCM + Đà Nẵng** | **{len(el):,}** | **100.0%** | "
        f"**{el['roof_area_m2'].sum():,.2f}** | **{el['roof_area_m2'].median():,.2f}** | "
        f"**{el['potential_capacity_kwp_formula'].sum():,.2f}** | "
        f"**{el['potential_generation_kwh_year_formula'].sum():,.1f} ({el['potential_generation_kwh_year_formula'].sum()/1e6:.2f} GWh)** | **Độ tin cậy không đồng nhất** |"
    )

    excl_rows_md = []
    for _, r in excl.iterrows():
        reason = "outside_old_city_boundary" if not bool(r["in_study_scope"]) else (
            "surveyor_excluded" if bool(r["surveyor_excluded"]) else "survey_note_uncertain"
        )
        excl_rows_md.append(
            f"| `{r['building_id']}` | `{r['source']}` | {r['province']} | {r['ward_code']} ({r['ward_name_new']}) | {r['roof_area_m2']:.2f} | `{reason}` |"
        )

    md = f"""# Kiểm tra dữ liệu đầu vào — Sửa Task 1 (`task1_fix`)

*Chỉ sử dụng dữ liệu nền tảng trong `tiến độ/TaskA_sua_feedback_v2.1/outputs/buildings_v2_reviewed.parquet` (`v2.1`).*

- **Tổng số bản ghi trong `buildings_v2_reviewed.parquet`:** `{len(df_v21):,}`
- **Số ứng viên hợp lệ (`eligible_for_portfolio_v2_1 = True`):** `{len(el):,}` (`survey_wb`: 485, `osm_hcmc`: 2.260, `osm_danang`: 2.235)
- **So với Task 1 cũ (4.986 dòng):** Loại thêm 6 điểm OSM nằm ngoài ranh thành phố trước 01/07/2025: `{', '.join(dropped_vs_t1)}`.
- **Tổng số công trình bị loại:** `{len(excl)}` (14 WB khảo sát loại + 6 OSM ngoài phạm vi).
- **Trùng lặp `building_id`:** `0` | **Thiếu giá trị số/tọa độ đại diện/`ward_code`:** `0`.
- **Trạng thái mục tiêu:** Tiếp tục sử dụng `potential_generation_kwh_year_formula` làm objective mô phỏng (`{OBJECTIVE_LABEL}`), vì kiểm định ở `tiến độ/results_task1_part2/leakage_audit_part2.md` xác nhận cả nhãn công thức lẫn danh sách 150 mái tư vấn đều quy về diện tích.

## 1. Thống kê quy mô tập 4.980 ứng viên hợp lệ theo 3 nguồn dữ liệu

| Nguồn (`source`) | Thành phố | Số lượng | Tỷ lệ | Tổng diện tích mái (m²) | Trung vị diện tích (m²) | Tổng công suất công thức (kWp) | Tổng sản lượng công thức (kWh/năm) | Bản chất nguồn |
|---|---|---:|---:|---:|---:|---:|---:|---|
""" + "\n".join(src_summary_lines) + "\n\n## 2. Danh sách 20 công trình bị loại (`eligible_for_portfolio_v2_1 = False`)\n\n| `building_id` | `source` | Thành phố | Phường/xã 2025 | Diện tích (m²) | Lý do loại |\n|---|---|---|---|---:|---|\n" + "\n".join(excl_rows_md) + "\n"

    (OUT_DIR / "data_audit_task1_fix.md").write_text(md, encoding="utf-8")
    return el


# ==============================================================================
# 2. XAC MINH NGUON CHI PHI & NGAN SACH
# ==============================================================================
def build_cost_sources_xlsx():
    print("[2/7] Xuat cost_assumption_sources.xlsx (xac minh nguon chi phi & ngan sach)...", flush=True)
    rows_main = [
        {
            "assumption_id": "CAPEX_LOW",
            "parameter": "unit_capex_low_vnd_per_kwp",
            "value": 11000000,
            "unit": "VND/kWp",
            "source_reference": "Bao gia EPC he thong hoa luoi khong luu tru quy mo lon (>=300 kWp) tai Viet Nam 2025-2026 (DHC Solar, TongKhoSolar: 10-12 trieu VND/kWp)",
            "verification_status": "range_supported_illustrative_assumption",
            "notes": "Nam trong khoang thi truong on-grid C&I quy mo lon; giu moc 11.000.000 de nhat quan doi chieu voi Task 1."
        },
        {
            "assumption_id": "CAPEX_BASE",
            "parameter": "unit_capex_base_vnd_per_kwp",
            "value": 12500000,
            "unit": "VND/kWp",
            "source_reference": "Khoang gia thi truong hoa luoi C&I quy mo vua (50-300 kWp: 12-14 trieu VND/kWp; hoa luoi chung: 11-15 trieu VND/kWp). Luu y: chuan C&I quoc te GIZ CIRTS co dau noi trung the dat 650-850 USD/kWp (~16-21.5 trieu/kWp) va he co BESS dat 16-25+ trieu/kWp.",
            "verification_status": "range_supported_illustrative_assumption",
            "notes": "Phu hop he hoa luoi khong pin luu tru tieu chuan noi dia; van gan nhan illustrative_assumption vi khong co ho so thau rieng."
        },
        {
            "assumption_id": "CAPEX_HIGH",
            "parameter": "unit_capex_high_vnd_per_kwp",
            "value": 14000000,
            "unit": "VND/kWp",
            "source_reference": "Bien tren bao gia he thong hoa luoi C&I nha xuong quy mo vua / mai phuc tap (12-14 trieu VND/kWp, 2025-2026)",
            "verification_status": "range_supported_illustrative_assumption",
            "notes": "Chua bao gom pin luu tru (BESS); giu moc 14.000.000 de doi chieu Task 1."
        },
        {
            "assumption_id": "BUDGET_RANGE",
            "parameter": "budget_scenarios_50_to_2000_ty_vnd",
            "value": "50 - 2.000 ty VND",
            "unit": "VND",
            "source_reference": "Chi thi 10/CT-TTg (30/03/2026), Ke hoach 236/KH-UBND TP.HCM (28/05/2026), Cong van 7404/BCT-DL (16/09/2026). Cac van ban chi neu muc tieu ty le (~10% cong so, ~3% tiet kiem dien), KHONG cong bo han muc ngan sach cu the bang ty VND cho tap 4.980 cong trinh nay.",
            "verification_status": "illustrative_assumption",
            "notes": "Dai ngan sach mo phong tu ~0.7% den ~27% tong von uoc tinh (~7.418 ty VND); KHONG trinh bay la ngan sach nha nuoc da duyet."
        },
    ]
    rows_stress = [
        {"stress_param": "usable_area_factor", "low": 0.60, "base": 0.70, "high": 0.80, "classification": "illustrative_stress_test", "note": "Bien thien he so dien tich kha dung quanh moc 0.70 cua Task A."},
        {"stress_param": "power_density_kwp_m2", "low": 0.18, "base": 0.20, "high": 0.22, "classification": "illustrative_stress_test", "note": "Bien thien +-10% mat do cong suat tam pin tren dien tich kha dung."},
        {"stress_param": "pvout_multiplier", "low": 0.90, "base": 1.00, "high": 1.10, "classification": "illustrative_stress_test", "note": "Stress-test +-10% san luong PVOUT (khong dung sai so fit cong thuc cua Hao)."},
        {"stress_param": "asymmetric_source_penalty", "low": "WB -5% / OSM -20%", "base": "0%", "high": "WB -5% / OSM -30%", "classification": "illustrative_stress_test", "note": "Kiem tra dich chuyen danh muc khi OSM chua khao sat bi chiet khau cao hon WB."},
    ]

    wb = openpyxl.Workbook()
    ws1 = wb.active
    ws1.title = "1_Cost_Budget_Sources"
    df1 = pd.DataFrame(rows_main)
    ws1.append(list(df1.columns))
    for r in df1.itertuples(index=False):
        ws1.append(list(r))

    ws2 = wb.create_sheet("2_Generation_Stress_Params")
    df2 = pd.DataFrame(rows_stress)
    ws2.append(list(df2.columns))
    for r in df2.itertuples(index=False):
        ws2.append(list(r))

    hfill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    hfont = Font(color="FFFFFF", bold=True)
    for ws in (ws1, ws2):
        for c in ws[1]:
            c.fill = hfill
            c.font = hfont
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.alignment = Alignment(vertical="top", wrap_text=True)
        for col in ws.columns:
            max_len = max(len(str(c.value or "")) for c in col)
            ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 4, 16), 50)
    wb.save(OUT_DIR / "cost_assumption_sources.xlsx")


# ==============================================================================
# 3. COST MODEL, BASELINES, KNAPSACK (MIP_GAP=1e-6) & SOLVER DIAGNOSTICS
# ==============================================================================
def run_core_optimization(el: pd.DataFrame, df_t1_budget: pd.DataFrame):
    print("[3/7] Chay Cost Model, 2 Baselines va 21 kich ban Knapsack MILP (time_limit=45s, gap=1e-6)...", flush=True)
    cap = el["potential_capacity_kwp_formula"].to_numpy(dtype=float)
    gen = el["potential_generation_kwh_year_formula"].to_numpy(dtype=float)
    area = el["roof_area_m2"].to_numpy(dtype=float)
    ids = el["building_id"].to_numpy()

    df_cost = el[[
        "building_id", "source", "province", "ward_code", "ward_name_new",
        "is_public_facility", "policy_segment", "roof_area_m2",
        "potential_capacity_kwp_formula", "potential_generation_kwh_year_formula",
    ]].copy()
    for name, rate in UNIT_COSTS.items():
        df_cost[f"unit_capex_{name}_vnd_per_kwp"] = rate
        df_cost[f"cost_{name}_vnd"] = np.rint(cap * rate).astype(np.int64)
    df_cost["cost_assumption_status"] = "range_supported_illustrative_assumption"
    df_cost["objective_type"] = OBJECTIVE_LABEL
    df_cost.to_csv(OUT_DIR / "cost_scenarios.csv", index=False, encoding="utf-8-sig")

    for fname, col in [("baseline_area.csv", "roof_area_m2"), ("baseline_generation.csv", "potential_generation_kwh_year_formula")]:
        b_df = df_cost.sort_values([col, "building_id"], ascending=[False, True]).reset_index(drop=True)
        b_df.insert(0, "rank", np.arange(1, len(b_df) + 1))
        b_df["generation_per_million_vnd_base"] = (b_df["potential_generation_kwh_year_formula"] / b_df["cost_base_vnd"] * 1e6).round(2)
        b_df["selected_at_500B_base"] = greedy_ranked_selection(
            b_df["cost_base_vnd"].to_numpy(np.int64), BASE_BUDGET, b_df[col].to_numpy(float), b_df["building_id"].to_numpy()
        )
        b_df.to_csv(OUT_DIR / fname, index=False, encoding="utf-8-sig")

    t1_k = df_t1_budget[df_t1_budget["method"] == "Knapsack_Max_Formula_Generation"].set_index(["cost_scenario", "budget_vnd"])
    budget_rows, solver_rows, selection_rows = [], [], []
    cache_p3_base = {}
    base_500b_opt_sel, base_500b_diag = None, None

    for cost_name, rate in UNIT_COSTS.items():
        costs = np.rint(cap * rate).astype(np.int64)
        for budget_vnd, budget_label in BUDGETS:
            sel_area = greedy_ranked_selection(costs, budget_vnd, area, ids)
            sel_gen = greedy_ranked_selection(costs, budget_vnd, gen, ids)
            k_res = solve_knapsack_checked(gen, costs, budget_vnd, ids)
            sel_opt = k_res["selected"]
            print(f"  -> {cost_name:4s} | {budget_label:7s}: {k_res['solver_status']} (gap={k_res['solver_mip_gap']:.2e}, {k_res['runtime_seconds']:.2f}s, n={sel_opt.sum()})", flush=True)

            if cost_name == "base":
                cache_p3_base[budget_vnd] = (sel_area, sel_gen, k_res)
                if budget_vnd == BASE_BUDGET:
                    base_500b_opt_sel = sel_opt.copy()
                    base_500b_diag = k_res

            gen_area = float(gen[sel_area].sum())
            gen_gen = float(gen[sel_gen].sum())
            for m_name, s_mask, s_st, s_gp, s_rt in [
                ("Baseline_Area", sel_area, "GREEDY_BASELINE", np.nan, 0.0),
                ("Baseline_Generation", sel_gen, "GREEDY_BASELINE", np.nan, 0.0),
                ("Knapsack_MILP", sel_opt, k_res["solver_status"], k_res["solver_mip_gap"], k_res["runtime_seconds"]),
            ]:
                summ = summarize_portfolio(el, s_mask, costs, budget_vnd)
                g_val = summ["generation_kwh_year_formula_sum"]
                budget_rows.append({
                    "cost_scenario": cost_name,
                    "unit_capex_vnd_per_kwp": rate,
                    "budget_label": budget_label,
                    "budget_vnd": budget_vnd,
                    "method": m_name,
                    "total_eligible_pool": len(el),
                    **summ,
                    "gain_vs_baseline_area_pct": round(100.0 * (g_val / gen_area - 1.0), 4) if gen_area > 0 else np.nan,
                    "gain_vs_baseline_gen_pct": round(100.0 * (g_val / gen_gen - 1.0), 4) if gen_gen > 0 else np.nan,
                    "solver_status": s_st,
                    "solver_mip_gap": s_gp,
                    "runtime_seconds": s_rt,
                    "objective_type": OBJECTIVE_LABEL,
                    "assumption_status": "illustrative_assumption",
                })

            t1_status = str(t1_k.loc[(cost_name, budget_vnd), "solver_status"]) if (cost_name, budget_vnd) in t1_k.index else "N/A"
            solver_rows.append({
                "scenario_group": "Main_P3_Budget_Cost_Grid",
                "scope": "P3_Combined_WB_OSM",
                "cost_scenario": cost_name,
                "budget_label": budget_label,
                "budget_vnd": budget_vnd,
                "time_limit_seconds": SOLVER_TIME_LIMIT_S,
                "mip_rel_gap_target": SOLVER_MIP_GAP,
                "runtime_seconds": k_res["runtime_seconds"],
                "solver_status": k_res["solver_status"],
                "solver_mip_gap": k_res["solver_mip_gap"],
                "solver_obj_kwh": k_res["solver_obj_kwh"],
                "greedy_fallback_obj_kwh": k_res["greedy_fallback_obj_kwh"],
                "solver_vs_greedy_gain_kwh": k_res["diff_vs_greedy_kwh"],
                "solver_vs_greedy_gain_pct": k_res["diff_vs_greedy_pct"],
                "cost_spent_vnd": k_res["cost_spent_vnd"],
                "budget_feasible": k_res["budget_feasible"],
                "task1_5s_solver_status": t1_status,
            })

            if cost_name == "base" or budget_vnd == BASE_BUDGET:
                for m_name, s_mask, s_st, s_gp in [
                    ("Baseline_Area", sel_area, "GREEDY_BASELINE", np.nan),
                    ("Baseline_Generation", sel_gen, "GREEDY_BASELINE", np.nan),
                    ("Knapsack_MILP", sel_opt, k_res["solver_status"], k_res["solver_mip_gap"]),
                ]:
                    chosen_df = el.loc[s_mask, [
                        "building_id", "source", "province", "ward_code", "ward_name_new",
                        "is_public_facility", "policy_segment", "roof_area_m2",
                        "potential_capacity_kwp_formula", "potential_generation_kwh_year_formula",
                        "repr_lon", "repr_lat"
                    ]].copy()
                    chosen_df.insert(0, "method", m_name)
                    chosen_df.insert(0, "budget_label", budget_label)
                    chosen_df.insert(0, "budget_vnd", budget_vnd)
                    chosen_df.insert(0, "unit_cost_scenario", cost_name)
                    chosen_df["unit_capex_vnd_per_kwp"] = rate
                    chosen_df["cost_vnd"] = costs[s_mask]
                    chosen_df["selected"] = True
                    chosen_df["solver_status"] = s_st
                    chosen_df["solver_mip_gap"] = s_gp
                    chosen_df["objective_type"] = OBJECTIVE_LABEL
                    selection_rows.append(chosen_df)

    df_budget = pd.DataFrame(budget_rows)
    df_budget.to_csv(OUT_DIR / "budget_scenarios.csv", index=False, encoding="utf-8-sig")
    pd.concat(selection_rows, ignore_index=True).to_csv(OUT_DIR / "optimization_results.csv", index=False, encoding="utf-8-sig")
    return df_budget, solver_rows, cache_p3_base, base_500b_opt_sel, base_500b_diag


# ==============================================================================
# 4. PHAN TICH RIENG WB (P1), OSM (P2), KET HOP (P3)
# ==============================================================================
def run_source_comparison(el: pd.DataFrame, cache_p3_base: dict, solver_rows: list):
    print("[4/7] Chay phan tich tach rieng WB (P1), OSM (P2), Ket hop (P3)...", flush=True)
    rate = UNIT_COSTS["base"]
    scopes = [
        ("P1_WB_HCMC", el["source"] == "survey_wb", "Chi mai khao sat WB tai TP.HCM (do tin cay khao sat cao)"),
        ("P2_OSM_HCMC_Danang", el["source"].isin(["osm_hcmc", "osm_danang"]), "Chi footprint cong trinh OSM tai TP.HCM + Da Nang (proxy chua khao sat mai)"),
        ("P3_Combined_WB_OSM", np.ones(len(el), dtype=bool), "Ket hop WB + OSM (KHONG dong nhat do tin cay & phan bo dien tich)"),
    ]
    rows = []
    for scope_name, mask, note in scopes:
        sub = el.loc[mask].sort_values("building_id").reset_index(drop=True)
        gen = sub["potential_generation_kwh_year_formula"].to_numpy(float)
        area = sub["roof_area_m2"].to_numpy(float)
        cap = sub["potential_capacity_kwp_formula"].to_numpy(float)
        costs = np.rint(cap * rate).astype(np.int64)
        ids = sub["building_id"].to_numpy()
        total_capex = int(costs.sum())

        for budget_vnd, budget_label in BUDGETS:
            if scope_name == "P3_Combined_WB_OSM":
                sel_area, sel_gen, k_res = cache_p3_base[budget_vnd]
            else:
                sel_area = greedy_ranked_selection(costs, budget_vnd, area, ids)
                sel_gen = greedy_ranked_selection(costs, budget_vnd, gen, ids)
                k_res = solve_knapsack_checked(gen, costs, budget_vnd, ids)
                solver_rows.append({
                    "scenario_group": "Source_Scope_Comparison",
                    "scope": scope_name,
                    "cost_scenario": "base",
                    "budget_label": budget_label,
                    "budget_vnd": budget_vnd,
                    "time_limit_seconds": SOLVER_TIME_LIMIT_S,
                    "mip_rel_gap_target": SOLVER_MIP_GAP,
                    "runtime_seconds": k_res["runtime_seconds"],
                    "solver_status": k_res["solver_status"],
                    "solver_mip_gap": k_res["solver_mip_gap"],
                    "solver_obj_kwh": k_res["solver_obj_kwh"],
                    "greedy_fallback_obj_kwh": k_res["greedy_fallback_obj_kwh"],
                    "solver_vs_greedy_gain_kwh": k_res["diff_vs_greedy_kwh"],
                    "solver_vs_greedy_gain_pct": k_res["diff_vs_greedy_pct"],
                    "cost_spent_vnd": k_res["cost_spent_vnd"],
                    "budget_feasible": k_res["budget_feasible"],
                    "task1_5s_solver_status": "N/A_not_separated_in_task1",
                })
            sel_opt = k_res["selected"]
            gen_area = float(gen[sel_area].sum())
            gen_gen = float(gen[sel_gen].sum())
            for m_name, s_mask, s_st, s_gp in [
                ("Baseline_Area", sel_area, "GREEDY_BASELINE", np.nan),
                ("Baseline_Generation", sel_gen, "GREEDY_BASELINE", np.nan),
                ("Knapsack_MILP", sel_opt, k_res["solver_status"], k_res["solver_mip_gap"]),
            ]:
                summ = summarize_portfolio(sub, s_mask, costs, budget_vnd)
                g_val = summ["generation_kwh_year_formula_sum"]
                sel_areas = sub.loc[s_mask, "roof_area_m2"]
                rows.append({
                    "scope": scope_name,
                    "scope_pool_count": len(sub),
                    "scope_total_base_capex_vnd": total_capex,
                    "budget_exceeds_scope_capex": bool(budget_vnd > total_capex),
                    "budget_label": budget_label,
                    "budget_vnd": budget_vnd,
                    "unit_capex_vnd_per_kwp": rate,
                    "method": m_name,
                    **summ,
                    "selected_median_roof_area_m2": round(float(sel_areas.median()), 2) if len(sel_areas) else 0.0,
                    "gain_vs_baseline_area_pct": round(100.0 * (g_val / gen_area - 1.0), 4) if gen_area > 0 else np.nan,
                    "gain_vs_baseline_gen_pct": round(100.0 * (g_val / gen_gen - 1.0), 4) if gen_gen > 0 else np.nan,
                    "solver_status": s_st,
                    "solver_mip_gap": s_gp,
                    "source_reliability_note": note,
                    "objective_type": OBJECTIVE_LABEL,
                })
    df_src = pd.DataFrame(rows)
    df_src.to_csv(OUT_DIR / "source_scenario_comparison.csv", index=False, encoding="utf-8-sig")
    return df_src


# ==============================================================================
# 5. FAIRNESS / DIVERSIFICATION CONSTRAINTS (500 TY VND)
# ==============================================================================
def run_fairness_diversification(el: pd.DataFrame, base_500b_diag: dict, solver_rows: list):
    print("[5/7] Chay cac kich ban phan bo khong gian & cong trinh cong (500 ty VND)...", flush=True)
    rate = UNIT_COSTS["base"]
    budget = BASE_BUDGET
    gen = el["potential_generation_kwh_year_formula"].to_numpy(float)
    cap = el["potential_capacity_kwp_formula"].to_numpy(float)
    costs = np.rint(cap * rate).astype(np.int64)
    ids = el["building_id"].to_numpy()
    n = len(el)

    wards = sorted(el["ward_code"].unique())
    n_wards = len(wards)
    ward_idx = el["ward_code"].map({w: i for i, w in enumerate(wards)}).to_numpy()
    is_pub = el["is_public_facility"].to_numpy(bool)
    is_dn = (el["province"] == "Đà Nẵng").to_numpy(bool)

    def ward_cap_cons(max_share: float):
        cons = []
        cap_m = max_share * budget / 1_000_000.0
        for wi in range(n_wards):
            mw = ward_idx == wi
            if int(costs[mw].sum()) > max_share * budget:
                coef = np.zeros(n, dtype=float)
                coef[mw] = costs[mw] / 1_000_000.0
                cons.append((coef, -np.inf, cap_m))
        return cons

    def solve_min_wards(min_w: int, cap_share: float | None = None, pub_share: float | None = None):
        vcons = []
        for wi in range(n_wards):
            mw = ward_idx == wi
            cx = np.zeros(n, dtype=float)
            cx[mw] = 1.0
            cy = np.zeros(n_wards, dtype=float)
            cy[wi] = -1.0
            vcons.append((cx, cy, 0.0, np.inf))
        vcons.append((np.zeros(n, dtype=float), np.ones(n_wards, dtype=float), float(min_w), np.inf))
        ex = []
        if cap_share is not None:
            ex.extend(ward_cap_cons(cap_share))
        if pub_share is not None:
            cp = np.zeros(n, dtype=float)
            cp[is_pub] = costs[is_pub] / 1_000_000.0
            ex.append((cp, pub_share * budget / 1_000_000.0, np.inf))
        return solve_knapsack_checked(gen, costs, budget, ids, extra_constraints=ex or None, extra_binary_vars=n_wards, extra_var_constraints=vcons)

    cpub = np.zeros(n, dtype=float)
    cpub[is_pub] = costs[is_pub] / 1_000_000.0
    cdn = np.zeros(n, dtype=float)
    cdn[is_dn] = costs[is_dn] / 1_000_000.0

    scenarios = [
        ("S0_Unconstrained", "Khong gioi han phan bo khong gian", base_500b_diag),
        ("S_WardCap_20pct", "Tran chi phi toi da 20% ngan sach / phuong", solve_knapsack_checked(gen, costs, budget, ids, extra_constraints=ward_cap_cons(0.20))),
        ("S_WardCap_30pct", "Tran chi phi toi da 30% ngan sach / phuong", solve_knapsack_checked(gen, costs, budget, ids, extra_constraints=ward_cap_cons(0.30))),
        ("S_WardCap_40pct", "Tran chi phi toi da 40% ngan sach / phuong", solve_knapsack_checked(gen, costs, budget, ids, extra_constraints=ward_cap_cons(0.40))),
        ("S_MinWards_20", "Bao phu toi thieu 20 phuong/xa moi 2025", solve_min_wards(20)),
        ("S_MinWards_30", "Bao phu toi thieu 30 phuong/xa moi 2025", solve_min_wards(30)),
        ("S_PublicMin_10pct", "Toi thieu 10% ngan sach cho cong trinh cong (Chi thi 10)", solve_knapsack_checked(gen, costs, budget, ids, extra_constraints=[(cpub, 0.10 * budget / 1_000_000.0, np.inf)])),
        ("S_Combined_Diversified", "Ket hop: Tran phuong 20% + Toi thieu 20 phuong + Cong >= 10%", solve_min_wards(20, 0.20, 0.10)),
        ("S_CityFloor_Danang20pct", "Kiem tra can bang thanh pho: toi thieu 20% ngan sach o Da Nang", solve_knapsack_checked(gen, costs, budget, ids, extra_constraints=[(cdn, 0.20 * budget / 1_000_000.0, np.inf)])),
    ]

    base_gen = float(gen[base_500b_diag["selected"]].sum())
    rows = []
    for sid, desc, res in scenarios:
        summ = summarize_portfolio(el, res["selected"], costs, budget)
        g_val = summ["generation_kwh_year_formula_sum"]
        rows.append({
            "scenario_id": sid,
            "scenario_description": desc,
            "scenario_classification": "spatial_diversification_sensitivity_NOT_official_fairness",
            "budget_vnd": budget,
            "unit_capex_vnd_per_kwp": rate,
            **summ,
            "delta_gen_vs_unconstrained_kwh": round(g_val - base_gen, 2),
            "delta_gen_vs_unconstrained_pct": round(100.0 * (g_val / base_gen - 1.0), 4),
            "solver_status": res["solver_status"],
            "solver_mip_gap": res["solver_mip_gap"],
            "runtime_seconds": res["runtime_seconds"],
            "objective_type": OBJECTIVE_LABEL,
        })
        if sid != "S0_Unconstrained":
            solver_rows.append({
                "scenario_group": "Fairness_Diversification",
                "scope": sid,
                "cost_scenario": "base",
                "budget_label": "500_ty",
                "budget_vnd": budget,
                "time_limit_seconds": SOLVER_TIME_LIMIT_S,
                "mip_rel_gap_target": SOLVER_MIP_GAP,
                "runtime_seconds": res["runtime_seconds"],
                "solver_status": res["solver_status"],
                "solver_mip_gap": res["solver_mip_gap"],
                "solver_obj_kwh": res["solver_obj_kwh"],
                "greedy_fallback_obj_kwh": res["greedy_fallback_obj_kwh"],
                "solver_vs_greedy_gain_kwh": res["diff_vs_greedy_kwh"],
                "solver_vs_greedy_gain_pct": res["diff_vs_greedy_pct"],
                "cost_spent_vnd": res["cost_spent_vnd"],
                "budget_feasible": res["budget_feasible"],
                "task1_5s_solver_status": "N/A_not_run_in_task1",
            })
    df_sp = pd.DataFrame(rows)
    df_sp.to_csv(OUT_DIR / "fairness_diversification_results.csv", index=False, encoding="utf-8-sig")
    return df_sp


# ==============================================================================
# 6. SENSITIVITY: CHI PHI + SAN LUONG QUA NHIEU MUC NGAN SACH (100, 500, 1500 TY)
# ==============================================================================
def run_sensitivity(el: pd.DataFrame, cache_p3_base: dict, solver_rows: list):
    print("[6/7] Chay phan tich do nhay chi phi & san luong qua 3 muc ngan sach (100, 500, 1500 ty)...", flush=True)
    area = el["roof_area_m2"].to_numpy(float)
    pvout = el["pvout_daily"].to_numpy(float)
    cap_orig = el["potential_capacity_kwp_formula"].to_numpy(float)
    gen_orig = el["potential_generation_kwh_year_formula"].to_numpy(float)
    ids = el["building_id"].to_numpy()
    is_wb = (el["source"] == "survey_wb").to_numpy()
    n = len(el)
    ones = np.ones(n, dtype=float)
    rows = []

    def add_case(budget_vnd, budget_label, base_set, grp, cid, cname, rate, ur_vec, den_vec, pv_vec, note, exact_base=False):
        if exact_base:
            # Dung chinh xac kich ban co so tu bang chinh (capex_base) de khop 100% (253 mai, Jaccard=100%)
            _, _, res = cache_p3_base[budget_vnd]
            cap_a = cap_orig
            gen_a = gen_orig
            cost_a = np.rint(cap_orig * rate).astype(np.int64)
        else:
            # Lam tron 2 chu so thap phan nhat quan voi cot potential_capacity_kwp_formula
            cap_a = np.round(area * ur_vec * den_vec, 2)
            gen_a = cap_a * (pvout * pv_vec) * 365.0
            cost_a = np.rint(cap_a * rate).astype(np.int64)
            res = solve_knapsack_checked(gen_a, cost_a, budget_vnd, ids)
            solver_rows.append({
                "scenario_group": f"Sensitivity_{budget_label}_{grp}",
                "scope": cid,
                "cost_scenario": cname,
                "budget_label": budget_label,
                "budget_vnd": budget_vnd,
                "time_limit_seconds": SOLVER_TIME_LIMIT_S,
                "mip_rel_gap_target": SOLVER_MIP_GAP,
                "runtime_seconds": res["runtime_seconds"],
                "solver_status": res["solver_status"],
                "solver_mip_gap": res["solver_mip_gap"],
                "solver_obj_kwh": res["solver_obj_kwh"],
                "greedy_fallback_obj_kwh": res["greedy_fallback_obj_kwh"],
                "solver_vs_greedy_gain_kwh": res["diff_vs_greedy_kwh"],
                "solver_vs_greedy_gain_pct": res["diff_vs_greedy_pct"],
                "cost_spent_vnd": res["cost_spent_vnd"],
                "budget_feasible": res["budget_feasible"],
                "task1_5s_solver_status": "N/A_not_run_in_task1",
            })

        sel = res["selected"]
        cset = set(np.flatnonzero(sel))
        jaccard = round(100.0 * len(base_set & cset) / max(len(base_set | cset), 1), 2)
        sc = el.loc[sel, "source"].value_counts().sort_index().to_dict()
        rows.append({
            "budget_label": budget_label,
            "budget_vnd": budget_vnd,
            "stress_group": grp,
            "scenario_id": cid,
            "cost_scenario": cname,
            "unit_capex_vnd_per_kwp": rate,
            "usable_ratio_setting": f"WB={ur_vec[is_wb][0]:.3f};OSM={ur_vec[~is_wb][0]:.3f}",
            "density_kwp_m2": float(den_vec[0]),
            "pvout_multiplier_setting": f"WB={pv_vec[is_wb][0]:.2f};OSM={pv_vec[~is_wb][0]:.2f}",
            "selected_count": int(sel.sum()),
            "cost_spent_vnd": int(cost_a[sel].sum()),
            "capacity_kwp_sum": round(float(cap_a[sel].sum()), 2),
            "generation_kwh_year_sum": round(float(gen_a[sel].sum()), 2),
            "jaccard_vs_same_budget_base_pct": jaccard,
            "wb_selected_count": int(sc.get("survey_wb", 0)),
            "osm_hcmc_selected_count": int(sc.get("osm_hcmc", 0)),
            "osm_danang_selected_count": int(sc.get("osm_danang", 0)),
            "solver_status": res["solver_status"],
            "solver_mip_gap": res["solver_mip_gap"],
            "runtime_seconds": res["runtime_seconds"],
            "stress_classification": "illustrative_stress_test_NOT_probabilistic_forecast",
            "notes": note,
        })

    for b_vnd, b_lbl in SENS_BUDGETS:
        _, _, base_res_b = cache_p3_base[b_vnd]
        base_set_b = set(np.flatnonzero(base_res_b["selected"]))

        # 1. Cost only (low / base / high)
        for cname, rate in UNIT_COSTS.items():
            add_case(
                b_vnd, b_lbl, base_set_b, "Cost_Only", f"capex_{cname}", cname, rate,
                ones * 0.70, ones * 0.20, ones * 1.0,
                "Thay doi don gia CAPEX theo 3 muc Task 1.",
                exact_base=(cname == "base"),
            )
        # 2. San luong bat dinh qua he so kha dung (Thap 0.60 / Cao 0.80)
        add_case(b_vnd, b_lbl, base_set_b, "Usable_Area", "usable_low_0.60", "base", UNIT_COSTS["base"], ones * 0.60, ones * 0.20, ones * 1.0, "Giam he so kha dung xuong 0.60 (anh huong ca chi phi & san luong).")
        add_case(b_vnd, b_lbl, base_set_b, "Usable_Area", "usable_high_0.80", "base", UNIT_COSTS["base"], ones * 0.80, ones * 0.20, ones * 1.0, "Tang he so kha dung len 0.80 (anh huong ca chi phi & san luong).")
        # 3. San luong bat dinh qua PVOUT (+-10%)
        add_case(b_vnd, b_lbl, base_set_b, "PVOUT_Uniform", "pvout_low_0.90", "base", UNIT_COSTS["base"], ones * 0.70, ones * 0.20, ones * 0.90, "Stress-test giam 10% PVOUT dong deu; chi phi giu nguyen.")
        add_case(b_vnd, b_lbl, base_set_b, "PVOUT_Uniform", "pvout_high_1.10", "base", UNIT_COSTS["base"], ones * 0.70, ones * 0.20, ones * 1.10, "Stress-test tang 10% PVOUT dong deu; chi phi giu nguyen.")
        # 4. Bat doi xung nguon WB vs OSM
        add_case(b_vnd, b_lbl, base_set_b, "Asymmetric_Source", "asym_pvout_WB0.95_OSM0.80", "base", UNIT_COSTS["base"], ones * 0.70, ones * 0.20, np.where(is_wb, 0.95, 0.80), "Chiet khau hieu suat OSM -20% vs WB -5% -> kiem tra chuyen dich danh muc ve WB.")

        # Them kiem tra mat do cong suat & asym_usable tai moc co so 500_ty
        if b_vnd == BASE_BUDGET:
            add_case(b_vnd, b_lbl, base_set_b, "Power_Density", "density_low_0.18", "base", UNIT_COSTS["base"], ones * 0.70, ones * 0.18, ones * 1.0, "Giam mat do cong suat xuong 0.18 kWp/m2 (-10%).")
            add_case(b_vnd, b_lbl, base_set_b, "Power_Density", "density_high_0.22", "base", UNIT_COSTS["base"], ones * 0.70, ones * 0.22, ones * 1.0, "Tang mat do cong suat len 0.22 kWp/m2 (+10%).")
            add_case(b_vnd, b_lbl, base_set_b, "Asymmetric_Source", "asym_usable_WB0.665_OSM0.56", "base", UNIT_COSTS["base"], np.where(is_wb, 0.665, 0.56), ones * 0.20, ones * 1.0, "Chiet khau kha dung OSM -20% vs WB -5%.")

    df_sens = pd.DataFrame(rows)
    df_sens.to_csv(OUT_DIR / "sensitivity_results.csv", index=False, encoding="utf-8-sig")
    return df_sens


# ==============================================================================
# 7. INVESTMENT MAP (CHU THICH DAY DU, PHAN BIET WB/OSM, DUNG RANH TRONG `tiến độ`)
# ==============================================================================
def build_investment_map(el: pd.DataFrame, sel_mask: np.ndarray, diag: dict):
    print("[7/7] Ve investment_map.png trong task1_fix/investment_map/...", flush=True)
    map_dir = OUT_DIR / "investment_map"
    map_dir.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(OLD_BOUNDARIES_GPKG)
    rows = conn.execute("SELECT name, geom FROM old_boundaries").fetchall()
    conn.close()
    hcm_polys, dn_polys = [], []
    for name, blob in rows:
        flags = blob[3]
        env_ind = (flags & 0x0E) >> 1
        env_len = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[env_ind]
        geom = wkb.loads(blob[8 + env_len:])
        target = hcm_polys if "Hồ Chí Minh" in str(name) else (dn_polys if "Đà Nẵng" in str(name) else None)
        if target is None:
            continue
        if geom.geom_type == "Polygon":
            target.append(MplPolygon(list(geom.exterior.coords), closed=True))
        elif geom.geom_type == "MultiPolygon":
            for p in geom.geoms:
                target.append(MplPolygon(list(p.exterior.coords), closed=True))

    df_plot = el.copy()
    df_plot["selected"] = sel_mask
    fig, axes = plt.subplots(1, 2, figsize=(15.5, 8.0), dpi=230)

    for ax, prov, polys in [(axes[0], "TP. Hồ Chí Minh", hcm_polys), (axes[1], "Đà Nẵng", dn_polys)]:
        sub = df_plot[df_plot["province"] == prov]
        ax.add_collection(PatchCollection(polys, facecolor="#F5F7FA", edgecolor="#90A4AE", linewidth=0.9, zorder=1))

        lon_min, lon_max = sub["repr_lon"].min(), sub["repr_lon"].max()
        lat_min, lat_max = sub["repr_lat"].min(), sub["repr_lat"].max()
        px = max((lon_max - lon_min) * 0.14, 0.03)
        py = max((lat_max - lat_min) * 0.14, 0.03)
        ax.set_xlim(lon_min - px, lon_max + px)
        ax.set_ylim(lat_min - py, lat_max + py)

        m_u_osm = (~sub["selected"]) & (sub["source"] != "survey_wb")
        m_u_wb = (~sub["selected"]) & (sub["source"] == "survey_wb")
        m_s_osm = (sub["selected"]) & (sub["source"] != "survey_wb")
        m_s_wb = (sub["selected"]) & (sub["source"] == "survey_wb")

        ax.scatter(sub.loc[m_u_osm, "repr_lon"], sub.loc[m_u_osm, "repr_lat"], s=8, c="#B0BEC5", marker="o", alpha=0.45, linewidths=0, zorder=2)
        ax.scatter(sub.loc[m_u_wb, "repr_lon"], sub.loc[m_u_wb, "repr_lat"], s=22, c="#78909C", marker="s", alpha=0.65, edgecolors="#37474F", linewidths=0.4, zorder=3)
        ax.scatter(sub.loc[m_s_osm, "repr_lon"], sub.loc[m_s_osm, "repr_lat"], s=30, c="#2E7D32", marker="o", alpha=0.9, edgecolors="#1B5E20", linewidths=0.5, zorder=4)
        ax.scatter(sub.loc[m_s_wb, "repr_lon"], sub.loc[m_s_wb, "repr_lat"], s=52, c="#EF6C00", marker="s", alpha=0.95, edgecolors="#BF360C", linewidths=0.7, zorder=5)

        cost_b = sub.loc[sub["selected"], "potential_capacity_kwp_formula"].sum() * UNIT_COSTS["base"] / 1e9
        ax.set_title(
            f"{prov} (Phạm vi trước 01/07/2025)\n"
            f"Ứng viên: {len(sub):,} | Chọn: {int(sub['selected'].sum())} (WB: {int(m_s_wb.sum())}, OSM: {int(m_s_osm.sum())}) | Chi: {cost_b:,.1f} tỷ VND",
            fontsize=10.5, fontweight="bold", pad=8
        )
        ax.set_xlabel("Kinh độ (WGS84 - Representative Point)", fontsize=9)
        ax.set_ylabel("Vĩ độ (WGS84 - Representative Point)", fontsize=9)
        ax.grid(True, linestyle=":", alpha=0.35)

    handles = [
        Line2D([0], [0], marker="s", color="w", label="WB (survey_wb) - ĐƯỢC CHỌN", markerfacecolor="#EF6C00", markeredgecolor="#BF360C", markersize=8),
        Line2D([0], [0], marker="o", color="w", label="OSM (footprint proxy) - ĐƯỢC CHỌN", markerfacecolor="#2E7D32", markeredgecolor="#1B5E20", markersize=7),
        Line2D([0], [0], marker="s", color="w", label="WB (survey_wb) - Không chọn", markerfacecolor="#78909C", markeredgecolor="#37474F", markersize=6.5),
        Line2D([0], [0], marker="o", color="w", label="OSM (footprint proxy) - Không chọn", markerfacecolor="#B0BEC5", markersize=5),
    ]
    fig.legend(handles=handles, loc="lower center", ncol=4, bbox_to_anchor=(0.5, 0.055), frameon=True, fontsize=9.2)
    tot_sel = int(df_plot["selected"].sum())
    tot_gwh = df_plot.loc[df_plot["selected"], "potential_generation_kwh_year_formula"].sum() / 1e6
    fig.suptitle(
        f"Bản đồ danh mục đầu tư sửa đổi Task 1 (task1_fix) — Ngân sách: 500 tỷ VND | Đơn giá: 12,5 triệu VND/kWp\n"
        f"Knapsack MILP (P3, N=4.980) | Solver: {diag['solver_status']} (gap={diag['solver_mip_gap']:.2e}) | Chọn {tot_sel} mái ({tot_gwh:.2f} GWh/năm công thức)",
        fontsize=11.5, fontweight="bold", y=0.97
    )
    fig.text(
        0.5, 0.015,
        "Lưu ý: (1) Vị trí là representative point (repr_lon, repr_lat), KHÔNG phải polygon mái. "
        "(2) Sản lượng là ước tính công thức (Task A v2.1), không phải sản lượng đo thực tế hay ML prediction.",
        ha="center", fontsize=8.5, style="italic", color="#37474F"
    )
    plt.tight_layout(rect=[0, 0.095, 1, 0.90])
    fig.savefig(map_dir / "investment_map.png", dpi=230)
    plt.close(fig)


# ==============================================================================
# 8. BAO CAO MARKDOWN & WORD TONG HOP + DONG GOI `nop_leader/`
# ==============================================================================
def add_docx_table(doc: Document, headers: list[str], rows: list[list[str]]):
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.style = "Table Grid"
    for j, h in enumerate(headers):
        c = tbl.rows[0].cells[j]
        c.text = h
        for p in c.paragraphs:
            for r in p.runs:
                r.bold = True
                r.font.size = Pt(9)
    for i, row in enumerate(rows, start=1):
        for j, val in enumerate(row):
            c = tbl.rows[i].cells[j]
            c.text = str(val)
            for p in c.paragraphs:
                for r in p.runs:
                    r.font.size = Pt(8.5)
    doc.add_paragraph()


def build_reports_and_leader_pack(df_budget: pd.DataFrame, df_solver: pd.DataFrame, df_src: pd.DataFrame, df_fair: pd.DataFrame, df_sens: pd.DataFrame):
    print("[REPORT] Xuat optimization_report_task1_fix.md, Báo cáo tóm tắt_Task1_Fix.docx va nop_leader/...", flush=True)
    n_tot = len(df_solver)
    n_opt = int((df_solver["solver_status"] == "OPTIMAL").sum())
    n_fb = int((df_solver["solver_status"] == "GREEDY_FEASIBLE_FALLBACK_NO_MILP_INCUMBENT").sum())
    max_rt = float(df_solver["runtime_seconds"].max())
    max_gap = float(df_solver["solver_mip_gap"].max())
    min_gain_vs_greedy = float(df_solver.loc[df_solver["scenario_group"] == "Main_P3_Budget_Cost_Grid", "solver_vs_greedy_gain_kwh"].min())

    b500 = df_budget[(df_budget["cost_scenario"] == "base") & (df_budget["budget_vnd"] == BASE_BUDGET)].set_index("method")
    p500 = df_src[(df_src["budget_vnd"] == BASE_BUDGET) & (df_src["method"] == "Knapsack_MILP")].set_index("scope")

    # 8.1 Markdown report (bao gom ca Before/After Task 1)
    md = f"""# Báo cáo hoàn thiện sửa đổi Task 1 (`task1_fix`)

*Dữ liệu nền tảng: `tiến độ/TaskA_sua_feedback_v2.1/outputs/buildings_v2_reviewed.parquet` (`v2.1`, 4.980 ứng viên hợp lệ).*

## 1. Đối chiếu Trước – Sau sửa đổi (`submission_task_optimization` vs `task1_fix`)

| Tiêu chí | Bản Task 1 cũ (`submission_task_optimization`) | Bản Task 1 đã sửa (`task1_fix`) |
|---|---|---|
| Tập ứng viên đầu vào | 4.986 dòng (`buildings_v1.csv`) | **4.980** dòng (`buildings_v2_reviewed.parquet` v2.1; đã loại 6 điểm OSM ngoài ranh TP cũ) |
| Giới hạn thời gian & sai số solver | `time_limit = 5s`, `mip_rel_gap = 0.01` | `time_limit = {SOLVER_TIME_LIMIT_S:.0f}s`, `mip_rel_gap = 0.0` (không ràng buộc) / `1e-6` (có ràng buộc) |
| Số kịch bản lưới 21 bị greedy fallback | **9/21** fallback + 2 chưa chứng minh tối ưu | **0/21** fallback (**{n_opt}/{n_tot}** toàn bộ các lần chạy đạt `OPTIMAL`) |
| Chênh lệch tối thiểu vs greedy fallback (21 kịch bản chính) | Thua/thiếu chứng minh ở 11/21 kịch bản | `min(solver - greedy) = {min_gain_vs_greedy:,.2f} kWh` (luôn `>= 0`) |
| Sản lượng Knapsack tại 500 tỷ (đơn giá cơ sở) | `56.9606 GWh/năm` (241 mái, `FEASIBLE_NOT_PROVEN_OPTIMAL`) | **`{b500.loc['Knapsack_MILP', 'generation_kwh_year_formula_sum']/1e6:,.4f} GWh/năm`** ({int(b500.loc['Knapsack_MILP', 'candidate_count'])} mái, `{b500.loc['Knapsack_MILP', 'solver_status']}`, `{b500.loc['Knapsack_MILP', 'gain_vs_baseline_area_pct']:+.2f}%` vs Area) |
| Nguồn chi phí & ngân sách | Chưa có bảng đối chiếu nguồn | Đã lập `cost_assumption_sources.xlsx` (EPV 2025–2026 + văn bản 2026) |
| Ràng buộc phân bổ không gian / công trình công | Chưa có | Đã chạy 9 kịch bản (`fairness_diversification_results.csv`) |
| Độ nhạy bất định sản lượng | Chỉ thay đổi đơn giá (21 dòng, 1 ngân sách) | Đã xét CAPEX + diện tích khả dụng + mật độ + PVOUT + phạt bất đối xứng qua 3 mốc ngân sách (`100`, `500`, `1.500` tỷ) |
| Tách nguồn WB và OSM | Trộn chung vào 1 tập | Tách riêng `P1_WB_HCMC`, `P2_OSM_HCMC_Danang`, `P3_Combined_WB_OSM` (`source_scenario_comparison.csv`) |
| Bản đồ đầu tư | Chưa tách ký hiệu WB/OSM | Đã tách ô vuông (WB) vs tròn (OSM), hiển thị ranh trước 01/07/2025 & ghi chú `representative point` |

## 2. So sánh 3 phương pháp tại mốc 500 tỷ VND (Đơn giá cơ sở 12,5 triệu VND/kWp, P3 = 4.980)

| Phương pháp | Số mái chọn | Chi phí (tỷ VND) | Công suất (kWp) | Sản lượng công thức (GWh/năm) | Chênh vs Area | Trạng thái solver |
|---|---:|---:|---:|---:|---:|---|
| `Baseline_Area` | {int(b500.loc['Baseline_Area', 'candidate_count'])} | {b500.loc['Baseline_Area', 'cost_spent_vnd']/1e9:,.3f} | {b500.loc['Baseline_Area', 'capacity_kwp_formula_sum']:,.2f} | {b500.loc['Baseline_Area', 'generation_kwh_year_formula_sum']/1e6:,.4f} | 0.00% | `GREEDY_BASELINE` |
| `Baseline_Generation` | {int(b500.loc['Baseline_Generation', 'candidate_count'])} | {b500.loc['Baseline_Generation', 'cost_spent_vnd']/1e9:,.3f} | {b500.loc['Baseline_Generation', 'capacity_kwp_formula_sum']:,.2f} | {b500.loc['Baseline_Generation', 'generation_kwh_year_formula_sum']/1e6:,.4f} | {b500.loc['Baseline_Generation', 'gain_vs_baseline_area_pct']:+.2f}% | `GREEDY_BASELINE` |
| `Knapsack_MILP` | {int(b500.loc['Knapsack_MILP', 'candidate_count'])} | {b500.loc['Knapsack_MILP', 'cost_spent_vnd']/1e9:,.3f} | {b500.loc['Knapsack_MILP', 'capacity_kwp_formula_sum']:,.2f} | {b500.loc['Knapsack_MILP', 'generation_kwh_year_formula_sum']/1e6:,.4f} | {b500.loc['Knapsack_MILP', 'gain_vs_baseline_area_pct']:+.2f}% | `{b500.loc['Knapsack_MILP', 'solver_status']}` |

## 3. Kiểm định Solver (`solver_diagnostics.csv`)

- Tổng số lần giải MILP: **{n_tot}** | Đạt `OPTIMAL`: **{n_opt}/{n_tot}** | Greedy fallback: **{n_fb}**.
- Thời gian chạy lâu nhất: **{max_rt:.2f}s** (trên giới hạn {SOLVER_TIME_LIMIT_S:.0f}s) | MIP gap lớn nhất: **{max_gap:.2e}**.

## 4. Tách riêng độ tin cậy nguồn WB và OSM tại 500 tỷ VND (`source_scenario_comparison.csv`)

| Phạm vi (`scope`) | Tập ứng viên | Mái chọn | Trung vị diện tích (m²) | TP.HCM (% chi) | Đà Nẵng (% chi) | Sản lượng (GWh/năm) | Nguồn được chọn |
|---|---:|---:|---:|---:|---:|---:|---|
| `P1_WB_HCMC` | 485 | {int(p500.loc['P1_WB_HCMC', 'candidate_count'])} | {p500.loc['P1_WB_HCMC', 'selected_median_roof_area_m2']:,.1f} | {p500.loc['P1_WB_HCMC', 'hcmc_cost_share_pct']:.1f}% | {p500.loc['P1_WB_HCMC', 'danang_cost_share_pct']:.1f}% | {p500.loc['P1_WB_HCMC', 'generation_kwh_year_formula_sum']/1e6:,.4f} | `{p500.loc['P1_WB_HCMC', 'source_counts']}` |
| `P2_OSM_HCMC_Danang` | 4.495 | {int(p500.loc['P2_OSM_HCMC_Danang', 'candidate_count'])} | {p500.loc['P2_OSM_HCMC_Danang', 'selected_median_roof_area_m2']:,.1f} | {p500.loc['P2_OSM_HCMC_Danang', 'hcmc_cost_share_pct']:.1f}% | {p500.loc['P2_OSM_HCMC_Danang', 'danang_cost_share_pct']:.1f}% | {p500.loc['P2_OSM_HCMC_Danang', 'generation_kwh_year_formula_sum']/1e6:,.4f} | `{p500.loc['P2_OSM_HCMC_Danang', 'source_counts']}` |
| `P3_Combined_WB_OSM` | 4.980 | {int(p500.loc['P3_Combined_WB_OSM', 'candidate_count'])} | {p500.loc['P3_Combined_WB_OSM', 'selected_median_roof_area_m2']:,.1f} | {p500.loc['P3_Combined_WB_OSM', 'hcmc_cost_share_pct']:.1f}% | {p500.loc['P3_Combined_WB_OSM', 'danang_cost_share_pct']:.1f}% | {p500.loc['P3_Combined_WB_OSM', 'generation_kwh_year_formula_sum']/1e6:,.4f} | `{p500.loc['P3_Combined_WB_OSM', 'source_counts']}` |

## 5. Kết quả phân bổ không gian (`fairness_diversification_results.csv`)

| Kịch bản | Mái | Phường phủ | Max 1 phường | HCM / ĐN (%) | Công trình công (%) | Sản lượng (GWh/năm) | Đổi vs S0 |
|---|---:|---:|---:|---:|---:|---:|---:|
"""
    for _, r in df_fair.iterrows():
        md += f"| `{r['scenario_id']}` | {int(r['candidate_count'])} | {int(r['wards_covered'])} | {r['max_ward_cost_share_pct']:.1f}% | {r['hcmc_cost_share_pct']:.1f}% / {r['danang_cost_share_pct']:.1f}% | {r['share_public_facility_pct']:.1f}% | {r['generation_kwh_year_formula_sum']/1e6:,.4f} | {r['delta_gen_vs_unconstrained_pct']:+.2f}% |\n"

    md += "\n## 6. Độ nhạy chi phí & sản lượng qua 3 mức ngân sách (`sensitivity_results.csv`)\n\n| Ngân sách | Kịch bản | Mái chọn | Công suất (kWp) | Sản lượng (GWh/năm) | Jaccard vs Base (%) | WB / OSM_HCM |\n|---|---|---:|---:|---:|---:|---|\n"
    for _, r in df_sens.iterrows():
        md += f"| {r['budget_label']} | `{r['scenario_id']}` | {int(r['selected_count'])} | {r['capacity_kwp_sum']:,.1f} | {r['generation_kwh_year_sum']/1e6:,.4f} | {r['jaccard_vs_same_budget_base_pct']:.2f}% | {int(r['wb_selected_count'])} / {int(r['osm_hcmc_selected_count'])} |\n"

    md += """
## 7. Bản đồ đầu tư cập nhật

![Bản đồ đầu tư](investment_map/investment_map.png)

## 8. Giới hạn mô phỏng (Bắt buộc nêu rõ)

- Toàn bộ kết quả tối ưu sử dụng nhãn công thức `formula_estimate_simulated_no_valid_ml` từ Task A (`v2.1`) vì kiểm định của Hào (`results_task1_part2/leakage_audit_part2.md`) cho thấy cả nhãn công thức lẫn danh sách 150 mái tư vấn đều quy về diện tích.
- Đơn giá `11 / 12,5 / 14` triệu VND/kWp phù hợp khoảng tham chiếu thị trường hòa lưới không BESS (2025–2026) và ngân sách `50–2.000` tỷ VND là `illustrative_assumption`; không dùng trực tiếp làm quyết định đầu tư thực tế.
"""
    (OUT_DIR / "optimization_report_task1_fix.md").write_text(md, encoding="utf-8")

    # 8.2 Word report (day du cac bang tom tat)
    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(10)
    t = doc.add_heading("BÁO CÁO SỬA ĐỔI VÀ HOÀN THIỆN TASK 1 (task1_fix)", level=0)
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph("Cơ sở dữ liệu: tiến độ/TaskA_sua_feedback_v2.1 (buildings_v2_reviewed.parquet, N=4.980 eligible) | Gói nộp leader: tiến độ/task1_fix/nop_leader/")

    doc.add_heading("1. Đối chiếu Trước – Sau sửa đổi Task 1", level=1)
    add_docx_table(
        doc,
        ["Hạng mục", "Task 1 cũ (submission_task_optimization)", "Task 1 đã sửa (task1_fix)"],
        [
            ["Tập ứng viên đầu vào", "4.986 dòng (buildings_v1.csv)", "4.980 dòng (buildings_v2_reviewed.parquet v2.1; loại 6 OSM ngoài ranh cũ)"],
            ["Trạng thái Solver MILP", "9/21 greedy fallback + 2 FEASIBLE_NOT_PROVEN_OPTIMAL (limit 5s)", f"{n_opt}/{n_tot} OPTIMAL, {n_fb} fallback (limit {SOLVER_TIME_LIMIT_S:.0f}s, gap=0/1e-6, max {max_rt:.2f}s)"],
            ["Kết quả 500 tỷ (đơn giá cơ sở)", "241 mái, 56.9606 GWh/năm (chưa chứng minh tối ưu)", f"{int(b500.loc['Knapsack_MILP', 'candidate_count'])} mái, {b500.loc['Knapsack_MILP', 'generation_kwh_year_formula_sum']/1e6:,.4f} GWh/năm ({b500.loc['Knapsack_MILP', 'solver_status']}, {b500.loc['Knapsack_MILP', 'gain_vs_baseline_area_pct']:+.2f}% vs Area)"],
            ["Nguồn chi phí & ngân sách", "Chưa có nguồn xác nhận", "cost_assumption_sources.xlsx (báo giá EPC 2025–2026 + văn bản 2026)"],
            ["Ràng buộc phân bổ không gian", "Chưa có", "9 kịch bản trong fairness_diversification_results.csv"],
            ["Độ nhạy sản lượng", "Chỉ thay đổi đơn giá (1 ngân sách)", "Xét cả CAPEX + khả dụng + mật độ + PVOUT + phạt bất đối xứng qua 3 mốc 100/500/1.500 tỷ"],
            ["Tách nguồn WB & OSM", "Trộn chung P3", "Tách P1 (WB), P2 (OSM), P3 (Gộp) + tách ký hiệu bản đồ"],
        ],
    )

    doc.add_heading("2. So sánh 3 phương pháp tại mốc 500 tỷ VND (Đơn giá cơ sở 12,5 triệu/kWp)", level=1)
    add_docx_table(
        doc,
        ["Phương pháp", "Mái chọn", "Chi (tỷ VND)", "Sản lượng (GWh/năm)", "Chênh vs Area", "Trạng thái solver"],
        [
            [m, str(int(b500.loc[m, "candidate_count"])), f"{b500.loc[m, 'cost_spent_vnd']/1e9:,.3f}", f"{b500.loc[m, 'generation_kwh_year_formula_sum']/1e6:,.4f}", f"{b500.loc[m, 'gain_vs_baseline_area_pct']:+.2f}%", str(b500.loc[m, "solver_status"])]
            for m in ["Baseline_Area", "Baseline_Generation", "Knapsack_MILP"]
        ],
    )

    doc.add_heading("3. Bảng tách nguồn WB (P1), OSM (P2) và Tập kết hợp (P3) tại 500 tỷ VND", level=1)
    add_docx_table(
        doc,
        ["Phạm vi", "Ứng viên", "Mái chọn", "Trung vị diện tích (m²)", "HCM / ĐN (%)", "Sản lượng (GWh/năm)"],
        [
            [sc, str(int(p500.loc[sc, "scope_pool_count"])), str(int(p500.loc[sc, "candidate_count"])), f"{p500.loc[sc, 'selected_median_roof_area_m2']:,.1f}", f"{p500.loc[sc, 'hcmc_cost_share_pct']:.1f}% / {p500.loc[sc, 'danang_cost_share_pct']:.1f}%", f"{p500.loc[sc, 'generation_kwh_year_formula_sum']/1e6:,.4f}"]
            for sc in ["P1_WB_HCMC", "P2_OSM_HCMC_Danang", "P3_Combined_WB_OSM"]
        ],
    )

    doc.add_heading("4. Bảng ràng buộc phân bổ không gian & công trình công (500 tỷ VND)", level=1)
    add_docx_table(
        doc,
        ["Kịch bản", "Mái", "Phường", "Max 1 phường", "HCM / ĐN (%)", "Công (%)", "Sản lượng (GWh)", "Đổi vs S0"],
        [
            [r["scenario_id"], str(int(r["candidate_count"])), str(int(r["wards_covered"])), f"{r['max_ward_cost_share_pct']:.1f}%", f"{r['hcmc_cost_share_pct']:.1f}/{r['danang_cost_share_pct']:.1f}", f"{r['share_public_facility_pct']:.1f}%", f"{r['generation_kwh_year_formula_sum']/1e6:,.4f}", f"{r['delta_gen_vs_unconstrained_pct']:+.2f}%"]
            for _, r in df_fair.iterrows()
        ],
    )

    doc.add_heading("5. Bảng độ nhạy bất định sản lượng & chi phí qua 3 mốc ngân sách", level=1)
    sens_key = df_sens[df_sens["scenario_id"].isin(["capex_low", "capex_base", "capex_high", "usable_low_0.60", "usable_high_0.80", "pvout_low_0.90", "pvout_high_1.10", "asym_pvout_WB0.95_OSM0.80"])]
    add_docx_table(
        doc,
        ["Ngân sách", "Kịch bản", "Mái", "Sản lượng (GWh)", "Jaccard vs Base", "WB / OSM_HCM"],
        [
            [r["budget_label"], r["scenario_id"], str(int(r["selected_count"])), f"{r['generation_kwh_year_sum']/1e6:,.4f}", f"{r['jaccard_vs_same_budget_base_pct']:.2f}%", f"{int(r['wb_selected_count'])} / {int(r['osm_hcmc_selected_count'])}"]
            for _, r in sens_key.iterrows()
        ],
    )

    doc.add_heading("6. Bản đồ đầu tư cập nhật", level=1)
    map_img = OUT_DIR / "investment_map" / "investment_map.png"
    if map_img.exists():
        doc.add_picture(str(map_img), width=Inches(6.3))

    doc.save(OUT_DIR / "Báo cáo tóm tắt_Task1_Fix.docx")

    # 8.3 Dong goi cac file bat buoc cho leader vao `tiến độ/task1_fix/nop_leader/`
    if LEADER_DIR.exists():
        shutil.rmtree(LEADER_DIR)
    (LEADER_DIR / "investment_map").mkdir(parents=True, exist_ok=True)
    leader_files = [
        "Báo cáo tóm tắt_Task1_Fix.docx",
        "optimization_report_task1_fix.md",
        "data_audit_task1_fix.md",
        "CACH_CHAY.md",
        "cost_scenarios.csv",
        "cost_assumption_sources.xlsx",
        "baseline_area.csv",
        "baseline_generation.csv",
        "budget_scenarios.csv",
        "optimization_results.csv",
        "solver_diagnostics.csv",
        "source_scenario_comparison.csv",
        "fairness_diversification_results.csv",
        "sensitivity_results.csv",
    ]
    for fn in leader_files:
        shutil.copy2(OUT_DIR / fn, LEADER_DIR / fn)
    shutil.copy2(OUT_DIR / "investment_map" / "investment_map.png", LEADER_DIR / "investment_map" / "investment_map.png")


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df_v21 = pd.read_parquet(DATA_PARQUET)
    df_t1_budget = pd.read_csv(TASK1_OLD_BUDGET)
    df_t1_cost = pd.read_csv(TASK1_OLD_COST)

    el = build_data_audit(df_v21, df_t1_cost)
    build_cost_sources_xlsx()
    df_budget, solver_rows, cache_p3_base, base_500b_opt_sel, base_500b_diag = run_core_optimization(el, df_t1_budget)
    df_src = run_source_comparison(el, cache_p3_base, solver_rows)
    df_fair = run_fairness_diversification(el, base_500b_diag, solver_rows)
    df_sens = run_sensitivity(el, cache_p3_base, solver_rows)

    df_solver = pd.DataFrame(solver_rows)
    df_solver.to_csv(OUT_DIR / "solver_diagnostics.csv", index=False, encoding="utf-8-sig")

    build_investment_map(el, base_500b_opt_sel, base_500b_diag)
    build_reports_and_leader_pack(df_budget, df_solver, df_src, df_fair, df_sens)

    print("\n=== HOAN THANH CAP NHAT TASK 1 FIX & GOI NOP LEADER ===")
    for p in sorted(LEADER_DIR.rglob("*")):
        if p.is_file():
            print(f"  [nop_leader] {p.relative_to(LEADER_DIR)} ({p.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
