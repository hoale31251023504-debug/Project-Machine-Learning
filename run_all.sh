#!/usr/bin/env bash
# Chạy lại toàn bộ phân tích trên dữ liệu đã chốt, ghi vào results_chay_lai/ rồi so với results/.
# Muốn ghi đè bảng đã dùng trong báo cáo: RESULTS_DIR=results bash run_all.sh
set -euo pipefail
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
export RESULTS_DIR=${RESULTS_DIR:-results_chay_lai} PYTHONUNBUFFERED=1
mkdir -p "$RESULTS_DIR"

step() { echo; echo "== $(date +%H:%M:%S) $*"; "$PY" "$@"; }
step src/10_ml_benchmark.py
step src/11_shap_kmeans_rooftype.py
step src/20_extended_optimization.py
step src/21_portfolios.py
step src/22_osm_haircut_sweep.py
step src/23_allocation_sensitivity.py
step src/24_academic_checks.py
step src/99_verify.py
step src/98_compare_results.py "$RESULTS_DIR"
step tests/kiem_thu.py "$RESULTS_DIR/kiem_thu.md"
echo "== $(date +%H:%M:%S) xong"
