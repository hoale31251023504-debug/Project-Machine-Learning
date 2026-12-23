"""Tạo bảng model-ready từ v2.1 của Như và file World Bank gốc.

python src/01_build_data.py <buildings_v2_reviewed.parquet> <rooftop_clean_v1.csv> \
    <wb_reference_match_audit.csv> <HCMC_Wards.gpkg> <DaNang_Wards.gpkg>
"""
import hashlib
import sys

import geopandas as gpd
import pandas as pd

from common import CORE, DATA, SEEDS, TARGET, block_folds, random_folds

v21, wb_clean, ref_audit, hcm_wards, dn_wards = sys.argv[1:6]
SHA = "4b81ce4329e7bdec34c0435d063ef2f4fb18f3d65e56798079e2905b57b1f02b"
assert hashlib.sha256(open(v21, "rb").read()).hexdigest() == SHA, "Không đúng file v2.1 đã chốt"

df = pd.read_parquet(v21)
df = df[df.eligible_for_portfolio_v2_1].reset_index(drop=True)

# Diện tích khai báo trong file World Bank gốc (cột Diện tích_m2)
wb = pd.read_csv(wb_clean, usecols=["building_id", "roof_area_m2"])
df = df.merge(wb.rename(columns={"roof_area_m2": "wb_declared_area_m2"}), on="building_id", how="left")

# Ghi chú của tư vấn cho 150 mái: nhận xét của người, không tính từ công thức
ref = pd.read_csv(ref_audit)[["building_id", "ref_status_note", "ref_note"]]
ref = ref.dropna(subset=["building_id"]).drop_duplicates("building_id")
df = df.merge(ref.rename(columns={"ref_status_note": "consultant_status", "ref_note": "consultant_note"}),
              on="building_id", how="left")

months = [f"pvout_m{m:02d}" for m in range(1, 13)]
extra = ["pvout_daily", "temp_c", "neighbor_count_250m", "building_coverage_250m_excl_self",
         "dist_to_city_center_km", "dist_to_major_road_m", "osm_landuse_class"]
cols = (["building_id", "source", "province", "ward_code", "ward_name_new", "building_type", "roof_type",
         "policy_segment", "is_public_facility", "size_tier", "repr_lon", "repr_lat", "cv_group_v2_1",
         "pvout_pixel_id"] + CORE + extra + months +
        ["usable_roof_area_m2", "potential_capacity_kwp_formula", TARGET, "wb_ref150_geom_candidate",
         "wb_declared_area_m2", "consultant_status", "consultant_note"])
df = df[cols]
df.to_parquet(DATA / "buildings_model_ready.parquet", index=False)
df.to_csv(DATA / "buildings_model_ready.csv", index=False, encoding="utf-8-sig")

folds = pd.DataFrame({"building_id": df.building_id})
for s in SEEDS:
    folds[f"block_seed{s}"] = block_folds(df.cv_group_v2_1.astype(str), s)
    folds[f"random_seed{s}"] = random_folds(len(df), s)
folds.to_csv(DATA / "folds.csv", index=False)

wards = []
for f, city in [(hcm_wards, "TP. Hồ Chí Minh"), (dn_wards, "Đà Nẵng")]:
    g = gpd.read_file(f)
    code = next(c for c in g.columns if g[c].astype(str).isin(set(df.ward_code.astype(str))).any())
    g = g.rename(columns={code: "ward_code"})[["ward_code", "geometry"]]
    g["ward_code"] = g.ward_code.astype(str)
    g["province"] = city
    g["geometry"] = g.to_crs(32648).simplify(30).to_crs(4326)
    wards.append(g)
w = pd.concat(wards)
names = df.drop_duplicates("ward_code")[["ward_code", "ward_name_new"]].astype(str)
w = w.merge(names, on="ward_code")
w.to_file(DATA / "wards_demo.geojson", driver="GeoJSON", COORDINATE_PRECISION=5)
print(df.shape, "| phường có công trình:", len(w), "| ô thiếu ở biến mô hình:", int(df[CORE + extra + [TARGET]].isna().sum().sum()))
