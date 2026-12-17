"use strict";
(function(){
 const get=async p=>{const r=await fetch(p,{cache:"no-cache"});if(!r.ok)throw Error(p+" HTTP "+r.status);return r.json()};
 const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=String(text);if(cls)n.className=cls;return n};
 const fmt=n=>Number.isFinite(n)?n.toLocaleString("es-ES"):"N/D";
 function render(report,ledger,impact,build){
  const host=document.getElementById("masterRecovery");host.replaceChildren();
  host.append(el("h2","AAA MASTER RECOVERY · estado actual"),el("p","Auditoría del catálogo "+(report.generatedAt||"N/D")+" · SHA servido: "+(build?.sha||"N/D"),"muted"));
  host.append(el("p","La salud no equivale a cobertura. El catálogo no acredita cierre de incidencias hasta verificar la publicación. Facturación real: no certificada.","muted"));
  const grid=el("div",null,"grid");
  for(const [scope,c] of Object.entries(report.counts||{})){
   const node=el("article",null,"panel");node.append(el("h3",scope==="madrid"?"Madrid":"Worldwide"),el("p",fmt(c.events)+" eventos · "+fmt(c.venues)+" recintos"),el("p","HYPE pendientes: "+fmt(c.missingHypeAfter)),el("p","Coordenadas pendientes: "+fmt(c.missingCoordinatesAfter)),el("p","Precios pendientes: "+fmt(c.missingPrice)),el("p","Promotores pendientes: "+fmt(c.missingPromoter)),el("p","Créditos pendientes: "+fmt(c.missingCredits)),el("p","IMPACT medido: "+fmt(c.impactMeasured)));grid.append(node)
  }
  host.append(grid,el("p",fmt(report.deterministicRepairs)+" reparaciones deterministas de esta compilación · "+fmt(report.reconciled)+" incidencias reconciliadas con evidencia; ninguna cerrada por la compilación.","muted"));
  host.append(el("h3","Incidencias persistentes"),el("p",fmt(ledger.issues.length)+" registros · "+fmt(ledger.issues.filter(g=>g.state==="source_validated_publication_pending").length)+" recuperadas en origen · "+fmt(ledger.issues.filter(g=>g.state==="closed").length)+" cerradas"));
  const filter=el("input");filter.type="search";filter.placeholder="Filtrar motor, ID, prioridad o estado";filter.setAttribute("aria-label","Filtrar incidencias");const body=el("div");const count=el("p");const prev=el("button","Anterior"),next=el("button","Siguiente");let page=0;
  const draw=()=>{const q=filter.value.toLowerCase(),rows=ledger.issues.filter(g=>[g.process,g.entityId,g.priority,g.state,g.reason].join(" ").toLowerCase().includes(q));const size=50,max=Math.max(0,Math.ceil(rows.length/size)-1);page=Math.min(page,max);body.replaceChildren();for(const g of rows.slice(page*size,page*size+size)){const d=el("details");d.append(el("summary",g.priority+" · "+g.process+" · "+g.entityId+" · "+g.state),el("p","Motivo: "+g.reason+" · Intentos: "+fmt(g.attempts)),el("p","Bloqueo: "+(g.blocker||"N/D")+" · Próximo intento: "+(g.nextAttempt||"N/D")));body.append(d)}count.textContent=fmt(rows.length)+" resultados · Página "+(page+1)+" / "+(max+1);prev.disabled=page===0;next.disabled=page>=max;};
  filter.addEventListener("input",()=>{page=0;draw()});prev.addEventListener("click",()=>{page--;draw()});next.addEventListener("click",()=>{page++;draw()});host.append(filter,count,prev,next,body);draw();
  host.append(el("h3","IMPACT · calendario de investigación"),el("p",fmt(impact.queue.length)+" revisiones programadas · "+fmt(impact.unknown.length)+" eventos sin finalización documentada. La fecha anunciada no acredita celebración."));for(const x of impact.queue)host.append(el("p",x.dueLocalDate+" · D+"+x.day+" · "+x.title+" · "+x.timeZone+" · "+x.status+(x.endDateBasis==="derived_from_listed_madrid_times"?" · fecha inferida, pendiente de confirmación":"")));
 }
 async function load(){try{const data=await Promise.all([get("catalog/current-recovery.json"),get("catalog/recovery-ledger.json"),get("catalog/impact-schedule.json"),get("operations-build.json").catch(()=>null)]);render(...data)}catch(e){document.getElementById("masterRecovery").textContent="Telemetría no disponible: "+e.message}}
 const start=()=>{const host=el("section",null,"panel");host.id="masterRecovery";document.querySelector("main").append(host);load()};if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",start,{once:true});else start();
})();