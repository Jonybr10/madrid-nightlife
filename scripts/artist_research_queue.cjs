"use strict";
// Offline research queue; never promotes an artist to reviewed automatically.
function buildQueue(madrid,world,previous,now){
 const profiles=new Map(),old=new Map((previous.rows||[]).map(r=>[r.id,r]));
 for(const d of [madrid,world])for(const a of d.artists||[]){
  if(typeof a.id!=="string"||!a.id.trim()||a.isCandidate)continue;
  if(!profiles.has(a.id))profiles.set(a.id,a);
 }
 const rows=[...profiles].map(([id,a])=>({...old.get(id),id,name:a.name||id,status:old.get(id)?.status||"Pendiente",checkedAt:old.get(id)?.checkedAt||null,newRelations:old.get(id)?.newRelations||0})).sort((a,b)=>a.id.localeCompare(b.id));
 return {schemaVersion:1,updatedAt:now,totalArtists:rows.length,reviewedArtists:rows.filter(r=>r.status==="Revisión completa"&&r.checkedAt&&Array.isArray(r.evidence)&&r.evidence.length).length,activeWorkers:null,eta:null,rows,retiredRows:[...old.values()].filter(r=>!profiles.has(r.id)),policy:"Catalog profile IDs only; no OCR candidates, no inferred completion or active workers."};
}
module.exports={buildQueue};
if(require.main===module){
 const fs=require("node:fs"),[m,w,p,out]=process.argv.slice(2);
 if(!out)throw Error("usage: node scripts/artist_research_queue.cjs madrid world previous output");
 const read=p=>JSON.parse(fs.readFileSync(p,"utf8"));
 fs.writeFileSync(out,JSON.stringify(buildQueue(read(m),read(w),read(p),new Date().toISOString()),null,2));
}
