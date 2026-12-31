import copy, json, pathlib, sys, unittest
from historical_readiness import build
AS_OF='2026-12-31'
URL='https://official.example.org/events/exact'
def event(eid='x',**kw):
 return dict(id=eid,date='2026-12-15',status='listed',source=URL,**kw)
def held(**kw):
 h=dict(status='held',source=URL,checkedAt='2026-12-20',publishedAt='2026-12-16');h.update(kw);return h
def report(rows):return build({'madrid':{'events':rows},'world':{'events':[]}},AS_OF)
def one(e):return report([e])['events'][0]
class History(unittest.TestCase):
 def test_valid_and_legacy(self):
  self.assertEqual(one(event(history=held()))['classification'],'held_dated_post_event')
  self.assertEqual(one(event(history=held(publishedAt=None)))['classification'],'held_undated_legacy')
  self.assertIsNone(one(event(history=held()))['attendanceVerified'])
  self.assertIsNone(one(event(history=held()))['impactScore'])
 def test_chronology(self):
  for h in [held(publishedAt='2026-12-15'),held(publishedAt='2026-12-21'),held(checkedAt='2027-01-01'),held(source='http://example.org'),held(publishedAt='2026-02-30')]:
   self.assertEqual(one(event(history=h))['classification'],'unresolved')
  self.assertEqual(one(event(history=held(),endDate='2026-12-17'))['classification'],'unresolved')
 def test_cancellation(self):
  e=event(history=dict(status='cancelled',source=URL,publishedAt='2026-12-14',checkedAt='2026-12-20'));e['status']='cancelado'
  r=one(e);self.assertEqual(r['classification'],'cancelled');self.assertEqual(r['cancellationEvidence'],'dated_cancellation_claim');self.assertFalse(r['heldClaim'])
  e['history']=held();self.assertEqual(one(e)['cancellationEvidence'],'conflicting_history_claim')
  e.pop('history');self.assertEqual(one(e)['cancellationEvidence'],'listing_only')
 def test_pending(self):
  self.assertEqual(one(event())['classification'],'stale_listing')
  e=event();e['date']='2026-12-31';self.assertEqual(one(e)['classification'],'announced_or_ongoing')
  e['date']='2027-01-01';self.assertEqual(one(e)['classification'],'announced_or_ongoing')
  e['historyStatus']='held';self.assertEqual(one(e)['classification'],'unresolved')
  e=event();e['status']='aplazado';self.assertEqual(one(e)['classification'],'postponed')
 def test_exact_balance_and_no_mutation(self):
  rows=[event('one',history=held()),event('two'),event('three',history=held(publishedAt=None))]; old=copy.deepcopy(rows);r=report(rows)
  self.assertEqual(rows,old);self.assertEqual(r['summary']['total'],3);self.assertEqual(r['summary']['activePast'],3);self.assertEqual(r['summary']['historicalGaps'],1)
  self.assertEqual(sum(r['summary']['classifications'].values()),3);self.assertEqual([x['eventId'] for x in r['events']],['one','three','two'])
  self.assertEqual(report(rows),report(list(reversed(rows))))
 def test_invalid_identity_date_and_asof(self):
  with self.assertRaises(ValueError):report([event(),event()])
  e=event();e['date']='2026-02-30'
  with self.assertRaises(ValueError):report([e])
  with self.assertRaises(ValueError):build({'madrid':{'events':[]},'world':{'events':[]}},'2026-02-30')
if __name__=='__main__':unittest.main()
