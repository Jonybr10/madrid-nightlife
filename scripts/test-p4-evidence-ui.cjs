"use strict";
const fs=require("node:fs"),path=require("node:path"),vm=require("node:vm"),assert=require("node:assert/strict");
const html=fs.readFileSync(path.join(__dirname,"..","index.html"),"utf8");
const ctx=vm.createContext({URL,active:e=>!["cancelled","postponed","cancelado","aplazado"].includes(String(e.status||"").trim().toLowerCase()),today:"2026-12-28"});
function slice(a,b){const i=html.indexOf(a),j=html.indexOf(b,i);assert(i>=0&&j>i,[a,b]);vm.runInContext(html.slice(i,j),ctx)}
slice("function computeHype(","function refreshHype(");
slice("function ticketPriceSource(","function ticketCurrency(");
slice("function documentedHistory(","function historicWeekends(");
slice("function aaaEditorialImpact(","function impactEditorial(");
const model={events:[],venues:[],hypeModel:{version:"2.0.1",asOf:"2026-12-23",artistEditorial:[],weights:{art:20,demand:25,social:20,significance:20,trend:15},bands:[{min:0,label:"Bajo"}]}};
const e={id:"test-fixture",date:"2026-12-25",title:"Fixture",artists:[]};
const obs={date:"2026-12-22",source:"https://example.test/fixture",stage:"pre-evento",metric:"sales_ratio",scope:"event_total",value:25,denominator:100};
const score=(observations,extra={})=>ctx.computeHype({...e,...extra,hypeObservations:observations},model);
const history={status:"held",source:"https://ra.co/events/1",checkedAt:"2026-12-26"};
const ended={id:"history-fixture",date:"2026-12-25",endDate:"2026-12-25",status:"anunciado"};
const histories=(source)=>({...ended,history:{...history,source}});
let assertions=0;function check(fn){fn();assertions++}
const bad=["https://localhost/","https://127.0.0.1/","https://192.168.1.1/","https://[::1]/","https://server.local/","https://server.internal/","https://example.localhost/","http://ra.co/events/1","https://user:pw@example.test/a","https://example.test:0/","https://example.test:99999/","https:///example.test/","https://example.test/a b","https://example..test/","https://-example.test/","https://%65xample.test/","verified","javascript:alert(1)"];
for(const source of bad){
 check(()=>assert.equal(ctx.ticketPriceSource(source),null));
 check(()=>assert.equal(score([{...obs,source}]).measuredCoverage,0));
 check(()=>assert.equal(ctx.documentedHistory(histories(source)),false));
 check(()=>assert.match(ctx.pastLabel(histories(source)),/sin contrastar/));
 check(()=>assert.equal(ctx.aaaEditorialImpact({...ended,impact:{observations:[{metric:"ticket_status",value:"sold_out_reported",source}]}},null,"2026-12-28").score,null));
}
for(const source of ["https://ra.co/events/1","https://example.test:8443/path","https://www.feverup.com/m/123"]){
 check(()=>assert.ok(ctx.ticketPriceSource(source)));
 check(()=>assert.equal(score([{...obs,source}]).measuredCoverage,25));
 check(()=>assert.equal(ctx.pastLabel(histories(source)),"Celebración documentada · publicación sin fecha"));
 check(()=>assert.equal(ctx.aaaEditorialImpact({...ended,impact:{observations:[{metric:"ticket_status",value:"sold_out_reported",source}]}},null,"2026-12-28").score,95));
}
for(const patch of [{date:"2026-12-2"},{date:"2026-11-31"},{date:"2026-12-24"},{stage:"post-evento"},{denominator:0},{value:101},{scope:"tier"},{value:"25"}])
 check(()=>assert.equal(score([{...obs,...patch}]).measuredCoverage,0));
for(const checkedAt of ["2026-12-25","2026-12-29","2026-11-31",null]){
 check(()=>assert.equal(ctx.documentedHistory({...ended,history:{...history,checkedAt}}),false));
 check(()=>assert.match(ctx.pastLabel({...ended,history:{...history,checkedAt}}),/sin contrastar/));
}
for(const [publishedAt,expected] of [["2026-12-24",false],["2026-12-25",false],["2026-12-27",false],["2026-11-31",false],["",false],[null,true],["2026-12-26",true]]){
 const candidate={...ended,history:{...history,publishedAt}};
 check(()=>assert.equal(ctx.documentedHistory(candidate),expected));
 check(()=>assert.match(ctx.pastLabel(candidate),expected?/Celebración documentada/:/sin contrastar/));
}
check(()=>assert.match(ctx.pastLabel({...ended,history}),/publicación sin fecha/));
check(()=>assert.equal(ctx.documentedHistory({...ended,status:"cancelado",history}),false));
check(()=>assert.equal(ctx.pastLabel({...ended,status:"cancelado",history}),"cancelado"));
check(()=>assert.equal(score({}).measuredCoverage,0));
check(()=>assert.equal(score([],{signal:"reported"}).measuredCoverage,0));
check(()=>assert.equal(score([{...obs,date:"2026-12-21",value:15},obs]).components.trend.measured,true));
check(()=>assert.equal(score([{...obs,date:"2026-12-21",source:"https://127.0.0.1/",value:15},obs]).components.trend.measured,false));
for(const status of [" CANCELLED ","postponed","Cancelado"," APLAZADO "]){
 check(()=>assert.equal(score([],{status}).state,"inactive"));
 check(()=>assert.equal(ctx.aaaEditorialImpact({...ended,status},null,"2026-12-28").state,"No aplicable"));
}
check(()=>assert.equal(ctx.aaaEditorialImpact({...ended,impact:{observations:{}}},null,"2026-12-28").score,null));
check(()=>assert.match(html,/selected\.filter\(e=>active\(e\)&&documentedHistory\(e\)\)\.length/));
const command=fs.readFileSync(path.join(__dirname,"..","command-center.html"),"utf8");
check(()=>assert.match(command,/revisión operativa actual es local/));
check(()=>assert.match(command,/No realiza consultas a Google Drive ni acredita en tiempo real/));
check(()=>assert.match(command,/Aviso de la conexión de Drive anterior/));
console.log("PASS "+assertions+" frontend evidence/false-positive/history/local-mode assertions. Synthetic tests only, not event measurements.");
