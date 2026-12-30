"use strict";
const {sourceOK}=require("./impact_schedule.js");
function reviewEvidenceValid(r,now){
 if(r?.status!=="Revisión completa"||typeof r.checkedAt!=="string"||!Array.isArray(r.evidence))return false;
 const date=r.checkedAt,ts=Date.parse(date);
 if(!Number.isFinite(ts)||ts>Date.parse(now))return false;
 const iso=new Date(ts).toISOString();
 if(date!==iso&&date!==iso.slice(0,10)&&date!==iso.replace(".000Z","Z"))return false;
 return r.evidence.some(x=>sourceOK(typeof x==="string"?x:x?.source));
}
function safeReviewStatus(r,now){
 return r?.status==="Revisión completa"&&!reviewEvidenceValid(r,now)?"Revisión parcial":r?.status||"Pendiente";
}

// Offline research queue; never promotes an artist to reviewed automatically.
function buildQueue(madrid,world,previous,now){
 const profiles=new Map(),old=new Map((previous.rows||[]).map(r=>[r.id,r]));
 for(const d of [madrid,world])for(const a of d.artists||[]){
  if(typeof a.id!=="string"||!a.id.trim()||a.isCandidate)continue;
  if(!profiles.has(a.id))profiles.set(a.id,a);
 }
 const rows=[...profiles].map(([id,a])=>({...old.get(id),id,name:a.name||id,status:safeReviewStatus(old.get(id),now),declaredStatus:old.get(id)?.status||"Pendiente",reviewEvidenceValid:reviewEvidenceValid(old.get(id),now),checkedAt:old.get(id)?.checkedAt||null,newRelations:old.get(id)?.newRelations||0})).sort((a,b)=>a.id.localeCompare(b.id));
 return {schemaVersion:1,updatedAt:now,totalArtists:rows.length,reviewedArtists:rows.filter(r=>r.reviewEvidenceValid).length,activeWorkers:null,eta:null,rows,retiredRows:[...old.values()].filter(r=>!profiles.has(r.id)),policy:"Catalog profile IDs only; no OCR candidates, declared completion requires structurally valid evidence, not proof of source truth; no inferred active workers."};
}
module.exports={buildQueue,reviewEvidenceValid,safeReviewStatus};
if(require.main===module){
 const fs=require("node:fs"),[m,w,p,out]=process.argv.slice(2);
 if(!out)throw Error("usage: node scripts/artist_research_queue.cjs madrid world previous output");
 const read=p=>JSON.parse(fs.readFileSync(p,"utf8"));
 fs.writeFileSync(out,JSON.stringify(buildQueue(read(m),read(w),read(p),new Date().toISOString()),null,2));
}
