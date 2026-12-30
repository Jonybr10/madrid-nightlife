"use strict";
const fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict"),compute=require("../hype-engine.js");
const {creditNames}=require("./master_recovery.js");
const inactive=new Set(["cancelled","postponed","cancelado","aplazado"]);
const isInactive=e=>inactive.has(String(e.status||"").trim().toLowerCase());
const validScore=v=>typeof v==="number"&&Number.isFinite(v)&&v>=0&&v<=100;
function recoverCatalog(catalog,model){
 assert.equal(model.version,"2.0.1");
 const events=catalog.events.map(e=>({...e,venue:e.venueId||e.venue,artists:creditNames(e.artists)}));
 const data={hypeModel:model,events,venues:catalog.venues};
 let calculated=0,excluded=0;
 for(let i=0;i<catalog.events.length;i++){
  const e=catalog.events[i];
  if(isInactive(e)){excluded++;continue;}
  if(validScore(e.hype))continue;
  const result=compute(events[i],data);
  assert(validScore(result.score));
  assert(Number.isFinite(result.measuredCoverage)&&Number.isFinite(result.coverage)&&result.measuredCoverage>=0&&result.measuredCoverage<=result.coverage&&result.coverage<=100);
  e.hype=result.score;e.hypeCoverage=result.coverage;e.hypeDetails=result;
  e.hypeHistory=[...(e.hypeHistory||[]),{date:model.asOf,score:result.score,coverage:result.coverage,measuredCoverage:result.measuredCoverage,version:result.version,stage:result.stage}];
  calculated++;
 }
 assert(catalog.events.every(e=>isInactive(e)||validScore(e.hype)));
 return {calculated,excluded,total:catalog.events.length,remaining:catalog.events.filter(e=>!isInactive(e)&&!validScore(e.hype)).length,measuredEvents:catalog.events.filter(e=>!isInactive(e)&&Number.isFinite(e.hypeDetails?.measuredCoverage)&&e.hypeDetails.measuredCoverage>0).length};
}
function stage(worldPath,now=new Date().toISOString()){
 assert(worldPath,"Pass staged world catalog path");
 const wpath=path.resolve(worldPath),mpath=path.resolve(path.dirname(wpath),"../agenda.json");
 // This release helper changes staging files only, never the tracked source catalogs.
 for(const p of [wpath,mpath])assert(![path.resolve("agenda.json"),path.resolve("catalog/world-events.json")].includes(p),"Refusing to overwrite source catalog");
 const read=p=>JSON.parse(fs.readFileSync(p,"utf8"));
 const madrid=read(mpath),world=read(wpath),model={...madrid.hypeModel,asOf:now.slice(0,10)};
 const m=recoverCatalog(madrid,model),w=recoverCatalog(world,model);
 if(m.calculated)fs.writeFileSync(mpath,JSON.stringify(madrid));
 if(w.calculated)fs.writeFileSync(wpath,JSON.stringify(world));
 const combined=Object.fromEntries(Object.keys(m).map(k=>[k,m[k]+w[k]]));
 // Preserve legacy world-only top-level counters and expose all-scopes totals explicitly.
 const report={generatedAt:now,version:model.version,...w,mode:"editorial_publish_only",scopes:{madrid:m,world:w},combined};
 fs.writeFileSync(path.join(path.dirname(wpath),"hype-recovery.json"),JSON.stringify(report));
 return report;
}
module.exports={recoverCatalog,stage};
if(require.main===module)console.log(JSON.stringify(stage(process.argv[2])));
