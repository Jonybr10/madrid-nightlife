const {readFileSync}=require("node:fs");
const assert=require("node:assert/strict");
const vm=require("node:vm");
const path=require("node:path");
const root=path.join(__dirname,"..");
const html=readFileSync(path.join(root,"index.html"),"utf8");
const catalogue=JSON.parse(readFileSync(path.join(root,"catalog/world-events.json"),"utf8"));
const fixtures=["ra-2560022","ra-2589582","ra-2594757"].map(id=>catalogue.events.find(e=>e.id===id));
assert.ok(fixtures.every(Boolean));
const [fuse,hex,ja]=fixtures;
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const url=s=>{try{let u=new URL(s);return u.protocol==="https:"?esc(u.href):""}catch{return""}};
const eventsNode={classList:{toggle(){}},innerHTML:""};
// The production card and detail both prefer the scoped event with this exact ID.
const scopedData={events:fixtures};
let dialog="";
const ctx=vm.createContext({
 URL,esc,url,validNum:n=>typeof n==="number"&&Number.isFinite(n),active:e=>!["cancelado","aplazado"].includes(e.status),
 today:"2026-12-23",entityType:"events",compactMode:false,view:"explore",saved:new Set(),data:scopedData,
 resultEvents:()=>fixtures,globalVenue:()=>({name:"Venue",city:"Brussels"}),$:(id)=>id==="events"?eventsNode:null,
 impactScore:()=>({score:null}),hypeOK:()=>true,artCover:()=>"",ico:()=>"",signatureSeal:()=>"",fmt:s=>s,
 musicText:()=>"Electrónica",eventSignals:e=>'<span data-qa-hype="'+esc(e.hype??"N/D")+'" data-qa-coverage="'+esc(e.hypeCoverage??"N/D")+'"></span>',"pastLabel":()=>"Pasado",status:()=>"Anunciado",
 eventById:id=>scopedData.events.find(e=>e.id===id)||fixtures.find(e=>e.id===id),num:n=>typeof n==="number"?String(n):"N/D",
 aaaDetailIcon:()=>"",aaaDetailMusic:()=>"",aaaDetailFact:()=>"",aaaDetailMetric:(label,value)=>'<div>'+esc(label)+': '+esc(value)+'</div>',
 aaaDetailSection:(id,title,sub,content)=>'<section>'+content+'</section>',
 eventArtistButtons:()=>"",musicDetail:()=>"",hypeBreakdown:()=>"",impactDetails:()=>"",
 loadImpactReviewPanel:()=>{},allSource:()=>[],sourceHost:()=>"",money:()=>"",entityById:()=>null,
 showDialog:s=>dialog=s
});
function runSlice(a,b){vm.runInContext(html.slice(html.indexOf(a),html.indexOf(b)),ctx)}
runSlice("function documentedObservations(","function dots(");
runSlice("function eventNightDate(","function pastLabel(");
runSlice("function ticketPriceSource(","function entityCard(");
vm.runInContext(html.match(/^function aaaDetailSource.*$/m)[0],ctx);
runSlice("function openEvent(","function methodology(");
let cases=0;function check(fn){fn();cases++}
check(()=>{assert.equal(ctx.ticketPriceSummary(fuse).label,"Precio anunciado");assert.match(ctx.ticketPriceSummary(fuse).card,/Anunciado:.*25/)});
check(()=>{assert.equal(ctx.ticketPriceSummary(ja).label,"Precio anunciado");assert.match(ctx.ticketPriceSummary(ja).card,/15/)});
check(()=>assert.equal(ctx.ticketPriceSummary(hex).card,"Precio N/D"));
check(()=>{assert.equal(ctx.channelTicketObservation(fuse).label,"RA Tickets: agotado según ficha");assert.equal(ctx.channelTicketObservation(hex).date,"30/12/2026");assert.equal(ctx.channelTicketObservation(ja),null)});
check(()=>{assert.equal(ctx.demand(fuse),null);assert.equal(ctx.demand(hex),null)});
check(()=>{const s=ctx.ticketListingDetails(fuse);assert.match(s,/Preventa.*25/s);assert.match(s,/Puerta.*30/s);assert.match(s,/no comparable/);assert.match(s,/comisiones y precio final no comprobados/);assert.match(s,/https:\/\/www.fuse.be\/events/);assert.match(s,/no confirma disponibilidad actual/i);assert.match(s,/reventa anunciada/)});
check(()=>{const s=ctx.ticketListingDetails(ja);assert.match(s,/Preventa.*15/s);assert.match(s,/Puerta.*20/s);assert.doesNotMatch(s,/agotado/)});
check(()=>{const s=ctx.ticketListingDetails(hex);assert.doesNotMatch(s,/Precios anunciados/);assert.match(s,/RA Tickets: agotado según ficha/)});
check(()=>assert.equal(ctx.ticketPriceSummary({price:null,country:"BE"}).card,"Precio N/D"));
check(()=>assert.match(ctx.ticketPriceSummary({price:0,country:"BE",currency:"EUR"}).card,/Registrado:.*0/));
check(()=>assert.equal(ctx.ticketPriceSummary({price:-5,country:"BE",currency:"EUR"}).card,"Precio N/D"));
check(()=>assert.match(ctx.ticketPriceSummary({price:12,country:"BE"}).card,/moneda N\/D/));
check(()=>assert.equal(ctx.advertisedPrices({advertisedTicketPrices:[{channel:"<img src=x onerror=alert(1)>",price:15,currency:"EUR",source:"https://example.test/"}]}).length,0));
check(()=>assert.equal(ctx.advertisedPrices({advertisedTicketPrices:[{channel:"door",price:15,currency:"EUR",source:"javascript:alert(1)"}]}).length,0));
check(()=>assert.equal(ctx.ticketPriceSource("https://user:pass@example.test/"),null));
check(()=>assert.equal(ctx.advertisedPrices({advertisedTicketPrices:[{channel:"door",price:-1,currency:"EUR",source:"https://example.test/"}]}).length,0));
for(const patch of [{channel:"<script>alert(1)</script>"},{source:"https://ra.co.evil.example/events/2560022"},{source:"https://ra.co/events/1"},{source:"javascript:alert(1)"},{checkedAt:"2026-02-31T10:00:00Z"},{checkedAt:"nonsense"},{value:"sold_out"}, {metric:"sales_ratio"}])check(()=>assert.equal(ctx.channelTicketObservation({...fuse,ticketAvailability:{...fuse.ticketAvailability,...patch}}),null));
check(()=>{const attack={...fuse,price:25,advertisedTicketPrices:[{channel:"door",price:25,currency:"EUR",source:"https://example.test/\"?x=<img>"}],priceSource:"javascript:alert(1)"};const html=ctx.ticketListingDetails(attack);assert.doesNotMatch(html,/<img|href="javascript:|href="[^"]*"[^ >]/);assert.equal(ctx.ticketPriceSummary(attack).label,"Precio registrado")});
check(()=>{ctx.renderEventCards();assert.equal((eventsNode.innerHTML.match(/RA Tickets: agotado según ficha/g)||[]).length,2);assert.match(eventsNode.innerHTML,/Anunciado:.*25/s);assert.match(eventsNode.innerHTML,/Precio N\/D/);assert.doesNotMatch(eventsNode.innerHTML,/evento agotado/i)});
check(()=>{ctx.openEvent(fuse.id);assert.match(dialog,/Precio anunciado/);assert.match(dialog,/RA Tickets: agotado según ficha/);assert.match(dialog,/Demanda publicada: N\/D/);assert.match(dialog,/Entradas · enlace N\/D/);assert.doesNotMatch(dialog,/evento agotado/i)});
check(()=>{ctx.openEvent(hex.id);assert.match(dialog,/Precio registrado: N\/D/);assert.match(dialog,/RA Tickets: agotado según ficha/);assert.match(dialog,/Demanda publicada: N\/D/);assert.doesNotMatch(dialog,/Precios anunciados/)});
check(()=>{ctx.openEvent(ja.id);assert.match(dialog,/Precio anunciado/);assert.doesNotMatch(dialog,/RA Tickets: agotado/);assert.match(dialog,/Demanda publicada: N\/D/)});
check(()=>{
 // A same-ID scoped presentation score wins, but an unrelated same-name record must never replace a global result.
 const original=scopedData.events;try{
  const scoped={...fuse,hype:73,hypeCoverage:45},unrelated={...hex,id:'fixture-unrelated-same-title',hype:99,hypeCoverage:99};scopedData.events=[scoped,unrelated];
  ctx.renderEventCards();const card=id=>eventsNode.innerHTML.split('<article ').find(x=>x.includes('data-event="'+id+'"'))||'';
  assert.match(card(fuse.id),/data-qa-hype="73" data-qa-coverage="45"/);ctx.openEvent(fuse.id);assert.match(dialog,/HYPE editorial: 73\/100/);
  assert.ok(card(hex.id).includes('data-qa-hype="'+esc(hex.hype??'N/D')+'" data-qa-coverage="'+esc(hex.hypeCoverage??'N/D')+'"'));assert.doesNotMatch(card(hex.id),/data-qa-hype="99"/);ctx.openEvent(hex.id);assert.ok(dialog.includes('HYPE editorial: '+(typeof hex.hype==='number'?hex.hype+'/100':'N/D')));assert.doesNotMatch(dialog,/HYPE editorial: 99\/100/);
 }finally{scopedData.events=original}
});
check(()=>assert.match(html,/\.tagline\{display:flex;[^}]*flex-wrap:wrap/));
console.log("PASS "+cases+" ticket provenance assertions incl actual three records, card/detail render, unknown vs zero, unsafe source and channel");
