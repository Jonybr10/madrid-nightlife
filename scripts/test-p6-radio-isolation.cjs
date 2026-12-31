"use strict";
// Structural/VM test only: no browser navigation, iframe loads, media,
 // external script execution, Auth calls or session contents.
const fs=require("node:fs"),path=require("node:path"),vm=require("node:vm"),crypto=require("node:crypto"),assert=require("node:assert/strict");
const {test}=require("node:test");
const html=fs.readFileSync(path.join(__dirname,"..","index.html"),"utf8");
const scripts=[...html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script\s*>/gi)];
const radio=scripts.find(s=>s[2].includes("function AAASoundtrack()"))?.[2];
assert(radio,"radio source missing");
function fixture(saved){
 const ids=["aaa-radio","aaa-radio-panel","aaa-radio-audio","aaa-radio-video","aaa-radio-enable","aaa-radio-next","aaa-radio-list","aaa-radio-toggle","aaa-radio-off","aaa-radio-status"];
 const els=new Map(),created=[],head=[],listeners=new Map();let storageReads=0,storageWrites=0,fetches=0,sessionReads=0;
 function el(tag,id){
  const classes=new Set(),attrs=new Map();
  return {tag,id,hidden:["aaa-radio-panel","aaa-radio-video","aaa-radio-next","aaa-radio-list","aaa-radio-toggle","aaa-radio-off"].includes(id),
   children:[],disabled:["aaa-radio-next","aaa-radio-list"].includes(id),textContent:"",attrs,classes,
   classList:{add:(...x)=>x.forEach(k=>classes.add(k)),remove:(...x)=>x.forEach(k=>classes.delete(k)),toggle(k,on){if(on)classes.add(k);else classes.delete(k)}},
   focus(){doc.activeElement=this},setAttribute:(k,v)=>attrs.set(k,v),replaceChildren(...nodes){this.children=nodes}
  };
 }
 for(const id of ids)els.set(id,el("div",id));
 const doc={hidden:false,getElementById:id=>els.get(id),createElement(tag){const n=el(tag);created.push(n);return n},
   head:{append(...nodes){head.push(...nodes)}},addEventListener:(type,fn)=>listeners.set(type,fn)};
 const window={};
 vm.runInNewContext(radio,{document:doc,window,Math,setTimeout:()=>0,clearTimeout(){},
  localStorage:{getItem(){storageReads++;return saved},setItem(){storageWrites++},removeItem(){storageWrites++}},
  sessionStorage:{getItem(){sessionReads++;throw Error("Session storage forbidden")}},
  fetch(){fetches++;throw Error("No fetch")}}, {timeout:1000});
 const get=id=>els.get("aaa-radio"+(id?"-"+id:""));
 return {get,created,head,doc,visibility(){listeners.get("visibilitychange")?.()},stats:()=>({storageReads,storageWrites,fetches,sessionReads})};
}
test("public index CSP permits exact first-party inline sources and only existing media frame origins",()=>{
 const csp=html.match(/<meta\b[^>]*http-equiv=["']Content-Security-Policy["'][^>]*content="([^"]*)"[^>]*>/i);
 assert(csp,"No index CSP");assert(csp.index<html.indexOf("<script"),"CSP must precede scripts");
 const dirs=new Map(csp[1].split(";").map(x=>x.trim()).filter(Boolean).map(x=>{const [key,...v]=x.split(/\s+/);return [key,v]}));
 const inline=scripts.filter(x=>!(/\bsrc\s*=/i.test(x[1]))).map(x=>"'sha256-"+crypto.createHash("sha256").update(x[2]).digest("base64")+"'");
 assert.deepEqual(dirs.get("script-src"),["'self'",...inline]);
 assert.deepEqual(dirs.get("script-src-attr"),["'none'"]);
 assert.deepEqual(dirs.get("frame-src"),["https://open.spotify.com","https://www.youtube-nocookie.com"]);
 assert.deepEqual(dirs.get("object-src"),["'none'"]);assert.deepEqual(dirs.get("base-uri"),["'none'"]);
 for(const s of scripts){const src=s[1].match(/\bsrc\s*=\s*["']([^"']+)["']/i);if(src)assert(!/^(?:[a-z][a-z0-9+.-]*:|\/\/)/i.test(src[1]),"top-level external script")}
 assert(!/iframe-api|onSpotifyIframeApiReady|createController/.test(radio),"external top-level Spotify SDK retained");
});
test("legacy stored opt-in causes no automatic script or frame load",()=>{
 const f=fixture("1");assert.deepEqual(f.created,[]);assert.deepEqual(f.head,[]);assert.equal(f.get("panel").hidden,true);
 assert.deepEqual(f.stats(),{storageReads:0,storageWrites:0,fetches:0,sessionReads:0});
});
test("explicit control opens only an isolated existing cross-origin frame; no top-level execution",()=>{
 const f=fixture(null);f.get("enable").onclick();
 assert.equal(f.head.length,0);assert.equal(f.created.length,1);const frame=f.get("audio").children[0];
 assert.equal(frame.tag,"iframe");const url=new URL(frame.src);assert.equal(url.origin,"https://open.spotify.com");assert.match(url.pathname,/^\/embed\/(track|playlist)\/[A-Za-z0-9]+$/);
 assert(!/autoplay|clipboard-write/.test(frame.attrs.get("allow")||""));
 assert.equal(f.get("panel").hidden,false);assert.equal(f.get("next").disabled,false);assert.equal(f.get("list").disabled,false);
 assert.equal(f.get("").classes.has("is-playing"),false);
 assert.deepEqual(f.stats(),{storageReads:0,storageWrites:0,fetches:0,sessionReads:0});
});
test("explicit next, list, video and hide video replace exactly one frame without a script",()=>{
 const f=fixture("1");f.get("enable").onclick();const initial=f.get("audio").children[0];
 f.get("next").onclick();assert.notEqual(f.get("audio").children[0],initial);
 f.get("list").onclick();assert.match(new URL(f.get("audio").children[0].src).pathname,/^\/embed\/playlist\//);
 f.get("toggle").onclick();assert.equal(f.get("audio").children.length,0);assert.equal(f.get("video").children.length,1);
 assert.equal(new URL(f.get("video").children[0].src).origin,"https://www.youtube-nocookie.com");
 f.get("toggle").onclick();assert.equal(f.get("video").children.length,0);assert.equal(f.get("audio").children.length,1);
 assert(f.created.every(x=>x.tag==="iframe"));assert.equal(f.head.length,0);
});
test("hidden tab/off removes frames, and visibility restoration never reconnects automatically",()=>{
 const f=fixture("1");f.get("enable").onclick();f.doc.hidden=true;f.visibility();assert.equal(f.get("audio").children.length,0);assert.equal(f.get("video").children.length,0);assert.equal(f.get("panel").hidden,true);
 const count=f.created.length;f.doc.hidden=false;f.visibility();assert.equal(f.created.length,count);
 f.get("enable").onclick();f.get("off").onclick();assert.equal(f.get("audio").children.length,0);assert.equal(f.get("panel").hidden,true);
 assert.deepEqual(f.stats(),{storageReads:0,storageWrites:0,fetches:0,sessionReads:0});
});

test("explicit keyboard controls retain logical focus; hidden-tab stop does not move focus",()=>{
 const f=fixture(null);f.get("enable").focus();f.get("enable").onclick();assert.equal(f.doc.activeElement,f.get("next"));
 f.get("off").focus();f.get("off").onclick();assert.equal(f.doc.activeElement,f.get("enable"));
 f.get("enable").onclick();f.doc.hidden=true;f.visibility();assert.equal(f.doc.activeElement,f.get("next"));
});
