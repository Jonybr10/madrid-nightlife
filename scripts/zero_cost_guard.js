"use strict";
// Offline policy evaluator. Inputs must come from verified observations, never inferred billing.
function evaluate(p, now=Date.now()) {
 const reasons=[];
 if(!p||typeof p!=="object"||Array.isArray(p)) return {eligible:false,reasons:["invalid_policy_input"]};
 if(p.authorizedEUR!==0) reasons.push("budget_not_zero");
 if(p.operation!=="offline" && p.operation!=="pages") reasons.push("operation_not_allowlisted");
 if(p.paidDependency!==false) reasons.push("paid_dependency_unknown_or_present");
 if(p.operation==="pages"){
  if(p.publicRepo!==true || p.runner!=="ubuntu-latest") reasons.push("runner_not_verified");
  if(p.spendBlocked!==true) reasons.push("spend_block_not_verified");
  const t=Date.parse(p.checkedAt);
  if(!Number.isFinite(now)||!Number.isFinite(t)||t>now||now-t>86400000) reasons.push("evidence_stale");
  if(!Number.isSafeInteger(p.storageUsedBytes)||p.storageUsedBytes<0||!Number.isSafeInteger(p.storageLimitBytes)||p.storageLimitBytes<=0||!Number.isSafeInteger(p.projectedArtifactBytes)||p.projectedArtifactBytes<0) reasons.push("storage_unknown");
  else if(p.storageLimitBytes!==500000000) reasons.push("storage_limit_not_reviewed");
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
 // Exercise exact deployment attestation policy in the existing offline self-test.
 const scope={repository:"Jonybr10/madrid-nightlife",workflowRef,runNumber:"999999",sha:"f".repeat(40),evidenceId:"TEST-FIXTURE-ONLY"};
 const ctx={...scope,eventName:"workflow_dispatch",runAttempt:"1",artifactBytes:10000000};
 const att={...scope,schemaVersion:2,purpose:"real-pages-deployment",checkedAt:new Date(now-60000).toISOString(),authorizedEUR:0,paidDependency:false,publicRepo:true,runner:"ubuntu-latest",spendBlocked:true,storageUsedBytes:2000000,storageLimitBytes:500000000,workflowReviewed:true};
 const raw=JSON.stringify(att), deployment=(p=att,c=ctx,t=now)=>evaluateDeployment(typeof p==="string"?p:JSON.stringify(p),c,t);
 assert.equal(deployment().eligible,true);
 assert.equal(deployment(JSON.stringify(att,null,2)).eligible,true);
 assert.deepEqual(deployment(raw.replace('"authorizedEUR":0','"authorizedEUR":1,"authorizedEUR":0')).reasons,["duplicate_attestation_key"]);
 assert.deepEqual(deployment(raw.replace('"authorizedEUR":0','"authorizedEUR":0,"authoriz\\u0065dEUR":0')).reasons,["duplicate_attestation_key"]);
 assert.ok(deployment({...att,storageLimitBytes:1000000000}).reasons.includes("storage_limit_not_reviewed"));
 assert.ok(deployment(att,{...ctx,runNumber:"999998"}).reasons.includes("run_number_mismatch"));
 assert.ok(deployment(att,{...ctx,runAttempt:"2"}).reasons.includes("manual_first_attempt_required"));
 assert.ok(deployment({...att,evidenceId:"TEST-REPLAY-ONLY"}).reasons.includes("evidence_id_mismatch"));
 assert.ok(deployment(att,{...ctx,sha:"a".repeat(40)}).reasons.includes("sha_mismatch"));
 assert.ok(deployment(att,null).reasons.includes("context_or_clock_invalid"));
 assert.ok(deployment(att,ctx,NaN).reasons.includes("context_or_clock_invalid"));
 assert.ok(deployment({...att,storageUsedBytes:390000000}).reasons.includes("storage_headroom_insufficient"));
 assert.equal(deployment({...att,storageUsedBytes:389999999}).eligible,true);
 console.log("13 exact deployment diagnostics fixtures passed");
}

const workflowRef="Jonybr10/madrid-nightlife/.github/workflows/pages.yml@refs/heads/main";
const ownKeys=["schemaVersion","purpose","repository","workflowRef","runNumber","sha","checkedAt","authorizedEUR","paidDependency","publicRepo","runner","spendBlocked","storageUsedBytes","storageLimitBytes","workflowReviewed","evidenceId"];
// Strict bounded scanner for the existing flat scalar attestation schema.
// JSON.parse alone collapses duplicate keys, making an audit ambiguous.
function decodeFlatAttestation(raw) {
 if(typeof raw!=="string"||raw.length>16384) throw Error("missing_or_invalid_attestation");
 let parsed;
 try{parsed=JSON.parse(raw);}catch{throw Error("missing_or_invalid_attestation");}
 if(!parsed||Array.isArray(parsed)||typeof parsed!=="object")throw Error("invalid_attestation_schema");
 let i=0; const keys=new Set();
 const ws=()=>{while(i<raw.length&&/\s/.test(raw[i]))i++;};
 const entry=/"(?:[^"\\]|\\.)*"\s*:\s*(?:"(?:[^"\\]|\\.)*"|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?|true|false|null)/gy;
 const keyToken=/^"(?:[^"\\]|\\.)*"/;
 ws();if(raw[i++]!=="{")throw Error("invalid_attestation_schema");ws();
 if(raw[i]!=="}")while(true) {
  entry.lastIndex=i; const match=entry.exec(raw);
  if(!match)throw Error("invalid_attestation_schema");
  const key=JSON.parse(keyToken.exec(match[0])[0]);
  if(keys.has(key))throw Error("duplicate_attestation_key"); keys.add(key);
  i=entry.lastIndex;ws();
  if(raw[i]==="}")break;
  if(raw[i++]!==",")throw Error("invalid_attestation_schema");ws();
 }
 if(raw[i++]!=="}")throw Error("invalid_attestation_schema");ws();
 if(i!==raw.length||keys.size!==Object.keys(parsed).length)throw Error("invalid_attestation_schema");
 return parsed;
}
function evaluateDeployment(raw, context, now=Date.now()) {
  let p;
  try { p=decodeFlatAttestation(raw); } catch(e) { return {eligible:false,reasons:[e.message]}; }
  if(!context||Array.isArray(context)||typeof context!=="object"||!Number.isFinite(now))return {eligible:false,reasons:["invalid_attestation_fields_or_context","context_or_clock_invalid"]};
  if(Object.keys(p).length!==ownKeys.length||
     !ownKeys.every(k=>Object.hasOwn(p,k))) return {eligible:false,reasons:["invalid_attestation_schema"]};
  const reasons=[];
  const fail=(value,reason)=>{if(!value)reasons.push(reason);};
  fail(p.schemaVersion===2&&p.purpose==="real-pages-deployment","schema_version_or_purpose");
  fail(context.eventName==="workflow_dispatch"&&context.runAttempt==="1","manual_first_attempt_required");
  fail(context.workflowRef===workflowRef&&p.workflowRef===workflowRef,"workflow_ref_mismatch");
  fail(typeof context.runNumber==="string"&&/^[1-9]\d{0,14}$/.test(context.runNumber)&&p.runNumber===context.runNumber,"run_number_mismatch");
  fail(typeof p.evidenceId==="string"&&/^[A-Za-z0-9][A-Za-z0-9._:-]{7,127}$/.test(p.evidenceId)&&p.evidenceId===context.evidenceId,"evidence_id_mismatch");
  fail(p.repository==="Jonybr10/madrid-nightlife"&&p.repository===context.repository,"repository_mismatch");
  fail(typeof context.sha==="string"&&/^[0-9a-f]{40}$/.test(context.sha)&&p.sha===context.sha,"sha_mismatch");
  fail(typeof p.checkedAt==="string"&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/.test(p.checkedAt)&&Number.isFinite(Date.parse(p.checkedAt))&&new Date(p.checkedAt).toISOString()===p.checkedAt,"checked_at_invalid");
  fail(Number.isSafeInteger(p.storageUsedBytes)&&Number.isSafeInteger(p.storageLimitBytes)&&Number.isSafeInteger(context.artifactBytes)&&context.artifactBytes>0,"storage_or_artifact_invalid");
  if(reasons.length)return {eligible:false,reasons:["invalid_attestation_fields_or_context",...reasons]};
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
    else console.log("Pages cost evidence accepted for this run, repository, SHA and artifact. Individual billing is not certified by this guard.");
  }else{console.error("Usage: zero_cost_guard.js --self-test | --deployment <artifact-bytes>");process.exitCode=2;}
}
