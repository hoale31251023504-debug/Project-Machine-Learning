"""Ghép tpl.html, solver.js, data.json và phông chữ thành docs/index.html.

python build.py [file đầu ra]. Phông lấy từ f/package/files (gói npm @fontsource/be-vietnam-pro) nếu có,
không thì lấy lại phần phông đang nhúng trong docs/index.html.
"""
import base64
import hashlib
import re
import sys
from pathlib import Path

from duong_dan import ROOT

HERE = Path(__file__).resolve().parent
PAGE = ROOT / "docs/index.html"
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else PAGE
RANGES = {"vietnamese": "U+0102-0103,U+0110-0111,U+0128-0129,U+0168-0169,U+01A0-01A1,U+01AF-01B0,U+0300-0301,U+0303-0304,U+0308-0309,U+0323,U+0329,U+1EA0-1EF9,U+20AB",
          "latin": "U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD"}


def fonts():
    folder = HERE / "f/package/files"
    if not folder.exists():
        found = re.findall(r'@font-face\{font-family:"Be Vietnam Pro".*?\}\n', PAGE.read_text(encoding="utf-8"))
        assert len(found) == 6, "Không tìm thấy đủ 6 phông trong docs/index.html"
        return "".join(found)
    css = ""
    for w in (400, 600, 800):
        for s, u in RANGES.items():
            b = base64.b64encode((folder / f"be-vietnam-pro-{s}-{w}-normal.woff2").read_bytes()).decode()
            css += f'@font-face{{font-family:"Be Vietnam Pro";font-weight:{w};src:url(data:font/woff2;base64,{b}) format("woff2");unicode-range:{u}}}\n'
    return css


def text(name):
    return (HERE / name).read_text(encoding="utf-8")


html = (text("tpl.html").replace("/*FONT*/", fonts()).replace("/*SOLVER*/", text("solver.js"))
        .replace("/*DATA*/", text("data.json").replace("</", "<\\/")))
OUT.write_text(html, encoding="utf-8")
print(OUT, len(html) // 1024, "KB, SHA-256", hashlib.sha256(html.encode()).hexdigest())
