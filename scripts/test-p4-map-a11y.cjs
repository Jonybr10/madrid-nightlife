"use strict";
const vm=require("node:vm"),fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict");
const html=fs.readFileSync(path.join(__dirname,"..","index.html"),"utf8"),css=fs.readFileSync(path.join(__dirname,"..","aaa-context.css"),"utf8");
const env={map:{dataset:{},setPointerCapture(id){this.captured=id}},maptouch:{attr:{},setAttribute(n,v){this.attr[n]=v}},maphelp:{},};
const calls=[],frames=[],ctx=vm.createContext({$:id=>env[id],drag:null,center:{lat:10,lon:40},zoom:8,xy:(lat,lon,z)=>({x:lon,y:lat}),ll:(x,y,z)=>({lon:x,lat:y}),renderMap:()=>calls.push("render"),requestAnimationFrame:cb=>(frames.push(cb),frames.length),Math});
const from=html.indexOf("function setMapTouch("),to=html.indexOf("new ResizeObserver(renderMap).observe(",from);
assert(from>=0&&to>from,"map input controller missing");
vm.runInContext(html.slice(from,to),ctx);
assert.match(html,/id="map"[^>]+tabindex="0"[^>]+role="region"[^>]+aria-label="[^"]+"[^>]+aria-describedby="maphelp mapnote"/);
assert.match(html,/id="maptouch"[^>]+aria-pressed="false"[^>]+aria-controls="map"[^>]+aria-describedby="maphelp"/);
assert.match(html,/id="listcount" role="status" aria-live="polite" aria-atomic="true"/);
assert.match(css,/#map\s*\{[^}]*touch-action:pan-y pinch-zoom/);
assert.match(css,/#map\[data-touch-pan="true"\]\s*\{[^}]*touch-action:none/);
assert.match(css,/#maptouch\s*\{[^}]*min-height:44px/);
const map=env.map,btn=env.maptouch;let passed=0;
function check(name,fn){fn();passed++;console.log("PASS",name);}
function point(type,id,x,y,extra={}){return {pointerType:type,pointerId:id,clientX:x,clientY:y,button:0,target:{closest:()=>null},...extra}}
check("default touch is native scrolling",()=>{assert.equal(btn.attr["aria-pressed"],"false");map.onpointerdown(point("touch",1,100,100));assert.equal(ctx.drag,null)});
check("touch mode uses explicit toggle",()=>{btn.onclick();assert.equal(btn.attr["aria-pressed"],"true");assert.equal(map.dataset.touchPan,"true");map.onpointerdown(point("touch",1,100,100));assert.equal(ctx.drag.pointerId,1)});
check("second pointer ignored",()=>{map.onpointerdown(point("touch",2,150,100));assert.equal(ctx.drag.pointerId,1);const c=ctx.center;map.onpointermove(point("touch",2,170,130));assert.equal(ctx.center,c)});
check("pointer moves coalesce into one render per frame",()=>{map.onpointermove(point("touch",1,120,100));map.onpointermove(point("touch",1,125,110));assert.equal(frames.length,1);assert.equal(calls.length,0);frames.shift()();assert.equal(calls.length,1);assert.equal(ctx.center.lon,15);assert.equal(ctx.center.lat,0)});
check("nonmatching cancellation leaves active pointer",()=>{map.onpointercancel({pointerId:2});assert.equal(ctx.drag.pointerId,1);map.onlostpointercapture({pointerId:1});assert.equal(ctx.drag,null)});
check("mouse drag available independent of touch toggle",()=>{btn.onclick();map.onpointerdown(point("mouse",3,10,20));assert.equal(ctx.drag.pointerId,3);map.onpointerup({pointerId:3});assert.equal(ctx.drag,null)});
check("secondary mouse button and markers are not captured",()=>{map.onpointerdown(point("mouse",4,10,20,{button:2}));assert.equal(ctx.drag,null);map.onpointerdown(point("mouse",4,10,20,{target:{closest:()=>({})}}));assert.equal(ctx.drag,null)});
function key(k,target=map,extra={}){let prevented=false;map.onkeydown({key:k,target,preventDefault(){prevented=true},...extra});return prevented}
check("focused map supports arrow panning",()=>{const prior=ctx.center.lon;assert.equal(key("ArrowRight"),true);assert.ok(ctx.center.lon>prior)});
check("map controls retain own keyboard behavior",()=>{assert.equal(key("ArrowDown",btn),false);assert.equal(key("ArrowDown",map,{ctrlKey:true}),false)});
check("keyboard zoom respects limits",()=>{ctx.zoom=17;assert.equal(key("+"),true);assert.equal(ctx.zoom,17);ctx.zoom=2;assert.equal(key("-"),true);assert.equal(ctx.zoom,2)});
check("Escape disables touch map",()=>{btn.onclick();assert.equal(key("Escape"),true);assert.equal(map.dataset.touchPan,"false");assert.equal(btn.attr["aria-pressed"],"false")});
console.log("PASS "+passed+"/11 map behavior and UI contract assertions.");

