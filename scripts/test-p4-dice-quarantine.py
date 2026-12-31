#!/usr/bin/env python3
"""Offline unit/integration checks for raw-preserving DICE stage derivation."""
import collections, hashlib, json, pathlib, shutil, subprocess, sys, tempfile, unittest
from quarantine_dice_venues import derive, explicit
ROOT=pathlib.Path(__file__).resolve().parents[1]
ART=pathlib.Path(sys.argv.pop(1)).resolve() if len(sys.argv)>1 and not sys.argv[1].startswith('-') else ROOT/'_site'
RAW=ROOT/'catalog/dice/venues.json'
NAMES={'London Test Venue','LOS ANGELES TBD (90025)','LOS ANGELES TBD (90404)','TBD NYC','Test Venue Brazil','Test Venue Calgary','Test','Test Venue Paramus','Venue TBD, Lawrence'}
load=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
class QuarantineTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.stage=pathlib.Path(self.tmp.name)/'stage';shutil.copytree(ART,self.stage);self.rawsha=sha(RAW);self.derived,self.meta=derive(ROOT,self.stage)
 def tearDown(self):self.tmp.cleanup()
 def test_exact_nine_and_source_preserved(self):
  r=load(RAW);p=self.derived['catalog/dice/venues.json'];all_ids={tuple(x[:3]):x for x in r['rows']};keep_ids={tuple(x[:3]):x for x in p['rows']};removed=[all_ids[k] for k in all_ids.keys()-keep_ids.keys()];self.assertEqual({x[3] for x in removed},NAMES);self.assertEqual(len(removed),9);self.assertTrue(all(all_ids[k]==v for k,v in keep_ids.items()));self.assertEqual(sha(RAW),self.rawsha);self.assertEqual(self.meta['rawCaptureSHA256'],self.rawsha);self.assertEqual((self.meta['rawRowCount'],self.meta['publishedCandidateRowCount'],self.meta['excludedRowCount']),(6345,6336,9));self.assertFalse(self.meta['excludedRowsPublished']);self.assertFalse(any(n in json.dumps(self.meta) for n in NAMES));self.assertTrue({'Demo Room','Random Sample'}<={x[3] for x in p['rows']})
 def test_manifest_geography_queue_counts(self):
  p=self.derived['catalog/dice/venues.json'];m=self.derived['catalog/dice/manifest.json']['venues'];g=self.derived['catalog/dice/geography.json'];q=self.derived['catalog/world-events.json']['coverageQueue'];c=collections.Counter(r[7] for r in p['rows'] if r[7]);l=collections.Counter((r[7],r[8]) for r in p['rows'] if r[7] and r[8]);self.assertEqual(dict(c),g['countryCounts']);self.assertEqual(dict(l),{(x['country'],x['locality']):x['count'] for x in g['localities']});self.assertEqual((m['rows'],m['countryCandidates'],m['localityCandidates'],m['countries'],m['distinctLocalityStrings']),(6336,5939,5242,40,997));self.assertEqual(m['reviewStatusCounts'],dict(collections.Counter(r[6] for r in p['rows'])));self.assertEqual(sum(r['candidateVenueRows'] for r in q['countryRows']),5939);self.assertEqual(sum(r['candidateVenueRows'] for r in q['rows']),5242);self.assertEqual(sum(r['unresolvedLocalityRows'] for r in q['countryRows']),697)
  for r in q['rows']:self.assertEqual(r.get('candidateVenueRows',0),sum(l[(r['country'],x)] for x in r.get('sourceLocalities',[r['city']])))
  for r in q['countryRows']:self.assertEqual(r.get('candidateVenueRows',0),c[r['country']])
  gb=next(r for r in q['rows'] if r['city']=='Inglaterra' and r['country']=='GB');self.assertEqual((gb['candidateVenueRows'],gb['quarantinedOcrVenueRows'],gb['locationStatus']),(0,1,'quarantined_ocr_placeholder_only'));self.assertEqual(gb['eventCount'],0)
 def test_world_records_other_fields_and_crosswalk_unchanged(self):
  w=load(self.stage/'catalog/world-events.json');p=self.derived['catalog/world-events.json'];self.assertEqual({k:v for k,v in w.items() if k!='coverageQueue'},{k:v for k,v in p.items() if k!='coverageQueue'});self.assertEqual(len(p['events']),len(w['events']));self.assertEqual(len(p['venues']),len(w['venues']));rawlinks=load(ROOT/'catalog/dice/candidate-links.json');self.assertEqual(load(self.stage/'catalog/dice/candidate-links.json'),rawlinks);self.assertEqual(len(rawlinks['venues']),10)
 def test_cli_idempotence_and_check(self):
  cmd=[sys.executable,'-B',str(ROOT/'scripts/quarantine_dice_venues.py'),'--source-root',str(ROOT),'--stage-root',str(self.stage)];subprocess.run(cmd,check=True,capture_output=True);first={k:sha(self.stage/k) for k in self.derived};subprocess.run(cmd,check=True,capture_output=True);subprocess.run(cmd+['--check'],check=True,capture_output=True);self.assertEqual(first,{k:sha(self.stage/k) for k in self.derived});self.assertEqual(sha(RAW),self.rawsha);self.assertEqual(load(self.stage/'catalog/dice/venues.json')['publicationQuarantine']['excludedRowCount'],9)
 def test_exact_explicit_patterns_and_ambiguous_names(self):
  self.assertTrue(all(explicit(n) for n in [*NAMES,'TEST','Test Venue','test  venue Barcelona','London test venue','TBD','Venue TBD, Lawrence']));self.assertFalse(any(explicit(n) for n in ['The Test Press','Demo Room','Random Sample','AV Dummy','Lawrence','Testament Club','TBD Productions','The Test Venue Collective']))
 def test_source_stage_confusion_refused(self):
  with self.assertRaisesRegex(ValueError,'stage cannot be source root'):derive(ROOT,ROOT)
 def test_crosswalk_reference_to_quarantined_locator_fails_closed(self):
  s=pathlib.Path(self.tmp.name)/'source';(s/'catalog/dice').mkdir(parents=True)
  for rel in ['catalog/dice/venues.json','catalog/dice/manifest.json','catalog/dice/geography.json','catalog/dice/candidate-links.json','catalog/world-events.json']:shutil.copyfile(ROOT/rel,s/rel)
  p=s/'catalog/dice/candidate-links.json';g=load(p);r=next(x for x in load(s/'catalog/dice/venues.json')['rows'] if x[3]=='Test');g['venues'].append({'locator':r[:3]});p.write_text(json.dumps(g))
  with self.assertRaisesRegex(ValueError,'crosswalk references quarantined'):derive(s,self.stage)
if __name__=='__main__':unittest.main(verbosity=2)
