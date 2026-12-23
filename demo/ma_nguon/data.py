import geopandas as gpd,pandas as pd,numpy as np,glob,json,math
from shapely.affinity import rotate
R='/root/x/'
b=gpd.read_parquet(glob.glob(R+'v21/*/outputs/buildings_v2_reviewed.parquet')[0]);b=b[b.eligible_for_portfolio_v2_1].reset_index(drop=True)
u=b.to_crs(32648)
wc,wn=pd.factorize(b.ward_name_new)
polys=[]
for p in u.geometry:
    if p.geom_type!='Polygon':p=max(p.geoms,key=lambda q:q.area)
    m=np.array(p.minimum_rotated_rectangle.exterior.coords);e=m[1:3]-m[0:2];L=e[np.argmax((e**2).sum(1))]
    q=rotate(p,-math.degrees(math.atan2(L[1],L[0])),origin='centroid').simplify(.15)
    c=np.array(q.exterior.coords)[:-1];c=c-c.min(0);polys.append(np.round(c*10).astype(int).ravel().tolist())
D=dict(id=b.building_id.tolist(),a=b.roof_area_m2.round(2).tolist(),k=b.potential_capacity_kwp_formula.tolist(),g=b.potential_generation_kwh_year_formula.tolist(),v=b.pvout_daily.round(3).tolist(),
 s=b.source.map({'survey_wb':0,'osm_hcmc':1,'osm_danang':2}).tolist(),p=b.is_public_facility.astype(int).tolist(),w=wc.tolist(),wn=list(wn),t=b.policy_segment.map({'public_facility':0,'industrial_commercial':1,'residential':2,'other_unknown':3}).tolist(),
 x=b.repr_lon.round(5).tolist(),y=b.repr_lat.round(5).tolist(),q=polys)
MI=json.load(open('milp.json'));D['milp']=MI
ml=json.load(open('ml.json'))
for k in ml.values():
    k['te']=[int(i) for i in k['te']]
D['ml']=ml
r=gpd.read_file(glob.glob(R+'v21/*/data/reference/*.gpkg')[0]);print(r.drop(columns=['geometry','source']).to_string())
base={}
for key,pat in [('hcm','HCMC'),('dn','DaNang')]:
    g=gpd.read_file(glob.glob(R+f'tong/Ranh*/{pat}*.gpkg')[0]).to_crs(4326)
    col=[c for c in r.columns if c!='geometry']
    s=b[b.source.isin(['survey_wb','osm_hcmc'] if key=='hcm' else ['osm_danang'])]
    # ranh cũ chứa nhiều công trình nhất
    j=max(range(len(r)),key=lambda i:(r.geometry[i].contains(gpd.points_from_xy(s.repr_lon,s.repr_lat)).sum() if hasattr(r.geometry[i],'contains') else 0,-r.geometry[i].area))
    old=r.geometry[j].buffer(0);print(key,'old=',r.iloc[j].drop('geometry').to_dict())
    g=g[g.representative_point().within(old)]
    g.geometry=g.geometry.simplify(.0009)
    rings=[]
    for m in g.geometry:
        m=m.intersection(old.simplify(.0009).buffer(0))
        for q in getattr(m,'geoms',[m]):
            if q.geom_type=='Polygon' and q.area>2e-6: rings.append([round(v,4) for c in q.exterior.coords for v in c])
    base[key]=rings;print(key,len(g),sum(map(len,rings)),gpd.GeoSeries(g.geometry).total_bounds)
D['base']=base
json.dump(D,open('data.json','w'),ensure_ascii=False,separators=(',',':'));import os;print(os.path.getsize('data.json'))
print([ (i,D['wn'][wc[b.index[b.building_id==i][0]]]) for i in ['OSM_DAN_0822','OSM_HCM_0540','BLD_333','BLD_126','BLD_166','BLD_329']])
