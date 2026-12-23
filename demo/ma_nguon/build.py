import base64,json
F=''
R={'vietnamese':'U+0102-0103,U+0110-0111,U+0128-0129,U+0168-0169,U+01A0-01A1,U+01AF-01B0,U+0300-0301,U+0303-0304,U+0308-0309,U+0323,U+0329,U+1EA0-1EF9,U+20AB','latin':'U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD'}
for w in(400,600,800):
    for s,u in R.items():
        b=base64.b64encode(open(f'f/package/files/be-vietnam-pro-{s}-{w}-normal.woff2','rb').read()).decode()
        F+=f'@font-face{{font-family:"Be Vietnam Pro";font-weight:{w};src:url(data:font/woff2;base64,{b}) format("woff2");unicode-range:{u}}}\n'
h=open('tpl.html').read().replace('/*FONT*/',F).replace('/*SOLVER*/',open('solver.js').read()).replace('/*DATA*/',open('data.json').read().replace('</','<\\/'))
open('FINAL_Demo_Solar_Rooftop_Optimization.html','w').write(h);print(len(h)//1024,'KB')
