"""Tính lại ràng buộc của 7.938 danh sách từ data_chot_v2.1, không dùng số do trang tính. Ghi hai bảng bằng chứng.

python kiem_thu_doc_lap.py <thư mục gốc của kho> <thư mục kết quả>. Chưa có chk2_0..7.json thì chỉ ghi bảng 7.938."""
import json,sys,glob
import numpy as np,pandas as pd
P,OUT=sys.argv[1],sys.argv[2]
J=json.load(open('kiem_thu_picks.json'));b=pd.read_parquet(P+'/data/buildings_model_ready.parquet').set_index('building_id').loc[J['id']]
D=json.load(open('data.json'));k=np.array(D['k']);assert np.abs(k-.14*b.roof_area_m2.values).max()<.01
c=k*12.5;g=b.potential_generation_kwh_year_formula.values;dn=(b.source=='osm_danang').values;os=(b.source!='survey_wb').values;pb=b.is_public_facility.astype(bool).values;w=pd.factorize(b.ward_code)[0];R=[]
for a,cap,p,t,ok,s in J['o']:
    s=np.array(s);cs=c[s];x=dict(yc_da_nang_pct=a,yc_tran_phuong_pct='khong' if cap>=30 else cap,yc_cong_pct=p,tinh_bot_rui_ro_pct=t,so_mai=len(s),so_mai_da_nang=int(dn[s].sum()),chi_phi_ty=cs.sum()/1e3,da_nang_pct=cs[dn[s]].sum()/5e3,phuong_cao_nhat_pct=np.bincount(w[s],cs).max()/5e3,cong_trinh_cong_pct=cs[pb[s]].sum()/5e3,san_luong_cong_thuc_gwh=g[s].sum()/1e6,san_luong_sau_dieu_chinh_gwh=(g[s]*np.where(os[s],1-t/100,1)).sum()/1e6)
    e=1e-6;x|=dict(dat_ngan_sach=x['chi_phi_ty']<=500+e,dat_da_nang=x['da_nang_pct']>=a-e,dat_tran_phuong=cap>=30 or x['phuong_cao_nhat_pct']<=cap+e,dat_cong=x['cong_trinh_cong_pct']>=p-e,khong_trung_mai=len(set(s.tolist()))==len(s))
    x['dat_tat_ca']=all(x[q] for q in x if q.startswith('dat_') or q=='khong_trung_mai');x['demo_bao_dat']=ok;R.append(x)
R=pd.DataFrame(R).round(6);R.to_csv(OUT+'/kiem_thu_7938_to_hop.csv',index=False,encoding='utf-8-sig')
print(len(R),'to hop; dat',int(R.dat_tat_ca.sum()),'; demo va kiem tra doc lap khac nhau',int((R.dat_tat_ca!=R.demo_bao_dat).sum()),'; chi phi',R.chi_phi_ty.min(),R.chi_phi_ty.max())
Q=R.set_index(['yc_da_nang_pct','yc_tran_phuong_pct','yc_cong_pct','tinh_bot_rui_ro_pct']);M=[]
for f in sorted(glob.glob('chk2_[0-7].json')):
    for r in json.load(open(f)):
        a,cap,p,t=r['a'];q=Q.loc[(a,'khong' if cap>=30 else cap,p,float(t))];s=np.array(r['sel']);v=(g[s]*np.where(os[s],1-t/100,1)).sum()/1e6;assert c[s].sum()<=5e5+1e-2
        M.append(dict(yc_da_nang_pct=a,yc_tran_phuong_pct='khong' if cap>=30 else cap,yc_cong_pct=p,tinh_bot_rui_ro_pct=t,so_mai_nhanh=q.so_mai,so_mai_milp=len(s),nhanh_gwh_sau_dieu_chinh=q.san_luong_sau_dieu_chinh_gwh,milp_gwh_sau_dieu_chinh=v,can_tren_milp_gwh=r['bound']/1e6,kem_nghiem_milp_pct=100*(1-q.san_luong_sau_dieu_chinh_gwh/v),kem_can_tren_pct=100*(1-q.san_luong_sau_dieu_chinh_gwh/(r['bound']/1e6)),giay_giai=r['t']))
if not M:sys.exit('Chưa có chk2_*.json: bỏ qua phần so với MILP')
M=pd.DataFrame(M).round(6);assert not M.duplicated(M.columns[:4].tolist()).any();M.to_csv(OUT+'/so_voi_milp_244_to_hop.csv',index=False,encoding='utf-8-sig');print(len(M),'kem nghiem max',M.kem_nghiem_milp_pct.max(),'kem can tren max',M.kem_can_tren_pct.max(),'tb',M.kem_nghiem_milp_pct.mean())
