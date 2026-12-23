import geopandas as gpd,pandas as pd,numpy as np,glob,json,time,sys
from scipy.optimize import milp,LinearConstraint,Bounds
from scipy.sparse import csr_matrix,vstack
R='/root/x/'
b=gpd.read_parquet(glob.glob(R+'v21/*/outputs/buildings_v2_reviewed.parquet')[0]);b=b[b.eligible_for_portfolio_v2_1].reset_index(drop=True)
g=b.potential_generation_kwh_year_formula.values;k=b.potential_capacity_kwp_formula.values;pv=b.pvout_daily.values
cost=k*12.5  # trieu dong
dn=(b.source=='osm_danang').values;pub=b.is_public_facility.astype(bool).values;osm=(b.source!='survey_wb').values
w=pd.factorize(b.ward_code)[0]
def solve(B,obj=g,extra=[]):
    A=[csr_matrix(cost)];lo=[-np.inf];hi=[B]
    for a,l,h in extra:A.append(csr_matrix(a));lo.append(l);hi.append(h)
    r=milp(-obj/1e3,integrality=np.ones(len(g)),bounds=Bounds(0,1),constraints=LinearConstraint(vstack(A),lo,hi),options=dict(mip_rel_gap=1e-7,time_limit=60))
    return np.where(r.x>.5)[0],r.status
def greedy(B,key):
    s=[];c=0
    for i in np.lexsort((np.arange(len(g)),-key)) :
        if c+cost[i]<=B+1e-6:s.append(i);c+=cost[i]
    return np.array(s)
P=pd.read_csv(R+'p2/budget_scenarios_4methods_full_v3.csv');P=P[P.cost_scenario=='base']
MI={}
for B in [50,100,250,500,1000,1500,2000]:
    s,st=solve(B*1000);MI[B]=s.tolist()
    q=P[(P.budget_vnd==B*10**9)].set_index('method')
    for n,sel in [('Baseline_Area',greedy(B*1000,b.roof_area_m2.values)),('Baseline_Benefit_Cost',greedy(B*1000,g/cost)),('Knapsack_MILP',s)]:
        if n in q.index: print(B,n,len(sel),round(g[sel].sum(),1),'| Phuong',q.selected_count[n],q.generation_kwh_year_formula_sum[n],st)
print('avail budgets',sorted(P.budget_vnd.unique()/1e9))
json.dump(MI,open('milp.json','w'))
# selected extents
s=MI[2000];print(b.loc[s,['repr_lon','repr_lat']].describe(percentiles=[.02,.98]))
s=MI[500];print(b.loc[s,['repr_lon','repr_lat']].describe());print(b.loc[s].groupby('ward_name_new').size().sort_values()[-8:])
