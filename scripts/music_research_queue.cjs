"use strict";
function buildMusicQueue(m,w,music,now){
 const profiles=new Map();
 for(const d of [m,w])for(const a of d.artists||[])if(typeof a.id==="string"&&a.id.trim()&&!a.isCandidate)profiles.set(a.id,a);
 const linked=new Map((music.artists||[]).filter(a=>a.catalogArtistId&&a.evidenceId&&(music.evidence||[]).some(e=>e.id===a.evidenceId)).map(a=>[a.catalogArtistId,a.id]));
 const rows=[...profiles].map(([id,a])=>({id:"music-catalog:"+id,catalogArtistId:id,name:a.name||id,musicArtistId:linked.get(id)||null,status:"pending",kind:linked.has(id)?"set-and-track-research":"identity-and-set-research"})).sort((a,b)=>a.id.localeCompare(b.id));
 return {generatedAt:now,totalProfiles:rows.length,linkedProfiles:rows.filter(r=>r.musicArtistId).length,rows,existingResearchQueue:music.researchQueue||[],policy:"No name-only identity promotion; manual source review; no automatic external requests."};
}
module.exports={buildMusicQueue};
if(require.main===module){const fs=require("node:fs"),[m,w,music,out]=process.argv.slice(2);if(!out)throw Error("usage: music_research_queue.cjs madrid world music output");const read=p=>JSON.parse(fs.readFileSync(p,"utf8"));fs.writeFileSync(out,JSON.stringify(buildMusicQueue(read(m),read(w),read(music),new Date().toISOString()),null,2));}
