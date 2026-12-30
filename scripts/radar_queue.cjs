"use strict";
const {sourceOK}=require("./impact_schedule.js");
// Public announcements are research leads, not proof of an opening or celebration.
function buildRadar(m,w,now){
 const rows=[],seen=new Set(),rejected=[];
 for(const [scope,d] of [["madrid",m],["world",w]])for(const r of d.radar||[]){
  const id=scope+":"+r.id;
  if(!r.id||seen.has(id)||!sourceOK(r.source)){rejected.push({scope,id:r.id||null,reason:"missing identity, duplicate or source"});continue;}
  seen.add(id);
  const date=typeof r.date==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(r.date)&&Number.isFinite(Date.parse(r.date))&&new Date(r.date).toISOString().slice(0,10)===r.date?r.date:null;
  rows.push({...r,scope,queueId:id,reviewState:!date?"date_review":date<=now.slice(0,10)?"followup_required":"announcement_pending",confirmation:"not_inferred"});
 }
 return {generatedAt:now,rows:rows.sort((a,b)=>(a.date||"9999").localeCompare(b.date||"9999")||a.queueId.localeCompare(b.queueId)),rejected,policy:"No automatic confirmation from dates; verify source and local occurrence."};
}
module.exports={buildRadar};
if(require.main===module){const fs=require("node:fs"),[m,w,out]=process.argv.slice(2);if(!out)throw Error("usage: radar_queue.cjs madrid world output");const read=p=>JSON.parse(fs.readFileSync(p,"utf8"));fs.writeFileSync(out,JSON.stringify(buildRadar(read(m),read(w),new Date().toISOString()),null,2));}
