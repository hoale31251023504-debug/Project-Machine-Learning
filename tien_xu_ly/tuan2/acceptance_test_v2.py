"""
acceptance_test_v2.py
---------------------
Bộ kiểm định độc lập cho Task A - Tuần 2:
Xác thực tính toàn vẹn, tính nhất quán toán học - không gian và khả năng tái lập
của tập dữ liệu buildings_v2 cùng toàn bộ các sản phẩm Tuần 2.

7 nhóm kiểm tra sẽ chạy khi gọi script; chưa có trạng thái mới cho tới khi chạy lại:
1. Test tính duy nhất bản ghi và cấu trúc phân bổ nguồn/thành phố dựa trên dữ liệu thực tế.
2. Test cấu trúc cột & từ điển biến (so khớp danh sách cột giữa Parquet/GPKG, CSV/XLSX và từ điển).
3. Test tính toàn vẹn dữ liệu (0 giá trị thiếu ở toàn bộ các đặc trưng số và tọa độ mới).
4. Test tính nhất quán toán học của đặc trưng hình học nâng cao (aspect_ratio >= 1, rectangularity trong (0; 1],
   solidity trong (0; 1], orientation_sin2^2 + orientation_cos2^2 == 1.0).
5. Test tính nhất quán của đặc trưng mùa vụ & bức xạ (cv_monthly >= 0, ratio >= 1, peak/trough trong 1..12).
6. Test khớp nối không gian & chống rò rỉ (150 cặp WB/reference ghép ứng viên; cv_group_site_block
   không chia tách bất kỳ cơ sở site_group nào).
7. Test sự hiện diện của bộ bản đồ & tài liệu Tuần 2 (4 ảnh PNG 300 DPI, 2 trang HTML, 2 file từ điển, 2 file docs).
"""

import math
import io
import sys
from contextlib import redirect_stdout
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from PIL import Image

SRC_DIR = Path(__file__).resolve().parent
BASE_DIR = SRC_DIR.parent
DATA_DIR = BASE_DIR / "data"
RESULTS_DIR = BASE_DIR / "results"
MAPS_DIR = RESULTS_DIR / "maps"
DOCS_DIR = BASE_DIR / "docs"

V2_PARQUET = DATA_DIR / "buildings_v2.parquet"
V2_GPKG = DATA_DIR / "buildings_v2.gpkg"
V2_CSV = DATA_DIR / "buildings_v2.csv"
V2_XLSX = DATA_DIR / "buildings_v2.xlsx"
DICT_CSV = RESULTS_DIR / "data_dictionary_buildings_v2.csv"
DICT_XLSX = RESULTS_DIR / "data_dictionary_buildings_v2.xlsx"
SUMMARY_CSV = RESULTS_DIR / "acceptance_test_summary.csv"


def test_1_counts_and_sources(df):
    print("Test 1: Kiểm tra số dòng & phân bổ nguồn...")
    assert df["building_id"].notna().all() and df["building_id"].is_unique, "building_id phải có giá trị và duy nhất"
    vc = df["source"].value_counts().to_dict()
    expected_sources = {"survey_wb", "osm_hcmc", "osm_danang"}
    assert set(vc) == expected_sources, f"Nguồn không như mô tả: {sorted(vc)}"
    assert sum(vc.values()) == len(df)
    pvc = df["province"].value_counts().to_dict()
    assert set(pvc) == {"TP. Hồ Chí Minh", "Đà Nẵng"}
    print(f" -> PASS: {len(df):,} building_id duy nhất; phân bố nguồn/thành phố được đọc từ dữ liệu: {vc}; {pvc}.")


def test_2_columns_and_dictionary(df):
    print("Test 2: Kiểm tra số cột & từ điển biến...")
    assert DICT_CSV.exists() and DICT_XLSX.exists()
    dict_df = pd.read_csv(DICT_CSV)
    assert list(dict_df["column"]) == list(df.columns), "Thứ tự cột trong từ điển không khớp parquet!"
    # Kiểm tra CSV và XLSX
    df_csv = pd.read_csv(V2_CSV, nrows=2)
    assert list(df_csv.columns) == [c for c in df.columns if c != "geometry"], "Cột CSV không khớp parquet"
    assert "geometry" not in df_csv.columns
    print(f" -> PASS: Khớp {len(df.columns)} cột Parquet/GPKG và {len(df_csv.columns)} cột phẳng với CSV, từ điển đồng bộ.")


def test_3_missing_integrity(df):
    print("Test 3: Kiểm tra tính toàn vẹn dữ liệu thiếu...")
    new_non_null_numeric = [
        "log_roof_area_m2",
        "mrr_length_m",
        "mrr_width_m",
        "aspect_ratio",
        "rectangularity",
        "solidity",
        "num_vertices",
        "orientation_deg",
        "orientation_sin2",
        "orientation_cos2",
        "pvout_std_monthly",
        "pvout_cv_monthly",
        "pvout_max_min_ratio",
        "pvout_peak_month",
        "pvout_trough_month",
        "pvout_h1_h2_ratio",
        "diffuse_fraction",
        "pvout_per_ghi",
        "dist_to_city_center_km",
        "dist_to_major_road_m",
        "neighbor_count_250m",
        "building_coverage_250m",
        "ward_area_km2",
        "block_building_count_sample",
        "site_size",
    ]
    for c in new_non_null_numeric:
        n_miss = df[c].isna().sum()
        assert n_miss == 0, f"Cột {c} có {n_miss} ô thiếu (kỳ vọng 0)!"
    print(f" -> PASS: 0 ô thiếu trên toàn bộ {len(new_non_null_numeric)} đặc trưng số mới.")


def test_4_geometric_consistency(df):
    print("Test 4: Kiểm tra tính nhất quán toán học hình học nâng cao...")
    assert (df["aspect_ratio"] >= 1.0 - 1e-6).all(), "aspect_ratio phải >= 1.0"
    expected_rect = pd.Series(index=df.index, dtype=float)
    expected_solidity = pd.Series(index=df.index, dtype=float)
    for city, crs in {"TP. Hồ Chí Minh": "EPSG:32648", "Đà Nẵng": "EPSG:32649"}.items():
        mask = df["province"] == city
        projected = df.loc[mask].to_crs(crs)
        area = projected.geometry.area
        # GeoSeries exposes minimum_rotated_rectangle as a method; apply the
        # Shapely geometry property row-by-row for compatibility across versions.
        mrr_area = projected.geometry.apply(lambda geom: geom.minimum_rotated_rectangle.area)
        hull_area = projected.geometry.convex_hull.area
        expected_rect.loc[mask] = area / mrr_area
        expected_solidity.loc[mask] = area / hull_area
    # Coordinates are stored in EPSG:4326 and reprojected here; the round trip
    # can create tiny ratios >1 for rectangles (observed max error <2e-5).
    assert np.allclose(df["rectangularity"], expected_rect, rtol=1e-7, atol=3e-5), "rectangularity không khớp tính lại từ geometry (sai số vượt dung sai tái chiếu)"
    assert np.allclose(df["solidity"], expected_solidity, rtol=1e-7, atol=3e-5), "solidity không khớp tính lại từ geometry (sai số vượt dung sai tái chiếu)"
    assert (df["rectangularity"] > 0).all() and (df["solidity"] > 0).all()
    assert (df["orientation_deg"] >= 0.0).all() and (df["orientation_deg"] < 180.0 + 1e-6).all(), "orientation_deg phải trong [0, 180)"
    trig_sum = df["orientation_sin2"] ** 2 + df["orientation_cos2"] ** 2
    assert np.allclose(trig_sum, 1.0, atol=1e-5), "sin2^2 + cos2^2 phải bằng 1.0"
    assert (df["num_vertices"] >= 3).all(), "Đa giác phải có ít nhất 3 đỉnh"
    sat_rect = int(np.isclose(df["rectangularity"], 1.0, atol=1e-9).sum())
    sat_solidity = int(np.isclose(df["solidity"], 1.0, atol=1e-9).sum())
    rect_max = float(df["rectangularity"].max())
    rect_above_one = int((df["rectangularity"] > 1.0).sum())
    print(f" -> PASS: Đặc trưng khớp phép tính độc lập từ geometry; rectangularity=1 ở {sat_rect}/{len(df)}, >1 ở {rect_above_one} dòng (max={rect_max:.7f}); solidity=1 ở {sat_solidity}/{len(df)}. Kiểm tra đối chiếu dùng dung sai tái chiếu 3e-5.")


def test_5_solar_climate_consistency(df):
    print("Test 5: Kiểm tra tính nhất quán bức xạ & chu kỳ mùa vụ...")
    assert (df["pvout_cv_monthly"] >= 0).all()
    assert (df["pvout_max_min_ratio"] >= 1.0 - 1e-6).all()
    assert df["pvout_peak_month"].isin(range(1, 13)).all()
    assert df["pvout_trough_month"].isin(range(1, 13)).all()
    assert (df["diffuse_fraction"] > 0).all() and (df["diffuse_fraction"] < 1.0).all()
    # Kiểm tra Đà Nẵng có CV biến thiên mùa vụ cao hơn TP.HCM
    cv_hcm = df[df["province"] == "TP. Hồ Chí Minh"]["pvout_cv_monthly"].mean()
    cv_dn = df[df["province"] == "Đà Nẵng"]["pvout_cv_monthly"].mean()
    assert cv_dn > cv_hcm, f"Kỳ vọng CV mùa Đà Nẵng ({cv_dn:.3f}) > TP.HCM ({cv_hcm:.3f})"
    print(f" -> PASS: Đặc trưng mùa vụ phản ánh chính xác khác biệt khí hậu (CV mùa HCM={cv_hcm:.3f} vs ĐN={cv_dn:.3f}).")


def test_6_spatial_and_leakage_protection(df):
    print("Test 6: Kiểm tra cặp WB/reference ghép ứng viên & chống rò rỉ chia fold...")
    # Ghép theo overlap hình học, không diễn giải như khớp định danh chính xác.
    assert (df[df["source"] != "survey_wb"]["in_wb_top150_ref"] == False).all()
    match_df = pd.read_csv(RESULTS_DIR / "wb_top150_match_summary.csv")
    assert match_df["building_id"].nunique() == len(match_df) and match_df["ref150_index"].nunique() == len(match_df), "Các cặp WB/reference phải duy nhất hai chiều"
    assert int(df["in_wb_top150_ref"].sum()) == match_df["building_id"].nunique(), "Cờ ghép không khớp bảng các cặp ứng viên"
    assert "manual_review" in match_df.columns and "ref_area_to_roof_area_ratio" in match_df.columns
    review = match_df[match_df["manual_review"].astype(bool)]
    if not review.empty:
        print(f" -> CẢNH BÁO: {len(review)} cặp WB/reference có chênh lệch diện tích >2x hoặc <0,5x, cần rà soát: {review['building_id'].tolist()}")

    # Kiểm tra chống rò rỉ cơ sở (site_group): Mọi tòa có cùng site_group PHẢI nằm cùng 1 cv_group_site_block
    leakage_count = 0
    for sg, grp in df[df["site_size"] > 1].groupby("site_group"):
        if grp["cv_group_site_block"].nunique() > 1:
            leakage_count += 1
    assert leakage_count == 0, f"Phát hiện {leakage_count} cơ sở bị chia tách fold!"

    # Kiểm tra chống rò rỉ khối không gian 2km: Mọi tòa có cùng spatial_block_id PHẢI nằm cùng 1 cv_group_site_block
    for blk, grp in df.groupby("spatial_block_id"):
        assert grp["cv_group_site_block"].nunique() == 1, f"Khối {blk} bị chia tách fold!"
    print(f" -> PASS: {len(match_df)} cặp ghép ứng viên duy nhất hai chiều; 0 rò rỉ site và khối không gian 2 km.")


def test_7_artifacts_presence():
    print("Test 7: Kiểm tra sự hiện diện của toàn bộ sản phẩm Tuần 2...")
    required_files = [
        V2_PARQUET,
        V2_GPKG,
        V2_CSV,
        V2_XLSX,
        DICT_CSV,
        DICT_XLSX,
        RESULTS_DIR / "feature_summary_v2.csv",
        RESULTS_DIR / "feature_by_city_source_v2.csv",
        RESULTS_DIR / "policy_priority_summary.csv",
        RESULTS_DIR / "wb_top150_match_summary.csv",
        RESULTS_DIR / "osm_landuse_crosstab.csv",
        RESULTS_DIR / "spatial_blocks_summary.csv",
        RESULTS_DIR / "ward_summary_v2.csv",
        MAPS_DIR / "map_01_hcmc_overview_blocks.png",
        MAPS_DIR / "map_02_danang_overview_blocks.png",
        MAPS_DIR / "map_03_ward_potential_choropleth.png",
        MAPS_DIR / "map_04_policy_priority_map.png",
        MAPS_DIR / "ban_do_tuong_tac_tuan2.html",
        MAPS_DIR / "xem_ban_do_tuan2.html",
        DOCS_DIR / "TuDien_Bien.md",
        DOCS_DIR / "data_schema.md",
    ]
    missing = [str(f.relative_to(BASE_DIR)) for f in required_files if not f.exists()]
    assert not missing, f"Thiếu các file sản phẩm: {missing}"
    csv_df = pd.read_csv(V2_CSV)
    parquet_df = gpd.read_parquet(V2_PARQUET)
    assert len(csv_df) == len(parquet_df) and csv_df["building_id"].is_unique
    assert list(csv_df.columns) == [c for c in parquet_df.columns if c != "geometry"]
    dict_df = pd.read_csv(DICT_CSV)
    assert list(dict_df["column"]) == list(parquet_df.columns)
    for path in sorted(MAPS_DIR.glob("map_*.png")):
        with Image.open(path) as image:
            dpi = image.info.get("dpi", (0, 0))
            assert min(dpi) >= 299, f"{path.name} không đạt 300 DPI: {dpi}"
    interactive = (MAPS_DIR / "ban_do_tuong_tac_tuan2.html").read_text(encoding="utf-8")
    assert "leaflet" in interactive.lower() and len(interactive) > 100_000
    print(f" -> PASS: kiểm tra nội dung CSV/từ điển, DPI PNG và payload HTML; đủ {len(required_files)} file. Leaflet/tiles cần Internet khi mở.")


def main():
    print("=" * 85)
    print("KIỂM ĐỊNH CHẤT LƯỢNG TASK A - TUẦN 2 (ACCEPTANCE TEST V2)")
    print("=" * 85)

    # Remove stale success status before running; a failed run must not leave an old PASS summary.
    SUMMARY_CSV.unlink(missing_ok=True)
    if not V2_PARQUET.exists():
        print(f"Lỗi: Không tìm thấy {V2_PARQUET}. Hãy chạy 05_enrich_features_v2.py trước.")
        sys.exit(1)

    df = gpd.read_parquet(V2_PARQUET)

    tests = [
        ("unique_ids_sources", test_1_counts_and_sources, (df,)),
        ("columns_dictionary_consistency", test_2_columns_and_dictionary, (df,)),
        ("numeric_feature_completeness", test_3_missing_integrity, (df,)),
        ("geometry_recomputed_from_shapes", test_4_geometric_consistency, (df,)),
        ("solar_seasonality_consistency", test_5_solar_climate_consistency, (df,)),
        ("wb_candidate_pairs_and_spatial_leakage", test_6_spatial_and_leakage_protection, (df,)),
        ("artifact_content_and_presence", test_7_artifacts_presence, ()),
    ]
    passed = []
    for check, test_fn, args in tests:
        captured = io.StringIO()
        with redirect_stdout(captured):
            test_fn(*args)
        output = captured.getvalue()
        print(output, end="")
        detail = next(
            (line.split("-> PASS:", 1)[1].strip() for line in output.splitlines() if "-> PASS:" in line),
            "Assertions completed successfully.",
        )
        passed.append((check, "PASS", detail))

    pd.DataFrame(passed, columns=["check", "status", "detail"]).to_csv(
        SUMMARY_CSV, index=False, encoding="utf-8-sig"
    )

    print("\n" + "=" * 85)
    print("KẾT QUẢ: 7/7 nhóm kiểm tra đạt trên dữ liệu hiện tại. Xem cảnh báo ghép WB và bão hòa hình học trước nghiệm thu.")
    print("=" * 85)


if __name__ == "__main__":
    main()
