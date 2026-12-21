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
function selfTest(){
 const assert=require("node:assert/strict");
 const now=Date.parse("2026-11-30T12:30:00Z");
 const good={authorizedEUR:0,operation:"pages",paidDependency:false,publicRepo:true,runner:"ubuntu-latest",spendBlocked:true,checkedAt:new Date(now).toISOString(),storageUsedBytes:0,storageLimitBytes:500000000,projectedArtifactBytes:3000000,workflowReviewed:true};
 assert.equal(evaluate(good,now).eligible,true);
 for(const patch of [{runner:"paid"},{spendBlocked:false},{checkedAt:null},{storageUsedBytes:null},{projectedArtifactBytes:450000000},{paidDependency:true},{workflowReviewed:false},{authorizedEUR:1},{operation:"api"}]) assert.equal(evaluate({...good,...patch},now).eligible,false);
 assert.equal(evaluate({authorizedEUR:0,operation:"offline",paidDependency:false},now).eligible,true);
 console.log("11 policy fixtures passed");
}

const workflowRef="Jonybr10/madrid-nightlife/.github/workflows/pages.yml@refs/heads/main";
const ownKeys=["schemaVersion","purpose","repository","workflowRef","runNumber","sha","checkedAt","authorizedEUR","paidDependency","publicRepo","runner","spendBlocked","storageUsedBytes","storageLimitBytes","workflowReviewed","evidenceId"];
function evaluateDeployment(raw, context, now=Date.now()) {
  let p;
  try { p=JSON.parse(raw); } catch { return {eligible:false,reasons:["missing_or_invalid_attestation"]}; }
  if(!p||Array.isArray(p)||typeof p!=="object"||Object.keys(p).length!==ownKeys.length||
     !ownKeys.every(k=>Object.hasOwn(p,k))) return {eligible:false,reasons:["invalid_attestation_schema"]};
  if(p.schemaVersion!==2||p.purpose!=="real-pages-deployment"||
     context.eventName!=="workflow_dispatch"||context.runAttempt!=="1"||
     context.workflowRef!==workflowRef||p.workflowRef!==workflowRef||
     typeof context.runNumber!=="string"||!/^[1-9]\d{0,14}$/.test(context.runNumber)||
     p.runNumber!==context.runNumber||
     p.evidenceId!==context.evidenceId||
     p.repository!=="Jonybr10/madrid-nightlife"||p.repository!==context.repository||
     !/^[0-9a-f]{40}$/.test(context.sha||"")||p.sha!==context.sha||
     !/^[A-Za-z0-9][A-Za-z0-9._:-]{7,127}$/.test(p.evidenceId)||typeof p.evidenceId!=="string"||
     typeof p.checkedAt!=="string"||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/.test(p.checkedAt)||
     !Number.isFinite(Date.parse(p.checkedAt))||new Date(p.checkedAt).toISOString()!==p.checkedAt||
     !Number.isSafeInteger(p.storageUsedBytes)||!Number.isSafeInteger(p.storageLimitBytes)||
     !Number.isSafeInteger(context.artifactBytes)||context.artifactBytes<=0)
    return {eligible:false,reasons:["invalid_attestation_fields_or_context"]};
  return evaluate({...p,operation:"pages",projectedArtifactBytes:context.artifactBytes},now);
}
module.exports.evaluateDeployment=evaluateDeployment;
if(require.main===module){
  const args=process.argv.slice(2);
  if(args.length===1&&args[0]==="--self-test")selfTest();
  else if(args.length===2&&args[0]==="--deployment"&&/^[1-9]\d*$/.test(args[1])){
    const result=evaluateDeployment(process.env.AAA_PAGES_ZERO_COST_ATTESTATION,{
      repository:process.env.GITHUB_REPOSITORY,sha:process.env.GITHUB_SHA,artifactBytes:Number(args[1]),
      eventName:process.env.GITHUB_EVENT_NAME,runAttempt:process.env.GITHUB_RUN_ATTEMPT,
      workflowRef:process.env.GITHUB_WORKFLOW_REF,runNumber:process.env.GITHUB_RUN_NUMBER,
      evidenceId:process.env.AAA_PAGES_DISPATCH_EVIDENCE_ID
    });
    if(!result.eligible){console.error("Pages blocked: "+result.reasons.join(", "));process.exitCode=1;}
    else console.log("Pages cost evidence accepted for the current repository, SHA and artifact.");
  }else{console.error("Usage: zero_cost_guard.js --self-test | --deployment <artifact-bytes>");process.exitCode=2;}
}
