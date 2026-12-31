"use strict";
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const catalog=require('../public-catalog.js');
const dir=process.env.AAA_CONTRACT_ARTIFACT||path.resolve(__dirname,'..');
const base='https://synthetic.invalid/madrid-nightlife/index.html?country=ES';
const assets=['agenda.json','catalog/world-events.json','catalog/dice/venues.json','catalog/dice/artists.json','catalog/artist-links.json','catalog/music-intelligence.json','catalog/impact-schedule.json'];
const real=p=>JSON.parse(fs.readFileSync(path.join(dir,p),'utf8'));
const json=x=>new Response(JSON.stringify(x),{headers:{'Content-Type':'application/json'}});
function fixture(){
 const stored=new Map(),override=new Map();let calls=0;
 const reader=catalog.create({base,clock:()=>Date.parse('2026-12-31T00:57:28Z'),fetcher:async(url,opts)=>{
  ++calls;assert.equal(new URL(url).origin,'https://synthetic.invalid');assert.equal(opts.credentials,'omit');assert.equal(opts.redirect,'error');const p=new URL(url).pathname.replace('/madrid-nightlife/','');
  assert.ok(assets.includes(p));return json(override.has(p)?override.get(p):real(p));
 },cacheStorage:{open:async()=>({put:async(k,v)=>stored.set(k,v.clone()),match:async k=>stored.get(k)?.clone()})}});
 return{reader,override,stored,calls:()=>calls};
}
const cases=[
 ['agenda.json','duplicate event identity',x=>{x.events[1].id=x.events[0].id}],
 ['agenda.json','duplicate venue identity',x=>{x.venues.push(structuredClone(x.venues[0]))}],
 ['agenda.json','duplicate artist identity',x=>{x.artists.push(structuredClone(x.artists[0]))}],
 ['agenda.json','impossible event date',x=>{x.events[0].date='2026-02-30'}],
 ['catalog/world-events.json','nonsense event date',x=>{x.events[0].date='not-a-date'}],
 ['catalog/world-events.json','reversed date range',x=>{x.events[0].endDate='2000-01-01'}],
 ['catalog/world-events.json','dangling venue link',x=>{x.events[0].venueId='synthetically-missing-venue'}],
 ['agenda.json','missing venue link',x=>{delete x.events[0].venue}],
 ['catalog/world-events.json','conflicting venue links',x=>{x.events[0].venue=x.venues.find(v=>v.id!==x.events[0].venueId).id}],
 ['agenda.json','null artist profile',x=>{x.artists[0]=null}],
 ['agenda.json','non-array optional promoters collection',x=>{x.promoters={}}],
 ['catalog/world-events.json','non-iterable credits',x=>{x.events[0].artists={}}],
 ['catalog/world-events.json','invalid explicit artist IDs',x=>{x.events[0].artistIds='artist-test'}],
 ['catalog/world-events.json','invalid observations holder',x=>{x.events[0].impact={observations:{}}}],
 ['catalog/world-events.json','invalid territory subdivisions',x=>{x.territory={subdivisions:{}}}],
 ['catalog/world-events.json','invalid coverage rows',x=>{x.coverageQueue={rows:{},countryRows:[]}}],
 ['catalog/dice/venues.json','short OCR venue row',x=>{x.rows[0]=[1,2,3]}],
 ['catalog/dice/artists.json','short OCR artist row',x=>{x.rows[0]=[1,2,3]}],
 ['catalog/artist-links.json','non-iterable name index',x=>{x.byName[Object.keys(x.byName)[0]]=7}],
 ['catalog/artist-links.json','non-array artist index',x=>{x.byArtist[Object.keys(x.byArtist)[0]]={}}],
 ['catalog/music-intelligence.json','invalid artist IDs of set',x=>{x.sets[0].artistIds={}}],
 ['catalog/impact-schedule.json','null queue row',x=>{x.queue[0]=null}],
 ['catalog/impact-schedule.json','invalid day label',x=>{x.queue[0].day='invented'}]
];
for(const [p,label,corrupt] of cases)test('malformed '+label+' cannot replace last-known-good '+p,async()=>{
 const f=fixture();const good=await f.reader.read(p);assert.equal(good.source,'published');const bad=structuredClone(good.data);corrupt(bad);f.override.set(p,bad);
 const recovered=await f.reader.read(p);assert.equal(recovered.source,'cache');assert.deepEqual(recovered.data,good.data);
 const fresh=fixture();fresh.override.set(p,bad);await assert.rejects(fresh.reader.read(p),/no disponible/);assert.equal(fresh.stored.size,0);
});
test('all seven genuine #188 public files pass contract and do not rewrite nulls or bytes',async()=>{
 const f=fixture();for(const p of assets){const out=await f.reader.read(p);assert.equal(out.source,'published');assert.deepEqual(out.data,real(p))}assert.equal(f.calls(),7);assert.equal(f.stored.size,7);
});
test('mixed malformed graph, agenda and OCR inputs preserve functioning worldwide consumer through cache',async()=>{
 const f=fixture();for(const p of assets.slice(0,5))await f.reader.read(p);
 for(const [p, ,mutate] of cases.filter(([,label])=>['null artist profile','non-iterable credits','short OCR venue row','short OCR artist row','non-iterable name index'].includes(label))){const data=real(p);mutate(data);f.override.set(p,data)}
 const win={AAAPublicCatalog:f.reader},els=new Map(),element=()=>({textContent:'',innerHTML:'',after(){},append(){},setAttribute(){}});
 const get=id=>{if(!els.has(id))els.set(id,element());return els.get(id)};
 vm.runInNewContext(fs.readFileSync(path.join(dir,'worldwide.js'),'utf8'),{window:win,document:{getElementById:get,querySelector:get,createElement:element,head:element()},localStorage:{getItem:()=>null},location:new URL('https://synthetic.invalid/madrid-nightlife/?country=&artists=global'),URL,URLSearchParams,Intl,Date,console,navigator:{},encodeURIComponent});
 const data=await win.AAAWorld.prepare(real('agenda.json'));assert.equal(data.events.length,real('agenda.json').events.length+real('catalog/world-events.json').events.length);assert.equal(win.AAAWorld.context.cached.length,5);assert.equal(win.AAAWorld.context.errors.length,0);assert.match(get('aaascopehint').textContent,/Copias públicas anteriores/);
});
