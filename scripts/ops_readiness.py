#!/usr/bin/env python3
"""Private offline operational evidence. No scheduler, claim, retry, CI or external request."""
import argparse, collections, datetime as dt, hashlib, json, math, os, pathlib, re, shutil, sqlite3, stat, subprocess, sys, time
from zoneinfo import ZoneInfo
TZ=ZoneInfo("Europe/Madrid")
UTC=dt.timezone.utc
MODULE_SUFFIX={"aaa_hourly":"AAA-HOURLY","local_integrity":"LOCAL-INTEGRITY"}
ENGINE_NAMES=("Financial Engine","Integrity Engine","Self-Healing Engine","Worldwide Intelligence","City Intelligence","Artist Intelligence","Venue Intelligence","Promoter Intelligence","Label Intelligence","Ticket Intelligence","HYPE Engine 2.0.1","IMPACT Engine D+1/D+3/D+7","Historical Intelligence","Cultural Radar","Source Intelligence","Interlink Engine","Operations Intelligence")
ARTIFACT_FILES=("operations-build.json","agenda.json","catalog/world-events.json","catalog/intelligence-gaps.json","catalog/artist-links.json","catalog/artist-research-index.json","catalog/artist-identity-crosswalk.json","catalog/artist-research-progress.json","catalog/hype-recovery.json","catalog/impact-schedule.json","catalog/artist-research-queue.json","catalog/radar-queue.json","catalog/music-intelligence.json","catalog/music-research-queue.json","catalog/source-candidates.json","catalog/recovery-ledger.json","catalog/dice/manifest.json","catalog/dice/venues.json","catalog/dice/geography.json","catalog/dice/review.json","catalog/dice/candidate-links.json")
MAX_BYTES=20_000_000
class InvalidEvidence(ValueError):pass
def need(test,msg):
 if not test:raise InvalidEvidence(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def timeparse(s):
 try:t=dt.datetime.fromisoformat(s)
 except (TypeError,ValueError):raise InvalidEvidence("invalid timestamp")
 need(t.tzinfo is not None,"naive timestamp")
 return t
def canonical_slot(t):
 need(t.tzinfo is not None and not (t.minute or t.second or t.microsecond),"exact hourly slot required")
 need(t.astimezone(TZ).isoformat()==t.isoformat(),"noncanonical Madrid slot")
 return t
def expected_slots(start,end):
 start=canonical_slot(start).astimezone(UTC);need(end.tzinfo is not None,"naive end")
 end=end.astimezone(UTC)
 need(start<=end and end-start<=dt.timedelta(days=14),"window must be bounded to 14 days")
 # Schedule due at hh:01, then a ten-minute observation grace. UTC stepping handles DST folds/gaps.
 last=end-dt.timedelta(minutes=11)
 return [(start+dt.timedelta(hours=i)).astimezone(TZ) for i in range(max(0,(last-start)//dt.timedelta(hours=1)+1))]
def safe_bytes(p,max_bytes=MAX_BYTES):
 p=pathlib.Path(p);fd=os.open(str(p),os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
 with os.fdopen(fd,"rb") as f:
  before=os.fstat(f.fileno());need(stat.S_ISREG(before.st_mode) and before.st_size<=max_bytes,"invalid or oversized file")
  b=f.read(max_bytes+1);after=os.fstat(f.fileno())
  need(len(b)==after.st_size and (before.st_ino,before.st_size,before.st_mtime_ns)==(after.st_ino,after.st_size,after.st_mtime_ns),"file changed during read")
 need(p.lstat().st_ino==after.st_ino,"file replaced")
 return b
def strict_load(b):
 def pairs(x):
  d={}
  for k,v in x:
   need(k not in d,"duplicate JSON key");d[k]=v
  return d
 return json.loads(b,object_pairs_hook=pairs,parse_constant=lambda x:(_ for _ in ()).throw(InvalidEvidence("nonfinite JSON")))
def read_json(p):return strict_load(safe_bytes(p))
def write_exclusive(p,v):
 with os.fdopen(os.open(str(p),os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"wb") as f:
  b=(json.dumps(v,indent=2,sort_keys=True,ensure_ascii=False,allow_nan=False)+"\n").encode();f.write(b);f.flush();os.fsync(f.fileno())
 return sha(b)
def read_ledger(p):
 p=pathlib.Path(p).absolute();s=p.lstat()
 need(stat.S_ISREG(s.st_mode) and stat.S_IMODE(s.st_mode)==0o600 and s.st_uid==os.getuid(),"ledger must be private owner regular file")
 with sqlite3.connect(p.as_uri()+"?mode=ro",uri=True,timeout=5) as db:
  db.row_factory=sqlite3.Row;db.execute("PRAGMA query_only=ON");db.execute("PRAGMA trusted_schema=OFF")
  need(db.execute("PRAGMA journal_mode").fetchone()[0]=="delete","unsupported journal mode (do not create WAL/SHM)")
  db.execute("BEGIN")
  need(db.execute("PRAGMA quick_check").fetchone()[0]=="ok","execution ledger integrity")
  # Explicit projection: no tokens, other modules, payloads, private protocols or user rows.
  r=[dict(x) for x in db.execute("SELECT module,slot,state,start,deadline,finish FROM executions WHERE module IN (?,?) ORDER BY slot,module",tuple(MODULE_SUFFIX))]
  db.rollback()
 need(len(r)<=50000,"unbounded ledger")
 return r
def claim_state(row,slot,now):
 if row is None:return "missing"
 try:
  s,d,f=(row[k] for k in ("start","deadline","finish"));state=row["state"]
  need(type(s) in (float,int) and math.isfinite(s) and type(d) in (float,int) and math.isfinite(d),"invalid time")
  need(abs(s-slot.timestamp())<=5400 and abs((d-s)-1800)<1,"invalid clock/lease")
  need(s<=now.timestamp()+30,"future claim")
  if state=="running":
   need(f is None,"running has finish")
   return "expired_needs_reconcile" if d<now.timestamp() else "running"
  need(state in ("complete","blocked","failed") and type(f) in (float,int) and math.isfinite(f) and s<=f<=now.timestamp()+30,"invalid terminal record")
  return state
 except (KeyError,InvalidEvidence):return "invalid_ledger"
def check_report(p,module,slot,row):
 if not p.exists() and not p.is_symlink():return {"state":"missing"}
 try:
  raw=safe_bytes(p);d=strict_load(raw)
  info={"sha256":sha(raw),"reference":p.name}
  l=d.get("ledger");state="verified";stamp=d.get("utc")
  if l is None:
   # Earlier hourly reports predate the embedded ledger receipt. Bind exact key and
   # observed UTC to the real claim, but never upgrade that weaker evidence to modern verified.
   key=f"AAA/{slot.strftime('%Y-%m-%d')}/{slot.strftime('%H:01')}/{MODULE_SUFFIX[module]}"
   if module!="aaa_hourly" or d.get("key")!=key or row["state"]!="complete" or stamp is None:return {"state":"legacy_unrecognized",**info}
   state="legacy_key_time_bound"
  else:
   if not (l.get("module")==module and l.get("slot")==slot.isoformat() and l.get("state")==row["state"] and l.get("result")=="recorded"):return {"state":"mismatch",**info}
   if stamp is None and module=="local_integrity":
    stamp=d.get("status",{}).get("utc");state="legacy_timestamp_bound"
   if stamp is None:return {"state":"legacy_unrecognized",**info}
  utc=timeparse(stamp)
  return {"state":state if abs(utc.timestamp()-row["finish"])<=300 else "mismatch",**info}
 except (OSError,ValueError,TypeError,KeyError):return {"state":"invalid"}
def check_monitor(p,slot,refs):
 if not p.exists() and not p.is_symlink():return "missing"
 try:
  d=read_json(p);items=d["source_reports"]
  need(isinstance(items,list) and len(items)==2,"source pair")
  mapped={r["reference"]:r["sha256"] for r in items}
  return "verified" if d["slot"]==slot.isoformat() and mapped==refs else "mismatch"
 except (OSError,ValueError,TypeError,KeyError):return "invalid"
def audit_slots(rows,reports,start,end):
 slots=expected_slots(start,end);need(slots,"no due slots")
 index={}
 for r in rows:
  k=(r["module"],r["slot"])
  need(k not in index,"duplicate claim")
  index[k]=r
 names=collections.Counter(t.strftime("%Y%m%d-%H01") for t in slots)
 states=collections.Counter();evidence=collections.Counter();monitors=collections.Counter();misses=[];windows=[];active=None;issues=[];latest=None
 for t in slots:
  iso=t.isoformat();stem=t.strftime("%Y%m%d-%H01");pair={};refs={}
  for mod,suffix in MODULE_SUFFIX.items():
   r=index.get((mod,iso));s=claim_state(r,t,end);states[s]+=1
   ev={"state":"not_terminal"}
   if s in ("complete","blocked","failed"):
    # Legacy report filenames cannot distinguish repeated DST local hours; do not certify either.
    ev={"state":"ambiguous_local_filename"} if names[stem]>1 else check_report(reports/(stem+"-"+suffix+".json"),mod,t,r)
    if ev["state"] in ("verified","legacy_key_time_bound","legacy_timestamp_bound"):refs[ev["reference"]]=ev["sha256"]
   evidence[ev["state"]]+=1
   pair[mod]={"claim":s,"evidence":ev["state"]}
   if s!="complete" or ev["state"]!="verified":issues.append({"slot":iso,"module":mod,"claim":s,"evidence":ev["state"]})
  mon=check_monitor(reports/(stem+"-MONITOR.json"),t,refs) if len(refs)==2 else "pair_not_verified"
  monitors[mon]+=1
  miss=[mod for mod,x in pair.items() if x["claim"]=="missing"]
  if miss:
   misses.append({"slot":iso,"modules":miss})
   if active is None:
    active={"start":iso,"end":iso,"hours":1};windows.append(active)
   else:active["end"]=iso;active["hours"]+=1
  else:active=None
  latest={"slot":iso,"claims":pair,"monitor":mon}
 return {"expected_slots":len(slots),"expected_claims":len(slots)*2,"claim_states":dict(states),"evidence_states":dict(evidence),"monitor_states":dict(monitors),"missing_claims":states["missing"],"missed_slots":misses,"missed_hour_windows":windows,"issues":issues,"latest":latest,"latest_pair_verified":all(x=={"claim":"complete","evidence":"verified"} for x in latest["claims"].values()) and latest["monitor"]=="verified","retry_or_backfill_performed":False,"cause_of_missed_claims":None,"scope":"observed ledger/evidence only; missing claims do not establish host outage cause; no schedule or reconciliation action"}
def bridge_evidence(bridge,reports):
 # Read-only optimistic snapshot, no lock file opened or changed. Select only AAA
 # hourly/monitor refs from two authorized operational indices, never private content.
 try:
  mp=bridge/"manifest.json";first=safe_bytes(mp);m=strict_load(first)
  relevant={};mismatch=[];index_checks={}
  for folder in ("04_EXECUTION_RESULTS","05_AGENT_STATUS"):
   raw=safe_bytes(bridge/folder/"index.json");files=strict_load(raw)["files"]
   good=m["folders"][folder]=={"references":len(files),"sha256":sha(raw)}
   index_checks[folder]=good
   if not good:continue
   for entry in files:
    ref=entry.get("reference")
    if not isinstance(ref,str) or not re.fullmatch(r"reports/\d{8}-\d{4}-(?:AAA-HOURLY|LOCAL-INTEGRITY|MONITOR)\.json",ref):continue
    need(set(entry)=={"reference","sha256","bytes"} and re.fullmatch(r"[a-f0-9]{64}",entry["sha256"]) and type(entry["bytes"]) is int and 0<=entry["bytes"]<=MAX_BYTES,"invalid operational index entry")
    if ref in relevant and relevant[ref]!=entry:mismatch.append(ref)
    relevant[ref]=entry
  for ref,e in relevant.items():
   try:
    raw=safe_bytes(reports/pathlib.Path(ref).name)
    if len(raw)!=e["bytes"] or sha(raw)!=e["sha256"]:mismatch.append(ref)
   except (OSError,InvalidEvidence):mismatch.append(ref)
  end=safe_bytes(mp)
  if first!=end:return {"state":"concurrent_manifest_change","matching_unique_reports":None,"scope":"retry next existing slot; no lock/write"}
  return {"state":"verified" if relevant and not mismatch and all(index_checks.values()) else "mismatch","manifest_sha256":sha(first),"index_checks":index_checks,"matching_unique_reports":len(relevant)-len(set(mismatch)),"mismatch_references":sorted(set(mismatch)),"latest_bound_references":sorted(ref for ref in relevant if ref not in mismatch)[-3:],"scope":"only operational refs; inconsistency can be concurrent writer; no other private scope read"}
 except (OSError,ValueError,TypeError,KeyError):return {"state":"unverified","matching_unique_reports":None}
def city_venue_summary(d):
 need(d.get("mode")=="independent_city_venue_evidence_readiness" and d.get("sourceContentReverified") is False and all(d.get(k) is None for k in ("verifiedCityCoverage","verifiedVenueCoverage","confirmedEntranceCoordinates")),"unexpected city venue coverage assertion")
 c=d["counts"];a=d["addressStates"];v=d["coordinateStates"];q=d["diceQuarantine"]
 need(all(isinstance(x,dict) and all(type(n) is int and n>=0 for n in x.values()) for x in (c,a,v)),"invalid city venue counters")
 need(c["events"]==len(d["eventRows"]) and c["venues"]==len(d["venueRows"])==sum(a.values())==sum(v.values()) and c["exact_event_venue_links"]+c["unresolved_event_venue_links"]==c["events"],"inconsistent city venue counts")
 need(q.get("canonicalContribution")==0 and q.get("automaticMerges")==0 and q.get("state")=="quarantine_metadata_consistent" and q.get("checksPassed")==q.get("checksTotal"),"DICE quarantine not reconciled")
 return {"counts":c,"addressStates":a,"coordinateStates":v,"cityGroups":len(d["cityRows"]),"diceQuarantine":q,"verifiedCityCoverage":None,"verifiedVenueCoverage":None,"confirmedEntranceCoordinates":None}
def artist_index_parity(graph,published_graph,index,published_index):
 need(graph==published_graph,"recomputed artist graph differs from public graph")
 need(index.get("schemaVersion")==published_index.get("schemaVersion")==1 and index.get("byArtist")==published_index.get("byArtist")==graph.get("byArtist"),"recomputed artist index edge mismatch")
 fields=("profileIds","identityGroups","extraAliasIndexEntries")
 need(all(type(index.get(k)) is int and index[k]>=0 and index[k]==published_index.get(k) for k in fields),"artist index count mismatch")
 def structure(d):
  rows=d["rows"];need(len(rows)==d["identityGroups"] and len({r["id"] for r in rows})==len(rows),"duplicate artist index group")
  members=[p for r in rows for p in r["profileIds"]];need(len(members)==len(set(members))==d["profileIds"]==len(d["byArtist"]) and set(members)==set(d["byArtist"]),"artist index membership mismatch")
  need(all(r["id"] in r["profileIds"] and all(d["byArtist"][p]==r["eventIds"] for p in r["profileIds"]) for r in rows),"artist index member edges mismatch")
  return {r["id"]:{k:r[k] for k in ("name","profileIds","eventIds","source")} for r in rows}
 need(structure(index)==structure(published_index),"published artist index structural mismatch")
 return {k:index[k] for k in fields}|{"edges":sum(len(v) for v in index["byArtist"].values()),"exactGraphParity":True,"exactIndexStructureParity":True,"dateDependentReviewStatusParityCertified":False}
def measured_impact_count(events,generated_at):
 from audit_intelligence_gaps import measured_score
 day=timeparse(generated_at.replace("Z","+00:00")).astimezone(UTC).date().isoformat()
 return sum(measured_score(e,day) is not None for e in events)
def impact_readiness_summary(d,expected,inputs,schedule,measured_count):
 need(d.get("mode")=="offline_exact_schedule_parity" and d.get("generatedAt")==schedule.get("generatedAt") and d.get("inputSha256")==inputs,"impact schedule source/time binding mismatch")
 q=d["summary"];rows=d["events"]
 need(q.get("attendanceVerified",False) is None and q.get("sourceRightsVerified",False) is None,"unsupported impact attendance/rights assertion")
 need(len(rows)==len(expected)==q["totalEvents"] and {(r["scope"],r["eventId"]) for r in rows}==expected,"impact exact scoped event identity mismatch")
 state=collections.Counter(r["state"] for r in rows);need(set(state)<={"scheduled","unknown","excluded"} and state["scheduled"]==q["scheduledEvents"] and state["unknown"]==q["unknownEndEvents"] and state["excluded"]==q["excludedEvents"] and sum(state.values())==len(rows),"impact event partition mismatch")
 slots={};unknown={};excluded=set()
 for r in rows:
  if r["state"]=="scheduled":
   need([x["day"] for x in r["reviewSlots"]]==[1,3,7],"impact review-day partition mismatch")
   for x in r["reviewSlots"]:slots[f'{r["scope"]}:{r["eventId"]}:D+{x["day"]}']=(x["dueLocalDate"],x["status"])
  else:
   need(r["reviewSlots"]==[] and r["measuredScore"] is None,"unknown/excluded impact row cannot schedule or measure")
   if r["state"]=="unknown":unknown[(r["scope"],r["eventId"])]=r["reason"]
   else:excluded.add(r["eventId"])
 expected_slots={x["id"]:(x["dueLocalDate"],x["status"]) for x in schedule["queue"]};expected_unknown={(x["scope"],x["eventId"]):x["reason"] for x in schedule["unknown"]};need(len(expected_slots)==len(schedule["queue"])==len(slots)==q["reviewSlots"]==3*q["scheduledEvents"] and slots==expected_slots and len(expected_unknown)==len(schedule["unknown"]) and unknown==expected_unknown and len(set(schedule["excluded"]))==len(schedule["excluded"]) and excluded==set(schedule["excluded"]),"impact exact published schedule/unknown/excluded mismatch")
 need(q["reviewStates"]==dict(collections.Counter(v[1] for v in slots.values())) and q["celebrationEvidenceStates"]==dict(collections.Counter(r["celebrationEvidence"] for r in rows)),"impact review/celebration counters mismatch")
 need(q["measuredEvents"]==sum(r["measuredScore"] is not None for r in rows) and q["catalogueMeasuredEventsUtc"]==sum(r["catalogueMeasuredScoreUtc"] is not None for r in rows)==measured_count,"impact measured evidence count mismatch")
 return q|{"inputSha256":inputs,"exactPublishedScheduleParity":True,"scope":"independent local calendar/measurement-guard parity; no attendance, source rights or continuous jobs certified"}
def artist_credit_summary(d,expected,inputs,gap_expected,as_of):
 need(d.get("mode")=="offline_event_credit_evidence_classification" and d.get("asOf")==as_of and d.get("inputSha256")==inputs,"artist credit source/date binding mismatch")
 q=d["summary"];rows=d["events"]
 need(all(k in q and q[k] is None for k in ("sourceRightsVerified","performancesVerified","measuredArtistScore")),"unsupported artist rights/performance/score assertion")
 need(len(rows)==len(expected)==q["totalEvents"] and {(r["scope"],r["eventId"]) for r in rows}==expected,"artist exact scoped event identity mismatch")
 need(all(all(k in r and r[k] is None for k in ("sourceRightsVerified","performanceVerified","score")) and type(r["creditsUnknown"]) is bool for r in rows),"unsupported artist event measurement assertion")
 for r in rows:
  for field in ("listedNames","explicitProfileIds","coveredNames","evidenceArtistIds","uncoveredNames"):
   v=r[field];need(isinstance(v,list) and all(isinstance(x,str) and x.strip()==x and x for x in v) and len(v)==len(set(v)),"invalid artist credit names/ids")
  need(set(r["coveredNames"])<=set(r["listedNames"]) and set(r["evidenceArtistIds"])<=set(r["explicitProfileIds"]) and r["uncoveredNames"]==[x for x in r["listedNames"] if x not in r["coveredNames"]] and r["creditsUnknown"]==(not (r["listedNames"] or r["explicitProfileIds"])),"artist evidence scope mismatch")
  need(r["classification"]=="linked_structural_claim" or not (r["coveredNames"] or r["evidenceArtistIds"]),"held artist evidence cannot become linked")
 counts=collections.Counter(r["classification"] for r in rows)
 need(q["classifications"]==dict(counts) and q["linkedStructuralClaims"]==counts["linked_structural_claim"] and q["explicitProfileLinks"]==sum(len(r["explicitProfileIds"]) for r in rows) and q["linkedEvidenceNames"]==sum(len(r["coveredNames"]) for r in rows) and q["linkedEvidenceIds"]==sum(len(r["evidenceArtistIds"]) for r in rows) and q["creditsUnknown"]==sum(r["creditsUnknown"] for r in rows),"artist aggregate mismatch")
 need({(r["scope"],r["eventId"]) for r in rows if r["creditsUnknown"]}==gap_expected and len(gap_expected)==q["creditsUnknown"],"artist gap IDs differ from independently recomputed audit")
 return q|{"inputSha256":inputs,"exactGapParity":True,"scope":"existing exact structured partial claims; nominal credits, rights holds and unknowns remain separate, no source content or performance verification"}
def historical_readiness_summary(d,expected,inputs,gap_expected,as_of):
 need(d.get("mode")=="offline_existing_claims_only" and d.get("asOf")==as_of and d.get("inputSha256")==inputs,"historical report source/date binding mismatch")
 q=d["summary"];rows=d["events"]
 need(all(k in q and q[k] is None for k in ("attendanceVerified","measuredImpact","sourceRightsVerified")),"unsupported historical attendance/impact/rights assertion")
 need(len(rows)==len(expected)==q["total"] and {(r["scope"],r["eventId"]) for r in rows}==expected,"historical exact scoped event identity mismatch")
 need(all(r.get("attendanceVerified",False) is None and r.get("impactScore",False) is None and type(r["activePast"]) is bool and type(r["historicalGap"]) is bool and type(r["heldClaim"]) is bool for r in rows),"unsupported historical measured event assertion")
 counts=collections.Counter(r["classification"] for r in rows);dated=counts["held_dated_post_event"];legacy=counts["held_undated_legacy"];past=sum(r["activePast"] for r in rows);gaps=sum(r["historicalGap"] for r in rows)
 need(q["classifications"]==dict(counts) and q["datedPostEventClaims"]==dated and q["undatedLegacyClaims"]==legacy and q["activePast"]==past==dated+legacy+gaps and q["historicalGaps"]==gaps and q["cancelled"]==counts["cancelled"] and q["postponed"]==counts["postponed"],"historical evidence partition mismatch")
 need(all(r["heldClaim"]==(r["classification"] in ("held_dated_post_event","held_undated_legacy")) and r["historicalGap"]==(r["activePast"] and not r["heldClaim"]) for r in rows),"historical row classification mismatch")
 need({(r["scope"],r["eventId"]) for r in rows if r["historicalGap"]}==gap_expected and len(gap_expected)==gaps,"historical gap IDs differ from independently recomputed audit")
 return q|{"inputSha256":inputs,"exactGapParity":True,"scope":"existing stored historical claims; dated and undated separated, no content or rights revalidation"}
def worldwide_readiness_summary(d,expected):
 from worldwide_readiness import horizon,metric
 need(d.get("mode")=="independent_worldwide_inventory_readiness" and d.get("globalCoverageVerified",False) is None and d.get("actualAvailabilityCoverage",False) is None and d.get("externalIngestionExecuted") is False and d.get("sourceContentReverified") is False,"unsupported worldwide coverage/ingestion assertion")
 need(d["horizonEndInclusive"]==horizon(d["asOf"]),"worldwide calendar horizon mismatch")
 rows=d["eventRows"];m=d["marketRows"];co=d["countryRows"];reg=d["sourceRegistryRows"];c=d["counts"]
 need(len(rows)==len(expected)==c["events"] and {(x["scope"],x["eventId"]) for x in rows}==expected,"worldwide exact event identity mismatch")
 need(c["madridMarketEvents"]+c["worldEvents"]==len(rows) and c["madridMarketEvents"]==sum(r["scope"]=="madrid_market" for r in rows) and c["marketRows"]==len(m) and c["countryRows"]==len(co) and c["sourceRegistryRows"]==len(reg),"worldwide inventory count mismatch")
 need(all(r.get("sourceEligibility") is False and all(k in r and r[k] is None for k in ("actualOccurrenceVerified","actualAvailabilityVerified","globalCoverageVerified")) for r in rows) and all(r.get("eligible") is False for r in reg) and c["eligibleEventSources"]==c["eligibleRegistrySources"]==c["networkRequests"]==0,"unsupported worldwide source acquisition or actual coverage")
 need(len({(r["scope"],r["country"],r["city"]) for r in m})==len(m) and len({(r["scope"],r["country"]) for r in co})==len(co) and all(r.get("verifiedCoverage",False) is None for r in m+co),"duplicate worldwide market/country or unsupported coverage")
 need(d["inventory"]==metric(rows) and sum(r["stats"]["listedRecords"] for r in m)==sum(r["stats"]["listedRecords"] for r in co)==len(rows) and sum(r["stats"]["announcedInHorizon"] for r in m)==sum(r["stats"]["announcedInHorizon"] for r in co)==d["inventory"]["announcedInHorizon"],"worldwide scope counters mismatch")
 need(all(r["announcedInHorizon"]==(r["listingStatus"]=="announced" and r["timeState"] in ("starts_today","overlapping_horizon_started","future_within_horizon")) for r in rows),"worldwide announced horizon status mismatch")
 need(all(type(v) is int and v>=0 for v in c.values()),"invalid worldwide counters")
 return {k:d[k] for k in ("asOf","horizonEndInclusive","counts","inventory","sourceEligibilityReasons","globalCoverageVerified","actualAvailabilityCoverage","externalIngestionExecuted","sourceContentReverified")}
def ticket_readiness_summary(d,expected):
 need(d.get("mode")=="independent_ticket_readiness" and d.get("sourceContentReverified") is False and all(k in d and d[k] is None for k in ("currentStockCoverage","commercialRightsCoverage","salesCoverage")),"unexpected ticket coverage assertion")
 rows=d["rows"];c=d["counts"]
 need(isinstance(rows,list) and isinstance(c,dict) and len(rows)==len(expected)==c.get("events"),"ticket event scope count mismatch")
 need({(x["scope"],x["eventId"]) for x in rows}==expected,"ticket exact event identity mismatch")
 need(all(isinstance(x,dict) and all(k in x and x[k] is None for k in ("actualCurrentInventory","salesCount","checkoutTotal","commercialRightsVerified")) for x in rows),"unsupported ticket inventory, checkout, rights or sales assertion")
 ads=[a for x in rows for a in x["advertisedTariffs"]]
 need(all(a.get("currentOfferVerified") is False for a in ads) and all(x["availabilityObservation"] is None or x["availabilityObservation"].get("currentInventoryVerified") is False for x in rows),"unsupported current offer assertion")
 for key,field,items in (("numericPriceStates","numericPriceState",rows),("availabilityStates","availabilityState",rows),("ticketLinkStates","ticketLinkState",rows),("advertisedTariffStates","state",ads)):
  need(d[key]==dict(collections.Counter(x[field] for x in items)),"ticket evidence count mismatch: "+key)
 actual={"events":len(rows),"eventsWithDatedSourceBoundAdvertisedTariffs":sum(any(a["state"]=="dated_source_bound_advertised_tariff" for a in x["advertisedTariffs"]) for x in rows),"historicalPriceObservations":sum(len(x["historicalPriceObservations"]) for x in rows),"priceConflictHeld":sum(x["priceConflictHeld"] for x in rows),"guestListTextUnstructured":sum(x["guestListTextUnstructured"] for x in rows),"invalidRecords":sum(sum(x["invalidRecords"].values()) for x in rows),"actualInventoryVerified":0,"checkoutVerified":0,"salesVerified":0}
 need(c==actual and all(type(n) is int and n>=0 for n in c.values()),"ticket aggregate mismatch")
 return {k:d[k] for k in ("counts","numericPriceStates","availabilityStates","ticketLinkStates","advertisedTariffStates","currentStockCoverage","commercialRightsCoverage","salesCoverage","sourceContentReverified")}
def promoter_queue_summary(d):
 need(d.get("mode")=="independent_promoter_role_queue" and d.get("globalCoverage") is None and d.get("verifiedPromoterRoles") is None,"unexpected promoter queue scope")
 fields=("events","knownProfileNames","namedRoleClaims","unknownRoleEvents","primaryListDisagreements","matchedRoleProfiles","unmatchedRoleProfiles","legacyEventEvidence","invalidRoleEvidenceRecords","evidenceReadyRoleClaims","pendingTasks")
 need(all(type(d.get(k)) is int and d[k]>=0 for k in fields),"invalid promoter queue counters")
 need(d["matchedRoleProfiles"]+d["unmatchedRoleProfiles"]==d["namedRoleClaims"] and d["pendingTasks"]+d["evidenceReadyRoleClaims"]==d["namedRoleClaims"]+d["unknownRoleEvents"],"inconsistent promoter queue counters")
 return {k:d[k] for k in fields}|{"globalCoverage":None,"verifiedPromoterRoles":None}
def label_queue_summary(d):
 need(isinstance(d,dict) and d.get("schemaVersion")==1 and d.get("mode")=="independent_label_review_queue","invalid independent label queue")
 rows=d.get("rows");queue=d.get("queue");unresolved=d.get("unresolvedLabelLinks")
 need(isinstance(rows,list) and isinstance(queue,list) and isinstance(unresolved,list),"label queue shape")
 need(len({x["taskId"] for x in queue})==len(queue),"duplicate label task")
 ready=sum(x.get("status")=="evidence_ready" for x in queue);pending=sum(x.get("status")=="pending" for x in queue)
 partial=sum(x.get("state")=="partial_evidence_recorded" for x in rows)
 need(ready+pending==len(queue) and len(rows)==d.get("knownLabels") and partial==d.get("partialEvidenceLabels") and pending==d.get("pendingKnownTasks") and ready==d.get("evidenceReadyTasks") and d.get("globalCoverage") is None and d.get("completeLabels") is None,"label queue count or unsupported completeness")
 return {"known_labels":len(rows),"partial_labels":partial,"evidence_ready_tasks":ready,"pending_known_tasks":pending,"unresolved_label_links":len(unresolved),"global_coverage":None}
def fixture_metrics():
 return {"events":0,"madrid":0,"world":0,"venues":0,"countries":0,"cities":0,"gaps":{},"reason_counts":{},"graph":{},"hype":{},"impact":{},"artist":{},"radar":{},"music":{},"label":None,"source":{},"recovery":{}}
def load_metrics(root,expected_sha):
 d={};inputs={}
 for file in ARTIFACT_FILES:
  raw=safe_bytes(root/file);d[file]=strict_load(raw);inputs[file]=sha(raw)
 build=d["operations-build.json"];need(build["sha"]==expected_sha,"public build SHA mismatch")
 m,w=d["agenda.json"],d["catalog/world-events.json"];es=m["events"]+w["events"]
 need(len({e["id"] for e in es})==len(es),"duplicate event IDs")
 g=d["catalog/intelligence-gaps.json"];actual=dict(collections.Counter(x["process"] for x in g["gaps"]))
 need(actual==g["counts"] and g["commit"]==expected_sha and len({x["id"] for x in g["gaps"]})==len(g["gaps"]),"gap revision or count mismatch")
 graph=d["catalog/artist-links.json"];need(len(graph["events"])==len(es) and graph["stats"]["events"]==len(es),"relationship scope mismatch")
 h=d["catalog/hype-recovery.json"];need(h["combined"]["total"]==len(es),"HYPE coverage mismatch")
 impact=d["catalog/impact-schedule.json"];ar=d["catalog/artist-research-queue.json"];rad=d["catalog/radar-queue.json"]
 music=d["catalog/music-intelligence.json"];mq=d["catalog/music-research-queue.json"]
 src=d["catalog/source-candidates.json"];rec=d["catalog/recovery-ledger.json"]
 labels=g.get("labelResearch");label=label_queue_summary(labels) if isinstance(labels,dict) and labels.get("mode")=="independent_label_review_queue" else None
 return {"build":build,"inputs_sha256":inputs,"events":len(es),"madrid":len(m["events"]),"world":len(w["events"]),"venues":len(m["venues"])+len(w["venues"]),"countries":len(graph["byCountry"]),"cities":len(graph["byCity"]),"gaps":g["counts"],"reason_counts":dict(collections.Counter(x["reason"].split(":")[0] for x in g["gaps"])),"graph":graph["stats"],"hype":h["combined"],"impact":{"review_records":len(impact["queue"]),"unknown_events":len(impact["unknown"]),"excluded_events":len(impact["excluded"]),"review_states":dict(collections.Counter(x["status"] for x in impact["queue"])),"celebration_states":dict(collections.Counter(x["celebration"] for x in impact["queue"])),"measured_events":measured_impact_count(es,impact["generatedAt"])},"artist":{"profiles":ar["totalArtists"],"reviewed":ar["reviewedArtists"],"active_workers":ar.get("activeWorkers"),"eta":ar.get("eta")},"radar":{"leads":len(rad["rows"]),"rejected":len(rad["rejected"])},"label":label,"music":{"labels":len(music["labels"]),"tracks":len(music["tracks"]),"sets":len(music["sets"]),"source_records":len(music["sources"]),"evidence_records":len(music["evidence"]),"linked_profiles":mq["linkedProfiles"]},"source":{"madrid_registry":len(m["sourceRegistry"]),"world_registry":len(w["sources"]),"candidate_entries":len(src["entries"]),"new_source_requests":0},"recovery":{"published_ledger_issues":len(rec["issues"]),"published_states":dict(collections.Counter(x["state"] for x in rec["issues"]))}}
def finance_summary(p,end):
 if p is None:return None
 raw=safe_bytes(p);d=strict_load(raw);stamp=timeparse(d["utc"])
 age=(end.astimezone(UTC)-stamp.astimezone(UTC)).total_seconds()
 need(age>=0,"future finance report")
 return {"report_sha256":sha(raw),"age_hours":round(age/3600,3),"fresh_within_24h":age<=86400,"providers_reviewed":d["providerChecksToday"],"providers_total":len(d["providers"]),"all_providers_certified":bool(d["allProviderCertified"]),"historic_certified":bool(d["totalHistoricCertified"]),"reported_incremental_eur":d["verifiedIncrementalOperationsEUR"]}
def engine_matrix(m,r,ops,finance):
 gaps=m["gaps"];reasons=m["reason_counts"];graph=m["graph"]
 passed=lambda n:r.get(n,{}).get("exit_code")==0
 impact_pass=passed("impact_readiness") and passed("impact_readiness_tests") and r.get("impact_readiness",{}).get("metrics",{}).get("exactPublishedScheduleParity") is True
 artist_pass=passed("artist_credit_readiness") and passed("artist_credit_tests") and r.get("artist_credit_readiness",{}).get("metrics",{}).get("exactGapParity") is True and r.get("artist_credit_readiness",{}).get("metrics",{}).get("linkedStructuralClaims",0)>0
 history_pass=passed("historical_readiness") and passed("historical_readiness_tests") and r.get("historical_readiness",{}).get("metrics",{}).get("exactGapParity") is True
 world_pass=passed("worldwide_readiness") and passed("worldwide_tests") and r.get("worldwide_readiness",{}).get("metrics",{}).get("counts",{}).get("worldEvents",0)>0
 ticket_pass=passed("ticket_readiness") and passed("ticket_tests") and r.get("ticket_readiness",{}).get("metrics",{}).get("counts",{}).get("eventsWithDatedSourceBoundAdvertisedTariffs",0)>0
 def row(i,state,metrics,checks,remain):
  return {"id":f"P3-{i:02}","name":ENGINE_NAMES[i-1],"state":state,"metrics":metrics,"local_checks":{n:r.get(n) for n in checks},"continuous_external_execution_certified":False,"next_validation":remain}
 # A passing local check proves only its bounded operation, never ongoing external ingestion.
 return [
 row(1,"evidence_missing" if finance is None else "partial_finance_evidence" if finance["fresh_within_24h"] else "stale_evidence",finance or {"providers_reviewed":None,"historic_certified":False},["cost_guard"],"Historical provider reconciliation and live billing remain open."),
 row(2,"offline_artifact_pass" if passed("artifact") else "unverified",{"events":m["events"],"venues":m["venues"]},["artifact","catalog_tests"],"Source factual correctness/continuous operation not implied."),
 row(3,"dry_run_executed" if passed("recovery") else "unverified",m["recovery"]|{"run_result":r.get("recovery",{}).get("metrics")},["recovery","recovery_tests"],"Publish/rollback/real private recovery separate; no automatic action."),
 row(4,"independent_worldwide_inventory_readiness_executed" if world_pass else "published_inventory_only",{"madrid":m["madrid"],"world":m["world"],"countries":m["countries"],"cities":m["cities"],"independent_worldwide_readiness":r.get("worldwide_readiness",{}).get("metrics") if world_pass else None},["worldwide_readiness","worldwide_tests","artifact"],"Rolling calendar horizon and exact stored inventory only; no external ingest, global coverage or actual availability verified."),
 row(5,"independent_city_readiness_executed" if passed("city_venue") and passed("city_venue_tests") else "gap_inventory_executed" if passed("gaps") else "inventory_only",{"city_keys":m["cities"],"published_gap_records":gaps.get("City Intelligence",0),"independent_city_venue_readiness":r.get("city_venue",{}).get("metrics") if passed("city_venue") and passed("city_venue_tests") else None},["city_venue","city_venue_tests","gaps"],"Exact market key audit is not municipal identity, source coverage or independent external operation."),
 row(6,"independent_artist_credit_readiness_executed" if artist_pass else "queue_executed" if passed("artist_queue") else "inventory_only",m["artist"]|{"credit_gaps":gaps.get("Global Artist Intelligence",0),"independent_artist_credit_readiness":r.get("artist_credit_readiness",{}).get("metrics") if artist_pass else None},["artist_credit_readiness","artist_credit_tests","artist_queue","artist_tests","gaps"],"Existing exact structural partial credit claims only; source rights, factual performance, full identity/lineup and global coverage remain unverified."),
 row(7,"independent_venue_readiness_executed" if passed("city_venue") and passed("city_venue_tests") else "gap_inventory_executed" if passed("gaps") else "inventory_only",{"venues":m["venues"],"coordinate_gaps":reasons.get("coordinates_unknown",0),"address_gaps":reasons.get("address_unknown",0),"independent_city_venue_readiness":r.get("city_venue",{}).get("metrics") if passed("city_venue") and passed("city_venue_tests") else None},["city_venue","city_venue_tests","gaps"],"Recorded source-bound coordinate pairs are not freshly verified entrances; coordinate/address truth remains bounded."),
 row(8,"independent_promoter_queue_executed" if passed("promoter_queue") and passed("promoter_tests") else "inventory_only",{"event_promoter_unknown":reasons.get("promoter_unknown",0),"combined_promoter_label_gap_records":gaps.get("Promoter & Label Intelligence",0),"graph_promoter_keys":graph.get("promotersWithEvents"),"independent_promoter_queue":r.get("promoter_queue",{}).get("metrics") if passed("promoter_queue") and passed("promoter_tests") else None},["promoter_queue","promoter_tests","gaps"],"Independent role-review queue executed locally; no newly verified organizer, source content or global coverage asserted."),
 row(9,"independent_label_queue_executed" if passed("label_queue") else "music_validator_executed" if passed("music_validate") else "inventory_only",{"label_profiles":m["music"].get("labels"),"label_artist_links":graph.get("labelArtistLinks"),"published_label_queue":m.get("label"),"independent_label_queue":r.get("label_queue",{}).get("metrics") if passed("label_queue") else None},["label_queue","label_tests","music_validate","music_queue"],"Independent direct-role evidence queue executed locally; source content, label identities, global coverage and continuous operation remain open."),
 row(10,"independent_ticket_readiness_executed" if ticket_pass else "gap_inventory_executed" if passed("gaps") else "inventory_only",{"price_unknown":reasons.get("price_unknown",0),"events":m["events"],"independent_ticket_readiness":r.get("ticket_readiness",{}).get("metrics") if ticket_pass else None},["ticket_readiness","ticket_tests","gaps"],"Stored advertised tariff and named-channel status only; current offer, stock, sales, commercial rights and global coverage not verified."),
 row(11,"editorial_calculation_executed" if passed("hype") else "inventory_only",m["hype"],["hype","hype_tests"],"Editorial scores are not measured demand."),
 row(12,"independent_impact_schedule_readiness_executed" if impact_pass else "schedule_executed" if passed("impact") else "inventory_only",m["impact"]|{"independent_impact_readiness":r.get("impact_readiness",{}).get("metrics") if impact_pass else None},["impact_readiness","impact_readiness_tests","impact","impact_tests"],"Exact stored schedule and measurement guard, not confirmed celebration, attendance, measurement coverage or actual recurring job execution."),
 row(13,"independent_historical_readiness_executed" if history_pass else "gap_inventory_executed" if passed("gaps") else "inventory_only",{"history_unverified":reasons.get("history_unverified",0),"independent_historical_readiness":r.get("historical_readiness",{}).get("metrics") if history_pass else None},["historical_readiness","historical_readiness_tests","gaps","history_tests"],"Existing dated and undated historical claims only; real occurrence/source, rights, attendance, IMPACT and global completeness remain separate."),
 row(14,"queue_executed" if passed("radar") else "inventory_only",m["radar"],["radar","radar_tests"],"Lead/date status not confirmed event."),
 row(15,"policy_tested" if passed("source_policy") else "inventory_only",m["source"],["source_policy"],"Robots fixture PASS is not current source permissions or data rights."),
 row(16,"graph_executed" if passed("artist_graph") and passed("artist_identity") else "inventory_only",graph,["artist_graph","artist_identity"],"Nominal links separated; ambiguous identities require evidence."),
 row(17,"latest_monitor_verified" if ops["latest_pair_verified"] else "monitor_evidence_partial",{"latest_pair_verified":ops["latest_pair_verified"],"missing_claims":ops.get("missing_claims"),"expected_claims":ops.get("expected_claims")},["artifact","identity_readiness"],"No independent engine uptime/ETA certified; missed claims retained."),
 ]
def verify_source_tree(source,base_git,expected_sha):
 # Every executed dependency comes from the exact locally available release tree.
 # Only the three explicitly reviewed candidate scripts and their documentation
 # may differ; no arbitrary extra importable file accepted.
 need(source.resolve()!=base_git.resolve() and not (source/".git").exists(),"require isolated source archive")
 allowed={"scripts/ops_readiness.py","scripts/test_ops_readiness.py","scripts/test-command-center-policy.sql","docs/operations-evidence-audit.md","scripts/promoter_research_queue.py","scripts/test-promoter-research-queue.py","scripts/city_venue_readiness.py","scripts/test-city-venue-readiness.py","scripts/ticket_readiness.py","scripts/test-ticket-readiness.py","docs/ticket-evidence-readiness.md","scripts/worldwide_readiness.py","scripts/test-worldwide-readiness.py","docs/worldwide-inventory-readiness.md","scripts/historical_readiness.py","scripts/test-historical-readiness.py","docs/HISTORICAL-READINESS.md","scripts/artist_credit_readiness.py","scripts/test-artist-credit-readiness.py","docs/ARTIST-CREDIT-READINESS.md","scripts/impact_readiness.py","scripts/test-impact-readiness.py","docs/IMPACT-READINESS.md"}
 env={"PATH":"/usr/bin:/bin","LANG":"C","HOME":str(source),"GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null","GIT_OPTIONAL_LOCKS":"0"}
 def git(*args):
  p=subprocess.run(["git","-C",str(base_git),*args],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20,check=False)
  need(p.returncode==0,"local git source lookup failed");return p.stdout
 need(git("rev-parse",expected_sha+"^{commit}").decode().strip()==expected_sha,"source commit mismatch")
 tree=git("rev-parse",expected_sha+"^{tree}").decode().strip()
 raw=git("ls-tree","-r","-z","--full-tree",expected_sha)
 entries={}
 for record in raw.split(b"\0"):
  if not record:continue
  header,name=record.split(b"\t",1);mode,kind,oid=header.decode().split();rel=name.decode()
  need(mode in ("100644","100755") and kind=="blob" and not pathlib.PurePosixPath(rel).is_absolute() and ".." not in pathlib.PurePosixPath(rel).parts,"unexpected source tree entry")
  entries[rel]=oid
 need(0<len(entries)<=5000,"invalid source tree size")
 actual=set()
 for p in source.rglob("*"):
  need(not p.is_symlink(),"symlink in isolated source")
  if p.is_file():actual.add(p.relative_to(source).as_posix())
 need(set(entries)<=actual and not (actual-set(entries)-allowed),"isolated source has missing or unreviewed extra files")
 unchanged=0;changed={};digest_inputs={}
 for rel in sorted(actual):
  raw=safe_bytes(source/rel);digest_inputs[rel]=sha(raw)
  git_blob=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
  if entries.get(rel)==git_blob:unchanged+=1
  else:
   need(rel in allowed,"unreviewed source content changed: "+rel)
   changed[rel]=sha(raw)
 return {"commit":expected_sha,"tree":tree,"unchanged_blobs":unchanged,"reviewed_candidate_files":changed,"all_source_content_sha256":sha(json.dumps(digest_inputs,sort_keys=True,separators=(",",":")).encode())}
def run_checks(source,artifact,out,expected_sha):
 need(not out.exists(),"new proof directory required");out.mkdir(mode=0o700)
 # All commands hardcoded, stdout/stderr only hashes; actual independent runtime measured.
 py=sys.executable;node=shutil.which("node");need(node is not None,"node missing")
 S=source/"scripts";cat=artifact/"catalog";m=artifact/"agenda.json";w=cat/"world-events.json";history_day=dt.datetime.now(UTC).date().isoformat()
 env={"PATH":"/usr/local/bin:/usr/bin:/bin","LANG":"C.UTF-8","PYTHONDONTWRITEBYTECODE":"1","GITHUB_SHA":expected_sha,"HOME":str(out)}
 commands=[
 ("artifact",[py,"-B",S/"test-p6-release-artifact.py","--root",artifact,"--sha",expected_sha,"--output",out/"artifact.json"],source,"artifact.json"),
 ("catalog_tests",[py,"-B",S/"test_p1_catalog.py"],source,None),
 ("cost_guard",[node,S/"zero_cost_guard.js","--self-test"],source,None),
 ("recovery",[node,S/"master_recovery.js",artifact,out/"recovery"],source,"recovery/master-recovery-report.json"),
 ("recovery_tests",[node,S/"test-p0-recovery.cjs"],source,None),
 ("gaps",[py,"-B",S/"audit_intelligence_gaps.py","--output",out/"gaps.json"],artifact,"gaps.json"),
 ("artist_queue",[node,S/"artist_research_queue.cjs",m,w,cat/"artist-research-progress.json",out/"artist-queue.json"],source,"artist-queue.json"),
 ("artist_tests",[node,S/"test-p2-artist-queue.cjs"],source,None),
 ("artist_credit_readiness",[py,"-B",S/"artist_credit_readiness.py","--root",artifact,"--as-of",history_day,"--output",out/"artist-credit-readiness.json"],source,"artist-credit-readiness.json"),
 ("artist_credit_tests",[py,"-B",S/"test-artist-credit-readiness.py"],source,None),
 ("city_venue",[py,"-B",S/"city_venue_readiness.py","--madrid",m,"--world",w,"--dice-dir",cat/"dice","--raw-source-root",source,"--as-of",dt.datetime.now(UTC).date().isoformat(),"--output",out/"city-venue.json"],source,"city-venue.json"),
 ("city_venue_tests",[py,"-B",S/"test-city-venue-readiness.py"],source,None),
 ("worldwide_readiness",[py,"-B",S/"worldwide_readiness.py","--madrid",m,"--world",w,"--as-of",dt.datetime.now(UTC).date().isoformat(),"--output",out/"worldwide-readiness.json"],source,"worldwide-readiness.json"),
 ("worldwide_tests",[py,"-B",S/"test-worldwide-readiness.py"],source,None),
 ("ticket_readiness",[py,"-B",S/"ticket_readiness.py","--madrid",m,"--world",w,"--as-of",dt.datetime.now(UTC).date().isoformat(),"--output",out/"ticket-readiness.json"],source,"ticket-readiness.json"),
 ("ticket_tests",[py,"-B",S/"test-ticket-readiness.py"],source,None),
 ("promoter_queue",[py,"-B",S/"promoter_research_queue.py","--madrid",m,"--world",w,"--as-of",dt.datetime.now(UTC).date().isoformat(),"--output",out/"promoter-queue.json"],source,"promoter-queue.json"),
 ("promoter_tests",[py,"-B",S/"test-promoter-research-queue.py"],source,None),
 ("label_queue",[py,"-B",S/"label_research_queue.py","--madrid",m,"--world",w,"--as-of",dt.datetime.now(UTC).date().isoformat(),"--output",out/"label-queue.json"],source,"label-queue.json"),
 ("label_tests",[py,"-B",S/"test-label-research-queue.py"],source,None),
 ("music_validate",[node,S/"validate-music-intelligence.cjs"],artifact,None),
 ("music_queue",[node,S/"music_research_queue.cjs",m,w,cat/"music-intelligence.json",out/"music-queue.json"],source,"music-queue.json"),
 ("impact",[node,S/"impact_schedule.js",m,w,out/"impact.json"],source,"impact.json"),
 ("impact_tests",[node,S/"test-p2-impact.cjs"],source,None),
 ("impact_readiness",[py,"-B",S/"impact_readiness.py","--root",artifact,"--output",out/"impact-readiness.json"],source,"impact-readiness.json"),
 ("impact_readiness_tests",[py,"-B",S/"test-impact-readiness.py"],source,None),
 ("history_tests",[py,"-B",S/"test_history_evidence.py"],source,None),
 ("historical_readiness",[py,"-B",S/"historical_readiness.py","--root",artifact,"--as-of",history_day,"--output",out/"historical-readiness.json"],source,"historical-readiness.json"),
 ("historical_readiness_tests",[py,"-B",S/"test-historical-readiness.py"],source,None),
 ("radar",[node,S/"radar_queue.cjs",m,w,out/"radar.json"],source,"radar.json"),
 ("radar_tests",[node,S/"test-p2-radar-music.cjs"],source,None),
 ("source_policy",[py,"-B",S/"test_source_robots_guard.py"],source,None),
 ("artist_graph",[py,"-B",S/"build_artist_links.py","--output",out/"graph-raw.json"],artifact,"graph-raw.json"),
 ("artist_identity",[node,S/"artist_identity.js",m,w,cat/"artist-identity-crosswalk.json",cat/"artist-research-progress.json",out/"graph-final.json",out/"artist-index.json"],source,"graph-final.json"),
 ("identity_readiness",[node,S/"test-identity-readiness.cjs"],source,None),
 ]
 hp=out/"hype";(hp/"catalog").mkdir(parents=True,mode=0o700);shutil.copyfile(m,hp/"agenda.json");shutil.copyfile(w,hp/"catalog/world-events.json")
 commands += [("hype",[node,S/"recover_hype.js",hp/"catalog/world-events.json"],source,"hype/catalog/hype-recovery.json"),("hype_tests",[node,"--test",S/"test-hype-evidence.cjs"],source,None)]
 runs={}
 logs=out/"logs";logs.mkdir(mode=0o700)
 for name,cmd,cwd,result in commands:
  t=time.monotonic()
  try:
   if name=="artist_identity":
    need(runs.get("artist_graph",{}).get("exit_code")==0,"raw graph generation failed")
    raw=safe_bytes(out/"graph-raw.json")
    with os.fdopen(os.open(str(out/"graph-final.json"),os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"wb") as f:f.write(raw)
   p=subprocess.run(list(map(str,cmd)),cwd=cwd,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=60,check=False)
   one={"exit_code":p.returncode,"duration_ms":round((time.monotonic()-t)*1000,3),"stdout_sha256":sha(p.stdout),"stderr_sha256":sha(p.stderr),"stdout_bytes":len(p.stdout),"stderr_bytes":len(p.stderr)}
   if p.returncode==0 and result:
    raw=safe_bytes(out/result);one["output_ref"]=result;one["output_sha256"]=sha(raw)
    d=strict_load(raw)
    if name=="recovery":one["metrics"]={"scope_counts":d["counts"],"candidate_changes":len(d["changes"])}
    elif name=="gaps":one["metrics"]={"current_recomputed_counts":d["counts"],"same_day_public_equivalence_not_assumed":True}
    elif name=="artifact":one["metrics"]={"checks_passed":sum(d["checks"].values()),"checks_total":len(d["checks"]),"http_files":len(d["http"]["files"])}
    elif name=="hype":one["metrics"]=d["combined"]
    elif name=="impact_readiness":
     inputs={"agenda.json":sha(safe_bytes(m)),"catalog/world-events.json":sha(safe_bytes(w)),"catalog/impact-schedule.json":sha(safe_bytes(cat/"impact-schedule.json"))}
     datasets={scope:strict_load(safe_bytes(p))["events"] for scope,p in (("madrid",m),("world",w))};expected={(scope,e["id"]) for scope,es in datasets.items() for e in es};schedule=strict_load(safe_bytes(cat/"impact-schedule.json"));measured=measured_impact_count(datasets["madrid"]+datasets["world"],schedule["generatedAt"])
     one["metrics"]=impact_readiness_summary(d,expected,inputs,schedule,measured)
    elif name=="impact":one["metrics"]={"queue_entries":len(d["queue"]),"unknown_events":len(d["unknown"])}
    elif name=="artist_credit_readiness":
     need(runs.get("gaps",{}).get("exit_code")==0,"artist model requires recomputed audit")
     inputs={"agenda.json":sha(safe_bytes(m)),"catalog/world-events.json":sha(safe_bytes(w))}
     expected={(scope,e["id"]) for scope,p in (("madrid",m),("world",w)) for e in strict_load(safe_bytes(p))["events"]}
     gaprows=[x for x in strict_load(safe_bytes(out/"gaps.json"))["gaps"] if x["process"]=="Global Artist Intelligence" and x["reason"]=="credits_unknown"]
     gaps={(x["scope"],x["entityId"]) for x in gaprows};need(len(gaps)==len(gaprows),"duplicate recomputed artist gap")
     one["metrics"]=artist_credit_summary(d,expected,inputs,gaps,history_day)
    elif name=="artist_queue":one["metrics"]={"profiles":d["totalArtists"],"reviewed":d["reviewedArtists"],"workers":d.get("activeWorkers"),"eta":d.get("eta")}
    elif name=="radar":one["metrics"]={"leads":len(d["rows"]),"rejected":len(d["rejected"])}
    elif name=="artist_graph":one["metrics"]=d["stats"]
    elif name=="artist_identity":
     raw_index=safe_bytes(out/"artist-index.json");index=strict_load(raw_index);public_graph=strict_load(safe_bytes(cat/"artist-links.json"));public_index=strict_load(safe_bytes(cat/"artist-research-index.json"));one["metrics"]=d["stats"]|{"research_index":artist_index_parity(d,public_graph,index,public_index)};one["identity_index_ref"]="artist-index.json";one["identity_index_sha256"]=sha(raw_index)
    elif name=="music_queue":one["metrics"]={"profiles":d["totalProfiles"],"linked":d["linkedProfiles"]}
    elif name=="label_queue":one["metrics"]=label_queue_summary(d)
    elif name=="promoter_queue":one["metrics"]=promoter_queue_summary(d)
    elif name=="city_venue":one["metrics"]=city_venue_summary(d)
    elif name=="historical_readiness":
     need(runs.get("gaps",{}).get("exit_code")==0,"historical model requires recomputed audit")
     inputs={"agenda.json":sha(safe_bytes(m)),"catalog/world-events.json":sha(safe_bytes(w))}
     expected={(scope,e["id"]) for scope,p in (("madrid",m),("world",w)) for e in strict_load(safe_bytes(p))["events"]}
     gaprows=[x for x in strict_load(safe_bytes(out/"gaps.json"))["gaps"] if x["process"]=="Historical Recovery" and x["reason"]=="history_unverified"]
     gaps={(x["scope"],x["entityId"]) for x in gaprows};need(len(gaps)==len(gaprows),"duplicate recomputed historical gap")
     one["metrics"]=historical_readiness_summary(d,expected,inputs,gaps,history_day)
    elif name=="worldwide_readiness":
     expected={(scope,e["id"]) for scope,p in (("madrid_market",m),("world",w)) for e in strict_load(safe_bytes(p))["events"]}
     one["metrics"]=worldwide_readiness_summary(d,expected)
    elif name=="ticket_readiness":
     expected={(scope,e["id"]) for scope,p in (("madrid_market",m),("world",w)) for e in strict_load(safe_bytes(p))["events"]}
     one["metrics"]=ticket_readiness_summary(d,expected)
   # Exact bounded local diagnostics: commands receive only the public catalog/source,
   # not the private ledger or financial receipt. Never include these in Pages output.
   for kind,data in (("stdout",p.stdout),("stderr",p.stderr)):
    if len(data)<=1_000_000:
     fpath=logs/(name+"."+kind)
     with os.fdopen(os.open(str(fpath),os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"wb") as f:f.write(data)
     one[kind+"_reference"]=fpath.relative_to(out).as_posix()
   if p.returncode!=0:one["failure"]="bounded offline command failed"
   runs[name]=one
  except (subprocess.TimeoutExpired,OSError,InvalidEvidence,ValueError,KeyError) as e:
   runs[name]={"exit_code":None,"duration_ms":round((time.monotonic()-t)*1000,3),"failure":type(e).__name__}
 return runs
def main(argv=None):
 os.umask(0o077);p=argparse.ArgumentParser(description=__doc__);p.add_argument("--source",type=pathlib.Path,required=True);p.add_argument("--base-git",type=pathlib.Path,required=True);p.add_argument("--artifact",type=pathlib.Path,required=True);p.add_argument("--sha",required=True);p.add_argument("--ledger",type=pathlib.Path,required=True);p.add_argument("--reports",type=pathlib.Path,required=True);p.add_argument("--since",required=True);p.add_argument("--as-of",required=True);p.add_argument("--finance",type=pathlib.Path);p.add_argument("--bridge",type=pathlib.Path);p.add_argument("--output",type=pathlib.Path,required=True);p.add_argument("--proof-dir",type=pathlib.Path,required=True)
 a=p.parse_args(argv);need(re.fullmatch(r"[0-9a-f]{40}",a.sha),"expected SHA invalid")
 start,end=timeparse(a.since),timeparse(a.as_of)
 source_proof=verify_source_tree(a.source,a.base_git,a.sha)
 metrics=load_metrics(a.artifact,a.sha)
 ops=audit_slots(read_ledger(a.ledger),a.reports,start,end)
 finance=finance_summary(a.finance,end)
 bridge=bridge_evidence(a.bridge,a.reports) if a.bridge else {"state":"not_supplied","matching_unique_reports":None}
 runs=run_checks(a.source,a.artifact,a.proof_dir,a.sha)
 # Verify source artifact inputs remained byte-for-byte unchanged after all local checks.
 need(load_metrics(a.artifact,a.sha)["inputs_sha256"]==metrics["inputs_sha256"],"artifact input changed")
 need(verify_source_tree(a.source,a.base_git,a.sha)==source_proof,"isolated source changed during local audit")
 matrix=engine_matrix(metrics,runs,ops,finance);need(len(matrix)==17,"canonical engine count")
 # Rehash all named output/diagnostic references after the complete sequence.
 for one in runs.values():
  for key in ("output","identity_index","stdout","stderr"):
   ref=one.get(key+"_ref") if key in ("output","identity_index") else one.get(key+"_reference")
   if ref:need(sha(safe_bytes(a.proof_dir/ref))==one[key+"_sha256"],"command evidence changed after completion")
 result={"schema_version":1,"checked_at":dt.datetime.now(UTC).isoformat(),"as_of":end.isoformat(),"expected_sha":a.sha,"source_provenance":source_proof,"build":metrics["build"],"scope":"private offline diagnostic, evidence matrix only; no external motor runtime or actual 17 independent continuous workers certified","costEUR":0,"CI":0,"deployments":0,"googleDocsCalls":0,"remoteRequestsByMatrix":0,"heartbeat":ops,"bridge_operational_evidence":bridge,"artifact_metrics":metrics,"runs":runs,"matrix":matrix,"local_checks_passed":sum(r.get("exit_code")==0 for r in runs.values()),"local_checks_total":len(runs)}
 digest=write_exclusive(a.output,result);print(json.dumps({"sha256":digest,"checks_passed":result["local_checks_passed"],"checks_total":result["local_checks_total"],"engine_rows":17,"expected_claims":ops["expected_claims"],"missing_claims":ops["missing_claims"],"latest_pair_verified":ops["latest_pair_verified"]},sort_keys=True))
if __name__=="__main__":main()
