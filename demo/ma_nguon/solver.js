// Bộ giải nhanh: ưu tiên theo điện/đồng, lấp đủ hạn mức tối thiểu trước, rồi tiêu phần còn lại.
function solve(D,o){
  const n=D.a.length,B=o.B*1000,cost=D.k.map(k=>k*o.capex),t=o.trust??1,cap=(o.cap??1)*B+1e-6;
  const eff=D.g.map((g,i)=>g*(D.s[i]?t:1));
  const key=o.rule==='area'?D.a:eff.map((g,i)=>g/cost[i]);
  const ord=[...Array(n).keys()].sort((x,y)=>key[y]-key[x]||x-y);
  const sel=new Uint8Array(n),wc={};let c=0,cd=0,cp=0;const pick=[];
  const take=i=>{if(sel[i]||c+cost[i]>B+1e-6||(wc[D.w[i]]||0)+cost[i]>cap)return;sel[i]=1;pick.push(i);c+=cost[i];wc[D.w[i]]=(wc[D.w[i]]||0)+cost[i];if(D.s[i]===2)cd+=cost[i];if(D.p[i])cp+=cost[i]};
  const P=(o.pub||0)*B,Q=(o.dn||0)*B;
  if(P)for(const i of ord){if(cp>=P)break;if(D.p[i])take(i)}
  if(Q)for(const i of ord){if(cd>=Q)break;if(D.s[i]===2)take(i)}
  for(const i of ord)take(i);
  return sum(D,pick,o);
}
// g: sản lượng công thức, chưa điều chỉnh. e: sản lượng sau khi tính bớt rủi ro, dùng để xếp hạng.
// ok: kiểm tra lại cả ngân sách, Đà Nẵng, công trình công và trần mỗi phường trên danh sách đã chọn (sai số cho phép 0,001 triệu đồng).
function sum(D,pick,o){
  const t=o.trust??1,B=o.B*1000;let g=0,e=0,c=0,k=0,cd=0,cp=0,wb=0;const wc={};
  for(const i of pick){const x=D.k[i]*o.capex;g+=D.g[i];e+=D.g[i]*(D.s[i]?t:1);c+=x;k+=D.k[i];if(D.s[i]===2)cd+=x;if(D.p[i])cp+=x;if(!D.s[i])wb++;wc[D.w[i]]=(wc[D.w[i]]||0)+x}
  return{pick,g,e,c,k,n:pick.length,wb,dn:cd/B,pub:cp/B,wards:Object.keys(wc).length,maxw:Math.max(0,...Object.values(wc))/B,ok:c<=B+1e-3&&cd>=(o.dn||0)*B-1e-3&&cp>=(o.pub||0)*B-1e-3&&Math.max(0,...Object.values(wc))<=(o.cap??1)*B+1e-3};
}
if(typeof module!=='undefined')module.exports={solve,sum};
