#!/usr/bin/env node
"use strict";
const fs=require("node:fs");
function audit(d,scope) {
 const errors=[],warnings=[],stats={};const indexes={};
 for(const k of ["artists","events","venues"]){
   if(!Array.isArray(d[k])){errors.push(scope+":"+k+" missing array");indexes[k]=new Map();continue}
   const ids=new Map();let missing=0,duplicates=0;
   for(const x of d[k]){if(!x||typeof x.id!=="string"||!x.id.trim()){missing++;continue}if(ids.has(x.id))duplicates++;else ids.set(x.id,x)}
   indexes[k]=ids;stats[k]=d[k].length;
   if(missing||duplicates)errors.push(scope+":"+k+" missing IDs="+missing+" duplicate IDs="+duplicates);
 }
 const artists=indexes.artists,venues=indexes.venues,events=indexes.events;
 let brokenVenues=0,unresolvedArtistIds=0,nominalCredits=0,missingCoordinates=0,missingDate=0,unscored=0;
 for(const v of venues.values()){const lat=v.lat??v.latitude,lon=v.lng??v.lon??v.longitude;if(!Number.isFinite(lat)||!Number.isFinite(lon)||Math.abs(lat)>90||Math.abs(lon)>180)missingCoordinates++}
 for(const e of events.values()){const venue=e.venueId??e.venue;if(!venue||!venues.has(venue))brokenVenues++;if(!e.date)missingDate++;for(const a of Array.isArray(e.artistIds)?e.artistIds:[])if(!artists.has(a)||artists.get(a).isCandidate)unresolvedArtistIds++;if((e.artists||[]).length&&!(e.artistIds||[]).length)nominalCredits++;if(!Number.isFinite(e.hype)&&!Number.isFinite(e.hype?.score))unscored++}
 if(brokenVenues)errors.push(scope+": broken venue references="+brokenVenues);
 if(missingDate)errors.push(scope+": missing event date="+missingDate);
 if(unresolvedArtistIds)warnings.push(scope+": unresolved/candidate artist ID references="+unresolvedArtistIds);
 Object.assign(stats,{brokenVenues,unresolvedArtistIds,nominalCredits,missingCoordinates,missingDate,hypeShapeUnrecognized:unscored});
 return {scope,stats,errors,warnings};
}
function selfTest(){
 const d={artists:[{id:"a"}],venues:[{id:"v",lat:40,lng:-3}],events:[{id:"e",venue:"v",date:"2026-12-01",artistIds:["a"],hype:70}]};
 const good=audit(d,"fixture");if(good.errors.length||good.stats.nominalCredits||good.stats.missingCoordinates)throw Error("positive fixture failed");
 const invalid=JSON.parse(JSON.stringify(d));invalid.events.push({id:"e",venue:"bad"});invalid.events[0].venue="bad";
 if(audit(invalid,"fixture").errors.length!==2)throw Error("negative fixture failed");
 const candidate=JSON.parse(JSON.stringify(d));candidate.artists[0].isCandidate=true;if(audit(candidate,"fixture").stats.unresolvedArtistIds!==1)throw Error("candidate fixture failed");
 return "3 fixture checks passed";
}
if(require.main===module){if(process.argv.includes("--self-test")){console.log(selfTest());}else{const reports=[];for(const [scope,path] of [["madrid","agenda.json"],["world","catalog/world-events.json"]]){try{reports.push(audit(JSON.parse(fs.readFileSync(path,"utf8")),scope))}catch(e){reports.push({scope,stats:null,errors:["Catalog unreadable: "+e.message],warnings:[]})}}const report={schemaVersion:1,observedAt:new Date().toISOString(),commit:process.env.GITHUB_SHA||null,mode:"read-only",reports,status:reports.some(r=>r.errors.length)?"failed":"passed"};console.log(JSON.stringify(report,null,2));if(report.status==="failed")process.exitCode=1;}}
module.exports={audit,selfTest};
