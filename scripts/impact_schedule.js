"use strict";
// D+N are local calendar dates, not UTC days. An announced end is not evidence of celebration.
function buildImpact(m,w,now){
 const queue=[],unknown=[],excluded=[];
 const localDate=(instant,zone)=>new Intl.DateTimeFormat("sv-SE",{timeZone:zone,year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date(instant));
 const time=/^([01]\d|2[0-3]):[0-5]\d$/;
 const add=(date,n)=>{const x=new Date(date+"T00:00:00Z");if(!Number.isFinite(+x)||x.toISOString().slice(0,10)!==date)throw Error("Invalid date "+date);x.setUTCDate(x.getUTCDate()+n);return x.toISOString().slice(0,10)};
 for(const [scope,d] of [["madrid",m],["world",w]])for(const e of d.events){
  if(["cancelled","postponed","cancelado","aplazado"].includes(String(e.status||"").trim().toLowerCase())){excluded.push(e.id);continue;}
  // Madrid has a known local timezone. A published single-night start/end pair
  // suggests a calendar end, but does not confirm it; keep that basis explicit.
  const source=e.source||e.ticket, madrid=scope==="madrid";
  const zone=e.timeZone||(madrid?"Europe/Madrid":null);
  let endDate=e.endDate, basis=endDate?"explicit_end_date":"";
  if(!endDate&&madrid&&/^https:\/\//.test(source||"")&&time.test(e.time||"")&&time.test(e.endTime||"")&&e.time!==e.endTime){
   // Do not infer the final date of festivals/multi-day events.
   if(!/festival|multi.?day/i.test(e.kind||"")&&!/festival/i.test(e.title||"")){
    try{endDate=add(e.date,e.endTime<e.time?1:0);basis="derived_from_listed_madrid_times";}catch{}
   }
  }
  if(!endDate||!time.test(e.endTime||"")||!zone){unknown.push({scope,eventId:e.id,reason:"missing local end date/time or timezone"});continue;}
  let today;try{today=localDate(now,zone);add(endDate,0);if(e.date&&endDate<e.date)throw Error("end before start")}catch{unknown.push({scope,eventId:e.id,reason:"invalid local end or timezone"});continue;}
  for(const day of [1,3,7]){
   const due=add(endDate,day),done=(Array.isArray(e.impact?.reviews)?e.impact.reviews:[]).find(x=>x&&x.day===day&&Array.isArray(x.evidence)&&x.evidence.some(v=>typeof v==="string"?/^https:\/\//.test(v):v&&typeof v.source==="string"&&/^https:\/\//.test(v.source))&&Number.isFinite(Date.parse(x.completedAt))&&Date.parse(x.completedAt)<=Date.parse(now)&&localDate(x.completedAt,zone)>=due);
   queue.push({id:scope+":"+e.id+":D+"+day,scope,eventId:e.id,title:e.title,timeZone:zone,scheduledEndDate:endDate,endDateBasis:basis,scheduledEndTime:e.endTime,day,dueLocalDate:due,status:done&&basis==="explicit_end_date"?"reviewed":due>today?"scheduled":due===today?"due":"overdue",celebration:e.history?.status==="held"||e.historyStatus==="held"?"documented":"not_confirmed",score:typeof e.impact?.score==="number"&&Number.isFinite(e.impact.score)&&e.impact.score>=0&&e.impact.score<=100?e.impact.score:null,source:source||null});
  }
 }
 return {schemaVersion:1,generatedAt:now,policy:"Review dates from explicit end or sourced Madrid start/end times; derived dates are provisional research targets, not proof of celebration or measured IMPACT. Unknown end remains unscheduled.",queue:queue.sort((a,b)=>a.dueLocalDate.localeCompare(b.dueLocalDate)||a.id.localeCompare(b.id)),unknown,excluded};
}
module.exports={buildImpact};
if(require.main===module){const fs=require("node:fs");const [m,w,out]=process.argv.slice(2);if(!out)throw Error("usage: node scripts/impact_schedule.js agenda.json world-events.json output.json");const read=p=>JSON.parse(fs.readFileSync(p,"utf8"));fs.writeFileSync(out,JSON.stringify(buildImpact(read(m),read(w),new Date().toISOString())));}