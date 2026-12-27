const {readFileSync}=require("node:fs");
const assert=require("node:assert/strict");
const vm=require("node:vm");
const html=readFileSync(require("node:path").join(__dirname,"..","index.html"),"utf8");
const ctx=vm.createContext({shift:(date,days)=>new Date(Date.parse(date)+days*86400000).toISOString().slice(0,10)});
vm.runInContext(html.slice(html.indexOf("function archiveDateFields("),html.indexOf("function syncArchiveFields(")),ctx);
vm.runInContext(html.slice(html.indexOf("function emptyEventCopy("),html.indexOf("function renderEventCards(")),ctx);
const base={day:"",weekend:"",scope:"month",pastFrom:"",pastTo:"",monthStart:"2026-12-01",monthEnd:"2026-12-31",latest:"2026-12-22",earliest:"2022-04-08"};
const fields=delta=>Array.from(ctx.archiveDateFields({...base,...delta}));
const cases=[
 [{},["2026-12-01","2026-12-22"]],
 [{monthStart:"2026-11-01",monthEnd:"2026-11-30"},["2026-11-01","2026-11-30"]],
 [{scope:"range",pastFrom:"2026-12-10",pastTo:"2026-12-12"},["2026-12-10","2026-12-12"]],
 [{scope:"all"},["2022-04-08","2026-12-22"]],
 [{scope:"all",earliest:undefined},["","2026-12-22"]],
 [{day:"2026-12-10"},["2026-12-10","2026-12-10"]],
 [{weekend:"2026-12-18"},["2026-12-18","2026-12-20"]],
 [{weekend:"2026-12-25",latest:"2026-12-25"},["2026-12-25","2026-12-25"]]
];
for(const [delta,wanted] of cases)assert.deepEqual(fields(delta),wanted);
assert.match(ctx.emptyEventCopy("saved"),/No hay eventos guardados/);
assert.match(ctx.emptyEventCopy("foryou"),/personalizar Para ti/);
assert.match(ctx.emptyEventCopy("explore"),/Ajusta la fecha o los filtros/);
assert.doesNotMatch(ctx.emptyEventCopy("explore"),/Para ti/);
console.log("PASS 12 assertions: archive date scope 8, empty copy context 4");
