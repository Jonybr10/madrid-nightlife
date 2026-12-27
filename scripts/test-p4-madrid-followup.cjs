const assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm"),path=require("node:path");
const root=path.join(__dirname,".."), d=JSON.parse(fs.readFileSync(path.join(root,"agenda.json"))), html=fs.readFileSync(path.join(root,"index.html"),"utf8");
const get=id=>d.events.find(x=>x.id===id);
const a=get("scan-20261127-49"), b=get("scan-20261127-53"), ck=get("scan-20261127-50"), sol=get("scan-20261127-58"), rez=get("ev-72"), cap=get("ev-76"), space=get("ev-75"), sigh=get("ev-74"), specka=get("scan-20261127-48");
assert.equal(d.events.length,381);assert.equal(new Set(d.events.map(x=>x.id)).size,381);
for(const [e,close,artist] of [[a,"06:00","TOCCORORO"],[b,"08:00","Manu Strasse"]]){
 assert.equal(e.venue,"coco");assert.equal(e.promoter,"Mondo Disko");assert.equal(e.time,"23:59");assert.equal(e.endTime,close);assert(e.artists.includes(artist));assert.equal(e.price,25);assert.deepEqual(e.advertisedTicketPrices.map(v=>v.price),[25,34]);assert.equal(e.ticket,e.priceSource);assert.equal(e.hypeDetails.measuredCoverage,0);
}
assert.equal(d.venues.find(x=>x.id==="coco").address,"Alcalá, 20");
assert.deepEqual(ck.artists,["Beamonte","Vighal","Killo","Zagal","Manzano","Trickz","Tonno","Vinegar Kid"]);assert.equal(ck.price,16);assert.equal(ck.advertisedTicketPrices,undefined);assert.equal(ck.endTime,"06:00");assert.equal(sol.artists[0],"SOLTO");assert.match(sol.priceType,/sin verificar/);
assert.equal(rez.price,60);assert(rez.priceHistory.some(v=>v.price===50));assert.match(rez.scheduleEvidenceNote,/00:30/);assert.match(cap.scheduleEvidenceNote,/20:00/);assert.deepEqual(cap.promoters,["Start","Fitz Madrid"]);assert.equal(space.promoter,"2M Group");assert(space.promoters.includes("Space of Sound"));assert.equal(space.artists,undefined);
assert.equal(sigh.date,"2027-01-01");assert.equal(sigh.time,"01:00");assert.equal(sigh.nightDate,"2026-12-31");assert.equal(sigh.endTime,undefined);
let ctx=vm.createContext({URL,esc:String,validNum:n=>typeof n==="number"&&Number.isFinite(n),shift:(x,n)=>new Date(Date.parse(x)+n*86400000).toISOString().slice(0,10),fmt:x=>x});
vm.runInContext(html.slice(html.indexOf("function eventNightDate("),html.indexOf("function pastLabel(")),ctx);
vm.runInContext(html.slice(html.indexOf("function ticketPriceSource("),html.indexOf("function renderEventCards(")),ctx);
assert(ctx.overlaps(sigh,"2026-12-31","2026-12-31"));assert(ctx.overlaps(sigh,"2027-01-01","2027-01-01"));assert.equal(ctx.channelTicketObservation(specka).label,"RA Tickets: agotado según ficha");assert.match(ctx.channelTicketObservation(specka).source,/^https:\/\/ra.co\/events\/2572177$/);
assert.equal(ctx.ticketPriceSummary(a).label,"Precio anunciado");assert.equal(ctx.ticketPriceSummary(b).label,"Precio anunciado");assert.equal(ctx.ticketPriceSummary(ck).label,"Precio registrado");
for(const e of [a,b,ck,sol,rez,cap,space,sigh,specka]){assert.equal(e.hypeDetails.measuredCoverage,0);assert.equal(e.impact.score,null);assert.equal(e.sold,null);assert.equal(e.attendance,null);}
let i=html.indexOf("window.AGENDA=")+"window.AGENDA=".length;assert.deepEqual(JSON.parse(html.slice(i,html.indexOf(";</script>",i))),d);
console.log("PASS Madrid follow-up: venues, schedule, credits, truthful price provenance, RA channel, night alias, no invented measurements, fallback");
