import unittest, tempfile, pathlib, json
from build_artist_links import build
from audit_intelligence_gaps import audit, valid_number

class CatalogTests(unittest.TestCase):
    def test_bounds(self):
        for value in (None, True, "50", float("nan"), -1, 101):
            self.assertFalse(valid_number(value, 0, 100))
        self.assertTrue(valid_number(0, 0, 100))
        self.assertTrue(valid_number(100, 0, 100))
    def test_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            (root/"catalog").mkdir()
            madrid={"artists":[{"id":"a","name":"Artist","aliases":["Alias"]}],"venues":[{"id":"v","lat":91,"lon":0}],"events":[{"id":"e","venue":"v","date":"2027-01-01","artistIds":["a"],"artists":["Alias",{"name":"bad"}],"hype":101,"priceMin":0,"promoterId":"p"}]}
            (root/"agenda.json").write_text(json.dumps(madrid))
            (root/"catalog/world-events.json").write_text(json.dumps({"events":[],"venues":[]}))
            graph=build(root)
            self.assertEqual(graph["byArtist"]["a"],["e"])
            self.assertEqual(len(graph["artistEvents"]),1)
            self.assertEqual(graph["byPromoter"]["p"],["e"])
            reasons={g["reason"] for g in audit(root)["gaps"]}
            self.assertIn("invalid_score",reasons)
            self.assertIn("coordinates_invalid",reasons)
            self.assertNotIn("price_unknown",reasons)
            self.assertNotIn("promoter_unknown",reasons)
if __name__=="__main__":
    unittest.main()
