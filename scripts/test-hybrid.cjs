"use strict";
const {test}=require("node:test");
const assert=require("node:assert/strict");
const catalog=require("../public-catalog.js");
const transport=require("../private-transport.js");
const {lockFixture,storageFixture}=require("./private-transport-lock-fixture.cjs");
const privateCreate=(url,options)=>transport.create(url,{storage:storageFixture(),lockManager:lockFixture(),...options});
const base="https://jonybr10.github.io/madrid-nightlife/index.html?country=ES";
const endpoint="https://eqmxqgctdfzrbvsqenuo.supabase.co";
const path="agenda.json";
const data={events:[{id:"fixture",date:"2026-12-19",venue:"v"}],venues:[{id:"v"}],artists:[]};
const json=x=>new Response(JSON.stringify(x),{headers:{"Content-Type":"application/json"}});
function fixture(){
  const records=new Map();let now=Date.parse("2026-12-19T12:00:00Z"),calls=0,mode="ok";
  const storage={open:async()=>({put:async(k,v)=>records.set(k,v.clone()),match:async k=>records.get(k)?.clone()})};
  const source=catalog.create({base,cacheStorage:storage,clock:()=>now,timeout:25,fetcher:async(url,init)=>{
    ++calls;assert.equal(url,new URL(path,base).href);assert.equal(init.credentials,"omit");assert.equal(init.redirect,"error");
    if(mode==="fail")throw Error("offline");
    if(mode==="timeout")return new Promise(()=>{});
    if(mode==="invalid")return json({private:true});
    return json(data);
  }});
  return {source,records,mode:x=>mode=x,advance:x=>now+=x,calls:()=>calls};
}
test("public catalog publishes current data, deduplicates concurrent requests, and uses last validated copy on outage",async()=>{
  const f=fixture(),[a,b]=await Promise.all([f.source.read(path),f.source.read(path)]);
  assert.equal(f.calls(),1);assert.deepEqual(a,b);assert.equal(a.source,"published");
  f.mode("fail");f.advance(60000);
  const c=await f.source.read(path);
  assert.equal(c.source,"cache");assert.deepEqual(c.data,data);assert.equal(c.retrievedAt,a.retrievedAt);
  assert.match(catalog.cacheNote(c),/Copia pública guardada/);
});
test("invalid response cannot overwrite a good public cache",async()=>{
  const f=fixture();await f.source.read(path);f.mode("invalid");
  assert.deepEqual((await f.source.read(path)).data,data);assert.equal(f.records.size,1);
});
test("expired public snapshot is refused; cache misses do not invent data",async()=>{
  const f=fixture();f.mode("fail");await assert.rejects(f.source.read(path),/no disponible/);
  f.mode("ok");await f.source.read(path);f.advance(catalog.maxAge+1);f.mode("fail");
  await assert.rejects(f.source.read(path),/no disponible/);
});
test("public allowlist rejects private endpoints, traversal, query strings, and foreign origins",async()=>{
  const f=fixture();
  for(const p of ["account.html","command-center.json","/auth/v1/user","../agenda.json","agenda.json?token=secret","https://other.invalid/agenda.json","__proto__"])await assert.rejects(f.source.read(p),/no autorizada/);
  assert.equal(f.calls(),0);assert.equal(f.records.size,0);
});
test("slow public request falls back without indefinite waiting",async()=>{
  const f=fixture();await f.source.read(path);f.mode("timeout");assert.equal((await f.source.read(path)).source,"cache");
});
test("unavailable cache storage does not prevent reading published files",async()=>{
  const a=catalog.create({base,cacheStorage:{open:async()=>{throw Error("storage disabled")}},fetcher:async()=>json(data)});
  assert.equal((await a.read(path)).source,"published");
});
test("private transport rejects other origins, preserves credentials, disallows HTTP cache and redirects",async()=>{
  let calls=0;
  const t=privateCreate(endpoint,{fetcher:async(u,opts)=>{calls++;assert.equal(opts.headers.Authorization,"Bearer synthetic");assert.equal(opts.cache,"no-store");assert.equal(opts.redirect,"error");return json({ok:true})}});
  await assert.rejects(t.request("https://other.invalid/rest/v1/profiles"),/no autorizado/);
  const r=await t.request(endpoint+"/rest/v1/profiles",{headers:{Authorization:"Bearer synthetic"}});assert.equal(r.status,200);assert.equal(calls,1);
});
test("private 429 observes Retry-After, blocks repeated calls, never replays requests",async()=>{
  let now=0,calls=0;
  const t=privateCreate(endpoint,{clock:()=>now,fetcher:async()=>{calls++;return new Response("",{status:429,headers:{"Retry-After":"7200"}})}});
  await t.request(endpoint+"/auth/v1/token",{method:"POST"});
  assert.equal(t.isBlocked(),true);now=3600001;await assert.rejects(t.request(endpoint+"/auth/v1/token"));
  assert.equal(calls,1);now=7200001;assert.equal(t.isBlocked(),false);
});
test("private outage and failed mutation do not produce a success, do not replay, and never write public storage",async()=>{
  let calls=0,now=0;
  const t=privateCreate(endpoint,{clock:()=>now,fetcher:async()=>{calls++;throw Error("offline")}});
  await assert.rejects(t.request(endpoint+"/rest/v1/profiles",{method:"PATCH"}),/offline/);
  await assert.rejects(t.request(endpoint+"/rest/v1/profiles",{method:"PATCH"}),/temporalmente/);
  assert.equal(calls,1);now=60001;assert.equal(t.isBlocked(),false);
});
test("authorization errors stay authorization errors, not an anonymous public session",async()=>{
  const t=privateCreate(endpoint,{fetcher:async()=>new Response("",{status:403})});
  assert.equal((await t.request(endpoint+"/rest/v1/profiles")).status,403);assert.equal(t.isBlocked(),false);
});
test("real Madrid and worldwide catalogs remain usable when all backend traffic fails",async()=>{
  const fs=require("node:fs"),vm=require("node:vm"),p=require("node:path");
  const dir=p.resolve(__dirname,".."),source=fs.readFileSync(p.join(dir,"worldwide.js"),"utf8");
  const madrid=JSON.parse(fs.readFileSync(p.join(dir,"agenda.json"),"utf8"));
  const world=JSON.parse(fs.readFileSync(p.join(dir,"catalog/world-events.json"),"utf8"));
  let offline=false,networkCalls=0;
  const records=new Map(),storage={open:async()=>({put:async(k,v)=>records.set(k,v.clone()),match:async k=>records.get(k)?.clone()})};
  const publicReader=catalog.create({base,cacheStorage:storage,fetcher:async(url,opts)=>{
    networkCalls++;assert.equal(new URL(url).origin,"https://jonybr10.github.io");assert.equal(opts.credentials,"omit");
    if(offline)throw Error("network blocked");
    const rel=new URL(url).pathname.replace("/madrid-nightlife/","");
    if(rel==="catalog/artist-links.json")return json({artists:[],events:[],byArtist:{}});
    return new Response(fs.readFileSync(p.join(dir,rel),"utf8"));
  }});
  function newPage(reader){
    const els=new Map(),element=()=>({textContent:"",innerHTML:"",after(){},append(){},setAttribute(){}});
    const get=id=>{if(!els.has(id))els.set(id,element());return els.get(id)};
    const win={AAAPublicCatalog:reader};
    const loc=new URL("https://jonybr10.github.io/madrid-nightlife/?country=&artists=global");
    vm.runInNewContext(source,{window:win,document:{getElementById:get,querySelector:get,createElement:element,head:element()},localStorage:{getItem:()=>null},location:loc,URL,URLSearchParams,Intl,Date,console,navigator:{},encodeURIComponent});
    return {world:win.AAAWorld,get};
  }
  const first=newPage(publicReader);
  const initial=await first.world.prepare(structuredClone(madrid));
  assert.equal(first.world.catalogue().events.length,madrid.events.length+world.events.length);
  assert.equal(first.world.context.errors.length,0);assert.equal(initial.events.length,madrid.events.length+world.events.length);
  offline=true;
  const second=newPage(publicReader);await second.world.prepare(structuredClone(madrid));
  assert.equal(second.world.catalogue().events.length,initial.events.length);
  assert.equal(second.world.context.cached.length,5);assert.match(second.get("aaascopehint").textContent,/Copias públicas anteriores/);
  records.clear();
  const third=newPage(publicReader);await third.world.prepare(structuredClone(madrid));
  assert.equal(third.world.catalogue().events.length,madrid.events.length);
  assert.equal(third.world.context.errors.length,5);assert.match(third.get("aaascopehint").textContent,/Fuentes no disponibles/);
  assert.equal(networkCalls,15);
});
test("private cooldown survives reload in the same tab using only a deadline, not private data",async()=>{
  const values=new Map(),storage={getItem:k=>values.get(k),setItem:(k,v)=>values.set(k,v)};
  const opts={storage,clock:()=>1000,fetcher:async()=>new Response("",{status:429})};
  await privateCreate(endpoint,opts).request(endpoint+"/auth/v1/token");
  const next=privateCreate(endpoint,{...opts,fetcher:()=>assert.fail("no request during cooldown")});
  assert.equal(next.isBlocked(),true);await assert.rejects(next.request(endpoint+"/auth/v1/token"));
  assert.deepEqual([...values.values()],["3601000"]);
});
