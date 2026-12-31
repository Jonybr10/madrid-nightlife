import copy,unittest
from worldwide_readiness import horizon,temporal,build_worldwide
DAY='2026-12-31';END='2027-03-31';S='https://ra.co/events/1';OTHER='https://example.com/events/2'
def event(**kw):
 e={'id':'e','country':'BE','city':'Brussels','date':'2027-01-01','status':'listed','source':S,'sourceGranularity':'event_detail'};e.update(kw);return e
def world(es=None,qr=None,cr=None):return {'events':[event()] if es is None else es,'coverageQueue':{'rows':[{'country':'BE','city':'Brussels','eventCount':1,'candidateVenueRows':3}] if qr is None else qr,'countryRows':[{'country':'BE','eventCount':1,'candidateVenueRows':3}] if cr is None else cr},'sources':[{'name':'RA','url':S}]}
def madrid(es=None):return {'events':[] if es is None else es,'sourceRegistry':[]}
def one(**kw):return build_worldwide(madrid(),world([event(**kw)]),DAY)['eventRows'][0]
class Tests(unittest.TestCase):
 def test_calendar_clamp(self):self.assertEqual(horizon('2026-11-30'),'2027-02-28');self.assertEqual(horizon('2027-11-30'),'2028-02-29');self.assertEqual(horizon(DAY),END)
 def test_invalid_date(self):self.assertRaises(ValueError,horizon,'2026-02-30')
 def test_boundary_inclusive(self):self.assertEqual(one(date=END)['timeState'],'future_within_horizon');self.assertEqual(one(date='2027-04-01')['timeState'],'future_beyond_horizon')
 def test_today(self):self.assertTrue(one(date=DAY)['announcedInHorizon']);self.assertEqual(one(date=DAY)['timeState'],'starts_today')
 def test_past(self):self.assertFalse(one(date='2026-12-30')['announcedInHorizon']);self.assertEqual(one(date='2026-12-30')['timeState'],'past_date')
 def test_cross_window(self):self.assertEqual(one(date='2026-12-30',endDate='2027-01-01')['timeState'],'overlapping_horizon_started')
 def test_invalid_range(self):self.assertEqual(one(date='2027-01-02',endDate='2027-01-01')['timeState'],'invalid_date_range_held')
 def test_cancelled(self):self.assertFalse(one(status='cancelled')['announcedInHorizon'])
 def test_postponed(self):self.assertFalse(one(status='aplazado')['announcedInHorizon'])
 def test_unknown_status(self):self.assertEqual(one(status='maybe')['listingStatus'],'unknown_status_held')
 def test_no_occurrence_inference(self):self.assertIsNone(one()['actualOccurrenceVerified']);self.assertIsNone(one()['actualAvailabilityVerified'])
 def test_madrid_separate(self):
  x=build_worldwide(madrid([event(id='m',country='ES',city='Alcorcon')]),world(),DAY);self.assertEqual(x['counts']['madridMarketEvents'],1);self.assertEqual([r for r in x['eventRows'] if r['eventId']=='m'][0]['city'],'Madrid');self.assertEqual(x['counts']['worldEvents'],1)
 def test_unknown_location_no_fuzzy(self):self.assertFalse(one(country=None)['worldLocationKnown']);self.assertIsNone(one(country='be')['city'])
 def test_exact_key_no_fuzzy(self):
  d=build_worldwide(madrid(),world([event(city='brussels')]),DAY);self.assertEqual(d['counts']['worldMarketsWithListingsButNoQueueRow'],1)
 def test_missing_market_not_absence(self):
  d=build_worldwide(madrid(),world([],qr=[{'country':'BE','city':'Brussels','eventCount':0}],cr=[{'country':'BE','eventCount':0}]),DAY);self.assertEqual(d['marketRows'][0]['state'],'no_stored_listings_not_no_events');self.assertIsNone(d['marketRows'][0]['verifiedCoverage'])
 def test_missing_country_queue(self):
  d=build_worldwide(madrid(),world(cr=[]),DAY);self.assertEqual(d['counts']['worldCountriesWithListingsButNoQueueRow'],1)
 def test_snapshot_discrepancy_kept(self):
  d=build_worldwide(madrid(),world(qr=[{'country':'BE','city':'Brussels','eventCount':3}]),DAY);self.assertEqual(d['counts']['worldMarketsQueueCountDiscrepancies'],1);self.assertEqual(d['marketRows'][0]['stats']['listedRecords'],1)
 def test_ra_no_access(self):self.assertFalse(one()['sourceEligibility']);self.assertIn('RA_WRITTEN_PERMISSION_REQUIRED',one()['sourceRightsReasons'])
 def test_other_no_rights(self):self.assertIn('SOURCE_RIGHTS_UNVERIFIED',one(source=OTHER)['sourceRightsReasons'])
 def test_missing_source(self):self.assertEqual(one(source='http://example.com/')['sourceEvidenceState'],'missing_or_invalid')
 def test_granularity_unknown(self):self.assertEqual(one(sourceGranularity=None)['sourceEvidenceState'],'source_url_granularity_unbound')
 def test_duplicate_event(self):self.assertRaises(ValueError,build_worldwide,madrid([event()]),world(),DAY)
 def test_duplicate_queue(self):self.assertRaises(ValueError,build_worldwide,madrid(),world(qr=[{'country':'BE','city':'Brussels'}]*2),DAY)
 def test_immutable(self):
  m,w=madrid(),world();before=copy.deepcopy((m,w));d=build_worldwide(m,w,DAY);self.assertEqual((m,w),before);self.assertEqual(d,build_worldwide(m,w,DAY));self.assertIsNone(d['globalCoverageVerified']);self.assertEqual(d['counts']['networkRequests'],0)
if __name__=='__main__':unittest.main(verbosity=2)
