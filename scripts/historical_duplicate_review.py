"""Bounded same-local-day / venue historical candidate review, never merge."""
import argparse,datetime,hashlib,itertools,json,pathlib,re,unicodedata
from label_research_queue import valid_date,source_ok,nonempty
STOP={"with","pres","presents","presenta","the","club","festival","night","noche","session","sessions","evento","madrid","barcelona","official","after","party","afterparty","at","by","en","de","del","y","and","x"}
def normalized(s):
    if not isinstance(s,str): return ""
    return " ".join(re.findall(r"[a-z0-9]+",unicodedata.normalize("NFKD",s.casefold()).encode("ascii","ignore").decode()))
def terms(s):return set(normalized(s).split())-STOP
def artists(e):
    v=e.get("artists");v=[v] if isinstance(v,str) else v if isinstance(v,list) else []
    return {normalized(x) for x in v if nonempty(x)}
def venue(e):return e.get("venueId") or e.get("venue")
def city(e):return e.get("city") or "Madrid"
def country(e):return e.get("country") or "ES"
def validate_review(r,a,b,as_of):
    if not isinstance(r,dict) or r.get("schemaVersion")!=1 or r.get("eventIds")!=sorted([a["id"],b["id"]]) or r.get("decision") not in ("source_conflict_keep_both","distinct_listings_keep_both") or not nonempty(r.get("note")):return False
    obs=r.get("observations")
    if not isinstance(obs,list) or len(obs)!=2 or not all(isinstance(x,dict) for x in obs):return False
    by={x.get("eventId"):x for x in obs if isinstance(x.get("eventId"),str)}
    if set(by)!={a["id"],b["id"]}:return False
    for e in (a,b):
        x=by[e["id"]]; checked=x.get("checkedAt");start=x.get("scheduledStart")
        if not (source_ok(x.get("source")) and valid_date(checked) and e["date"]<checked<=as_of and x.get("recordDate")==e["date"] and x.get("recordVenueId")==venue(e) and nonempty(x.get("sourceNote"))):return False
        if start is not None and (not isinstance(start,str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]",start)):return False
    if by[a["id"]]["source"]==by[b["id"]]["source"]:return False
    # Distinct claims limited to documented distinct venues or editions; same venue/same date is never certified distinct by title alone.
    if r["decision"]=="distinct_listings_keep_both" and venue(a)==venue(b) and a["date"]==b["date"]:return False
    return True
def build_duplicate_queue(datasets,as_of):
    if not valid_date(as_of):raise ValueError("Invalid as_of")
    records={};buckets={};explicit={}
    for d in datasets:
        for e in d.get("events",[]):
            if not isinstance(e,dict) or not valid_date(e.get("date")) or e["date"]>=as_of or not nonempty(e.get("id")):continue
            eid=e["id"]
            if eid in records:raise ValueError("Duplicate event ID "+eid)
            records[eid]=e
            if nonempty(venue(e)):buckets.setdefault((country(e),city(e),venue(e),e["date"]),[]).append(eid)
            for r in e.get("duplicateReviews",[]) if isinstance(e.get("duplicateReviews"),list) else []:
                ids=r.get("eventIds") if isinstance(r,dict) else None
                if isinstance(ids,list) and len(ids)==2 and all(nonempty(i) for i in ids) and len(set(ids))==2 and eid in ids:explicit.setdefault(tuple(sorted(ids)),{}).setdefault(eid,[]).append(r)
    candidates={}
    for key,ids in sorted(buckets.items()):
        for aid,bid in itertools.combinations(sorted(ids),2):
            a,b=records[aid],records[bid];ta,tb=terms(a.get("title")),terms(b.get("title"));common=ta&tb
            both=artists(a)&artists(b)
            if (ta and tb and (ta==tb or len(common)>=2 and len(common)/len(ta|tb)>=.45)) or len(both)>=2:
                candidates[(aid,bid)]=["same_local_date_venue"]+(["title_overlap"] if common else [])+(["shared_nominal_artists"] if both else [])
    for pair in explicit:
        if all(x in records for x in pair):candidates.setdefault(pair,["explicit_manual_candidate"])
    rows=[]
    for pair,reasons in sorted(candidates.items()):
        a,b=[records[i] for i in pair];r=explicit.get(pair,{});ra=r.get(pair[0],[]);rb=r.get(pair[1],[])
        evidence=ra[0] if len(ra)==len(rb)==1 and ra[0]==rb[0] and validate_review(ra[0],a,b,as_of) else None
        rows.append({"pairId":hashlib.sha256(json.dumps(pair,separators=(",",":")).encode()).hexdigest()[:24],"eventIds":list(pair),"reasons":reasons,
                    "decision":evidence["decision"] if evidence else "pending_review_keep_both","evidence":evidence,"mergePermitted":False})
    reviewed=sum(x["evidence"] is not None for x in rows)
    return {"schemaVersion":1,"asOf":as_of,"mode":"bounded_historical_duplicate_review","eligibleHistoricalEvents":len(records),"candidatePairs":len(rows),
            "reviewedPairs":reviewed,"pendingPairs":len(rows)-reviewed,"confirmedDistinctListingPairs":sum(r["decision"]=="distinct_listings_keep_both" for r in rows),
            "unresolvedConflictPairs":sum(r["decision"]=="source_conflict_keep_both" for r in rows),"autoMerges":0,"globalCoverage":None,"rows":rows,
            "policy":"No automatic event merging or certification. Same-day/venue candidates only plus explicit reviewed pairs. Distinct listing evidence is not celebration evidence. Different-date/venue universe unsearched unless explicitly reviewed."}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--madrid",required=True);p.add_argument("--world",required=True);p.add_argument("--as-of",required=True);p.add_argument("--output",required=True);a=p.parse_args()
    read=lambda x:json.loads(pathlib.Path(x).read_text());result=build_duplicate_queue([read(a.madrid),read(a.world)],a.as_of)
    pathlib.Path(a.output).write_text(json.dumps(result,ensure_ascii=False,separators=(",",":")))
    print(json.dumps({k:result[k] for k in ("candidatePairs","reviewedPairs","pendingPairs","confirmedDistinctListingPairs","unresolvedConflictPairs","autoMerges")}))
