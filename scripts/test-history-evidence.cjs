"use strict";
const assert=require("node:assert/strict");
const {documentedHistory,historyEvidenceState,buildImpact,sourceOK}=require("./impact_schedule.js");
const {run}=require("./master_recovery.js");
const now="2026-12-27T00:00:00Z", date=now.slice(0,10);
const base={id:"e",date:"2026-12-20",endDate:"2026-12-20",endTime:"05:00",timeZone:"Europe/Madrid",venue:"v",hype:50};
const held={status:"held",source:"https://example.test/recap",checkedAt:"2026-12-21"};
let count=0;
for(const [extra, expected] of [
 [{history:held},true],
 [{historyStatus:"held"},false],
 [{historyStatus:"past_listing_not_confirmed_held"},false],
 [{history:{...held,status:"announced"}},false],
 [{history:{...held,source:"https://"}},false],
 [{history:{...held,source:"https://user:pass@example.test/"}},false],
 [{history:{...held,checkedAt:"2026-12-20"}},false],
 [{history:{...held,checkedAt:"2026-12-28"}},false],
 [{history:{...held,checkedAt:"2026-11-31"}},false],
 [{history:{...held,publishedAt:"2026-12-19"}},false],
 [{history:{...held,publishedAt:"2026-12-20"}},false],
 [{history:{...held,publishedAt:"2026-12-22"}},false],
 [{history:{...held,publishedAt:"2026-11-31"}},false],
 [{history:{...held,publishedAt:""}},false],
 [{history:{...held,publishedAt:null}},true],
 [{history:{...held,publishedAt:"2026-12-21"}},true],
]) {
 const e={...base,...extra};
 assert.equal(documentedHistory(e,date),expected);count++;
 assert.equal(buildImpact({events:[e]},{events:[]},now).queue[0].celebration,expected?"documented":"not_confirmed");count++;
 const result=run({events:[e],venues:[{id:"v"}],hypeModel:{version:"2.0.1"}},{events:[],venues:[]},{issues:[]},()=>{throw Error("do not recalculate valid HYPE")},now);
 assert.equal(result.ledger.issues.some(g=>g.process==="Historical Recovery"&&g.entityId==="e"&&g.reason==="history_unverified"),!expected);count++;
}
assert.equal(historyEvidenceState({...base,history:held},date),"undated_documented_claim");count++;
assert.equal(historyEvidenceState({...base,history:{...held,publishedAt:"2026-12-21"}},date),"dated_post_event_claim");count++;
assert.equal(historyEvidenceState({...base,status:"cancelado",history:held},date),"not_confirmed");count++;
assert.equal(buildImpact({events:[{...base,history:held}]},{events:[]},now).queue[0].celebrationEvidence,"undated_documented_claim");count++;
for(const v of ["https://","https://user:pass@example.test/","https://localhost/"]){
 const e={...base,impact:{reviews:[{day:1,completedAt:"2026-12-22T00:00:00Z",evidence:[v]}]}};
 assert.equal(buildImpact({events:[e]},{events:[]},now).queue[0].status,"overdue");count++;
}
for(const v of ["https://127.0.0.1/","https://server.local/","https://server.localhost/","https://example.test:99999/","https://example.test:0/","https://example..test/","https://-example.test/","https:///example.test/","https://example.test/a b","https://exam\tple.test/","https://example.test\\foo","https://%65xample.test/"]){assert.equal(sourceOK(v),false);count++}
for(const v of ["https://example.test/recap","https://example.test:8443/path","https://ra.co/events/1"]){assert.equal(sourceOK(v),true);count++}
console.log(count+" new assertions passed");
