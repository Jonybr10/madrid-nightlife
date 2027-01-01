"use strict";
const vm=require("node:vm"),fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict");
const file=p=>fs.readFileSync(path.join(__dirname,"..",p),"utf8");
const index=file("index.html"),account=file("account.html"),source=file("identity.js"),modulesSql=file("supabase/migrations/20261127201500_aaa_modules_and_music.sql");
const c=vm.createContext({window:{}});vm.runInContext(file("identity-config.js"),c);vm.runInContext(file("command-center-config.js"),c);
const deployed=c.window.AAA_IDENTITY_CONFIG,ownerConfig=c.window.AAA_COMMAND_CENTER_CONFIG;
let n=0;
function check(name,run){return Promise.resolve().then(run).then(()=>{n++;console.log("PASS",name)})}
function scenario(config,owner=ownerConfig){
 const elements=new Map,calls=[];
 function element(id){if(!elements.has(id))elements.set(id,{id,hidden:false,textContent:"",checked:false,children:[],append(x){this.children.push(x)}});return elements.get(id)}
 const fake={
  auth:{
   async getSession(){calls.push("synthetic-session");return {data:{session:null}}},
   async signInWithOAuth(payload){calls.push(["synthetic-oauth",payload]);return {data:{}}}
  }
 };
 const context=vm.createContext({window:{WebSocket:class SyntheticBrowserSocket{send(){}close(){}},AAA_IDENTITY_CONFIG:config,AAA_COMMAND_CENTER_CONFIG:owner,AAAPrivateTransport:{create(){calls.push("synthetic-transport");return {request(){throw Error("transport network prohibited")},isBlocked:()=>false}}},supabase:{createClient(){calls.push("synthetic-client");return fake}}},
  document:{getElementById:element,createElement:()=>({textContent:"",type:""})},
  URL,location:{href:"https://jonybr10.github.io/madrid-nightlife/account.html"},fetch(){calls.push("unexpected-fetch");throw Error("network prohibited")},confirm(){throw Error("confirmation not expected")},Intl});
 vm.runInContext(source,context);return{context,elements,calls,element};
}
const tick=()=>new Promise(r=>setImmediate(r));
const valid={enabled:true,url:"https://fixture-project.supabase.co",publishableKey:"sb_publishable_SYNTHETIC_OFFLINE_ONLY",providers:["google"],privacyNoticeUrl:"https://example.invalid/privacy",privacyNoticeVersion:"TEST",privacySummary:"Synthetic",termsUrl:"https://example.invalid/terms",environment:"staging",testPasswordEnabled:false,privateHostingVerified:true};
(async()=>{
 await check("public Google account and separately owner Command Center flags",()=>{assert.equal(deployed.enabled,false);assert.equal(ownerConfig.enabled,true);assert.equal(ownerConfig.privateHostingVerified,true);assert.ok(!deployed.providers.includes("spotify"))});
 await check("disabled config does not initialize client or make any request",async()=>{const s=scenario(deployed);await tick();assert.deepEqual(s.calls,[]);assert.equal(s.element("setup").hidden,false);assert.equal(s.element("guest").hidden,true);assert.equal(s.element("member").hidden,true)});
 await check("even owner Command Center availability and Google provider flag cannot activate public account",async()=>{const s=scenario({...valid,enabled:false}, {...ownerConfig,enabled:true});await tick();assert.deepEqual(s.calls,[]);assert.equal(s.element("setup").hidden,false)});
 for(const [name,patch] of [["privacy missing",{privacyNoticeVersion:""}],["notice missing",{privacyNoticeUrl:"http://example.invalid/privacy"}],["terms missing",{termsUrl:""}],["host unverified",{privateHostingVerified:false}],["wrong key",{publishableKey:"service-not-publishable"}],["invalid URL",{url:"https://example.invalid"}]])
  await check("rejects incomplete activation: "+name,async()=>{const s=scenario({...valid,...patch});await tick();assert.deepEqual(s.calls,[]);assert.equal(s.element("setup").hidden,false)});
 await check("synthetic quality gate exposes only supported Google, never Spotify or unknown provider",async()=>{const s=scenario({...valid,providers:["google","spotify","unknown"]});await tick();assert.deepEqual(s.calls,["synthetic-transport","synthetic-client","synthetic-session"]);assert.equal(s.element("guest").hidden,false);const buttons=s.element("providers").children;assert.equal(buttons.length,1);assert.equal(buttons[0].textContent,"Continuar con Google");
  await buttons[0].onclick();assert.equal(s.calls.length,3);s.element("notice").checked=true;await buttons[0].onclick();assert.equal(s.calls.length,3);
  s.element("guestAdult").checked=true;await buttons[0].onclick();assert.equal(s.calls.length,4);assert.equal(s.calls[3][0],"synthetic-oauth");assert.equal(s.calls[3][1].provider,"google");assert.equal(s.calls[3][1].options.redirectTo,"https://jonybr10.github.io/madrid-nightlife/account.html")});
 await check("God Pass remains an emblem without access or entitlement code",()=>{assert.ok(index.includes('class="god-pass" role="img" aria-label="God Pass, emblema personal del fundador; no concede acceso"'),"God Pass accessible no-access label");assert.ok(!/god[_ -]?pass/i.test(modulesSql));assert.match(modulesSql,/'premium','AAA Premium','subscription',false/);assert.match(modulesSql,/where auth\.uid\(\) is not null and m\.enabled/);assert.match(modulesSql,/grant execute on function public\.aaa_my_modules\(\) to authenticated/);assert.ok(!/god[_ -]?pass/i.test(source))});
 await check("preactivation explains actual availability without claims or executable activation",()=>{const setup=account.slice(account.indexOf('<section id="setup"'),account.indexOf('<section id="guest"'));assert.match(setup,/Registro público AAA todavía no habilitado/);assert.match(setup,/Google · registro AAA deshabilitado/);assert.match(setup,/Spotify · vinculación no autorizada/);assert.match(setup,/Command Center · acceso independiente del titular/);assert.match(setup,/No concede acceso, entradas ni beneficios./);assert.match(setup,/href="command-center\.html"/);assert.ok(!/La infraestructura de identidad aún no está conectada|Supabase Auth y base de datos privada aún no configurados|supabase\.com\/dashboard|<form|<input|<button/.test(setup));assert.match(account,/<meta name="robots" content="noindex,nofollow">/);assert.match(account,/form-action 'none'/)});
 console.log("PASS "+n+"/"+n+" readiness checks, local synthetic stubs only. No account, external request or entitlement granted.");
})().catch(e=>{console.error(e);process.exitCode=1});

