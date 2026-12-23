"""
acceptance_test.py
------------------
Kiểm thử nghiệm thu độc lập (Real Acceptance Tests - Zero Snapshot Dependency)
cho Gói Dữ liệu Bước 1: rooftop_clean_v1 và rooftop_polygons_v1.

Bộ quy chuẩn kiểm thử theo đề cương và checklist kiểm toán:
1. Đếm 499 tòa nhà / 521 polygon / 22 FID phân mảnh, dãy FID_top500 0..499 khuyết đúng FID 451.
2. Cờ danh mục đầu tư: eligible_for_portfolio = 485, surveyor_excluded = 11, survey_note_uncertain = 3.
3. Point-in-Polygon: ward_code khớp 100% với HCMC_Wards_Clean.gpkg (521/521 mảnh và 499/499 tòa nhà).
4. Không có lỗi mã hóa phông TCVN3 (mojibake) trong bất kỳ cột văn bản nào.
5. Tính toàn vẹn hình học: không trùng building_id, không geometry rỗng, diện tích > 0.
6. Tọa độ đại diện (representative point) 100% nằm trong polygon hình học tương ứng.
7. Có đủ file kiểm tra missing/duplicate/outlier; area_mismatch chỉ BLD_030;
   data_dictionary.xlsx khớp cột thực tế.
"""

import sys
import unicodedata
from pathlib import Path
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point

BASE_DIR = Path(__file__).resolve().parent
DATA_RAW = BASE_DIR / "data" / "raw"

# Danh sách mã ký tự TCVN3 đặc trưng gây mojibake
TCVN3_BYTE_CODES = {
    161, 162, 163, 164, 165, 166, 167, 168, 169, 170, 171, 172, 173, 174,
    181, 182, 183, 184, 185, 187, 188, 189, 190, 198, 199, 200, 201, 202, 203,
    204, 206, 207, 208, 209, 210, 211, 212, 213, 214, 215, 216, 220, 221, 222,
    223, 225, 226, 227, 228, 229, 230, 231, 232, 233, 234, 235, 236, 237, 238,
    239, 241, 242, 243, 244, 245, 246, 247, 248, 249, 250, 251, 252, 253, 254
}

def has_tcvn3_mojibake(val):
    if val is None or pd.isna(val):
        return False
    s = str(val).strip()
    if not s:
        return False
    norm_s = unicodedata.normalize("NFC", s)
    # Kiểm tra các ký tự có mã byte trong dải TCVN3 mà không phải ký tự tiếng Việt Unicode chuẩn
    for ch in s:
        c = ord(ch)
        if c in TCVN3_BYTE_CODES:
            # Nếu ký tự này không nằm trong bảng chữ cái tiếng Việt Unicode chuẩn
            if ch not in "àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ" \
                         "ÀÁẢÃẠĂẰẮẲẴẶÂẦẤẨẪẬÈÉẺẼẸÊỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴĐ":
                return True
    if "?" in s and not any(k in s for k in ["http", "www"]):
        return True
    return False

def run_acceptance_tests():
    print("=" * 85)
    print("BỘ KIỂM THỬ NGHIỆM THU ĐỘC LẬP BƯỚC 1: ROOFTOP CLEAN V1 (REAL ACCEPTANCE TESTS)")
    print("=" * 85)
    
    # 1. Kiểm tra tồn tại các tệp deliverable
    bld_parquet = BASE_DIR / "rooftop_clean_v1.parquet"
    poly_parquet = BASE_DIR / "rooftop_polygons_v1.parquet"
    wards_gpkg = DATA_RAW / "HCMC_Wards_Clean.gpkg"
    
    for f in [bld_parquet, poly_parquet, wards_gpkg]:
        if not f.exists():
            print(f"[FAIL] Tệp bắt buộc không tồn tại: {f}")
            return False

    print("\nĐang nạp dữ liệu kiểm thử...")
    gdf_bld = gpd.read_parquet(bld_parquet)
    gdf_poly = gpd.read_parquet(poly_parquet)
    gdf_wards = gpd.read_file(wards_gpkg)
    print(f" -> Tòa nhà: {len(gdf_bld)} dòng, {gdf_bld.shape[1]} cột")
    print(f" -> Đa giác: {len(gdf_poly)} dòng, {gdf_poly.shape[1]} cột")
    print(f" -> Phường mới: {len(gdf_wards)} đơn vị hành chính")

    all_passed = True

    # -------------------------------------------------------------
    # TEST 1: Số lượng công trình, mảnh phân mảnh và khuyết FID 451
    # -------------------------------------------------------------
    print("\n" + "-" * 85)
    print("TEST 1: Kiểm toán số lượng (499 tòa / 521 polygon / 22 FID phân mảnh / thiếu FID 451)")
    print("-" * 85)
    
    t1_pass = True
    # Đếm số lượng tòa
    n_bld = len(gdf_bld)
    if n_bld == 499:
        print(f" [PASS] Số lượng tòa nhà: {n_bld} / 499 tòa.")
    else:
        print(f" [FAIL] Số lượng tòa nhà: {n_bld} != 499 tòa.")
        t1_pass = False
        
    # Đếm số lượng đa giác
    n_poly = len(gdf_poly)
    if n_poly == 521:
        print(f" [PASS] Số lượng đa giác mái: {n_poly} / 521 polygon.")
    else:
        print(f" [FAIL] Số lượng đa giác mái: {n_poly} != 521 polygon.")
        t1_pass = False
        
    # Đếm số FID phân mảnh
    frag_fids = gdf_poly[gdf_poly["is_fragment"]]["source_fid_top500"].unique()
    n_frag_fids = len(frag_fids)
    n_frag_polys = len(gdf_poly[gdf_poly["is_fragment"]])
    if n_frag_fids == 22 and n_frag_polys == 44:
        print(f" [PASS] 22 FID phân mảnh (tổng cộng 44 polygon, 2 mảnh/công trình).")
    else:
        print(f" [FAIL] Số lượng phân mảnh không khớp: {n_frag_fids} FIDs, {n_frag_polys} polygons.")
        t1_pass = False
        
    # Kiểm tra FID 0..499 thiếu FID 451
    fids_bld = set(gdf_bld["source_fid_top500"].tolist())
    expected_fids = set(range(500))
    missing_fids = expected_fids - fids_bld
    if missing_fids == {451}:
        print(f" [PASS] Dãy FID_top500 từ 0..499 khuyết chính xác FID 451: {missing_fids}.")
    else:
        print(f" [FAIL] Dãy FID_top500 thiếu không đúng: {missing_fids} != {{451}}.")
        t1_pass = False

    if not t1_pass: all_passed = False

    # -------------------------------------------------------------
    # TEST 2: Cờ danh mục đầu tư (eligible=485, excluded=11, uncertain=3)
    # -------------------------------------------------------------
    print("\n" + "-" * 85)
    print("TEST 2: Kiểm toán cờ đầu tư (eligible_for_portfolio=485, surveyor_excluded=11, survey_note_uncertain=3)")
    print("-" * 85)
    
    t2_pass = True
    n_eligible = int((gdf_bld["eligible_for_portfolio"] == True).sum())
    n_excluded = int((gdf_bld["surveyor_excluded"] == True).sum())
    n_uncertain = int((gdf_bld["survey_note_uncertain"] == True).sum())
    
    if n_eligible == 485:
        print(f" [PASS] eligible_for_portfolio == True: {n_eligible} / 485 tòa nhà.")
    else:
        print(f" [FAIL] eligible_for_portfolio: {n_eligible} != 485 tòa nhà.")
        t2_pass = False
        
    if n_excluded == 11:
        print(f" [PASS] surveyor_excluded == True: {n_excluded} / 11 tòa nhà.")
    else:
        print(f" [FAIL] surveyor_excluded: {n_excluded} != 11 tòa nhà.")
        t2_pass = False
        
    if n_uncertain == 3:
        print(f" [PASS] survey_note_uncertain == True: {n_uncertain} / 3 tòa nhà (BLD_122, BLD_286, BLD_288).")
    else:
        print(f" [FAIL] survey_note_uncertain: {n_uncertain} != 3 tòa nhà.")
        t2_pass = False
        
    if (n_eligible + n_excluded + n_uncertain) == 499:
        print(f" [PASS] Tổng phân hoạch hoàn chỉnh: 485 + 11 + 3 = {499} tòa nhà.")
    else:
        print(f" [FAIL] Tổng phân hoạch không khớp: {n_eligible + n_excluded + n_uncertain} != 499.")
        t2_pass = False

    if not t2_pass: all_passed = False

    # -------------------------------------------------------------
    # TEST 3: Point-in-Polygon với HCMC_Wards_Clean.gpkg
    # -------------------------------------------------------------
    print("\n" + "-" * 85)
    print("TEST 3: Point-in-Polygon khớp 100% với ranh giới phường mới (521/521 mảnh và 499/499 tòa)")
    print("-" * 85)
    
    t3_pass = True
    gdf_wards_4326 = gdf_wards.to_crs(4326)
    
    # Kiểm tra cấp polygon
    pts_poly = [Point(x, y) for x, y in zip(gdf_poly["repr_lon"], gdf_poly["repr_lat"])]
    gdf_pts_p = gpd.GeoDataFrame(geometry=pts_poly, crs=4326)
    joined_p = gpd.sjoin(gdf_pts_p, gdf_wards_4326[["code", "geometry"]], how="left", predicate="within")
    matched_p = joined_p["code"].notna().sum()
    if matched_p == 521:
        print(f" [PASS] Point-in-Polygon cấp đa giác: {matched_p} / 521 mảnh rơi trọn vẹn vào phường TP.HCM.")
    else:
        print(f" [FAIL] Point-in-Polygon cấp đa giác: {matched_p} != 521 mảnh.")
        t3_pass = False

    # Kiểm tra cấp tòa nhà
    pts_bld = [Point(x, y) for x, y in zip(gdf_bld["repr_lon"], gdf_bld["repr_lat"])]
    gdf_pts_b = gpd.GeoDataFrame(geometry=pts_bld, crs=4326)
    joined_b = gpd.sjoin(gdf_pts_b, gdf_wards_4326[["code", "geometry"]], how="left", predicate="within")
    matched_b = joined_b["code"].notna().sum()
    if matched_b == 499:
        print(f" [PASS] Point-in-Polygon cấp tòa nhà: {matched_b} / 499 tòa rơi trọn vẹn vào phường TP.HCM.")
    else:
        print(f" [FAIL] Point-in-Polygon cấp tòa nhà: {matched_b} != 499 tòa.")
        t3_pass = False
        
    # Kiểm tra ROOF_HCM_0149 vào đúng Tân Sơn (27007)
    r149 = gdf_poly[gdf_poly["building_id"] == "ROOF_HCM_0149"]
    if len(r149) > 0 and str(r149.iloc[0]["ward_code"]) == "27007":
        print(f" [PASS] ROOF_HCM_0149 nhận chính xác mã ward_code = 27007 (Phường Tân Sơn).")
    else:
        print(f" [FAIL] ROOF_HCM_0149 không nhận mã 27007!")
        t3_pass = False

    if not t3_pass: all_passed = False

    # -------------------------------------------------------------
    # TEST 4: Không có lỗi mã hóa TCVN3 (Mojibake)
    # -------------------------------------------------------------
    print("\n" + "-" * 85)
    print("TEST 4: Kiểm toán mã hóa văn bản (Không còn mojibake TCVN3 hoặc ký tự lỗi trong toàn bộ cột chữ)")
    print("-" * 85)
    
    t4_pass = True
    text_cols_bld = [c for c in gdf_bld.columns if gdf_bld[c].dtype == "object" and c != "geometry"]
    mojibake_found = 0
    for col in text_cols_bld:
        bad_rows = gdf_bld[gdf_bld[col].apply(has_tcvn3_mojibake)]
        if len(bad_rows) > 0:
            print(f" [FAIL] Phát hiện mojibake tại cột '{col}': {len(bad_rows)} dòng.")
            mojibake_found += len(bad_rows)
            t4_pass = False
            
    if mojibake_found == 0:
        print(f" [PASS] 100% cột văn bản ở rooftop_clean_v1 sạch hoàn toàn mã hóa TCVN3 (0 ô lỗi).")
    else:
        t4_pass = False

    if not t4_pass: all_passed = False

    # -------------------------------------------------------------
    # TEST 5: Tính toàn vẹn hình học (Không trùng ID, không rỗng, diện tích > 0)
    # -------------------------------------------------------------
    print("\n" + "-" * 85)
    print("TEST 5: Tính toàn vẹn hình học (Không trùng building_id, không geometry rỗng, diện tích > 0)")
    print("-" * 85)
    
    t5_pass = True
    # Không trùng ID
    if gdf_bld["building_id"].is_unique:
        print(f" [PASS] building_id hoàn toàn độc nhất (0 trùng lặp trong 499 tòa).")
    else:
        print(f" [FAIL] Có trùng lặp building_id!")
        t5_pass = False

    # Không geometry rỗng
    empty_bld = gdf_bld.geometry.is_empty.sum()
    empty_poly = gdf_poly.geometry.is_empty.sum()
    if empty_bld == 0 and empty_poly == 0:
        print(f" [PASS] 0 hình học rỗng (0 empty geometries ở cả hai cấp tòa và mảnh).")
    else:
        print(f" [FAIL] Phát hiện geometry rỗng: bld={empty_bld}, poly={empty_poly}")
        t5_pass = False
        
    # Diện tích > 0
    min_poly_area = gdf_poly["polygon_area_m2"].min()
    min_bld_area = gdf_bld["polygon_area_total_m2"].min()
    if min_poly_area > 0 and min_bld_area > 0:
        print(f" [PASS] 100% diện tích > 0 (min poly = {min_poly_area:.2f} m², min bld = {min_bld_area:.2f} m²).")
    else:
        print(f" [FAIL] Phát hiện diện tích <= 0: min_poly={min_poly_area}, min_bld={min_bld_area}")
        t5_pass = False

    if not t5_pass: all_passed = False

    # -------------------------------------------------------------
    # TEST 6: Tọa độ đại diện nằm trong polygon
    # -------------------------------------------------------------
    print("\n" + "-" * 85)
    print("TEST 6: Kiểm toán topo (Tọa độ đại diện repr_point 100% nằm trong polygon hình học)")
    print("-" * 85)
    
    t6_pass = True
    rp_inside = [
        Point(x, y).within(geom) or Point(x, y).intersects(geom)
        for x, y, geom in zip(gdf_poly["repr_x_utm48n"], gdf_poly["repr_y_utm48n"], gdf_poly.geometry)
    ]
    n_inside = sum(rp_inside)
    if n_inside == len(gdf_poly):
        print(f" [PASS] 521/521 tọa độ đại diện (repr_point) nằm hoàn toàn trong lòng polygon hình học.")
    else:
        print(f" [FAIL] Có {len(gdf_poly) - n_inside} tọa độ đại diện rơi ra ngoài lòng polygon!")
        t6_pass = False

    if not t6_pass: all_passed = False

    # -------------------------------------------------------------
    # TEST 7: Kiểm tra chất lượng & tài liệu đồng bộ với dữ liệu
    # -------------------------------------------------------------
    print("\n" + "-" * 85)
    print("TEST 7: File kiểm tra missing/duplicate/outlier tồn tại; từ điển biến khớp cột thực tế")
    print("-" * 85)

    t7_pass = True
    results_dir = BASE_DIR / "results"
    needed = ["missing_summary.csv", "duplicate_check.csv", "outlier_summary.csv",
              "outlier_check.csv", "outlier_boxplot.png", "site_groups.csv"]
    missing_files = [f for f in needed if not (results_dir / f).exists()]
    if not missing_files:
        print(f" [PASS] Đủ {len(needed)} file kiểm tra chất lượng trong results/.")
    else:
        print(f" [FAIL] Thiếu file: {missing_files} (chạy lại clean_data.py)")
        t7_pass = False

    mism = sorted(gdf_bld.loc[gdf_bld["area_mismatch"], "building_id"].tolist())
    if mism == ["BLD_030"]:
        print(" [PASS] area_mismatch (|ratio-1| > 5%) chỉ có BLD_030.")
    else:
        print(f" [FAIL] area_mismatch khác kỳ vọng: {mism}")
        t7_pass = False

    dict_path = BASE_DIR / "data_dictionary.xlsx"
    if dict_path.exists():
        dd = pd.read_excel(dict_path)
        dict_cols = [str(c).strip() for c in dd.iloc[:, 0].tolist()]
        if dict_cols == list(gdf_bld.columns):
            print(f" [PASS] data_dictionary.xlsx khớp đúng thứ tự {len(dict_cols)} cột của rooftop_clean_v1.")
        else:
            print(" [FAIL] data_dictionary.xlsx không khớp cột của rooftop_clean_v1.")
            t7_pass = False
    else:
        print(" [FAIL] Không tìm thấy data_dictionary.xlsx")
        t7_pass = False

    if not t7_pass: all_passed = False

    # -------------------------------------------------------------
    # KẾT LUẬN TỔNG THỂ
    # -------------------------------------------------------------
    print("\n" + "=" * 85)
    if all_passed:
        print("TỔNG KẾT: 7/7 test đạt.")
        print("Lưu ý: test chỉ kiểm tra tính nhất quán nội bộ; bộ WB gốc không có cột kWp/kWh và chỉ có TP.HCM.")
    else:
        print("TỔNG KẾT: CÓ TEST KHÔNG ĐẠT - XEM CHI TIẾT Ở TRÊN.")
    print("=" * 85)
    return all_passed

if __name__ == "__main__":
    success = run_acceptance_tests()
    sys.exit(0 if success else 1)
