#!/usr/bin/env python3
"""Offline, evidence-gated enrichment of existing public RA events.
No network ingestion, no schedules, no API calls. Manual or externally-normalized claims in.
The local SQLite ledger serializes cooperating callers; uncoordinated writers are not supported.
"""
import argparse, datetime as dt, hashlib, json, math, os, pathlib, re, sqlite3, tempfile, unicodedata
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
from source_access_gate import require_ingestion_authorized
ZONES={("GB","London"):"Europe/London",("ES","Barcelona"):"Europe/Madrid",("ES","Madrid"):"Europe/Madrid",("FR","Paris"):"Europe/Paris",("PT","Lisbon"):"Europe/Lisbon",("NL","Amsterdam"):"Europe/Amsterdam",("US","Miami"):"America/New_York"}
CURRENCIES={"GB":"GBP","ES":"EUR","FR":"EUR","PT":"EUR","NL":"EUR","US":"USD"}
FIELDS={"schedule","artists","promoter","ticket","price"}
RECORD={"eventId","venueId","venueName","city","country","startDate","source","observedAt","publicVenue","fields","note","acquisition"}
def require(ok,msg):
    if not ok: raise ValueError(msg)
def canon(obj):return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def sha(raw):return hashlib.sha256(raw).hexdigest()
def digest(obj):return sha(canon(obj))
def norm(x):return "".join(c for c in unicodedata.normalize("NFD",x.casefold().strip()) if not unicodedata.combining(c))
def string(v,n=200):return isinstance(v,str) and 0<len(v.strip())<=n and not any(ord(c)<32 for c in v)
def date(v):
    require(isinstance(v,str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}",v),"invalid date")
    return dt.date.fromisoformat(v)
def time(v):
    require(isinstance(v,str) and re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d",v),"invalid time")
    return dt.time.fromisoformat(v)
def sourceid(s):
    require(isinstance(s,str),"missing URL")
    u=urlsplit(s)
    require(u.scheme=="https" and u.netloc in {"ra.co","es.ra.co","fr.ra.co","it.ra.co","nl.ra.co","de.ra.co","pt.ra.co"} and not u.query and not u.fragment,"unsupported URL")
    m=re.fullmatch(r"/events/([1-9]\d{3,12})",u.path)
    require(m,"not individual RA event")
    return "ra-"+m.group(1)
def parse_catalog(raw):
    d=json.loads(raw)
    require(isinstance(d.get("events"),list) and isinstance(d.get("venues"),list),"catalog schema")
    events={e["id"]:e for e in d["events"]}; venues={v["id"]:v for v in d["venues"]}
    require(len(events)==len(d["events"]) and len(venues)==len(d["venues"]),"duplicate catalog identity")
    raids=[]
    for ev in d["events"]:
        s=ev.get("source","")
        if isinstance(s,str) and re.fullmatch(r"https://(?:[a-z]{2}\.)?ra\.co/events/[1-9]\d+",s): raids.append(s.rsplit("/",1)[1])
    require(len(raids)==len(set(raids)),"duplicate RA source in catalog")
    return d,events,venues
def valid_claim(c,e,v):
    require(isinstance(c,dict) and set(c)==RECORD,"unexpected claim keys")
    require(c["publicVenue"] is True and c["acquisition"]=="manual_public_listing_extract","public manually reviewed listing required")
    require(string(c["note"],1000),"missing factual note")
    require(c["eventId"]==sourceid(c["source"])==e["id"],"source/event identity mismatch")
    require(sourceid(e.get("source"))==c["eventId"],"catalog source mismatch")
    require(c["venueId"]==(e.get("venueId") or e.get("venue"))==v["id"],"venue mismatch")
    require(c["venueName"]==v["name"] and c["city"]==v["city"]==e["city"] and c["country"]==v["country"]==e["country"],"venue/city/country mismatch")
    require(date(c["startDate"])==date(e["date"]),"date mismatch")
    require(str(e.get("status")).lower() not in {"cancelado","cancelled","postponed","aplazado"},"no enrichment of cancelled event")
    observed=dt.datetime.fromisoformat(c["observedAt"])
    require(observed.tzinfo is not None and observed<=dt.datetime.now(dt.timezone.utc)+dt.timedelta(minutes=5) and observed>=dt.datetime.now(dt.timezone.utc)-dt.timedelta(days=30),"stale or future observation")
    require(isinstance(c["fields"],dict) and bool(c["fields"]) and set(c["fields"])<=FIELDS,"forbidden fields")
def changes_for(c,e,v):
    valid_claim(c,e,v); f=c["fields"]; out={}
    def add(k,value):
        prior=e.get(k)
        require(prior is None or prior=="" or prior==[] or prior==value,"nonempty conflict: "+k)
        if k not in e or e[k]!=value: out[k]=value
    if "schedule" in f:
        s=f["schedule"]; require(isinstance(s,dict) and set(s)=={"startTime","endDate","endTime","timeZone"},"schedule fields")
        z=ZONES.get((c["country"],c["city"]));require(z and z==s["timeZone"],"timezone/city not verified")
        start=dt.datetime.combine(date(c["startDate"]),time(s["startTime"]),ZoneInfo(z))
        end=dt.datetime.combine(date(s["endDate"]),time(s["endTime"]),ZoneInfo(z))
        require(dt.timedelta(0)<end-start<=dt.timedelta(days=7),"invalid schedule interval")
        for k,value in {"time":s["startTime"],"endDate":s["endDate"],"endTime":s["endTime"],"timeZone":z}.items():add(k,value)
        if any(k in out for k in ("time","endDate","endTime","timeZone")):
            out["impactScheduleEvidence"]={"startDate":c["startDate"],"startTime":s["startTime"],"endTime":s["endTime"],"source":c["source"],"observedAt":c["observedAt"],"method":"explicit advertised interval; scheduled, not held","timezoneBasis":"verified public venue city; IANA "+z,"limitation":"not actual end"}
            require(not e.get("impactScheduleEvidence"),"prior schedule evidence exists")
    if "artists" in f:
        a=f["artists"]; require(isinstance(a,list) and 0<len(a)<=150 and all(string(x) and norm(x) not in {"tba","tbc","unknown","por confirmar"} for x in a),"invalid credits")
        keys=[norm(x) for x in a];require(len(keys)==len(set(keys)),"duplicate credit")
        old=e.get("artists") or []
        require(isinstance(old,list) and all(isinstance(x,str) for x in old) and {norm(x) for x in old}<={norm(x) for x in a},"artist deletion or identity conflict")
        if keys!=[norm(x) for x in old] or old!=a:
            out["artists"]=a
            if e.get("artistsCoverage") in (None,"not_listed"):out["artistsCoverage"]="partial_listing_extract"
    if "promoter" in f: require(string(f["promoter"]),"invalid promoter");add("promoter",f["promoter"])
    if "ticket" in f: require(f["ticket"] is True,"ticket must be positively evidenced");add("ticket",c["source"])
    if "price" in f:
        p=f["price"];require(isinstance(p,dict) and set(p) in ({"min","currency","basis"},{"min","max","currency","basis"}),"price keys")
        require(p["currency"]==CURRENCIES.get(c["country"]) and string(p["basis"],300),"price currency/basis")
        for n in ("min","max"):
            if n in p:require(type(p[n]) in (int,float) and math.isfinite(p[n]) and 0<=p[n]<=100000,"invalid price")
        require(p.get("max",p["min"])>=p["min"],"price range conflict")
        add("price",p["min"]);add("currency",p["currency"]);add("priceBasis",p["basis"])
        if "max" in p:add("priceMax",p["max"])
    if out:
        out["p2IngestionEvidence"]={"source":c["source"],"observedAt":c["observedAt"],"sha256":digest(c),"hashScope":"canonical JSON of reviewed listing facts, not raw page","acquisition":c["acquisition"],"fields":sorted(out),"note":c["note"]}
        require(not e.get("p2IngestionEvidence"),"existing evidence requires explicit review")
    return out
def prepare(raw, claims, batch):
    require(isinstance(batch,str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_/.:-]{3,100}",batch),"invalid batch")
    require(isinstance(claims,list) and 0<len(claims)<=100,"batch object count")
    d,events,venues=parse_catalog(raw); seen=set(); records=[]
    for c in claims:
        eid=c.get("eventId"); require(eid not in seen and eid in events,"duplicate or unknown incoming event")
        seen.add(eid); e=events[eid];v=venues[e["venueId"]]
        changes=changes_for(c,e,v)
        if changes:
            records.append({"id":eid,"claim":c,"claimSha256":digest(c),"old":{k:{"present":k in e,"value":e.get(k)} for k in changes},"new":changes})
    manifest={"schemaVersion":1,"batch":batch,"baseSha256":sha(raw),"records":records}
    return manifest
def preview(raw,m):
    require(set(m)=={"schemaVersion","batch","baseSha256","records"} and m["schemaVersion"]==1,"manifest schema")
    d,events,venues=parse_catalog(raw);seen=set();pending=[];already=[]
    for r in m["records"]:
        require(set(r)=={"id","claim","claimSha256","old","new"},"record schema")
        eid=r["id"];require(eid in events and eid not in seen,"duplicate or unknown manifest ID");seen.add(eid)
        e=events[eid];c=r["claim"];require(r["claimSha256"]==digest(c),"claim hash mismatch")
        valid_claim(c,e,venues[e["venueId"]])
        require(c["eventId"]==eid and set(r["old"])==set(r["new"]),"record identity/preconditions")
        if all(k in e and e[k]==x for k,x in r["new"].items()):
            # Restore pre-write fields in-memory to validate same claimed transformations.
            prior=e.copy()
            for k,old in r["old"].items():
                if old["present"]:prior[k]=old["value"]
                else:prior.pop(k,None)
            require(changes_for(c,prior,venues[e["venueId"]])==r["new"],"manifest changes invalid")
            already.append(eid);continue
        for k,old in r["old"].items():
            require(set(old)=={"present","value"} and (k in e)==old["present"] and e.get(k)==old["value"],"stale precondition: "+eid+"."+k)
        require(changes_for(c,e,venues[e["venueId"]])==r["new"],"unexpected change or evidence mismatch")
        pending.append(r)
    for r in pending: events[r["id"]].update(r["new"])
    return (json.dumps(d,ensure_ascii=False,separators=(",",":")).encode() if pending else raw),len(pending),len(already)
def execute(path,ledger,m,after_replace=None,*,fixture_only=False):
    """Lock, validate, write atomically, then commit ledger. Crash after replace is recognized via exact new fields."""
    records=m.get("records");require(isinstance(records,list) and bool(records),"source authorization requires nonempty records")
    claims=[r.get("claim") for r in records]
    if fixture_only:
        require(all(isinstance(c,dict) and isinstance(c.get("eventId"),str) and re.fullmatch(r"ra-90000000[0-7]",c["eventId"]) and c.get("venueId")=="test-amsterdam-venue" and c.get("venueName")=="Synthetic venue" and c.get("note")=="Synthetic fixture: no external request" for c in claims),"only exact synthetic test fixtures allowed")
    else:require_ingestion_authorized(claims)
    path=path.resolve(); ledger=ledger.resolve()
    require(not path.is_relative_to(pathlib.Path.home()/"AAA_P2_WORKSPACE_20261223"),"shared source worktree is protected")
    require(path.is_file() and not ledger.is_symlink() and path!=ledger,"invalid local target/ledger")
    os.umask(0o077)
    conn=sqlite3.connect(str(ledger),timeout=10,isolation_level=None)
    try:
        conn.execute("PRAGMA busy_timeout=10000")
        conn.execute("CREATE TABLE IF NOT EXISTS applied (batch TEXT PRIMARY KEY, digest TEXT NOT NULL, target TEXT NOT NULL, resultSha TEXT NOT NULL)")
        conn.execute("BEGIN IMMEDIATE")
        row=conn.execute("SELECT digest,target,resultSha FROM applied WHERE batch=?",(m["batch"],)).fetchone()
        md=digest(m); raw=path.read_bytes(); out,pending,already=preview(raw,m)
        if row:
            require(row[0]==md and row[1]==str(path) and pending==0,"ledger conflict/reverted applied fields")
            conn.commit();return {"state":"already_applied","applied":0,"already":already,"sha256":sha(raw)}
        require((pending and not already and sha(raw)==m["baseSha256"]) or (pending==0 and already==len(m["records"])),"base mismatch or partially applied manifest")
        if pending:
            fd,temp=tempfile.mkstemp(prefix=".ingestion-",dir=str(path.parent))
            try:
                with os.fdopen(fd,"wb") as w:w.write(out);w.flush();os.fsync(w.fileno())
                require(path.read_bytes()==raw,"external write race")
                os.replace(temp,path)
                dfd=os.open(str(path.parent),os.O_RDONLY)
                try:os.fsync(dfd)
                finally:os.close(dfd)
            finally:
                if os.path.exists(temp):os.unlink(temp)
            if after_replace:after_replace()
        conn.execute("INSERT INTO applied VALUES (?,?,?,?)",(m["batch"],md,str(path),sha(out)))
        conn.commit();return {"state":"applied" if pending else "recovered_or_preapplied","applied":pending,"already":already,"sha256":sha(out)}
    finally:conn.close()
if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__);s=a.add_subparsers(dest="cmd",required=True)
    p=s.add_parser("prepare");p.add_argument("catalog",type=pathlib.Path);p.add_argument("claims",type=pathlib.Path);p.add_argument("batch");p.add_argument("manifest",type=pathlib.Path)
    p=s.add_parser("apply");p.add_argument("catalog",type=pathlib.Path);p.add_argument("manifest",type=pathlib.Path);p.add_argument("ledger",type=pathlib.Path)
    args=a.parse_args();os.umask(0o077)
    if args.cmd=="prepare":
        claims=json.loads(args.claims.read_text());require_ingestion_authorized(claims)
        m=prepare(args.catalog.read_bytes(),claims,args.batch)
        with args.manifest.open("x") as f:json.dump(m,f,ensure_ascii=False,indent=2)
        print(json.dumps({"records":len(m["records"]),"manifestSha256":digest(m)}))
    else:print(json.dumps(execute(args.catalog,args.ledger,json.loads(args.manifest.read_text()))))
