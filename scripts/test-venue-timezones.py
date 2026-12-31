#!/usr/bin/env python3
import copy,json,pathlib,tempfile,unittest
from venue_timezones import evidence_for,validate_venue,validate_catalogs,POLICY,MAPPING_SHA256,LIMITATION

def venue():
    v={'id':'fixture-club','country':'GB','city':'London','address':'1 Example Street, London','addressEvidence':{'source':'https://venue.example/contact','checkedAt':'2026-12-30','basis':'Dirección oficial del recinto'}}
    ev=evidence_for(v,'world');assert ev
    v.update(venueTimeZone=ev['zone'],venueTimeZoneEvidence=dict(ev,status='derived_location_only',venueId=v['id'],address=v['address'],policy=POLICY,mappingSHA256=MAPPING_SHA256,derivedAt='2026-12-31',tzdataVersion='fixture',limitation=LIMITATION));return v

class Test(unittest.TestCase):
    def test_exact(self):self.assertTrue(validate_venue(venue(),'world'))
    def test_mismatch_pair(self):
        v=venue();v['city']='Paris';self.assertIsNone(evidence_for(v,'world'));self.assertRaises(AssertionError,validate_venue,v,'world')
    def test_untrusted_or_missing_address(self):
        for source in ('https://ra.co/events/1','https://shotgun.live/event/example','javascript:alert(1)'):
            v=venue();v['addressEvidence']['source']=source;self.assertIsNone(evidence_for(v,'world'));self.assertRaises(AssertionError,validate_venue,v,'world')
        v=venue();v['address']=None;self.assertRaises(AssertionError,validate_venue,v,'world')
    def test_nonplatform_without_explicit_source_class(self):
        v=venue();del v['addressEvidence']['basis'];self.assertIsNone(evidence_for(v,'world'));self.assertRaises(AssertionError,validate_venue,v,'world')
    def test_changed_evidence(self):
        v=venue();v['addressEvidence']['checkedAt']='2026-12-31';self.assertRaises(AssertionError,validate_venue,v,'world')
    def test_missing_provenance(self):
        v=venue();del v['venueTimeZoneEvidence'];self.assertRaises(AssertionError,validate_venue,v,'world')
    def test_wrong_zone(self):
        v=venue();v['venueTimeZone']='America/New_York';self.assertRaises(AssertionError,validate_venue,v,'world')
    def test_country_only_fails(self):
        v=venue();v['city']=None;self.assertIsNone(evidence_for(v,'world'))
    def test_suburban_mismatch(self):
        v=venue();v.update(country='ES',city='Barcelona',address='08930 Sant Adrià, Barcelona, España');self.assertIsNone(evidence_for(v,'world'))
    def test_existing_event_timezone_conflict(self):
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);(root/'catalog').mkdir();(root/'agenda.json').write_text('{"venues":[],"events":[]}');v=venue();e={'id':'fixture-event','venueId':v['id'],'timeZone':'Europe/Paris'};(root/'catalog/world-events.json').write_text(json.dumps({'venues':[v],'events':[e]}));self.assertRaises(AssertionError,validate_catalogs,root)
if __name__=='__main__':unittest.main()
