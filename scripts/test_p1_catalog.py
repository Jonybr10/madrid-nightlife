import unittest, tempfile, pathlib, json
from build_artist_links import build
from audit_intelligence_gaps import audit, valid_number, price_state

class CatalogTests(unittest.TestCase):
    def test_bounds(self):
        for value in (None, True, "50", float("nan"), -1, 101, 10**400):
            self.assertFalse(valid_number(value, 0, 100))
        self.assertTrue(valid_number(0, 0, 100))
        self.assertTrue(valid_number(100, 0, 100))
    def test_price_provenance(self):
        for v in (-1, True, "50", float("nan"), float("inf"), 10**400):
            self.assertEqual(price_state({"price":v}),"price_invalid")
        self.assertIsNone(price_state({"price":0}))
        self.assertIsNone(price_state({"price":-1,"tiers":[{"price":0}]}))
        self.assertEqual(price_state({"priceBasis":"pack price advertised, individual ticket unknown"}),"price_unknown")
        self.assertEqual(price_state({"tiers":[{"price":"20"}]}),"price_invalid")
    def test_per_credit_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);(root/"catalog").mkdir()
            e={"id":"e","venue":"v","date":"2026-03-01","artists":["A","B","C"],"source":"https://example.test/listing","artistEvidence":{"source":"https://example.test/recap","names":["A"],"claims":[{"name":"B","source":"https://example.test/official-b","basis":"Synthetic source"},{"name":"C","source":"https://localhost/","basis":"Rejected local URL"}]}}
            (root/"agenda.json").write_text(json.dumps({"events":[e],"venues":[{"id":"v"}]}))
            (root/"catalog/world-events.json").write_text(json.dumps({"events":[],"venues":[]}))
            rows=build(root)["artistEvents"]
            self.assertEqual({r["name"]:r["source"] for r in rows},{"A":"https://example.test/recap","B":"https://example.test/official-b","C":"https://example.test/listing"})
    def test_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            (root/"catalog").mkdir()
            madrid={"artists":[{"id":"a","name":"Artist","aliases":["Alias"]}],"venues":[{"id":"v","lat":91,"lon":0}],"events":[{"id":"e","venue":"v","date":"2027-01-01","artistIds":["a"],"artists":["Alias",{"name":"bad"}],"hype":101,"priceMin":0,"promoterId":"p"},{"id":"e2","venue":"v","date":"2027-01-01","artists":"Solo DJ","artistIds":"a"},{"id":"e3","venue":"v","date":"2027-01-01","artists":47,"artistIds":[False,""],"price":"20","source":"https://127.0.0.1/"}]}
            (root/"agenda.json").write_text(json.dumps(madrid))
            (root/"catalog/world-events.json").write_text(json.dumps({"events":[],"venues":[]}))
            graph=build(root)
            self.assertEqual(graph["byArtist"]["a"],["e","e2"])
            self.assertEqual(len(graph["artistEvents"]),3)
            self.assertEqual(graph["byPromoter"]["p"],["e"])
            gaps=audit(root)["gaps"]
            reasons={g["reason"] for g in gaps if g["entityId"] in ("e","v")}
            self.assertEqual([g["entityId"] for g in gaps if g["reason"]=="credits_unknown"],["e3"])
            self.assertIn("invalid_score",reasons)
            self.assertIn("coordinates_invalid",reasons)
            self.assertNotIn("price_unknown",reasons)
            self.assertNotIn("promoter_unknown",reasons)
            self.assertIn("price_invalid",{g["reason"] for g in gaps if g["entityId"]=="e3"})
            self.assertIn("invalid_source",{g["reason"] for g in gaps if g["entityId"]=="e3"})
if __name__=="__main__":
    unittest.main()
