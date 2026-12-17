"use strict";
const assert=require("node:assert/strict");
const {test}=require("node:test");
const fs=require("node:fs");
const app=require("../command-center.js");
const active={enabled:true,privateHostingVerified:true,url:"https://eqmxqgctdfzrbvsqenuo.supabase.co",publishableKey:"sb_publishable_test_only"};
const date="2026-12-11T18:00:00Z";
const data={schemaVersion:1,asOf:date,engines:[
  {title:"<img src=x onerror=alert(1)>",status:"tested",verified:true,completed:3,total:4,etaAt:date,url:"https://github.com/Jonybr10/madrid-nightlife"},
  {title:"Unknown",completed:5,total:5,etaAt:date,url:"javascript:alert(1)"}
],finance:{currency:"EUR",authorizedBudget:0,billed:0,verifiedAt:date}};
function fixture(hostname="jonybr10.github.io",cfg=active){
  class Element{
    constructor(tag){this.tag=tag;this.children=[];this.hidden=true;this.textContent="";this.listeners={};this.attrs={};}
    append(...children){this.children.push(...children);}
    replaceChildren(){this.children=[];}
    setAttribute(k,v){this.attrs[k]=v;}
    addEventListener(k,v){this.listeners[k]=v;}
  }
  const doc=new Element("document"),items=new Map(),win=new Element("window"),timers=new Map();
  doc.hidden=false;
  doc.getElementById=k=>{if(!items.has(k))items.set(k,new Element(k));return items.get(k);};
  doc.createElement=t=>new Element(t);
  win.location={hostname,origin:"https://"+hostname,pathname:"/madrid-nightlife/command-center.html"};
  win.AAA_COMMAND_CENTER_CONFIG=cfg;
  let ids=0;
  win.setTimeout=(fn,ms)=>{assert.equal(ms,app.refreshMs);timers.set(++ids,fn);return ids;};
  win.clearTimeout=id=>timers.delete(id);
  const elements=el=>[el,...el.children.flatMap(elements)];
  const host=()=>doc.getElementById("command-data");
  return {win,doc,timers,host,items:()=>elements(host())};
}
const client=(response,session={user:{id:"owner"}})=>{
  const c={calls:0,auth:{getSession:async()=>({data:{session}}),onAuthStateChange(fn){c.authEvent=fn;}},rpc:async name=>{assert.equal(name,"aaa_command_center_snapshot");c.calls++;return response;}};
  return c;
};
test("disabled public configuration never initializes or displays private data",async()=>{
  const f=fixture("jonybr10.github.io",{...active,enabled:false});
  await app.start(f.win,f.doc,()=>assert.fail("no auth connection"));
  assert.equal(f.host().hidden,true);
  assert.equal(f.doc.getElementById("command-local").hidden,true);
  assert.match(f.doc.getElementById("command-status").textContent,/sin activar/);
  assert.equal(app.enabled({...active,publishableKey:"secret_key"}),false);
  assert.equal(app.enabled({...active,privateHostingVerified:false}),false);
  assert.equal(app.enabled({...active,url:"https://elsewhere.supabase.co"}),false);
});
test("signed out: RPC is not called and no polling is scheduled",async()=>{
  const f=fixture(),c=client({data},null);
  await app.start(f.win,f.doc,async()=>c);
  assert.equal(c.calls,0);assert.equal(f.host().hidden,true);assert.equal(f.timers.size,0);
  assert.equal(f.doc.getElementById("command-google").hidden,false);
});
test("denied, null and malformed payloads never expose data or poll",async()=>{
  for(const [response,state] of [[{data,error:{code:"42501",message:"private error"}},"denied"],[{data:null},"empty"],[{data:{schemaVersion:9}},"unavailable"]]){
    const f=fixture(),c=client(response);
    assert.deepEqual(await app.loadSnapshot(c),{state});
    await app.start(f.win,f.doc,async()=>c);
    assert.equal(f.host().hidden,true);assert.equal(f.timers.size,0);
    assert.doesNotMatch(f.doc.getElementById("command-status").textContent,/private error/);
  }
});
test("owner response renders text safely and distinguishes authorized 0 from unproven billed 0",async()=>{
  const f=fixture(),c=client({data});
  await app.start(f.win,f.doc,async()=>c);
  let items=f.items(),texts=items.map(x=>x.textContent);
  assert.equal(f.host().hidden,false);
  assert.equal(f.timers.size,1);
  assert.equal(items.filter(x=>x.tag==="img").length,0);
  assert.ok(texts.includes(data.engines[0].title));
  assert.equal(items.filter(x=>x.href).length,1);
  assert.ok(texts.includes("3 / 4 · 75 %"));
  assert.ok(!texts.includes("5 / 5 · 100 %"));
  assert.equal(app.project(data).finance.billed,null);
  assert.equal(app.project({...data,finance:{...data.finance,verified:true}}).finance.billed,0);
  assert.equal(app.project({...data,finance:{...data.finance,verified:true,verifiedAt:null}}).finance.billed,null);
  c.authEvent("SIGNED_OUT");
  assert.equal(f.host().hidden,true);assert.equal(f.host().children.length,0);assert.equal(f.timers.size,0);
});
test("duration chart only shows verified history, not overall completion",()=>{
  const f=fixture(),view=app.project({schemaVersion:1,history:[
   {title:"Actual deploy",verified:true,durationSeconds:24,at:date},
   {title:"Unverified",durationSeconds:48},
   {title:"Invalid",verified:true,durationSeconds:-10}
  ]});
  app.render(f.doc,{state:"local",view});
  const meters=f.items().filter(x=>x.tag==="meter");
  assert.equal(meters.length,1);
  assert.equal(meters[0].value,24);
  assert.equal(meters[0].max,24);
  assert.match(meters[0].attrs["aria-label"],/24 segundos/);
});
test("polling is visibility-aware and capped",async()=>{
  const f=fixture(),c=client({data:{schemaVersion:1}});
  await app.start(f.win,f.doc,async()=>c);
  f.doc.hidden=true;
  f.doc.listeners.visibilitychange();
  assert.equal(f.timers.size,0);
  f.doc.hidden=false;
  f.doc.listeners.visibilitychange();
  for(let i=0;i<app.maxAutomatic;i++){
    const [key,fn]=f.timers.entries().next().value;
    f.timers.delete(key);fn();
    await new Promise(resolve=>setImmediate(resolve));
  }
  assert.equal(c.calls,1+app.maxAutomatic);assert.equal(f.timers.size,0);
});
test("loopback file chooser is opt-in in-memory and has no authentication or polling",async()=>{
  for(const h of ["localhost","127.0.0.1","[::1]"])assert.equal(app.loopback(h),true);
  for(const h of ["localhost.example.com","127.0.0.2","jonybr10.github.io","192.168.1.1"])assert.equal(app.loopback(h),false);
  const f=fixture("127.0.0.1");
  await app.start(f.win,f.doc,()=>assert.fail("local import has no network"));
  assert.equal(f.doc.getElementById("command-local").hidden,false);
  assert.equal(f.host().hidden,true);
  const picker=f.doc.getElementById("command-file");
  picker.files=[{size:99,text:async()=>JSON.stringify(data)}];await picker.listeners.change();
  assert.equal(f.host().hidden,false);
  assert.match(f.doc.getElementById("command-status").textContent,/estática/);
  assert.equal(f.timers.size,0);
  f.doc.getElementById("command-clear").listeners.click();
  assert.equal(f.host().children.length,0);
  picker.files=[{size:600000,text:async()=>assert.fail("oversize file not read")}];await picker.listeners.change();
  assert.equal(f.host().hidden,true);
});
test("source links, shell safety, responsive and keyboard hooks",()=>{
  for(const u of ["https://github.com@evil.example/a","https://github.com/a?token=redacted","https://github.com/#not-allowed","https://github.com:444/","http://github.com/","javascript:alert(1)","https://evil.example/"]) assert.equal(app.safeUrl(u),null);
  const html=fs.readFileSync("command-center.html","utf8"),css=fs.readFileSync("command-center.css","utf8"),js=fs.readFileSync("command-center.js","utf8");
  assert.match(html,/initial-scale=1/);
  assert.match(html,/id="command-local"[^>]+hidden/);
  assert.match(html,/name="referrer" content="no-referrer"/);
  assert.match(html,/default-src 'none'/);
  assert.match(css,/:focus-visible/);
  assert.match(css,/grid-template-columns:repeat\(auto-fit,minmax\(min\(20rem,100%\),1fr\)\)/);
  assert.doesNotMatch(js,/innerHTML|localStorage|indexedDB/);
  assert.equal((js.match(/sessionStorage/g)||[]).length,1);
  assert.match(js,/storage:win\.sessionStorage,storageKey:"aaa-command-center-owner-v1"/);
});

test("dedicated Google sign-in enforces exact Pages callback and never starts on another origin",async()=>{
  for(const [origin,pathname] of [["https://jonybr10.github.io.evil.example","/madrid-nightlife/command-center.html"],["http://jonybr10.github.io","/madrid-nightlife/command-center.html"],["https://jonybr10.github.io","/elsewhere"]])assert.equal(app.approvedRedirect({origin,pathname}),null);
  const c=client({data},null), f=fixture();
  let called=null;
  c.auth.signInWithOAuth=async opts=>{called=opts;return {error:null};};
  await app.start(f.win,f.doc,async()=>c);
  await f.doc.getElementById("command-google").listeners.click();
  assert.equal(called.provider,"google");
  assert.equal(called.options.redirectTo,"https://jonybr10.github.io/madrid-nightlife/command-center.html");
  assert.equal(c.calls,0); assert.equal(f.host().hidden,true);
  const outside=fixture("different.example");
  await app.start(outside.win,outside.doc,()=>assert.fail("no OAuth outside exact callback origin"));
});

test("late owner RPC response is discarded if the session changed",async()=>{
  const c=client({data});
  c.rpc=async()=>{c.auth.getSession=async()=>({data:{session:{user:{id:"other"}}}});return {data};};
  assert.deepEqual(await app.loadSnapshot(c),{state:"denied"});
});
test("account change event during initial RPC invalidates the response even if the SDK session is stale",async()=>{
  const f=fixture(),c=client({data});
  let resolveRPC;
  c.rpc=()=>new Promise(resolve=>{resolveRPC=resolve;});
  const started=app.start(f.win,f.doc,async()=>c);
  await new Promise(resolve=>setImmediate(resolve));
  c.authEvent("SIGNED_IN",{user:{id:"other"}});
  resolveRPC({data});await started;
  assert.equal(f.host().hidden,true);
  assert.equal(f.host().children.length,0);
  assert.equal(f.timers.size,0);
});
test("session without an identity does not invoke the private RPC",async()=>{
  const c=client({data},{user:{}});
  assert.deepEqual(await app.loadSnapshot(c),{state:"denied"});
  assert.equal(c.calls,0);
});
