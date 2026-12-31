import copy,unittest
from artist_credit_readiness import build
DAY='2026-12-31';URL='https://official.example.org/events/exact'
def event(**kw):
 return dict({'id':'event-a','date':'2026-12-12','source':URL,'artists':['Artist A','Guest B'],'artistIds':['a']},**kw)
def evidence(**kw):return dict({'source':URL,'checkedAt':DAY,'names':['Artist A'],'artistIds':['a'],'coverage':'partial','basis':'Explicit programme'},**kw)
def report(e):return build({'madrid':{'artists':[{'id':'a','name':'Artist A'}],'events':[e]},'world':{'artists':[],'events':[]}},DAY)
def one(e):return report(e)['events'][0]
class Tests(unittest.TestCase):
 def test_valid(self):
  r=one(event(artistEvidence=evidence()));self.assertEqual(r['classification'],'linked_structural_claim');self.assertEqual(r['evidenceArtistIds'],['a']);self.assertEqual(r['coveredNames'],['Artist A']);self.assertIsNone(r['sourceRightsVerified']);self.assertIsNone(r['performanceVerified']);self.assertEqual(r['uncoveredNames'],['Guest B'])
 def test_no_inference(self):
  r=one(event(artistIds=[],artistEvidence=evidence(artistIds=[])));self.assertEqual(r['evidenceArtistIds'],[]);self.assertEqual(r['explicitProfileIds'],[])
 def test_unbound(self):
  r=one(event(artistEvidence=evidence(source='https://another.example.org/event')));self.assertEqual(r['classification'],'unlinked_source_claim')
 def test_restricted(self):
  s='https://ra.co/events/1';r=one(event(source=s,artistEvidence=evidence(source=s)));self.assertEqual(r['classification'],'known_source_rights_hold');self.assertEqual(r['coveredNames'],[])
 def test_malformed(self):
  for bad in [evidence(names=['Other']),evidence(artistIds=['z']),evidence(checkedAt='2027-01-01'),evidence(publishedAt='2027-01-01'),evidence(source='http://example.org'),evidence(names=['Artist A','Artist A']),evidence(coverage='complete')]:self.assertEqual(one(event(artistEvidence=bad))['classification'],'invalid_structured_claim')
 def test_unknown_legacy(self):
  self.assertEqual(one(event(artists=[],artistIds=[]))['classification'],'credits_unknown');self.assertEqual(one(event())['classification'],'listed_without_structured_evidence');self.assertEqual(one(event(artistCreditEvidence='legacy unstructured'))['classification'],'legacy_text_claim')
 def test_legacy_note_does_not_close_missing_credit(self):
  e=event(artists=[],artistIds=[],artistCreditEvidence='legacy note only');r=report(e);self.assertEqual(r['events'][0]['classification'],'legacy_text_claim');self.assertTrue(r['events'][0]['creditsUnknown']);self.assertEqual(r['summary']['creditsUnknown'],1)
 def test_scope_and_immutable(self):
  e=event(artistEvidence=evidence());old=copy.deepcopy(e);r=report(e);self.assertEqual(old,e);self.assertEqual(r,report(e));self.assertEqual(r['summary']['totalEvents'],1);self.assertEqual(r['summary']['linkedStructuralClaims'],1)
 def test_profile_name_mismatch_not_guessed(self):
  r=one(event(artists=['A. Artist'],artistEvidence=evidence(names=['A. Artist'])));self.assertEqual(r['classification'],'profile_label_review');self.assertEqual(r['coveredNames'],[])
if __name__=='__main__':unittest.main()
