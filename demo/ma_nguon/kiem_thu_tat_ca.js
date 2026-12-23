// Chạy bộ giải nhanh của demo trên mọi vị trí của bốn thanh kéo (9 x 6 x 7 x 21 = 7.938), ghi danh sách chọn ra file để kiểm tra độc lập.
const {solve}=require('./solver.js'),D=require('./data.json'),fs=require('fs'),o=[];
for(let dn=0;dn<=40;dn+=5)for(let cap=5;cap<=30;cap+=5)for(let pub=0;pub<=30;pub+=5)for(let t=0;t<=20;t++){const r=solve(D,{B:500,capex:12.5,dn:dn/100,cap:cap>=30?1:cap/100,pub:pub/100,trust:1-t/200});o.push([dn,cap,pub,t/2,r.ok,r.pick])}
fs.writeFileSync('kiem_thu_picks.json',JSON.stringify({id:D.id,o}));console.log(o.length)
