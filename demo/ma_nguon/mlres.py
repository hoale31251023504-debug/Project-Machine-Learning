"""Đưa kết quả ML thật của data_chot_v2.1 vào data.json (khóa r). Không huấn luyện lại, không làm tròn trước."""
import json,sys
import pandas as pd
from duong_dan import ROOT
P=(sys.argv[1] if len(sys.argv)>1 else str(ROOT))+'/'
D=json.load(open('data.json'))
b=pd.read_csv(P+'results/ml_benchmark.csv');SP=['random','block','osm_danang->osm_hcmc','osm_hcmc->osm_danang']
g=lambda c:{e:{m:[float(b[(b.experiment==e)&(b.model==m)&(b.split==s)][c].iloc[0]) for s in SP] for m in b.model.unique()} for e in ['E1','E2','E4']}
r=pd.read_csv(P+'results/e2_decision_regret.csv');r=r[r.budget_ty==500].set_index(['experiment','model'])
f=pd.read_csv(P+'data/folds.csv');assert f.building_id.tolist()==D['id']
o=pd.read_parquet(P+'results/oof_predictions_block.parquet');o=o[(o.experiment=='E1')&(o.seed==0)&(o.model=='LR_log')].set_index('building_id')

D['r']=dict(r2=g('R2_mean'),mape=g('MAPE_pct_mean'),
  reg={'|'.join(k):[float(r.loc[k].regret_pct_mean),float(r.loc[k].jaccard_pct_mean)] for k in r.index},
  rnd=''.join(map(str,f.random_seed0)),blk=''.join(map(str,f.block_seed0)),oof=[round(float(o.y_pred[i])) for i in D['id']])
json.dump(D,open('data.json','w'),ensure_ascii=False,separators=(',',':'))
