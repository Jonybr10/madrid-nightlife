"use strict";
// Offline policy evaluator. Inputs must come from verified observations, never inferred billing.
function evaluate(p, now=Date.now()) {
 const reasons=[];
 if(p.authorizedEUR!==0) reasons.push("budget_not_zero");
 if(p.operation!=="offline" && p.operation!=="pages") reasons.push("operation_not_allowlisted");
 if(p.paidDependency!==false) reasons.push("paid_dependency_unknown_or_present");
 if(p.operation==="pages"){
  if(p.publicRepo!==true || p.runner!=="ubuntu-latest") reasons.push("runner_not_verified");
  if(p.spendBlocked!==true) reasons.push("spend_block_not_verified");
  const t=Date.parse(p.checkedAt);
  if(!Number.isFinite(t)||t>now||now-t>86400000) reasons.push("evidence_stale");
  if(!Number.isFinite(p.storageUsedBytes)||p.storageUsedBytes<0||!Number.isFinite(p.storageLimitBytes)||p.storageLimitBytes<=0||!Number.isFinite(p.projectedArtifactBytes)||p.projectedArtifactBytes<0) reasons.push("storage_unknown");
  else if(p.storageUsedBytes+p.projectedArtifactBytes>=p.storageLimitBytes*0.8) reasons.push("storage_headroom_insufficient");
  if(p.workflowReviewed!==true) reasons.push("workflow_not_reviewed");
 }
 return {eligible:reasons.length===0,reasons};
}
module.exports={evaluate};
if(require.main===module){
 const assert=require("node:assert/strict");
 const now=Date.parse("2026-11-30T12:30:00Z");
 const good={authorizedEUR:0,operation:"pages",paidDependency:false,publicRepo:true,runner:"ubuntu-latest",spendBlocked:true,checkedAt:new Date(now).toISOString(),storageUsedBytes:0,storageLimitBytes:500000000,projectedArtifactBytes:3000000,workflowReviewed:true};
 assert.equal(evaluate(good,now).eligible,true);
 for(const patch of [{runner:"paid"},{spendBlocked:false},{checkedAt:null},{storageUsedBytes:null},{projectedArtifactBytes:450000000},{paidDependency:true},{workflowReviewed:false},{authorizedEUR:1},{operation:"api"}]) assert.equal(evaluate({...good,...patch},now).eligible,false);
 assert.equal(evaluate({authorizedEUR:0,operation:"offline",paidDependency:false},now).eligible,true);
 console.log("11 policy fixtures passed");
}
