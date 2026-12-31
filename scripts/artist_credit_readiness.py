#!/usr/bin/env python3
"""Offline event-credit evidence classification, independent of profile directory/identity scores."""
import argparse,collections,hashlib,json,pathlib
from urllib.parse import urlsplit
from audit_intelligence_gaps import valid_date,source_ok
from ops_readiness import safe_bytes,strict_load,write_exclusive
SCOPES=('madrid','world')
# Previously identified restrictive sources: keep legacy records unchanged and hold these claims here.
# This is not a permission allowlist: for every other source, rights remain unknown.
RESTRICTED=('ra.co','residentadvisor.net','grayarea.co','unvrs.com','embracepresents.com','los40.com','livelasventas.com','brunchelectronik.com')
def name(x):return isinstance(x,str) and bool(x.strip()) and x==x.strip()
def names(x):return isinstance(x,list) and all(name(v) for v in x) and len(x)==len(set(x))
def need(ok,msg):
 if not ok:raise ValueError(msg)
def restricted(url):
 h=urlsplit(url).hostname or '';return any(h==x or h.endswith('.'+x) for x in RESTRICTED)
def classify(e,profiles,day):
 eid=e.get('id');need(name(eid),'invalid event id'); listed=e.get('artists'); ids=e.get('artistIds'); listed=[] if listed is None else listed;ids=[] if ids is None else ids
 need(names(listed) and names(ids),'malformed event credits: '+eid)
 need(all(x in profiles for x in ids),'unknown explicit artist ID: '+eid)
 h=e.get('artistEvidence');claimed=[];claimids=[];source=None;checked=None;publish=None
 if h is None:cls='legacy_text_claim' if name(e.get('artistCreditEvidence')) else 'listed_without_structured_evidence' if listed or ids else 'credits_unknown'
 elif not isinstance(h,dict):cls='invalid_structured_claim'
 else:
  source=h.get('source');checked=h.get('checkedAt');publish=h.get('publishedAt');claimed=h.get('names');claimids=h.get('artistIds');
  valid=(source_ok(source) and valid_date(checked) and checked<=day and (publish is None or valid_date(publish) and publish<=checked) and h.get('coverage')=='partial' and name(h.get('basis')) and names(claimed) and bool(claimed) and names(claimids) and set(claimed)<=set(listed) and set(claimids)<=set(ids))
  sources=[e.get('source'),e.get('ticket')]+(e.get('additionalSources') if isinstance(e.get('additionalSources'),list) else [])
  if not valid:cls='invalid_structured_claim'
  elif restricted(source):cls='known_source_rights_hold'
  elif source not in sources:cls='unlinked_source_claim'
  elif any(profiles[x] not in claimed for x in claimids):cls='profile_label_review'
  else:cls='linked_structural_claim'
 structural=cls=='linked_structural_claim'; covered=claimed if structural else [];bound=claimids if structural else []
 return dict(eventId=eid,classification=cls,creditsUnknown=not (listed or ids),explicitProfileIds=ids,listedNames=listed,coveredNames=covered,evidenceArtistIds=bound,uncoveredNames=[x for x in listed if x not in covered],source=source if structural else None,checkedAt=checked if valid_date(checked) else None,publishedAt=publish if valid_date(publish) else None,sourceRightsVerified=None,performanceVerified=None,score=None)
def build(datasets,day):
 need(valid_date(day),'invalid as-of date');need(set(datasets)==set(SCOPES),'expected exact catalogue scopes');profiles={};seen=set();rows=[]
 for scope in SCOPES:
  for p in datasets[scope]['artists']:
   if p.get('isCandidate'):continue
   pid=p.get('id');label=p.get('name');need(name(pid) and name(label),'invalid profile identity');need(pid not in profiles or profiles[pid]==label,'conflicting profile label');profiles[pid]=label
 for scope in SCOPES:
  for e in datasets[scope]['events']:
   r=classify(e,profiles,day);eid=r['eventId'];need(eid not in seen,'duplicate event ID');seen.add(eid);rows.append({'scope':scope,**r})
 rows.sort(key=lambda r:(r['scope'],r['eventId']));counts=collections.Counter(x['classification'] for x in rows)
 return dict(schemaVersion=1,asOf=day,mode='offline_event_credit_evidence_classification',policy='Structure only: existing event claims, exact names and explicit IDs; no source-content or rights validation, no identity inferred from name, no actual performance or score. Known restrictive sources remain held. Partial credit never means a full lineup.',summary=dict(totalEvents=len(rows),classifications=dict(sorted(counts.items())),explicitProfileLinks=sum(len(x['explicitProfileIds']) for x in rows),linkedStructuralClaims=counts['linked_structural_claim'],linkedEvidenceNames=sum(len(x['coveredNames']) for x in rows),linkedEvidenceIds=sum(len(x['evidenceArtistIds']) for x in rows),creditsUnknown=sum(x['creditsUnknown'] for x in rows),sourceRightsVerified=None,performancesVerified=None,measuredArtistScore=None),events=rows)
def main():
 p=argparse.ArgumentParser();p.add_argument('--root',type=pathlib.Path,required=True);p.add_argument('--as-of',required=True);p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args();paths={'madrid':'agenda.json','world':'catalog/world-events.json'};raw={s:safe_bytes(a.root/path) for s,path in paths.items()};r=build({s:strict_load(v) for s,v in raw.items()},a.as_of);r['inputSha256']={paths[s]:hashlib.sha256(v).hexdigest() for s,v in raw.items()};digest=write_exclusive(a.output,r);print(json.dumps({'reportSha256':digest,'summary':r['summary']},sort_keys=True))
if __name__=='__main__':main()
