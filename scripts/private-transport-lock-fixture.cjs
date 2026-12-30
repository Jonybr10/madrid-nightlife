"use strict";
// Deterministic Web Locks test double. A real Chrome same-origin test separately
// exercises native locks. This fixture works on the pinned/free CI's Node versions
// without assuming a Node experimental navigator.locks global.
function lockFixture(){
  const held=new Set(),pending=new Map();
  function release(name){
    held.delete(name);
    const q=pending.get(name);
    if(!q?.length)return;
    const next=q.shift();
    if(!q.length)pending.delete(name);
    grant(next);
  }
  function grant(entry){
    const {name,options,callback,resolve,reject,abort}=entry;
    options.signal?.removeEventListener("abort",abort);
    if(options.signal?.aborted){reject(options.signal.reason||Error("Aborted"));release(name);return}
    held.add(name);
    Promise.resolve().then(()=>callback({name,mode:"exclusive"})).then(
      result=>{release(name);resolve(result)},
      error=>{release(name);reject(error)}
    );
  }
  function request(name,options,callback){
    return new Promise((resolve,reject)=>{
      if(options.signal?.aborted){reject(options.signal.reason||Error("Aborted"));return}
      if(held.has(name)&&options.ifAvailable){
        Promise.resolve().then(()=>callback(null)).then(resolve,reject);return;
      }
      const entry={name,options,callback,resolve,reject,abort:null};
      if(!held.has(name)){grant(entry);return}
      const q=pending.get(name)||[];pending.set(name,q);
      entry.abort=()=>{const i=q.indexOf(entry);if(i!==-1)q.splice(i,1);if(!q.length)pending.delete(name);reject(options.signal.reason||Error("Aborted"))};
      q.push(entry);options.signal?.addEventListener("abort",entry.abort,{once:true});
    });
  }
  return {request,held:()=>held.size,pending:()=>[...pending.values()].reduce((n,q)=>n+q.length,0)};
}
function storageFixture(){
  const m=new Map();
  return {getItem:k=>m.has(k)?m.get(k):null,setItem:(k,v)=>m.set(k,v),values:()=>[...m.values()]};
}
async function waitFor(fn,timeout=2000){
  const until=Date.now()+timeout;
  do{if(fn())return;await new Promise(r=>setTimeout(r,1))}while(Date.now()<until);
  throw Error("Condition not reached");
}
module.exports={lockFixture,storageFixture,waitFor};
