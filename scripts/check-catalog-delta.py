#!/usr/bin/env python3
"""Offline full-snapshot manual-enrichment guard. No source requests or score generation.
An independently reviewed manifest identifies the exact intended delta and sources.
This guard proves scope and field integrity, not the truth/licence of source content.
"""
import argparse, datetime as dt, hashlib, json, math, pathlib, re
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
from audit_intelligence_gaps import source_ok
from venue_timezones import validate_venue
ALLOWED={
 "events":{"source","sourceProvider","sourceGranularity","additionalSources","checkedAt","historyStatus","ticket","price","priceBasis","currency","priceMax","time","endDate","endTime","timeZone","impactScheduleEvidence","artists","artistsCoverage","artistCreditEvidence","promoter","promoters","genre","listingInterestObservation","ticketAvailability","sourceEvidenceNote"},
 "venues":{"address","addressEvidence","additionalSources","source","activeStatus","locationAccuracy","lat","lon","coordinates","venueTimeZone","venueTimeZoneEvidence"},
}
def require(test,msg):
    if not test:raise ValueError(msg)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def num(value,lo=0,hi=float("inf")):
    return type(value) in (float,int) and math.isfinite(value) and lo<=value<=hi
def ids(rows):
    out={x["id"]:x for x in rows}
    require(len(out)==len(rows),"duplicate identity")
    return out
def timestamp(value):
    t=dt.datetime.fromisoformat(value)
    require(t.tzinfo is not None,"naive evidence timestamp")
    require(t<=dt.datetime.now(dt.timezone.utc)+dt.timedelta(minutes=5),"future evidence timestamp")
    return t
def actual_delta(old,new):
    return {k for k in set(old)|set(new) if (k in old)!=(k in new) or old.get(k)!=new.get(k)}
def validate(before,after,m):
    require(m["baseSha256"]==sha(before) and m["resultSha256"]==sha(after),"snapshot hash mismatch")
    old=json.loads(before); new=json.loads(after)
    require({k:v for k,v in old.items() if k not in ALLOWED}=={k:v for k,v in new.items() if k not in ALLOWED},"unapproved top-level mutation")
    records={(r["collection"],r["id"]):r for r in m["records"]}
    require(len(records)==len(m["records"])>0,"empty or duplicate manifest records")
    used=set()
    for collection,allowed in ALLOWED.items():
        prev=ids(old[collection]); current=ids(new[collection])
        require(list(prev)==list(current),"event/venue IDs or order changed")
        for identity,a in prev.items():
            b=current[identity]; diff=actual_delta(a,b)
            if not diff:continue
            key=(collection,identity)
            require(key in records,"unreviewed mutated record "+identity)
            r=records[key];used.add(key)
            require(diff==set(r["fields"])==set(r["old"])==set(r["new"]) and diff<=allowed,"unreviewed or forbidden changed field")
            require(all(k in b for k in diff),"field removal")
            require(all(r["old"][k]=={"present":k in a,"value":a.get(k)} and r["new"][k]==b[k] for k in diff),"record precondition or exact change mismatch")
            require(isinstance(r["sources"],list) and r["sources"] and all(source_ok(u) for u in r["sources"]) and isinstance(r["note"],str) and r["note"].strip(),"missing evidence source or note")
            stamp=timestamp(r["observedAt"])
            for k in {"source","ticket"}&diff:require(source_ok(b[k]) and b[k] in r["sources"],"invalid or unreviewed source or ticket")
            if "additionalSources" in diff:require(isinstance(b["additionalSources"],list) and all(source_ok(u) for u in b["additionalSources"]),"invalid additional source")
            # A changed primary source must keep old source as additional provenance.
            if "source" in diff and source_ok(a.get("source")):require(a["source"] in b.get("additionalSources",[]),"lost source provenance")
            if collection=="events":
                if "artists" in diff:
                    arr=b["artists"]; require(isinstance(arr,list) and all(isinstance(n,str) and n.strip() and n.strip().lower() not in ("tba","tbc","unknown","por confirmar") for n in arr),"invalid nominal credit")
                    require(len(set(n.casefold() for n in arr))==len(arr) and set(a.get("artists") or [])<=set(arr),"duplicate or dropped credit")
                if "price" in diff:require(num(b["price"]) and re.fullmatch(r"[A-Z]{3}",b.get("currency","")) is not None and b.get("priceBasis"),"invalid or unqualified price")
                if "priceMax" in diff:require(num(b["priceMax"],b["price"]),"invalid advertised price range")
                if {"time","endDate","endTime","timeZone"}&diff:
                    z=ZoneInfo(b["timeZone"])
                    start=dt.datetime.fromisoformat(b["date"]+"T"+b["time"]).replace(tzinfo=z)
                    end=dt.datetime.fromisoformat(b["endDate"]+"T"+b["endTime"]).replace(tzinfo=z)
                    require(dt.timedelta(0)<end-start<=dt.timedelta(days=7),"invalid documented interval")
                    evidence=b["impactScheduleEvidence"]; require(evidence["startDate"]==b["date"] and evidence["startTime"]==b["time"] and evidence["endTime"]==b["endTime"] and evidence["source"] in r["sources"] and timestamp(evidence["observedAt"])==stamp and "not actual end" in evidence["limitation"],"schedule evidence mismatch")
                if "historyStatus" in diff:require(b["historyStatus"]=="announced" and b["date"]>=stamp.date().isoformat(),"unverified celebration or past announcement")
                if "listingInterestObservation" in diff:
                    obs=b["listingInterestObservation"];require(obs["metric"]=="interested_count" and type(obs["value"]) is int and obs["value"]>=0 and obs["source"] in r["sources"] and timestamp(obs["checkedAt"])==stamp and "not sales" in obs["limitation"],"unqualified interest observation")
                if "ticketAvailability" in diff:
                    obs=b["ticketAvailability"];require(obs["metric"]=="ticket_status" and obs["source"] in r["sources"] and timestamp(obs["checkedAt"])==stamp and obs.get("channel") and obs.get("note"),"unqualified ticket status")
            else:
                if {"venueTimeZone","venueTimeZoneEvidence"}&diff:
                    require({"venueTimeZone","venueTimeZoneEvidence"}<=diff,"require complete venue timezone derivation")
                    require(validate_venue(b,"world"),"invalid venue timezone derivation")
                    require(b["venueTimeZoneEvidence"]["locationSource"] in r["sources"] and b["venueTimeZoneEvidence"]["venueSource"] in r["sources"],"unreviewed venue timezone location source")
                if "address" in diff:
                    require(isinstance(b["address"],str) and b["address"].strip() and b["addressEvidence"]["source"] in r["sources"],"address without evidence")
                if {"lat","lon","coordinates"}&diff:
                    c=b["coordinates"]
                    require(num(b["lat"],-90,90) and num(b["lon"],-180,180) and c["lat"]==b["lat"] and c["lon"]==b["lon"] and c["source"] in r["sources"] and c.get("precision"),"coordinate without matching source")
    require(used==set(records),"surplus manifest records")
    # Explicit event source duplicates only: several venue program listings may legitimately overlap.
    explicit=[re.match(r"^https://(?:[a-z]{2}\.)?ra\.co/events/([1-9]\d+)(?:[?#].*)?$",e.get("source") or "") for e in new["events"]]
    explicit=[x.group(1) for x in explicit if x]
    require(len(explicit)==len(set(explicit)),"duplicate individual RA source")
    venue_ids={v["id"]:v for v in new["venues"]}
    for e in new["events"]:
        v=venue_ids[e["venueId"]];require((v["city"],v["country"])==(e["city"],e["country"]),"event/venue city or country mismatch")
    for e in new["events"]:
        v=venue_ids[e["venueId"]]
        if v.get("venueTimeZone") and e.get("timeZone"): require(v["venueTimeZone"]==e["timeZone"],"event timezone conflicts with venue derivation")
    return {"ok":True,"events":len(new["events"]),"venues":len(new["venues"]),"verifiedChangedRecords":len(used),"sourceTruth":"manual review required; no network"}
def main():
    parser=argparse.ArgumentParser()
    for k in ("before","after","manifest"):parser.add_argument(k,type=pathlib.Path)
    args=parser.parse_args()
    print(json.dumps(validate(args.before.read_bytes(),args.after.read_bytes(),json.loads(args.manifest.read_text())),ensure_ascii=False))
if __name__=="__main__":main()
