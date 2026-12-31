"use strict";
// Local browser form QA only. No account, external traffic or real backend.
// Usage: node scripts/test-p6-account-browser.cjs <public-artifact> <candidate-repo> <report-json>
const fs=require("node:fs"),path=require("node:path"),http=require("node:http"),os=require("node:os"),cp=require("node:child_process"),crypto=require("node:crypto"),assert=require("node:assert/strict");
const root=path.resolve(process.argv[2]),candidate=path.resolve(process.argv[3]),out=path.resolve(process.argv[4]);
const hash=p=>crypto.createHash("sha256").update(fs.readFileSync(p)).digest("hex");
// Served ONLY as /fixture/identity-config.js. All values and state are synthetic.
function fixtureRuntime(){
 "use strict";
 const mode=new URL(location.href).searchParams.get("scenario")||"guest",privacyUrl="https://example.invalid/synthetic-privacy",termsUrl="https://example.invalid/synthetic-terms",version="SYNTHETIC-V1";
 const id="synthetic-current",other="synthetic-other",calls=[],domEvents=[];
 const state={session:["pending","client","admin","mismatch"].includes(mode),enabled:["client","admin","mismatch"].includes(mode),completed:["client","admin","mismatch"].includes(mode),role:mode==="admin"?"admin":"client",aal:"aal1",personalization:mode==="client",mismatch:mode==="mismatch",mismatchAfterSave:false,mismatchAfterWithdraw:false,factor:false,privacy:[],favorites:[],music:[],consents:[],seq:0};
 const profile={user_id:id,display_name:"SYNTHETIC "+mode.toUpperCase(),country:"ES",region:"",city:"",locale:"es",radius_km:20,genres:[],event_types:[],personalization:state.personalization};
 const accounts=[{user_id:id,email:"synthetic-current@example.invalid",role:"admin",enabled:true,experience:true,operations:true,catalog_edit:false,cron_manage:false},{user_id:other,email:"synthetic-other@example.invalid",role:"client",enabled:false,experience:false,operations:false,catalog_edit:false,cron_manage:false}];
 const clone=x=>JSON.parse(JSON.stringify(x)),ok=data=>({data:clone(data),error:null}),err=(message,code="42501")=>({data:null,error:{message,code}}),mark=(type,payload={})=>calls.push({type,payload:clone(payload)}),person=()=>({id,email:"synthetic-current@example.invalid",identities:[{provider:"synthetic"}]});
 const auth={
  async getSession(){mark("read.session");return ok({session:state.session?{user:person()}:null})},
  async getUser(){mark("read.user");return ok({user:state.session?person():null})},
  async signInWithOtp(payload){mark("write.otp",payload);return ok({})},
  async signInWithOAuth(payload){mark("write.oauth-fake",payload);return ok({})},
  async signInWithPassword(payload){mark("write.password",{email:payload.email,passwordPresent:!!payload.password});state.session=true;state.enabled=false;state.completed=false;state.role="client";return ok({})},
  async signOut(){mark("write.signout");state.session=false;return ok({})},
  mfa:{
   async getAuthenticatorAssuranceLevel(){mark("read.assurance");return ok({currentLevel:state.aal})},
   async listFactors(){mark("read.mfa");return ok({totp:state.factor?[{id:"synthetic-factor",status:state.aal==="aal2"?"verified":"unverified"}]:[]})},
   async enroll(payload){mark("write.mfa-enroll",payload);state.factor=true;return ok({id:"synthetic-factor",totp:{qr_code:"data:image/svg+xml,%3Csvg%20xmlns='http://www.w3.org/2000/svg'%20width='100'%20height='100'%3E%3Crect%20width='100'%20height='100'%20fill='white'/%3E%3Ctext%20x='3'%20y='50'%20font-size='11'%3ESYNTHETIC%3C/text%3E%3C/svg%3E"}})},
   async challengeAndVerify(payload){mark("write.mfa-verify",{factorId:payload.factorId,code:payload.code});if(payload.factorId!=="synthetic-factor"||payload.code!=="123456")return err("SYNTHETIC invalid code","INVALID_CODE");state.aal="aal2";return ok({})}
  }
 };
 function from(table){
  let action="select",row=null,filters={},single=false;
  async function execute(){
   const type=(action==="select"?"read.":"write.")+table+"."+action;mark(type,{filters,row});
   if(!state.session)return err("SYNTHETIC signed out");
   if(filters.user_id&&filters.user_id!==id)return err("SYNTHETIC mismatched row");
   if(table==="aaa_access"&&action==="select")return ok({user_id:state.mismatch?other:id,enabled:state.enabled,role:state.role,experience:state.enabled,operations:state.role==="admin",catalog_edit:false,cron_manage:false});
   if(table==="aaa_profiles"&&action==="select")return ok(profile);
   const target=table==="aaa_artist_favorites"?state.favorites:table==="aaa_music_preferences"?state.music:table==="aaa_privacy_requests"?state.privacy:null;
   if(!target)return err("SYNTHETIC unknown table");
   if(action==="select")return ok(target);
   if(!state.enabled||!state.completed||table==="aaa_privacy_requests")return err("SYNTHETIC module not available");
   if(action==="insert"){if(row?.user_id!==id)return err("SYNTHETIC wrong user");target.push({...row,id:row.id||"synthetic-"+(++state.seq)});return ok(null)}
   if(action==="delete"){const idx=target.findIndex(x=>Object.entries(filters).every(([k,v])=>x[k]===v));if(idx<0)return err("SYNTHETIC row missing");target.splice(idx,1);return ok(null)}
   return err("SYNTHETIC unsupported");
  }
  const q={select(){action="select";return q},eq(k,v){filters[k]=v;return q},order(){return q},single(){single=true;return execute()},insert(v){action="insert";row=v;return q},delete(){action="delete";return q},then(resolve,reject){return execute().then(resolve,reject)}};
  return q;
 }
 async function rpc(name,payload={}){
  mark((["aaa_privacy_state","aaa_my_modules","aaa_list_accounts"].includes(name)?"read.":"write.")+name,payload);
  if(!state.session)return err("SYNTHETIC signed out");
  if(name==="aaa_privacy_state")return ok({version,privacyUrl,termsUrl,completed:state.completed,consents:state.consents});
  if(name==="aaa_my_modules")return ok([{code:"global_agenda",name:"SYNTHETIC Agenda",description:"Synthetic only",available:state.enabled&&state.completed},{code:"favorites",name:"SYNTHETIC Favorites",description:"Synthetic only",available:state.enabled&&state.completed},{code:"personal_plus",name:"SYNTHETIC Personal+",description:"Synthetic only",requires_personalization:true,available:state.enabled&&state.completed&&state.personalization}]);
  if(name==="aaa_save_onboarding"){
   if(payload.p_version!==version||!payload.p_adult||!payload.p_terms||!payload.p_notice)return err("SYNTHETIC incomplete consent");
   Object.assign(profile,{display_name:payload.p_display,country:payload.p_country,region:payload.p_region,city:payload.p_city,locale:payload.p_locale,radius_km:payload.p_radius,genres:payload.p_genres,event_types:payload.p_event_types,personalization:payload.p_recommendations});
   state.completed=true;state.personalization=payload.p_recommendations;state.consents.push({granted:state.personalization,changedAt:"2026-12-31T00:00:00Z",version,textVersion:"SYNTHETIC"});
   if(state.mismatchAfterSave)state.mismatch=true;return ok({});
  }
  if(name==="aaa_withdraw_recommendations"){state.personalization=false;profile.personalization=false;state.consents.push({granted:false,changedAt:"2026-12-31T00:00:00Z",version,textVersion:"SYNTHETIC"});if(state.mismatchAfterWithdraw)state.mismatch=true;return ok({})}
  if(name==="aaa_request_privacy"){state.privacy.push({user_id:id,kind:payload.p_kind,status:"received",created_at:"2026-12-31T00:00:00Z",due_at:"2027-01-31T00:00:00Z",resolved_at:null});return ok({})}
  if(name==="aaa_list_accounts"){if(state.role!=="admin"||state.aal!=="aal2")return err("SYNTHETIC MFA required");return ok(accounts)}
  if(name==="aaa_set_access"){if(state.role!=="admin"||state.aal!=="aal2"||payload.p_user!==other)return err("SYNTHETIC authorization denied");const a=accounts[1];for(const k of ["role","enabled","experience","operations","catalog_edit","cron_manage"])a[k]=payload["p_"+k];return ok({})}
  return err("SYNTHETIC unknown RPC");
 }
 const cfg=Object.freeze({enabled:true,environment:"staging",testPasswordEnabled:true,privateHostingVerified:true,url:"https://synthetic-fixture.supabase.co",publishableKey:"sb_publishable_SYNTHETIC_OFFLINE_ONLY",providers:["google","spotify"],privacyNoticeUrl:privacyUrl,privacyNoticeVersion:mode==="badPrivacy"?"":version,privacySummary:"SYNTHETIC ONLY · no real consent or collection",termsUrl});
 const fakeClient={auth,from,rpc};
 const fakeSdk=Object.freeze({createClient:(url,key,options)=>{if(url!==cfg.url||key!==cfg.publishableKey||typeof options?.global?.fetch!=="function")throw Error("SYNTHETIC adapter mismatch");mark("init.client");return fakeClient}});
 const fakeTransport=Object.freeze({create:(url)=>{if(url!==cfg.url)throw Error("SYNTHETIC transport mismatch");mark("init.transport");return {request(){mark("unexpected.network");throw Error("No real transport in synthetic fixture")},isBlocked:()=>false}}});
 // Actual account markup and pinned SDK remain unchanged. The explicit local fixture script
 // prevents the loaded UMD/transport assignment from replacing the synthetic adapter.
 Object.defineProperty(window,"AAA_IDENTITY_CONFIG",{value:cfg,writable:false});
 Object.defineProperty(window,"AAAPrivateTransport",{configurable:true,get:()=>fakeTransport,set:()=>{}});
 Object.defineProperty(window,"supabase",{configurable:true,get:()=>fakeSdk,set:()=>{}});
 Object.defineProperty(window,"__AAA_FIXTURE",{value:{calls,state,domEvents},writable:false});
 for(const type of ["input","change","submit"])document.addEventListener(type,e=>{if(e.target instanceof HTMLElement)domEvents.push({type,id:e.target.id||e.target.tagName,trusted:e.isTrusted})},true);
 document.addEventListener("DOMContentLoaded",()=>{const p=document.createElement("p");p.textContent="SYNTHETIC LOCAL QA · NO REAL ACCOUNT / NO NETWORK";p.setAttribute("role","note");p.style.cssText="margin:0;padding:12px;background:#563b1c;color:white;text-align:center;font-weight:700;";document.querySelector("main").prepend(p)});
}
const fixtureScript="("+fixtureRuntime.toString()+")();";
const profile=fs.mkdtempSync(path.join(os.tmpdir(),"aaa-account-real-ui-"));let chrome,server,socket,seq=0,pending=new Map(),errors=[],blocked=[],requests=[],checks=[],scenarios=[],mode="start",dialogAnswer=false,dialogs=[];
const wait=ms=>new Promise(r=>setTimeout(r,ms));
async function send(method,params={}){const id=++seq;return new Promise((resolve,reject)=>{pending.set(id,{resolve,reject});socket.send(JSON.stringify({id,method,params}))})}
async function ev(expression){const r=await send("Runtime.evaluate",{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value;}
async function until(expression,ms=12000){const t=Date.now();while(Date.now()-t<ms){try{if(await ev(expression))return}catch{}await wait(80)}throw Error("timeout "+expression)}
async function check(label,expression){let yes=false;try{yes=typeof expression==="function"?!!await expression():!!await ev(expression)}catch(e){errors.push(String(e))}checks.push({mode,label,pass:yes});console.log(yes?"PASS":"FAIL",mode,label)}
const q=s=>"document.querySelector("+JSON.stringify(s)+")";
async function focus(selector){await ev(q(selector)+".scrollIntoView({block:'center',behavior:'instant'});"+q(selector)+".focus({preventScroll:true})");await wait(50)}
async function click(selector){
 await ev("(()=>{const e="+q(selector)+"; if(!e||e.disabled||e.closest('[hidden]'))throw Error('control unavailable '+JSON.stringify("+JSON.stringify(selector)+"));e.scrollIntoView({block:'center',behavior:'instant'})})()");
 await wait(80);
 const p=await ev("(()=>{const e="+q(selector)+",r=e.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2,t=document.elementFromPoint(x,y);return{x,y,hit:t===e||e.contains(t),target:t?.outerHTML.slice(0,100)}})()");
 if(!p.hit){await focus(selector);await key(" ","Space",32);await wait(100);return}
 await send("Input.dispatchMouseEvent",{type:"mousePressed",x:p.x,y:p.y,button:"left",clickCount:1});await send("Input.dispatchMouseEvent",{type:"mouseReleased",x:p.x,y:p.y,button:"left",clickCount:1});await wait(120)
}
async function key(k,code,num,mods=0){await send("Input.dispatchKeyEvent",{type:"rawKeyDown",key:k,code,windowsVirtualKeyCode:num,modifiers:mods});await send("Input.dispatchKeyEvent",{type:"keyUp",key:k,code,windowsVirtualKeyCode:num,modifiers:mods})}
async function type(selector,value){
 await focus(selector);
 // Select existing contents without assigning a value; deletion and typing are trusted Chromium input.
 await ev("(()=>{const e="+q(selector)+";try{e.select()}catch{}})()");
 await key("Backspace","Backspace",8);
 if(await ev(q(selector)+".value")!==""){
  await send("Input.dispatchKeyEvent",{type:"keyDown",key:"End",code:"End",windowsVirtualKeyCode:35,commands:["moveToEndOfLine"]});await send("Input.dispatchKeyEvent",{type:"keyUp",key:"End",code:"End",windowsVirtualKeyCode:35});
  const len=await ev(q(selector)+".value.length");for(let i=0;i<=len;i++)await key("Backspace","Backspace",8);
 }
 assert.equal(await ev(q(selector)+".value"),"",selector+" cleared with keyboard");
 if(value)await send("Input.insertText",{text:value});
 await wait(80);
 const observed=await ev(q(selector)+".value");assert.equal(observed,value,selector+" typed through browser");return observed
}
async function setChecked(selector,value){const checked=await ev(q(selector)+".checked");if(checked!==value){await focus(selector);await key(" ","Space",32);await wait(80)}assert.equal(await ev(q(selector)+".checked"),value,selector)}
async function select(selector,value){
 await focus(selector);const idx=await ev("[..."+q(selector)+".options].findIndex(x=>x.value==="+JSON.stringify(value)+")");assert(idx>=0);
 // Open the native select popup and navigate by keyboard.
 await key(" ","Space",32);await wait(60);await key("Home","Home",36);for(let i=0;i<idx;i++)await key("ArrowDown","ArrowDown",40);await key("Enter","Enter",13);await wait(100);
 let observed=await ev(q(selector)+".value");
 if(observed!==value){
  // Some Chromium native popups use the direction key while the control is closed.
  await focus(selector);const current=await ev(q(selector)+".selectedIndex"),delta=idx-current;
  for(let i=0;i<Math.abs(delta);i++){const k=delta>0?"ArrowDown":"ArrowUp",n=delta>0?40:38;await send("Input.dispatchKeyEvent",{type:"keyDown",key:k,code:k,windowsVirtualKeyCode:n});await send("Input.dispatchKeyEvent",{type:"keyUp",key:k,code:k,windowsVirtualKeyCode:n})}
  await key("Enter","Enter",13);await wait(80);observed=await ev(q(selector)+".value")
 }
 if(observed!==value){
  await focus(selector);
  const char=await ev(q(selector)+".options["+idx+"].textContent.trim().normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').slice(0,1).toLowerCase()");
  const vk=char.toUpperCase().charCodeAt(0);
  await send("Input.dispatchKeyEvent",{type:"keyDown",key:char,code:"Key"+char.toUpperCase(),windowsVirtualKeyCode:vk,text:char});
  await send("Input.dispatchKeyEvent",{type:"keyUp",key:char,code:"Key"+char.toUpperCase(),windowsVirtualKeyCode:vk});await wait(100);
  observed=await ev(q(selector)+".value")
 }
 console.log("SELECT DIAG",selector,JSON.stringify({expected:value,observed,focus:await ev("document.activeElement?.outerHTML.slice(0,120)")}));
 assert.equal(observed,value,selector+" selected through browser")
}
async function writes(type){return ev("window.__AAA_FIXTURE.calls.filter(c=>c.type==="+JSON.stringify(type)+").length")}
async function latest(type){return ev("window.__AAA_FIXTURE.calls.filter(c=>c.type==="+JSON.stringify(type)+").at(-1)?.payload")}
async function noNew(type,fn){const n=await writes(type);await fn();return (await writes(type))===n}
async function capture(label){const r=await send("Page.captureScreenshot",{format:"png"});fs.writeFileSync(out.replace(/\.json$/,"")+"."+label+".png",Buffer.from(r.data,"base64"))}
async function stats(){const d=await ev("window.__AAA_FIXTURE?({counts:window.__AAA_FIXTURE.calls.reduce((a,x)=>(a[x.type]=(a[x.type]||0)+1,a),{}),trusted:window.__AAA_FIXTURE.domEvents.filter(x=>x.trusted).length,untrusted:window.__AAA_FIXTURE.domEvents.filter(x=>!x.trusted).length,submits:window.__AAA_FIXTURE.domEvents.filter(x=>x.type==='submit'&&x.trusted).map(x=>x.id)}):null");scenarios.push({mode,stats:d})}
(async()=>{
 server=http.createServer((req,res)=>{try{
  const u=new URL(req.url,"http://127.0.0.1"),parts=u.pathname.split("/").filter(Boolean),kind=parts.shift();
  if(!["public","fixture"].includes(kind))throw Error("route");
  const rel=parts.join("/")||"account.html";if(rel.includes(".."))throw Error("path");
  if(kind==="fixture"&&rel==="identity-config.js"){res.writeHead(200,{"Content-Type":"text/javascript; charset=utf-8","Cache-Control":"no-store"});return res.end(fixtureScript)}
  if(kind==="fixture"&&rel==="catalog/artist-links.json"){res.writeHead(200,{"Content-Type":"application/json"});return res.end(JSON.stringify({artists:[{id:"synthetic-artist",name:"SYNTHETIC ARTIST",aliases:[]}],byArtist:{"synthetic-artist":["synthetic-event"]},events:[{id:"synthetic-event",title:"SYNTHETIC FUTURE EVENT",date:"2099-01-01",country:"ES",city:"SYNTHETIC CITY",venueName:"SYNTHETIC VENUE",status:"anunciado"}]}))}
  const src=kind==="fixture"&&["account.html","identity.js","aaa-context.css","aaa-context.js"].includes(rel)?path.join(candidate,rel):path.join(root,rel);if(!fs.statSync(src).isFile())throw Error("not found");
  const mime={".html":"text/html; charset=utf-8",".js":"text/javascript; charset=utf-8",".css":"text/css; charset=utf-8",".json":"application/json; charset=utf-8"}[path.extname(src)]||"application/octet-stream";
  res.writeHead(200,{"Content-Type":mime,"Cache-Control":"no-store"});res.end(fs.readFileSync(src))
 }catch{res.writeHead(404);res.end("Not found")}});
 await new Promise(r=>server.listen(0,"127.0.0.1",r));const origin="http://127.0.0.1:"+server.address().port;
 chrome=cp.spawn(process.env.AAA_CHROME||"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",["--headless=new","--no-first-run","--no-default-browser-check","--disable-sync","--disable-background-networking","--disable-component-update","--disable-extensions","--disable-features=OptimizationHints,MediaRouter","--no-proxy-server","--remote-debugging-port=0","--user-data-dir="+profile,"about:blank"],{stdio:["ignore","ignore","pipe"]});
 const f=path.join(profile,"DevToolsActivePort");for(let i=0;i<100&&!fs.existsSync(f);i++)await wait(100);assert(fs.existsSync(f));const port=fs.readFileSync(f,"utf8").split("\n")[0],t=(await(await fetch("http://127.0.0.1:"+port+"/json/list")).json()).find(x=>x.type==="page");socket=new WebSocket(t.webSocketDebuggerUrl);
 socket.onmessage=async e=>{const m=JSON.parse(e.data);if(m.id){const p=pending.get(m.id);pending.delete(m.id);if(p)m.error?p.reject(Error(JSON.stringify(m.error))):p.resolve(m.result);return}
  if(m.method==="Runtime.exceptionThrown")errors.push(m.params.exceptionDetails.text+(m.params.exceptionDetails.exception?.description||""));
  if(m.method==="Page.javascriptDialogOpening"){dialogs.push({mode,type:m.params.type,accepted:dialogAnswer});await send("Page.handleJavaScriptDialog",{accept:dialogAnswer});return}
  if(m.method==="Fetch.requestPaused"){const u=m.params.request.url;if(u.startsWith(origin+"/")||u.startsWith("data:")||u.startsWith("blob:")){requests.push(new URL(u).pathname);await send("Fetch.continueRequest",{requestId:m.params.requestId})}else{blocked.push(u);await send("Fetch.failRequest",{requestId:m.params.requestId,errorReason:"BlockedByClient"})}}
 };
 await new Promise((r,j)=>{socket.onopen=r;socket.onerror=j});await send("Runtime.enable");await send("Page.enable");await send("Fetch.enable",{patterns:[{urlPattern:"*",requestStage:"Request"}]});await send("Emulation.setEmulatedMedia",{features:[{name:"prefers-reduced-motion",value:"reduce"}]});
 async function metrics(w,h){await send("Emulation.setDeviceMetricsOverride",{width:w,height:h,deviceScaleFactor:1,mobile:w<600});await wait(80)}
 async function go(s,view,kind="fixture"){mode=s;await send("Page.navigate",{url:origin+"/"+kind+"/account.html?scenario="+s});await until("document.readyState==='complete'&&!document.querySelector('#"+view+"')?.hidden");if(kind==="fixture")await until("window.__AAA_FIXTURE&&document.querySelector('[role=note]')?.textContent.includes('SYNTHETIC')");await wait(120)}
 const submitEmail="#emailForm button[type=submit]",submitProfile="#saveProfile",submitMusic="#musicForm button[type=submit]",submitFixture="#fixtureLogin button[type=submit]";
 await metrics(1280,900);
 await go("public-disabled","setup","public");await check("exact public config remains disabled, all forms hidden","window.AAA_IDENTITY_CONFIG.enabled===false&&!window.__AAA_FIXTURE&&[...document.querySelectorAll('form')].every(e=>e.getClientRects().length===0)");await stats();
 await go("badPrivacy","setup");await check("missing synthetic privacy gate prevents client init", "window.__AAA_FIXTURE.calls.length===0&&document.querySelector('#guest').hidden");await stats();
 await go("guest","guest");
 await check("fixture clearly labelled, fake client only; no Spotify control","window.__AAA_FIXTURE.calls.some(x=>x.type==='init.client')&&[...document.querySelectorAll('#providers button')].map(e=>e.textContent).join()==='Continuar con Google'");
 await check("blank email native required prevents submit",()=>noNew("write.otp",async()=>{await click(submitEmail);assert(await ev("document.querySelector('#email').validity.valueMissing"))}));
 await type("#email","not-email");await setChecked("#guestAdult",true);await setChecked("#notice",true);
 await check("invalid email format rejected in natural UI",()=>noNew("write.otp",async()=>{await click(submitEmail);assert(await ev("document.querySelector('#email').validity.typeMismatch"))}));
 await type("#email","synthetic@example.invalid");await setChecked("#notice",false);
 await check("valid email without privacy consent rejected",()=>noNew("write.otp",async()=>{await click(submitEmail);assert(await ev("document.querySelector('#notice').validity.valueMissing"))}));
 await setChecked("#notice",true);await setChecked("#guestAdult",false);
 await check("valid email without adult declaration rejected",()=>noNew("write.otp",async()=>{await click(submitEmail);assert(await ev("document.querySelector('#guestAdult').validity.valueMissing"))}));
 await click("#providers button");await check("Google click without adult declaration does not call adapter",async()=>await writes("write.oauth-fake")===0&&await ev("document.querySelector('#status').textContent.includes('mayoría de edad')"));
 await setChecked("#guestAdult",true);await click(submitEmail);console.log("OTP DIAG",JSON.stringify({calls:await writes("write.otp"),payload:await latest("write.otp"),status:await ev("document.querySelector('#status').textContent"),valid:await ev("document.querySelector('#emailForm').checkValidity()")}));
 await check("valid natural guest submit reaches fake adapter only",async()=>{const p=await latest("write.otp");return await writes("write.otp")===1&&p?.email==="synthetic@example.invalid"&&p.options.emailRedirectTo===origin+"/fixture/account.html"&&await ev("document.querySelector('#status').textContent.includes('enlace de acceso')")});
 await click("#providers button");await check("consented Google control reaches synthetic adapter only",async()=>{const p=await latest("write.oauth-fake");return await writes("write.oauth-fake")===1&&p.provider==="google"&&p.options.redirectTo===origin+"/fixture/account.html"});
 await type("#fixtureEmail","not-allowed@example.invalid");await type("#fixturePassword","SYNTHETIC_NOT_REAL");await click(submitFixture);
 await check("visible staging form rejects non-fixture identity",async()=>await writes("write.password")===0&&await ev("document.querySelector('#status').textContent.includes('Identidad de pruebas no admitida')"));
 await type("#fixtureEmail","founder-testing@example.com");await type("#fixturePassword","SYNTHETIC_NOT_REAL");await click(submitFixture);console.log("FIXTURE DIAG",JSON.stringify({calls:await writes("write.password"),payload:await latest("write.password"),status:await ev("document.querySelector('#status').textContent"),session:await ev("window.__AAA_FIXTURE.state.session"),errors}));await until("!document.querySelector('#member').hidden");
 await check("reserved synthetic fixture enters pending state, not privileged",async()=>{const p=await latest("write.password");return p?.email==="founder-testing@example.com"&&p.passwordPresent===true&&await ev("document.querySelector('#accessInfo').textContent.includes('pendiente')&&document.querySelector('#preferencesPanel').hidden&&document.querySelector('#admin').hidden")});await stats();
 await go("pending","member");
 await check("pending profile visible, access and optional modules denied","document.querySelector('#profileTitle').textContent.includes('Completa')&&document.querySelector('#preferencesPanel').hidden&&document.querySelector('#admin').hidden&&document.querySelector('#permissions').textContent==='Sin permisos asignados.'");
 await check("profile missing mandatory consent blocked by native validation",()=>noNew("write.aaa_save_onboarding",async()=>{await click(submitProfile);assert(await ev("document.querySelector('#adult').validity.valueMissing"))}));
 for(const id of ["#adult","#terms","#profileNotice"])await setChecked(id,true);
 await type("#country","12");
 await check("invalid country rejected by application before synthetic RPC",()=>noNew("write.aaa_save_onboarding",async()=>{await click(submitProfile);assert(await ev("document.querySelector('#status').textContent.includes('código de país')"))}));
 await type("#country","es");
 for(const [v,reason] of [["0","rangeUnderflow"],["1001","rangeOverflow"],["1.5","stepMismatch"]]){
  await type("#radius",v);await check("radius "+v+" native "+reason,()=>noNew("write.aaa_save_onboarding",async()=>{await click(submitProfile);assert(await ev("document.querySelector('#radius').validity."+reason))}))
 }
 await type("#display","SYNTHETIC PENDING PROFILE");await type("#radius","1");await click(submitProfile);
 await check("valid minimum radius and normalized country persist only through fake RPC",async()=>{const p=await latest("write.aaa_save_onboarding");return p?.p_radius===1&&p.p_country==="ES"&&p.p_display==="SYNTHETIC PENDING PROFILE"&&await ev("document.querySelector('#profileTitle').textContent==='Mi perfil'&&document.querySelector('#preferencesPanel').hidden")});
 await type("#radius","1000");await click(submitProfile);await check("valid maximum radius accepted, no invented access",async()=>{const p=await latest("write.aaa_save_onboarding");return p?.p_radius===1000&&await ev("document.querySelector('#accessInfo').textContent.includes('pendiente')&&document.querySelector('#links').children.length===0")});
 await stats();
 await go("client","member");
 await check("authorized synthetic client sees manual preferences, never admin", "!document.querySelector('#preferencesPanel').hidden&&document.querySelector('#admin').hidden&&document.querySelector('#adminMfa').hidden");
 await check("blank visible music title native required",()=>noNew("write.aaa_music_preferences.insert",async()=>{await click(submitMusic);assert(await ev("document.querySelector('#musicTitle').validity.valueMissing"))}));
 await type("#musicTitle","   ");await check("whitespace-only music title rejected by app",()=>noNew("write.aaa_music_preferences.insert",async()=>{await click(submitMusic);assert(await ev("document.querySelector('#status').textContent.includes('preferencia manual válida')"))}));
 await type("#musicTitle","S".repeat(200));await type("#musicArtist","SYNTHETIC ARTIST");await select("#musicType","album");await click(submitMusic);
 await check("valid max-length manual preference persisted and form reset",async()=>{const p=await latest("write.aaa_music_preferences.insert");return p?.row?.title.length===200&&p.row.item_type==="album"&&p.row.user_id==="synthetic-current"&&await ev("document.querySelector('#musicTitle').value===''&&document.querySelector('#musicPreferences').textContent.includes('SYNTHETIC ARTIST')")});
 await click("#musicPreferences button");await check("remove preference uses fake adapter own row",async()=>{const p=await latest("write.aaa_music_preferences.delete");return p?.filters?.user_id==="synthetic-current"&&await ev("document.querySelector('#musicPreferences').children.length===0")});
 await type("#artistSearch","SYNTHETIC");await until("document.querySelector('#artistMatches button')");await click("#artistMatches button");await until("document.querySelector('#favorites button')");
 await check("manual artist follow and recommendation from synthetic public graph only",async()=>await writes("write.aaa_artist_favorites.insert")===1&&await ev("document.querySelector('#suggestions').textContent.includes('SYNTHETIC FUTURE EVENT')"));
 await click("#favorites button");await check("manual artist removal clears suggestions",async()=>await writes("write.aaa_artist_favorites.delete")===1&&await ev("document.querySelector('#suggestions').textContent.includes('selecciona artistas')"));
 await click("#withdraw");await check("withdraw optional personalization retains basic account",async()=>await writes("write.aaa_withdraw_recommendations")===1&&await ev("!document.querySelector('#member').hidden&&!document.querySelector('#personalize').checked&&!document.querySelector('#preferencesPanel').hidden&&document.querySelector('#consentHistory').textContent.includes('retirada')"));
 dialogAnswer=false;await click("#export");await check("cancelled privacy export makes no fake request",async()=>await writes("write.aaa_request_privacy")===0);
 dialogAnswer=true;await click("#export");await check("confirmed synthetic export registered, not completed",async()=>{const p=await latest("write.aaa_request_privacy");return p?.p_kind==="export"&&await ev("document.querySelector('#privacyRequests').textContent.includes('Copia de datos')&&document.querySelector('#privacyRequests').textContent.includes('Recibida')")});
 await select("#rightKind","rectification");await click("#requestRight");await check("selected synthetic rectification request visible",async()=>{const p=await latest("write.aaa_request_privacy");return p?.p_kind==="rectification"&&await ev("document.querySelector('#privacyRequests').textContent.includes('Rectificación')")});
 dialogAnswer=false;await click("#delete");await check("cancelled deletion request makes no request",async()=>await writes("write.aaa_request_privacy")===2);
 dialogAnswer=true;await click("#delete");await check("synthetic deletion only registers request and session remains",async()=>{const p=await latest("write.aaa_request_privacy");return p?.p_kind==="delete_account"&&await ev("document.querySelector('#privacyRequests').textContent.includes('Supresión')&&!document.querySelector('#member').hidden")});
 await capture("client-desktop");await stats();
 // Reproduce consistency bug after mutation succeeds but account refresh mismatches.
 await go("client","member");mode="profile-refresh-mismatch";await ev("window.__AAA_FIXTURE.state.mismatchAfterSave=true");await type("#display","SYNTHETIC UPDATED");await click(submitProfile);
 await until("!document.querySelector('#unavailable').hidden");
 await check("successful fake profile write with mismatched refresh fails closed without success copy","document.querySelector('#member').hidden&&document.querySelector('#who').textContent===''&&document.querySelector('#status').textContent.includes('Servicio privado no disponible')&&!document.querySelector('#status').textContent.includes('guardados')");await stats();
 await go("client","member");mode="withdraw-refresh-mismatch";await ev("window.__AAA_FIXTURE.state.mismatchAfterWithdraw=true");await click("#withdraw");await until("!document.querySelector('#unavailable').hidden");
 await check("withdraw refresh mismatch fails closed without false success copy","document.querySelector('#member').hidden&&document.querySelector('#favorites').textContent===''&&document.querySelector('#status').textContent.includes('Servicio privado no disponible')&&!document.querySelector('#status').textContent.includes('retirada')");await stats();
 await go("mismatch","unavailable");await check("initial synthetic owner/profile mismatch hides and clears all private controls","document.querySelector('#member').hidden&&document.querySelector('#who').textContent===''&&document.querySelector('#users').children.length===0&&document.querySelector('#display').value===''");await stats();
 await go("admin","member");
 await check("admin AAL1 MFA required, admin rows hidden","!document.querySelector('#adminMfa').hidden&&document.querySelector('#admin').hidden");
 await type("#mfaCode","12x456");await check("invalid MFA syntax rejected before fake challenge",()=>noNew("write.mfa-verify",async()=>{await click("#verifyMfa");assert(await ev("document.querySelector('#status').textContent.includes('seis cifras')"))}));
 await click("#enroll");await check("synthetic TOTP enrollment only displays synthetic QR data URI",async()=>await writes("write.mfa-enroll")===1&&await ev("document.querySelector('#mfaQr img').src.startsWith('data:image/svg+xml')"));
 await type("#mfaCode","123456");await click("#verifyMfa");await until("!document.querySelector('#admin').hidden&&document.querySelectorAll('#users > .panel').length===2");
 await check("synthetic AAL2 unlocks fake admin list, own permissions disabled",async()=>await writes("write.mfa-verify")===1&&await ev("document.querySelector('#admin').hidden===false&&document.querySelector('#users > .panel button').disabled&&document.querySelectorAll('#users > .panel').length===2&&document.querySelector('#mfaCode').value===''"));
 await click("#reloadUsers");await check("refresh fake admin list",async()=>await ev("window.__AAA_FIXTURE.calls.filter(x=>x.type==='read.aaa_list_accounts').length>=2"));
 await select("#users > .panel:nth-child(2) select","researcher");await setChecked("#users > .panel:nth-child(2) input[type=checkbox]",true);
 dialogAnswer=false;await click("#users > .panel:nth-child(2) button");await check("cancelled fake role change does not write",async()=>await writes("write.aaa_set_access")===0);
 dialogAnswer=true;await click("#users > .panel:nth-child(2) button");await check("confirmed role update restricted to other synthetic account",async()=>{const p=await latest("write.aaa_set_access");return p?.p_user==="synthetic-other"&&p.p_role==="researcher"&&p.p_enabled===true&&await ev("document.querySelector('#status').textContent.includes('Permisos actualizados')")});await stats();
 // Browser logout clears state before local guest redirect. State recreated by fixture script.
 await click("#logout");await until("!document.querySelector('#guest').hidden&&document.querySelector('#member').hidden");await check("logout navigates to local signed-out guest; private display erased", "document.querySelector('#who').textContent===''&&document.querySelector('#users').children.length===0&&document.querySelector('#display').value===''&&document.querySelector('#guest').hidden===false");await stats();
 await metrics(390,844);await go("pending","member");mode="mobile-pending";await check("390 px profile form no horizontal overflow","document.documentElement.scrollWidth===innerWidth");for(const id of ["#adult","#terms","#profileNotice"])await setChecked(id,true);await type("#country","es");await type("#radius","1");await click(submitProfile);await check("390 px actual form submit passes fake onboarding only",async()=>{const p=await latest("write.aaa_save_onboarding");return p?.p_radius===1&&p.p_country==="ES"&&await ev("!document.querySelector('#member').hidden&&document.querySelector('#preferencesPanel').hidden")});await focus("#saveProfile");await capture("pending-mobile");await stats();
 await metrics(320,740);await go("guest","guest");mode="small-guest";await check("320 px guest form no horizontal overflow","document.documentElement.scrollWidth===innerWidth");await type("#email","small-synthetic@example.invalid");await setChecked("#guestAdult",true);await setChecked("#notice",true);await click(submitEmail);await check("320 px actual guest submit reaches fake OTP once",async()=>await writes("write.otp")===1&&await ev("document.querySelector('#status').textContent.includes('enlace de acceso')"));await stats();
 const report={checkedAt:new Date().toISOString(),artifact:root,candidate,scope:"Loopback exact account.html/identity.js under headless Chrome 1280/390/320; local synthetic SDK/transport shim only on fixture route; no real provider/Auth/DB/RLS/clipboard/geo; all non-loopback Fetch blocked.",hashes:{publicAccount:hash(path.join(root,"account.html")),candidateAccount:hash(path.join(candidate,"account.html")),publicIdentity:hash(path.join(root,"identity.js")),candidateIdentity:hash(path.join(candidate,"identity.js"))},checks,scenarios,dialogs,errors,externalBlocked:[...new Set(blocked)],externalSent:0,localRequests:[...new Set(requests)]};
 fs.writeFileSync(out,JSON.stringify(report,null,2));console.log(JSON.stringify({passed:checks.filter(c=>c.pass).length,total:checks.length,errors,externalBlocked:report.externalBlocked.length,externalSent:0,scenarios:scenarios.length,dialogs:dialogs.length}));process.exitCode=checks.every(c=>c.pass)&&!errors.length&&!scenarios.some(s=>s.stats?.counts?.["unexpected.network"])?0:1;
})().catch(e=>{console.error(e);process.exitCode=1;fs.writeFileSync(out,JSON.stringify({failure:String(e),checks,scenarios,dialogs,errors,externalBlocked:[...new Set(blocked)],externalSent:0},null,2))}).finally(()=>{socket?.close();chrome?.kill();server?.close();try{fs.rmSync(profile,{recursive:true,force:true})}catch{}});

