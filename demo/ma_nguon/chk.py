import json,numpy as np,sys
from multiprocessing import Pool
from scipy.optimize import milp,LinearConstraint,Bounds
from scipy.sparse import csr_matrix,vstack
D=json.load(open('data.json'));g=np.array(D['g']);k=np.array(D['k']);s=np.array(D['s']);p=np.array(D['p']);w=np.array(D['w']);cost=k*12.5
S=[dict(B=500),dict(B=500,dn=.2),dict(B=500,dn=.4),dict(B=500,cap=.1),dict(B=500,cap=.15),dict(B=500,cap=.05),dict(B=500,pub=.2),dict(B=500,pub=.3),dict(B=500,trust=.99),dict(B=500,trust=.98),dict(B=500,trust=.95),dict(B=500,trust=.8),dict(B=500,dn=.2,cap=.1,pub=.2),dict(B=500,dn=.4,cap=.05,pub=.3),dict(B=500,dn=.2,trust=.9),dict(B=100,dn=.2,cap=.1,pub=.3),dict(B=100,cap=.1),dict(B=2000,dn=.2,cap=.1,pub=.3),dict(B=1500,cap=.05,dn=.4),dict(B=50,dn=.3,cap=.2)]
def f(o):
    B=o['B']*1000;e=g*np.where(s>0,o.get('trust',1),1);A=[csr_matrix(cost)];lo=[-np.inf];hi=[B]
    if 'dn' in o:A.append(csr_matrix(cost*(s==2)));lo.append(o['dn']*B);hi.append(np.inf)
    if 'pub' in o:A.append(csr_matrix(cost*p));lo.append(o['pub']*B);hi.append(np.inf)
    if 'cap' in o:
        for j in range(w.max()+1):A.append(csr_matrix(cost*(w==j)));lo.append(-np.inf);hi.append(o['cap']*B)
    r=milp(-e/1e3,integrality=np.ones(len(g)),bounds=Bounds(0,1),constraints=LinearConstraint(vstack(A),lo,hi),options=dict(mip_rel_gap=1e-5,time_limit=12))
    return None if r.x is None else [r.status,float(-r.fun*1e3),int((r.x>.5).sum()),float(r.mip_gap)]
if __name__=='__main__':
    with Pool(4) as P:r=P.map(f,S,1)
    json.dump([S,r],open('chk.json','w'))
