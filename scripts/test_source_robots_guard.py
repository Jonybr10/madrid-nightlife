"""Offline regression fixtures (no network)."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from source_robots_guard import evaluate, matches

UA = "AAA-Worldwide-Nightlife-OpenData/1.0"
def p(*rules):
    return ("User-agent: *\n" + "\n".join(rules) + "\n").encode()

class GuardTests(unittest.TestCase):
    def allows(self, data, path):
        return evaluate(data, path, UA)["allowed"]
    def test_pdok_incident(self):
        data = p("Allow: /", "Disallow: /bzk/locatieserver/*")
        self.assertFalse(self.allows(data, "/bzk/locatieserver/search/v3_1/free?q=Weteringschans"))
        self.assertFalse(self.allows(data, "/bzk/locatieserver/"))
        self.assertTrue(self.allows(data, "/robots.txt"))
    def test_end_anchor(self):
        data = p("Disallow: /*/historia.jpg$")
        self.assertFalse(self.allows(data, "/foo/historia.jpg"))
        self.assertTrue(self.allows(data, "/foo/historia.jpg?a=1"))
    def test_query_rules(self):
        data = p("Disallow: /*?lvt=", "Disallow: /*&lvt=")
        self.assertFalse(self.allows(data, "/x?lvt=a"))
        self.assertFalse(self.allows(data, "/x?a=b&lvt=a"))
        self.assertTrue(self.allows(data, "/x?a=b"))
    def test_precedence_fail_closed(self):
        self.assertFalse(self.allows(p("Disallow: /api/", "Allow: /api/public/"), "/api/public/x"))
    def test_duplicate_groups_and_specific(self):
        data = p("Disallow: /api/") + b"User-agent: AAA-Worldwide-Nightlife-OpenData\nAllow: /\n"
        self.assertFalse(self.allows(data, "/api/x"))
        data = p("Allow: /") + b"User-Agent: AAA-Worldwide-Nightlife-OpenData\nDisallow: /\n"
        self.assertFalse(self.allows(data, "/x"))
    def test_multi_agents(self):
        data = b"User-agent: AAA-Worldwide-Nightlife-OpenData\nUser-agent: other\nDisallow: /private\nUser-agent: *\nAllow: /\n"
        self.assertFalse(self.allows(data, "/private"))
    def test_unrelated_agent(self):
        self.assertTrue(self.allows(b"User-agent: OtherBot\nDisallow: /\n"+p("Allow: /"), "/x"))
    def test_percent_and_unicode(self):
        self.assertFalse(self.allows(p("Disallow: /a"), "/%61"))
        self.assertFalse(self.allows(p("Disallow: /café"), "/caf%C3%A9"))
    def test_ambiguous_request_fails_closed(self):
        for path in ["https://example.net/x","//evil/path","/a/../b","/%2e%2e/b","/a%2fb","/a%252fb","/a%3Fb","/a%0Ab","/a%QF","/a#x"]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                evaluate(p("Allow: /"), path, UA)
    def test_empty_disallow(self):
        self.assertTrue(self.allows(p("Disallow:"), "/x"))
    def test_malformed_fails_closed(self):
        for data in [b"", b"not robots", b"User-agent: *\nDisallow: foo", b"User-agent: OtherBot\nDisallow: /", b"Disallow: /", p("Crawl-delay: -1"),p("Crawl-delay: NaN"),p("Request-rate: 2/10"),p("Unexpected: thing"),b"User-agent: *\nDisallow: /\xff"]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                evaluate(data,"/x",UA)
    def test_crawl_delay_ceil_conservative(self):
        data = p("Crawl-delay: 1.5") + b"User-agent: AAA-Worldwide-Nightlife-OpenData\nCrawl-delay: 4.1\n"
        self.assertEqual(evaluate(data, "/x", UA)["crawlDelay"], 5)
    def test_matcher_edges(self):
        for a,b,want in [("/foo*bar$","/foobar",True),("/foo*bar$","/foobarb",False),("/x**y*z","/x123y45zz",True),("/x*xx$","/xxx",True),("/x*xx$","/xx",False),("/x*","/x",True),("/*$","/x",True)]:
            self.assertEqual(matches(a,b),want)
    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as td:
            f=Path(td)/"robots.txt"; f.write_bytes(p("Disallow: /api/*"))
            cmd=[sys.executable,"-B",str(Path(__file__).with_name("source_robots_guard.py")),str(f)]
            for path, code in [("/api/x",1),("/public",0)]:
                run=subprocess.run(cmd+[path,"--user-agent",UA],capture_output=True,text=True)
                self.assertEqual(run.returncode,code,run.stdout+run.stderr)
if __name__=="__main__":
    unittest.main(verbosity=2)
