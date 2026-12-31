"""Independent read-only event promoter role review; no external retrieval or identity inference."""
import argparse,hashlib,json,os,pathlib
from label_research_queue import valid_date, source_ok
DIRECT_KINDS={'explicit_event_listing','direct_promoter','direct_event_organizer','official_event_announcement'}
def name(v):return isinstance(v,str) and bool(v.strip()) and v==v.strip() and v.casefold() not in {'unknown','n/d','n/a','-','tbd','desconocido'}
def rows(v):
 if not isinstance(v,list):raise ValueError('expected list')
 return v
def direct_evidence(e,event,claim,day,allowed_sources):
 return (isinstance(e,dict) and e.get('eventId')==event and e.get('promoterName')==claim and e.get('role')=='promoter'
  and isinstance(e.get('sourceKind'),str) and e['sourceKind'] in DIRECT_KINDS and source_ok(e.get('source')) and e['source'] in allowed_sources
  and valid_date(e.get('checkedAt')) and e['checkedAt']<=day and name(e.get('publisher')) and name(e.get('note')))
def task_id(*k):return hashlib.sha256(json.dumps(k,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()[:24]
def build_promoter_queue(datasets,as_of):
 if not valid_date(as_of):raise ValueError('invalid as_of')
 events={};profiles={}
 for dataset in datasets:
  for p in rows(dataset.get('promoters',[])):
   if not isinstance(p,dict) or not name(p.get('name')):raise ValueError('bad promoter profile')
   profiles.setdefault(p['name'],[]).append(p)
  for e in rows(dataset['events']):
   if not isinstance(e,dict) or not name(e.get('id')) or e['id'] in events:raise ValueError('invalid or duplicate event id')
   events[e['id']]=e
 task=[];unknown=legacy_count=disagreement=matched=unmatched=ready=names=invalid=0
 for eid,e in sorted(events.items()):
  primary=e.get('promoter');listed=e.get('promoters') or []
  malformed=not isinstance(listed,list) or any(not name(v) for v in listed)
  listed={v for v in listed if name(v)} if isinstance(listed,list) else set()
  claims=listed|({primary} if name(primary) else set())
  disagree=bool(name(primary) and listed and primary not in listed);disagreement+=disagree
  sources={v for v in [e.get('source')]+(e.get('additionalSources') if isinstance(e.get('additionalSources'),list) else []) if source_ok(v)}
  legacy=e.get('promoterEvidence');legacy_present=isinstance(legacy,(str,dict)) and bool(legacy);legacy_count+=legacy_present
  legacy_linked=isinstance(legacy,dict) and source_ok(legacy.get('source')) and legacy['source'] in sources and valid_date(legacy.get('checkedAt')) and legacy['checkedAt']<=as_of and name(legacy.get('note'))
  evidence=e.get('promoterRoleEvidence',[]);malformed_evidence=not isinstance(evidence,list); evidence=evidence if isinstance(evidence,list) else []
  valid={p:[v for v in evidence if direct_evidence(v,eid,p,as_of,sources)] for p in claims}
  invalid_count=len(evidence)-sum(map(len,valid.values()));invalid+=invalid_count+malformed_evidence
  if not claims:
   unknown+=1;task.append({'taskId':task_id(eid,None),'eventId':eid,'promoterName':None,'state':'pending','issues':['explicit_promoter_unknown'],'sourceRefs':sorted(sources),'otherRolesPresent':[k for k in ('organizer','host','secondaryHost') if name(e.get(k))]});continue
  for p in sorted(claims):
   names+=1;matches=profiles.get(p,[]);unique=bool(len(matches)==1 and source_ok(matches[0].get('source')) and valid_date(matches[0].get('reviewedAt')) and matches[0]['reviewedAt']<=as_of)
   matched+=unique;unmatched+=not unique
   ev=valid[p];issues=[]
   if disagree:issues.append('primary_list_disagreement')
   if malformed:issues.append('malformed_promoter_list')
   if malformed_evidence or invalid_count:issues.append('invalid_or_unclaimed_role_evidence')
   if not ev:issues.append('no_subject_bound_direct_role_evidence')
   if len({v['source'] for v in ev})!=len(ev):issues.append('duplicate_role_source')
   ready+=not issues
   task.append({'taskId':task_id(eid,p),'eventId':eid,'promoterName':p,'state':'pending' if issues else 'evidence_ready','issues':sorted(issues),'sourceRefs':sorted(sources),'legacyRoleEvidence':'event_level_candidate' if legacy_linked else 'unbound_legacy' if legacy_present else None,'exactProfileMatch':unique,'matchedProfileSource':matches[0]['source'] if unique else None,'directEvidence':sorted(ev,key=lambda x:(x['source'],x['checkedAt']))})
 return {'schemaVersion':1,'mode':'independent_promoter_role_queue','asOf':as_of,'events':len(events),'knownProfileNames':len(profiles),'namedRoleClaims':names,'unknownRoleEvents':unknown,'primaryListDisagreements':disagreement,'matchedRoleProfiles':matched,'unmatchedRoleProfiles':unmatched,'legacyEventEvidence':legacy_count,'invalidRoleEvidenceRecords':invalid,'evidenceReadyRoleClaims':ready,'pendingTasks':sum(t['state']=='pending' for t in task),'globalCoverage':None,'verifiedPromoterRoles':None,'queue':task,'policy':'Exact explicit event promoter fields only. Other roles, names, profiles and unsigned legacy notes never prove event roles. Evidence ready is a structurally valid cited claim, not source-content verification. No external actions.'}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--madrid',required=True);p.add_argument('--world',required=True);p.add_argument('--as-of',required=True);p.add_argument('--output',required=True);a=p.parse_args()
 paths=[pathlib.Path(a.madrid),pathlib.Path(a.world)];out=pathlib.Path(a.output)
 d=build_promoter_queue([json.loads(x.read_bytes()) for x in paths],a.as_of);raw=json.dumps(d,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode();os.umask(0o077)
 with os.fdopen(os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),'wb') as f:f.write(raw)
 print(json.dumps({k:v for k,v in d.items() if k!='queue'},sort_keys=True))
