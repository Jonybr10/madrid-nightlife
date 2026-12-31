import copy, unittest
from promoter_research_queue import build_promoter_queue
DAY='2026-12-31'; URL='https://example.org/events/1'
def event(**kwargs):return dict({'id':'x-1','date':'2027-01-01','title':'Example','source':URL,'promoter':'Exact Name'},**kwargs)
def dataset(e, profiles=None):return {'events':[e],'promoters':profiles or []}
def evidence(**values):return dict({'eventId':'x-1','promoterName':'Exact Name','role':'promoter','source':URL,'sourceKind':'explicit_event_listing','checkedAt':DAY,'publisher':'Example','note':'Explicit promoter field'},**values)
class PromoterTests(unittest.TestCase):
 def build(self,e,p=None):return build_promoter_queue([dataset(e,p)],DAY)
 def test_no_role_inference(self):
  x=self.build(event(promoter=None,organizer='Venue',host='Host',title='Label X'))
  self.assertEqual(x['unknownRoleEvents'],1);self.assertEqual(x['namedRoleClaims'],0);self.assertEqual(x['evidenceReadyRoleClaims'],0)
 def test_legacy_named_not_proof(self):
  x=self.build(event(promoterEvidence={'source':URL,'checkedAt':DAY,'note':'Named listing'}))
  self.assertEqual(x['legacyEventEvidence'],1);self.assertEqual(x['evidenceReadyRoleClaims'],0)
 def test_explicit_exact_bound(self):
  x=self.build(event(promoterRoleEvidence=[evidence()]))
  self.assertEqual(x['evidenceReadyRoleClaims'],1);self.assertIsNone(x['globalCoverage']);self.assertIsNone(x['verifiedPromoterRoles'])
 def test_wrong_role_subject_future(self):
  for bad in [evidence(eventId='other'),evidence(promoterName='Other'),evidence(role='organizer'),evidence(checkedAt='2027-01-01'),evidence(source='https://local'),evidence(source='https://evil.example.org/events/1'),evidence(sourceKind='inferred')]:
   x=self.build(event(promoterRoleEvidence=[bad]));self.assertEqual(x['evidenceReadyRoleClaims'],0)
 def test_same_exact_role_duplicate(self):
  x=self.build(event(promoterRoleEvidence=[evidence(),evidence()]));self.assertEqual(x['evidenceReadyRoleClaims'],0)
 def test_exact_name_no_merging(self):
  x=self.build(event(promoters=['Exact Name','exact name'],promoterRoleEvidence=[evidence()]))
  self.assertEqual(x['namedRoleClaims'],2);self.assertEqual(x['evidenceReadyRoleClaims'],1);self.assertEqual(x['unmatchedRoleProfiles'],2)
 def test_primary_array_mismatch(self):
  x=self.build(event(promoters=['Other'],promoterRoleEvidence=[evidence()]));self.assertEqual(x['primaryListDisagreements'],1);self.assertEqual(x['evidenceReadyRoleClaims'],0)
 def test_profile_not_role(self):
  x=self.build(event(),[{'name':'Exact Name','source':URL,'reviewedAt':DAY}]);self.assertEqual(x['matchedRoleProfiles'],1);self.assertEqual(x['evidenceReadyRoleClaims'],0)
 def test_duplicate_event_fail(self):
  with self.assertRaises(ValueError):build_promoter_queue([dataset(event()),dataset(event())],DAY)
 def test_immutable_deterministic(self):
  d=dataset(event(promoterRoleEvidence=[evidence()]));old=copy.deepcopy(d);x=build_promoter_queue([d],DAY);self.assertEqual(d,old);self.assertEqual(x,build_promoter_queue([d],DAY))
if __name__=='__main__':unittest.main(verbosity=2)
