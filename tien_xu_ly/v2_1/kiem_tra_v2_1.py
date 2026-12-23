"""
kiem_tra_v2_1.py – Kiểm tra file dữ liệu đang dùng có đúng bản chốt v2.1 không.

Cách dùng (đặt cạnh buildings_v2_reviewed.parquet, hoặc truyền đường dẫn):
    py kiem_tra_v2_1.py
    py kiem_tra_v2_1.py "D:\\duong\\dan\\buildings_v2_reviewed.parquet"
Chỉ cần pandas + pyarrow. Kết quả PASS nghĩa là file trùng từng byte với bản chốt trong MANIFEST.md.
"""
import hashlib
import sys
from pathlib import Path

import pandas as pd

try:  # cửa sổ lệnh Windows mặc định không in được tiếng Việt
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

# Giá trị chốt – điền tự động bởi src/21_manifest.py từ file thật
EXPECTED_SHA256 = "4b81ce4329e7bdec34c0435d063ef2f4fb18f3d65e56798079e2905b57b1f02b"
EXPECTED_ROWS = 5000
EXPECTED_COLS = 116
EXPECTED_ELIGIBLE = 4980

path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("buildings_v2_reviewed.parquet")
if not path.exists():
    sys.exit(f"Không thấy file: {path}")
sha = hashlib.sha256(path.read_bytes()).hexdigest()
df = pd.read_parquet(path)
checks = [
    ("SHA-256 trùng bản chốt", sha == EXPECTED_SHA256, sha),
    ("Số dòng", len(df) == EXPECTED_ROWS, len(df)),
    ("Số cột (gồm geometry)", df.shape[1] == EXPECTED_COLS, df.shape[1]),
    ("data_version = v2.1", "data_version" in df and set(df["data_version"].unique()) == {"v2.1"},
     sorted(df["data_version"].unique()) if "data_version" in df else "không có cột"),
    ("Số công trình eligible_for_portfolio_v2_1", "eligible_for_portfolio_v2_1" in df and int(df["eligible_for_portfolio_v2_1"].sum()) == EXPECTED_ELIGIBLE,
     int(df["eligible_for_portfolio_v2_1"].sum()) if "eligible_for_portfolio_v2_1" in df else "không có cột"),
]
for name, ok, val in checks:
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {val}")
print("KẾT LUẬN:", "ĐÚNG bản chốt v2.1" if all(c[1] for c in checks) else "KHÔNG phải bản chốt v2.1 – báo lại Như")
