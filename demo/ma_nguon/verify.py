# Kiem tra doc lap: tai CSV tu demo, noi voi du lieu goc cua bo chot, tinh lai moi rang buoc va so voi so tren man hinh
import pandas as pd,re,json,random
from playwright.sync_api import sync_playwright
b=pd.read_parquet('/mnt/project-files/data_chot_v2.1/data/buildings_model_ready.parquet').set_index('building_id')
D=json.load(open('data.json'));milp={D['id'][i] for i in D['milp']['500']}
num=lambda s:float(s.replace('.','').replace(',','.'))
random.seed(1);S=[(0,30,0,0),(30,10,5,7),(30,10,15,7),(30,10,25,3)]+[(random.randrange(0,41,5),random.randrange(5,31,5),random.randrange(0,31,5),random.randrange(0,21)/2) for _ in range(26)]
with sync_playwright() as p:
    B=p.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--no-sandbox']);g=B.new_page(reduced_motion='reduce');er=[];g.on('pageerror',lambda e:er.append(str(e)));g.goto('file:///root/demo/Demo_chon_mai_nha.html');bad=0
    for dn,cap,pub,t in S:
        g.click('[data-j="4"]')
        for k,v in zip(('dn','cap','pub','trust'),(dn,cap,pub,t)):g.fill('#k-'+k,str(v))
        R4=g.inner_text('#r-num');H=[g.inner_text('#h-'+k) for k in('dn','cap','pub')];g.click('#r-go');E=g.inner_text('#end')
        with g.expect_download() as d:g.click('#csv')
        f=d.value.path();raw=open(f,encoding='utf-8-sig').read().split('\n');head=[x for x in raw if x.startswith('"# ')]
        c=pd.read_csv(f,skiprows=len(head),encoding='utf-8-sig');q=b.loc[c.ma_mai]
        kwp=(.7*.2*q.roof_area_m2).round(2);cost=(q.installed_capacity_kwp_estimated if 'installed_capacity_kwp_estimated' in q else kwp)*12.5;G=q.potential_generation_kwh_year_formula
        dnp=cost[q.source=='osm_danang'].sum()/5e3;wm=cost.groupby(q.ward_code).sum().max()/5e3;pb=cost[q.is_public_facility.astype(bool)].sum()/5e3;e=(G*(1-t/100*(q.source!='survey_wb'))).sum()
        ok=dict(trung=c.ma_mai.is_unique,ngansach=cost.sum()<=5e5+.5,dn=dnp>=dn-.001,cap=cap>=30 or wm<=cap+.001,pub=pb>=pub-.001,
          n4=str(len(c)) in re.sub(r'\.','',R4),n5=E.startswith(f'{len(c)} mái'),g4=f'{G.sum()/1e6:.1f}'.replace('.',',') in R4,g5=f'{G.sum()/1e6:.1f}'.replace('.',',') in E,
          e4=(t==0) or f'{e/1e6:.1f}'.replace('.',',') in R4,cp=f'{cost.sum()/1e3:.3f}'[:6].replace('.',',') in R4,hd=abs(num(re.search(r'đạt ([\d,]+)',H[0])[1])-dnp)<.011,hc=abs(num(re.search(r'là ([\d,]+)',H[1])[1])-wm)<.011,hp=abs(num(re.search(r'đạt ([\d,]+)',H[2])[1])-pb)<.011,gcsv=abs(c.kwh_nam_cong_thuc.sum()-G.sum())<200)
        if not all(ok.values()):bad+=1;print('SAI',(dn,cap,pub,t),[k for k,v in ok.items() if not v])
        if (dn,cap,pub,t) in S[:2]:
            print(d.value.suggested_filename,'\n'.join(head));print(raw[len(head)],'\n',raw[len(head)+1]);print((dn,cap,pub,t),'n',len(c),'chi',round(cost.sum()/1e3,4),'DN mai',int((q.source=='osm_danang').sum()),'DN%',round(dnp,3),'phuong max%',round(wm,3),'cong%',round(pb,3),'G',round(G.sum()/1e6,3),'e',round(e/1e6,3),'trung MILP',len(set(c.ma_mai)&milp))
    print(len(S),'kich ban, sai',bad,er)
