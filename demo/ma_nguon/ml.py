import geopandas as gpd,pandas as pd,numpy as np,glob,json
from lightgbm import LGBMRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import r2_score
b=gpd.read_parquet(glob.glob('/root/x/v21/*/outputs/buildings_v2_reviewed.parquet')[0]);b=b[b.eligible_for_portfolio_v2_1].reset_index(drop=True)
T='potential_generation_kwh_year_formula';out={}
grid=np.geomspace(30,42000,240)
for a,c in [('osm_hcmc','osm_danang'),('osm_danang','osm_hcmc')]:
    tr,te=b[b.source==a],b[b.source==c];P=[];G=[]
    lr=LinearRegression().fit(np.log(tr[['roof_area_m2']]),np.log(tr[T]))
    pl=np.exp(lr.predict(np.log(te[['roof_area_m2']])))
    rs=[]
    for s in range(5):
        m=LGBMRegressor(n_estimators=300,learning_rate=.05,num_leaves=31,subsample=.8,subsample_freq=1,colsample_bytree=.8,random_state=s,n_jobs=4,verbose=-1).fit(tr[['roof_area_m2']],np.log(tr[T]))
        p=np.exp(m.predict(te[['roof_area_m2']]));rs.append(r2_score(te[T],p))
        P.append(p);G.append(np.exp(m.predict(pd.DataFrame({'roof_area_m2':grid}))))
    print(a,c,'LR',r2_score(te[T],pl),'LGB',np.mean(rs),rs[0],'max train',tr.roof_area_m2.max(),'pv',tr.pvout_daily.mean(),te.pvout_daily.mean())
    t=te.assign(pl=pl,pg=P[0]).nlargest(6,'roof_area_m2')[['building_id','roof_area_m2',T,'pl','pg']];print(t)
    out[a]=dict(coef=float(lr.coef_[0]),b0=float(lr.intercept_),grid=G[0].round(0).tolist(),te=te.index.tolist(),pg=P[0].round(0).tolist(),maxA=float(tr.roof_area_m2.max()),pvtr=float(tr.pvout_daily.mean()),pvte=float(te.pvout_daily.mean()))
json.dump(out,open('ml.json','w'))
wb=b[b.source=='survey_wb'];f=wb[wb.roof_type.str.contains('flat')]
pd.set_option('display.width',200)
print(f.sort_values('pvout_daily')[['building_id','roof_type','building_type','ward_name_new','roof_area_m2','pvout_daily']].to_string())
o=b[(b.source=='osm_hcmc')&(b.pvout_daily>3.95)].sort_values('pvout_daily');print(o[['building_id','roof_area_m2','pvout_daily','ward_name_new','building_type']].tail(25).to_string())
