"""
19_handoff_package.py - Gói bàn giao dữ liệu v2.1 cho Hào (ML) và Phương (tối ưu).
Đầu ra: ban_giao_v2.1/ (dữ liệu + ma trận feature + từ điển + HuongDan_BanGiao_v2.1.docx) và ban_giao_v2.1.zip
"""
import hashlib
import shutil
import zipfile

import geopandas as gpd
import pandas as pd
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

from common import BASE_DIR, OUT_DIR, RESULTS_DIR, WEEK1_ZIP, WEEK2_ZIP

PKG = BASE_DIR / "ban_giao_v2.1"
FILES = {
    OUT_DIR / "buildings_v2_reviewed.parquet": "buildings_v2_reviewed.parquet",
    OUT_DIR / "buildings_v2_reviewed.gpkg": "buildings_v2_reviewed.gpkg",
    RESULTS_DIR / "buildings_v2_reviewed.csv": "buildings_v2_reviewed.csv",
    OUT_DIR / "feature_eligibility_matrix.xlsx": "feature_eligibility_matrix.xlsx",
    RESULTS_DIR / "data_dictionary_v2_1.csv": "data_dictionary_v2_1.csv",
    OUT_DIR / "data_change_log.md": "data_change_log.md",
}


def shade(cell, color):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), color)
    tcPr.append(shd)


def table(doc, header, rows, widths=None):
    t = doc.add_table(rows=1, cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(header):
        c = t.rows[0].cells[i]
        c.text = ""
        r = c.paragraphs[0].add_run(str(h)); r.bold = True; r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF); r.font.size = Pt(10)
        shade(c, "1F4E78")
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            run = cells[i].paragraphs[0].add_run("" if v is None else str(v)); run.font.size = Pt(9.5)
    doc.add_paragraph()
    return t


def code(doc, text):
    p = doc.add_paragraph()
    r = p.add_run(text); r.font.name = "Consolas"; r.font.size = Pt(9)
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "Consolas")
    p.paragraph_format.left_indent = Pt(12)


def bullets(doc, items):
    for it in items:
        doc.add_paragraph(it, style="List Bullet")


REF_DIR_NAME = "tham_khao_tuan1_tuan2"
# (zip, tiền tố member, thư mục đích) – chỉ những phần được đánh giá "dùng được" trong mục 2 của hướng dẫn
OLD_PARTS = [
    (WEEK1_ZIP, "PrJ ML moi nhat/buoc1_lam_sach_v1/cleaning_log.", "1_lam_sach_WB_tuan1"),
    (WEEK1_ZIP, "PrJ ML moi nhat/buoc1_lam_sach_v1/data_quality_report.md", "1_lam_sach_WB_tuan1"),
    (WEEK1_ZIP, "PrJ ML moi nhat/buoc1_lam_sach_v1/data_audit.xlsx", "1_lam_sach_WB_tuan1"),
    (WEEK1_ZIP, "PrJ ML moi nhat/buoc1_lam_sach_v1/results/", "1_lam_sach_WB_tuan1/kiem_tra"),
    (WEEK1_ZIP, "PrJ ML moi nhat/buoc1_lam_sach_v1/ban_do_kiem_tra.html", "1_lam_sach_WB_tuan1"),
    (WEEK1_ZIP, "PrJ ML moi nhat/buoc1_lam_sach_v1/rooftop_clean_v1.csv", "1_lam_sach_WB_tuan1"),
    (WEEK1_ZIP, "PrJ ML moi nhat/buoc1_lam_sach_v1/data_dictionary.xlsx", "1_lam_sach_WB_tuan1"),
    (WEEK1_ZIP, "PrJ ML moi nhat/buoc2_features_buildings_v1/results/crosstab_landuse_buildingtype.csv", "1_lam_sach_WB_tuan1"),
    (WEEK1_ZIP, "PrJ ML moi nhat/buoc2_features_buildings_v1/DATA_SOURCES.md", "2_nguon_du_lieu"),
    (WEEK1_ZIP, "PrJ ML moi nhat/buoc2_features_buildings_v1/results/osm_sampling_log.csv", "2_nguon_du_lieu"),
    (WEEK1_ZIP, "PrJ ML moi nhat/buoc2_features_buildings_v1/results/eda_plots/", "3_hinh_EDA_tuan1/eda_plots"),
    (WEEK1_ZIP, "PrJ ML moi nhat/buoc2_features_buildings_v1/results/eda_tables/", "3_hinh_EDA_tuan1/eda_tables"),
    (WEEK1_ZIP, "PrJ ML moi nhat/buoc2_features_buildings_v1/results/xem_5_hinh_eda.html", "3_hinh_EDA_tuan1"),
]
REF_NOTES = {
    "1_lam_sach_WB_tuan1": "Làm sạch 499 mái WB (Tuần 1): nhật ký, báo cáo chất lượng, kiểm tra trùng/thiếu/ngoại lai, bản đồ kiểm tra tương tác "
                           "(ban_do_kiem_tra.html: mái đủ điều kiện/bị loại/chưa chắc). rooftop_clean_v1.csv có TÊN, ĐỊA CHỈ, GHI CHÚ khảo sát từng mái WB "
                           "(nối theo building_id) – dùng cho slide/demo, KHÔNG dùng cột cv_group trong file này. crosstab_landuse_buildingtype.csv: cách ánh xạ "
                           "land_use WB → building_type. Feedback không nêu lỗi ở phần này; v2.1 kế thừa nguyên.",
    "2_nguon_du_lieu": "Nguồn dữ liệu gốc (WB, OSM, GSA, ranh giới), ngày tải, giấy phép; osm_sampling_log.csv: các bước lọc và lấy mẫu OSM (seed 0).",
    "3_hinh_EDA_tuan1": "5 hình EDA + bảng số đi kèm (Tuần 1). Dùng mô tả. Tính trên 5.000 công trình gồm cả 6 công trình ngoài phạm vi (ảnh hưởng không đáng kể); không dùng các cột đã sửa ở v2.1.",
}


# Lý do KHÔNG copy, theo mẫu tên file (thứ tự ưu tiên). Mọi file trong 2 zip phải khớp một quy tắc -> không bỏ sót.
EXCLUDE_RULES = [
    (r"/buildings_v[12]\.", "Bộ dữ liệu cũ – đã thay bằng buildings_v2_reviewed (v2.1)"),
    (r"rooftop_polygons_v1\.", "Đa giác từng mảnh mái WB – đầu vào kỹ thuật của Tuần 1; hình học WB đã có trong buildings_v2_reviewed"),
    (r"rooftop_clean_v1\.(gpkg|parquet|xlsx)$", "Trùng nội dung với rooftop_clean_v1.csv đã copy"),
    (r"/data/raw/", "Dữ liệu gốc (WB, ranh phường) – có sẵn trong thư mục dữ liệu gốc của nhóm; không cần để làm tiếp"),
    (r"\.(py|bat)$|requirements\.txt$", "Code/cấu hình cũ – chỉ để tái lập lịch sử; logic mới ở src/10–19"),
    (r"(README\.md|BaoCao_.*\.docx|HUONG_DAN_.*\.docx|features_summary_report\.md|features_v2_report\.md)$",
     "Báo cáo/hướng dẫn của phiên bản cũ (mô tả v1/v2) – thay bằng HuongDan_BanGiao_v2.1.docx và báo cáo feedback"),
    (r"(data_dictionary_buildings_v[12]\.|TuDien_Bien\.md|data_schema\.md)", "Từ điển/schema cũ – thay bằng data_dictionary_v2_1.csv + feature_eligibility_matrix.xlsx"),
    (r"acceptance_test", "Kiểm thử phiên bản cũ – không làm bằng chứng; xem acceptance_test_v2.1.csv"),
    (r"(baseline_area_only|spatial_cv_area_only_kwh)\.csv$", "Kết quả mô hình sơ bộ trên v1 với CV khối 2 km (rò rỉ pixel) – Hào chạy lại trên v2.1"),
    (r"(climate_by_city|source_stats|feature_summary_v2|feature_by_city_source_v2|ward_summary_v2|policy_priority_summary|spatial_blocks_summary|osm_landuse_crosstab)\.csv$",
     "Thống kê tính trên v1/v2 – đã tính lại trên v2.1 trong bang_tong_hop_v2_1/"),
    (r"wb_top150_match_summary\.csv$", "Thay bằng wb_reference_match_audit.csv (thư mục kiểm định)"),
    (r"/results/maps/", "Bản đồ Tuần 2 – đã vẽ lại trên v2.1 trong ban_do_v2_1/ của gói này"),
]


def copy_old_parts():
    import re
    base = PKG / REF_DIR_NAME
    n = {}
    inv = []
    for zpath in (WEEK1_ZIP, WEEK2_ZIP):
        with zipfile.ZipFile(zpath) as z:
            for m in z.namelist():
                mm = m.replace("\\", "/")
                if mm.endswith("/"):
                    continue
                hit = next(((p, d) for zp, p, d in OLD_PARTS if zp == zpath and mm.startswith(p)), None)
                if hit:
                    prefix, dest = hit
                    rel = mm[len(prefix):] if prefix.endswith("/") else mm.rsplit("/", 1)[-1]
                    out = base / dest / rel
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_bytes(z.read(m))
                    top = dest.split("/")[0]
                    n[top] = n.get(top, 0) + 1
                    inv.append({"zip": zpath.name, "file": mm, "status": "ĐÃ COPY", "where_or_reason": f"{REF_DIR_NAME}/{dest}/{rel}"})
                else:
                    reason = next((why for pat, why in EXCLUDE_RULES if re.search(pat, mm)), None)
                    if reason is None:
                        raise RuntimeError(f"File chưa được phân loại: {mm}")
                    inv.append({"zip": zpath.name, "file": mm, "status": "KHÔNG COPY", "where_or_reason": reason})
    pd.DataFrame(inv).to_csv(base / "danh_sach_file_zip_cu.csv", index=False, encoding="utf-8-sig")
    lines = ["# ĐỌC TRƯỚC – Tài liệu tham khảo lấy từ bài nộp Tuần 1 và Tuần 2\n",
             "Các file trong thư mục này được copy NGUYÊN từ `TaskA_Tuan1_nop.zip` và `TaskA_Tuan2_nop.zip`, chỉ gồm những phần **còn dùng được**. "
             "Dữ liệu và số liệu chính thức luôn lấy từ `buildings_v2_reviewed` (v2.1) ở thư mục cha.\n",
             "| Thư mục | Số file | Dùng thế nào |", "|---|---|---|"]
    for k, v in REF_NOTES.items():
        lines.append(f"| `{k}` | {n.get(k, 0)} | {v} |")
    invdf = pd.DataFrame(inv)
    excl = invdf[invdf["status"] == "KHÔNG COPY"].groupby("where_or_reason")["file"].apply(
        lambda s: ", ".join(sorted({f.rsplit("/", 1)[-1] for f in s}))).reset_index()
    lines += ["", f"**Toàn bộ {len(invdf)} file trong hai zip cũ đã được rà soát** ({(invdf.status == 'ĐÃ COPY').sum()} copy, "
              f"{(invdf.status == 'KHÔNG COPY').sum()} không copy). Danh sách từng file: `danh_sach_file_zip_cu.csv`.\n",
              "Các file KHÔNG copy và lý do:\n", "| Lý do | File |", "|---|---|"]
    for _, row in excl.iterrows():
        lines.append(f"| {row['where_or_reason']} | {row['file']} |")
    lines.append("\nNếu cần xem lịch sử, mở hai file zip gốc.")
    (base / "DOC_TRUOC.md").write_text("\n".join(lines), encoding="utf-8")
    return n, invdf


SUM_DIR = "bang_tong_hop_v2_1"
MAP_DIR = "ban_do_v2_1"


def summary_tables(r):
    """Tính lại các bảng tổng hợp của Tuần 2 trên v2.1 (chỉ dòng eligible_for_portfolio_v2_1)."""
    out = PKG / SUM_DIR
    out.mkdir()
    d = pd.DataFrame(r.drop(columns="geometry"))
    el = d[d["eligible_for_portfolio_v2_1"]]
    ward = el.groupby(["province", "ward_code", "ward_name_new", "ward_area_km2"], as_index=False).agg(
        n_eligible=("building_id", "count"), n_wb=("source", lambda s: int((s == "survey_wb").sum())),
        n_osm=("source", lambda s: int((s != "survey_wb").sum())), n_public=("is_public_facility", "sum"),
        total_area_m2=("roof_area_m2", "sum"), median_area_m2=("roof_area_m2", "median"),
        total_kwp_formula=("potential_capacity_kwp_formula", "sum"),
        total_kwh_year_formula=("potential_generation_kwh_year_formula", "sum"),
        mean_pvout_daily=("pvout_daily", "mean")).sort_values(["province", "total_kwh_year_formula"], ascending=[True, False])
    pol = el.groupby(["province", "source", "policy_segment"], as_index=False).agg(
        n_buildings=("building_id", "count"), total_area_m2=("roof_area_m2", "sum"),
        total_kwp_formula=("potential_capacity_kwp_formula", "sum"),
        total_kwh_year_formula=("potential_generation_kwh_year_formula", "sum"), median_area_m2=("roof_area_m2", "median"))
    src = el.groupby("source", as_index=False).agg(
        n=("building_id", "count"), area_p10=("roof_area_m2", lambda s: s.quantile(.1)), area_median=("roof_area_m2", "median"),
        area_p90=("roof_area_m2", lambda s: s.quantile(.9)), coverage_250m_median=("building_coverage_250m", "median"),
        coverage_excl_self_median=("building_coverage_250m_excl_self", "median"), neighbor_250m_median=("neighbor_count_250m", "median"),
        pvout_daily_mean=("pvout_daily", "mean"), total_kwh_year_formula=("potential_generation_kwh_year_formula", "sum"))
    lu = pd.crosstab([el["source"], el["osm_landuse_class"]], el["building_type"], margins=True).reset_index()
    cv = d.groupby("province").agg(n_buildings=("building_id", "count"), n_eligible=("eligible_for_portfolio_v2_1", "sum"),
                                   n_wards=("ward_code", "nunique"), n_raster_blocks=("raster_block_id", "nunique"),
                                   n_cv_group_v2_1=("cv_group_v2_1", "nunique")).reset_index()
    gs = d.groupby("cv_group_v2_1").size()
    cv["largest_cv_group_overall"] = int(gs.max())
    num = [c for c in el.columns if pd.api.types.is_numeric_dtype(el[c]) and not pd.api.types.is_bool_dtype(el[c])
           and not c.startswith(("centroid", "repr_"))]
    fs = el[num].describe(percentiles=[.1, .25, .5, .75, .9]).T.reset_index().rename(columns={"index": "feature"})
    fs.insert(1, "n_missing", [int(el[c].isna().sum()) for c in fs["feature"]])
    clim = el.groupby("province")[["pvout_daily", "ghi_daily", "dif_daily", "temp_c", "pvout_cv_monthly"]].agg(["mean", "std", "min", "max"])
    clim.columns = ["_".join(c) for c in clim.columns]
    clim = clim.reset_index()
    tables = {"ward_summary_v2_1.csv": ward, "policy_priority_summary_v2_1.csv": pol, "source_summary_v2_1.csv": src,
              "osm_landuse_crosstab_v2_1.csv": lu, "cv_groups_summary_v2_1.csv": cv,
              "feature_summary_v2_1.csv": fs, "climate_by_city_v2_1.csv": clim}
    for name, t in tables.items():
        t.to_csv(out / name, index=False, encoding="utf-8-sig")
    (out / "GHI_CHU.md").write_text(
        "# Bảng tổng hợp tính lại trên v2.1\n\nThay cho các bảng cùng tên của Tuần 2 (tính trên v2). Chỉ gồm công trình "
        "`eligible_for_portfolio_v2_1 == True` (riêng cv_groups_summary tính trên cả 5.000 dòng). Sinh bởi `src/19_handoff_package.py`.\n\n"
        "| File | Nội dung | Ai dùng |\n|---|---|---|\n"
        "| ward_summary_v2_1.csv | Tổng hợp theo phường mới: số công trình, diện tích, kWp, kWh | Phương (ràng buộc công bằng phường), bản đồ |\n"
        "| policy_priority_summary_v2_1.csv | Theo thành phố × nguồn × phân khúc chính sách | Phương, slide bối cảnh chính sách |\n"
        "| source_summary_v2_1.csv | Theo nguồn: phân phối diện tích, mật độ v2.1, PVOUT, tổng kWh | Cả nhóm, slide dữ liệu |\n"
        "| osm_landuse_crosstab_v2_1.csv | landuse OSM × building_type theo nguồn | Mô tả |\n"
        "| cv_groups_summary_v2_1.csv | Số phường, khối raster, nhóm CV theo thành phố (thay spatial_blocks_summary) | Hào |\n"
        "| feature_summary_v2_1.csv | Thống kê mô tả (min, P10–P90, max, thiếu) mọi cột số | Cả nhóm, EDA |\n"
        "| climate_by_city_v2_1.csv | PVOUT, GHI, DIF, nhiệt độ, CV mùa vụ theo thành phố | Slide bối cảnh |\n"
        "\nSản lượng là ước tính công thức, không phải đo thực tế.\n", encoding="utf-8")
    return list(tables)


def main():
    if PKG.exists():
        shutil.rmtree(PKG)
    PKG.mkdir()
    for src, dst in FILES.items():
        shutil.copy2(src, PKG / dst)
    n_ref, inv = copy_old_parts()
    shutil.copytree(OUT_DIR / MAP_DIR, PKG / MAP_DIR)
    r = gpd.read_parquet(OUT_DIR / "buildings_v2_reviewed.parquet")
    sum_files = summary_tables(r)
    dd = pd.read_csv(RESULTS_DIR / "data_dictionary_v2_1.csv")
    acc = pd.read_csv(OUT_DIR / "acceptance_test_v2.1.csv")
    sha = hashlib.sha256((PKG / "buildings_v2_reviewed.parquet").read_bytes()).hexdigest()
    el = r[r["eligible_for_portfolio_v2_1"]]
    core = dd[dd["core_ml_X"]]
    sens = dd[dd["sensitivity_only"]]
    proh = dd[dd["prohibited_in_X"]]
    opt = dd[dd["optimization_variable"]]

    doc = Document()
    st = doc.styles["Normal"]; st.font.name = "Calibri"; st.font.size = Pt(11)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    doc.add_heading("Hướng dẫn bàn giao dữ liệu buildings_v2_reviewed (v2.1)", 0)
    doc.add_paragraph("Task A → Hào (mô hình ML, RQ1–RQ2) và Phương (tối ưu danh mục, RQ3–RQ4). "
                      "Đây là phiên bản dữ liệu đã chốt sau khi sửa theo feedback Tuần 1 và Tuần 2.")

    doc.add_heading("1. Điều cần nhớ", 1)
    bullets(doc, [
        "Chỉ dùng file buildings_v2_reviewed.parquet trong gói này (cột data_version = \"v2.1\"). "
        "KHÔNG dùng buildings_v2 trong TaskA_Tuan2_nop.zip nữa – bản đó còn lỗi coverage, phạm vi và rò rỉ fold.",
        f"Lọc dữ liệu phân tích: eligible_for_portfolio_v2_1 == True → {len(el):,} công trình (trên tổng {len(r):,}).".replace(",", "."),
        "Chia cross-validation: groups = cv_group_v2_1 (không dùng cv_group_site_block).",
        "Nhãn *_formula là ước tính bằng công thức (0,70 × 0,20 kWp/m² × PVOUT), không phải đo thực tế.",
        "OSM là footprint công trình, không phải mái nhà khảo sát. footprint_orientation_* là hướng footprint, không phải hướng mái/tấm pin.",
    ])

    doc.add_heading("2. Hai file zip cũ (TaskA_Tuan1_nop.zip, TaskA_Tuan2_nop.zip): còn dùng được không?", 1)
    doc.add_paragraph("Hai file zip cũ được GIỮ NGUYÊN, không sửa (để truy vết và vì pipeline v2.1 đọc dữ liệu từ chúng). "
                      "Nhưng chúng là bản cũ: không lấy dữ liệu trong đó để làm tiếp. Bảng dưới cho biết phần nào còn dùng được:")
    table(doc, ["File / nhóm file trong zip cũ", "Còn dùng được?", "Lý do / dùng gì thay"], [
        ["TUẦN 1 – buoc2_features_buildings_v1/data/buildings_v1.*", "KHÔNG",
         "Đã được thay bởi v2 rồi v2.1. Thiếu các đặc trưng mới; còn 6 công trình ngoài phạm vi; cv_group (khối 2 km) rò rỉ pixel raster. Dùng buildings_v2_reviewed."],
        ["TUẦN 1 – buoc1_lam_sach_v1/ (cleaning_log, data_quality_report, data_audit, data_dictionary, kiểm tra trùng/thiếu/ngoại lai, ban_do_kiem_tra.html, rooftop_clean_v1.csv)", "CÓ – tham khảo",
         "Làm sạch 499 mái WB; feedback không nêu lỗi ở phần này và v2.1 kế thừa nguyên. rooftop_clean_v1.csv có tên, địa chỉ, ghi chú khảo sát từng mái (nối theo building_id) – dùng cho slide/demo. Không cần cho mô hình."],
        ["TUẦN 1 – rooftop_polygons_v1.*, bản gpkg/parquet/xlsx của rooftop_clean_v1, data/raw/", "KHÔNG cần",
         "Đầu vào kỹ thuật/dữ liệu gốc; hình học WB đã có trong buildings_v2_reviewed, thông tin mô tả đã có trong rooftop_clean_v1.csv."],
        ["TUẦN 1 – results/eda_plots (5 hình EDA), eda_tables", "CÓ – mô tả",
         "Mô tả phân phối diện tích, bức xạ, mật độ điểm theo nguồn. Không dùng các cột đã sửa; chỉ còn tính cả 6/5.000 công trình ngoài phạm vi (ảnh hưởng không đáng kể)."],
        ["TUẦN 1 – baseline_area_only.csv, spatial_cv_area_only_kwh.csv", "CHỈ THAM KHẢO",
         "Kết quả sơ bộ trên buildings_v1, chia CV theo khối 2 km có rò rỉ pixel. Hào phải chạy lại trên v2.1 với cv_group_v2_1."],
        ["TUẦN 1 – DATA_SOURCES.md, osm_sampling_log.csv, crosstab_landuse_buildingtype.csv", "CÓ – tham khảo",
         "Vẫn đúng: nguồn dữ liệu, các bước lấy mẫu OSM, cách ánh xạ loại công trình WB."],
        ["TUẦN 1 – data_dictionary_buildings_v1, climate_by_city, source_stats, features_summary_report", "KHÔNG (đã thay)",
         "Từ điển: dùng data_dictionary_v2_1.csv. Thống kê: dùng bang_tong_hop_v2_1/."],
        ["TUẦN 2 – data/buildings_v2.*", "KHÔNG",
         "building_coverage_250m và neighbor_count_250m tính sai; 6 công trình ngoài phạm vi vẫn eligible; cv_group_site_block rò rỉ pixel; "
         "tên orientation_* dễ hiểu nhầm; in_wb_top150_ref bị coi như nhãn. Dùng buildings_v2_reviewed (các cột khác giữ nguyên giá trị)."],
        ["TUẦN 2 – docs/TuDien_Bien.md, docs/data_schema.md, results/data_dictionary_buildings_v2.*", "KHÔNG (đã thay)",
         "Tên cột, nhóm CV và cách chia nhóm biến đã đổi. Dùng data_dictionary_v2_1.csv và feature_eligibility_matrix.xlsx."],
        ["TUẦN 2 – results/maps (4 PNG, bản đồ HTML)", "KHÔNG (đã vẽ lại)",
         "Đã vẽ lại trên v2.1 trong thư mục ban_do_v2_1/ của gói này (5 PNG 300 DPI + bản đồ tương tác): loại 6 công trình ngoài phạm vi, "
         "vẽ ranh TP cũ, hiển thị khối CV v2.1, thêm bản đồ mật độ 250 m theo công thức mới."],
        ["TUẦN 2 – feature_summary_v2, feature_by_city_source_v2, ward_summary_v2, policy_priority_summary, spatial_blocks_summary", "KHÔNG cho số liệu chính thức",
         "Tính trên v2 (coverage/neighbor cũ, gồm 6 công trình ngoài phạm vi, nhóm CV cũ). ĐÃ TÍNH LẠI trên v2.1 trong thư mục bang_tong_hop_v2_1/ của gói này."],
        ["TUẦN 2 – wb_top150_match_summary.csv", "KHÔNG (đã thay)", "Dùng wb_reference_match_audit.csv (có IoU, manual_review, match_status)."],
        ["TUẦN 2 – acceptance_test_summary.csv (7/7 PASS)", "KHÔNG làm bằng chứng",
         "Không chứng minh phạm vi hay công thức đúng. Bằng chứng mới: acceptance_test_v2.1.csv (14/14) và scope_validation_report.md."],
        ["Code, README, báo cáo Word, hướng dẫn review Tuần 1–2", "CHỈ ĐỂ TÁI LẬP / LỊCH SỬ",
         "Mô tả phiên bản cũ. Không dùng để tạo dữ liệu mới; logic đã sửa nằm ở src/10–19 của thư mục TaskA_sua_feedback_v2.1, hướng dẫn mới là file này."],
    ])
    doc.add_paragraph("Quy tắc ngắn gọn: dữ liệu, số liệu và bản đồ → chỉ lấy từ gói v2.1 này; tài liệu làm sạch, nguồn dữ liệu, hình EDA → "
                      "có thể lấy từ zip cũ. Nếu không chắc, kiểm tra cột data_version: phải là \"v2.1\".")
    p = doc.add_paragraph()
    p.add_run(f"Để dễ xem, các phần còn dùng được đã được copy sẵn vào thư mục {REF_DIR_NAME}/ trong gói này "
              "(không cần mở zip cũ). Đọc file DOC_TRUOC.md trong thư mục đó trước:").bold = True
    table(doc, ["Thư mục con", "Số file", "Nội dung"], [[k, n_ref.get(k, 0), v] for k, v in REF_NOTES.items()])
    doc.add_paragraph(f"Đã rà soát toàn bộ {len(inv)} file trong hai zip cũ: {int((inv.status == 'ĐÃ COPY').sum())} file copy vào gói, "
                      f"{int((inv.status == 'KHÔNG COPY').sum())} file không copy. Lý do cho từng file nằm trong {REF_DIR_NAME}/danh_sach_file_zip_cu.csv.")

    doc.add_heading("3. Nội dung gói", 1)
    table(doc, ["File", "Dùng để"], [
        ["buildings_v2_reviewed.parquet", "Dữ liệu chính cho Python (có geometry, EPSG:4326)"],
        ["buildings_v2_reviewed.gpkg", "Mở trên QGIS (layer buildings_v2_reviewed)"],
        ["buildings_v2_reviewed.csv", "Bảng phẳng không geometry (UTF-8 BOM, mở được bằng Excel)"],
        ["feature_eligibility_matrix.xlsx", "Biến nào được dùng cho mục đích nào"],
        ["data_dictionary_v2_1.csv", "Ý nghĩa, đơn vị, nhóm của từng cột"],
        ["data_change_log.md", "Thay đổi so với v2 (để truy vết)"],
        [f"{SUM_DIR}/", "Bảng tổng hợp tính lại trên v2.1 (theo phường, phân khúc chính sách, nguồn, landuse, nhóm CV) – thay các bảng Tuần 2"],
        [f"{MAP_DIR}/", "5 bản đồ PNG 300 DPI + bản đồ tương tác vẽ lại trên v2.1 (mở xem_ban_do_v2_1.html; HTML tương tác cần Internet để tải nền)"],
        [f"{REF_DIR_NAME}/", "Phần còn dùng được của bài Tuần 1–2 (làm sạch WB + bản đồ kiểm tra WB + tên/địa chỉ mái WB, nguồn dữ liệu, hình EDA) – xem mục 2"],
        ["DOC_TRUOC.md", "Bản tóm tắt ngắn của hướng dẫn này (cho người không mở Word)"],
    ])
    doc.add_paragraph(f"Kích thước: {len(r):,} dòng × {len(r.columns)} cột. SHA-256 của file parquet: {sha}".replace(",", "."))

    doc.add_heading("4. Thay đổi so với v2 ảnh hưởng tới code của bạn", 1)
    table(doc, ["Trong v2", "Trong v2.1", "Việc cần sửa"], [
        ["eligible_for_portfolio", "eligible_for_portfolio_v2_1 (đã loại 6 công trình nằm trong phần đất Quảng Nam/Bình Dương cũ)", "Đổi cột lọc"],
        ["cv_group_site_block", "cv_group_v2_1 (khối căn theo lưới raster, 0 rò rỉ pixel)", "Đổi groups trong GroupKFold"],
        ["orientation_deg / _sin2 / _cos2", "footprint_orientation_deg / _sin2 / _cos2", "Đổi tên cột"],
        ["in_wb_top150_ref", "wb_ref150_geom_candidate, wb_ref150_match_status", "Đổi tên; chỉ dùng mô tả, không làm nhãn"],
        ["building_coverage_250m (cộng cả polygon)", "building_coverage_250m (giao hình học) + building_coverage_250m_excl_self", "Giá trị đã đổi; nếu đưa vào mô hình dùng bản excl_self"],
        ["neighbor_count_250m", "Đã loại chính công trình đúng cách (WB không đếm footprint OSM trùng)", "Giá trị đã đổi"],
        ["rectangularity, solidity", "Đã chặn ≤ 1", "Không cần sửa"],
    ])
    doc.add_paragraph("Các cột khác giữ nguyên giá trị so với v2.")

    doc.add_heading("5. Dành cho Hào – mô hình ML", 1)
    doc.add_paragraph(f"X chính gồm {len(core)} biến hình học (Core ML feature):")
    table(doc, ["Biến", "Đơn vị", "Ghi chú"], core[["column", "unit", "reason_or_note"]].values.tolist())
    doc.add_paragraph("Mẫu code:")
    code(doc, "import geopandas as gpd, pandas as pd\n"
              "df = gpd.read_parquet('buildings_v2_reviewed.parquet')\n"
              "df = df[df['eligible_for_portfolio_v2_1']]\n"
              "m = pd.read_excel('feature_eligibility_matrix.xlsx', sheet_name='1_Ma_tran_feature')\n"
              "CORE = m.loc[m['core_ml_X'], 'column'].tolist()\n"
              "X, y = df[CORE], df['potential_generation_kwh_year_formula']\n"
              "groups = df['cv_group_v2_1']   # GroupKFold(n_splits=5), seed 0..4")
    doc.add_paragraph("Lưu ý khi báo kết quả:")
    bullets(doc, [
        "Luôn báo R² của mô hình chỉ-diện-tích cạnh mô hình đầy đủ: nhãn ≈ 0,14 × diện tích × PVOUT nên mô hình dễ học lại công thức.",
        "Kết quả chính dùng chia theo cv_group_v2_1; chia ngẫu nhiên chỉ để so sánh.",
        "cv_group_v2_1 dựa trên khối ≈ 2,8 km (lớn hơn quy ước 1–2 km) vì đây là ô nhỏ nhất không làm rò rỉ pixel bức xạ giữa train và validation. "
        "Khi viết phương pháp, ghi rõ ngoại lệ này; có thể chạy thêm GroupKFold theo spatial_block_id (2 km) để báo độ nhạy.",
        "Chuyển giao TP.HCM ↔ Đà Nẵng: chỉ so OSM với OSM (WB chỉ có ở TP.HCM); không dùng biến bức xạ/mùa vụ vì chúng gần như là mã thành phố.",
        f"Sensitivity-only ({len(sens)} biến, ví dụ pvout_daily, ghi_daily, building_coverage_250m_excl_self, dist_to_major_road_m): "
        "chỉ thêm trong mô hình mở rộng và báo riêng.",
    ])
    doc.add_paragraph("Tuyệt đối không đưa vào X (Leakage/prohibited):")
    groups_p = [
        ["Nhãn và thừa số nhãn", "usable_roof_area_m2, potential_capacity_kwp_formula, potential_generation_kwh_year_formula, annual_pvout_kwh_kwp, generation_kwh_m01..m12_formula"],
        ["Định danh, nguồn, tọa độ", "building_id, source_id, source, province, ward_code, centroid_*, repr_*"],
        ["Nhóm CV, pixel, khối", "cv_group*, spatial_block*, raster_block_id, pvout_pixel_id, ghi_pixel_id, site_group, site_size"],
        ["Cờ lọc và ghép", "eligible_*, in_study_scope, surveyor_excluded, survey_note_uncertain, raster_missing, wb_ref150_geom_candidate"],
        ["Phụ thuộc cách lấy mẫu", "block_building_count_sample, size_tier, is_public_facility, policy_segment"],
    ]
    table(doc, ["Nhóm", "Cột"], groups_p)
    doc.add_paragraph(f"(Tổng {len(proh)} cột – danh sách đầy đủ trong feature_eligibility_matrix.xlsx.)")

    doc.add_heading("6. Dành cho Phương – tối ưu danh mục", 1)
    doc.add_paragraph(f"{len(opt)} cột được đánh dấu optimization_variable:")
    opt_short = opt[~opt["column"].str.startswith("generation_kwh_m")][["column", "optimization_role"]].values.tolist()
    opt_short.append(["generation_kwh_m01..m12_formula", "Sản lượng tháng (kịch bản mùa vụ)"])
    table(doc, ["Cột", "Vai trò"], opt_short)
    code(doc, "cand = df[df['eligible_for_portfolio_v2_1']]\n"
              "benefit = cand['potential_generation_kwh_year_formula']   # kWh/năm\n"
              "size    = cand['potential_capacity_kwp_formula']          # kWp (nhân đơn giá → chi phí)\n"
              "# ràng buộc: ward_code (công bằng phường), is_public_facility (Chỉ thị 10), province")
    bullets(doc, [
        "Baseline bắt buộc: xếp theo diện tích (roof_area_m2), theo sản lượng và theo lợi ích/chi phí.",
        f"Bảng tổng hợp theo phường và phân khúc chính sách (đã tính trên v2.1): {SUM_DIR}/ward_summary_v2_1.csv, {SUM_DIR}/policy_priority_summary_v2_1.csv.",
        f"Tên/địa chỉ mái WB để trình bày danh mục: {REF_DIR_NAME}/1_lam_sach_WB_tuan1/rooftop_clean_v1.csv (cột building_name, address, nối theo building_id).",
        "WB có 3 công trình survey_note_uncertain = True: dùng cho kịch bản bất định.",
        "Lợi ích là ước tính công thức; mọi kết luận cần ghi đó là tiềm năng kỹ thuật ước tính.",
    ])

    doc.add_heading("7. Thống kê nhanh", 1)
    s = el.groupby(["province", "source"]).agg(n=("building_id", "count"), area=("roof_area_m2", "median"),
                                             kwh=("potential_generation_kwh_year_formula", "sum")).reset_index()
    table(doc, ["Thành phố", "Nguồn", "Số công trình eligible", "Diện tích trung vị (m²)", "Tổng sản lượng ước tính (GWh/năm)"],
          [[a, b, f"{n:,}".replace(",", "."), f"{ar:,.0f}".replace(",", "."), f"{k / 1e6:,.1f}".replace(".", ",")] for a, b, n, ar, k in s.values])
    doc.add_paragraph("Hai nguồn khác cách chọn mẫu (WB chọn mái lớn, OSM lấy ngẫu nhiên), nên không so sánh trực tiếp WB với OSM.")

    doc.add_heading("8. Hạn chế đã biết", 1)
    bullets(doc, [
        "Nhãn kWp/kWh tính bằng công thức, không có số đo điện thực tế.",
        "28/150 cặp ghép mái tham khảo cần người kiểm tra ảnh (manual_review); không dùng làm ground truth.",
        "Mật độ 250 m phụ thuộc độ đầy đủ của OSM; mẫu số gồm cả mặt nước.",
        "Bức xạ GSA độ phân giải ~0,9 km: nhiều công trình chung một pixel, gần như hằng số trong một thành phố.",
    ])
    doc.add_heading("9. Trạng thái kiểm thử", 1)
    doc.add_paragraph(f"Acceptance test v2.1: {(acc.status == 'PASS').sum()}/{len(acc)} PASS (chi tiết: outputs/acceptance_test_v2.1.csv trong thư mục TaskA_sua_feedback_v2.1).")
    doc.add_paragraph("Có thắc mắc về dữ liệu: báo Task A trong 24 giờ thay vì tự suy diễn (quy tắc 5 của nhóm).")
    doc.save(PKG / "HuongDan_BanGiao_v2.1.docx")

    (PKG / "DOC_TRUOC.md").write_text("\n".join([
        "# Gói bàn giao dữ liệu v2.1 – đọc trước\n",
        "Hướng dẫn đầy đủ: **HuongDan_BanGiao_v2.1.docx**. Tóm tắt:\n",
        f"1. Chỉ dùng `buildings_v2_reviewed.parquet` (`data_version = v2.1`, SHA-256 `{sha}`). Không dùng buildings_v1/v2 trong zip Tuần 1–2.",
        f"2. Lọc `eligible_for_portfolio_v2_1 == True` → {len(el)} công trình. Chia CV: `groups = cv_group_v2_1`.",
        "3. Biến được dùng cho mục đích nào: `feature_eligibility_matrix.xlsx` (Core 12 biến hình học cho Hào; cột optimization_variable cho Phương).",
        "4. Nhãn `*_formula` là ước tính công thức, không phải đo thực tế. OSM là footprint, không phải mái khảo sát.",
        "",
        "| Thư mục / file | Nội dung |", "|---|---|",
        "| `buildings_v2_reviewed.*` | Dữ liệu chốt (parquet cho Python, gpkg cho QGIS, csv cho Excel) |",
        "| `feature_eligibility_matrix.xlsx`, `data_dictionary_v2_1.csv` | Phân loại biến, từ điển biến |",
        "| `data_change_log.md` | Thay đổi so với v2 |",
        f"| `{SUM_DIR}/` | Bảng tổng hợp tính lại trên v2.1 (phường, phân khúc chính sách, nguồn, landuse, nhóm CV) |",
        f"| `{MAP_DIR}/` | Bộ bản đồ vẽ lại trên v2.1 – mở `xem_ban_do_v2_1.html` |",
        f"| `{REF_DIR_NAME}/` | Phần còn dùng được của bài Tuần 1–2; đọc `{REF_DIR_NAME}/DOC_TRUOC.md` |",
    ]), encoding="utf-8")

    zpath = BASE_DIR / "ban_giao_v2.1.zip"
    if zpath.exists():
        zpath.unlink()
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(PKG.rglob("*")):
            if f.is_file():
                z.write(f, f"ban_giao_v2.1/{f.relative_to(PKG).as_posix()}")
    print(f"OK -> {PKG} và {zpath} ({zpath.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
