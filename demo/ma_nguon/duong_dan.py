"""Đường dẫn dùng chung cho mã nguồn demo. Mọi thứ lấy từ kho, trừ ranh giới hành chính gốc (đặt DEMO_RAW)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
V21 = ROOT / "data/buildings_v2_reviewed.parquet"
MODEL = ROOT / "data/buildings_model_ready.parquet"
PHUONG = ROOT / "results/doi_chieu/budget_scenarios_4methods_full_v3.csv"
EVIDENCE = ROOT / "demo/bang_chung_kiem_thu"
DEMO = Path(os.environ.get("DEMO_HTML", ROOT / "docs/index.html")).resolve()
CHROME = os.environ.get("CHROME_PATH", "/usr/bin/google-chrome")
# data.py cần HCMC_Wards_Clean.gpkg, DaNang_Wards_Clean.gpkg và old_province_boundaries_osm.gpkg, không có trong kho
RAW = Path(os.environ.get("DEMO_RAW", ROOT / "raw"))
