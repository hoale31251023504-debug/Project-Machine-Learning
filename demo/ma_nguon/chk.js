const {solve}=require('./solver.js'),D=require('./data.json'),[S,r]=require('./chk.json');
S.forEach((o,i)=>{const t=process.hrtime.bigint(),x=solve(D,{capex:12.5,...o});console.log(JSON.stringify(o),x.n,x.ok,'wb',x.wb,'wards',x.wards,(x.g/1e6).toFixed(3),'gap%',r[i]?(100*(1-x.e/r[i][1])).toFixed(4):null,'milp',JSON.stringify(r[i]),Number(process.hrtime.bigint()-t)/1e6|0,'ms')})
for(const t of [1,.998,.995,.99,.985,.98,.97,.96,.95,.94,.9,.8]){const x=solve(D,{B:500,capex:12.5,trust:t});console.log(t,x.n,x.wb)}
