#!/usr/bin/env python3
"""Synthetic fixture around same offline entry point; no external access."""
import copy,datetime as dt,importlib.util,json,pathlib,unittest
spec=importlib.util.spec_from_file_location("delta_guard",pathlib.Path(__file__).with_name("check-catalog-delta.py"))
guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard)
def enc(x):return json.dumps(x,ensure_ascii=False,sort_keys=True).encode()
now=dt.datetime.now(dt.timezone.utc).isoformat();date=(dt.datetime.now(dt.timezone.utc).date()+dt.timedelta(days=2)).isoformat(); end=(dt.datetime.now(dt.timezone.utc).date()+dt.timedelta(days=3)).isoformat()
url="https://ra.co/events/987654321"
before={"events":[{"id":"ra-987654321","country":"ES","city":"Madrid","venueId":"v1","artists":["Exact Artist"],"date":date,"source":url,"price":None,"hype":None,"impact":None}],"venues":[{"id":"v1","country":"ES","city":"Madrid","address":None,"lat":None,"lon":None}],"scope":"synthetic"}
after=copy.deepcopy(before);e=after["events"][0];e.update(artists=["Exact Artist","Other Artist"],price=0,currency="EUR",priceBasis="advertised free entry",ticket=url,time="23:00",endTime="06:00",endDate=end,timeZone="Europe/Madrid",historyStatus="announced",impactScheduleEvidence={"startDate":date,"startTime":"23:00","endTime":"06:00","source":url,"observedAt":now,"limitation":"not actual end"})
after["venues"][0].update(address="Synthetic address",addressEvidence={"source":url,"checkedAt":date},lat=0,lon=0,coordinates={"lat":0,"lon":0,"source":url,"precision":"synthetic fixture"})
def manifest(old,new):
    records=[]
    for col in ("events","venues"):
        for a,b in zip(old[col],new[col]):
            diff=guard.actual_delta(a,b)
            if diff:records.append({"collection":col,"id":a["id"],"fields":sorted(diff),"old":{k:{"present":k in a,"value":a.get(k)} for k in diff},"new":{k:b.get(k) for k in diff},"observedAt":now,"sources":[url],"note":"synthetic fixture only"})
    return {"baseSha256":guard.sha(enc(old)),"resultSha256":guard.sha(enc(new)),"records":records}
class Test(unittest.TestCase):
 def check(self,a=before,b=after):return guard.validate(enc(a),enc(b),manifest(a,b))
 def reject(self,fn):
    b=copy.deepcopy(after);fn(b)
    with self.assertRaises((ValueError,TypeError,KeyError)):self.check(before,b)
 def test_good_including_zero_price_and_coordinates(self):self.assertTrue(self.check()["ok"])
 def test_hash(self):
    m=manifest(before,after);m["resultSha256"]="0"*64
    with self.assertRaises(ValueError):guard.validate(enc(before),enc(after),m)
 def test_duplicate(self):self.reject(lambda b:b["events"].append(copy.deepcopy(b["events"][0])))
 def test_changed_id(self):self.reject(lambda b:b["events"][0].update(id="fake"))
 def test_removed_artist(self):self.reject(lambda b:b["events"][0].update(artists=["Other Artist"]))
 def test_duplicate_artist(self):self.reject(lambda b:b["events"][0].update(artists=["Exact Artist","exact artist"]))
 def test_bad_price_negative(self):self.reject(lambda b:b["events"][0].update(price=-1))
 def test_bad_price_bool(self):self.reject(lambda b:b["events"][0].update(price=True))
 def test_bad_price_string(self):self.reject(lambda b:b["events"][0].update(price="10"))
 def test_bad_ticket(self):self.reject(lambda b:b["events"][0].update(ticket="http://example.org"))
 def test_fabricated_hype(self):self.reject(lambda b:b["events"][0].update(hype=100))
 def test_fabricated_history(self):self.reject(lambda b:b["events"][0].update(historyStatus="held"))
 def test_bad_schedule(self):self.reject(lambda b:b["events"][0].update(endDate=date))
 def test_bad_coordinate(self):self.reject(lambda b:b["venues"][0].update(lat=91))
 def test_lost_source(self):self.reject(lambda b:b["events"][0].update(source="https://example.org/event"))
 def test_unapproved_top_level(self):self.reject(lambda b:b.update(scope="fabricated"))
if __name__=="__main__":unittest.main(verbosity=2)
