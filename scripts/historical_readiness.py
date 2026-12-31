#!/usr/bin/env python3
"""Independent, offline historical classification; no source fetching or factual certification."""
import argparse, collections, hashlib, json, pathlib
from audit_intelligence_gaps import history_evidence_state, source_ok, valid_date
from ops_readiness import safe_bytes, strict_load, write_exclusive
SCOPES=('madrid','world')
CANCELLED={'cancelled','cancelado'}
POSTPONED={'postponed','aplazado'}
POLICY='Classification of existing source claims only. HTTPS syntax and date ordering do not verify content, publication rights, attendance, sales, or IMPACT. No new source or measurement acquired.'
def normalize(x):return str(x or '').strip().lower()
def need(condition,message):
 if not condition:raise ValueError(message)
def classify(e,as_of):
 eid=e.get('id'); start=e.get('date');end=e.get('endDate') or start
 need(isinstance(eid,str) and bool(eid.strip()) and eid==eid.strip(),'invalid event ID')
 need(valid_date(start) and valid_date(end) and start<=end,'invalid event date range: '+eid)
 st=normalize(e.get('status'));hs=normalize(e.get('historyStatus'));h=e.get('history');is_claim=isinstance(h,dict); claim=h if is_claim else {}
 temporal=history_evidence_state(e,as_of); past=end<as_of; cancelled=st in CANCELLED; postponed=st in POSTPONED
 cancellation=None
 if cancelled:
  cls='cancelled'; cancellation='listing_only'
  if h is not None:
   if claim.get('status')=='held' or hs=='held':cancellation='conflicting_history_claim'
   elif claim.get('status')=='cancelled':
    published=claim.get('publishedAt'); checked=claim.get('checkedAt')
    verified=source_ok(claim.get('source')) and valid_date(checked) and checked<=as_of
    cancellation=('undated_cancellation_claim' if verified and published is None else 'dated_cancellation_claim' if verified and valid_date(published) and published<=checked else 'invalid_cancellation_claim')
   else:cancellation='invalid_cancellation_claim'
 elif postponed:cls='postponed'
 elif temporal=='dated_post_event_claim':cls='held_dated_post_event'
 elif temporal=='undated_documented_claim':cls='held_undated_legacy'
 elif h is not None or hs in ('held','cancelled','postponed','cancelado','aplazado'):cls='unresolved'
 elif past:cls='stale_listing'
 else:cls='announced_or_ongoing'
 held=cls in ('held_dated_post_event','held_undated_legacy'); active=past and not cancelled and not postponed
 return dict(eventId=eid,startDate=start,endDate=end,classification=cls,listingStatus=st or None,storedHistoryStatus=hs or None,chronologyState=temporal,heldClaim=held,activePast=active,historicalGap=active and not held,cancellationEvidence=cancellation,source=claim.get('source') if source_ok(claim.get('source')) else None,checkedAt=claim.get('checkedAt') if valid_date(claim.get('checkedAt')) else None,publishedAt=claim.get('publishedAt') if valid_date(claim.get('publishedAt')) else None,attendanceVerified=None,impactScore=None)
def build(datasets,as_of):
 need(valid_date(as_of),'invalid as-of date');need(set(datasets)==set(SCOPES),'exact Madrid and world datasets required'); rows=[]
 for scope in SCOPES:
  data=datasets[scope];events=data.get('events');need(isinstance(events,list),'missing event array: '+scope);seen=set()
  for e in events:
   need(isinstance(e,dict),'invalid event record');r=classify(e,as_of);eid=r['eventId'];need(eid not in seen,'duplicate event ID: '+scope+':'+eid);seen.add(eid); rows.append({'scope':scope,**r})
 rows.sort(key=lambda r:(r['scope'],r['eventId'])); counts=collections.Counter(r['classification'] for r in rows)
 summary=dict(total=len(rows),classifications=dict(sorted(counts.items())),activePast=sum(r['activePast'] for r in rows),historicalGaps=sum(r['historicalGap'] for r in rows),datedPostEventClaims=counts['held_dated_post_event'],undatedLegacyClaims=counts['held_undated_legacy'],cancelled=counts['cancelled'],postponed=counts['postponed'],attendanceVerified=None,measuredImpact=None,sourceRightsVerified=None)
 need(summary['activePast']==summary['historicalGaps']+summary['datedPostEventClaims']+summary['undatedLegacyClaims'],'historical partition mismatch')
 return dict(schemaVersion=1,asOf=as_of,mode='offline_existing_claims_only',policy=POLICY,summary=summary,events=rows)
def main():
 p=argparse.ArgumentParser();p.add_argument('--root',type=pathlib.Path,required=True);p.add_argument('--as-of',required=True);p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args()
 files={'madrid':'agenda.json','world':'catalog/world-events.json'};raw={s:safe_bytes(a.root/f) for s,f in files.items()}; result=build({s:strict_load(v) for s,v in raw.items()},a.as_of);result['inputSha256']={files[s]:hashlib.sha256(v).hexdigest() for s,v in raw.items()};digest=write_exclusive(a.output,result);print(json.dumps({'reportSha256':digest,'summary':result['summary']},sort_keys=True))
if __name__=='__main__':main()
