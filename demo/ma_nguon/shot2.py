import asyncio
from playwright.async_api import async_playwright
U='file:///root/demo/Demo_chon_mai_nha.html'
CH='''n=>{const S=document.getElementById('s'+n),o=[],R=[];const w=document.createTreeWalker(S,4);let t;while(t=w.nextNode()){if(!t.data.trim()||t.parentElement.closest('[hidden]')||getComputedStyle(t.parentElement).visibility==='hidden')continue;const g=document.createRange();g.selectNodeContents(t);for(const q of g.getClientRects())R.push([q,t.data.slice(0,28),t.parentElement])}
for(const e of S.querySelectorAll('input[type=range]'))R.push([(q=>new DOMRect(q.x,q.y+8,q.width,q.height-16))(e.getBoundingClientRect()),'#'+e.id,e]);
for(let i=0;i<R.length;i++)for(let j=i+1;j<R.length;j++){if(R[i][2]===R[j][2])continue;const a=R[i][0],b=R[j][0],x=Math.min(a.right,b.right)-Math.max(a.left,b.left),y=Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top);if(x>2&&y>5)o.push(R[i][1]+' × '+R[j][1]+' '+Math.round(y))}
return {de:o.slice(0,6),cuon:S.scrollHeight-S.clientHeight,ngang:S.scrollWidth-S.clientWidth}}'''
async def run(b,w,h,tag):
    c=await b.new_context(viewport=dict(width=w,height=h),offline=True,reduced_motion='reduce');p=await c.new_page();er=[]
    p.on('pageerror',lambda e:er.append(str(e)));await p.goto(U);await p.wait_for_timeout(250);n_=0
    async def ck(n,l):
        nonlocal n_
        n_+=1
        x=await p.evaluate(CH,n)
        if x['de'] or x['cuon']>1 or x['ngang']>1:print(tag,l,x)
        await p.screenshot(path=f'shot/{tag}_{l}.jpg',type='jpeg',quality=82)
    T=p.inner_text
    await ck(1,'1a')
    for i,a in enumerate(['#r0','#d-eq','#r0']):
        await p.click(a);await p.wait_for_timeout(50);await ck(1,'1'+'bcd'[i])
        if tag=='pre':print((await T('#duel')).replace('\n',' '),await T('#d-msg'))
        await p.click('#d-next')
    if tag=='pre':print('sau duel, dang o:',await p.evaluate("document.querySelector('.sc.on').id"))
    for k in('OSM_DAN_0822','OSM_HCM_0540','BLD_333'):
        await p.click(f'[data-k={k}]');await p.wait_for_timeout(30);await ck(3,'L'+k[:5])
        if tag=='pre':print((await T('#p1')).replace('\n',' '))
    await p.click('[data-p="2"]')
    for k in('E1','E2','E4'):
        await p.click(f'[data-k={k}]');await p.wait_for_timeout(30);await ck(3,'C'+k)
        if tag=='pre':print((await T('#c-say')).replace('\n',' '))
    await p.click('[data-p="4"]');await p.wait_for_timeout(30);await ck(3,'G')
    if tag=='pre':print((await T('#p4')).replace('\n',' '))
    await p.click('#g-go')
    for k in('area','ratio','milp'):
        await p.click(f'[data-k={k}]')
        for v in((0,3,4,6) if tag in('pre','hd') else (3,)):
            await p.fill('#b-bud',str(v));await p.wait_for_timeout(30);await ck(2,f'2{k}{v}')
            if tag=='pre':print(await T('#b-h'),'|',await T('#b-why'),'|',(await T('#b-sun')).replace('\n',' '))
    await p.click('[data-j="3"]');await p.click('[data-p="3"]')
    for d in('osm_hcmc','osm_danang'):
        await p.click(f'[data-k={d}]')
        for v in(0,300,640,700,940,1000):
            await p.fill('#m-area',str(v));await p.wait_for_timeout(30);await ck(3,f'3{d[4]}{v}')
            if tag=='pre':print(v,await T('#m-out'),await T('#m-say'))
    await p.click('[data-j="4"]');await ck(4,'4a')
    L=[{},dict(dn=20),dict(dn=40),dict(cap=5),dict(pub=30),dict(trust=1.5),dict(trust=10),dict(dn=30,cap=10,pub=5,trust=7),dict(dn=40,cap=5,pub=30,trust=10)]
    for i,q in enumerate(L):
        await p.click('#r-reset')
        for k,v in q.items():await p.fill('#k-'+k,str(v))
        await p.wait_for_timeout(30);await ck(4,f'4{i}')
        rh=await T('#r-h');await p.click('#r-go');await p.wait_for_timeout(30);await ck(5,f'5{i}')
        if tag=='pre':print(q,'\n  ',rh,'\n  ',await T('#e-h'),'|',await T('#e-sub'),'|',(await T('#end')).replace('\n',' '))
        await p.click('#e-back')
    await p.click('[data-j="5"]');await ck(5,'5')
    await p.evaluate("document.activeElement.blur()");await p.click('[data-j="1"]');await p.evaluate("document.activeElement.blur()");w_=[]
    for key in ['ArrowRight']*7+['ArrowLeft']*7:
        await p.keyboard.press(key);w_.append(await p.evaluate("document.querySelector('.sc.on').id+(document.querySelector('.sc.on').id=='s3'?'.'+document.querySelector('#m-steps [aria-current]').dataset.p:'')"))
    if tag=='pre':print('phim:',w_)
    print(tag,'XONG',n_,'trang thai, loi:',er,'nav:',(await T('nav')).replace('\n',' '));await c.close()
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--no-sandbox'])
        await asyncio.gather(*[run(b,*a) for a in[(1213,687,'pre'),(1920,911,'hd'),(1366,768,'lap'),(1366,650,'low'),(390,844,'ph')]]);await b.close()
asyncio.run(main())
