"use strict";
const vm=require("node:vm"),fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict");
const source=fs.readFileSync(path.join(__dirname,"..","identity.js"),"utf8");
const config={enabled:true,url:"https://fixture-project.supabase.co",publishableKey:"sb_publishable_FAKE_OFFLINE_ONLY",providers:["google"],privacyNoticeUrl:"https://example.invalid/privacy",privacyNoticeVersion:"TEST",privacySummary:"Synthetic",termsUrl:"https://example.invalid/terms",environment:"staging",testPasswordEnabled:false,privateHostingVerified:true};
function scenario(overrides={}){
 const elements=new Map,calls=[];
 function element(id){if(!elements.has(id))elements.set(id,{id,hidden:false,textContent:"",value:"",checked:false,valid:true,children:[],append(x){this.children.push(x)},replaceChildren(){this.children=[]},checkValidity(){return this.valid},querySelectorAll(){return[]},reset(){calls.push(["form-reset",id])}});return elements.get(id)}
 const fake={
  auth:{
   async getSession(){return {data:{session:null}}},
   async signInWithOtp(payload){calls.push(["otp",payload]);return {data:{}}},
   async signInWithPassword(payload){calls.push(["password",payload]);return {data:{}}},
   async signOut(){calls.push(["signout"]);return {data:{}}},
   mfa:{async listFactors(){calls.push(["mfa-list"]);return {data:{totp:[{id:"synthetic-factor",status:"verified"}]}}},async challengeAndVerify(payload){calls.push(["mfa-verify",payload]);return {data:{}}}}
  },
  async rpc(name,payload){calls.push(["rpc",name,payload]);return {data:{}}},
  from(name){return {async insert(payload){calls.push(["insert",name,payload]);return {data:{}}}}}
 };
 const context=vm.createContext({window:{AAA_IDENTITY_CONFIG:{...config,...overrides},AAAPrivateTransport:{create(){calls.push(["transport"]);return {request(){throw Error("transport network prohibited")},isBlocked:()=>false}}},supabase:{createClient(){calls.push(["client"]);return fake}}},
  document:{getElementById:element,createElement:()=>({textContent:"",type:""})},
  URL,location:{href:"https://jonybr10.github.io/madrid-nightlife/account.html",replace:()=>calls.push(["replace"])},fetch(){calls.push(["unexpected-fetch"]);throw Error("network prohibited")},confirm(){return false},Intl});
 vm.runInContext(source,context);return{context,elements,calls,element,fake};
}
const tick=()=>new Promise(r=>setImmediate(r));
const action=async(s,id,type="onsubmit")=>{const el=s.element(id);el[type]({preventDefault(){}});await tick();await tick()};
const ops=s=>s.calls.filter(c=>!["transport","client"].includes(c[0]));
let n=0;async function check(name,run){await run();n++;console.log("PASS",name)}
function guest(s,opts={}){s.element("email").value=opts.email||"synthetic@example.invalid";s.element("notice").checked=opts.notice??true;s.element("guestAdult").checked=opts.adult??true;s.element("emailForm").valid=opts.valid??true;}
function member(s,{completed=true,enabled=true,role="client",module=true}={}){
 vm.runInContext("user={id:'synthetic-uid'};access={enabled:"+enabled+",role:"+JSON.stringify(role)+"};profile={};privacyState={version:'TEST',privacyUrl:'https://example.invalid/privacy',termsUrl:'https://example.invalid/terms',completed:"+completed+"};modules=[{code:'favorites',available:"+module+"}];show('member');showAccount=async()=>{};loadMusic=async()=>{};loadPrivacy=async()=>{}",s.context);
 for(const id of ["adult","terms","profileNotice"])s.element(id).checked=true;
 s.element("adminMfa").hidden=role!=="admin";s.element("admin").hidden=role!=="admin";
}
(async()=>{
 await check("disabled config hidden forms do not perform operations",async()=>{const s=scenario({enabled:false});await tick();guest(s);await action(s,"emailForm");await action(s,"profileForm");await action(s,"musicForm");await action(s,"verifyMfa","onclick");assert.deepEqual(ops(s),[]);assert.ok(s.element("status").textContent.includes("Preactivación"))});
 await check("email submit requires explicit age and privacy notice even in synthetic direct event",async()=>{const s=scenario();await tick();guest(s,{notice:false});await action(s,"emailForm");assert.deepEqual(ops(s),[]);guest(s,{adult:false});await action(s,"emailForm");assert.deepEqual(ops(s),[]);guest(s,{valid:false});await action(s,"emailForm");assert.deepEqual(ops(s),[])});
 await check("valid synthetically consented email reaches only fake adapter",async()=>{const s=scenario();await tick();guest(s);await action(s,"emailForm");assert.equal(ops(s).length,1);assert.equal(ops(s)[0][0],"otp");assert.equal(ops(s)[0][1].options.emailRedirectTo,"https://jonybr10.github.io/madrid-nightlife/account.html")});
 await check("signed out profile/music/privacy/admin direct events remain denied",async()=>{const s=scenario();await tick();await action(s,"profileForm");await action(s,"musicForm");await action(s,"requestRight","onclick");await action(s,"withdraw","onclick");await action(s,"verifyMfa","onclick");assert.deepEqual(ops(s),[])});
 await check("invalid profile consent, country, radius or native validity cannot reach RPC",async()=>{const s=scenario();await tick();member(s);s.element("adult").checked=false;await action(s,"profileForm");s.element("adult").checked=true;s.element("country").value="ESX";await action(s,"profileForm");s.element("country").value="ES";for(const radius of ["0","1001","1.5","nan"]){s.element("radius").value=radius;await action(s,"profileForm")};s.element("radius").value="20";s.element("profileForm").valid=false;await action(s,"profileForm");assert.deepEqual(ops(s),[])});
 await check("pending but verified synthetic identity may complete valid onboarding, no implicit privileges",async()=>{const s=scenario();await tick();member(s,{completed:false,enabled:false,module:false});s.element("country").value="es";s.element("radius").value="20";await action(s,"profileForm");const p=ops(s);assert.equal(p.length,1);assert.equal(p[0][1],"aaa_save_onboarding");assert.equal(p[0][2].p_country,"ES");assert.equal(p[0][2].p_radius,20);assert.equal(p[0][2].p_recommendations,false)});
 await check("music preference denied absent module or approved completed profile",async()=>{for(const opts of [{completed:false},{enabled:false},{module:false}]){const s=scenario();await tick();member(s,opts);s.element("musicType").value="track";s.element("musicTitle").value="Synthetic";await action(s,"musicForm");assert.deepEqual(ops(s),[])}});
 await check("music preference rejects blank and invalid type",async()=>{const s=scenario();await tick();member(s);s.element("musicType").value="track";s.element("musicTitle").value="  ";await action(s,"musicForm");s.element("musicType").value="spotify-import";s.element("musicTitle").value="Synthetic";await action(s,"musicForm");assert.deepEqual(ops(s),[])});
 await check("valid manual synthetic preference reaches adapter with local user id only",async()=>{const s=scenario();await tick();member(s);s.element("musicType").value="track";s.element("musicTitle").value=" Synthetic title ";await action(s,"musicForm");const p=ops(s);assert.equal(p[0][0],"insert");assert.equal(p[0][1],"aaa_music_preferences");assert.equal(p[0][2].user_id,"synthetic-uid");assert.equal(p[0][2].title,"Synthetic title")});
 await check("MFA denied for non-admin or invalid code without challenge",async()=>{const s=scenario();await tick();member(s);s.element("mfaCode").value="123456";await action(s,"verifyMfa","onclick");member(s,{role:"admin"});s.element("mfaCode").value="1234x6";await action(s,"verifyMfa","onclick");assert.deepEqual(ops(s),[])});
 await check("valid synthetic admin MFA code reaches only fake adapter",async()=>{const s=scenario();await tick();member(s,{role:"admin"});s.element("mfaCode").value="123456";await action(s,"verifyMfa","onclick");const p=ops(s);assert.deepEqual(p.map(x=>x[0]),["mfa-list","mfa-verify"]);assert.equal(p[1][1].code,"123456");assert.equal(s.element("mfaCode").value,"")});
 await check("invalid privacy right denied; valid request explicit only on verified synthetic member",async()=>{const s=scenario();await tick();member(s);s.element("rightKind").value="admin-escalation";await action(s,"requestRight","onclick");assert.deepEqual(ops(s),[]);s.element("rightKind").value="access";await action(s,"requestRight","onclick");assert.equal(ops(s)[0][1],"aaa_request_privacy")});
 await check("server identity mismatch hides and removes prior synthetic account display",async()=>{const s=scenario();await tick();s.element("who").textContent="SYNTHETIC OLD DISPLAY";s.element("favorites").textContent="SYNTHETIC OLD FAVORITES";s.element("display").value="SYNTHETIC OLD ALIAS";s.fake.auth.getUser=async()=>({data:{user:{id:"synthetic-current"}}});s.fake.from=name=>({select:()=>({eq:()=>({single:async()=>({data:{user_id:name==="aaa_access"?"synthetic-other":"synthetic-current"}})})})});await vm.runInContext("showAccount()",s.context);assert.equal(s.element("member").hidden,true);assert.equal(s.element("unavailable").hidden,false);assert.equal(s.element("who").textContent,"");assert.equal(s.element("favorites").textContent,"");assert.equal(s.element("display").value,"");assert.equal(ops(s).length,0)});
 await check("successful synthetic logout clears private UI before redirect",async()=>{const s=scenario();await tick();member(s);s.element("who").textContent="SYNTHETIC PROFILE";s.element("display").value="SYNTHETIC ALIAS";await action(s,"logout","onclick");assert.equal(s.element("member").hidden,true);assert.equal(s.element("who").textContent,"");assert.equal(s.element("display").value,"");assert.deepEqual(ops(s).map(x=>x[0]),["signout","replace"])});
 console.log("PASS "+n+"/"+n+" synthetic form gate regressions. Offline fake adapter only; no real authentication, RLS or writes.");
})().catch(e=>{console.error(e);process.exitCode=1});

