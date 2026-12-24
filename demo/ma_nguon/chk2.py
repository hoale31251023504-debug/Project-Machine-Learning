"""So bộ giải nhanh với MILP ở 500 tỷ trên lưới yêu cầu riêng. Mức kém tính theo cận trên của MILP nên không bị đánh giá thấp."""
import json,subprocess,itertools,sys,time
from multiprocessing import Pool
import numpy as np
from chk import g,k,s,p,w,cost,csr_matrix,milp,vstack,LinearConstraint,Bounds
S=[(30,10,5,7.),(30,10,10,7.),(30,10,25,2.5),(30,10,25,6.)]+list(itertools.product((0,10,20,30,40),(5,10,15,30),(0,15,30),(0,1.5,5,10)))
def f(a):
    dn,cap,pub,t=a;B=5e5;e=g*np.where(s>0,1-t/100,1);A=[csr_matrix(cost)];lo=[-np.inf];hi=[B]
    if dn:A.append(csr_matrix(cost*(s==2)));lo.append(dn/100*B);hi.append(np.inf)
    if pub:A.append(csr_matrix(cost*p));lo.append(pub/100*B);hi.append(np.inf)
    if cap<30:
        for j in range(w.max()+1):A.append(csr_matrix(cost*(w==j)));lo.append(-np.inf);hi.append(cap/100*B)
    t0=time.time();r=milp(-e/1e3,integrality=np.ones(len(g)),bounds=Bounds(0,1),constraints=LinearConstraint(vstack(A),lo,hi),options=dict(mip_rel_gap=2e-5,time_limit=8))
    assert r.x is not None,(a,r.message)
    x=r.x>.5;return dict(a=a,status=int(r.status),obj=float(-r.fun*1e3),bound=float(-r.mip_dual_bound*1e3),n=int(x.sum()),dn=float(cost[x&(s==2)].sum()/B*100),sel=np.where(x)[0].tolist(),t=time.time()-t0)
if __name__=='__main__':
    i,m=map(int,sys.argv[1:]);q=S[i::m]
    with Pool(4) as P:R=P.map(f,q,1)
    json.dump(R,open(f'chk2_{i}.json','w'));print(i,len(R),max(r['t'] for r in R))
