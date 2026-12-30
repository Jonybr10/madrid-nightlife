"use strict";
// Real-time DevTools polling for local SDK fixtures. Chrome --dump-dom with
// virtual time can serialize the page before native lock tasks are scheduled.
const fs=require("node:fs"),os=require("node:os"),path=require("node:path"),cp=require("node:child_process"),assert=require("node:assert/strict");
const urls=process.argv.slice(2).map(s=>new URL(s));
for(const u of urls)assert(u.protocol==="http:"&&u.hostname==="127.0.0.1"&&!u.username&&!u.password);
const profile=fs.mkdtempSync(path.join(os.tmpdir(),"aaa-sdk-native-"));
let chrome,ws,serial=0;const pending=new Map(),sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function until(fn,timeout=5000){let end=Date.now()+timeout;do{try{const x=await fn();if(x)return x}catch{}await sleep(20)}while(Date.now()<end);throw Error("Fixture not ready")}
function send(method,params={}){const id=++serial;return new Promise((resolve,reject)=>{pending.set(id,{resolve,reject});ws.send(JSON.stringify({id,method,params}))})}
async function ev(expression){const r=await send("Runtime.evaluate",{expression,returnByValue:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.text);return r.result.value;}
(async()=>{
 chrome=cp.spawn("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",["--headless=new","--disable-gpu","--disable-background-networking","--disable-component-update","--disable-sync","--disable-extensions","--no-first-run","--no-default-browser-check","--no-proxy-server","--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1","--user-data-dir="+profile,"--remote-debugging-port=0","about:blank"],{stdio:"ignore"});
 const port=await until(()=>{const f=path.join(profile,"DevToolsActivePort");return fs.existsSync(f)&&Number(fs.readFileSync(f,"utf8").split("\n")[0])});
 const tab=(await (await fetch("http://127.0.0.1:"+port+"/json/list")).json()).find(x=>x.type==="page");
 ws=new WebSocket(tab.webSocketDebuggerUrl);
 ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id){const p=pending.get(m.id);pending.delete(m.id);if(p)m.error?p.reject(Error(JSON.stringify(m.error))):p.resolve(m.result)}};
 await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j});await send("Page.enable");await send("Runtime.enable");
 for(const u of urls){
  await send("Page.navigate",{url:u.href});
  const ready=u.pathname==="/account.html"?"document.body?.innerText.includes('Preactivación · sin recopilación de datos.')":"document.body?.dataset.result&&document.body?.dataset.result!=='pending'";
  const html=await until(async()=>{if(await ev("location.href==="+JSON.stringify(u.href)+"&&("+ready+")"))return ev("document.documentElement.outerHTML")});
  console.log(JSON.stringify({route:u.pathname,html}));
 }
})().catch(err=>{console.error(err);process.exitCode=1}).finally(()=>{ws?.close();chrome?.kill();try{fs.rmSync(profile,{recursive:true,force:true})}catch{}});
