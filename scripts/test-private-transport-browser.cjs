"use strict";
// Local-only native browser proof on PERSONAL Mac. No real API, sign-in or
// network requests to any backend. Two actual DevTools browser tabs.
const fs=require("node:fs"),path=require("node:path"),http=require("node:http"),os=require("node:os"),cp=require("node:child_process"),assert=require("node:assert/strict");
const root=path.resolve(__dirname,".."),profile=fs.mkdtempSync(path.join(os.tmpdir(),"aaa-locks-native-"));
const endpoint="https://synthetic-native.invalid",encoded=JSON.stringify(endpoint);
const html='<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\';script-src \'self\';connect-src \'none\';base-uri \'none\'"><title>AAA native lock fixture</title><script src="/private-transport.js"></script><body>Offline synthetic fixture</body>';
const body=fs.readFileSync(path.join(root,"private-transport.js"));
const served=[];
let chrome,server,ws,id=0;const awaiting=new Map();
const pause=ms=>new Promise(r=>setTimeout(r,ms));
async function waitFor(fn,timeout=5000){let end=Date.now()+timeout;do{try{let x=await fn();if(x)return x}catch{}await pause(20)}while(Date.now()<end);throw Error("Timed out waiting for fixture")}
async function send(method,params={},sessionId){const seq=++id;return new Promise((resolve,reject)=>{awaiting.set(seq,{resolve,reject});ws.send(JSON.stringify({id:seq,method,params,...(sessionId?{sessionId}:{})}))})}
async function evaluate(s,expression,awaitPromise=false){
 const r=await send("Runtime.evaluate",{expression,returnByValue:true,awaitPromise},s);
 if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);
 return r.result.value;
}
(async()=>{
 server=http.createServer((req,res)=>{
  served.push(req.url);let payload,mime;
  if(req.url==="/fixture.html"){payload=html;mime="text/html; charset=utf-8"}
  else if(req.url==="/private-transport.js"){payload=body;mime="application/javascript"}
  else{res.writeHead(404);res.end();return}
  res.writeHead(200,{"Content-Type":mime,"Cache-Control":"no-store"});res.end(payload)
 });
 await new Promise(r=>server.listen(0,"127.0.0.1",r));const url="http://127.0.0.1:"+server.address().port+"/fixture.html";
 chrome=cp.spawn("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",["--headless=new","--disable-gpu","--disable-background-networking","--disable-component-update","--disable-sync","--disable-extensions","--no-first-run","--no-default-browser-check","--no-proxy-server","--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1","--user-data-dir="+profile,"--remote-debugging-port=0","about:blank"],{stdio:"ignore"});
 const port=await waitFor(()=>{const f=path.join(profile,"DevToolsActivePort");return fs.existsSync(f)&&Number(fs.readFileSync(f,"utf8").split("\n")[0])});
 const data=await (await fetch("http://127.0.0.1:"+port+"/json/version")).json();ws=new WebSocket(data.webSocketDebuggerUrl);
 ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id){const p=awaiting.get(m.id);awaiting.delete(m.id);if(p)m.error?p.reject(Error(JSON.stringify(m.error))):p.resolve(m.result)}};
 await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j});
 async function tab(){const {targetId}=await send("Target.createTarget",{url:"about:blank"});const {sessionId}=await send("Target.attachToTarget",{targetId,flatten:true});await send("Runtime.enable",{},sessionId);await send("Page.enable",{},sessionId);await send("Page.navigate",{url},sessionId);await waitFor(()=>evaluate(sessionId,"typeof window.AAAPrivateTransport?.create==='function'&&isSecureContext&&typeof navigator.locks?.request==='function'"));return sessionId}
 const a=await tab(),b=await tab();assert.notEqual(a,b);
 const begin=`(()=>{
  window.state={starts:0,successes:0,rejected:0,reasons:[]};
  window.releases=[];
  const target=${encoded};
  window.t=AAAPrivateTransport.create(target,{clock:()=>1000,timeoutMs:10000,fetcher:(input,init)=>{
   if(new URL(input).origin!==target||init.cache!=="no-store"||init.redirect!=="error")throw Error("Policy mismatch");
   state.starts++;return new Promise(r=>releases.push(r));
  }});
  for(let i=0;i<4;i++)t.request(target,{method:"POST"}).then(()=>state.successes++,e=>{state.rejected++;state.reasons.push(e.message)});
  return true;
 })()`;
 await Promise.all([evaluate(a,begin),evaluate(b,begin)]);
 const snapshot=async()=>Promise.all([evaluate(a,"state"),evaluate(b,"state")]);
 const observed=await waitFor(async()=>{const p=await snapshot();return p.reduce((n,x)=>n+x.starts+x.rejected,0)===8&&p});
 assert.equal(observed.reduce((n,x)=>n+x.starts,0),4);assert.equal(observed.reduce((n,x)=>n+x.rejected,0),4);
 assert(observed.every(x=>x.reasons.every(e=>/concurrencia/.test(e))));
 const held=await evaluate(a,"navigator.locks.query()",true);
 assert.equal(held.held.filter(x=>x.name.startsWith("aaa-private-slot:"+endpoint)).length,4);
 await Promise.all([evaluate(a,"releases.splice(0).forEach(r=>r(new Response('')));true"),evaluate(b,"releases.splice(0).forEach(r=>r(new Response('')));true")]);
 await waitFor(async()=>{const p=await snapshot();return p.reduce((n,x)=>n+x.successes,0)===4});
 const status=await evaluate(a,`AAAPrivateTransport.create(${encoded},{clock:()=>1000,fetcher:async()=>new Response("",{status:429,headers:{"Retry-After":"7200"}})}).request(${encoded}).then(r=>r.status)`,true);
 assert.equal(status,429);
 const blocked=await evaluate(b,`(()=>{let calls=0;const t=AAAPrivateTransport.create(${encoded},{clock:()=>2000,fetcher:async()=>{calls++;return new Response("")}});return t.request(${encoded}).then(()=>({calls,blocked:false}),e=>({calls,blocked:/temporalmente/.test(e.message),value:localStorage.getItem("aaa-private-retry-until:"+${encoded})}))})()`,true);
 assert.deepEqual(blocked,{calls:0,blocked:true,value:"7201000"});
 assert(served.every(p=>["/fixture.html","/private-transport.js","/favicon.ico"].includes(p)));
 console.log(JSON.stringify({status:"PASS",realChromeTabs:2,crossTabPeak:4,admitted:4,rejectedWithoutReplay:4,heldNativeLocks:4,sharedCooldownPreserved:true,realBackendCalls:0,fixtureRequests:served.length}));
})().catch(err=>{console.error(err);process.exitCode=1}).finally(()=>{ws?.close();chrome?.kill();server?.close();try{fs.rmSync(profile,{recursive:true,force:true})}catch{}});
