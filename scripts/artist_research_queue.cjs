"use strict";
// Offline research queue; never promotes an artist to reviewed automatically.
function buildQueue(madrid,world,previous,now,crosswalk={groups:[]}){
 const profiles=new Map(),old=new Map((previous.rows||[]).map(r=>[r.id,r]));
 for(const d of [madrid,world])for(const a of d.artists||[]){
  if(typeof a.id!=="string"||!a.id.trim()||a.isCandidate)continue;
  if(!profiles.has(a.id))profiles.set(a.id,a);
 }
 const aliases=new Map(),claimed=new Set();
 for(const group of crosswalk.groups||[]){
  if(group.status!=="verified_same_identity"||!Array.isArray(group.evidence)||group.evidence.length<2||!group.ids.includes(group.canonicalId))throw Error("Unverified artist identity");
  for(const id of group.ids){if(!profiles.has(id)||claimed.has(id))throw Error("Invalid artist identity "+id);claimed.add(id);if(id!==group.canonicalId)aliases.set(id,group.canonicalId);}
 }
 const rows=[...profiles].filter(([id])=>!aliases.has(id)).map(([id,a])=>({...old.get(id),id,name:a.name||id,profileIds:[id,...[...aliases].filter(x=>x[1]===id).map(x=>x[0])],status:old.get(id)?.status||"Pendiente",checkedAt:old.get(id)?.checkedAt||null,newRelations:old.get(id)?.newRelations||0})).sort((a,b)=>a.id.localeCompare(b.id));
 return {schemaVersion:1,updatedAt:now,totalArtists:rows.length,totalProfiles:profiles.size,reviewedArtists:rows.filter(r=>r.status==="Revisión completa"&&r.checkedAt&&Array.isArray(r.evidence)&&r.evidence.length).length,activeWorkers:null,eta:null,rows,retiredRows:[...old.values()].filter(r=>!profiles.has(r.id)),policy:"Verified identity groups (profile aliases counted once); no OCR candidates, no inferred completion or active workers."};
}
module.exports={buildQueue};
if(require.main===module){
 const fs=require("node:fs"),[m,w,p,out,crosswalk]=process.argv.slice(2);
 if(!out)throw Error("usage: node scripts/artist_research_queue.cjs madrid world previous output");
 const read=p=>JSON.parse(fs.readFileSync(p,"utf8"));
 fs.writeFileSync(out,JSON.stringify(buildQueue(read(m),read(w),read(p),new Date().toISOString(),crosswalk?read(crosswalk):{groups:[]}),null,2));
}
