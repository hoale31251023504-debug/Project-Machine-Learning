"""
02_clean.py / clean_data.py
---------------------------
Script chuẩn hóa và làm sạch dữ liệu Bước 1 (Phiên bản deliverable chuẩn: rooftop_clean_v1)
cho Đồ án Machine Learning: Ưu tiên đầu tư điện mặt trời mái nhà tại TP.HCM & Đà Nẵng.

Bộ dữ liệu gốc: World Bank Vietnam - Municipal Rooftop Solar Mapping Potential (CC BY 4.0)

Đầu vào duy nhất (Đường dẫn tương đối data/raw):
- Du lieu 500 toa nha.xls
- du lieu ban do/500 mai nha.shp
- du lieu ban do/Ranh gioi phuong.shp
- HCMC_Wards_Clean.gpkg

Đầu ra deliverable chuẩn:
- rooftop_clean_v1.* (csv, gpkg, parquet, xlsx) - 499 tòa nhà
- rooftop_polygons_v1.* (csv, gpkg, parquet, xlsx) - 521 đa giác mái
"""

import sys
import os
import re
import unicodedata
from pathlib import Path
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point
from shapely.ops import unary_union
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

BASE_DIR = Path(__file__).resolve().parent
DATA_RAW = BASE_DIR / "data" / "raw"
RESULTS_DIR = BASE_DIR / "results"

RESULTS_DIR.mkdir(parents=True, exist_ok=True)

TCVN3_TO_UNICODE = {
    146: "'", 150: "-", 161: "Ă", 162: "Â", 163: "Ê", 164: "Ô", 165: "Ơ", 166: "Ư", 167: "Đ", 174: "đ",
    168: "ă", 169: "â", 170: "ê", 171: "ô", 172: "ơ", 173: "ư", 181: "à", 182: "ả", 183: "ã", 184: "á", 185: "ạ",
    187: "ằ", 188: "ẳ", 189: "ẵ", 190: "ắ", 198: "ặ", 199: "ầ", 200: "ẩ", 201: "ẫ", 202: "ấ", 203: "ậ",
    204: "è", 206: "ẻ", 207: "ẽ", 208: "é", 209: "ẹ", 210: "ề", 211: "ể", 212: "ễ", 213: "ế", 214: "ệ",
    215: "ì", 216: "ỉ", 220: "ĩ", 221: "í", 222: "ị", 223: "ò", 225: "ỏ", 226: "õ", 227: "ó", 228: "ọ",
    229: "ồ", 230: "ổ", 231: "ỗ", 232: "ố", 233: "ộ", 234: "ờ", 235: "ở", 236: "ỡ", 237: "ớ", 238: "ợ",
    239: "ù", 241: "ủ", 242: "ũ", 243: "ú", 244: "ụ", 245: "ừ", 246: "ử", 247: "ữ", 248: "ứ", 249: "ự",
    250: "ỳ", 251: "ỷ", 252: "ỹ", 253: "ý", 254: "ỵ"
}

UPPER_ACCENTS = {
    "à": "À", "á": "Á", "ả": "Ả", "ã": "Ã", "ạ": "Ạ",
    "ă": "Ă", "ằ": "Ằ", "ắ": "Ắ", "ẳ": "Ẳ", "ẵ": "Ẵ", "ặ": "Ặ",
    "â": "Â", "ầ": "Ầ", "ấ": "Ấ", "ẩ": "Ẩ", "ẫ": "Ẫ", "ậ": "Ậ",
    "è": "È", "é": "É", "ẻ": "Ẻ", "ẽ": "Ẽ", "ẹ": "Ẹ",
    "ê": "Ê", "ề": "Ề", "ế": "Ế", "ể": "Ể", "ễ": "Ễ", "ệ": "Ệ",
    "ì": "Ì", "í": "Í", "ỉ": "Ỉ", "ĩ": "Ĩ", "ị": "Ị",
    "ò": "Ò", "ó": "Ó", "ỏ": "Ỏ", "õ": "Õ", "ọ": "Ọ",
    "ô": "Ô", "ồ": "Ồ", "ố": "Ố", "ổ": "Ổ", "ỗ": "Ỗ", "ộ": "Ộ",
    "ơ": "Ơ", "ờ": "Ờ", "ớ": "Ớ", "ở": "Ở", "ỡ": "Ỡ", "ợ": "Ợ",
    "ù": "Ù", "ú": "Ú", "ủ": "Ủ", "ũ": "Ũ", "ụ": "Ụ",
    "ư": "Ư", "ừ": "Ừ", "ứ": "Ứ", "ử": "Ử", "ữ": "Ữ", "ự": "Ự",
    "ỳ": "Ỳ", "ý": "Ý", "ỷ": "Ỷ", "ỹ": "Ỹ", "ỵ": "Ỵ",
    "đ": "Đ"
}

def decode_tcvn3_plain(s):
    if s is None or pd.isna(s): return None
    res = [TCVN3_TO_UNICODE.get(ord(c), c) for c in str(s).strip()]
    return unicodedata.normalize('NFC', ''.join(res))

def decode_text_thorough(val):
    if val is None or pd.isna(val):
        return None
    s = str(val).strip()
    if not s:
        return None
    s = unicodedata.normalize("NFC", s)
    if any(ord(c) in TCVN3_TO_UNICODE and ord(c) not in (146, 150) for c in s):
        res = [TCVN3_TO_UNICODE.get(ord(ch), ch) for ch in s]
        s = "".join(res)
        s = unicodedata.normalize("NFC", s)
        subs = {
            "địa ốc": "địa ốc", "Tốt": "Tốt", "phï hợp": "phù hợp",
            "nhộm": "nhuộm", "lặp đặt": "lắp đặt", "Chù đầu tư": "Chủ đầu tư",
            "Chù": "Chủ", "Gồ": "Gỗ", "Đẹp": "Đẹp"
        }
        for old, new in subs.items():
            s = s.replace(old, new)
    s = re.sub(r"[\r\n\t]+", " ", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()

def decode_tcvn3_text(val):
    if val is None or pd.isna(val):
        return None
    s = str(val).strip()
    if not s or s.lower() == "nan":
        return None
    
    has_high_unicode = any(ord(c) > 255 for c in s)
    has_tcvn3_bytes = any(160 <= ord(c) <= 255 for c in s)
    
    if has_high_unicode and not has_tcvn3_bytes:
        decoded = s
    else:
        res = [TCVN3_TO_UNICODE.get(ord(ch), ch) for ch in s]
        decoded = "".join(res)
    
    decoded = unicodedata.normalize("NFC", decoded)
    decoded = re.sub(r"[\r\n\t]+", " ", decoded)
    decoded = re.sub(r"\s+", " ", decoded).strip()
    
    decoded = re.sub(r"\b([a-zà-ỹ]+)I\b", r"\1i", decoded)
    decoded = re.sub(r"\bTèt\b", "Tốt", decoded)
    
    words = decoded.split(" ")
    upper_words_count = 0
    alpha_words_count = 0
    for w in words:
        clean_w = re.sub(r"[^\w]", "", w)
        if clean_w:
            alpha_words_count += 1
            n_up = sum(1 for c in clean_w if c.isupper())
            n_lo = sum(1 for c in clean_w if c.islower())
            if n_up > n_lo:
                upper_words_count += 1
    
    is_all_caps_phrase = (alpha_words_count > 0 and (upper_words_count / alpha_words_count) >= 0.6)
    
    new_words = []
    for w in words:
        clean_w = re.sub(r"[^\w]", "", w)
        n_up = sum(1 for c in clean_w if c.isupper())
        n_lo = sum(1 for c in clean_w if c.islower())
        if (n_up >= 2 and n_lo >= 1) or (is_all_caps_phrase and n_up >= 1 and len(clean_w) >= 2):
            w_up = "".join(UPPER_ACCENTS.get(c, c.upper()) for c in w)
            new_words.append(w_up)
        elif is_all_caps_phrase and clean_w.lower() in [
            "cổ", "phần", "tập", "đoàn", "dệt", "may", "nhà", "máy", "và", "sứ", "đại", "đồng", "an", "khang", "bao", "bì"
        ]:
            w_up = "".join(UPPER_ACCENTS.get(c, c.upper()) for c in w)
            new_words.append(w_up)
        else:
            new_words.append(w)
            
    decoded = " ".join(new_words)
    decoded = re.sub(r"\bLiên á\b", "Liên Á", decoded)
    return unicodedata.normalize("NFC", decoded)

def fix_m(s):
    if not s: return s
    try: return s.encode('cp1252').decode('utf-8')
    except:
        try: return s.encode('latin1').decode('utf-8')
        except: return s

def norm_district_fixed(d):
    d = str(d).strip()
    m = re.search(r'^(?:Quận\s*)?(\d{1,2})$', d, re.IGNORECASE)
    if m:
        return f"Quận {m.group(1)}"
    d_map = {
        "Binh Tan": "Bình Tân",
        "Tan Phu": "Tân Phú",
        "Di An": "Dĩ An",
        "Bien Hoa": "Biên Hòa"
    }
    return d_map.get(d, d)

def clean_txt(s):
    if not s: return ''
    s = str(s).lower()
    s = re.sub(r'^(quận|huyện|q\.|h\.|phường|xã|p\.|x\.)\s*', '', s)
    return s.strip()

def standardize_text_casing(text):
    if not text or pd.isna(text):
        return text
    s = str(text)
    replacements = [
        (r'\bTnhh\b', 'TNHH'),
        (r'\bCp\b', 'CP'),
        (r'\bTmdv\b', 'TMDV'),
        (r'\bSx\b', 'SX'),
        (r'\bTm\b', 'TM'),
        (r'\bXnk\b', 'XNK'),
        (r'\bKcn\b', 'KCN'),
        (r'\bVpgd\b', 'VPGD'),
        (r'\bCn\b', 'CN'),
        (r'\bCo\.,\s*ltd\b', 'Co., Ltd'),
        (r'\bCo\.,\s*Ltd\b', 'Co., Ltd'),
        (r'\bCo\s*Ltd\b', 'Co. Ltd'),
        (r'\bJ\.s\.\s*Co\b', 'J.S. Co'),
        (r'\bTp\s*Hcm\b', 'TP.HCM'),
        (r'\bTP\s*HCM\b', 'TP.HCM'),
        (r'\btp\s*Hồ\s*Chí\s*Minh\b', 'TP. Hồ Chí Minh'),
        (r'\bThcs\b', 'THCS'),
        (r'\bThpt\b', 'THPT'),
        (r'\bUbnd\b', 'UBND'),
        (r'\bPhía sau MERCEDES-BENZ\b', 'Phía sau Mercedes-Benz'),
        (r'\bPhía sau Mercedes-Benz\b', 'Phía sau Mercedes-Benz'),
    ]
    for pattern, repl in replacements:
        s = re.sub(pattern, repl, s)
    return s.strip()

def clean_pipeline():
    print("=" * 80)
    print("BẮT ĐẦU PIPELINE LÀM SẠCH BƯỚC 1: XUẤT ROOFTOP_CLEAN_V1 & ROOFTOP_POLYGONS_V1")
    print("=" * 80)

    xls_path = DATA_RAW / "Du lieu 500 toa nha.xls"
    shp_path = DATA_RAW / "du lieu ban do" / "500 mai nha.shp"
    bnd_path = DATA_RAW / "du lieu ban do" / "Ranh gioi phuong.shp"
    wards_path = DATA_RAW / "HCMC_Wards_Clean.gpkg"

    df_xls = pd.read_excel(xls_path)
    gdf_raw = gpd.read_file(shp_path)
    gdf_bnd_2017 = gpd.read_file(bnd_path)
    gdf_wards_new = gpd.read_file(wards_path)

    # 1. Thuộc tính hình học UTM 48N
    p = gpd.GeoDataFrame({'geometry': gdf_raw.geometry}, crs=32648)
    p['building_id'] = [f"ROOF_HCM_{i+1:04d}" for i in range(len(gdf_raw))]
    p['polygon_area_m2'] = gdf_raw.geometry.area.round(2)
    p['roof_area_m2'] = gdf_raw['Area_m2_1'].round(2)

    c_pts = gdf_raw.geometry.centroid
    rp_pts = gdf_raw.geometry.representative_point()

    p['centroid_x_utm48n'] = c_pts.x
    p['centroid_y_utm48n'] = c_pts.y
    p['repr_x_utm48n'] = rp_pts.x
    p['repr_y_utm48n'] = rp_pts.y

    c_wgs = gpd.GeoSeries(c_pts, crs=32648).to_crs(4326)
    rp_wgs = gpd.GeoSeries(rp_pts, crs=32648).to_crs(4326)

    p['centroid_lon'] = c_wgs.x.round(6)
    p['centroid_lat'] = c_wgs.y.round(6)
    p['repr_lon'] = rp_wgs.x
    p['repr_lat'] = rp_wgs.y

    # 2. Khớp xác định FID_top500
    df_xls['name_norm'] = df_xls['Tªn'].apply(lambda x: decode_tcvn3_plain(x).lower() if pd.notna(x) else '')
    df_xls['addr_norm'] = df_xls['§Þa chØ'].apply(lambda x: decode_tcvn3_plain(x).lower() if pd.notna(x) else '')
    df_xls['area_r'] = df_xls['DiÖn tÝch_m2'].round(1)

    gdf_raw['name_norm'] = gdf_raw['T_n'].apply(lambda x: decode_tcvn3_plain(x).lower() if pd.notna(x) else '')
    gdf_raw['addr_norm'] = gdf_raw['_Þa_chØ'].apply(lambda x: decode_tcvn3_plain(x).lower() if pd.notna(x) else '')
    gdf_raw['area_r'] = gdf_raw['Area_m2_1'].round(1)

    source_fid_list = []
    ambiguous = []
    for idx, r in gdf_raw.iterrows():
        cands = df_xls[df_xls['area_r'] == r['area_r']]
        name_match = cands[cands['name_norm'] == r['name_norm']]
        if len(name_match) > 0:
            cands = name_match
        else:
            addr_match = cands[cands['addr_norm'] == r['addr_norm']]
            if len(addr_match) > 0:
                cands = addr_match
        fids = cands['FID_top500'].unique()
        if len(fids) == 1:
            source_fid_list.append(int(fids[0]))
        else:
            source_fid_list.append(None)
            ambiguous.append(idx)
            
    for idx in ambiguous:
        r = gdf_raw.loc[idx]
        cands = df_xls[df_xls['area_r'] == r['area_r']]
        q_match = cands[cands['QuËn/huyÖn'].astype(str).str.strip() == str(r['QuËn_huyÖn']).strip()]
        if len(q_match) == 1:
            source_fid_list[idx] = int(q_match.iloc[0]['FID_top500'])
        elif len(q_match) > 1:
            w_match = q_match[q_match['X·/Ph\xadêng'].astype(str).str.strip() == str(r['x_ph_êng']).strip()]
            if len(w_match) == 1:
                source_fid_list[idx] = int(w_match.iloc[0]['FID_top500'])
                
    p['source_fid_top500'] = source_fid_list

    # 3. Phân mảnh & cv_group
    p['province'] = 'Hồ Chí Minh'
    frag_counts = p['source_fid_top500'].value_counts()
    p['fragment_count'] = p['source_fid_top500'].map(frag_counts)
    p['is_fragment'] = p['fragment_count'] > 1
    p['fragment_share'] = (p['polygon_area_m2'] / p['roof_area_m2'])
    # cv_group: gom 2 mảnh của cùng 1 công trình vào 1 nhóm để tránh rò rỉ khi chia train/test.
    # Đây KHÔNG phải khối không gian; kết quả chính phải chia theo ô lưới 1-2 km hoặc theo phường.
    p['cv_group'] = p['source_fid_top500'].apply(lambda x: f"FID_{x:03d}")

    frag_fids = sorted(p[p['is_fragment']]['source_fid_top500'].unique())
    frag_group_map = {fid: idx + 1 for idx, fid in enumerate(frag_fids)}
    p['fragment_group'] = p['source_fid_top500'].map(frag_group_map).astype('Int64')

    land_use_map = {
        "Govement Organizationoffice land": "Government Organization Office land",
        "Education - Tranning": "Education - Training",
        "Industrial parc land": "Industrial park land"
    }
    p['land_use_type'] = gdf_raw['land_type'].str.strip().replace(land_use_map)
    p['roof_type'] = gdf_raw['KiÓu_m_i'].str.strip().str.lower().str.replace('-', '_').str.replace(' ', '_').str.replace('>', 'gt_').str.replace('%', '')

    gdf_bnd_2017['n2'] = gdf_bnd_2017['NAME_2'].apply(fix_m).apply(norm_district_fixed)
    gdf_bnd_2017['n3'] = gdf_bnd_2017['NAME_3'].apply(fix_m)

    pts_rp_gdf = gpd.GeoDataFrame(geometry=rp_pts, crs=32648)
    joined_2017 = gpd.sjoin(pts_rp_gdf, gdf_bnd_2017[['n2', 'n3', 'geometry']], how='left', predicate='within')
    if joined_2017.index.duplicated().any():
        joined_2017 = joined_2017[~joined_2017.index.duplicated(keep='first')]
        
    p['district_boundary_2017'] = joined_2017['n2'].values
    p['district_2017_fixed'] = joined_2017['n2'].values

    # 22 FID_top500 có 2 đa giác (công trình bị số hóa thành 2 mảnh). Danh sách này
    # trùng với p[p['is_fragment']]['source_fid_top500'] tính ở trên; ghi cứng để
    # cố định thứ tự ghép Excel <-> mảnh. Có assert bên dưới để phát hiện nếu dữ liệu gốc đổi.
    FIDS_22 = [4, 35, 46, 47, 51, 52, 57, 92, 97, 114, 125, 160, 161, 163, 204, 216, 246, 299, 307, 326, 328, 412]
    assert sorted(FIDS_22) == sorted(int(f) for f in frag_fids), \
        "Danh sách FID phân mảnh trong dữ liệu gốc khác FIDS_22 - cần kiểm tra lại"
    poly_excel_map = {}
    for fid in FIDS_22:
        sub_x = df_xls[df_xls['FID_top500'] == fid].copy()
        sub_p_indices = p[p['source_fid_top500'] == fid].index.tolist()
        
        sub_x['dist_d'] = sub_x['QuËn/huyÖn'].apply(decode_tcvn3_plain)
        sub_x['ward_d'] = sub_x['X·/Ph\xadêng'].apply(decode_tcvn3_plain)
        
        idx_p0, idx_p1 = sub_p_indices[0], sub_p_indices[1]
        p0_n2, p0_n3 = joined_2017.loc[idx_p0, 'n2'], joined_2017.loc[idx_p0, 'n3']
        p1_n2, p1_n3 = joined_2017.loc[idx_p1, 'n2'], joined_2017.loc[idx_p1, 'n3']
        
        x0 = sub_x.iloc[0]
        x1 = sub_x.iloc[1]
        
        sc_a = 0
        if clean_txt(x0['dist_d']) == clean_txt(p0_n2): sc_a += 10
        if clean_txt(x0['ward_d']) == clean_txt(p0_n3): sc_a += 5
        if clean_txt(x1['dist_d']) == clean_txt(p1_n2): sc_a += 10
        if clean_txt(x1['ward_d']) == clean_txt(p1_n3): sc_a += 5
        
        sc_b = 0
        if clean_txt(x1['dist_d']) == clean_txt(p0_n2): sc_b += 10
        if clean_txt(x1['ward_d']) == clean_txt(p0_n3): sc_b += 5
        if clean_txt(x0['dist_d']) == clean_txt(p1_n2): sc_b += 10
        if clean_txt(x0['ward_d']) == clean_txt(p1_n3): sc_b += 5
        
        if sc_a >= sc_b:
            poly_excel_map[idx_p0] = x0.name
            poly_excel_map[idx_p1] = x1.name
        else:
            poly_excel_map[idx_p0] = x1.name
            poly_excel_map[idx_p1] = x0.name

    p['district_raw'] = None
    p['ward_raw'] = None
    p['ward_std_2017'] = None
    p['building_name'] = None
    p['address'] = None
    p['notes'] = None
    p['has_contact'] = False

    for idx in range(len(p)):
        fid = p.loc[idx, 'source_fid_top500']
        cands = df_xls[df_xls['FID_top500'] == fid]
        
        if idx in poly_excel_map:
            rx_admin = df_xls.loc[poly_excel_map[idx]]
            dist_val = decode_tcvn3_plain(rx_admin['QuËn/huyÖn'])
            ward_val = decode_tcvn3_plain(rx_admin['X·/Ph\xadêng'])
            note_val = decode_tcvn3_text(rx_admin['Ghi chó'])
            contact_val = rx_admin['Liªn hÖ']
        else:
            rx_admin = cands.iloc[0]
            dist_val = decode_text_thorough(gdf_raw.loc[idx, 'QuËn_huyÖn'])
            ward_val = decode_text_thorough(gdf_raw.loc[idx, 'x_ph_êng'])
            note_val = decode_tcvn3_text(rx_admin['Ghi chó'])
            contact_val = rx_admin['Liªn hÖ']
            
        rx_main = cands.iloc[0]
        bld_val = decode_tcvn3_text(rx_main['Tªn'])
        if bld_val in ['Unknow', 'Unkown']:
            bld_val = None
        addr_val = decode_tcvn3_text(rx_main['§Þa chØ'])
        
        if bld_val: bld_val = standardize_text_casing(bld_val)
        if addr_val: addr_val = standardize_text_casing(addr_val)
        if addr_val:
            # Địa chỉ ghi bằng tọa độ: đổi ký hiệu độ 'o' -> '°' (10o45'49" -> 10°45'49")
            # và bỏ dấu ';' (Excel bản tiếng Việt coi ';' là dấu phân cột khi mở CSV)
            addr_val = re.sub(r"(\d+)o(\d+)'", "\\1°\\2'", addr_val)
            addr_val = re.sub(r"\s*;\s*", ", ", addr_val)
        if bld_val:
            bld_val = re.sub(r"\s*;\s*", ", ", bld_val)
        
        p.loc[idx, 'district_raw'] = dist_val
        p.loc[idx, 'ward_raw'] = ward_val
        
        w_clean = re.sub(r'^(?:Phường|Xã|P\.|X\.)\s*', '', str(ward_val) if ward_val else '', flags=re.IGNORECASE).strip()
        if re.match(r'^\d+$', w_clean):
            w_clean = str(int(w_clean))
        p.loc[idx, 'ward_std_2017'] = w_clean
        
        p.loc[idx, 'building_name'] = bld_val
        p.loc[idx, 'address'] = addr_val
        p.loc[idx, 'notes'] = note_val
        
        has_c = pd.notna(contact_val) and str(contact_val).strip() != ''
        p.loc[idx, 'has_contact'] = has_c

    # Sửa tay 9 chuỗi văn bản mà bộ giải mã TCVN3 tự động không khôi phục đúng
    # (đối chiếu bằng mắt với file Excel gốc). Chỉ sửa chữ, không đổi số liệu.
    TEXT_FIXES = {
        "ROOF_HCM_0002": ("building_name", "Trường Mầm Non Ánh Sao"),
        "ROOF_HCM_0121": ("building_name", "Trung Tâm Thương Mại Ánh Dương"),
        "ROOF_HCM_0338": ("building_name", "Ủy Ban Nhân Dân Quận Tân Phú"),
        "ROOF_HCM_0195": ("address", "Quốc Lộ 1A đối diện Ủy Ban Nhân Dân – Quận ủy Quận 12"),
        "ROOF_HCM_0132": ("building_name", "Chi nhánh Công ty Cổ phần Pin Acquy Miền Nam - Xí nghiệp Pin Con Ó"),
        "ROOF_HCM_0181": ("building_name", "Công Ty CP Dệt May Đông Á"),
        "ROOF_HCM_0081": ("building_name", "Ở giữa CN Công ty May mặc Đông Quang và Công ty CP Sáng Tạo Công Nghiệp - Sangtao J.S. Co."),
        "ROOF_HCM_0108": ("address", "Ấp 4, Xã Đông Thạnh, Huyện Hóc Môn, TP. Hồ Chí Minh, Việt Nam"),
        "ROOF_HCM_0420": ("address", "Ấp 4, Xuân Thới Sơn, Hóc Môn, TP. Hồ Chí Minh, Việt Nam")
    }
    for bid, (fld, val) in TEXT_FIXES.items():
        idx_p = p[p['building_id'] == bid].index[0]
        p.loc[idx_p, fld] = standardize_text_casing(val)

    PHAN_HUY_ICH_BIDS = [
        "ROOF_HCM_0030", "ROOF_HCM_0031", "ROOF_HCM_0032", "ROOF_HCM_0033",
        "ROOF_HCM_0034", "ROOF_HCM_0035", "ROOF_HCM_0044", "ROOF_HCM_0045"
    ]
    for bid in PHAN_HUY_ICH_BIDS:
        idx_p = p[p['building_id'] == bid].index[0]
        old_addr = p.loc[idx_p, 'address']
        if old_addr and "Phan Huy ích" in old_addr:
            p.loc[idx_p, 'address'] = old_addr.replace("Phan Huy ích", "Phan Huy Ích")

    p['name_missing'] = p['building_name'].isna() | (p['building_name'] == '')
    p['has_notes'] = p['notes'].notna() & (p['notes'].str.strip() != '')

    pts_rp_wgs = gpd.GeoDataFrame(geometry=rp_wgs, crs=4326)
    joined_new = gpd.sjoin(pts_rp_wgs, gdf_wards_new[['code', 'name', 'geometry']], how='left', predicate='within')
    if joined_new.index.duplicated().any():
        joined_new = joined_new[~joined_new.index.duplicated(keep='first')]
        
    p['ward_code'] = joined_new['code'].astype(str).values
    p['ward_name_std'] = joined_new['name'].values

    for idx, r in p.iterrows():
        d_raw_clean = clean_txt(r['district_raw'])
        d_bnd_clean = clean_txt(r['district_boundary_2017'])
        if d_raw_clean != d_bnd_clean:
            p.loc[idx, 'district_check_flag'] = True
            p.loc[idx, 'district_check_reason'] = f"Quận trong Excel ({r['district_raw']}) khác ranh giới bản đồ 2017 ({r['district_boundary_2017']})"
        else:
            p.loc[idx, 'district_check_flag'] = False
            p.loc[idx, 'district_check_reason'] = None

    def get_survey_status(note):
        if not note or pd.isna(note):
            return "ok", False
        s = str(note).strip()
        if s.startswith("Loại (Sân bóng)") or s.startswith("Loại (không phải mái nhà)"):
            return "not_a_roof", True
        if s.startswith("Loại (Tổ hợp nhiều mái quá nhỏ)") or s.startswith("Loại <= Mái hấp thụ ánh sáng") or s.startswith("Loại (Khu dân cư"):
            return "unsuitable_roof", True
        if s.startswith("Loại"):
            return "excluded_by_survey", True
        if s.startswith("Hình như đã lắp đặt pin mặt trời"):
            return "possible_existing_pv", False
        if s.startswith("Hình như không phải mái nhà"):
            return "not_a_roof", False
        if s.startswith("Có thể không phù hợp") or s.startswith("Tình trạng mái không phù hợp"):
            return "unsuitable_roof", False
        if s.startswith("Chủ đầu từ thuộc tập đoàn VINGROUP"):
            return "review", False
        if s.startswith("1 dãy phố"):
            return "ok", False
        return "ok", False

    for idx, r in p.iterrows():
        st, ex = get_survey_status(r['notes'])
        p.loc[idx, 'survey_status'] = st
        p.loc[idx, 'surveyor_excluded'] = ex

    # 3 công trình có ghi chú mang tính phỏng đoán ("Hình như không phải mái nhà",
    # "Có thể không phù hợp", "có lẽ đang sửa chữa"): tạm loại khỏi danh mục cơ sở,
    # dùng cho kịch bản độ nhạy. BLD_285 ("Hình như đã lắp đặt pin") KHÔNG thuộc nhóm này.
    UNCERTAIN_NOTE_FIDS = [122, 286, 288]
    p['survey_note_uncertain'] = p['source_fid_top500'].isin(UNCERTAIN_NOTE_FIDS)

    SURVEY_STATUS_SEVERITY = [
        "excluded_by_survey", "not_a_roof", "unsuitable_roof", "possible_existing_pv", "review", "ok"
    ]
    def rollup_status(st_list):
        for st in SURVEY_STATUS_SEVERITY:
            if st in st_list: return st
        return "ok"

    buildings_records = []
    for fid, group in p.groupby('source_fid_top500', sort=True):
        bld_id = f"BLD_{fid:03d}"
        largest_frag = group.sort_values(by='polygon_area_m2', ascending=False).iloc[0]
        
        if len(group) == 1:
            geom_b = group.geometry.iloc[0]
        else:
            geom_b = unary_union(group.geometry)
            
        n_polys = len(group)
        poly_total_m2 = group['polygon_area_m2'].sum().round(2)
        roof_area_m2 = largest_frag['roof_area_m2']
        
        area_ratio = round(poly_total_m2 / roof_area_m2, 4) if roof_area_m2 > 0 else 1.0
        # roof_area_m2 = diện tích KHAI BÁO trong dữ liệu WB (giữ nguyên, không sửa);
        # polygon_area_total_m2 = diện tích đo từ đa giác GIS. Bước sau dùng
        # polygon_area_total_m2 làm biến diện tích chính.
        area_mismatch = bool(abs(area_ratio - 1.0) > 0.05)
        
        st_b = rollup_status(group['survey_status'].tolist())
        ex_b = bool(group['surveyor_excluded'].any())
        unc_b = bool(fid in UNCERTAIN_NOTE_FIDS)
        
        eligible_b = (not ex_b) and (not unc_b)
        
        c_b = geom_b.centroid
        rp_b = geom_b.representative_point()
        
        pt_rp_wgs = gpd.GeoSeries([rp_b], crs=32648).to_crs(4326).iloc[0]
        pt_c_wgs = gpd.GeoSeries([c_b], crs=32648).to_crs(4326).iloc[0]
        
        bld_check_flag = bool(largest_frag['district_check_flag'])
        bld_check_reason = largest_frag['district_check_reason']
        
        frag_notes = [str(n).strip() for n in group['notes'].dropna() if str(n).strip()]
        unique_notes = sorted(list(set(frag_notes)))
        bld_notes = " | ".join(unique_notes) if len(unique_notes) > 0 else None
        bld_has_notes = bool(bld_notes is not None and bld_notes != "")
        
        buildings_records.append({
            'building_id': bld_id,
            'source_fid_top500': fid,
            'cv_group': largest_frag['cv_group'],
            'province': 'Hồ Chí Minh',
            'district_raw': largest_frag['district_raw'],
            'district_2017_fixed': largest_frag['district_2017_fixed'],
            'district_boundary_2017': largest_frag['district_boundary_2017'],
            'district_check_flag': bld_check_flag,
            'district_check_reason': bld_check_reason,
            'ward_raw': largest_frag['ward_raw'],
            'ward_std_2017': largest_frag['ward_std_2017'],
            'ward_code': largest_frag['ward_code'],
            'ward_name_std': largest_frag['ward_name_std'],
            'land_use_type': largest_frag['land_use_type'],
            'roof_type': largest_frag['roof_type'],
            'roof_area_m2': roof_area_m2,
            'polygon_area_total_m2': poly_total_m2,
            'n_polygons': n_polys,
            'area_ratio': area_ratio,
            'area_mismatch': area_mismatch,
            'centroid_x_utm48n': round(c_b.x, 3),
            'centroid_y_utm48n': round(c_b.y, 3),
            'repr_x_utm48n': round(rp_b.x, 3),
            'repr_y_utm48n': round(rp_b.y, 3),
            'centroid_lon': round(pt_c_wgs.x, 6),
            'centroid_lat': round(pt_c_wgs.y, 6),
            'repr_lon': round(pt_rp_wgs.x, 6),
            'repr_lat': round(pt_rp_wgs.y, 6),
            'building_name': largest_frag['building_name'],
            'name_missing': largest_frag['name_missing'],
            'address': largest_frag['address'],
            'has_contact': bool(group['has_contact'].any()),
            'notes': bld_notes,
            'has_notes': bld_has_notes,
            'survey_status': st_b,
            'surveyor_excluded': ex_b,
            'survey_note_uncertain': unc_b,
            'eligible_for_portfolio': eligible_b,
            'geometry': geom_b
        })

    b = gpd.GeoDataFrame(buildings_records, crs=32648)

    bld_el_map = b.set_index('source_fid_top500')['eligible_for_portfolio'].to_dict()
    p['eligible_for_portfolio'] = p['source_fid_top500'].map(bld_el_map)

    ordered_cols_p = [
        'building_id', 'source_fid_top500', 'province', 'district_raw', 'district_2017_fixed',
        'district_boundary_2017', 'district_check_flag', 'district_check_reason', 'ward_raw',
        'ward_std_2017', 'ward_code', 'ward_name_std', 'land_use_type', 'roof_type',
        'roof_area_m2', 'polygon_area_m2', 'fragment_group', 'fragment_count', 'is_fragment',
        'fragment_share', 'cv_group', 'centroid_x_utm48n', 'centroid_y_utm48n', 'repr_x_utm48n',
        'repr_y_utm48n', 'centroid_lon', 'centroid_lat', 'repr_lon', 'repr_lat', 'building_name',
        'name_missing', 'address', 'has_contact', 'notes', 'has_notes', 'survey_status',
        'surveyor_excluded', 'survey_note_uncertain', 'eligible_for_portfolio', 'geometry'
    ]
    p = p[ordered_cols_p]

    ordered_cols_b = [
        'building_id', 'source_fid_top500', 'cv_group', 'province', 'district_raw',
        'district_2017_fixed', 'district_boundary_2017', 'district_check_flag',
        'district_check_reason', 'ward_raw', 'ward_std_2017', 'ward_code', 'ward_name_std',
        'land_use_type', 'roof_type', 'roof_area_m2', 'polygon_area_total_m2', 'n_polygons',
        'area_ratio', 'area_mismatch', 'centroid_x_utm48n', 'centroid_y_utm48n',
        'repr_x_utm48n', 'repr_y_utm48n', 'centroid_lon', 'centroid_lat', 'repr_lon',
        'repr_lat', 'building_name', 'name_missing', 'address', 'has_contact', 'notes',
        'has_notes', 'survey_status', 'surveyor_excluded', 'survey_note_uncertain',
        'eligible_for_portfolio', 'geometry'
    ]
    b = b[ordered_cols_b]

    p_csv = p.copy()
    p_csv['geometry_wkt'] = p_csv.geometry.to_wkt()
    p_csv['geometry_crs'] = "EPSG:32648"
    p_csv_clean = p_csv.drop(columns=['geometry'])

    b_csv = b.copy()
    b_csv['geometry_wkt'] = b_csv.geometry.to_wkt()
    b_csv['geometry_crs'] = "EPSG:32648"
    b_csv_clean = b_csv.drop(columns=['geometry'])

    for target_dir in [BASE_DIR]:
        p.to_parquet(target_dir / "rooftop_polygons_v1.parquet", index=False)
        b.to_parquet(target_dir / "rooftop_clean_v1.parquet", index=False)
        
        poly_gpkg_path = target_dir / "rooftop_polygons_v1.gpkg"
        if poly_gpkg_path.exists(): poly_gpkg_path.unlink()
        p.to_file(poly_gpkg_path, layer="rooftop_polygons", driver="GPKG")
        
        bld_gpkg_path = target_dir / "rooftop_clean_v1.gpkg"
        if bld_gpkg_path.exists(): bld_gpkg_path.unlink()
        b.to_file(bld_gpkg_path, layer="rooftop_clean", driver="GPKG")
        
        p_csv_clean.to_csv(target_dir / "rooftop_polygons_v1.csv", index=False, encoding="utf-8-sig")
        b_csv_clean.to_csv(target_dir / "rooftop_clean_v1.csv", index=False, encoding="utf-8-sig")
        # Bản Excel để xem/nộp (cùng nội dung với CSV)
        for df_x, name, sheet in [(b_csv_clean, "rooftop_clean_v1.xlsx", "rooftop_clean_v1"),
                                  (p_csv_clean, "rooftop_polygons_v1.xlsx", "rooftop_polygons_v1")]:
            with pd.ExcelWriter(target_dir / name, engine="openpyxl") as xw:
                df_x.to_excel(xw, index=False, sheet_name=sheet)
                ws = xw.sheets[sheet]
                ws.freeze_panes = "A2"
                ws.auto_filter.ref = ws.dimensions

    print(f"XUẤT THÀNH CÔNG: {len(b)} tòa nhà (rooftop_clean_v1) và {len(p)} mảnh (rooftop_polygons_v1).")
    return b, p


# ---------------------------------------------------------------------------
# KIỂM TRA CHẤT LƯỢNG: THIẾU, TRÙNG LẶP, NGOẠI LAI
# Chỉ gắn cờ và ghi ra results/, KHÔNG xóa hay sửa giá trị trong bảng sạch
# (schema 39 cột của rooftop_clean_v1 giữ nguyên).
# ---------------------------------------------------------------------------
IQR_K = 1.5          # ngưỡng Tukey chuẩn
AREA_MISMATCH_TOL = 0.05  # trùng với ngưỡng dùng cho cột area_mismatch
OVERLAP_MIN_M2 = 1.0      # bỏ qua chồng lấn < 1 m² (sai số số hóa)


def _iqr_bounds(s, k=IQR_K):
    q1, q3 = s.quantile(0.25), s.quantile(0.75)
    iqr = q3 - q1
    return q1, q3, iqr, q1 - k * iqr, q3 + k * iqr


def run_quality_checks(b, p):
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    print("-" * 80)
    print("KIỂM TRA CHẤT LƯỢNG: missing / duplicate / outlier")

    # 1. Missing ---------------------------------------------------------
    miss = pd.DataFrame({
        "column": [c for c in b.columns if c != "geometry"],
    })
    miss["n_missing"] = [int(b[c].isna().sum() + (b[c].astype(str).str.strip() == "").sum()) for c in miss["column"]]
    miss["pct_missing"] = (miss["n_missing"] / len(b) * 100).round(2)
    miss.to_csv(RESULTS_DIR / "missing_summary.csv", index=False, encoding="utf-8-sig")

    # 2. Duplicate -------------------------------------------------------
    dup_rows = []
    # 2a. building_id trùng
    for bid in b.loc[b["building_id"].duplicated(keep=False), "building_id"].unique():
        dup_rows.append({"check": "duplicate_building_id", "id_a": bid, "id_b": bid, "detail": ""})
    # 2b. Hình học trùng hệt nhau (cấp mảnh)
    wkb = p.geometry.normalize().to_wkb()
    for _, grp in p.groupby(wkb):
        if len(grp) > 1:
            ids = grp["building_id"].tolist()
            for j in range(1, len(ids)):
                dup_rows.append({"check": "identical_geometry", "id_a": ids[0], "id_b": ids[j], "detail": ""})
    # 2c. Chồng lấn không gian giữa các TÒA khác nhau
    bb = b[["building_id", "geometry"]].reset_index(drop=True)
    pairs = gpd.sjoin(bb, bb, how="inner", predicate="intersects")
    pairs = pairs[pairs["building_id_left"] < pairs["building_id_right"]]
    for _, r in pairs.iterrows():
        ga = bb.loc[bb["building_id"] == r["building_id_left"], "geometry"].iloc[0]
        gb = bb.loc[bb["building_id"] == r["building_id_right"], "geometry"].iloc[0]
        inter = ga.intersection(gb).area
        if inter >= OVERLAP_MIN_M2:
            dup_rows.append({"check": "spatial_overlap", "id_a": r["building_id_left"],
                             "id_b": r["building_id_right"], "detail": f"overlap_m2={inter:.2f}"})
    # 2d. Trùng (tên, địa chỉ) giữa các tòa khác nhau: chỉ để tham khảo, không phải lỗi
    named = b[b["building_name"].notna()]
    for (nm, ad), grp in named.groupby(["building_name", "address"]):
        if len(grp) > 1:
            ids = grp["building_id"].tolist()
            for j in range(1, len(ids)):
                dup_rows.append({"check": "same_name_and_address", "id_a": ids[0], "id_b": ids[j],
                                 "detail": f"{nm} | {ad}"})
    dup = pd.DataFrame(dup_rows, columns=["check", "id_a", "id_b", "detail"])
    dup.to_csv(RESULTS_DIR / "duplicate_check.csv", index=False, encoding="utf-8-sig")

    # Nhóm cơ sở (site_group): các mái cùng tên + địa chỉ là các nhà xưởng của CÙNG một cơ sở.
    # Không phải bản ghi trùng (hình học khác nhau), nhưng phải nằm cùng fold khi chia train/test.
    site = b[["building_id", "building_name", "address"]].copy()
    key = site["building_name"].fillna("") + " | " + site["address"].fillna("")
    key = key.where(site["building_name"].notna(), site["building_id"])  # không tên -> nhóm riêng
    codes = {k: f"SITE_{i:03d}" for i, k in enumerate(sorted(key.unique()))}
    site["site_group"] = key.map(codes)
    site["site_size"] = site.groupby("site_group")["building_id"].transform("count")
    site[["building_id", "site_group", "site_size"]].to_csv(
        RESULTS_DIR / "site_groups.csv", index=False, encoding="utf-8-sig")

    # 3. Outlier (IQR Tukey) ----------------------------------------------
    # Diện tích lệch phải mạnh (mẫu là ~500 mái LỚN NHẤT), nên xét trên log10.
    vars_ = {
        "roof_area_m2": b["roof_area_m2"],
        "polygon_area_total_m2": b["polygon_area_total_m2"],
        "log10_polygon_area_total_m2": np.log10(b["polygon_area_total_m2"]),
        "area_ratio": b["area_ratio"],
    }
    summ, flags = [], []
    for name, s in vars_.items():
        q1, q3, iqr, lo, hi = _iqr_bounds(s)
        if name == "area_ratio":
            # IQR của area_ratio ~ 0 nên dùng ngưỡng nghiệp vụ thay vì IQR
            lo, hi = 1 - AREA_MISMATCH_TOL, 1 + AREA_MISMATCH_TOL
        low, high = s < lo, s > hi
        summ.append({"variable": name, "n": int(s.notna().sum()), "min": s.min(), "q1": q1,
                     "median": s.median(), "q3": q3, "max": s.max(), "iqr": iqr,
                     "lower_bound": lo, "upper_bound": hi,
                     "n_low": int(low.sum()), "n_high": int(high.sum()),
                     "rule": "abs(ratio-1)>0.05" if name == "area_ratio" else f"Tukey IQR k={IQR_K}"})
        for i in s.index[low | high]:
            flags.append({"building_id": b.loc[i, "building_id"], "variable": name,
                          "value": s.loc[i], "side": "low" if low.loc[i] else "high",
                          "eligible_for_portfolio": bool(b.loc[i, "eligible_for_portfolio"])})
    pd.DataFrame(summ).to_csv(RESULTS_DIR / "outlier_summary.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(flags, columns=["building_id", "variable", "value", "side", "eligible_for_portfolio"]) \
        .to_csv(RESULTS_DIR / "outlier_check.csv", index=False, encoding="utf-8-sig")

    # Hình boxplot (làm tròn chỉ ở bước vẽ)
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2))
    axes[0].boxplot(b["polygon_area_total_m2"], whis=IQR_K)
    axes[0].set_title("Diện tích GIS (m²)")
    axes[1].boxplot(np.log10(b["polygon_area_total_m2"]), whis=IQR_K)
    axes[1].set_title("log10 diện tích GIS")
    axes[2].scatter(b["roof_area_m2"], b["polygon_area_total_m2"], s=10, alpha=0.6)
    lim = [0, b["roof_area_m2"].max() * 1.05]
    axes[2].plot(lim, lim, lw=1, color="grey")
    m = b["area_mismatch"]
    axes[2].scatter(b.loc[m, "roof_area_m2"], b.loc[m, "polygon_area_total_m2"], s=40, color="red",
                    label="area_mismatch")
    axes[2].set_xlabel("roof_area_m2 (khai báo)")
    axes[2].set_ylabel("polygon_area_total_m2 (GIS)")
    axes[2].set_title("Khai báo vs GIS")
    axes[2].legend()
    for ax in axes[:2]:
        ax.set_xticks([])
    fig.suptitle(f"Kiểm tra ngoại lai - rooftop_clean_v1 (n={len(b)})")
    fig.tight_layout()
    fig.savefig(RESULTS_DIR / "outlier_boxplot.png", dpi=150)
    plt.close(fig)

    print(f" -> missing_summary.csv, duplicate_check.csv ({len(dup)} dòng), "
          f"outlier_summary.csv, outlier_check.csv ({len(flags)} cờ), outlier_boxplot.png")


if __name__ == "__main__":
    b_out, p_out = clean_pipeline()
    run_quality_checks(b_out, p_out)
