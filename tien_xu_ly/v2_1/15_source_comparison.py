"""
15_source_comparison.py  (Nhiệm vụ 5 - Rà soát nguồn WB và OSM; kiểm tra 150 mái tham khảo)
---------------------------------------------------------------------------------------------
Đầu ra:
  outputs/source_comparison_wb_osm.xlsx   bảng so sánh WB vs OSM + bằng chứng định lượng
  outputs/wb_reference_match_audit.csv    150 mái tham khảo: overlap_ratio, IoU, ref_area_to_roof_area_ratio, manual_review
  results/ref150_fixed_for_v2_1.parquet   cờ ghép cho buildings_v2_reviewed
  results/_section_sources.md
"""
import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from common import (HCM, OUT_DIR, RESULTS_DIR, WB_REF150_SHP, load_buildings_v2, load_week2_csv, md_table, write_csv)

UTM = "EPSG:32648"
OVERLAP_OK = 0.80      # giao / diện tích polygon nhỏ hơn
IOU_OK = 0.70
RATIO_LO, RATIO_HI = 0.80, 1.25
import re
REF_FLAG_RE = re.compile(r"xem lại|^loại|không phù hợp", re.IGNORECASE)   # 'Tốt', 'Nhà xưởng'... là mô tả, không phải cờ


def ref150_audit(b):
    ref = gpd.read_file(WB_REF150_SHP).to_crs(UTM).reset_index().rename(columns={"index": "ref150_index"})
    ref["geometry"] = shapely.make_valid(ref.geometry.values)
    wb = b[b["source"] == "survey_wb"].to_crs(UTM)
    wb_g = dict(zip(wb["building_id"], wb.geometry.values))
    pairs = gpd.sjoin(ref[["ref150_index", "geometry"]], wb[["building_id", "geometry"]], predicate="intersects")
    rows = []
    for r in ref.itertuples():
        cand = pairs[pairs["ref150_index"] == r.ref150_index]["building_id"].tolist()
        best, best_iou = None, -1
        stats = []
        for bid in cand:
            g = wb_g[bid]
            inter = r.geometry.intersection(g).area
            uni = r.geometry.union(g).area
            st = (bid, inter / min(r.geometry.area, g.area), inter / uni, g.area)
            stats.append(st)
            if st[2] > best_iou:
                best, best_iou = st, st[2]
        rec = {"ref150_index": r.ref150_index, "ref_name": r.name, "ref_type_bat": r.type_bat, "ref_sup_m2": r.sup_m2,
               "ref_polygon_area_m2": r.geometry.area, "ref_status_note": getattr(r, "Trạng_th", None),
               "ref_note": getattr(r, "Ghi_chú", None), "n_wb_candidates": len(cand),
               "candidate_ids": ";".join(cand)}
        if best:
            bid, ov, iou, a = best
            rec.update({"building_id": bid, "overlap_ratio": ov, "iou": iou, "wb_roof_area_m2": a,
                        "ref_area_to_roof_area_ratio": r.sup_m2 / a, "ref_polygon_to_roof_area_ratio": r.geometry.area / a,
                        "centroid_distance_m": r.geometry.centroid.distance(wb_g[bid].centroid)})
        rows.append(rec)
    df = pd.DataFrame(rows)
    # một WB ghép nhiều ref?
    dup = df["building_id"].dropna()
    df["wb_matched_by_n_refs"] = df["building_id"].map(dup.value_counts()).fillna(0).astype(int)
    reasons = []
    for r in df.itertuples():
        rs = []
        if pd.isna(r.building_id):
            rs.append("không có mái WB giao")
        else:
            if r.overlap_ratio < OVERLAP_OK:
                rs.append(f"overlap<{OVERLAP_OK}")
            if r.iou < IOU_OK:
                rs.append(f"IoU<{IOU_OK}")
            if not (RATIO_LO <= r.ref_area_to_roof_area_ratio <= RATIO_HI):
                rs.append("lệch diện tích sup_m2/mái")
            if r.n_wb_candidates > 1:
                rs.append(f"{r.n_wb_candidates} mái WB ứng viên")
            if r.wb_matched_by_n_refs > 1:
                rs.append("mái WB ghép >1 ref")
        note = r.ref_status_note.strip() if isinstance(r.ref_status_note, str) else ""
        if REF_FLAG_RE.search(note):
            rs.append("trạng thái ref: " + note)
        reasons.append("; ".join(rs))
    df["review_reasons"] = reasons
    geom_bad = df["review_reasons"].str.contains("overlap<|IoU<|lệch diện tích|ứng viên|ghép >1|không có", regex=True)
    df["manual_review"] = df["review_reasons"] != ""
    df["match_status"] = np.select(
        [df["building_id"].isna(), geom_bad, df["manual_review"]],
        ["unmatched", "geometric_candidate_needs_review", "geometric_match_ref_flagged"], default="geometric_match_confident")
    v2 = load_week2_csv("wb_top150_match_summary.csv")
    v2map = dict(zip(v2["ref150_index"], v2["building_id"]))
    df["v2_building_id"] = df["ref150_index"].map(v2map)
    df["same_as_v2"] = df["v2_building_id"] == df["building_id"]
    df["is_ground_truth"] = False
    return df


def write_xlsx(path, sheets):
    wb = Workbook()
    wb.remove(wb.active)
    hdr = PatternFill("solid", start_color="1F4E78")
    thin = Side(style="thin", color="D9D9D9")
    for name, df in sheets:
        ws = wb.create_sheet(name[:31])
        ws.append(list(df.columns))
        for row in df.astype(object).where(pd.notna(df), None).itertuples(index=False):
            ws.append([v.item() if hasattr(v, "item") else v for v in row])
            for c in ws[ws.max_row]:
                if isinstance(c.value, str) and c.value.startswith("="):
                    c.data_type = "s"          # văn bản, không để Excel hiểu là công thức (#NAME?)
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF"); c.fill = hdr
            c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
                c.border = Border(left=thin, right=thin, top=thin, bottom=thin)
        for i, col in enumerate(df.columns, 1):
            width = max([len(str(col))] + [len(str(v)) for v in df[col].head(50)])
            ws.column_dimensions[get_column_letter(i)].width = min(max(12, width + 2), 60)
        ws.freeze_panes = "B2"
    wb.save(path)


def main():
    b = load_buildings_v2()
    ref = ref150_audit(b)
    write_csv(ref, OUT_DIR / "wb_reference_match_audit.csv")
    best = ref.dropna(subset=["building_id"]).sort_values("iou", ascending=False).drop_duplicates("building_id")
    flag = pd.DataFrame({"building_id": b["building_id"]})
    st = dict(zip(best["building_id"], best["match_status"]))
    flag["wb_ref150_match_status"] = flag["building_id"].map(st).fillna("not_matched")
    flag["wb_ref150_geom_candidate"] = flag["wb_ref150_match_status"] != "not_matched"
    flag.to_parquet(RESULTS_DIR / "ref150_fixed_for_v2_1.parquet", index=False)

    # ---------------- so sánh nguồn ----------------
    cov = pd.read_parquet(RESULTS_DIR / "coverage_fixed_for_v2_1.parquet")
    d = b.drop(columns="geometry").merge(cov.rename(columns=lambda c: c if c == "building_id" else c + "_v21"), on="building_id")
    d["grp"] = d["source"].map({"survey_wb": "WB (survey_wb)", "osm_hcmc": "OSM TP.HCM", "osm_danang": "OSM Đà Nẵng"})
    q = []
    for g, x in d.groupby("grp", sort=False):
        q.append({"Nguồn": g, "Số công trình": len(x), "Thành phố": ", ".join(sorted(x["province"].unique())),
                  "eligible_for_portfolio": int(x["eligible_for_portfolio"].sum()),
                  "surveyor_excluded": int(x["surveyor_excluded"].sum()), "survey_note_uncertain": int(x["survey_note_uncertain"].sum()),
                  "Diện tích P10 (m²)": x["roof_area_m2"].quantile(.1), "Diện tích trung vị (m²)": x["roof_area_m2"].median(),
                  "Diện tích P90 (m²)": x["roof_area_m2"].quantile(.9), "Diện tích max (m²)": x["roof_area_m2"].max(),
                  "% building_type unknown/other": 100 * x["building_type"].isin(["unknown", "other"]).mean(),
                  "% roof_type unknown": 100 * (x["roof_type"].astype(str) == "unknown").mean(),
                  "Số loại roof_type khác unknown": int(x.loc[x["roof_type"].astype(str) != "unknown", "roof_type"].nunique()),
                  "fragment_count > 1": int((x["fragment_count"] > 1).sum()),
                  "Coverage 250 m trung vị (v2.1)": x["building_coverage_250m_v21"].median(),
                  "Hàng xóm 250 m trung vị (v2.1)": x["neighbor_count_250m_v21"].median(),
                  "PVOUT ngày trung bình": x["pvout_daily"].mean(),
                  "Ghép 150 mái tham khảo": int(x["building_id"].isin(best["building_id"]).sum())})
    quant = pd.DataFrame(q)
    bt = pd.crosstab(d["building_type"], d["grp"]).reset_index()
    rt = pd.crosstab(d["roof_type"].astype(str), d["grp"]).reset_index()
    wbq = quant[quant["Nguồn"].str.startswith("WB")].iloc[0]
    oh = quant[quant["Nguồn"] == "OSM TP.HCM"].iloc[0]
    cmp = pd.DataFrame([
        ["Bản chất", "Mái nhà khảo sát: polygon mái số hóa trên ảnh WorldView-3 (2015–2017) cho 500 công trình lớn, có khảo sát/ghi chú thực địa",
         "Footprint công trình do cộng đồng số hóa (OSM, bản 2026-11); là đường bao tường/mái nhìn từ trên, không qua khảo sát mái",
         "Không gọi footprint OSM là 'mái nhà khảo sát'."],
        ["Phạm vi", "Chỉ TP.HCM cũ (vùng nghiên cứu WB 2017)", "TP.HCM cũ và Đà Nẵng cũ (mẫu ngẫu nhiên seed 0)",
         "Chỉ OSM có ở Đà Nẵng → mọi so sánh/chuyển giao HCM↔ĐN phải dùng OSM HCM vs OSM ĐN, không dùng WB."],
        ["Số lượng trong buildings_v2", f"{int(wbq['Số công trình'])} công trình (gộp từ polygon mái)",
         f"{int(oh['Số công trình'])} (HCM) + {int(quant.iloc[2]['Số công trình'])} (ĐN)", ""],
        ["Diện tích", f"Từ polygon khảo sát/GIS của WB (trung vị {wbq['Diện tích trung vị (m²)']:,.0f} m²; WB chọn mái lớn)",
         f"Proxy từ footprint (trung vị {oh['Diện tích trung vị (m²)']:,.0f} m² ở HCM); lọc 30–25.000 m²",
         "Hai phân phối diện tích rất khác nhau do cách chọn mẫu, không phải do đô thị."],
        ["Nhãn kỹ thuật", "Có thuộc tính nguồn: land_use_type, roof_type, cờ surveyor_excluded, survey_note_uncertain, fragment_count",
         f"Chỉ có tag building (≈{oh['% building_type unknown/other']:.0f}% unknown ở HCM); roof_type = unknown; không có cờ khảo sát",
         "Thuộc tính WB và OSM KHÔNG tương đương; building_type OSM chỉ là tag tự do."],
        ["Tiềm năng điện", "Nhãn *_formula tính bằng công thức (0,70 × 0,20 kWp/m² × PVOUT), không đo thực tế",
         "Cùng công thức", "Nhãn là công thức ở cả hai nguồn."],
        ["Vai trò", "Tập dữ liệu có độ tin cậy cao hơn (kiểm tra chéo, mốc tham chiếu, phân tích độ nhạy)",
         "Mở rộng không gian và mô phỏng danh mục; chuyển giao HCM ↔ Đà Nẵng", ""],
        ["Mốc tham khảo 150 mái", f"{int(wbq['Ghép 150 mái tham khảo'])} mái WB có ứng viên ghép hình học (không phải ground truth)",
         "Không áp dụng", "Xem wb_reference_match_audit.csv."],
    ], columns=["Tiêu chí", "WB", "OSM", "Hệ quả sử dụng"])
    ref_sum = ref["match_status"].value_counts().rename_axis("match_status").reset_index(name="n_ref")
    write_xlsx(OUT_DIR / "source_comparison_wb_osm.xlsx", [
        ("1_So_sanh_WB_OSM", cmp), ("2_Thong_ke_dinh_luong", quant), ("3_building_type", bt), ("4_roof_type", rt),
        ("5_Tom_tat_150_mai", ref_sum),
        ("6_Ghi_chu", pd.DataFrame({"Ghi chú": [
            "Sinh bởi src/15_source_comparison.py từ buildings_v2 (TaskA_Tuan2_nop.zip) và coverage v2.1.",
            "Coverage/neighbor dùng phương pháp v2.1 (giao hình học, hợp loại trùng) – xem building_coverage_method_v2.md.",
            "Không suy diễn khác biệt đô thị từ chênh lệch WB–OSM: hai nguồn khác cách chọn mẫu và độ phủ."]}))])

    vc = ref["match_status"].value_counts()
    S = ["## 5. Nguồn dữ liệu WB và OSM (Nhiệm vụ 5)\n",
         "Bảng so sánh đầy đủ: `outputs/source_comparison_wb_osm.xlsx`.\n", md_table(cmp), "",
         "### 5.1 Kiểm tra ghép 150 mái tham khảo\n",
         f"Tiêu chí: overlap_ratio = giao / diện tích polygon nhỏ hơn (ngưỡng {OVERLAP_OK}); IoU (ngưỡng {IOU_OK}); "
         f"ref_area_to_roof_area_ratio = `sup_m2` của ref / diện tích mái WB (chấp nhận {RATIO_LO}–{RATIO_HI}); "
         "số mái WB ứng viên; ghi chú 'xem lại' của chính bộ ref.\n",
         md_table(ref_sum), "",
         f"Trùng với cặp ghép v2: {int(ref['same_as_v2'].sum())}/{len(ref)}. "
         f"Trường hợp cần `manual_review`: {int(ref['manual_review'].sum())} (lý do ghi trong cột `review_reasons`).\n",
         "`in_wb_top150_ref` (v2) được thay bằng `wb_ref150_geom_candidate` + `wb_ref150_match_status` trong v2.1. "
         "Đây là **kết quả ghép hình học**, `is_ground_truth = False`; **không** dùng làm nhãn phân loại chuẩn hay biến mục tiêu.\n"]
    (RESULTS_DIR / "_section_sources.md").write_text("\n".join(S), encoding="utf-8")
    print(ref_sum); print(ref[["overlap_ratio", "iou", "ref_area_to_roof_area_ratio"]].describe()); print(quant.T)
    print(ref["review_reasons"].value_counts().head(15))


if __name__ == "__main__":
    main()
