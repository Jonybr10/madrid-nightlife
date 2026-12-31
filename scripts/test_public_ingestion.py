#!/usr/bin/env python3
import copy, json, pathlib, tempfile, unittest, sqlite3, concurrent.futures
from public_ingestion import prepare, preview, execute, digest, sha
# Synthetic offline fixture only; no event or endpoint is represented as real.
import datetime as dt
v={"id":"test-amsterdam-venue","name":"Synthetic venue","city":"Amsterdam","country":"NL"}
events=[];CLAIMS=[]
for i in range(8):
    source=f"https://ra.co/events/{900000000+i}"
    eid=f"ra-{900000000+i}"
    e={"id":eid,"source":source,"venueId":v["id"],"country":"NL","city":"Amsterdam","date":"2026-12-31","title":f"Synthetic event {i}","artists":[],"artistsCoverage":"not_listed","promoter":None,"status":"listed","hype":50}
    f={"schedule":{"startTime":"22:00","endDate":"2027-01-01","endTime":"05:00","timeZone":"Europe/Amsterdam"},"artists":[f"Synthetic artist {i}"],"price":{"min":20,"currency":"EUR","basis":"synthetic fixture only"},"ticket":True}
    if i==1:
        e["artists"]=["Artista Prueba"];e["artistsCoverage"]="partial_listing_extract"
        f["artists"]=["Artista Prueba","Synthetic extra artist"]
    events.append(e)
    CLAIMS.append({"eventId":eid,"source":source,"venueId":v["id"],"venueName":v["name"],"country":"NL","city":"Amsterdam","startDate":"2026-12-31","observedAt":dt.datetime.now(dt.timezone.utc).isoformat(),"publicVenue":True,"fields":f,"note":"Synthetic fixture: no external request","acquisition":"manual_public_listing_extract"})
RAW=json.dumps({"events":events,"venues":[v]},ensure_ascii=False,separators=(",",":")).encode()
MANIFEST=prepare(RAW,CLAIMS,"AAA/test/synthetic-fixture")
class IngestionTests(unittest.TestCase):
    def altered(self,fn):
        c=copy.deepcopy(CLAIMS);fn(c);return c
    def reject_claim(self,fn):
        with self.assertRaises((ValueError,TypeError)):prepare(RAW,self.altered(fn),"AAA/test/reject")
    def test_bad_url(self):self.reject_claim(lambda c:c[0].update(source="https://ra.co.evil.example/events/900000000"))
    def test_wrong_event_source(self):self.reject_claim(lambda c:c[0].update(source="https://ra.co/events/900000001"))
    def test_unknown_venue(self):self.reject_claim(lambda c:c[0].update(venueId="private"))
    def test_private_venue(self):self.reject_claim(lambda c:c[0].update(publicVenue=False))
    def test_date_mismatch(self):self.reject_claim(lambda c:c[0].update(startDate="2026-12-30"))
    def test_forbidden_field(self):self.reject_claim(lambda c:c[0]["fields"].update(hype=100))
    def test_wrong_timezone(self):self.reject_claim(lambda c:c[0]["fields"]["schedule"].update(timeZone="UTC"))
    def test_wrong_interval(self):self.reject_claim(lambda c:c[0]["fields"]["schedule"].update(endDate="2026-12-30"))
    def test_unknown_price_currency(self):self.reject_claim(lambda c:c[1]["fields"]["price"].update(currency="USD"))
    def test_duplicate_incoming(self):self.reject_claim(lambda c:c.append(copy.deepcopy(c[0])))
    def test_duplicate_credit(self):self.reject_claim(lambda c:c[1]["fields"]["artists"].append("artista prueba"))
    def test_existing_credit_deleted(self):self.reject_claim(lambda c:c[1]["fields"].update(artists=["New Name"]))
    def test_bad_hash(self):
        m=copy.deepcopy(MANIFEST);m["records"][0]["claimSha256"]="0"*64
        with self.assertRaises(ValueError):preview(RAW,m)
    def test_manifest_injects_field(self):
        m=copy.deepcopy(MANIFEST);p=m["records"][0];p["old"]["hype"]={"present":True,"value":50};p["new"]["hype"]=100
        with self.assertRaises(ValueError):preview(RAW,m)
    def test_stale_precondition(self):
        d=json.loads(RAW); next(e for e in d["events"] if e["id"]==CLAIMS[0]["eventId"])["time"]="10:00"
        with self.assertRaises(ValueError):preview(json.dumps(d).encode(),MANIFEST)
    def test_preview_repeat_and_no_duplicate(self):
        out,p,a=preview(RAW,MANIFEST);self.assertEqual((p,a),(8,0));out2,p,a=preview(out,MANIFEST);self.assertEqual((p,a),(0,8));self.assertEqual(out,out2)
        self.assertEqual(len(json.loads(out)["events"]),len(json.loads(RAW)["events"]))
    def test_restart_recovery(self):
        with tempfile.TemporaryDirectory() as t:
            p=pathlib.Path(t)/"cat.json";l=pathlib.Path(t)/"ledger.sqlite";p.write_bytes(RAW)
            first=execute(p,l,MANIFEST,fixture_only=True);self.assertEqual(first["applied"],8)
            second=execute(p,l,MANIFEST,fixture_only=True);self.assertEqual(second["state"],"already_applied")
            self.assertEqual(first["sha256"],second["sha256"])
    def test_crash_after_replace(self):
        with tempfile.TemporaryDirectory() as t:
            p=pathlib.Path(t)/"cat.json";l=pathlib.Path(t)/"ledger.sqlite";p.write_bytes(RAW)
            def crash():raise RuntimeError("simulated termination after replace")
            with self.assertRaises(RuntimeError):execute(p,l,MANIFEST,after_replace=crash,fixture_only=True)
            result=execute(p,l,MANIFEST,fixture_only=True);self.assertEqual(result["state"],"recovered_or_preapplied");self.assertEqual(result["already"],8)
            self.assertEqual(execute(p,l,MANIFEST,fixture_only=True)["applied"],0)
    def test_concurrent_apply(self):
        with tempfile.TemporaryDirectory() as t:
            p=pathlib.Path(t)/"cat.json";l=pathlib.Path(t)/"ledger.sqlite";p.write_bytes(RAW)
            with concurrent.futures.ThreadPoolExecutor(2) as pool:
                results=[f.result() for f in [pool.submit(execute,p,l,MANIFEST,fixture_only=True),pool.submit(execute,p,l,MANIFEST,fixture_only=True)]]
            self.assertEqual(sum(r["applied"] for r in results),8)
            with sqlite3.connect(l) as con:self.assertEqual(con.execute("select count(*) from applied").fetchone()[0],1)
    def test_collision_batch(self):
        with tempfile.TemporaryDirectory() as t:
            p=pathlib.Path(t)/"cat.json";l=pathlib.Path(t)/"ledger.sqlite";p.write_bytes(RAW);execute(p,l,MANIFEST,fixture_only=True)
            m=copy.deepcopy(MANIFEST);m["baseSha256"]="a"*64
            with self.assertRaises(ValueError):execute(p,l,m,fixture_only=True)
if __name__=="__main__":unittest.main(verbosity=2)
