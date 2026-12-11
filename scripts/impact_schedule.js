"use strict";
// D+N are local calendar dates, not UTC days. An announced end is not evidence of celebration.
function buildImpact(m,w,now){
 const queue=[],unknown=[],excluded=[];
 const localDate=(instant,zone)=>new Intl.DateTimeFormat("sv-SE",{timeZone:zone,year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date(instant));
 const add=(date,n)=>{const x=new Date(date+"T00:00:00Z");if(!Number.isFinite(+x)||x.toISOString().slice(0,10)!==date)throw Error("Invalid date "+date);x.setUTCDate(x.getUTCDate()+n);return x.toISOString().slice(0,10)};
 for(const [scope,d] of [["madrid",m],["world",w]])for(const e of d.events){
  if(["cancelled","postponed","cancelado","aplazado"].includes(String(e.status||"").trim().toLowerCase())){excluded.push(e.id);continue;}
  if(!e.endDate||!/^([01]\d|2[0-3]):[0-5]\d$/.test(e.endTime||"")||!e.timeZone){unknown.push({scope,eventId:e.id,reason:"missing explicit local end date/time or IANA timezone"});continue;}
  let today;try{today=localDate(now,e.timeZone);add(e.endDate,0)}catch{unknown.push({scope,eventId:e.id,reason:"invalid local end or timezone"});continue;}
  for(const day of [1,3,7]){
   const due=add(e.endDate,day),done=(Array.isArray(e.impact?.reviews)?e.impact.reviews:[]).find(x=>x&&x.day===day&&Array.isArray(x.evidence)&&x.evidence.some(v=>typeof v==="string"?/^https:\/\//.test(v):v&&typeof v.source==="string"&&/^https:\/\//.test(v.source))&&Number.isFinite(Date.parse(x.completedAt))&&Date.parse(x.completedAt)<=Date.parse(now)&&localDate(x.completedAt,e.timeZone)>=due);
   queue.push({id:scope+":"+e.id+":D+"+day,scope,eventId:e.id,title:e.title,timeZone:e.timeZone,scheduledEndDate:e.endDate,scheduledEndTime:e.endTime,day,dueLocalDate:due,status:done?"reviewed":due>today?"scheduled":due===today?"due":"overdue",celebration:e.history?.status==="held"||e.historyStatus==="held"?"documented":"not_confirmed",score:typeof e.impact?.score==="number"&&Number.isFinite(e.impact.score)&&e.impact.score>=0&&e.impact.score<=100?e.impact.score:null,source:e.source||null});
  }
 }
 return {schemaVersion:1,generatedAt:now,policy:"Review dates derived from documented scheduled local end; not proof of celebration or measured IMPACT. Unknown end remains unscheduled.",queue:queue.sort((a,b)=>a.dueLocalDate.localeCompare(b.dueLocalDate)||a.id.localeCompare(b.id)),unknown,excluded};
}
module.exports={buildImpact};
if(require.main===module){const fs=require("node:fs");const [m,w,out]=process.argv.slice(2);if(!out)throw Error("usage: node scripts/impact_schedule.js agenda.json world-events.json output.json");const read=p=>JSON.parse(fs.readFileSync(p,"utf8"));fs.writeFileSync(out,JSON.stringify(buildImpact(read(m),read(w),new Date().toISOString())));}