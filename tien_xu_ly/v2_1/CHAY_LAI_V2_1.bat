@echo off
REM Chay lai toan bo pipeline kiem dinh Task A Tuan 3 (buildings_v2 -> buildings_v2_reviewed v2.1)
REM Can: TaskA_Tuan1_nop.zip, TaskA_Tuan2_nop.zip va du lieu goc trong thu muc cha (hoac dat PRJ_ML_RAW_DIR)
set PYTHONIOENCODING=utf-8
cd /d "%~dp0src"
py 10_extract_reference_boundaries.py || goto :err
py 11_scope_validation.py || goto :err
py 12_geometry_audit.py || goto :err
py 13_building_coverage_v2.py || goto :err
py 14_radiation_audit.py || goto :err
py 15_source_comparison.py || goto :err
py 16_build_reviewed_dataset.py || goto :err
py 17_acceptance_test_v2_1.py || goto :err
py 20_build_maps_v2_1.py || goto :err
py 18_feedback_report.py || goto :err
py 19_handoff_package.py || goto :err
echo HOAN TAT.
exit /b 0
:err
echo LOI - dung pipeline.
exit /b 1
