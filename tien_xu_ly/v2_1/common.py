"""
common.py - Hàm dùng chung cho pipeline kiểm định Task A – sửa theo feedback Tuần 1 & Tuần 2 (buildings_v2 -> v2.1).

Nguyên tắc:
- Chỉ ĐỌC dữ liệu Tuần 1/Tuần 2 (trực tiếp từ TaskA_Tuan1_nop.zip, TaskA_Tuan2_nop.zip) và dữ liệu gốc.
- Không ghi đè buildings_v2. Mọi đầu ra nằm trong thư mục TaskA_sua_feedback_v2.1/.
- Đo diện tích/khoảng cách ở đúng UTM: TP.HCM EPSG:32648, Đà Nẵng EPSG:32649.
"""
import io
import os
import zipfile
from pathlib import Path

import geopandas as gpd
import pandas as pd

SRC_DIR = Path(__file__).resolve().parent
BASE_DIR = SRC_DIR.parent
OUT_DIR = BASE_DIR / "outputs"          # 10 file output bắt buộc
RESULTS_DIR = BASE_DIR / "results"      # bảng trung gian, bằng chứng chi tiết
REF_DIR = BASE_DIR / "data" / "reference"
for d in (OUT_DIR, RESULTS_DIR, REF_DIR):
    d.mkdir(parents=True, exist_ok=True)


def _raw_dir():
    p = os.environ.get("PRJ_ML_RAW_DIR")
    if p and Path(p).exists():
        return Path(p)
    for cand in (BASE_DIR.parent, Path(r"C:\prj ML")):
        if (cand / "TaskA_Tuan2_nop.zip").exists():
            return cand
    return Path(r"C:\prj ML")


RAW_DIR = _raw_dir()
WEEK1_ZIP = Path(os.environ.get("PRJ_ML_TASKA1_ZIP", RAW_DIR / "TaskA_Tuan1_nop.zip"))
WEEK2_ZIP = Path(os.environ.get("PRJ_ML_TASKA2_ZIP", RAW_DIR / "TaskA_Tuan2_nop.zip"))

HCMC_WARDS_GPKG = RAW_DIR / "HCMC_Wards_Clean (1).gpkg"
DN_WARDS_GPKG = RAW_DIR / "DaNang_Wards_Clean.gpkg"
OSM_GPKG = RAW_DIR / "vietnam-261106-free.gpkg" / "vietnam.gpkg"
OSM_PBF = RAW_DIR / "vietnam-261105.osm.pbf"
WB_MAP_DIR = RAW_DIR / "pv-solar-data" / "du lieu ban do"
WB_REF150_SHP = WB_MAP_DIR / "150 mai nha (tham khao).shp"
WB_DISTRICT_SHP = WB_MAP_DIR / "Ranh gioi quan.shp"
GSA_DIR = RAW_DIR / "vietnam_gisdata_ltaym_avgdailytotals_globalsolaratlas-v2_geotiff" / \
    "Vietnam_GISdata_LTAy_AvgDailyTotals_GlobalSolarAtlas-v2_GEOTIFF"

HCM = "TP. Hồ Chí Minh"
DN = "Đà Nẵng"
LOCAL_UTM = {HCM: "EPSG:32648", DN: "EPSG:32649"}
OLD_BOUNDARY_GPKG = REF_DIR / "old_province_boundaries_osm.gpkg"


def _read_zip_member(zpath, member):
    with zipfile.ZipFile(zpath) as z:
        names = {n.replace("\\", "/").casefold(): n for n in z.namelist()}
        key = member.replace("\\", "/").casefold()
        if key not in names:
            raise KeyError(f"Không thấy {member} trong {zpath}")
        return z.read(names[key])


def load_buildings_v2():
    """buildings_v2.parquet (read-only, từ TaskA_Tuan2_nop.zip)."""
    b = _read_zip_member(WEEK2_ZIP, "TaskA_Tuan2/data/buildings_v2.parquet")
    return gpd.read_parquet(io.BytesIO(b))


def load_week2_csv(name):
    return pd.read_csv(io.BytesIO(_read_zip_member(WEEK2_ZIP, f"TaskA_Tuan2/results/{name}")))


def load_wb_polygons_v1():
    """Đa giác mái WB (từng mảnh) từ Tuần 1."""
    b = _read_zip_member(WEEK1_ZIP, "PrJ ML moi nhat/buoc1_lam_sach_v1/rooftop_polygons_v1.parquet")
    return gpd.read_parquet(io.BytesIO(b))


def load_all_wards():
    """Toàn bộ 168 phường/xã TP.HCM mới và 94 phường/xã Đà Nẵng mới (KHÔNG lọc theo ID)."""
    h = gpd.read_file(HCMC_WARDS_GPKG).to_crs(4326)
    h["province_new"] = HCM
    d = gpd.read_file(DN_WARDS_GPKG).to_crs(4326)
    d["province_new"] = DN
    w = pd.concat([h, d], ignore_index=True)
    w["id_int"] = w["id"].astype(int)
    w["code"] = w["code"].astype(str)
    return gpd.GeoDataFrame(w, geometry="geometry", crs=4326)


def id_threshold_selected(w):
    """Quy tắc ID cũ trong load_scoped_wards() của Tuần 2 - chỉ để ĐỐI CHIẾU."""
    return ((w["province_new"] == HCM) & (w["id_int"] >= 26737)) | \
           ((w["province_new"] == DN) & (w["id_int"] <= 20332))


def load_old_boundaries():
    if not OLD_BOUNDARY_GPKG.exists():
        raise FileNotFoundError("Chạy src/10_extract_reference_boundaries.py trước.")
    return gpd.read_file(OLD_BOUNDARY_GPKG)


def md_table(df, floatfmt=".4f", index=False):
    """Bảng Markdown không cần thư viện tabulate."""
    d = df.reset_index() if index else df
    def f(v):
        if isinstance(v, (bool,)) or str(type(v)).endswith("bool_'>"):
            return str(bool(v))
        if isinstance(v, float):
            return "" if v != v else format(v, floatfmt)
        return str(v).replace("|", "/").replace("\n", " ")
    lines = ["| " + " | ".join(map(str, d.columns)) + " |", "|" + "---|" * len(d.columns)]
    for row in d.itertuples(index=False):
        lines.append("| " + " | ".join(f(v) for v in row) + " |")
    return "\n".join(lines)


def md_to_docx(md_text, out_path):
    """Chuyển Markdown đơn giản (tiêu đề, bảng, gạch đầu dòng, code, **đậm**, `mã`) sang .docx."""
    import re
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor

    doc = Document()
    st = doc.styles["Normal"]; st.font.name = "Calibri"; st.font.size = Pt(10.5)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")

    def runs(par, text, size=None, color=None, bold=False):
        for part in re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text):
            if not part:
                continue
            if part.startswith("**"):
                r = par.add_run(part[2:-2]); r.bold = True
            elif part.startswith("`"):
                r = par.add_run(part[1:-1]); r.font.name = "Consolas"
            else:
                r = par.add_run(part.replace("*", ""))
            r.bold = r.bold or bold
            if size:
                r.font.size = Pt(size)
            if color:
                r.font.color.rgb = color

    lines = md_text.splitlines()
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].startswith("```"):
                j += 1
            p = doc.add_paragraph(); r = p.add_run("\n".join(lines[i + 1:j])); r.font.name = "Consolas"; r.font.size = Pt(9)
            i = j + 1
            continue
        if ln.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r"-+", c) for c in cells if c):
                    rows.append(cells)
                i += 1
            t = doc.add_table(rows=0, cols=len(rows[0])); t.style = "Table Grid"
            for k, row in enumerate(rows):
                cells = t.add_row().cells
                for c, v in zip(cells, row):
                    c.text = ""
                    if k == 0:
                        runs(c.paragraphs[0], v, 9.5, RGBColor(0xFF, 0xFF, 0xFF), True)
                        tcPr = c._tc.get_or_add_tcPr(); shd = OxmlElement("w:shd")
                        shd.set(qn("w:val"), "clear"); shd.set(qn("w:fill"), "1F4E78"); tcPr.append(shd)
                    else:
                        runs(c.paragraphs[0], v, 9)
            doc.add_paragraph()
            continue
        m = re.match(r"(#{1,4})\s+(.*)", ln)
        if m:
            doc.add_heading(m.group(2).replace("`", ""), min(len(m.group(1)) - 1, 3) if len(m.group(1)) > 1 else 0)
        elif re.match(r"\s*[-*]\s+", ln):
            runs(doc.add_paragraph(style="List Bullet"), re.sub(r"^\s*[-*]\s+", "", ln))
        elif re.match(r"\s*\d+\.\s+", ln):
            runs(doc.add_paragraph(style="List Number"), re.sub(r"^\s*\d+\.\s+", "", ln))
        elif ln.startswith(">"):
            p = doc.add_paragraph(); runs(p, ln.lstrip("> ")); p.paragraph_format.left_indent = Pt(18)
        elif ln.strip():
            runs(doc.add_paragraph(), ln)
        i += 1
    doc.save(out_path)


def write_csv(df, path):
    df.to_csv(path, index=False, encoding="utf-8-sig")
    return path
