"use strict";
const {test}=require("node:test");
const assert=require("node:assert/strict");
const vm=require("node:vm"),fs=require("node:fs");
const code=fs.readFileSync(require.resolve("../private-transport.js"),"utf8");
const {lockFixture,storageFixture,waitFor}=require("./private-transport-lock-fixture.cjs");
const endpoint="https://synthetic-cross.invalid";
function tab(localStorage,lockManager,sessionStorage=storageFixture()){
 const window={navigator:{locks:lockManager},localStorage,sessionStorage};
 vm.runInNewContext(code,{window,URL,AbortController,setTimeout,clearTimeout,AbortSignal});
 return window.AAAPrivateTransport;
}
test("4 admissions across two independent VMs; blocked mutations are never replayed",{timeout:3000},async()=>{
 const shared=storageFixture(),locks=lockFixture();let calls=0,maxActive=0,active=0,rejected=0;const releases=[];
 const fetcher=()=>{calls++;active++;maxActive=Math.max(maxActive,active);return new Promise(resolve=>releases.push(()=>{active--;resolve(new Response(""))}))};
 const a=tab(shared,locks).create(endpoint,{fetcher}),b=tab(shared,locks).create(endpoint,{fetcher});
 const done=Array.from({length:8},(_,i)=>(i%2?a:b).request(endpoint,{method:"POST"}).then(()=>true,e=>{rejected++;return e}));
 await waitFor(()=>calls+rejected===8);
 releases.forEach(r=>r()); const results=await Promise.all(done);
 assert.equal(calls,4);assert.equal(maxActive,4);assert.equal(results.filter(r=>r===true).length,4);
 assert.equal(results.filter(r=>r!==true&&/concurrencia/.test(r.message)).length,4);
 assert.equal(locks.held(),0);assert.equal(locks.pending(),0);
});
test("unsupported coordination fails closed before invoking fetch",async()=>{
 let calls=0;
 const t=tab(storageFixture(),null).create(endpoint,{fetcher:async()=>{calls++;return new Response("")}});
 assert.equal(t.isBlocked(),true);await assert.rejects(t.request(endpoint),/coordinaci[oó]n/i);
 assert.equal(calls,0);
});
test("failing lock manager never falls back to uncoordinated fetch",async()=>{
 let calls=0;
 const t=tab(storageFixture(),{request:async()=>{throw Error("lock service unavailable")}}).create(endpoint,{fetcher:async()=>{calls++;return new Response("")}});
 await assert.rejects(t.request(endpoint),/coordinaci[oó]n/i);assert.equal(t.isBlocked(),true);assert.equal(calls,0);
});
test("unavailable or unwritable shared storage fails closed before invoking fetch",async()=>{
 let calls=0;const locks=lockFixture();
 for(const broken of [
 {getItem(){throw Error("disabled")},setItem(){throw Error("disabled")}},
 {getItem:()=>null,setItem(){}},
 null
 ]){
  const t=tab(broken,locks).create(endpoint,{fetcher:async()=>{calls++;return new Response("")}});
  await assert.rejects(t.request(endpoint),/coordinaci[oó]n|almacenamiento/i);
  assert.equal(t.isBlocked(),true);assert.equal(calls,0);
 }
});
test("timeout or cancellation does not free slots of still-running requests",{timeout:4000},async()=>{
 const shared=storageFixture(),locks=lockFixture();let now=1000,calls=0;const releases=[];
 const fetcher=()=>{calls++;return new Promise(resolve=>releases.push(()=>resolve(new Response(""))))};
 const a=tab(shared,locks).create(endpoint,{clock:()=>now,fetcher,timeoutMs:500});
 const b=tab(shared,locks).create(endpoint,{clock:()=>now,fetcher:async()=>{calls++;return new Response("")}});
 const controllers=Array.from({length:4},()=>new AbortController());
 const active=controllers.map(ctrl=>a.request(endpoint,{signal:ctrl.signal}).then(()=>null,e=>e));
 await waitFor(()=>calls===4);controllers[0].abort(); const cancelled=await Promise.all(active);
 assert.equal(cancelled.length,4);assert(cancelled.every(e=>e?.message));assert.equal(calls,4);
 // Advance synthetic wall clock beyond cooldown; underlying unresolved fetches
 // must still hold all four slots, even though their callers have returned.
 now=62001;await waitFor(()=>locks.held()===4&&locks.pending()===0);
 await assert.rejects(b.request(endpoint),/concurrencia/);assert.equal(calls,4);
 releases.forEach(r=>r());await waitFor(()=>locks.held()===0);assert.equal((await b.request(endpoint)).status,200);assert.equal(calls,5);
});
test("shared cooldown updates keep the longest observed Retry-After",async()=>{
 const shared=storageFixture(),locks=lockFixture(),now=()=>1000;
 let first,second,invoked=0;
 const a=tab(shared,locks).create(endpoint,{clock:now,fetcher:()=>{invoked++;return new Promise(r=>first=r)}});
 const b=tab(shared,locks).create(endpoint,{clock:now,fetcher:()=>{invoked++;return new Promise(r=>second=r)}});
 const one=a.request(endpoint),two=b.request(endpoint);
 await waitFor(()=>invoked===2);
 first(new Response("",{status:429,headers:{"Retry-After":"7200"}}));
 second(new Response("",{status:503}));
 await Promise.all([one,two]);assert.deepEqual(shared.values(),["7201000"]);
 const c=tab(shared,locks).create(endpoint,{clock:()=>5000000,fetcher:()=>assert.fail("Cooldown must block")});
 await assert.rejects(c.request(endpoint),/temporalmente/);
});
test("abort while awaiting admission prevents late mutation",async()=>{
 const shared=storageFixture(),locks=lockFixture(),control=new AbortController();let calls=0,unlock;
 const hold=locks.request("aaa-private-cooldown:"+endpoint,{mode:"exclusive"},()=>new Promise(r=>unlock=r));
 await waitFor(()=>typeof unlock==="function");
 const t=tab(shared,locks).create(endpoint,{fetcher:async()=>{calls++;return new Response("")}});
 const p=t.request(endpoint,{signal:control.signal,method:"POST"});
 await waitFor(()=>locks.pending()===1);control.abort();
 await assert.rejects(p);unlock();await hold;await waitFor(()=>locks.held()===0);
 assert.equal(calls,0);assert.equal(t.isBlocked(),false);
});
test("separate backend origins use distinct slot namespaces",async()=>{
 const shared=storageFixture(),locks=lockFixture();let started=0;const releases=[];
 const fetcher=()=>{started++;return new Promise(r=>releases.push(r))};
 const a=tab(shared,locks).create(endpoint,{fetcher}),b=tab(shared,locks).create("https://another-synthetic.invalid",{fetcher});
 const active=Array.from({length:4},()=>a.request(endpoint));
 await waitFor(()=>started===4);
 const other=b.request("https://another-synthetic.invalid");await waitFor(()=>started===5);
 releases.forEach(r=>r(new Response("")));await Promise.all([...active,other]);assert.equal(locks.held(),0);
});
