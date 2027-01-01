"use strict";
(function () {
  const sections = [
    ["stages", "Etapas"], ["engines", "Motores"], ["agents", "Agentes"], ["processes", "Procesos"],
    ["history", "Historial"], ["tasks", "Tareas"], ["commits", "Commits"], ["checks", "Validaciones"],
    ["errors", "Incidencias"], ["deployments", "Despliegues"], ["sources", "Fuentes"]
  ];
  const endpoint = "https://eqmxqgctdfzrbvsqenuo.supabase.co";
  const callback = "https://jonybr10.github.io/madrid-nightlife/command-center.html";
  const rpc = "aaa_command_center_snapshot";
  const noData = "N/D";
  const maxFileBytes = 512 * 1024;
  const loopback = hostname => ["localhost","127.0.0.1","[::1]"].includes(hostname);
  const refreshMs = 600000;
  const maxAutomatic = 72;
  const record = value => Boolean(value && typeof value === "object" && !Array.isArray(value));
  const string = (value, limit = 400) => typeof value === "string" ? value.trim().slice(0, limit) : "";
  const money = value => typeof value === "number" && Number.isFinite(value) && value >= 0;
  const quantity = value => Number.isSafeInteger(value) && value >= 0;
  const checkedAt = value => typeof value === "string" && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})$/i.test(value) && Number.isFinite(Date.parse(value)) ? value : null;
  const formatDate = value => {
    const date = checkedAt(value);
    return date ? new Date(date).toLocaleString("es-ES", {timeZone:"Europe/Madrid", dateStyle:"short", timeStyle:"short"}) + " Madrid" : noData;
  };
  const enabled = cfg => cfg?.enabled === true && cfg?.privateHostingVerified === true &&
    cfg.url === endpoint && /^sb_publishable_[a-z0-9_-]+$/i.test(cfg.publishableKey || "");
  const sources = new Set(["github.com","chatgpt.com","supabase.com","platform.openai.com","jonybr10.github.io","docs.google.com","drive.google.com"]);
  function safeUrl(value) {
    try {
      if (typeof value !== "string" || value.length > 500) return null;
      const link = new URL(value);
      if (link.protocol !== "https:" || !sources.has(link.hostname) || link.port ||
          link.username || link.password || link.search || link.hash) return null;
      return link.href;
    } catch { return null; }
  }
  function project(raw) {
    if (!record(raw) || raw.schemaVersion !== 1) return null;
    const groups = sections.map(([key,title]) => ({
      key,title,rows:Array.isArray(raw[key]) ? raw[key].slice(0,100).filter(record).map(x => ({
        title:string(x.title || x.name || x.id,160), status:string(x.status,90),
        detail:string(x.detail), sourceLabel:string(x.sourceLabel,100), url:safeUrl(x.url),
        updatedAt:x.verified === true ? checkedAt(x.updatedAt || x.at) : null,
        duration:key==="history" && x.verified===true && quantity(x.durationSeconds) && x.durationSeconds<=86400 ? x.durationSeconds : null,
        etaAt:x.verified === true ? checkedAt(x.etaAt) : null,
        progress:x.verified === true && quantity(x.completed) && quantity(x.total) && x.total > 0 && x.completed <= x.total
          ? {done:x.completed,total:x.total,percent:Math.round(100*x.completed/x.total)} : null
      })).filter(x => x.title) : null
    }));
    const f = record(raw.finance) ? raw.finance : {};
    const verifiedAt = checkedAt(f.verifiedAt);
    const finance = {
      status:string(f.status,120),
      currency:["EUR","USD"].includes(f.currency) ? f.currency : null,
      authorized:money(f.authorizedBudget) ? f.authorizedBudget : null,
      billed:f.verified === true && verifiedAt && money(f.billed) ? f.billed : null,
      verifiedAt:f.verified === true ? verifiedAt : null
    };
    return {asOf:checkedAt(raw.asOf),groups,finance,empty:groups.every(g=>!g.rows?.length) && !finance.status && finance.authorized===null && finance.billed===null};
  }
  function denied(error) {
    return ["42501","28000","PGRST301","PGRST303"].includes(error?.code) ||
      [401,403].includes(error?.status);
  }
  // Bind every private response to the authenticated subject observed when the
  // RPC is admitted. Missing or malformed identity metadata fails closed.
  function sessionSubject(session) {
    const id=session?.user?.id;
    return typeof id==="string" && id.length>0 && id.length<=200 && id.trim()===id ? id : null;
  }
  async function loadSnapshot(client, bindSubject = () => true) {
    try {
      const session = await client.auth.getSession();
      if (session?.error) return {state:denied(session.error) ? "denied" : "unavailable"};
      if (!session?.data?.session) return {state:"signedOut"};
      const subject = sessionSubject(session.data.session);
      if (!subject || !bindSubject(subject)) return {state:"denied"};
      const {data,error} = await client.rpc(rpc);
      if (error) return {state:denied(error) ? "denied" : "unavailable"};
      if (data === null) return {state:"empty"};
      const view = project(data);
      return view ? {state:"ready",view,subject} : {state:"unavailable"};
    } catch { return {state:"unavailable"}; }
  }
  const descriptions = {
    inactive:"Panel privado sin activar. No se han solicitado datos.",
    signedOut:"Inicia sesión con la cuenta de Google autorizada para AAA.",
    loginFailed:"No se completó el inicio de sesión con Google. No se muestran datos.",
    denied:"La cuenta no tiene acceso al Command Center.",
    empty:"No hay una instantánea privada disponible para esta cuenta.",
    unavailable:"Servicio privado no disponible o acceso no verificable. No se muestran datos privados. El catálogo público sigue independiente.",
    loading:"Consultando el estado privado.",
    ready:"Acceso verificado por el servidor.",
    localIdle:"Modo local. No se han solicitado datos; selecciona una instantánea.",
    localInvalid:"No se pudo abrir la instantánea. Usa un JSON válido del esquema 1 (hasta 512 KB).",
    local:"Instantánea estática importada del archivo. No es telemetría en directo."
  };
  function render(doc,result) {
    const host=doc.getElementById("command-data"),status=doc.getElementById("command-status");
    const signin=doc.getElementById("command-signin"),refresh=doc.getElementById("command-refresh");
    const signinGoogle=doc.getElementById("command-google"),signout=doc.getElementById("command-signout");
    signinGoogle.hidden=!["signedOut","denied","empty","loginFailed"].includes(result.state);
    signout.hidden=!["ready","denied","empty"].includes(result.state);
    const node=(tag,text,className)=>{const n=doc.createElement(tag);if(text)n.textContent=text;if(className)n.className=className;return n;};
    host.replaceChildren();
    const show=result.state==="ready"||result.state==="local";
    host.hidden=!show;
    host.setAttribute("aria-busy",String(result.state==="loading"));
    status.textContent=descriptions[result.state]||descriptions.unavailable;
    signin.hidden=true;
    refresh.hidden=!["ready","empty","unavailable"].includes(result.state);
    refresh.disabled=result.state==="loading";
    if (!show) return;
    const view=result.view;
    if (view.empty) status.textContent=result.state==="local"?"Instantánea local estática sin registros.":"Acceso verificado. Aún no hay registros en esta instantánea.";
    host.append(node("p","Instantánea: "+formatDate(view.asOf),"snapshot-head"));
    const grid=node("div","","command-grid");
    const finance=node("section","","panel finance");
    finance.append(node("h2","Control financiero"),node("p",view.finance.status||noData));
    const list=node("dl");
    const eur=(n)=>n===null||!view.finance.currency?noData:new Intl.NumberFormat("es-ES",{style:"currency",currency:view.finance.currency}).format(n);
    for(const [label,value] of [
      ["Presupuesto autorizado",eur(view.finance.authorized)],
      ["Facturación observada",eur(view.finance.billed)],
      ["Última verificación",formatDate(view.finance.verifiedAt)]
    ]) list.append(node("dt",label),node("dd",value));
    finance.append(list);
    grid.append(finance);
    for(const group of view.groups) {
      const panel=node("section","","panel");
      panel.append(node("h2",group.title));
      if(!group.rows?.length) panel.append(node("p",group.rows ? "No hay registros en esta instantánea." : noData));
      else {
        const durationRows=group.key==="history"?group.rows.filter(row=>row.duration!==null):[];
        const durationMax=Math.max(1,...durationRows.map(row=>row.duration));
        if(durationRows.length)panel.append(node("p","Duración observada por ejecución · escala común hasta "+durationMax+" s. No mide la finalización del proyecto."));
        const items=node("ul","","rows");
        for(const row of group.rows) {
          const item=node("li"), heading=node("div","","row-heading");
          heading.append(node("h3",row.title),node("small",row.status||noData,"badge"));
          item.append(heading);
          if(row.detail) item.append(node("p",row.detail));
          if(row.updatedAt) item.append(node("p","Última evidencia: "+formatDate(row.updatedAt)));
          if(row.progress) item.append(node("p",row.progress.done+" / "+row.progress.total+" · "+row.progress.percent+" %"));
          if(row.etaAt) item.append(node("p","ETA: "+formatDate(row.etaAt)));
          if(row.duration!==null){
            const meter=node("meter","","duration");meter.min=0;meter.max=durationMax;meter.value=row.duration;
            meter.setAttribute("aria-label",row.title+": "+row.duration+" segundos");
            item.append(node("small","Duración observada: "+row.duration+" s"),meter);
          }
          if(row.url) {
            const a=node("a",row.sourceLabel||"Ver fuente","source");
            a.href=row.url;a.target="_blank";a.rel="noopener noreferrer";item.append(a);
          } else if(row.sourceLabel) item.append(node("small","Fuente: "+row.sourceLabel));
          items.append(item);
        }
        panel.append(items);
      }
      grid.append(panel);
    }
    host.append(grid);
  }
  function setupLocal(win,doc) {
    const panel=doc.getElementById("command-local"),input=doc.getElementById("command-file"),clear=doc.getElementById("command-clear");
    let revision=0;
    const discard=()=>{revision++;input.value="";clear.hidden=true;render(doc,{state:"localIdle"});};
    panel.hidden=false;
    discard();
    clear.addEventListener("click",discard);
    win.addEventListener("pagehide",discard);
    input.addEventListener("change",async()=>{
      const file=input.files?.[0];
      if(!file)return;
      discard();
      const current=revision;
      try {
        if(file.size===0||file.size>maxFileBytes)throw Error("file size");
        const view=project(JSON.parse(await file.text()));
        if(!view)throw Error("schema");
        if(revision!==current)return;
        render(doc,{state:"local",view});clear.hidden=false;
      } catch {
        if(revision===current)render(doc,{state:"localInvalid"});
      }
    });
  }
  function approvedRedirect(loc){return loc?.origin==="https://jonybr10.github.io"&&loc.pathname==="/madrid-nightlife/command-center.html" ? callback : null;}
  async function start(win,doc,create = async cfg => {
    if(typeof win.WebSocket!=="function"||typeof win.WebSocket.prototype?.send!=="function"||typeof win.WebSocket.prototype?.close!=="function")throw Error("Transporte privado no disponible");
    const createClient = win.supabase?.createClient;
    if(typeof createClient!=="function")throw Error("SDK privado no disponible");
    const transport=win.AAAPrivateTransport.create(cfg.url);
    return createClient(cfg.url,cfg.publishableKey,{global:{fetch:transport.request},auth:{flowType:"pkce",detectSessionInUrl:true,persistSession:true,autoRefreshToken:true,storage:win.sessionStorage,storageKey:"aaa-command-center-owner-v1"}});
  }) {
    if(loopback(win.location?.hostname)){setupLocal(win,doc);return;}
    const cfg=win.AAA_COMMAND_CENTER_CONFIG;
    const redirect=approvedRedirect(win.location);
    if(!enabled(cfg)||!redirect) {render(doc,{state:"inactive"});return;}
    let client;
    try{client=await create(cfg);}catch{render(doc,{state:"unavailable"});doc.getElementById("command-refresh").hidden=true;return;}
    let active=false,auto=0,timer=null,revision=0,stopped=false,busy=false,subject=null;
    // Undefined means no SDK auth event has been observed; null means that an
    // observed event has no usable subject. This is intentionally in-memory.
    let observedSubject;
    const clear=()=>{if(timer!==null)win.clearTimeout(timer);timer=null;};
    const wipe=state=>{revision++;active=false;subject=null;clear();render(doc,{state});};
    function schedule(){
      clear();
      if(active&&!stopped&&!doc.hidden&&auto<maxAutomatic) timer=win.setTimeout(()=>{if(!doc.hidden){auto++;void refresh();}},refreshMs);
    }
    async function refresh(){
      if(stopped||busy)return;
      busy=true;
      const current=++revision;
      clear();
      render(doc,{state:"loading"});
      try {
        const result=await loadSnapshot(client,candidate=>{
          // getSession itself may resolve after an auth transition. Reject
          // its old subject before the RPC; bind before starting the RPC so an
          // event during the first load invalidates the response as well.
          if(stopped||revision!==current||
             (observedSubject!==undefined && observedSubject!==candidate))return false;
          subject=candidate;
          return true;
        });
        if(stopped||revision!==current)return;
        active=result.state==="ready";
        subject=active?result.subject:null;
        render(doc,result);
        schedule();
      } finally {busy=false;}
    }
    doc.getElementById("command-google").addEventListener("click",async()=>{
      wipe("loading");
      try {
        const {error}=await client.auth.signInWithOAuth({provider:"google",options:{redirectTo:redirect,queryParams:{prompt:"select_account"}}});
        if(error)wipe("loginFailed");
      } catch {wipe("loginFailed");}
    });
    doc.getElementById("command-signout").addEventListener("click",async()=>{
      observedSubject=null;wipe("signedOut");
      try{await client.auth.signOut({scope:"local"});}catch{}
    });
    doc.getElementById("command-refresh").addEventListener("click",()=>{auto=0;void refresh();});
    doc.addEventListener("visibilitychange",()=>{if(doc.hidden)clear();else {auto=0;schedule();}});
    win.addEventListener("pagehide",()=>{stopped=true;wipe("inactive");});
    win.addEventListener("pageshow",event=>{if(event.persisted){stopped=false;auto=0;void refresh();}});
    client.auth.onAuthStateChange?.((event,session)=>{
      // Only synchronous local state changes here: no SDK call inside the auth
      // callback, no additional requests, polling restart or write replay.
      if(event==="SIGNED_OUT"){observedSubject=null;wipe("signedOut");return;}
      if(event==="USER_UPDATED"){observedSubject=sessionSubject(session);wipe("denied");return;}
      if(!["INITIAL_SESSION","SIGNED_IN","TOKEN_REFRESHED","MFA_CHALLENGE_VERIFIED","PASSWORD_RECOVERY"].includes(event))return;
      const previous=observedSubject,next=sessionSubject(session);
      observedSubject=next;
      if(!next){wipe(event==="INITIAL_SESSION"&&!session?"signedOut":"denied");return;}
      if((subject&&subject!==next)||(previous&&previous!==next))wipe("denied");
    });
    await refresh();
  }
  const api={enabled,approvedRedirect,loopback,safeUrl,project,loadSnapshot,render,start,refreshMs,maxAutomatic};
  if(typeof module!=="undefined"&&module.exports)module.exports=api;
  else if(typeof window!=="undefined")void start(window,document);
})();
