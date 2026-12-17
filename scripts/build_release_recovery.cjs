"use strict";
// Deterministic reconciliation for the public staging artifact only.
// Never writes to canonical catalogs or closes an incident based on a build.
const fs=require("node:fs"), path=require("node:path"), {run,coords}=require("./master_recovery.js"), compute=require("../hype-engine.js");
const read=p=>JSON.parse(fs.readFileSync(p,"utf8"));
const present=x=>typeof x==="string"&&x.trim()&&!/^(por verificar|por confirmar|pendiente|desconocido|unknown|n\/a|tbc|tba|dirección pendiente de contraste)$/i.test(x.trim());
function reconcile(ledger,madrid,world){
 const items=new Map();
 for(const [scope,data] of [["madrid",madrid],["world",world]])for(const v of data.venues)items.set(scope+":"+v.id,v);
 let reconciled=0;
 for(const g of ledger.issues){
  if(g.process!=="Venue Intelligence"||g.state==="closed"||g.state==="source_validated_publication_pending")continue;
  const v=items.get(g.scope+":"+g.entityId);if(!v)continue;
  const isCoords=["coordinates_unknown","coordinates_invalid"].includes(g.reason);
  const isAddress=g.reason==="address_unknown";
  if(!isCoords&&!isAddress)continue;
  if(isCoords&&!coords(v.lat,v.lon)||isAddress&&!present(v.address))continue;
  const evidence=(v.recoveryEvidence||[]).findLast(e=>e&&Array.isArray(e.fields)&&Array.isArray(e.sources)&&e.sources.some(s=>typeof s==="string"&&/^https:\/\//.test(s))&&(isCoords?e.fields.includes("lat")&&e.fields.includes("lon"):e.fields.includes("address")));
  if(!evidence)continue;
  g.state="source_validated_publication_pending";g.nextAttempt=null;g.blocker="Verify the served catalog before closing";
  g.evidence={method:"sourced_catalog_reconciliation",catalogEvidence:evidence,...(isCoords?{lat:v.lat,lon:v.lon}:{address:v.address})};
  // Research occurred before the build. Do not increment attempt count on deterministic rebuild.
  reconciled++;
 }
 return reconciled;
}
function build(root,now){
 const m=read(path.join(root,"agenda.json")), w=read(path.join(root,"catalog/world-events.json")), previous=read(path.join(root,"catalog/recovery-ledger.json"));
 const result=run(m,w,previous,compute,now);
 const reconciled=reconcile(result.ledger,m,w);
 for(const [p,value] of [["agenda.json",m],["catalog/world-events.json",w],["catalog/recovery-ledger.json",result.ledger],["catalog/current-recovery.json",{schemaVersion:1,generatedAt:now,commit:process.env.GITHUB_SHA||null,counts:result.counts,deterministicRepairs:result.changes.length,reconciled,closedByBuild:0,ledgerStates:result.ledger.issues.reduce((o,g)=>(o[g.state]=(o[g.state]||0)+1,o),{})}]])fs.writeFileSync(path.join(root,p),JSON.stringify(value));
 console.log(JSON.stringify({counts:result.counts,deterministicRepairs:result.changes.length,reconciled,closedByBuild:0}));
}
module.exports={reconcile,build};
if(require.main===module)build(process.argv[2]||"_site",new Date().toISOString());
