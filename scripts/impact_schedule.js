"use strict";
// D+N are local calendar dates, not UTC days. An announced end is not evidence of celebration.
const validDate=d=>typeof d==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d))&&new Date(d).toISOString().slice(0,10)===d;
// Structural DNS HTTPS guard only: does not fetch or certify source content.
const sourceOK=u=>{if(typeof u!=="string"||/[\s\\\x00-\x1f\x7f]/u.test(u))return false;const m=u.match(/^https:\/\/([A-Za-z0-9.-]+)(?::([0-9]{1,5}))?(?:[/?#]|$)/);if(!m)return false;const h=m[1].toLowerCase(),parts=h.split("."),port=m[2];if(parts.length<2||!parts.every(x=>/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(x))||!(/^(?:[a-z]{2,63}|xn--[a-z0-9-]+)$/.test(parts.at(-1)))||["local","localhost","internal","lan","home"].includes(parts.at(-1))||(port&&(Number(port)<1||Number(port)>65535)))return false;try{const x=new URL(u);return x.protocol==="https:"&&x.hostname===h&&!x.username&&!x.password}catch{return false}};
// Legacy undated archival claims are distinguishable from a dated post-event report.
// When publication date is present it must be strictly after the calendar end;
// same-day date alone cannot establish ordering. This validates chronology, not content.
const historyEvidenceState=(e,asOf)=>{
 const h=e.history,end=e.endDate||e.date;
 if(["cancelled","postponed","cancelado","aplazado"].includes(String(e.status||"").trim().toLowerCase())||h?.status!=="held"||!sourceOK(h.source)||!validDate(end)||!validDate(h.checkedAt)||!validDate(asOf)||h.checkedAt<=end||h.checkedAt>asOf)return "not_confirmed";
 if(h.publishedAt==null)return "undated_documented_claim";
 return validDate(h.publishedAt)&&end<h.publishedAt&&h.publishedAt<=h.checkedAt?"dated_post_event_claim":"not_confirmed";
};
const documentedHistory=(e,asOf)=>historyEvidenceState(e,asOf)!=="not_confirmed";
// A completed review requires event-specific dated post-event evidence. URL shape alone,
// historic listings and a completion timestamp never establish review completion.
const reviewEvidenceOK=(e,v,completedDate)=>{
 const end=e.endDate||e.date;
 return !!v&&typeof v==="object"&&!Array.isArray(v)&&v.eventId===e.id&&
  ["post_event_report","post_event_measurement"].includes(v.kind)&&sourceOK(v.source)&&
  validDate(v.publishedAt)&&validDate(v.checkedAt)&&validDate(end)&&
  end<v.publishedAt&&v.publishedAt<=v.checkedAt&&v.checkedAt<=completedDate&&
  typeof v.note==="string"&&v.note.trim().length>0;
};
// Score is deliberately unavailable until an evidence-backed calculation exists.
// A bare numeric score or source URL cannot certify a proposed measured composite.
const measuredScore=(e,asOf)=>{
 const i=e.impact;if(["cancelled","postponed","cancelado","aplazado"].includes(String(e.status||"").trim().toLowerCase())||!i||!documentedHistory(e,asOf)||!Number.isFinite(i.score)||i.score<0||i.score>100)return null;
 if(!i.components||typeof i.components!=="object"||Array.isArray(i.components))return null;
 const weights={sales:30,attendance:25,reception:10};let coverage=0,total=0,direct=false;
 // Only these directly reproducible ratios are presently supported; percentiles require a separately verified cohort.
 for(const [k,c] of Object.entries(i.components||{})){
  if(!c||typeof c!=="object"||Array.isArray(c))return null;
  if(c.score==null)continue;
  const weight=weights[k];if(!weight||c.basis!=="measured_ratio")return null;
  const v=c.observation;
  if(!reviewEvidenceOK(e,v,asOf)||v.kind!=="post_event_measurement"||v.dimension!==k||
   !Number.isSafeInteger(v.numerator)||!Number.isSafeInteger(v.denominator)||v.numerator<0||v.denominator<=0||v.numerator>v.denominator||
   v.scope!=="event_total"||v.comparable!==true||(k==="reception"&&v.denominator<10))return null;
  const score=Math.round(v.numerator*100/v.denominator);if(c.score!==score)return null;
  total+=score*weight;coverage+=weight;direct ||= k==="sales"||k==="attendance";
 }
 return coverage>=60&&direct&&i.coverage===coverage&&i.score===Math.round(total/coverage)?i.score:null;
};
function buildImpact(m,w,now){
 const queue=[],unknown=[],excluded=[];
 const localDate=(instant,zone)=>new Intl.DateTimeFormat("sv-SE",{timeZone:zone,year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date(instant));
 const add=(date,n)=>{const x=new Date(date+"T00:00:00Z");if(!Number.isFinite(+x)||x.toISOString().slice(0,10)!==date)throw Error("Invalid date "+date);x.setUTCDate(x.getUTCDate()+n);return x.toISOString().slice(0,10)};
 for(const [scope,d] of [["madrid",m],["world",w]])for(const e of d.events){
  if(["cancelled","postponed","cancelado","aplazado"].includes(String(e.status||"").trim().toLowerCase())){excluded.push(e.id);continue;}
  if(!e.endDate||!/^([01]\d|2[0-3]):[0-5]\d$/.test(e.endTime||"")||!e.timeZone){unknown.push({scope,eventId:e.id,reason:"missing explicit local end date/time or IANA timezone"});continue;}
  let today;try{today=localDate(now,e.timeZone);add(e.endDate,0)}catch{unknown.push({scope,eventId:e.id,reason:"invalid local end or timezone"});continue;}
  for(const day of [1,3,7]){
   const due=add(e.endDate,day),done=(Array.isArray(e.impact?.reviews)?e.impact.reviews:[]).find(x=>x&&x.day===day&&Array.isArray(x.evidence)&&Number.isFinite(Date.parse(x.completedAt))&&Date.parse(x.completedAt)<=Date.parse(now)&&localDate(x.completedAt,e.timeZone)>=due&&documentedHistory(e,localDate(x.completedAt,e.timeZone))&&x.evidence.some(v=>reviewEvidenceOK(e,v,localDate(x.completedAt,e.timeZone))));
   queue.push({id:scope+":"+e.id+":D+"+day,scope,eventId:e.id,title:e.title,timeZone:e.timeZone,scheduledEndDate:e.endDate,scheduledEndTime:e.endTime,day,dueLocalDate:due,status:done?"reviewed":due>today?"scheduled":due===today?"due":"overdue",celebration:documentedHistory(e,today)?"documented":"not_confirmed",celebrationEvidence:historyEvidenceState(e,today),score:measuredScore(e,today),source:e.source||null});
  }
 }
 return {schemaVersion:1,generatedAt:now,policy:"Review dates derived from documented scheduled local end; not proof of celebration or measured IMPACT. Unknown end remains unscheduled.",queue:queue.sort((a,b)=>a.dueLocalDate.localeCompare(b.dueLocalDate)||a.id.localeCompare(b.id)),unknown,excluded};
}
module.exports={buildImpact,documentedHistory,historyEvidenceState,sourceOK,reviewEvidenceOK,measuredScore};
if(require.main===module){const fs=require("node:fs");const [m,w,out]=process.argv.slice(2);if(!out)throw Error("usage: node scripts/impact_schedule.js agenda.json world-events.json output.json");const read=p=>JSON.parse(fs.readFileSync(p,"utf8"));fs.writeFileSync(out,JSON.stringify(buildImpact(read(m),read(w),new Date().toISOString())));}