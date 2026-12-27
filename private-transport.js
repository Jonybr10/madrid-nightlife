"use strict";
(function(root){
  // Private requests: persist only a numeric cooldown, never response data or credentials.
  // Concurrent cap is per transport, not a distributed lock across tabs.
  function create(endpoint,{fetcher=globalThis.fetch.bind(globalThis),clock=Date.now,timeoutMs=12000,storage}={}){
    const origin=new URL(endpoint).origin;
    let blockedUntil=0,active=0;
    const maxConcurrent=4,key="aaa-private-retry-until:"+origin;
    let stores=[];
    if(storage!==undefined){if(storage)stores.push(storage)}
    else if(root){for(const name of ["localStorage","sessionStorage"]){try{if(root[name])stores.push(root[name])}catch{}}}
    function deadline(){for(const s of stores){try{const raw=Number(s.getItem(key));if(Number.isFinite(raw))blockedUntil=Math.max(blockedUntil,raw)}catch{}}return blockedUntil;}
    function block(until){blockedUntil=Math.max(deadline(),until);for(const s of stores){try{s.setItem(key,String(Math.max(deadline(),blockedUntil)))}catch{}}}
    async function request(input,init={}){
      const url=new URL(typeof input==="string"||input instanceof URL?input:input.url);
      if(url.origin!==origin)throw Error("Backend no autorizado");
      if(clock()<deadline())throw Error("Backend temporalmente no disponible");
      const supplied=init.signal||input?.signal;
      if(supplied?.aborted)throw supplied.reason||Error("Petición cancelada");
      if(active>=maxConcurrent)throw Error("Límite de concurrencia del transporte privado");
      const ctrl=new AbortController();
      let timer,stop;
      const cancellation=new Promise((_,reject)=>{
        stop=()=>{ctrl.abort();reject(supplied?.reason||Error("Petición cancelada"))};
        supplied?.addEventListener("abort",stop,{once:true});
        timer=setTimeout(()=>{ctrl.abort();reject(Error("Timeout del backend"))},timeoutMs);
      });
      active++;
      try{
        const response=await Promise.race([fetcher(input,{...init,signal:ctrl.signal,cache:"no-store",redirect:"error"}),cancellation]);
        if(response.status===429){
          const retry=response.headers.get("Retry-After");
          const n=retry!==null&&/^\d+$/.test(retry)?Number(retry)*1000:Date.parse(retry)-clock();
          block(clock()+Math.max(3600000,Number.isFinite(n)?n:0));
        }else if(response.status>=500)block(clock()+60000);
        return response;
      }catch(error){if(!supplied?.aborted)block(clock()+60000);throw error}
      finally{active--;clearTimeout(timer);supplied?.removeEventListener("abort",stop)}
    }
    return Object.freeze({request,isBlocked:()=>clock()<deadline()});
  }
  if(typeof module!=="undefined"&&module.exports)module.exports={create};
  else if(root)root.AAAPrivateTransport=Object.freeze({create});
})(typeof window!=="undefined"?window:null);
