import json,unittest
from update_embedded_agenda import embed
class EmbedTests(unittest.TestCase):
 def test_secure_roundtrip_and_idempotence(self):
  html='<script>window.AGENDA={"old":1};</script><script>other()</script>'
  data={"name":"</script><script>oops</script>","emoji":"á\u2028\u2029","amp":"<>&"}
  out=embed(html,data)
  self.assertEqual(out.count('</script>'),2)
  self.assertNotIn('<script>oops',out)
  start=out.index('window.AGENDA=')+len('window.AGENDA=')
  self.assertEqual(json.loads(out[start:out.index(';</script>',start)]),data)
  self.assertEqual(embed(out,data),out)
  self.assertTrue(out.endswith('<script>other()</script>'))
 def test_missing_ambiguous_malformed_marker_rejected(self):
  for html in ['x','<script>window.AGENDA={bad};</script>','<script>window.AGENDA={};</script><script>window.AGENDA={};</script>','<script>window.AGENDA={};other()</script>']:
   with self.assertRaises(ValueError):embed(html,{"ok":1})
if __name__=="__main__":unittest.main(verbosity=2)
