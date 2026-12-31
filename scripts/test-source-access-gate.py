import unittest,datetime,pathlib,tempfile,json,copy
from source_access_gate import evaluate, require_ingestion_authorized
from public_ingestion import execute
NOW=datetime.datetime(2026,12,31,1,7,tzinfo=datetime.timezone.utc)
RA='https://ra.co/events/2518326'; ROBOTS=b'User-agent: *\nAllow: /\n'
class GateTests(unittest.TestCase):
 def e(self,url=RA,**kw):return evaluate(url,now=NOW,**kw)
 def test_no_permission_default(self):self.assertFalse(self.e()['eligible'])
 def test_ra_terms_explicit(self):self.assertIn('RA_WRITTEN_PERMISSION_REQUIRED',self.e()['reasons'])
 def test_ra_subdomain(self):self.assertIn('RA_WRITTEN_PERMISSION_REQUIRED',self.e('https://de.ra.co/events/2518326')['reasons'])
 def test_unknown_provider_not_inferred(self):self.assertIn('SOURCE_RIGHTS_UNVERIFIED',self.e('https://example.org/event/1')['reasons'])
 def test_robots_allow_not_permission(self):
  x=self.e(robots=ROBOTS,robots_url='https://ra.co/robots.txt',robots_checked_at=NOW.isoformat());self.assertEqual(x['robots']['state'],'no_applicable_deny');self.assertFalse(x['eligible'])
 def test_stale_robots(self):self.assertEqual(self.e(robots=ROBOTS,robots_url='https://ra.co/robots.txt',robots_checked_at='2026-12-29T01:00:00+00:00')['robots']['state'],'unverified')
 def test_wrong_robots_origin(self):self.assertEqual(self.e(robots=ROBOTS,robots_url='https://other.example/robots.txt',robots_checked_at=NOW.isoformat())['robots']['state'],'unverified')
 def test_robots_deny(self):self.assertEqual(self.e(robots=b'User-agent: *\nDisallow: /events\n',robots_url='https://ra.co/robots.txt',robots_checked_at=NOW.isoformat())['robots']['state'],'denied')
 def test_unsafe_targets(self):
  for x in ('http://ra.co/events/1','https://ra.co@evil.org/events/1','https://ra.co.evil.org/events/1','https://ra.co/events/../1','https://ra.co/events/%2f1','https://ra.co:444/events/1'):
   self.assertFalse(self.e(x)['eligible'])
 def test_no_forged_rights_permission(self):
  with self.assertRaises(ValueError):require_ingestion_authorized([{'source':RA,'permission':True}])
 def test_no_real_write_even_fake_fixture(self):
  with tempfile.TemporaryDirectory() as t:
   cat=pathlib.Path(t)/'cat.json';cat.write_text('{}');db=pathlib.Path(t)/'ledger.sqlite';m={'records':[{'claim':{'source':RA,'eventId':'ra-2518326'}}]}
   for mode in (False,True):
    with self.assertRaises(ValueError):execute(cat,db,m,fixture_only=mode)
   self.assertFalse(db.exists());self.assertEqual(cat.read_text(),'{}')
if __name__=='__main__':unittest.main(verbosity=2)
