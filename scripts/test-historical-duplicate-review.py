import copy,unittest
from historical_duplicate_review import build_duplicate_queue
DAY="2026-12-31"
A={"id":"ra-a","title":"Hot Creations with DJ A and DJ B","date":"2026-11-27","venueId":"bikini","artists":["DJ A","DJ B"],"source":"https://ra.example/events/a"}
B={"id":"xc-b","title":"INPUT pres. Hot Creations","date":"2026-11-27","venueId":"bikini","artists":["DJ A","DJ B"],"source":"https://xceed.example/events/b"}
def review(a=A,b=B,state="source_conflict_keep_both"):
    return {"schemaVersion":1,"eventIds":sorted([a["id"],b["id"]]),"decision":state,"note":"Synthetic source-specific conflict","observations":[{"eventId":x["id"],"source":x["source"],"checkedAt":DAY,"recordDate":x["date"],"recordVenueId":x["venueId"],"scheduledStart":None,"sourceNote":"Synthetic only"} for x in (a,b)]}
def data(a=A,b=B):return [{"events":[a,b]}]
class DuplicateTests(unittest.TestCase):
    def test_detector_and_no_merge(self):
        r=build_duplicate_queue(data(),DAY);self.assertEqual(r["candidatePairs"],1);self.assertEqual(r["pendingPairs"],1);self.assertEqual(r["autoMerges"],0)
        self.assertEqual(r,build_duplicate_queue(data(B,A),DAY))
    def test_symmetric_evidence(self):
        r=review();a={**A,"duplicateReviews":[r]};b={**B,"duplicateReviews":[r]}
        q=build_duplicate_queue(data(a,b),DAY);self.assertEqual(q["reviewedPairs"],1);self.assertEqual(q["unresolvedConflictPairs"],1);self.assertEqual(q["autoMerges"],0)
        self.assertEqual(build_duplicate_queue(data(a,B),DAY)["reviewedPairs"],0)
    def test_distinct_venue_pair(self):
        b={**B,"venueId":"other"};r=review(A,b,"distinct_listings_keep_both")
        q=build_duplicate_queue(data({**A,"duplicateReviews":[r]},{**b,"duplicateReviews":[r]}),DAY)
        self.assertEqual(q["confirmedDistinctListingPairs"],1)
        r=review(A,B,"distinct_listings_keep_both")
        self.assertEqual(build_duplicate_queue(data({**A,"duplicateReviews":[r]},{**B,"duplicateReviews":[r]}),DAY)["reviewedPairs"],0)
    def test_invalid_claims(self):
        for bad in [{"checkedAt":"2027-01-01"},{"source":"http://xceed.example/a"},{"recordDate":"2026-11-28"},{"recordVenueId":"other"},{"sourceNote":""}]:
            r=review();r["observations"][1].update(bad)
            q=build_duplicate_queue(data({**A,"duplicateReviews":[r]},{**B,"duplicateReviews":[r]}),DAY)
            self.assertEqual(q["reviewedPairs"],0,bad)
    def test_future_excluded_and_input_unchanged(self):
        a={**A,"date":"2027-01-01"};b={**B,"date":"2027-01-01"};d=data(a,b);before=copy.deepcopy(d)
        self.assertEqual(build_duplicate_queue(d,DAY)["candidatePairs"],0);self.assertEqual(d,before)
if __name__=="__main__":unittest.main(verbosity=2)
