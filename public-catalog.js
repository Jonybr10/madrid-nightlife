"use strict";
(function(root){
  // Closed allowlist of public static files. No identity, tokens, private snapshots or external URLs.
  const record=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
  const arrays=(x,keys)=>record(x)&&keys.every(k=>Array.isArray(x[k]));
  const agenda=x=>arrays(x,["venues","events","artists"])&&
    x.venues.every(v=>record(v)&&typeof v.id==="string")&&
    x.events.every(e=>record(e)&&typeof e.id==="string"&&typeof e.date==="string");
  const rows=x=>arrays(x,["rows"])&&x.rows.every(Array.isArray);
  const validators=Object.freeze({
    "agenda.json":agenda,
    "catalog/world-events.json":agenda,
    "catalog/dice/venues.json":rows,
    "catalog/dice/artists.json":rows,
    "catalog/artist-links.json":x=>arrays(x,["artists","events"])&&record(x.byArtist),
    "catalog/music-intelligence.json":x=>arrays(x,["sources","artists","sets","tracks","evidence","appearances","recordings","labels"]),
    "catalog/impact-schedule.json":x=>arrays(x,["queue"])
  });
  const maxAge=7*24*60*60*1000,maxBytes=8*1024*1024,timeoutMs=8000;
  function create({base,fetcher,cacheStorage,clock=Date.now,timeout=timeoutMs}){
    const baseURL=new URL("./",base);
    const cacheName="aaa-public-catalog-v1:"+baseURL.pathname;
    const pending=new Map();
    const cache=async()=>{try{return await cacheStorage?.open(cacheName)}catch{return null}};
    const valid=(path,data)=>validators[path](data);
    async function parse(response,path){
      if(!response?.ok)throw Error("HTTP "+(response?.status||"unavailable"));
      const body=await response.text();
      if(new TextEncoder().encode(body).length>maxBytes)throw Error("catalog too large");
      const data=JSON.parse(body);
      if(!valid(path,data))throw Error("catalog structure");
      return {data,body};
    }
    const bounded=(fn,ms=timeout)=>{
      const controller=new AbortController();
      let timer;
      const limit=new Promise((_,reject)=>{timer=setTimeout(()=>{controller.abort();reject(Error("timeout"))},ms)});
      return Promise.race([Promise.resolve().then(()=>fn(controller.signal)),limit]).finally(()=>clearTimeout(timer));
    };
    async function load(path){
      const url=new URL(path,baseURL).href;
      // Try the published file first. Cache reads and writes never carry cookies/credentials.
      try {
        const {data,body}=await bounded(async signal=>{
          const response=await fetcher(url,{cache:"no-cache",credentials:"omit",redirect:"error",signal});
          return parse(response,path);
        });
        const at=clock();
        try {await bounded(async()=>{const c=await cache();if(c)await c.put(url,new Response(body,{headers:{"Content-Type":"application/json","X-AAA-Cached-At":String(at)}}))},1000)} catch {}
        return {data,source:"published",retrievedAt:at};
      }catch{
        try{
          return await bounded(async()=>{
            const c=await cache(),response=await c?.match(url);
            const raw=response?.headers.get("X-AAA-Cached-At");
            const at=raw===null||raw===undefined?NaN:Number(raw),now=clock();
            if(!Number.isFinite(at)||at<0||at>now||now-at>maxAge)throw Error("cache expired");
            const {data}=await parse(response,path);
            return {data,source:"cache",retrievedAt:at};
          },1500);
        }catch{throw Error("Catálogo público no disponible");}
      }
    }
    function read(path){
      if(!Object.prototype.hasOwnProperty.call(validators,path))return Promise.reject(Error("Ruta pública no autorizada"));
      if(!pending.has(path)){
        const task=load(path).finally(()=>pending.delete(path));
        pending.set(path,task);
      }
      return pending.get(path);
    }
    return Object.freeze({read});
  }
  function cacheNote(result){
    if(result?.source!=="cache")return "";
    return "Copia pública guardada el "+new Date(result.retrievedAt).toLocaleString("es-ES",{timeZone:"Europe/Madrid"})+" (Madrid); confirma cambios en la fuente original.";
  }
  const api={create,cacheNote,maxAge,timeoutMs};
  if(typeof module!=="undefined"&&module.exports)module.exports=api;
  else if(root?.location) {
    let cacheStorage;try{cacheStorage=root.caches}catch{}
    root.AAAPublicCatalog=Object.freeze({...api,...create({base:root.location.href,fetcher:root.fetch.bind(root),cacheStorage})});
  }
})(typeof window!=="undefined"?window:null);
