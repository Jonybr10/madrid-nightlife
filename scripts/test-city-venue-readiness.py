import copy, unittest
from city_venue_readiness import build_readiness, venue_state, audit_dice
DAY='2026-12-31'; URL='https://example.org/venue'
def venue(**kw):return dict({'id':'v','name':'Example','country':'ES','city':'Barcelona','regionId':'ES-B','address':'Street 1','lat':41.1,'lon':2.1,'source':URL},**kw)
def event(**kw):return dict({'id':'e','venueId':'v','country':'ES','city':'Barcelona','regionId':'ES-B'},**kw)
def world(e=None,v=None):return {'events':[e or event()],'venues':[v or venue()],'territory':{'subdivisions':[{'id':'ES-B','country':'ES','cities':['Barcelona']}]}}
def madrid():return {'events':[{'id':'m-e','venue':'m-v'}],'venues':[{'id':'m-v','name':'Market venue','address':None}]}
class Tests(unittest.TestCase):
 def test_no_coordinate_inference(self):self.assertEqual(venue_state(venue(lat=None,lon=None),DAY)['coordinates'],'unknown')
 def test_numeric_is_not_source_bound(self):self.assertEqual(venue_state(venue(),DAY)['coordinates'],'numeric_unbound')
 def test_nested_exact_source_bound(self):
  x=venue_state(venue(coordinates={'lat':41.1,'lon':2.1,'source':URL,'checkedAt':DAY}),DAY);self.assertEqual(x['coordinates'],'source_bound_numeric_pair_recorded');self.assertFalse(x['entranceVerified'])
 def test_pair_conflict(self):self.assertEqual(venue_state(venue(coordinates={'lat':41.2,'lon':2.1,'source':URL,'checkedAt':DAY}),DAY)['coordinates'],'conflicting_pair')
 def test_invalid_coordinate(self):
  for v in [venue(lat=True),venue(lat=91),venue(lon=None),venue(lat=0,lon=0)]:self.assertEqual(venue_state(v,DAY)['coordinates'],'invalid_pair')
 def test_receipt_not_revalidation(self):
  v=venue(coordinateEvidence={'source':URL,'sourceAuthority':'Authority','matchedAddress':'Street 1','checkedAt':DAY,'rawSHA256':'a'*64});self.assertEqual(venue_state(v,DAY)['coordinates'],'source_record_receipt_unbound_pair')
 def test_address_explicit_vs_note(self):
  a=venue(addressEvidence={'source':URL,'checkedAt':DAY,'observedAddress':'Street 1'});self.assertEqual(venue_state(a,DAY)['address'],'source_bound_text_recorded')
  b=venue(addressEvidence={'source':URL,'checkedAt':DAY,'note':'Claim'});self.assertEqual(venue_state(b,DAY)['address'],'source_note_recorded_unbound')
  c=venue(addressConflict={'note':'conflict'});self.assertEqual(venue_state(c,DAY)['address'],'conflict')
 def test_address_conflict_not_exact(self):self.assertEqual(venue_state(venue(addressEvidence={'source':URL,'checkedAt':DAY,'observedAddress':'Other'}),DAY)['address'],'conflict')
 def test_venue_city_identity_conflict(self):
  x=build_readiness(madrid(),world(event(city='Other')),DAY);self.assertEqual(x['counts']['world_event_location_conflicts'],1);self.assertEqual(x['counts']['exact_world_market_location_links'],0)
 def test_region_unknown_not_filled(self):
  x=build_readiness(madrid(),world(event(regionId=None),venue(regionId=None)),DAY);self.assertEqual(x['counts']['world_event_region_unknown'],1);self.assertIsNone(x['eventRows'][1]['regionId'])
 def test_duplicate_identity_rejected(self):
  w=world();w['events'].append(copy.deepcopy(w['events'][0]));self.assertRaises(ValueError,build_readiness,madrid(),w,DAY)
 def test_madrid_market_no_municipality(self):
  x=build_readiness(madrid(),world(),DAY);self.assertEqual(x['cityRows'][0]['scope'],'madrid_market');self.assertIsNone(x['cityRows'][0]['municipalityVerified']);self.assertEqual(x['counts']['exact_world_market_location_links'],1)
 def test_ocr_never_canonical(self):
  x=build_readiness(madrid(),world(event(sourceType='user_supplied_pdf_screenshot_ocr')),DAY);self.assertEqual(x['counts']['ocr_marked_canonical_events'],1);self.assertEqual(x['counts']['exact_world_market_location_links'],0)
 def dice(self):
  m={'status':'ocr_staging_not_canonical','venues':{'rows':1,'reviewStatusCounts':{'ocr_candidate':1},'countryCandidates':1,'localityCandidates':1,'countries':1,'distinctLocalityStrings':1},'review':{'rows':0,'excludedFromCandidateCounts':True},'crosswalk':{'automaticMerges':0,'artistCandidateLinks':0,'venueCandidateLinks':0}}
  v={'recordStatus':'staging_ocr_unverified','fields':['page','column','row','countryCandidate','localityCandidate','reviewStatus'],'rows':[[1,1,1,'ES','Madrid','ocr_candidate']]};g={'status':'candidate_only_not_verified','countryCounts':{'ES':1},'localities':[{'country':'ES','locality':'Madrid','count':1}]};r={'rows':[]};l={'status':'needs_identity_review','artists':[],'venues':[]};return m,v,g,r,l
 def test_dice_quarantine_independent(self):
  d=self.dice();x=build_readiness(madrid(),world(),DAY,d);self.assertEqual(x['diceQuarantine']['checksPassed'],16);self.assertEqual(x['diceQuarantine']['canonicalContribution'],0);self.assertEqual(x['counts']['venues'],2)
 def derived(self):
  d=self.dice();digest='a'*64;meta={'policy':'explicit_ocr_test_or_tbd_venue_label_v1','rawRowCount':2,'publishedCandidateRowCount':1,'excludedRowCount':1,'rawCaptureSHA256':digest,'excludedRowsPublished':False,'scopeCounts':[{'country':'ES','locality':'Madrid','count':1}]};d[0]['venues']['publicationQuarantine']=copy.deepcopy(meta);d[1]['publicationQuarantine']=meta;d[2]['publicationQuarantine']={'policy':meta['policy'],'rawCaptureSHA256':digest,'excludedRowCount':1,'rawCountryCandidateRows':2,'publishedCountryCandidateRows':1,'rawLocalityCandidateRows':2,'publishedLocalityCandidateRows':1};return d,{'rawCaptureSHA256':digest,'exactDerivedArtifact':True}
 def test_derived_count_no_double_exclusion(self):
  d,p=self.derived();q=audit_dice(*d,derived_proof=p);self.assertEqual(q['state'],'quarantine_metadata_consistent');self.assertEqual((q['rawVenueCandidateRows'],q['publishedVenueCandidateRows'],q['excludedVenueCandidateRows']),(2,1,1));self.assertTrue(q['rawCaptureAndExactDerivedArtifactVerified'])
 def test_derived_no_raw_proof_held(self):
  d,p=self.derived();self.assertEqual(audit_dice(*d)['state'],'quarantine_metadata_discrepancy')
 def test_derived_bad_digest_held(self):
  d,p=self.derived();p['rawCaptureSHA256']='b'*64;self.assertEqual(audit_dice(*d,derived_proof=p)['state'],'quarantine_metadata_discrepancy')
 def test_derived_bad_count_held(self):
  d,p=self.derived();d[2]['publicationQuarantine']['rawCountryCandidateRows']=3;self.assertEqual(audit_dice(*d,derived_proof=p)['state'],'quarantine_metadata_discrepancy')
 def test_derived_bad_scope_held(self):
  d,p=self.derived();d[1]['publicationQuarantine']['scopeCounts'][0]['count']=2;d[0]['venues']['publicationQuarantine']=copy.deepcopy(d[1]['publicationQuarantine']);self.assertEqual(audit_dice(*d,derived_proof=p)['state'],'quarantine_metadata_discrepancy')
 def test_dice_wrong_status_rejected(self):
  d=self.dice();d[0]['status']='canonical';self.assertRaises(ValueError,audit_dice,*d)
 def test_dice_mismatched_metadata_held(self):
  d=self.dice();d[0]['venues']['rows']=2;x=audit_dice(*d);self.assertEqual(x['state'],'quarantine_metadata_discrepancy');self.assertEqual(x['canonicalContribution'],0)
 def test_dice_link_not_auto_merge(self):
  d=self.dice();d[4]['venues'].append({'aaaId':'v','locator':[1,1,1]});x=audit_dice(*d);self.assertEqual(x['state'],'quarantine_metadata_discrepancy');self.assertEqual(x['automaticMerges'],0)
 def test_immutability(self):
  m,w=madrid(),world();old=copy.deepcopy((m,w));x=build_readiness(m,w,DAY);self.assertEqual((m,w),old);self.assertEqual(x,build_readiness(m,w,DAY))
if __name__=='__main__':unittest.main(verbosity=2)
