"""Independent, read-only record-label/artist-role evidence queue. No network or automated identity inference."""
import argparse,datetime,hashlib,json,pathlib,re
from urllib.parse import urlsplit

DIRECT_KINDS={"direct_artist","direct_label","direct_partner","authorized_representation","first_person_interview","direct_distributor"}
ROLE_FIELDS={"founder":"founderArtistIds","operator":"operatorArtistIds"}
def valid_date(value):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",value):return False
    try:return datetime.date.fromisoformat(value).isoformat()==value
    except ValueError:return False
def source_ok(value):
    if not isinstance(value,str) or re.search(r"[\s\\\x00-\x1f\x7f]",value):return False
    m=re.match(r"^https://([A-Za-z0-9.-]+)(?::([0-9]{1,5}))?(?:[/?#]|$)",value)
    if not m:return False
    host=m[1].lower();parts=host.split(".")
    if len(parts)<2 or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?",p) for p in parts):return False
    if not re.fullmatch(r"(?:[a-z]{2,63}|xn--[a-z0-9-]+)",parts[-1]) or parts[-1] in {"local","localhost","internal","lan","home"}:return False
    if m[2] is not None and not 1<=int(m[2])<=65535:return False
    try:
        u=urlsplit(value);_=u.port
        return u.scheme=="https" and u.hostname==host and u.username is None and u.password is None
    except ValueError:return False
def strings(v):return [x for x in v if isinstance(x,str) and x.strip()] if isinstance(v,list) else []
def nonempty(x):return isinstance(x,str) and bool(x.strip())
def evidence_ok(v,label_id,claim,as_of,artist_id=None,role=None):
    if not isinstance(v,dict) or not (v.get("labelId")==label_id and v.get("claim")==claim and source_ok(v.get("source")) and isinstance(v.get("sourceKind"),str) and v.get("sourceKind") in DIRECT_KINDS and nonempty(v.get("publisher")) and nonempty(v.get("note"))):return False
    checked=v.get("checkedAt");pub=v.get("publishedAt");precision=v.get("datePrecision")
    if not valid_date(checked) or not checked<=as_of:return False
    if precision=="exact":
        if not valid_date(pub) or pub>checked:return False
    elif precision=="undated":
        if pub is not None:return False
    else:return False
    if claim=="relationship":return v.get("artistId")==artist_id and v.get("role")==role and isinstance(role,str) and role in ROLE_FIELDS
    return v.get("artistId") is None and v.get("role") is None

def build_label_queue(datasets,as_of):
    if not valid_date(as_of):raise ValueError("Invalid as_of")
    profiles={};labels={};backlinks=set()
    for d in datasets:
        for a in d.get("artists",[]):
            if not isinstance(a,dict) or not nonempty(a.get("id")) or a.get("isCandidate"):continue
            aid=a["id"];profiles.setdefault(aid,set()).add(a.get("name") if isinstance(a.get("name"),str) else "")
            backlinks.update((aid,lid) for lid in strings(a.get("labelIds")))
        for label in d.get("labels",[]):
            if not isinstance(label,dict) or not nonempty(label.get("id")):raise ValueError("Invalid label id")
            lid=label["id"]
            if lid in labels and labels[lid]!=label:raise ValueError("Conflicting label identity "+lid)
            labels[lid]=label
    queue=[];rows=[]
    def task(kind,lid,aid,role,issues,evidence):
        key=[kind,lid,aid,role]
        t={"taskId":hashlib.sha256(json.dumps(key,separators=(",",":")).encode()).hexdigest()[:24],"kind":kind,"labelId":lid,"artistId":aid,"role":role,
           "status":"pending" if issues else "evidence_ready","issues":sorted(set(issues)),"evidence":sorted(evidence,key=lambda x:(x["source"],x["checkedAt"])),
           "attempts":None,"nextAction":"Review cited direct source and resolve listed gaps" if issues else "Independent source-content review before full closure"}
        queue.append(t);return t
    for lid,label in sorted(labels.items()):
        entries=label.get("labelEvidence")
        schema=isinstance(entries,dict) and type(entries.get("schemaVersion")) is int and entries["schemaVersion"]==1
        identity=entries.get("identity") if schema else []
        relations=entries.get("relationships") if schema else []
        identity=identity if isinstance(identity,list) else []
        relations=relations if isinstance(relations,list) else []
        wanted={(aid,role) for role,field in ROLE_FIELDS.items() for aid in strings(label.get(field))}
        valid_identity=[v for v in identity if evidence_ok(v,lid,"identity",as_of)]
        valid_relations=[v for v in relations if isinstance(v,dict) and isinstance(v.get("artistId"),str) and isinstance(v.get("role"),str) and (v.get("artistId"),v.get("role")) in wanted and evidence_ok(v,lid,"relationship",as_of,v.get("artistId"),v.get("role"))]
        issues=[]
        if not schema:issues.append("missing_evidence_schema")
        if not source_ok(label.get("source")) or not nonempty(label.get("name")):issues.append("missing_label_identity")
        if not valid_identity:issues.append("no_direct_identity_evidence")
        if len(valid_identity)!=len(identity):issues.append("invalid_identity_evidence")
        if len({v["source"] for v in valid_identity})!=len(valid_identity):issues.append("duplicate_identity_source")
        if len(valid_relations)!=len(relations):issues.append("unclaimed_or_invalid_relationship_evidence")
        if not wanted:issues.append("no_explicit_artist_role")
        identity_task=task("identity",lid,None,None,issues,valid_identity)
        role_rows=[]
        for aid,role in sorted(wanted):
            valid=[v for v in valid_relations if v["artistId"]==aid and v["role"]==role]
            bad=[]
            if aid not in profiles or len(profiles[aid])!=1 or not next(iter(profiles[aid]),""):bad.append("missing_or_conflicting_artist_profile")
            if (aid,lid) not in backlinks:bad.append("missing_artist_backlink")
            if not valid:bad.append("missing_direct_role_evidence")
            if len({v["source"] for v in valid})!=len(valid):bad.append("duplicate_role_source")
            r=task("relationship",lid,aid,role,bad,valid);role_rows.append({"artistId":aid,"role":role,"profilePresent":aid in profiles,"artistBacklink":(aid,lid) in backlinks,"state":r["status"],"evidenceTaskId":r["taskId"]})
        # A backlink alone does not establish a role, even for an existing label.
        for aid,link in sorted(backlinks):
            if link==lid and not any(aid==r[0] for r in wanted):
                t=task("unclassified_backlink",lid,aid,None,["artist_label_role_unknown"],[])
                role_rows.append({"artistId":aid,"role":None,"profilePresent":True,"artistBacklink":True,"state":t["status"],"evidenceTaskId":t["taskId"]})
        good=identity_task["status"]=="evidence_ready" and role_rows and all(x["state"]=="evidence_ready" for x in role_rows)
        rows.append({"id":lid,"name":label.get("name"),"source":label.get("source"),"checkedAt":max((v["checkedAt"] for v in valid_identity),default=None),
                     "state":"partial_evidence_recorded" if good else "review_pending","relationships":role_rows,"identityTaskId":identity_task["taskId"]})
    unresolved=[{"artistId":aid,"labelId":lid} for aid,lid in sorted(backlinks) if lid not in labels]
    for x in unresolved:task("orphan_backlink",x["labelId"],x["artistId"],None,["missing_label_profile"],[])
    return {"schemaVersion":1,"mode":"independent_label_review_queue","asOf":as_of,"knownLabels":len(rows),
            "partialEvidenceLabels":sum(r["state"]=="partial_evidence_recorded" for r in rows),"reviewPendingKnownLabels":sum(r["state"]=="review_pending" for r in rows),
            "pendingKnownTasks":sum(t["status"]=="pending" for t in queue),"evidenceReadyTasks":sum(t["status"]=="evidence_ready" for t in queue),
            "unresolvedLabelLinks":unresolved,"globalCoverage":None,"completeLabels":None,"rows":rows,"queue":queue,
            "policy":"Explicit record label identity and artist role evidence only; no inferred promoter/venue/release ownership. Evidence ready is structural, not certified source content or worldwide coverage. Missing publication date stays null."}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--madrid",required=True);p.add_argument("--world",required=True);p.add_argument("--as-of",required=True);p.add_argument("--output",required=True);a=p.parse_args()
    read=lambda x:json.loads(pathlib.Path(x).read_text());result=build_label_queue([read(a.madrid),read(a.world)],a.as_of)
    pathlib.Path(a.output).write_text(json.dumps(result,ensure_ascii=False,separators=(",",":")))
    print(json.dumps({k:result[k] for k in ("knownLabels","partialEvidenceLabels","reviewPendingKnownLabels","pendingKnownTasks","evidenceReadyTasks","globalCoverage")}))
