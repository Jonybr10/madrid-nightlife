import copy,unittest
from impact_readiness import build
NOW='2026-12-31T02:04:20.153Z';URL='https://official.example.org/events/exact'
def event(**kw):return dict({'id':'x','date':'2026-12-30','endDate':'2026-12-30','endTime':'23:00','timeZone':'Europe/Madrid','title':'Example','source':URL},**kw)
def queue(**kw):
 return [dict({'id':f'madrid:x:D+{n}','scope':'madrid','eventId':'x','title':'Example','timeZone':'Europe/Madrid','scheduledEndDate':'2026-12-30','scheduledEndTime':'23:00','day':n,'dueLocalDate':{1:'2026-12-31',3:'2027-01-02',7:'2027-01-06'}[n],'status':'due' if n==1 else 'scheduled','celebration':'not_confirmed','celebrationEvidence':'not_confirmed','score':None,'source':URL},**kw) for n in (1,3,7)]
def sched(q=None,unknown=None,excluded=None):return {'schemaVersion':1,'generatedAt':NOW,'queue':queue() if q is None else q,'unknown':unknown or [],'excluded':excluded or []}
def run(e,s):return build({'madrid':{'events':[e]},'world':{'events':[]}},s)
class Tests(unittest.TestCase):
 def test_valid(self):
  e=event();s=sched();before=copy.deepcopy((e,s));r=run(e,s);self.assertEqual((e,s),before);self.assertEqual(r['summary']['scheduledEvents'],1);self.assertEqual(r['summary']['reviewStates'],{'due':1,'scheduled':2});self.assertEqual(r['summary']['measuredEvents'],0);self.assertIsNone(r['events'][0]['measuredScore']);self.assertEqual(r,run(e,s))
 def test_unknown(self):
  e=event(endTime=None);r=run(e,sched(q=[],unknown=[{'scope':'madrid','eventId':'x','reason':'missing explicit local end date/time or IANA timezone'}]));self.assertEqual(r['summary']['unknownEndEvents'],1)
 def test_cancelled(self):
  for status in ('cancelado','postponed'):
   r=run(event(status=status,impact={'score':99}),sched(q=[],excluded=['x']));self.assertEqual(r['summary']['excludedEvents'],1);self.assertEqual(r['summary']['measuredEvents'],0)
 def test_mismatch(self):
  for k,v in [('dueLocalDate','2026-12-30'),('status','reviewed'),('score',80),('celebration','documented'),('day',2),('eventId','wrong')]:
   q=queue();q[0][k]=v
   with self.assertRaises(ValueError):run(event(),sched(q=q))
  q=queue();q.pop()
  with self.assertRaises(ValueError):run(event(),sched(q=q))
  q=queue();q.append(q[0].copy())
  with self.assertRaises(ValueError):run(event(),sched(q=q))
 def test_tz_date(self):
  e=event(timeZone='America/Los_Angeles');q=queue(timeZone=e['timeZone']);q[0]['status']='scheduled';r=run(e,sched(q=q));self.assertEqual(r['summary']['reviewStates'],{'scheduled':3})
 def test_dated_review_and_measured_evidence(self):
  h={'status':'held','source':URL,'checkedAt':'2026-12-31','publishedAt':'2026-12-31'}
  v={'eventId':'x','kind':'post_event_report','source':URL,'publishedAt':'2026-12-31','checkedAt':'2026-12-31','note':'Specific report'}
  def component(dim,n,d):return {'score':80,'basis':'measured_ratio','observation':{**v,'kind':'post_event_measurement','dimension':dim,'numerator':n,'denominator':d,'scope':'event_total','comparable':True}}
  e=event(history=h,impact={'score':80,'coverage':65,'components':{'sales':component('sales',80,100),'attendance':component('attendance',80,100),'reception':component('reception',8,10)},'reviews':[{'day':1,'completedAt':'2026-12-31T01:00:00Z','evidence':[v]}]})
  q=queue(celebration='documented',celebrationEvidence='dated_post_event_claim',score=80);q[0]['status']='reviewed';r=run(e,sched(q=q));self.assertEqual(r['summary']['measuredEvents'],1);self.assertEqual(r['summary']['reviewStates'],{'reviewed':1,'scheduled':2});self.assertEqual(r['events'][0]['measuredScore'],80)
  e['impact']['reviews'][0]['completedAt']='2026-12-31T01:00:00';self.assertRaises(ValueError,run,e,sched(q=q))
 def test_reversed_end(self):
  with self.assertRaises(ValueError):run(event(date='2026-12-31'),sched())
 def test_bare_numeric_not_score(self):
  r=run(event(impact={'score':85}),sched());self.assertEqual(r['summary']['measuredEvents'],0);self.assertIsNone(r['events'][0]['measuredScore'])
if __name__=='__main__':unittest.main()
