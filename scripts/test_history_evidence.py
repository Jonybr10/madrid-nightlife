import unittest
from audit_intelligence_gaps import documented_history, history_evidence_state, source_ok
class HistoricalEvidence(unittest.TestCase):
    def test_strict_history_status_source_and_date(self):
        held={'status':'held','source':'https://example.test/recap','checkedAt':'2026-12-21'}
        base={'date':'2026-12-20','endDate':'2026-12-20'}
        for extra, expected in [
            ({'history':held},True),
            ({'historyStatus':'held'},False),
            ({'historyStatus':'past_listing_not_confirmed_held'},False),
            ({'history':{**held,'status':'announced'}},False),
            ({'history':{**held,'source':'https://'}},False),
            ({'history':{**held,'source':'https://user:pass@example.test/'}},False),
            ({'history':{**held,'checkedAt':'2026-12-20'}},False),
            ({'history':{**held,'checkedAt':'2026-12-28'}},False),
            ({'history':{**held,'checkedAt':'2026-11-31'}},False),
            ({'history':{**held,'publishedAt':'2026-12-19'}},False),
            ({'history':{**held,'publishedAt':'2026-12-20'}},False),
            ({'history':{**held,'publishedAt':'2026-12-22'}},False),
            ({'history':{**held,'publishedAt':'2026-11-31'}},False),
            ({'history':{**held,'publishedAt':''}},False),
            ({'history':{**held,'publishedAt':None}},True),
            ({'history':{**held,'publishedAt':'2026-12-21'}},True)]:
            with self.subTest(extra=extra):
                self.assertEqual(documented_history({**base,**extra},'2026-12-27'),expected)
    def test_distinct_legacy_and_dated_claim(self):
        held={'status':'held','source':'https://example.test/recap','checkedAt':'2026-12-21'}
        base={'date':'2026-12-20','endDate':'2026-12-20'}
        self.assertEqual(history_evidence_state({**base,'history':held},'2026-12-27'),'undated_documented_claim')
        self.assertEqual(history_evidence_state({**base,'history':{**held,'publishedAt':'2026-12-21'}},'2026-12-27'),'dated_post_event_claim')
        self.assertFalse(documented_history({**base,'status':'cancelado','history':held},'2026-12-27'))
    def test_bad_and_structural_public_url_syntax(self):
        for value in ("https://127.0.0.1/","https://server.local/","https://server.localhost/","https://example.test:99999/","https://example.test:0/","https://example..test/","https://-example.test/","https:///example.test/","https://example.test/a b","https://exam\tple.test/","https://example.test\\foo","https://%65xample.test/"):
            with self.subTest(value=value): self.assertFalse(source_ok(value))
        for value in ("https://example.test/recap","https://example.test:8443/path","https://ra.co/events/1"):
            with self.subTest(value=value): self.assertTrue(source_ok(value))
if __name__=='__main__': unittest.main()
