"use strict";
// AAA recovery batch: deterministic, offline, no paid dependencies.
// A missing gap is NOT automatically closed; only served-catalog evidence can close it.
const {documentedHistory,sourceOK,measuredScore}=require("./impact_schedule.js");
const inactive=new Set(["cancelled","postponed","cancelado","aplazado"]);
const validNum=x=>typeof x==="number"&&Number.isFinite(x);
const isInactive=e=>inactive.has(String(e.status||"").trim().toLowerCase());
const validScore=x=>validNum(x)&&x>=0&&x<=100;
const validPrice=x=>validNum(x)&&x>=0;
function priceState(e){
 const prices=[e.price,e.priceMin,e.ticketPrice,...(Array.isArray(e.tiers)?e.tiers.filter(t=>t&&typeof t==="object").map(t=>t.price):[])];
 if(prices.some(validPrice))return null;
 return prices.some(v=>v!=null)?"price_invalid":"price_unknown";
}
const coords=(lat,lon)=>validNum(lat)&&validNum(lon)&&Math.abs(lat)<=90&&Math.abs(lon)<=180;
const populated=x=>typeof x==="string"?x.trim().length>0&&!/^(por verificar|por confirmar|pendiente|desconocido|unknown|n\/a|tbc|tba)$/i.test(x.trim()):Array.isArray(x)?x.some(populated):x!=null;
const creditNames=value=>(typeof value==="string"?[value]:Array.isArray(value)?value:[]).filter(a=>typeof a==="string"&&populated(a));
const idFor=(process,scope,entity,reason)=>[process,scope,entity,reason].map(encodeURIComponent).join(":");
function run(madrid,world,previous,compute,now){
 const date=now.slice(0,10), issues=new Map(), active=new Set(), changes=[], counts={}, priorKeys=new Map();
 for(const old of previous.issues||[]){
   const key=idFor(old.process,old.scope,old.entityId,old.reason);
   if(priorKeys.has(key))throw Error("duplicate issue semantic key "+key);
   priorKeys.set(key,old.id);issues.set(old.id,JSON.parse(JSON.stringify(old)));
 }
 function gap(process,scope,entityId,reason,priority,blocker){
   const key=idFor(process,scope,entityId,reason),id=priorKeys.get(key)||key;
   if(active.has(id))return issues.get(id);active.add(id);
   const old=issues.get(id);
   const next={...old,id,process,scope,entityId,reason,priority,detectedAt:old?.detectedAt||now,lastDetectedAt:now,attempts:old?.attempts??0,state:"pending",evidence:old?.evidence||null,nextAttempt:old?.nextAttempt||now,blocker};
   if(old?.state==="closed")next.reopenedAt=now;
   if(next.attempts>=3){next.state="blocked";next.nextAttempt=null;next.blocker="Retry limit reached; new evidence or manual review required";}
   issues.set(id,next);return next;
 }
 function repair(g,evidence){g.attempts++;g.state="source_validated_publication_pending";g.evidence=evidence;g.lastAttemptAt=now;g.nextAttempt=null;g.blocker="Verify published catalog before closing";changes.push({id:g.id,scope:g.scope,entityId:g.entityId,reason:g.reason});}
 for(const [scope,d] of [["madrid",madrid],["world",world]]){
   const c=counts[scope]={events:d.events.length,venues:d.venues.length,missingHypeBefore:0,missingHypeAfter:0,missingCoordinatesBefore:0,missingCoordinatesAfter:0,missingPrice:0,missingPromoter:0,missingCredits:0,impactMeasured:0};
   const vids=new Set(d.venues.map(v=>v.id)),eids=new Set(d.events.map(e=>e.id));
   if(vids.size!==d.venues.length||eids.size!==d.events.length)throw Error("duplicate ids "+scope);
   const data={hypeModel:{...madrid.hypeModel,asOf:date},venues:d.venues,events:d.events.map(e=>({...e,venue:e.venueId||e.venue,artists:creditNames(e.artists)}))};
   if(data.hypeModel.version!=="2.0.1")throw Error("unsupported HYPE model");
   for(let i=0;i<d.events.length;i++){
     const e=d.events[i],eid=e.id;
     if(!vids.has(e.venueId||e.venue))throw Error("broken venue "+eid);
     if(!/^\d{4}-\d{2}-\d{2}$/.test(e.date)||new Date(e.date+"T00:00:00Z").toISOString().slice(0,10)!==e.date||e.endDate&&e.endDate<e.date)throw Error("invalid date "+eid);
     if(!isInactive(e)&&!validScore(e.hype)){
       c.missingHypeBefore++;
       const g=gap("HYPE Engine",scope,eid,e.hype==null?"missing_score":"invalid_score","P0","Offline editorial calculation");
       if(g.state!=="blocked"){
         const x=compute(data.events[i],data);
         if(!validNum(x.score)||x.score<0||x.score>100||!validNum(x.coverage)||!validNum(x.measuredCoverage)||x.measuredCoverage<0||x.measuredCoverage>x.coverage||x.coverage>100)throw Error("invalid HYPE "+eid);
         e.hype=x.score;e.hypeCoverage=x.coverage;e.hypeDetails=x;e.hypeHistory=[...(e.hypeHistory||[]),{date,score:x.score,coverage:x.coverage,measuredCoverage:x.measuredCoverage,version:x.version,stage:x.stage}];
         repair(g,{model:x.version,score:x.score,coverage:x.coverage,measuredCoverage:x.measuredCoverage,source:e.source||null});
       }
     }
     if(!isInactive(e)&&!validScore(e.hype))c.missingHypeAfter++;
     // Unrepaired invalid scores remain visible in the pending gap count.
     if(![e.source,e.ticket].some(sourceOK))gap("Source Intelligence",scope,eid,e.source!=null||e.ticket!=null?"invalid_source":"missing_source","P0","Structurally valid public HTTPS source needed");
     const priceGap=priceState(e);if(priceGap){c.missingPrice++;gap("Ticket Intelligence",scope,eid,priceGap,"P1","Public numeric non-negative price and currency required");}
     if(!populated(e.promoter)&&!populated(e.promoterId)&&!populated(e.promoters)){c.missingPromoter++;gap("Promoter & Label Intelligence",scope,eid,"promoter_unknown","P1","Organizer role must be confirmed");}
     if(!creditNames(e.artists).length&&!creditNames(e.artistIds).length){c.missingCredits++;gap("Global Artist Intelligence",scope,eid,"credits_unknown","P1","Verified lineup required");}
     if(!e.music?.ids?.length&&!populated(e.genre))gap("City Intelligence",scope,eid,"music_unclassified","P1","Classification evidence needed");
     if(!populated(e.poster))gap("City Intelligence",scope,eid,"poster_unknown","P2","Public artwork link needed");
     if(measuredScore(e,date)!==null)c.impactMeasured++;
     if(!isInactive(e)&&(e.endDate||e.date)<date){
       if(measuredScore(e,date)===null)gap("IMPACT Engine",scope,eid,"completion_and_evidence_review",(e.endDate||e.date)>=new Date(Date.parse(date+"T00:00:00Z")-7*86400000).toISOString().slice(0,10)?"P0":"P2","Date alone cannot prove completion; local end time and observations required");
       if(!documentedHistory(e,date))gap("Historical Recovery",scope,eid,"history_unverified","P2","Historical evidence required");
     }
   }
   for(const v of d.venues){
     if(!coords(v.lat,v.lon)){
       c.missingCoordinatesBefore++;
       const g=gap("Venue Intelligence",scope,v.id,v.lat==null||v.lon==null?"coordinates_unknown":"coordinates_invalid","P1","Verified coordinate pair required");
       const n=v.coordinates;
       // Fill only absent fields from an existing sourced, complete coordinate pair. Never overwrite conflicting fields.
       if(g.state!=="blocked"&&n&&coords(n.lat,n.lon)&&sourceOK(n.source)&&(v.lat==null||v.lat===n.lat)&&(v.lon==null||v.lon===n.lon)){
         v.lat=n.lat;v.lon=n.lon;repair(g,{source:n.source,lat:n.lat,lon:n.lon,method:"existing_sourced_nested_pair"});
       }
     }
     if(!coords(v.lat,v.lon))c.missingCoordinatesAfter++;
     if(!populated(v.address)&&!populated(v.addressCandidate?.verifiedAddress))gap("Venue Intelligence",scope,v.id,"address_unknown","P1","Official address required");
   }
   for(const [key,process] of [["radar","Cultural Radar"],["promoters","Promoter & Label Intelligence"],["labels","Promoter & Label Intelligence"],["artists","Global Artist Intelligence"]]){
     if(!d[key]?.length)gap(process,scope,key,"empty_collection","P2","Research verified records");
   }
 }
 for(const g of issues.values())if(!active.has(g.id)&&g.state!=="closed"){
   if(g.state!=="source_validated_publication_pending"){g.state="not_redetected_review_pending";g.blocker="Verify source and publication before closure";}
 }
 const ledger={schemaVersion:2,policy:"Persistent semantic identity; actual attempts only; publication evidence required for closure; max three automatic attempts.",updatedAt:now,issues:[...issues.values()].sort((a,b)=>a.priority.localeCompare(b.priority)||a.id.localeCompare(b.id))};
 return {ledger,counts,changes};
}
module.exports={run,coords,creditNames,priceState};
if(require.main===module){
 const fs=require("node:fs"),path=require("node:path"),compute=require("../hype-engine.js"),args=process.argv.slice(2);
 if(args.length!==2)throw Error("Usage: node scripts/master_recovery.js <source-root> <output-dir>");
 const [root,out]=args;fs.mkdirSync(out,{recursive:true});const read=p=>JSON.parse(fs.readFileSync(path.join(root,p),"utf8"));
 const m=read("agenda.json"),w=read("catalog/world-events.json"),old=read("catalog/recovery-ledger.json");
 const result=run(m,w,old,compute,new Date().toISOString());
 for(const [name,value] of [["agenda.json",m],["world-events.json",w],["recovery-ledger.json",result.ledger],["master-recovery-report.json",{counts:result.counts,changes:result.changes}]])fs.writeFileSync(path.join(out,name),JSON.stringify(value));
 console.log(JSON.stringify({counts:result.counts,changes:result.changes.length,issues:result.ledger.issues.length}));
}