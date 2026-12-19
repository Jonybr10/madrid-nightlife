"use strict";
(function(root){
  // Authenticated transport only. No fallback to public files, no storage of responses,
  // no queued writes and no automatic retry. SDK auth and server-side RLS stay in charge.
  function create(endpoint,{fetcher=globalThis.fetch.bind(globalThis),clock=Date.now,timeoutMs=12000,storage}={}){
    const origin=new URL(endpoint).origin;
    let blockedUntil=0;
    const key="aaa-private-retry-until:"+origin;
    if(storage===undefined&&root){try{storage=root.sessionStorage}catch{}}
    function deadline(){try{const raw=Number(storage?.getItem(key));if(Number.isFinite(raw))blockedUntil=Math.max(blockedUntil,raw)}catch{}return blockedUntil;}
    function block(until){blockedUntil=Math.max(deadline(),until);try{storage?.setItem(key,String(blockedUntil))}catch{}}

    async function request(input,init={}){
      const url=new URL(typeof input==="string"||input instanceof URL?input:input.url);
      if(url.origin!==origin)throw Error("Backend no autorizado");
      if(clock()<deadline())throw Error("Backend temporalmente no disponible");
      const supplied=init.signal||input?.signal;
      const timeout=AbortSignal.timeout(timeoutMs);
      const signal=supplied?AbortSignal.any([supplied,timeout]):timeout;
      let response;
      try{
        response=await fetcher(input,{...init,signal,cache:"no-store",redirect:"error"});
      }catch(error){
        if(!supplied?.aborted)block(clock()+60000);
        throw error;
      }
      if(response.status===429){
        const retry=response.headers.get("Retry-After");
        const n=retry!==null&&/^\d+$/.test(retry)?Number(retry)*1000:Date.parse(retry)-clock();
        block(clock()+Math.max(3600000,Number.isFinite(n)?n:0));
      }else if(response.status>=500)block(clock()+60000);
      return response;
    }
    return Object.freeze({request,isBlocked:()=>clock()<deadline()});
  }
  if(typeof module!=="undefined"&&module.exports)module.exports={create};
  else if(root)root.AAAPrivateTransport=Object.freeze({create});
})(typeof window!=="undefined"?window:null);
