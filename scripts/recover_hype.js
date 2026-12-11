"use strict";
const fs=require("node:fs"),assert=require("node:assert/strict"),compute=require("../hype-engine.js");
const {creditNames}=require("./master_recovery.js");
const madrid=JSON.parse(fs.readFileSync("agenda.json","utf8"));
const path=process.argv[2];
assert(path,"Pass staged world catalog path");
const world=JSON.parse(fs.readFileSync(path,"utf8"));
const model={...madrid.hypeModel,asOf:new Date().toISOString().slice(0,10)};
assert.equal(model.version,"2.0.1");
const inactive=new Set(["cancelled","postponed","cancelado","aplazado"]);
const isInactive=e=>inactive.has(String(e.status||"").trim().toLowerCase());
const validScore=v=>typeof v==="number"&&Number.isFinite(v)&&v>=0&&v<=100;
const events=world.events.map(e=>({...e,venue:e.venueId,artists:creditNames(e.artists)}));
const data={hypeModel:model,events,venues:world.venues};
let calculated=0,excluded=0;
for(let i=0;i<world.events.length;i++){
 const e=world.events[i];
 if(isInactive(e)){excluded++;continue;}
 if(validScore(e.hype))continue;
 const result=compute(events[i],data);
 assert(Number.isFinite(result.score)&&result.score>=0&&result.score<=100);
 assert(Number.isFinite(result.measuredCoverage)&&Number.isFinite(result.coverage)&&result.measuredCoverage>=0&&result.measuredCoverage<=result.coverage&&result.coverage<=100);
 e.hype=result.score;e.hypeCoverage=result.coverage;e.hypeDetails=result;
 e.hypeHistory=[...(e.hypeHistory||[]),{date:model.asOf,score:result.score,coverage:result.coverage,measuredCoverage:result.measuredCoverage,version:result.version,stage:result.stage}];
 calculated++;
}
assert(world.events.every(e=>isInactive(e)||validScore(e.hype)));
fs.writeFileSync(path,JSON.stringify(world));
const report={generatedAt:new Date().toISOString(),version:model.version,calculated,excluded,total:world.events.length,remaining:world.events.filter(e=>!isInactive(e)&&!validScore(e.hype)).length,mode:"editorial_publish_only"};
fs.writeFileSync(require("node:path").join(require("node:path").dirname(path),"hype-recovery.json"),JSON.stringify(report));
console.log(JSON.stringify(report));
