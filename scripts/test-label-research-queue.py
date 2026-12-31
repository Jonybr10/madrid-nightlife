"""Offline role and chronology negative fixtures."""
import copy, unittest
from label_research_queue import build_label_queue
DAY="2026-12-31"
def ev(claim="identity",**extras):
    return {"labelId":"label-a","claim":claim,"source":"https://artist.example/bio","sourceKind":"direct_artist","publisher":"Artist A","checkedAt":DAY,"publishedAt":None,"datePrecision":"undated","note":"Synthetic only",**extras}
LABEL={"id":"label-a","name":"Label A","source":"https://artist.example/bio","founderArtistIds":["artist-a"],"operatorArtistIds":[],"labelEvidence":{"schemaVersion":1,"identity":[ev()],"relationships":[ev("relationship",artistId="artist-a",role="founder")]}}
ART={"id":"artist-a","name":"Artist A","labelIds":["label-a"]}
def data(label=LABEL,artist=ART):
    return [{"artists":[artist],"labels":[label]},{"artists":[],"labels":[]}]
def q(x=None):return build_label_queue(x or data(),DAY)
class LabelTests(unittest.TestCase):
    def test_exact_identity_role_and_determinism(self):
        r=q()
        self.assertEqual(r,q(list(reversed(data()))))
        self.assertEqual(r["knownLabels"],1)
        self.assertEqual(r["partialEvidenceLabels"],1)
        self.assertEqual(r["globalCoverage"],None)
        self.assertEqual([x["status"] for x in r["queue"]],["evidence_ready","evidence_ready"])
        self.assertEqual(len({x["taskId"] for x in r["queue"]}),2)
    def test_evidence_absent_and_legacy_source_not_enough(self):
        l=copy.deepcopy(LABEL);del l["labelEvidence"]
        r=q(data(l));self.assertEqual(r["partialEvidenceLabels"],0);self.assertEqual(r["pendingKnownTasks"],2)
    def test_wrong_role_subject_and_source(self):
        for bad in [{"artistId":"other"},{"role":"operator"},{"labelId":"other"},{"source":"https://127.0.0.1/"},{"sourceKind":"venue_listing"},{"claim":"identity"},{"note":""},{"publisher":""},{"artistId":[]},{"role":[]},{"sourceKind":[]}]:
            l=copy.deepcopy(LABEL);l["labelEvidence"]["relationships"][0].update(bad)
            r=q(data(l));self.assertEqual(r["partialEvidenceLabels"],0,bad);self.assertGreater(r["pendingKnownTasks"],0,bad)
    def test_chronological_checks(self):
        for bad in [{"checkedAt":"2027-01-01"},{"checkedAt":"2026-11-31"},{"datePrecision":"exact","publishedAt":None},{"datePrecision":"exact","publishedAt":"2027-01-01"},{"datePrecision":"undated","publishedAt":"2025-01-01"}]:
            l=copy.deepcopy(LABEL);l["labelEvidence"]["identity"][0].update(bad)
            self.assertEqual(q(data(l))["partialEvidenceLabels"],0,bad)
        l=copy.deepcopy(LABEL);l["labelEvidence"]["identity"][0].update(publishedAt="2026-12-30",datePrecision="exact")
        self.assertEqual(q(data(l))["partialEvidenceLabels"],1)
    def test_missing_backlink_and_orphan_unknown(self):
        a={**ART,"labelIds":["label-orphan"]}
        r=q(data(LABEL,a));self.assertEqual(r["partialEvidenceLabels"],0)
        self.assertEqual(r["unresolvedLabelLinks"],[{"artistId":"artist-a","labelId":"label-orphan"}])
        self.assertTrue(any(x["kind"]=="orphan_backlink" for x in r["queue"]))
    def test_duplicate_evidence_and_unclaimed_role_fail_closed(self):
        l=copy.deepcopy(LABEL);l["labelEvidence"]["relationships"]*=2
        self.assertEqual(q(data(l))["partialEvidenceLabels"],0)
        l=copy.deepcopy(LABEL);l["labelEvidence"]["relationships"].append(ev("relationship",artistId="artist-a",role="operator"))
        self.assertEqual(q(data(l))["partialEvidenceLabels"],0)
    def test_conflicting_identity_rejected(self):
        l={**LABEL,"name":"Other"}
        with self.assertRaises(ValueError):q(data()+[{"labels":[l],"artists":[]}])
    def test_input_not_modified(self):
        ds=data();old=copy.deepcopy(ds);q(ds);self.assertEqual(ds,old)
if __name__=="__main__":unittest.main(verbosity=2)
