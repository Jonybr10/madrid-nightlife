"use strict";
const vm=require("node:vm"),fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict");
const html=fs.readFileSync(path.join(__dirname,"..","index.html"),"utf8"),world=fs.readFileSync(path.join(__dirname,"..","worldwide.js"),"utf8");
const line=html.split("\n").find(x=>x.startsWith('$("share").onclick='));
assert(line&&html.includes('id="share-status" role="status"'),"share feedback status missing");
async function run(navigator){const els={share:{disabled:false}, "share-status":{textContent:""}};const context=vm.createContext({$:id=>els[id],navigator,geo:{title:"Synthetic city"},location:{href:"https://example.invalid/fixture"}});vm.runInContext(line,context);await els.share.onclick();assert.equal(els.share.disabled,false);return els["share-status"].textContent}
(async()=>{
 assert.match(await run({share:async()=>{}}),/Compartición finalizada/);
 assert.match(await run({share:async()=>{throw{name:"AbortError"}}}),/cancelada/);
 assert.match(await run({share:async()=>{throw Error("fixture")}}),/No se pudo compartir/);
 let copied=null;assert.match(await run({clipboard:{writeText:async s=>{copied=s}}}),/Enlace copiado/);assert.equal(copied,"https://example.invalid/fixture");
 assert.match(await run({clipboard:{writeText:async()=>{throw Error("denied")}}}),/No se pudo compartir/);
 assert.match(await run({}),/No se pudo compartir/);
 assert.ok(world.includes('id="aaaprefs" aria-expanded="false" aria-controls="aaaprivacy"')&&world.includes('id="aaascopehint" role="status" aria-live="polite"'));
 assert.ok(world.includes('setAttribute("aria-expanded",String(!panel.hidden))'));
 console.log("PASS 8/8 synthetic share/preferences feedback checks. No external sharing, clipboard writes or location requests performed.");
})().catch(e=>{console.error(e);process.exitCode=1});

