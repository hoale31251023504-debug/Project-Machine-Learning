"""Thử demo trên Chrome: hình, số, kết luận và CSV phải cùng một danh sách; thử biên, kéo nhanh, bỏ yêu cầu, đổi tab, trường hợp không đạt."""
import json,re,itertools,sys,io
import pandas as pd
from playwright.sync_api import sync_playwright
F=sys.argv[1] if len(sys.argv)>1 else 'FINAL_Demo_Solar_Rooftop_Optimization.html'
J=json.load(open('kiem_thu_picks.json'));PK={tuple(map(float,o[:4])):[J['id'][i] for i in o[5]] for o in J['o']}
T=pd.read_csv('/mnt/project-files/Project6_demo/bang_chung_kiem_thu/kiem_thu_7938_to_hop.csv',encoding='utf-8-sig')
T['yc_tran_phuong_pct']=T.yc_tran_phuong_pct.replace('khong','30').astype(float);T=T.set_index(list(T.columns[:4]))
SPY="""(()=>{const c=CanvasRenderingContext2D.prototype,F=c.fill,A=c.arc,R=c.clearRect,G=HTMLCanvasElement.prototype.getContext;window.N={};
c.fill=function(){const i=this.canvas.id;if(i.startsWith('tray')||/^e\\d/.test(i))N[i]=(N[i]||0)+1;return F.apply(this,arguments)};c.arc=function(){const i=this.canvas.id;N[i]=(N[i]||0)+1;return A.apply(this,arguments)};
c.clearRect=function(){N[this.canvas.id]=0;return R.apply(this,arguments)};HTMLCanvasElement.prototype.getContext=function(){if(this.id.startsWith('map'))N[this.id]=0;return G.apply(this,arguments)}})()"""
from decimal import Decimal as DC,ROUND_HALF_UP
vi=lambda x,d:f'{DC(str(x)).quantize(DC(1).scaleb(-d),ROUND_HALF_UP):,.{d}f}'.replace(',','_').replace('.',',').replace('_','.')
KS=('dn','cap','pub','trust');bad=[];n=0
def chk(c,m):
    global n;n+=1
    if not c:bad.append(m);print('SAI',m)
with sync_playwright() as p:
    B=p.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--no-sandbox']);g=B.new_page(viewport=dict(width=1366,height=768),reduced_motion='reduce');er=[]
    g.on('pageerror',lambda e:er.append(str(e)));g.on('console',lambda m:m.type=='error' and er.append(m.text));g.on('request',lambda r:r.url.startswith('http') and er.append(r.url));g.add_init_script(SPY);g.goto(f'file:///root/demo/{F}')
    def put(cfg):
        for k,v in zip(KS,cfg):g.fill('#k-'+k,f'{v:g}')
    def clean(w):
        t=g.inner_text('body');chk(not re.search(r'NaN|Infinity|undefined|null',t),('chu la',w))
    def one(cfg):
        q=T.loc[tuple(map(float,cfg))];ids=PK[tuple(map(float,cfg))];none=cfg==(0,30,0,0);g.click('[data-j="4"]');put(cfg);s=g.inner_text('#r-num')
        chk(g.evaluate('[N.tray4,N.map4]')==[len(ids)]*2,(cfg,'hinh',g.evaluate('N')));chk(vi(len(ids),0) in s and vi(q.chi_phi_ty,3) in s and vi(q.san_luong_cong_thuc_gwh,1) in s,(cfg,'so'));chk(cfg[3]==0 or vi(q.san_luong_sau_dieu_chinh_gwh,1) in s,(cfg,'dieu chinh'))
        for k,c in(('dn','da_nang_pct'),('cap','phuong_cao_nhat_pct'),('pub','cong_trinh_cong_pct')):chk(vi(q[c],2)+'%' in g.inner_text('#h-'+k),(cfg,k,q[c],g.inner_text('#h-'+k)))
        chk('chưa tìm được' not in g.inner_text('#r-h'),(cfg,'ket luan'));clean(cfg);g.click('#r-go');chk(g.inner_text('#end').startswith(f'{vi(len(ids),0)} mái') and g.evaluate('[N.e0,N.e1,N.e2]')==[len(ids)]*3,(cfg,'de xuat'));clean(cfg)
        with g.expect_download() as d:g.click('#csv')
        raw=open(d.value.path(),encoding='utf-8-sig').read();c=pd.read_csv(io.StringIO(raw),skiprows=11);hd='\n'.join(raw.split('\n')[:11])
        chk(list(c.ma_mai)==ids and not c.isna().any().any(),(cfg,'csv khac'));chk(abs(c.chi_phi_trieu_dong.sum()/1e3-q.chi_phi_ty)<1e-6 and abs(c.kwh_nam_cong_thuc.sum()/1e6-q.san_luong_cong_thuc_gwh)<1e-3 and abs(c.kwh_nam_sau_dieu_chinh.sum()/1e6-q.san_luong_sau_dieu_chinh_gwh)<1e-3,(cfg,'csv tong'))
        chk(all(x in hd for x in(f'Đà Nẵng: {cfg[0]}%',f'công trình công: {cfg[2]}%',f'khảo sát: {cfg[3]:g}%','không giới hạn' if cfg[1]==30 else f'mỗi phường: {cfg[1]}%','bộ giải nhanh')),(cfg,'csv dau'));chk(d.value.suggested_filename.endswith('chua_co_yeu_cau.csv' if none else 'yeu_cau_rieng.csv'),(cfg,'ten file'));return hd
    S=[(0,30,0,0),(30,10,5,7),(30,10,25,7),(30,10,25,6),(30,10,15,7),(0,30,0,1.5),(0,30,0,10),(0,25,0,0)]+list(itertools.product((0,40),(5,30),(0,30),(0,10)));S=list(dict.fromkeys(S))
    for c in S:
        h=one(c)
        if c==(30,10,25,7):print(h);g.screenshot(path='shot/f5.png');g.click('#e-back');g.screenshot(path='shot/f4.png');print(g.inner_text('#r-h'),'\n',g.inner_text('#knobs'))
        if c==(0,30,0,1.5):print(g.inner_text('#e-h'),g.inner_text('#e-sub'));g.click('#e-back');print(g.inner_text('#r-h'))
    print('cau hinh',len(S))
    # kéo nhanh rồi so với cấu hình cuối; bỏ yêu cầu
    g.click('[data-j="4"]');base=None
    import random;random.seed(4);A=[(random.randrange(0,41,5),random.randrange(5,31,5),random.randrange(0,31,5),random.randrange(21)/2) for _ in range(200)]
    g.evaluate("A=>{for(const a of A)['dn','cap','pub','trust'].forEach((k,j)=>{const e=document.getElementById('k-'+k);e.value=a[j];e.dispatchEvent(new Event('input'))})}",A);one(A[-1])
    g.click('[data-j="4"]');g.click('#r-reset');chk([g.input_value('#k-'+k) for k in KS]==['0','30','0','0'] and g.evaluate('[N.tray4,N.map4]')==[262,262] and '→' not in g.inner_text('#r-num'),'bo yeu cau');one((0,30,0,0))
    # animation bật: danh sách cuối phải đúng sau khi kéo liên tiếp
    g.emulate_media(reduced_motion='no-preference');g.reload();g.click('[data-j="4"]')
    for c in A[:12]:put(c)
    g.wait_for_timeout(900);chk(g.evaluate('[N.tray4,N.map4]')==[len(PK[tuple(map(float,A[11]))])]*2,'hoat hinh con sot')
    # đổi tab ngẫu nhiên và các nút
    for i in range(120):
        g.keyboard.press(random.choice(['1','2','3','4','5','PageDown','PageUp','ArrowRight','ArrowLeft']))
        if i%6==0:clean('tab')
    for j in range(7):
        g.click('[data-j="2"]');g.fill('#b-bud',str(j))
        for k in('area','ratio','milp'):g.click(f'#b-rule [data-k={k}]');clean(('chon mai',j,k))
    # ép cấu hình không khả thi (ngoài phạm vi thanh kéo)
    g.click('[data-j="4"]');g.evaluate("()=>{const a=document.getElementById('k-dn');a.max=100;a.value=100;document.getElementById('k-cap').value=5;document.getElementById('k-pub').value=30;a.dispatchEvent(new Event('input'))}")
    chk('chưa tìm được' in g.inner_text('#r-h'),'khong kha thi 4');clean('khong kha thi');g.click('#r-go');chk('Chưa có đề xuất' in g.inner_text('#e-h') and g.is_disabled('#csv') and 'nên được đầu tư' not in g.inner_text('#end'),'khong kha thi 5');clean('kkt5');g.screenshot(path='shot/fx.png');g.click('#e-back');g.click('#r-reset');g.click('#r-go');chk(g.is_enabled('#csv') and g.inner_text('#end').startswith('262 mái'),'sau khong kha thi')
    g.emulate_media(reduced_motion='reduce');g.reload();one((0,30,0,0));print('phep kiem',n,'sai',len(bad),'loi trang / yeu cau mang',er)
