"use strict";
(function(root){
  // Closed allowlist of public static files. No identity, tokens, private snapshots or external URLs.
  const record=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
  const list=(x,valid)=>Array.isArray(x)&&x.every(valid);
  const text=x=>typeof x==="string"&&x.trim().length>0;
  const objects=x=>list(x,record),texts=x=>list(x,text);
  const optional=(x,valid)=>x==null||valid(x);
  const fields=(x,keys,valid)=>record(x)&&keys.every(k=>valid(x[k]));
  const optionalFields=(x,keys,valid)=>keys.every(k=>optional(x[k],valid));
  const profile=x=>record(x)&&text(x.id)&&text(x.name)&&optionalFields(x,["aliases","labelIds"],texts);
  const calendarDate=x=>typeof x==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(x)&&Number.isFinite(Date.parse(x))&&new Date(x).toISOString().slice(0,10)===x;
  const uniqueIds=rows=>new Set(rows.map(r=>r.id)).size===rows.length;
  const venueLinks=x=>{const venues=new Set(x.venues.map(v=>v.id));return x.events.every(e=>{
    const a=e.venue,b=e.venueId;
    return optional(a,text)&&optional(b,text)&&(!a||!b||a===b)&&venues.has(b||a);
  });};
  const event=x=>record(x)&&text(x.id)&&calendarDate(x.date)&&optional(x.endDate,v=>calendarDate(v)&&v>=x.date)&&
    optionalFields(x,["artists","artistIds","promoters","additionalSources"],texts)&&
    optionalFields(x,["tiers","priceHistory"],objects)&&
    optional(x.impact,v=>record(v)&&optional(v.observations,objects));
  // Consumers iterate graph indexes, nested arrays and candidate rows. Validate
  // those shapes before either returning or caching a published response.
  const agenda=x=>record(x)&&list(x.venues,v=>record(v)&&text(v.id))&&list(x.events,event)&&list(x.artists,profile)&&
    optionalFields(x,["promoters","radar","creators","labels","discoveryQueue","sourceRegistry","sources"],objects)&&
    optional(x.series,v=>list(v,s=>record(s)&&optionalFields(s,["eventIds","venueIds","promoters"],texts)))&&
    optional(x.territory,v=>record(v)&&optional(v.subdivisions,s=>list(s,r=>record(r)&&text(r.id)&&text(r.country)&&text(r.name)&&optional(r.cities,texts))))&&
    optional(x.coverageQueue,v=>record(v)&&optionalFields(v,["rows","countryRows"],objects))&&
    uniqueIds(x.venues)&&uniqueIds(x.events)&&uniqueIds(x.artists)&&venueLinks(x);
  const rows=(x,min)=>record(x)&&list(x.rows,r=>Array.isArray(r)&&r.length>=min&&r.slice(0,3).every(Number.isInteger)&&text(r[3]));
  const index=x=>record(x)&&Object.values(x).every(texts);
  const linkIndex=x=>fields(x,["artists","events"],objects)&&index(x.byArtist)&&optional(x.byName,index);
  const music=x=>fields(x,["sources","artists","sets","tracks","evidence","appearances","recordings","labels"],objects)&&
    [...x.sets,...x.tracks].every(r=>optional(r.artistIds,texts));
  const impact=x=>record(x)&&list(x.queue,r=>record(r)&&text(r.eventId)&&[1,3,7].includes(r.day)&&text(r.dueLocalDate)&&text(r.status));
  const validators=Object.freeze({
    "agenda.json":agenda,
    "catalog/world-events.json":agenda,
    "catalog/dice/venues.json":x=>rows(x,10),
    "catalog/dice/artists.json":x=>rows(x,6),
    "catalog/artist-links.json":linkIndex,
    "catalog/music-intelligence.json":music,
    "catalog/impact-schedule.json":impact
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
