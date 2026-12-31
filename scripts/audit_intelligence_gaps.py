"""Read-only AAA gap inventory. No external requests or paid dependencies."""
import json, pathlib, datetime, collections, hashlib, os, math
from build_artist_links import build, strings
from urllib.parse import urlsplit
import re

def valid_number(value, lower, upper):
    return type(value) in (int, float) and lower <= value <= upper and (type(value) is int or math.isfinite(value))

def valid_price(value):
    # Reject bools, numeric strings, negative and non-finite amounts.
    if not valid_number(value, 0, float('inf')): return False
    try: return math.isfinite(value)
    except OverflowError: return False

def price_state(event):
    # Keep an explicit legitimate zero. A priceBasis description is provenance, not a numeric amount.
    values=[event.get(k) for k in ('price','priceMin','ticketPrice')]
    tiers=event.get('tiers')
    if isinstance(tiers,list): values += [t.get('price') for t in tiers if isinstance(t,dict)]
    if any(valid_price(v) for v in values): return None
    return 'price_invalid' if any(v is not None for v in values) else 'price_unknown'

def valid_date(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value): return False
    try: return datetime.date.fromisoformat(value).isoformat()==value
    except ValueError: return False

# Structural DNS HTTPS guard only; neither resolves nor verifies source content.
def source_ok(value):
    if not isinstance(value,str) or re.search(r"[\s\\\x00-\x1f\x7f]", value): return False
    m=re.match(r"^https://([A-Za-z0-9.-]+)(?::([0-9]{1,5}))?(?:[/?#]|$)", value)
    if not m: return False
    host=m.group(1).lower(); labels=host.split("."); port=m.group(2)
    if len(labels)<2 or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", x) for x in labels): return False
    if not re.fullmatch(r"(?:[a-z]{2,63}|xn--[a-z0-9-]+)", labels[-1]) or labels[-1] in ("local","localhost","internal","lan","home"): return False
    if port is not None and not 1<=int(port)<=65535: return False
    try:
        u=urlsplit(value); _=u.port
        return u.scheme=="https" and u.hostname==host and u.username is None and u.password is None
    except ValueError: return False

def documented_history(event, as_of):
    h=event.get("history")
    if not isinstance(h,dict): return False
    end=event.get("endDate") or event.get("date")
    checked=h.get("checkedAt")
    return h.get("status")=="held" and source_ok(h.get("source")) and valid_date(end) and valid_date(checked) and valid_date(as_of) and end<checked<=as_of

def review_evidence_ok(event, evidence, as_of):
    end=event.get("endDate") or event.get("date")
    if not isinstance(evidence,dict) or not valid_date(as_of) or not valid_date(end): return False
    pub=evidence.get("publishedAt"); checked=evidence.get("checkedAt"); note=evidence.get("note")
    return (evidence.get("eventId")==event.get("id") and evidence.get("kind") in ("post_event_report","post_event_measurement")
        and source_ok(evidence.get("source")) and valid_date(pub) and valid_date(checked)
        and end<pub<=checked<=as_of and isinstance(note,str) and bool(note.strip()))

def measured_score(event, as_of):
    impact=event.get("impact")
    if str(event.get("status") or "").strip().lower() in ("cancelled","postponed","cancelado","aplazado"): return None
    if not isinstance(impact,dict) or not documented_history(event,as_of) or not valid_number(impact.get("score"),0,100): return None
    components=impact.get("components")
    if not isinstance(components,dict): return None
    weights={"sales":30,"attendance":25,"reception":10}; coverage=total=0; direct=False
    for name,c in components.items():
        if not isinstance(c,dict): return None
        if c.get("score") is None: continue
        if name not in weights or c.get("basis")!="measured_ratio": return None
        v=c.get("observation")
        if not review_evidence_ok(event,v,as_of) or v.get("kind")!="post_event_measurement" or v.get("dimension")!=name: return None
        n=v.get("numerator"); d=v.get("denominator")
        if type(n) is not int or type(d) is not int or not 0<=n<=d<=9007199254740991 or not d: return None
        if v.get("scope")!="event_total" or v.get("comparable") is not True or (name=="reception" and d<10): return None
        score=math.floor(100*n/d+0.5)
        if not valid_number(c.get("score"),0,100) or c["score"]!=score: return None
        coverage+=weights[name]; total+=score*weights[name]; direct=direct or name in ("sales","attendance")
    if coverage<60 or not direct or impact.get("coverage")!=coverage or impact["score"]!=math.floor(total/coverage+0.5): return None
    return impact["score"]

def label_evidence_report(datasets, as_of):
    profiles={a.get("id") for d in datasets for a in d.get("artists",[]) if a.get("id") and not a.get("isCandidate")}
    labels={}
    links=set()
    for d in datasets:
        for a in d.get("artists",[]):
            if a.get("id") in profiles:
                links.update((a["id"],lid) for lid in strings(a.get("labelIds")))
        for label in d.get("labels",[]):
            lid=label.get("id")
            if not isinstance(lid,str) or not lid: continue
            if lid in labels and labels[lid]!=label: raise ValueError("conflicting label identity "+lid)
            labels[lid]=label
    rows=[]
    for lid,label in sorted(labels.items()):
        role_links=[]
        for field,role in [("founderArtistIds","founder"),("operatorArtistIds","operator")]:
            for aid in sorted(set(strings(label.get(field)))):
                role_links.append({"artistId":aid,"role":role,"profilePresent":aid in profiles,"artistBacklink":(aid,lid) in links})
        checked=label.get("evidenceCheckedAt")
        structural=source_ok(label.get("source")) and valid_date(checked) and valid_date(as_of) and checked<=as_of
        rows.append({"id":lid,"name":label.get("name"),"source":label.get("source"),"checkedAt":checked,
            "state":"partial_evidence_recorded" if structural and role_links and all(x["profilePresent"] and x["artistBacklink"] for x in role_links) else "review_pending",
            "relationships":role_links})
    return {"mode":"independent_label_evidence_inventory","knownLabels":len(rows),"partialEvidenceLabels":sum(r["state"]=="partial_evidence_recorded" for r in rows),
        "reviewPendingKnownLabels":sum(r["state"]=="review_pending" for r in rows),"unresolvedLabelLinks":[{"artistId":aid,"labelId":lid} for aid,lid in sorted(links) if lid not in labels],
        "globalCoverage":None,"rows":rows}

def audit(root=pathlib.Path('.')):
    graph=build(root)
    gaps=[]
    checks=[]
    datasets=[]
    def add(process, scope, entity, reason):
        key=[process,scope,str(entity),reason]
        gaps.append(dict(id=hashlib.sha256(json.dumps(key).encode()).hexdigest()[:24],process=process,scope=scope,entityId=entity,reason=reason,state="pending",priority="P1",attempts=None))
    for scope,path in [('madrid','agenda.json'),('world','catalog/world-events.json')]:
        d=json.loads((root/path).read_text())
        datasets.append(d)
        for collection in ('events','venues'):
            ids=[r['id'] for r in d[collection]]
            if len(ids)!=len(set(ids)): raise ValueError(scope+': duplicate '+collection+' IDs')
        venues={v['id'] for v in d['venues']}
        for e in d['events']:
            if (e.get('venueId') or e.get('venue')) not in venues: raise ValueError(scope+': broken venue')
            start=datetime.date.fromisoformat(e['date'])
            if e.get('endDate') and datetime.date.fromisoformat(e['endDate'])<start: raise ValueError(scope+': invalid date range')
            eid=e['id']
            if not any(source_ok(e.get(k)) for k in ('source','ticket')): add('Source Intelligence',scope,eid,'invalid_source' if any(e.get(k) is not None for k in ('source','ticket')) else 'missing_source')
            if str(e.get('status') or '').strip().lower() not in ('cancelado','aplazado','cancelled','postponed') and not valid_number(e.get('hype'),0,100): add('HYPE Engine',scope,eid,'missing_score' if e.get('hype') is None else 'invalid_score')
            price_gap=price_state(e)
            if price_gap: add('Ticket Intelligence',scope,eid,price_gap)
            if not (e.get('music') or {}).get('ids') and not e.get('genre'): add('City Intelligence',scope,eid,'music_unclassified')
            if not strings(e.get('artists')) and not strings(e.get('artistIds')): add('Global Artist Intelligence',scope,eid,'credits_unknown')
            if not any(e.get(k) for k in ('promoter','promoterId','promoters')): add('Promoter & Label Intelligence',scope,eid,'promoter_unknown')
            if not e.get('poster'): add('City Intelligence',scope,eid,'poster_unknown')
            # Date alone cannot prove local completion; queue for investigation only.
            if str(e.get('status') or '').strip().lower() not in ('cancelado','aplazado','cancelled','postponed') and (e.get('endDate') or e['date']) < datetime.date.today().isoformat():
                if measured_score(e,datetime.date.today().isoformat()) is None: add('IMPACT Engine',scope,eid,'completion_and_evidence_review')
                if not documented_history(e, datetime.date.today().isoformat()): add('Historical Recovery',scope,eid,'history_unverified')
        for v in d['venues']:
            if v.get('lat') is None or v.get('lon') is None: add('Venue Intelligence',scope,v['id'],'coordinates_unknown')
            elif not valid_number(v['lat'],-90,90) or not valid_number(v['lon'],-180,180): add('Venue Intelligence',scope,v['id'],'coordinates_invalid')
            if not v.get('address') or str(v['address']).strip().lower() in ('por verificar','por confirmar','pendiente','desconocido','unknown','n/a','tbc','tba'): add('Venue Intelligence',scope,v['id'],'address_unknown')
        for k in ('radar','promoters','labels','artists'):
            if not d.get(k): add({'radar':'Cultural Radar','artists':'Global Artist Intelligence','promoters':'Promoter & Label Intelligence','labels':'Promoter & Label Intelligence'}[k],scope,k,'empty_collection')
        checks.append(dict(scope=scope,events=len(d['events']),venues=len(venues),state='passed'))
    for r in graph['unresolvedIds']: add('Data Integrity','global',r['eventId'],'missing_artist:'+r['artistId'])
    for r in graph['candidateArtistEvents']: add('Interlink Engine','global',r['eventId'],'identity_review:'+r['name'])
    for g in gaps:
        if g['process'] in ('Data Integrity','Interlink Engine','HYPE Engine','Source Intelligence'): g['priority']='P0'
        elif g['process'] in ('Historical Recovery','Cultural Radar'): g['priority']='P2'
    gaps.sort(key=lambda g:(g['priority'],g['process'],g['id']))
    counts=dict(collections.Counter(g['process'] for g in gaps))
    modules=['Data Integrity','Self-Healing & Gap Recovery','Worldwide Intelligence','City Intelligence','Global Artist Intelligence','Venue Intelligence','Promoter & Label Intelligence','HYPE Engine','IMPACT Engine','Ticket Intelligence','Historical Recovery','Cultural Radar','Source Intelligence','Operations & Deployment','Financial Control','Interlink Engine']
    states={'Data Integrity':'validation_passed','Self-Healing & Gap Recovery':'queue_generated_only','Interlink Engine':'graph_generated','Operations & Deployment':'build_in_progress','Financial Control':'billing_unverified'}
    status=[dict(process=n,state=states.get(n,'gaps_detected_only' if n in counts else 'research_unverified'),pendingGaps=counts.get(n,0),researchCompleted=None) for n in modules]
    labels=label_evidence_report(datasets,datetime.date.today().isoformat())
    status.append(dict(process="Label Intelligence",state="partial_evidence_inventory",pendingGaps=None,researchCompleted=None))
    return dict(labelResearch=labels,schemaVersion=2,mode='read_only_prioritized_queue',generatedAt=datetime.datetime.now(datetime.timezone.utc).isoformat(),commit=os.environ.get('GITHUB_SHA'),checks=checks,modules=status,graph=graph['stats'],counts=counts,gaps=gaps)
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);a=p.parse_args()
    target=pathlib.Path(a.output);root=target.parent.parent;result=audit(root if (root/'agenda.json').exists() else pathlib.Path('.'));target.parent.mkdir(parents=True,exist_ok=True);target.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':')))
    print(json.dumps(result['counts']))
