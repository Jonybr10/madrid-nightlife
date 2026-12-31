import datetime as dt, json, os, pathlib, sqlite3, subprocess, tempfile, unittest
import ops_readiness as o
UTC=dt.timezone.utc

class OpsReadinessTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.temp.name).resolve();os.chmod(self.root,0o700);self.reports=self.root/"reports";self.reports.mkdir(mode=0o700)
 def tearDown(self):self.temp.cleanup()
 def d(self,s):return dt.datetime.fromisoformat(s)
 def test_expected_slots_dst_fall_distinct_offsets(self):
  slots=o.expected_slots(self.d("2026-10-25T01:00:00+02:00"),self.d("2026-10-25T04:20:00+01:00"))
  repeat=[x.isoformat() for x in slots if x.hour==2]
  self.assertEqual(repeat,["2026-10-25T02:00:00+02:00","2026-10-25T02:00:00+01:00"])
 def test_expected_slots_dst_spring_no_nonexistent_hour(self):
  slots=o.expected_slots(self.d("2026-03-29T01:00:00+01:00"),self.d("2026-03-29T04:20:00+02:00"))
  self.assertFalse(any(x.hour==2 for x in slots))
 def test_grace_does_not_count_future_slot(self):
  slots=o.expected_slots(self.d("2026-12-30T12:00:00+01:00"),self.d("2026-12-30T13:03:00+01:00"))
  self.assertEqual(len(slots),1)
 def test_window_rejects_unbounded_or_noncanonical(self):
  for start,end in [("2026-12-01T00:00:00+01:00","2026-12-31T12:00:00+01:00"),("2026-12-30T01:05:00+01:00","2026-12-30T04:00:00+01:00")]:
   with self.subTest(start=start),self.assertRaises(o.InvalidEvidence):o.expected_slots(self.d(start),self.d(end))
 def test_readonly_ledger_never_exports_tokens(self):
  p=self.root/"exec.sqlite"; c=sqlite3.connect(p); c.execute("create table executions(module text,slot text,token text,state text,start real,deadline real,finish real,primary key(module,slot))");s=self.d("2026-12-30T12:00:00+01:00").timestamp()
  c.execute("insert into executions values(?,?,?,?,?,?,?)",("aaa_hourly","2026-12-30T12:00:00+01:00","PRIVATE_TOKEN_MUST_NOT_LEAK","complete",s,s+1800,s+10));c.commit();c.close();os.chmod(p,0o600);before=p.read_bytes()
  rows=o.read_ledger(p);self.assertEqual(len(rows),1);self.assertNotIn("PRIVATE_TOKEN",str(rows));self.assertEqual(before,p.read_bytes())
 def test_classify_missing_running_expired_failed(self):
  t=self.d("2026-12-30T12:00:00+01:00");s=t.timestamp();now=t+dt.timedelta(hours=1)
  self.assertEqual(o.claim_state(None,t,now),"missing")
  for state,deadline,finish,expected in [("running",s+1800,None,"expired_needs_reconcile"),("running",s+1800,None,"running"),("failed",s+1800,s+10,"failed"),("complete",s+1800,s+10,"complete")]:
   check_now=t+dt.timedelta(minutes=5) if expected=="running" else now
   self.assertEqual(o.claim_state({"state":state,"start":s,"deadline":deadline,"finish":finish},t,check_now),expected)
 def test_claim_bad_clock_and_missing_finish(self):
  t=self.d("2026-12-30T12:00:00+01:00");s=t.timestamp()
  for row in [{"state":"complete","start":s,"deadline":s+1800,"finish":None},{"state":"complete","start":s+10000,"deadline":s+11800,"finish":s+10001}]:
   self.assertEqual(o.claim_state(row,t,t+dt.timedelta(hours=1)),"invalid_ledger")
 def test_report_hash_bound_to_slot_and_monitor(self):
  t=self.d("2026-12-30T12:00:00+01:00");s=t.timestamp()
  refs={}
  for mod,suffix in o.MODULE_SUFFIX.items():
   p=self.reports/("20261230-1201-"+suffix+".json")
   p.write_text(json.dumps({"ledger":{"module":mod,"slot":t.isoformat(),"state":"complete","result":"recorded"},"utc":(t+dt.timedelta(seconds=5)).isoformat()}))
   refs[p.name]=o.sha(p.read_bytes())
   obs=o.check_report(p,mod,t,{"state":"complete","finish":s+5})
   self.assertEqual(obs["state"],"verified")
  mp=self.reports/"20261230-1201-MONITOR.json"
  mp.write_text(json.dumps({"slot":t.isoformat(),"source_reports":[{"reference":k,"sha256":v} for k,v in refs.items()]}))
  self.assertEqual(o.check_monitor(mp,t,refs),"verified")
  bad=dict(refs);bad[next(iter(bad))]="a"*64
  self.assertEqual(o.check_monitor(mp,t,bad),"mismatch")
 def test_legacy_report_schema_not_mistaken_for_corruption(self):
  t=self.d("2026-12-30T12:00:00+01:00");s=t.timestamp()
  p=self.reports/"legacy-hourly.json"
  p.write_text(json.dumps({"key":"AAA/2026-12-30/12:01/AAA-HOURLY","utc":t.isoformat()}))
  self.assertEqual(o.check_report(p,"aaa_hourly",t,{"state":"complete","finish":s})["state"],"legacy_key_time_bound")
  q=self.reports/"legacy-local.json"
  q.write_text(json.dumps({"ledger":{"module":"local_integrity","slot":t.isoformat(),"state":"complete","result":"recorded"},"status":{"utc":t.isoformat()}}))
  self.assertEqual(o.check_report(q,"local_integrity",t,{"state":"complete","finish":s})["state"],"legacy_timestamp_bound")
 def test_bridge_index_cas_and_report_hash(self):
  b=self.root/"bridge";b.mkdir(mode=0o700);p=self.reports/"20261230-1201-AAA-HOURLY.json";p.write_text("test data")
  m={"folders":{}}
  for fld in ("04_EXECUTION_RESULTS","05_AGENT_STATUS"):
   ix=b/fld;ix.mkdir(mode=0o700)
   raw=json.dumps({"files":[{"reference":"reports/"+p.name,"sha256":o.sha(p.read_bytes()),"bytes":p.stat().st_size}]}).encode()
   (ix/"index.json").write_bytes(raw)
   m["folders"][fld]={"references":1,"sha256":o.sha(raw)}
  (b/"manifest.json").write_text(json.dumps(m))
  obs=o.bridge_evidence(b,self.reports)
  self.assertEqual(obs["state"],"verified");self.assertEqual(obs["matching_unique_reports"],1)
  p.write_text("tampered")
  self.assertEqual(o.bridge_evidence(b,self.reports)["state"],"mismatch")
 def test_report_slot_mismatch_and_symlink(self):
  t=self.d("2026-12-30T12:00:00+01:00")
  p=self.reports/"a.json";p.write_text(json.dumps({"ledger":{"module":"aaa_hourly","slot":"wrong","state":"complete","result":"recorded"},"utc":t.isoformat()}))
  self.assertEqual(o.check_report(p,"aaa_hourly",t,{"state":"complete","finish":t.timestamp()})["state"],"mismatch")
  link=self.reports/"link";link.symlink_to(p)
  self.assertEqual(o.check_report(link,"aaa_hourly",t,{"state":"complete","finish":t.timestamp()})["state"],"invalid")
 def test_engine_matrix_separate_label_not_claim_green(self):
  rows=o.engine_matrix(o.fixture_metrics(),{}, {"latest_pair_verified":False},None)
  self.assertEqual([x["id"] for x in rows],[f"P3-{i:02d}" for i in range(1,18)])
  self.assertNotEqual(rows[7]["name"],rows[8]["name"])
  self.assertEqual(rows[8]["metrics"]["independent_label_queue"],None)
  self.assertFalse(any(r["continuous_external_execution_certified"] for r in rows))
 def test_independent_label_queue_reports_actual_execution_only(self):
  evidence={"known_labels":15,"partial_labels":15,"evidence_ready_tasks":33,"pending_known_tasks":0,"unresolved_label_links":0,"global_coverage":None}
  r={"label_queue":{"exit_code":0,"metrics":evidence},"label_tests":{"exit_code":0}}
  row=o.engine_matrix(o.fixture_metrics(),r,{"latest_pair_verified":False},None)[8]
  self.assertEqual(row["state"],"independent_label_queue_executed")
  self.assertEqual(row["metrics"]["independent_label_queue"],evidence)
  self.assertFalse(row["continuous_external_execution_certified"])
  r["label_queue"]["exit_code"]=1
  row=o.engine_matrix(o.fixture_metrics(),r,{"latest_pair_verified":False},None)[8]
  self.assertIsNone(row["metrics"]["independent_label_queue"])
 def test_independent_promoter_only_on_both_actual_passes(self):
  e={"namedRoleClaims":1,"verifiedPromoterRoles":None};r={"promoter_queue":{"exit_code":0,"metrics":e},"promoter_tests":{"exit_code":0}}
  row=o.engine_matrix(o.fixture_metrics(),r,{"latest_pair_verified":False},None)[7]
  self.assertEqual(row["state"],"independent_promoter_queue_executed");self.assertIs(row["metrics"]["independent_promoter_queue"],e);self.assertFalse(row["continuous_external_execution_certified"])
  r["promoter_tests"]["exit_code"]=1;row=o.engine_matrix(o.fixture_metrics(),r,{"latest_pair_verified":False},None)[7];self.assertEqual(row["state"],"inventory_only");self.assertIsNone(row["metrics"]["independent_promoter_queue"])
 def test_independent_city_venue_only_on_actual_passes(self):
  e={"verifiedCityCoverage":None,"verifiedVenueCoverage":None};r={"city_venue":{"exit_code":0,"metrics":e},"city_venue_tests":{"exit_code":0}}
  q=o.engine_matrix(o.fixture_metrics(),r,{"latest_pair_verified":False},None)
  for idx,state in ((4,"independent_city_readiness_executed"),(6,"independent_venue_readiness_executed")):
   self.assertEqual(q[idx]["state"],state);self.assertIs(q[idx]["metrics"]["independent_city_venue_readiness"],e);self.assertFalse(q[idx]["continuous_external_execution_certified"])
  r["city_venue_tests"]["exit_code"]=1;q=o.engine_matrix(o.fixture_metrics(),r,{"latest_pair_verified":False},None)
  for idx in (4,6):self.assertEqual(q[idx]["state"],"inventory_only");self.assertIsNone(q[idx]["metrics"]["independent_city_venue_readiness"])
 def test_independent_ticket_requires_tests_and_meaningful_records(self):
  e={"counts":{"eventsWithDatedSourceBoundAdvertisedTariffs":1},"currentStockCoverage":None};r={"ticket_readiness":{"exit_code":0,"metrics":e},"ticket_tests":{"exit_code":0}}
  q=o.engine_matrix(o.fixture_metrics(),r,{"latest_pair_verified":False},None)[9];self.assertEqual(q["state"],"independent_ticket_readiness_executed");self.assertIs(q["metrics"]["independent_ticket_readiness"],e);self.assertFalse(q["continuous_external_execution_certified"])
  r["ticket_tests"]["exit_code"]=1;q=o.engine_matrix(o.fixture_metrics(),r,{"latest_pair_verified":False},None)[9];self.assertEqual(q["state"],"inventory_only");self.assertIsNone(q["metrics"]["independent_ticket_readiness"])
  r["ticket_tests"]["exit_code"]=0;e["counts"]["eventsWithDatedSourceBoundAdvertisedTariffs"]=0;q=o.engine_matrix(o.fixture_metrics(),r,{"latest_pair_verified":False},None)[9];self.assertEqual(q["state"],"inventory_only")
 def test_ticket_summary_identity_and_unsupported_claims(self):
  from ticket_readiness import build_readiness
  import copy
  d=build_readiness({"events":[{"id":"e","date":"2027-01-01"}]},{"events":[]},"2026-12-31");expected={("madrid_market","e")};self.assertEqual(o.ticket_readiness_summary(d,expected)["counts"]["events"],1)
  for field,value in (("salesCoverage",100),("currentStockCoverage",0)):
   x=copy.deepcopy(d);x[field]=value
   with self.assertRaises(o.InvalidEvidence):o.ticket_readiness_summary(x,expected)
  x=copy.deepcopy(d);x["rows"][0]["actualCurrentInventory"]=10
  with self.assertRaises(o.InvalidEvidence):o.ticket_readiness_summary(x,expected)
  with self.assertRaises(o.InvalidEvidence):o.ticket_readiness_summary(d,{("world","wrong")})
  x=copy.deepcopy(d);x["availabilityStates"]["unknown"]=2
  with self.assertRaises(o.InvalidEvidence):o.ticket_readiness_summary(x,expected)
 def test_worldwide_independent_runtime_and_guards_required(self):
  e={"counts":{"worldEvents":1},"globalCoverageVerified":None};r={"worldwide_readiness":{"exit_code":0,"metrics":e},"worldwide_tests":{"exit_code":0}}
  q=o.engine_matrix(o.fixture_metrics(),r,{"latest_pair_verified":False},None)[3];self.assertEqual(q["state"],"independent_worldwide_inventory_readiness_executed");self.assertIs(q["metrics"]["independent_worldwide_readiness"],e);self.assertFalse(q["continuous_external_execution_certified"])
  r["worldwide_tests"]["exit_code"]=1;q=o.engine_matrix(o.fixture_metrics(),r,{"latest_pair_verified":False},None)[3];self.assertEqual(q["state"],"published_inventory_only");self.assertIsNone(q["metrics"]["independent_worldwide_readiness"])
 def test_worldwide_summary_scope_and_unsupported_claims(self):
  from worldwide_readiness import build_worldwide
  import copy
  d=build_worldwide({"events":[],"sourceRegistry":[]},{"events":[{"id":"e","date":"2027-01-01","country":"BE","city":"Brussels","status":"listed"}],"coverageQueue":{"rows":[],"countryRows":[]},"sources":[]},"2026-12-31");expected={("world","e")};self.assertEqual(o.worldwide_readiness_summary(d,expected)["counts"]["events"],1)
  for field,value in (("globalCoverageVerified",100),("externalIngestionExecuted",True),("horizonEndInclusive","2027-04-01")):
   x=copy.deepcopy(d);x[field]=value
   with self.assertRaises(o.InvalidEvidence):o.worldwide_readiness_summary(x,expected)
  x=copy.deepcopy(d);x["eventRows"][0]["sourceEligibility"]=True
  with self.assertRaises(o.InvalidEvidence):o.worldwide_readiness_summary(x,expected)
  with self.assertRaises(o.InvalidEvidence):o.worldwide_readiness_summary(d,{("world","wrong")})
  x=copy.deepcopy(d);x["inventory"]["announcedInHorizon"]=2
  with self.assertRaises(o.InvalidEvidence):o.worldwide_readiness_summary(x,expected)
 def test_history_independent_requires_both_passes_and_gap_parity(self):
  e={"exactGapParity":True,"attendanceVerified":None};r={"historical_readiness":{"exit_code":0,"metrics":e},"historical_readiness_tests":{"exit_code":0}}
  q=o.engine_matrix(o.fixture_metrics(),r,{"latest_pair_verified":False},None)[12];self.assertEqual(q["state"],"independent_historical_readiness_executed");self.assertIs(q["metrics"]["independent_historical_readiness"],e);self.assertFalse(q["continuous_external_execution_certified"])
  r["historical_readiness_tests"]["exit_code"]=1;q=o.engine_matrix(o.fixture_metrics(),r,{"latest_pair_verified":False},None)[12];self.assertEqual(q["state"],"inventory_only");self.assertIsNone(q["metrics"]["independent_historical_readiness"])
  r["historical_readiness_tests"]["exit_code"]=0;e["exactGapParity"]=False;q=o.engine_matrix(o.fixture_metrics(),r,{"latest_pair_verified":False},None)[12];self.assertEqual(q["state"],"inventory_only")
 def test_history_summary_exact_gap_ids_and_source_binding(self):
  from historical_readiness import build
  import copy
  day="2026-12-31";ids={("madrid","e")};inputs={"agenda.json":"a"*64,"catalog/world-events.json":"b"*64};d=build({"madrid":{"events":[{"id":"e","date":"2026-01-01","status":"listed"}]},"world":{"events":[]}},day);d["inputSha256"]=inputs;self.assertTrue(o.historical_readiness_summary(d,ids,inputs,ids,day)["exactGapParity"])
  with self.assertRaises(o.InvalidEvidence):o.historical_readiness_summary(d,ids,inputs,{("world","wrong")},day)
  with self.assertRaises(o.InvalidEvidence):o.historical_readiness_summary(d,ids,{},ids,day)
  x=copy.deepcopy(d);x["summary"]["attendanceVerified"]=1
  with self.assertRaises(o.InvalidEvidence):o.historical_readiness_summary(x,ids,inputs,ids,day)
  x=copy.deepcopy(d);x["events"][0]["impactScore"]=20
  with self.assertRaises(o.InvalidEvidence):o.historical_readiness_summary(x,ids,inputs,ids,day)
 def test_artist_credit_independent_requires_runtime_tests_parity_and_evidence(self):
  e={"exactGapParity":True,"linkedStructuralClaims":1,"performancesVerified":None};r={"artist_credit_readiness":{"exit_code":0,"metrics":e},"artist_credit_tests":{"exit_code":0}}
  q=o.engine_matrix(o.fixture_metrics(),r,{"latest_pair_verified":False},None)[5];self.assertEqual(q["state"],"independent_artist_credit_readiness_executed");self.assertIs(q["metrics"]["independent_artist_credit_readiness"],e);self.assertFalse(q["continuous_external_execution_certified"])
  r["artist_credit_tests"]["exit_code"]=1;q=o.engine_matrix(o.fixture_metrics(),r,{"latest_pair_verified":False},None)[5];self.assertEqual(q["state"],"inventory_only");self.assertIsNone(q["metrics"]["independent_artist_credit_readiness"])
  r["artist_credit_tests"]["exit_code"]=0;e["linkedStructuralClaims"]=0;q=o.engine_matrix(o.fixture_metrics(),r,{"latest_pair_verified":False},None)[5];self.assertEqual(q["state"],"inventory_only")
 def test_artist_credit_summary_exact_gap_ids_and_unsupported_claims(self):
  from artist_credit_readiness import build
  import copy
  day="2026-12-31";ids={("madrid","e")};inputs={"agenda.json":"a"*64,"catalog/world-events.json":"b"*64};d=build({"madrid":{"events":[{"id":"e","artists":[],"artistIds":[]}],"artists":[]},"world":{"events":[],"artists":[]}},day);d["inputSha256"]=inputs;self.assertTrue(o.artist_credit_summary(d,ids,inputs,ids,day)["exactGapParity"])
  with self.assertRaises(o.InvalidEvidence):o.artist_credit_summary(d,ids,inputs,{("world","wrong")},day)
  with self.assertRaises(o.InvalidEvidence):o.artist_credit_summary(d,ids,{},ids,day)
  x=copy.deepcopy(d);x["summary"]["performancesVerified"]=1
  with self.assertRaises(o.InvalidEvidence):o.artist_credit_summary(x,ids,inputs,ids,day)
  x=copy.deepcopy(d);x["events"][0]["evidenceArtistIds"]= ["invented"]
  with self.assertRaises(o.InvalidEvidence):o.artist_credit_summary(x,ids,inputs,ids,day)
  x=copy.deepcopy(d);x["events"][0]["score"]=50
  with self.assertRaises(o.InvalidEvidence):o.artist_credit_summary(x,ids,inputs,ids,day)
 def test_impact_independent_requires_runtime_tests_and_exact_parity(self):
  e={"exactPublishedScheduleParity":True,"attendanceVerified":None};r={"impact_readiness":{"exit_code":0,"metrics":e},"impact_readiness_tests":{"exit_code":0}}
  q=o.engine_matrix(o.fixture_metrics(),r,{"latest_pair_verified":False},None)[11];self.assertEqual(q["state"],"independent_impact_schedule_readiness_executed");self.assertIs(q["metrics"]["independent_impact_readiness"],e);self.assertFalse(q["continuous_external_execution_certified"])
  r["impact_readiness_tests"]["exit_code"]=1;q=o.engine_matrix(o.fixture_metrics(),r,{"latest_pair_verified":False},None)[11];self.assertEqual(q["state"],"inventory_only")
 def test_impact_bare_numeric_not_measured_and_exact_partition(self):
  from impact_readiness import build
  import copy
  now="2026-12-31T02:00:00Z";e={"id":"e","date":"2026-12-01","impact":{"score":80},"status":"listed"};self.assertEqual(o.measured_impact_count([e],now),0);ids={("madrid","e")};inputs={"agenda.json":"a"*64,"catalog/world-events.json":"b"*64,"catalog/impact-schedule.json":"c"*64};schedule={"schemaVersion":1,"generatedAt":now,"queue":[],"unknown":[{"scope":"madrid","eventId":"e","reason":"missing explicit local end date/time or IANA timezone"}],"excluded":[]};d=build({"madrid":{"events":[e]},"world":{"events":[]}},schedule);d["inputSha256"]=inputs;self.assertTrue(o.impact_readiness_summary(d,ids,inputs,schedule,0)["exactPublishedScheduleParity"])
  with self.assertRaises(o.InvalidEvidence):o.impact_readiness_summary(d,ids,inputs,schedule,1)
  with self.assertRaises(o.InvalidEvidence):o.impact_readiness_summary(d,ids,{},schedule,0)
  with self.assertRaises(o.InvalidEvidence):o.impact_readiness_summary(d,{("world","wrong")},inputs,schedule,0)
  x=copy.deepcopy(d);x["events"][0]["measuredScore"]=50
  with self.assertRaises(o.InvalidEvidence):o.impact_readiness_summary(x,ids,inputs,schedule,0)
  x=copy.deepcopy(d);x["summary"]["attendanceVerified"]=True
  with self.assertRaises(o.InvalidEvidence):o.impact_readiness_summary(x,ids,inputs,schedule,0)
 def test_artist_index_parity_structural_and_alias_edges(self):
  import copy
  i={"schemaVersion":1,"profileIds":2,"identityGroups":1,"extraAliasIndexEntries":1,"byArtist":{"a":["e"],"b":["e"]},"rows":[{"id":"a","name":"Artist","profileIds":["a","b"],"eventIds":["e"],"source":None}],"updatedAt":"old"};g={"byArtist":i["byArtist"]};j=copy.deepcopy(i);j["updatedAt"]="new";q=o.artist_index_parity(g,g,j,i);self.assertEqual(q["edges"],2);self.assertTrue(q["exactGraphParity"]);self.assertFalse(q["dateDependentReviewStatusParityCertified"])
  j=copy.deepcopy(i);j["rows"][0]["profileIds"]=["a"]
  with self.assertRaises(o.InvalidEvidence):o.artist_index_parity(g,g,j,i)
  j=copy.deepcopy(i);j["byArtist"]["b"]=[]
  with self.assertRaises(o.InvalidEvidence):o.artist_index_parity(g,g,j,i)
  with self.assertRaises(o.InvalidEvidence):o.artist_index_parity(g,{"byArtist":{}},i,i)
 def test_fresh_finance_unknown_not_zero(self):
  r=o.engine_matrix(o.fixture_metrics(),{},{"latest_pair_verified":False},None)
  self.assertIsNone(r[0]["metrics"]["providers_reviewed"])
  self.assertEqual(r[0]["state"],"evidence_missing")
 def test_source_commit_binding_rejects_modified_command(self):
  repo=self.root/"repo";repo.mkdir();subprocess.run(["git","init","-q",str(repo)],check=True)
  (repo/"example.py").write_text("print(1)\n")
  subprocess.run(["git","-C",str(repo),"add","example.py"],check=True)
  subprocess.run(["git","-C",str(repo),"-c","user.name=Fixture","-c","user.email=fixture@example.invalid","commit","-qm","fixture"],check=True)
  head=subprocess.check_output(["git","-C",str(repo),"rev-parse","HEAD"],text=True).strip()
  candidate=self.root/"source";candidate.mkdir();(candidate/"example.py").write_text("print(1)\n")
  self.assertEqual(o.verify_source_tree(candidate,repo,head)["unchanged_blobs"],1)
  (candidate/"example.py").write_text("print(2)\n")
  with self.assertRaises(o.InvalidEvidence):o.verify_source_tree(candidate,repo,head)
 def test_exclusive_output(self):
  p=self.root/"output.json";o.write_exclusive(p,{"a":"test"});self.assertEqual(p.stat().st_mode&0o777,0o600)
  with self.assertRaises(FileExistsError):o.write_exclusive(p,{"a":"bad"})
 def test_missing_slot_audit_no_backfill(self):
  start=self.d("2026-12-30T12:00:00+01:00");end=start+dt.timedelta(hours=2,minutes=20)
  report=o.audit_slots([],self.reports,start,end)
  self.assertEqual(report["expected_slots"],3);self.assertEqual(report["missing_claims"],6);self.assertEqual(len(report["missed_hour_windows"]),1);self.assertEqual(report["latest_pair_verified"],False)
  self.assertFalse(report["retry_or_backfill_performed"])

if __name__=="__main__":unittest.main(verbosity=2)
