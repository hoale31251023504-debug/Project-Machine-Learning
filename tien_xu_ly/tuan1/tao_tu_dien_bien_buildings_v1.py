"""
tao_tu_dien_bien_buildings_v1.py
--------------------------------
Sinh từ điển biến cho data/buildings_v1.parquet:
  - results/data_dictionary_buildings_v1.xlsx
  - results/data_dictionary_buildings_v1.csv
Ví dụ và thống kê lấy trực tiếp từ dữ liệu; script báo lỗi nếu cột trong dữ liệu
không khớp với từ điển (để tài liệu không bị lệch so với code).
"""
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
DATA = BASE_DIR / "data" / "buildings_v1.parquet"
OUT_DIR = BASE_DIR / "results"

# (cột, đơn vị, nhóm, ý nghĩa)
D = [
    ("building_id", "-", "Định danh", "Mã tòa nhà: BLD_xxx (WB, = building_id Bước 1), OSM_HCM_xxxx, OSM_DAN_xxxx"),
    ("source", "-", "Định danh", "Nguồn: survey_wb (khảo sát World Bank), osm_hcmc, osm_danang (OpenStreetMap)"),
    ("source_id", "-", "Định danh", "Mã gốc: FID_top500 (WB) hoặc osm_id (OSM)"),
    ("province", "-", "Hành chính", "Thành phố: TP. Hồ Chí Minh hoặc Đà Nẵng (phạm vi trước sáp nhập)"),
    ("district_name", "-", "Hành chính", "Quận/huyện theo ranh giới 2017 (chỉ có ở WB; OSM để trống)"),
    ("ward_code", "-", "Hành chính", "Mã phường/xã sau sáp nhập 2025 (gán theo điểm đại diện). Dùng được làm nhóm chia khối"),
    ("ward_name_2017", "-", "Hành chính", "Tên phường 2017 theo phiếu khảo sát (chỉ WB)"),
    ("ward_name_new", "-", "Hành chính", "Tên phường/xã sau sáp nhập 2025"),
    ("building_type", "-", "Công trình", "Loại công trình chuẩn hóa. WB: ánh xạ từ land_use_type; OSM: từ tag building=*, thiếu tag thì 'unknown' (không suy từ diện tích)"),
    ("raw_tag", "-", "Công trình", "Giá trị gốc: land_use_type (WB) hoặc tag building=* (OSM)"),
    ("roof_type", "-", "Công trình", "Kiểu mái theo khảo sát WB; OSM luôn 'unknown'"),
    ("roof_area_m2", "m²", "Hình học", "Diện tích mặt bằng đa giác. WB = polygon_area_total_m2 của Bước 1; OSM = diện tích footprint. Tính ở múi UTM đúng (HCM 32648, Đà Nẵng 32649)"),
    ("usable_roof_area_m2", "m²", "Nhãn (công thức)", "roof_area_m2 × 0,70 (GIẢ ĐỊNH tỷ lệ mái lắp được, hằng số)"),
    ("perimeter_m", "m", "Hình học", "Chu vi đa giác (cùng hệ tọa độ với diện tích)"),
    ("compactness", "-", "Hình học", "Độ gọn 4π·diện tích/chu vi² (1 = hình tròn; càng nhỏ càng dài/méo)"),
    ("centroid_x_utm48n", "m", "Tọa độ", "X tâm hình học trong EPSG:32648 (cả hai thành phố, chỉ dùng tạo lưới khối)"),
    ("centroid_y_utm48n", "m", "Tọa độ", "Y tâm hình học trong EPSG:32648"),
    ("centroid_lon", "độ", "Tọa độ", "Kinh độ tâm hình học (EPSG:4326)"),
    ("centroid_lat", "độ", "Tọa độ", "Vĩ độ tâm hình học (EPSG:4326)"),
    ("repr_lon", "độ", "Tọa độ", "Kinh độ điểm đại diện (luôn nằm trong đa giác)"),
    ("repr_lat", "độ", "Tọa độ", "Vĩ độ điểm đại diện"),
    ("spatial_block_id", "-", "Chia dữ liệu", "Ô lưới 2 km × 2 km theo centroid_x/y_utm48n"),
    ("cv_group", "-", "Chia dữ liệu", "Nhóm dùng cho GroupKFold = spatial_block_id (khối không gian 2 km). Khác với cv_group của Bước 1"),
    ("fragment_count", "-", "Công trình", "Số đa giác gộp thành tòa (WB: 1 hoặc 2; OSM: 1)"),
    ("is_fragment", "bool", "Công trình", "True nếu tòa WB được gộp từ 2 mảnh"),
    ("eligible_for_portfolio", "bool", "Cờ", "Đủ điều kiện danh mục đầu tư. WB theo ghi chú khảo sát (485/499); OSM mặc định True vì không có khảo sát"),
    ("surveyor_excluded", "bool", "Cờ", "WB: người khảo sát ghi 'Loại'. OSM: False"),
    ("survey_note_uncertain", "bool", "Cờ", "WB: ghi chú phỏng đoán (BLD_122, 286, 288). OSM: False"),
    ("pvout_daily", "kWh/kWp/ngày", "Bức xạ (GSA)", "Sản lượng điện riêng trung bình ngày, Global Solar Atlas v2, lấy tại tâm tòa (ô 1 km)"),
    ("ghi_daily", "kWh/m²/ngày", "Bức xạ (GSA)", "Bức xạ tổng phương ngang"),
    ("dni_daily", "kWh/m²/ngày", "Bức xạ (GSA)", "Bức xạ trực tiếp pháp tuyến"),
    ("dif_daily", "kWh/m²/ngày", "Bức xạ (GSA)", "Bức xạ khuếch tán"),
    ("gti_daily", "kWh/m²/ngày", "Bức xạ (GSA)", "Bức xạ trên mặt nghiêng tối ưu"),
    ("opta_deg", "độ", "Bức xạ (GSA)", "Góc nghiêng tối ưu"),
    ("temp_c", "°C", "Khí hậu (GSA)", "Nhiệt độ không khí trung bình năm"),
    ("annual_pvout_kwh_kwp", "kWh/kWp/năm", "Bức xạ (GSA)", "pvout_daily × 365"),
    ("raster_missing", "bool", "Cờ", "True nếu có raster GSA không có giá trị tại điểm (hiện 0 dòng)"),
    ("potential_capacity_kwp_formula", "kWp", "Nhãn (công thức)", "usable_roof_area_m2 × 0,20 kWp/m² = 0,14 × roof_area_m2. NHÃN TỰ TÍNH, không phải số đo"),
    ("potential_generation_kwh_year_formula", "kWh/năm", "Nhãn (công thức)", "potential_capacity_kwp_formula × annual_pvout_kwh_kwp. NHÃN TỰ TÍNH"),
]
for m in range(1, 13):
    D.append((f"pvout_m{m:02d}", "kWh/kWp/ngày", "Bức xạ (GSA)", f"PVOUT trung bình ngày của tháng {m}"))
for m in range(1, 13):
    D.append((f"generation_kwh_m{m:02d}_formula", "kWh/tháng", "Nhãn (công thức)",
              f"potential_capacity_kwp_formula × pvout_m{m:02d} × số ngày tháng {m}"))
D.append(("geometry", "-", "Hình học", "Đa giác tòa nhà, EPSG:4326 (chỉ có trong parquet/gpkg)"))


def main():
    df = pd.read_parquet(DATA)
    cols = list(df.columns)
    names = [d[0] for d in D]
    if names != cols:
        missing = set(cols) - set(names)
        extra = set(names) - set(cols)
        raise SystemExit(f"Từ điển không khớp dữ liệu. Thiếu: {missing}; thừa: {extra}")

    rows = []
    for col, unit, group, meaning in D:
        s = df[col]
        if col == "geometry":
            ex, n_miss, n_uni = "Polygon(...)", 0, len(df)
        else:
            nn = s.dropna()
            ex = "" if nn.empty else str(nn.iloc[0])
            n_miss = int(s.isna().sum())
            n_uni = int(s.nunique())
        rows.append({"column": col, "dtype": str(s.dtype), "unit": unit, "group": group,
                     "meaning": meaning, "example": ex, "n_missing": n_miss, "n_unique": n_uni})
    out = pd.DataFrame(rows)
    OUT_DIR.mkdir(exist_ok=True)
    out.to_csv(OUT_DIR / "data_dictionary_buildings_v1.csv", index=False, encoding="utf-8-sig")
    with pd.ExcelWriter(OUT_DIR / "data_dictionary_buildings_v1.xlsx", engine="openpyxl") as w:
        out.to_excel(w, index=False, sheet_name="TuDien_buildings_v1")
        ws = w.sheets["TuDien_buildings_v1"]
        widths = {"A": 38, "B": 10, "C": 14, "D": 16, "E": 90, "F": 24, "G": 10, "H": 10}
        for k, v in widths.items():
            ws.column_dimensions[k].width = v
        ws.freeze_panes = "A2"
    print(f"Đã ghi từ điển {len(out)} cột -> results/data_dictionary_buildings_v1.xlsx/.csv")


if __name__ == "__main__":
    main()
