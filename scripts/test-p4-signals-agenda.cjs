const {readFileSync}=require("node:fs");
const assert=require("node:assert/strict");
const vm=require("node:vm");
const html=readFileSync(require("node:path").join(__dirname,"..","index.html"),"utf8");
const ctx=vm.createContext({
 ticketPriceSource:s=>{try{return new URL(s).protocol==="https:"?s:null}catch{return null}},
 URL,
 active:e=>!["cancelado","aplazado"].includes(e.status),
 url:s=>{try{return new URL(s).protocol==="https:"?s:""}catch{return""}},
 validNum:n=>typeof n==="number"&&Number.isFinite(n),
 today:"2026-12-23",
 view:"saved",
 saved:new Set(["future","past","global","unknown"]),
 catalog:()=>({events:[{id:"past",date:"2022-10-14"},{id:"future",date:"2027-01-01"},{id:"global",date:"2026-12-24",country:"GB"},{id:"not-saved",date:"2026-12-25"}]}),
 filter:()=>true,
 globalSearch:()=>false
});
vm.runInContext(html.slice(html.indexOf("function documentedObservations("),html.indexOf("function dots(")),ctx);
vm.runInContext(html.slice(html.indexOf("function resultEvents("),html.indexOf("function relatedEvents(")),ctx);
const e={status:"anunciado",signal:"reported"},obs=(value,source)=>({metric:"ticket_status",value,source}),withObs=(...observations)=>({...e,impact:{observations}});
assert.equal(ctx.demand(e),null);
assert.equal(ctx.legacyDemandReport(e),"Indicio de inventario · sin contraste");
assert.equal(ctx.demand(withObs(obs("sold_out_reported",""))),null);
assert.equal(ctx.demand(withObs(obs("near_sellout_reported","http://example.test/"))),null);
assert.equal(ctx.demand(withObs(obs("sold_out_reported","https://example.test/"))),"Agotado publicado");
assert.equal(ctx.demand(withObs(obs("near_sellout_reported","https://example.test/"))),"Próximo al lleno publicado");
assert.equal(ctx.legacyDemandReport(withObs(obs("sold_out_reported","https://example.test/"))),null);
assert.equal(ctx.demand({...withObs(obs("sold_out_reported","https://example.test/")),status:"cancelado"}),null);
assert.equal(ctx.documentedObservations(withObs(null,obs("sold_out_reported",""),obs("sold_out_reported","https://example.test/"))).length,1);
assert.equal(ctx.impactComponentDisplay({score:100,basis:"proxy_sold_out",source:"https://example.test/"}),"100/100 (proxy cualitativo, no medición de ventas)");
assert.equal(ctx.impactComponentDisplay({score:0,basis:"measured_ratio",source:"https://example.test/"}),"N/D");
assert.equal(ctx.impactComponentDisplay({score:100,basis:"proxy_sold_out"}),"N/D");
assert.equal(ctx.impactComponentDisplay({score:101,source:"https://example.test/"}),"N/D");
assert.deepEqual(Array.from(ctx.resultEvents(),x=>x.id),["global","future","past"]);
ctx.filter=x=>x.id!=="global";assert.deepEqual(Array.from(ctx.resultEvents(),x=>x.id),["future","past"]);
ctx.saved.clear();assert.deepEqual(Array.from(ctx.resultEvents()),[]);
console.log("PASS 16 local fixture assertions: demand, unknown vs zero, proxy labels, global/historical saved agenda");
