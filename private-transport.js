"use strict";
(function(root){
  // Private transport: four exclusive Web Locks per backend origin within a
  // cooperating browser origin/storage partition. Never queue or replay a fetch.
  // Persist only the numerical shared cooldown; no response data or credentials.
  function create(endpoint,{fetcher=globalThis.fetch.bind(globalThis),clock=Date.now,timeoutMs=12000,storage,lockManager}={}){
    const origin=new URL(endpoint).origin;
    const maxConcurrent=4,key="aaa-private-retry-until:"+origin;
    const slotPrefix="aaa-private-slot:"+origin+":",cooldownLock="aaa-private-cooldown:"+origin;
    let blockedUntil=0,coordinationFailed=false,shared=storage,legacy=null,locks=lockManager;
    if(storage===undefined&&root){try{shared=root.localStorage}catch{} try{legacy=root.sessionStorage}catch{}}
    if(lockManager===undefined){try{locks=root?.navigator?.locks||(!root?globalThis.navigator?.locks:null)}catch{}}
    const unavailable=()=>Error("Coordinación del transporte privado no disponible");
    function eligible(){
      return !coordinationFailed&&typeof locks?.request==="function"&&
        typeof shared?.getItem==="function"&&typeof shared?.setItem==="function";
    }
    function deadline(){
      if(!eligible())throw unavailable();
      try{
        const raw=shared.getItem(key);
        if(raw!=null&&(!Number.isFinite(Number(raw))||Number(raw)<0))throw Error("Invalid cooldown");
        blockedUntil=Math.max(blockedUntil,Number(raw)||0);
      }catch{coordinationFailed=true;throw unavailable()}
      // Legacy releases stored the cooldown in sessionStorage as well.
      // It is read only, never used instead of the shared store.
      try{const raw=Number(legacy?.getItem(key));if(Number.isFinite(raw))blockedUntil=Math.max(blockedUntil,raw)}catch{}
      return blockedUntil;
    }
    function persist(until){
      // All shared read/merge/write operations are serialized by cooldownLock.
      // Verify writability, including when a proxy silently discards writes.
      const next=Math.max(deadline(),until);
      try{
        shared.setItem(key,String(next));
        if(shared.getItem(key)!==String(next))throw Error("Cooldown not saved");
      }catch{coordinationFailed=true;throw unavailable()}
      return next;
    }
    async function coordinate(name,options,callback){
      let invoked=false;
      try{return await locks.request(name,options,lock=>{invoked=true;return callback(lock)})}
      catch(error){if(!invoked&&!options.signal?.aborted){coordinationFailed=true;throw unavailable()}throw error}
    }
    async function block(until){
      blockedUntil=Math.max(blockedUntil,until);
      try{await coordinate(cooldownLock,{mode:"exclusive"},lock=>{
        if(!lock)throw unavailable();
        persist(until);
      })}catch(error){coordinationFailed=true;throw error}
    }
    async function request(input,init={}){
      const url=new URL(typeof input==="string"||input instanceof URL?input:input.url);
      if(url.origin!==origin)throw Error("Backend no autorizado");
      const supplied=init.signal||input?.signal;
      if(supplied?.aborted)throw supplied.reason||Error("Petición cancelada");
      if(clock()<deadline())throw Error("Backend temporalmente no disponible");
      const ctrl=new AbortController();
      let timer,stop,cancelled=false,started=false;
      let accept,refuse;
      const caller=new Promise((resolve,reject)=>{accept=resolve;refuse=reject});
      function cancel(reason,timeout){
        if(cancelled)return;
        cancelled=true;
        ctrl.abort();
        // Timeouts before admission do not imply a backend outage.
        // During fetch, publish the cooldown without delaying the caller.
        if(timeout&&started)block(clock()+60000).catch(()=>{});
        refuse(reason);
      }
      stop=()=>cancel(supplied?.reason||Error("Petición cancelada"),false);
      supplied?.addEventListener("abort",stop,{once:true});
      if(supplied?.aborted)stop();
      timer=setTimeout(()=>cancel(Error("Timeout del backend"),true),timeoutMs);
      async function acquire(){
        for(let i=0;i<maxConcurrent;i++){
          if(cancelled)return;
          let acquired=false;
          const result=await coordinate(slotPrefix+i,{mode:"exclusive",ifAvailable:true},async lock=>{
            if(!lock)return;
            acquired=true;
            if(cancelled)return;
            let outcome;
            // Serialize admission with cooldown updates; acquire immediately
            // available slot first. Only the metadata operation (not I/O) is
            // inside this lock so up to four requests remain concurrent.
            await coordinate(cooldownLock,{mode:"exclusive",signal:ctrl.signal},lock=>{
              if(!lock)throw unavailable();
              if(cancelled)return;
              const until=persist(0);
              if(clock()<until)throw Error("Backend temporalmente no disponible");
              started=true;
              try{
                outcome=Promise.resolve(fetcher(input,{...init,signal:ctrl.signal,cache:"no-store",redirect:"error"}))
                  .then(response=>({response}),error=>({error,failed:true}));
              }catch(error){outcome=Promise.resolve({error,failed:true})}
            });
            if(!started)return;
            // Crucial: a timed-out/cancelled caller may already have returned.
            // Retain this slot until the actual fetch promise settles.
            const finished=await outcome;
            if(finished.failed){
              if(!supplied?.aborted)await block(clock()+60000);
              throw finished.error;
            }
            const response=finished.response;
            if(response.status===429){
              const retry=response.headers.get("Retry-After");
              const n=retry!==null&&/^\d+$/.test(retry)?Number(retry)*1000:Date.parse(retry)-clock();
              await block(clock()+Math.max(3600000,Number.isFinite(n)?n:0));
            }else if(response.status>=500)await block(clock()+60000);
            return response;
          });
          if(acquired){if(!cancelled)accept(result);return}
        }
        if(!cancelled)throw Error("Límite de concurrencia del transporte privado");
      }
      // Never abandon a lock callback or start an uncoordinated fallback.
      // The public deadline is independent of underlying lock/fetch completion.
      acquire().catch(error=>{if(!cancelled)refuse(error)});
      try{return await caller}
      finally{clearTimeout(timer);supplied?.removeEventListener("abort",stop)}
    }
    return Object.freeze({request,isBlocked:()=>{try{return clock()<deadline()}catch{return true}}});
  }
  if(typeof module!=="undefined"&&module.exports)module.exports={create};
  else if(root)root.AAAPrivateTransport=Object.freeze({create});
})(typeof window!=="undefined"?window:null);
