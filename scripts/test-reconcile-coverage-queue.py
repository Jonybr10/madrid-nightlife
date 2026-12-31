#!/usr/bin/env python3
import copy,json,pathlib,unittest
from reconcile_coverage_queue import reconcile,LOCATION_CONFLICTS

def fixture():
    m={'events':[{'id':'m','date':'2024-01-01'}]}; geo={'localities':[{'country':'GB','locality':'London','count':3}], 'countryCounts':{'GB':3}}
    v=[{'id':'v','country':'GB','city':'London','regionId':'GB-ENG'},{'id':'w','country':'CO','city':'Cota','regionId':'CO-CUN'}]
    e=[{'id':'e','country':'GB','city':'London','regionId':'GB-ENG','venueId':'v','date':'2027-01-01'},{'id':'f','country':'CO','city':'Cota','regionId':'CO-CUN','venueId':'w','date':'2026-03-01'}]
    w={'events':e,'venues':v,'coverageQueue':{'policy':'prior','rows':[{'country':'ES','city':'Madrid','eventCount':0,'operationalDataset':'agenda.json','researchStatus':'managed_in_madrid_dataset','lastResearchAt':None},{'country':'GB','city':'London','eventCount':9,'candidateVenueRows':3,'historicCount':4,'heldCount':1,'lastResearchAt':'2026-11-27','researchStatus':'partial_listings','sourceLinks':['fixture-old-source']},{'country':'GB','city':'York','eventCount':0,'candidateVenueRows':0,'lastResearchAt':None}], 'countryRows':[{'country':'GB','eventCount':3,'candidateVenueRows':3,'lastResearchAt':'2026-11-27','historicCount':1}]}};return m,w,geo
class Test(unittest.TestCase):
 def test_counts_new_market_and_country(self):
  m,w,g=fixture();q=reconcile(m,w,g); self.assertEqual([(r['city'],r['eventCount']) for r in q['rows']],[('Madrid',1),('London',1),('York',0),('Cota',1)]);self.assertEqual([(r['country'],r['eventCount']) for r in q['countryRows']],[('GB',1),('CO',1)]); self.assertEqual(q['storedListingCounters']['worldStoredRecords'],2);self.assertEqual(q['storedListingCounters']['worldMarketsWithoutStoredRecords'],1)
 def test_research_preserved(self):
  m,w,g=fixture();before=copy.deepcopy((m,w,g));q=reconcile(m,w,g);self.assertEqual(before,(m,w,g));forbidden={'eventCount'};self.assertEqual({k:v for k,v in q['rows'][1].items() if k not in forbidden},{k:v for k,v in w['coverageQueue']['rows'][1].items() if k not in forbidden});r=q['rows'][-1];self.assertIsNone(r['lastResearchAt']);self.assertIsNone(r['historicCount']); self.assertIsNone(r['heldCount']); self.assertEqual(r['researchStatus'],'inventory_only_unreviewed');self.assertEqual(r['sourceLinks'],[]);self.assertIsNone(q['storedListingCounters']['globalCoverageVerified']);self.assertFalse(q['storedListingCounters']['sourceContentReverified'])
 def test_date_independent_and_idempotent(self):
  m,w,g=fixture();q=reconcile(m,w,g);w['coverageQueue']=copy.deepcopy(q);w['events'][0]['date']='2030-01-01';w['events'][1]['status']='cancelled';m['events'][0]['date']='2040-01-01';self.assertEqual(q,reconcile(m,w,g))
 def test_duplicate_slot_rejected(self):
  m,w,g=fixture();w['coverageQueue']['rows'].append(copy.deepcopy(w['coverageQueue']['rows'][1]));self.assertRaises(ValueError,reconcile,m,w,g)
 def test_duplicate_event_rejected(self):
  m,w,g=fixture();w['events'].append(copy.deepcopy(w['events'][0]));self.assertRaises(ValueError,reconcile,m,w,g)
 def test_mismatching_venue_rejected(self):
  m,w,g=fixture();w['events'][0]['city']='Paris';self.assertRaises(ValueError,reconcile,m,w,g)
 def test_unmapped_raw_candidate_rejected(self):
  m,w,g=fixture();g['localities'].append({'country':'CO','locality':'Cota','count':1});self.assertRaises(ValueError,reconcile,m,w,g)
 def test_region_conflict_held_not_added(self):
  m,w,g=fixture();w['events'][1]['regionId']='CO-OTHER';q=reconcile(m,w,g);self.assertNotIn('Cota',[r['city'] for r in q['rows']]);self.assertEqual(q['storedListingCounters']['worldUnassignedLocalityRecords'],1);self.assertEqual(q['storedListingCounters']['worldCountryRecords'],2)
 def test_explicit_locality_conflict_not_assigned(self):
  m,w,g=fixture();(eid,c,s),note=next(iter(LOCATION_CONFLICTS.items()));w['events'].append({'id':eid,'country':c,'city':s,'regionId':'BE-VLI','venueId':'conflict','sourceEvidenceNote':note});w['venues'].append({'id':'conflict','country':c,'city':s,'regionId':'BE-VLI'});q=reconcile(m,w,g);self.assertNotIn(s,[r['city'] for r in q['rows']]);self.assertEqual(q['storedListingCounters']['worldUnassignedLocalityRecords'],1);self.assertEqual(q['storedListingCounters']['worldCountryRecords'],3)
 def test_conflict_evidence_disappears_fails_closed(self):
  m,w,g=fixture();(eid,c,s),note=next(iter(LOCATION_CONFLICTS.items()));w['events'].append({'id':eid,'country':c,'city':s,'regionId':'BE-VLI','venueId':'conflict'});w['venues'].append({'id':'conflict','country':c,'city':s,'regionId':'BE-VLI'});self.assertRaises(ValueError,reconcile,m,w,g)
 def test_current_source_exact_counts(self):
  root=pathlib.Path(__file__).resolve().parents[1];m=json.loads((root/'agenda.json').read_bytes());w=json.loads((root/'catalog/world-events.json').read_bytes());g=json.loads((root/'catalog/dice/geography.json').read_bytes());q=reconcile(m,w,g);self.assertEqual(q,w['coverageQueue']);stats=q['storedListingCounters'];self.assertEqual(stats['worldAssignedMarketRecords']+stats['worldUnassignedLocalityRecords'],len(w['events']));self.assertEqual(stats['worldCountryRecords'],len(w['events']));self.assertEqual(stats['madridManagedMarketRecords'],len(m['events']))
if __name__=='__main__':unittest.main(verbosity=2)
