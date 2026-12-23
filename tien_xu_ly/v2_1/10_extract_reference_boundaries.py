"""
10_extract_reference_boundaries.py
----------------------------------
Trích ranh giới tỉnh/thành CŨ (trước 01/07/2025) từ OpenStreetMap (vietnam-261105.osm.pbf),
làm nguồn kiểm chứng ĐỘC LẬP với ngưỡng ID trong load_scoped_wards().

OSM lưu các quan hệ boundary=historic, was:admin_level=4, end_date=2025-06-30:
  - "Thành phố Hồ Chí Minh cũ"   (relation 19267904)
  - "Thành phố Đà Nẵng cũ"        (relation 19297407)
  - "Tỉnh Bình Dương", "Tỉnh Bà Rịa - Vũng Tàu", "Tỉnh Quảng Nam" (tỉnh cũ bị loại khỏi phạm vi)
Ngoài ra, nguồn thứ hai cho TP.HCM: hợp 24 quận/huyện 2017 trong "Ranh gioi quan.shp" của bộ WB.
Đầu ra: data/reference/old_province_boundaries_osm.gpkg (+ results/reference_boundaries_info.csv)
"""
import os
import time

import geopandas as gpd
import pandas as pd
import pyogrio

from common import OSM_PBF, OLD_BOUNDARY_GPKG, RESULTS_DIR, WB_DISTRICT_SHP, write_csv

os.environ["OGR_INTERLEAVED_READING"] = "YES"

TARGETS = {
    "19267904": ("old_hcmc", "Thành phố Hồ Chí Minh cũ", "in_scope"),
    "19297407": ("old_danang", "Thành phố Đà Nẵng cũ", "in_scope"),
    "1906037": ("old_binhduong", "Tỉnh Bình Dương", "excluded"),
    "1904296": ("old_bariavungtau", "Tỉnh Bà Rịa - Vũng Tàu", "excluded"),
    "1891352": ("old_quangnam", "Tỉnh Quảng Nam", "excluded"),
}


def main():
    t0 = time.time()
    df = pyogrio.read_dataframe(OSM_PBF, layer="multipolygons",
                                where="boundary = 'historic'",
                                columns=["osm_id", "name", "boundary", "other_tags"])
    df["osm_id"] = df["osm_id"].astype(str)
    sel = df[df["osm_id"].isin(TARGETS)].copy()
    missing = set(TARGETS) - set(sel["osm_id"])
    if missing:
        raise RuntimeError(f"Không tìm thấy quan hệ OSM: {missing}")
    sel["key"] = sel["osm_id"].map(lambda i: TARGETS[i][0])
    sel["scope_role"] = sel["osm_id"].map(lambda i: TARGETS[i][2])
    sel["source"] = "OpenStreetMap vietnam-261105.osm.pbf (boundary=historic, end_date=2025-06-30)"
    sel["geometry"] = sel.geometry.make_valid()

    # Nguồn 2 cho TP.HCM: 24 quận/huyện 2017 của bộ dữ liệu WB
    q = gpd.read_file(WB_DISTRICT_SHP).to_crs(4326)
    q_union = q.geometry.make_valid().union_all()
    wb_row = gpd.GeoDataFrame({
        "osm_id": ["-"], "name": ["TP.HCM 2017 (hợp 24 quận/huyện WB)"], "boundary": ["wb_2017"],
        "other_tags": [None], "key": ["old_hcmc_wb2017"], "scope_role": ["in_scope_crosscheck"],
        "source": ["pv-solar-data/du lieu ban do/Ranh gioi quan.shp (World Bank, 2017)"],
    }, geometry=[q_union], crs=4326)
    out = pd.concat([sel[wb_row.columns], wb_row], ignore_index=True)
    out = gpd.GeoDataFrame(out, geometry="geometry", crs=4326)
    if OLD_BOUNDARY_GPKG.exists():
        OLD_BOUNDARY_GPKG.unlink()
    out.to_file(OLD_BOUNDARY_GPKG, driver="GPKG", layer="old_boundaries")

    info = out.drop(columns="geometry").copy()
    info["area_km2"] = [g.area / 1e6 for g in out.to_crs(32648).geometry]
    info.loc[info["key"].isin(["old_danang", "old_quangnam"]), "area_km2"] = \
        [g.area / 1e6 for g in out[out["key"].isin(["old_danang", "old_quangnam"])].to_crs(32649).geometry]
    write_csv(info.drop(columns=["other_tags"]), RESULTS_DIR / "reference_boundaries_info.csv")
    print(info[["key", "name", "area_km2"]].to_string(index=False))
    print(f"Xong trong {time.time() - t0:.1f}s -> {OLD_BOUNDARY_GPKG}")


if __name__ == "__main__":
    main()
