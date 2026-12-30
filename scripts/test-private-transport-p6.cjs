"use strict";
const {test}=require("node:test");
const assert=require("node:assert/strict");
const vm=require("node:vm"),fs=require("node:fs");
const code=fs.readFileSync(require.resolve("../private-transport.js"),"utf8");
const {create:transportCreate}=require("../private-transport.js");
const {lockFixture,storageFixture:store,waitFor}=require("./private-transport-lock-fixture.cjs");
const create=(url,options)=>transportCreate(url,{storage:store(),lockManager:lockFixture(),...options});
const endpoint="https://synthetic.invalid";
function tab(localStorage,sessionStorage=store(),legacy=false,locks=lockFixture()){
const window={localStorage,sessionStorage,navigator:{locks}};
vm.runInNewContext(code,{window,URL,AbortController,setTimeout,clearTimeout,AbortSignal:legacy?{}:AbortSignal});
return window.AAAPrivateTransport;
}
test("shared cooldown survives new tabs and ignores independent session storage",async()=>{
const local=store(),locks=lockFixture();let now=1000,calls=0;
const opts={clock:()=>now,fetcher:async()=>{calls++;return new Response("",{status:429,headers:{"Retry-After":"7200"}})}};
await tab(local,store(),false,locks).create(endpoint,opts).request(endpoint);
const b=tab(local,store(),false,locks).create(endpoint,opts);
await assert.rejects(b.request(endpoint),/temporalmente/);assert.equal(calls,1);
now=7201001;assert.equal(b.isBlocked(),false);
});
test("legacy per-tab cooldown is honored after transport upgrade",async()=>{
const local=store(),session=store();session.setItem("aaa-private-retry-until:"+endpoint,"7201000");
const t=tab(local,session).create(endpoint,{clock:()=>1000,fetcher:()=>assert.fail("blocked")});
await assert.rejects(t.request(endpoint),/temporalmente/);
});
test("concurrency is bounded; excess mutation never starts or replays",async()=>{
let calls=0;const releases=[];
const t=create(endpoint,{fetcher:()=>{calls++;return new Promise(r=>releases.push(r))}});
const active=Array.from({length:4},()=>t.request(endpoint,{method:"POST"}));
const excess=await Promise.race([t.request(endpoint,{method:"POST"}).then(()=>false,e=>/concurrencia/.test(e.message)),new Promise(r=>setTimeout(()=>r(false),40))]);
await waitFor(()=>calls===4);for(const r of releases)r(new Response(""));
assert.equal(excess,true);assert.equal(calls,4);await Promise.all(active);
});
test("browsers with Web Locks but without AbortSignal.any or timeout",async()=>{
const t=tab(store(),store(),true).create(endpoint,{fetcher:async(_u,o)=>{assert.equal(o.signal.aborted,false);return new Response("")}});
assert.equal((await t.request(endpoint)).status,200);
});
test("timeout enforced even if fetch implementation ignores abort, no replay",async()=>{
let called=0,release;const t=create(endpoint,{timeoutMs:100,fetcher:()=>{called++;return new Promise(r=>release=r)}});
await assert.rejects(t.request(endpoint),/timeout/i);assert.equal(t.isBlocked(),true);assert.equal(called,1);release(new Response(""));
});
test("caller cancellation is not a backend outage and pre-aborted input never starts",async()=>{
let calls=0,release;const t=create(endpoint,{fetcher:()=>{calls++;return new Promise(r=>release=r)}});
const a=new AbortController();a.abort();
await assert.rejects(t.request(endpoint,{signal:a.signal}));assert.equal(calls,0);
const b=new AbortController();const p=t.request(endpoint,{signal:b.signal});await waitFor(()=>calls===1);b.abort();
await assert.rejects(p);assert.equal(calls,1);assert.equal(t.isBlocked(),false);release(new Response(""));
});
