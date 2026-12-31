#!/usr/bin/env python3
"""Independent Python validation of an existing local D+1/D+3/D+7 release schedule."""
import argparse,collections,datetime as dt,hashlib,json,pathlib,re
from zoneinfo import ZoneInfo,ZoneInfoNotFoundError
from audit_intelligence_gaps import valid_date,history_evidence_state,measured_score,review_evidence_ok
from ops_readiness import safe_bytes,strict_load,write_exclusive
SCOPES=('madrid','world');DAYS=(1,3,7);CANCELLED={'cancelled','postponed','cancelado','aplazado'}
def need(ok,msg):
 if not ok:raise ValueError(msg)
def instant(v):
 if not isinstance(v,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})',v):raise ValueError('explicit zoned timestamp required')
 return dt.datetime.fromisoformat(v.replace('Z','+00:00'))
def state(e):return str(e.get('status') or '').strip().lower()
def review_done(e,day,due,now,zone):
 i=e.get('impact');reviews=i.get('reviews') if isinstance(i,dict) else None
 for r in reviews if isinstance(reviews,list) else []:
  if not isinstance(r,dict) or type(r.get('day')) is not int or r['day']!=day or not isinstance(r.get('evidence'),list):continue
  try:completed=instant(r.get('completedAt'))
  except ValueError:continue
  local=completed.astimezone(zone).date().isoformat()
  if completed<=now and local>=due and history_evidence_state(e,local)!='not_confirmed' and any(review_evidence_ok(e,v,local) for v in r['evidence']):return True
 return False
def expected(e,scope,now):
 eid=e.get('id');need(isinstance(eid,str) and bool(eid.strip()),'invalid event ID');start=e.get('date');end=e.get('endDate');need(valid_date(start),'invalid event start '+eid)
 if state(e) in CANCELLED:return 'excluded',None,[]
 clock=e.get('endTime');tz=e.get('timeZone')
 if not end or not isinstance(clock,str) or not re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d',clock) or not tz:return 'unknown','missing explicit local end date/time or IANA timezone',[]
 if not valid_date(end):return 'unknown','invalid local end or timezone',[]
 need(end>=start,'reversed explicit event end '+eid)
 try:zone=ZoneInfo(tz);today=now.astimezone(zone).date().isoformat()
 except (ZoneInfoNotFoundError,ValueError,TypeError):return 'unknown','invalid local end or timezone',[]
 hist=history_evidence_state(e,today);score=measured_score(e,today);rows=[]
 for day in DAYS:
  due=(dt.date.fromisoformat(end)+dt.timedelta(days=day)).isoformat();status='reviewed' if review_done(e,day,due,now,zone) else 'scheduled' if due>today else 'due' if due==today else 'overdue';r=dict(id=f'{scope}:{eid}:D+{day}',scope=scope,eventId=eid,timeZone=tz,scheduledEndDate=end,scheduledEndTime=clock,day=day,dueLocalDate=due,status=status,celebration='documented' if hist!='not_confirmed' else 'not_confirmed',celebrationEvidence=hist,score=score,source=e.get('source') or None)
  if 'title' in e:r['title']=e['title']
  rows.append(r)
 return 'scheduled',None,rows
def build(datasets,schedule):
 need(set(datasets)==set(SCOPES),'expected exact catalogue scopes');need(schedule.get('schemaVersion')==1,'unsupported schedule version');now=instant(schedule.get('generatedAt'));need(all(isinstance(schedule.get(k),list) for k in ('queue','unknown','excluded')),'invalid queue collections');seen=set();rows=[];q={};unknown={};excluded=set();utc=now.astimezone(dt.timezone.utc).date().isoformat()
 for scope in SCOPES:
  for e in datasets[scope]['events']:
   kind,reason,slots=expected(e,scope,now);eid=e['id'];need(eid not in seen,'duplicate event ID '+eid);seen.add(eid)
   if kind=='excluded':excluded.add(eid)
   elif kind=='unknown':unknown[(scope,eid)]=reason
   else:q.update({s['id']:s for s in slots})
   rows.append(dict(scope=scope,eventId=eid,state=kind,reason=reason,reviewSlots=[dict(day=s['day'],dueLocalDate=s['dueLocalDate'],status=s['status']) for s in slots],measuredScore=slots[0]['score'] if slots else None,catalogueMeasuredScoreUtc=measured_score(e,utc),celebrationEvidence=slots[0]['celebrationEvidence'] if slots else history_evidence_state(e,utc)))
 observed={}
 for s in schedule['queue']:
  need(isinstance(s,dict) and isinstance(s.get('id'),str),'invalid queue row');need(s['id'] not in observed,'duplicate queue row');observed[s['id']]=s
 need(set(observed)==set(q),'queue ID partition mismatch')
 for slot,r in q.items():
  need(observed[slot]==r and type(observed[slot]['day']) is int and (observed[slot]['score'] is None or type(observed[slot]['score']) in (int,float)),'queue evidence/date/state mismatch: '+slot)
 need(all(a['dueLocalDate']<=b['dueLocalDate'] for a,b in zip(schedule['queue'],schedule['queue'][1:])),'queue not ordered by due date')
 actual_unknown={}
 for r in schedule['unknown']:
  need(isinstance(r,dict) and set(r)=={'scope','eventId','reason'},'invalid unknown row');k=(r['scope'],r['eventId']);need(k not in actual_unknown,'duplicate unknown row');actual_unknown[k]=r['reason']
 need(actual_unknown==unknown,'unknown end partition mismatch');need(all(isinstance(v,str) for v in schedule['excluded']) and len(set(schedule['excluded']))==len(schedule['excluded']) and set(schedule['excluded'])==excluded,'excluded status partition mismatch')
 rows.sort(key=lambda r:(r['scope'],r['eventId']));need(len(seen)==len(q)//3+len(unknown)+len(excluded) and len(q)%3==0,'unbalanced event partition')
 return dict(schemaVersion=1,generatedAt=schedule['generatedAt'],mode='offline_exact_schedule_parity',policy='Independent local calendar arithmetic and existing measurement guard. Review is not attendance or source-content verification; no score generated, no jobs run, no source fetched.',summary=dict(totalEvents=len(rows),scheduledEvents=len(q)//3,reviewSlots=len(q),reviewStates=dict(sorted(collections.Counter(s['status'] for s in q.values()).items())),unknownEndEvents=len(unknown),excludedEvents=len(excluded),measuredEvents=sum(r['measuredScore'] is not None for r in rows),catalogueMeasuredEventsUtc=sum(r['catalogueMeasuredScoreUtc'] is not None for r in rows),celebrationEvidenceStates=dict(sorted(collections.Counter(r['celebrationEvidence'] for r in rows).items())),attendanceVerified=None,sourceRightsVerified=None),events=rows)
def main():
 p=argparse.ArgumentParser();p.add_argument('--root',type=pathlib.Path,required=True);p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args();paths={'madrid':'agenda.json','world':'catalog/world-events.json','schedule':'catalog/impact-schedule.json'};raw={s:safe_bytes(a.root/path) for s,path in paths.items()};d={s:strict_load(v) for s,v in raw.items()};r=build({s:d[s] for s in SCOPES},d['schedule']);r['inputSha256']={paths[s]:hashlib.sha256(v).hexdigest() for s,v in raw.items()};digest=write_exclusive(a.output,r);print(json.dumps({'reportSha256':digest,'summary':r['summary']},sort_keys=True))
if __name__=='__main__':main()
