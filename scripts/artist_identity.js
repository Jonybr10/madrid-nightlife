"use strict";
const {sourceOK}=require("./impact_schedule.js");
const {reviewEvidenceValid,safeReviewStatus}=require("./artist_research_queue.cjs");
const idsOf=value=>(typeof value==="string"?[value]:Array.isArray(value)?value:[]).filter(x=>typeof x==="string"&&x.trim());

function build(m,w,crosswalk,previous,now){
 const profiles=new Map(),events=new Map(),direct=new Map(),identity=new Map(),review=new Map();
 for(const d of [m,w])for(const p of d.artists||[]){if(!p.id||p.isCandidate)continue;const old=profiles.get(p.id);if(old&&old.name!==p.name)throw Error("Conflicting profile "+p.id);profiles.set(p.id,{...old,...p});identity.set(p.id,p.id);}
 const assigned=new Set();for(const g of crosswalk.groups){if(g.status!=="verified_same_identity"||!Array.isArray(g.evidence)||new Set(g.evidence.filter(sourceOK)).size<2||!Array.isArray(g.ids)||new Set(g.ids).size!==g.ids.length||!g.ids.includes(g.canonicalId))throw Error("Unverified identity group");for(const id of g.ids){if(!profiles.has(id)||assigned.has(id))throw Error("Unknown or overlapping identity "+id);assigned.add(id);identity.set(id,g.canonicalId);}}
 for(const d of [m,w])for(const e of d.events){if(events.has(e.id))throw Error("Duplicate event "+e.id);events.set(e.id,e);for(const id of new Set(idsOf(e.artistIds))){if(!profiles.has(id))throw Error("Missing explicit artist "+id);if(!direct.has(id))direct.set(id,new Set());direct.get(id).add(e.id);}}
 for(const p of previous.rows||[])review.set(p.id,p);
 const rows=[],byArtist={};let extra=0;
 for(const [id,p] of profiles){const canonical=identity.get(id),ids=[...identity].filter(x=>x[1]===canonical).map(x=>x[0]),union=new Set(ids.flatMap(x=>[...(direct.get(x)||[])]));const sorted=[...union].sort((a,b)=>events.get(a).date.localeCompare(events.get(b).date)||a.localeCompare(b));byArtist[id]=sorted;extra+=sorted.filter(x=>!direct.get(id)?.has(x)).length;if(id!==canonical)continue;
  const r=review.get(id),last=reviewEvidenceValid(r,now)?r.checkedAt:null;const next=last?new Date(Date.parse(last)+7*86400000).toISOString():null;rows.push({id,name:p.name,profileIds:ids,source:p.source||null,status:safeReviewStatus(r,now),reviewEvidenceValid:reviewEvidenceValid(r,now),declaredStatus:r?.status||"Pendiente",checkedAt:r?.checkedAt||null,lastCompleteAt:last,nextReviewAt:next,eventIds:sorted,pastAnnouncements:sorted.filter(x=>events.get(x).date<now.slice(0,10)).length,futureAnnouncements:sorted.filter(x=>events.get(x).date>=now.slice(0,10)).length});}
 rows.sort((a,b)=>String(a.lastCompleteAt||"").localeCompare(String(b.lastCompleteAt||""))||a.id.localeCompare(b.id));
 return {schemaVersion:1,updatedAt:now,profileIds:profiles.size,identityGroups:rows.length,extraAliasIndexEntries:extra,byArtist,rows,policy:"No name-only merge; shared identity edges are index entries, not additional performances. Past/future based on date, not confirmation."};
}
function applyGraph(graph,index){
 const byId=new Map(graph.events.map(e=>[e.id,e]));for(const p of graph.artists){const ids=index.byArtist[p.id];if(!ids)continue;for(const id of ids)if(!byId.has(id))throw Error("Graph event missing "+id);p.eventIds=[...new Set([...(p.eventIds||[]),...ids])].sort((a,b)=>byId.get(a).date.localeCompare(byId.get(b).date)||a.localeCompare(b));graph.byArtist[p.id]=p.eventIds;}
 graph.stats.aliasIndexEntries=index.extraAliasIndexEntries;graph.stats.profilesWithoutIndexedEvents=graph.artists.filter(p=>!p.eventIds.length).length;graph.identityGroups=index.rows.filter(r=>r.profileIds.length>1).map(r=>({canonicalId:r.id,profileIds:r.profileIds}));return graph;
}
module.exports={build,applyGraph};
if(require.main===module){const fs=require("node:fs");const read=p=>JSON.parse(fs.readFileSync(p,"utf8"));const [m,w,c,p,graph,indexPath]=process.argv.slice(2);if(!graph||!indexPath)throw Error("usage: artist_identity.js madrid world crosswalk progress graph indexPath");const path=require("node:path");if(new Set([m,w,c,p,graph,indexPath].map(x=>path.resolve(x))).size!==6)throw Error("Inputs and outputs must be distinct");const index=build(read(m),read(w),read(c),read(p),new Date().toISOString());const linked=applyGraph(read(graph),index);fs.writeFileSync(graph,JSON.stringify(linked));fs.writeFileSync(indexPath,JSON.stringify(index));}