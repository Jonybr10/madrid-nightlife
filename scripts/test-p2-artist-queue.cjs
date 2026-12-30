"use strict";
const assert=require("node:assert/strict");
const {buildQueue}=require("./artist_research_queue.cjs");
const q=buildQueue({artists:[{id:"a",name:"A"},{id:"ocr",isCandidate:true}]},{artists:[{id:"a"},{id:"b"}]},{rows:[{id:"a",status:"Revisión parcial",newRelations:2},{id:"old",status:"Pendiente"}]},"2026-12-11T18:00:00Z");
assert.equal(q.totalArtists,2);
assert.equal(q.reviewedArtists,0);
assert.equal(q.rows[0].status,"Revisión parcial");
assert.equal(q.rows[0].newRelations,2);
assert.equal(q.rows[1].status,"Pendiente");
assert.equal(q.retiredRows[0].id,"old");
assert.equal(q.activeWorkers,null);
assert.equal(q.eta,null);
console.log("8 artist queue regression assertions passed");

const {build}=require("./artist_identity.js");
const now="2026-12-11T18:00:00Z",m={artists:[{id:"a",name:"A"}],events:[{id:"e",artistIds:"a",date:"2026-12-10"}]},w={artists:[],events:[]};
for(const patch of [{evidence:[]},{evidence:["not verified"]},{evidence:["https://127.0.0.1/"]},{checkedAt:"2026-12-12"},{checkedAt:"2026-11-31"}]){
 const bad={rows:[{id:"a",status:"Revisión completa",checkedAt:"2026-12-10",evidence:["https://example.test/review"],...patch}]};
 assert.equal(buildQueue(m,w,bad,now).reviewedArtists,0);
 const index=build(m,w,{groups:[]},bad,now);
 assert.equal(index.rows[0].lastCompleteAt,null);
 assert.equal(index.rows[0].status,"Revisión parcial");
 assert.deepEqual(index.rows[0].eventIds,["e"]);
}
const valid={rows:[{id:"a",status:"Revisión completa",checkedAt:"2026-12-10",evidence:["https://example.test/review"]}]};
assert.equal(buildQueue(m,w,valid,now).reviewedArtists,1);
assert.equal(build(m,w,{groups:[]},valid,now).rows[0].lastCompleteAt,"2026-12-10");
assert.throws(()=>build(m,w,{groups:[{status:"verified_same_identity",ids:["a"],canonicalId:"a",evidence:["https://example.test/review","https://example.test/review"]}]},valid,now),/Unverified/);
console.log("23 artist evidence and identity assertions passed");

const group={status:"verified_same_identity",ids:["a"],canonicalId:"a",evidence:["https://example.test/review","https://example.test/artist"]};
assert.throws(()=>build(m,w,{groups:[group,group]},valid,now),/overlapping/);
console.log("1 overlap regression assertion passed");
