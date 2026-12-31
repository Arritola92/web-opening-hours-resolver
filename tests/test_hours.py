from datetime import datetime,date,timezone
from pathlib import Path
import copy,json,tempfile,unittest
from hours import parse,resolve,wall,zone,instant,run
ROOT=Path(__file__).resolve().parents[1]
class HoursTests(unittest.TestCase):
 def setUp(self):self.html=(ROOT/'fixtures/hours.html').read_text();self.s=parse(self.html,'https://example.test/hours','original')
 def test_demo_counts(self):
  with tempfile.TemporaryDirectory() as d:self.assertEqual(run(ROOT/'fixtures/manifest.json',ROOT/'fixtures/queries.json',Path(d)/'out')['summary'],{'queries':5,'open':2,'closed':2,'review':1})
 def test_closed_exception_blocks_previous_overnight(self):self.assertEqual(resolve(self.s,'2027-01-01T05:30:00Z')['status'],'closed')
 def test_exception_removes_its_own_overnight_start(self):self.assertEqual(resolve(self.s,'2027-01-02T05:30:00Z')['status'],'closed')
 def test_overnight_carry_is_open(self):self.assertEqual(resolve(self.s,'2027-01-03T04:00:00Z')['status'],'open')
 def test_unknown_rule_is_review(self):self.assertEqual(resolve(self.s,'2027-01-03T15:00:00Z')['status'],'review')
 def test_half_open_end(self):self.assertEqual(resolve(self.s,'2027-01-05T22:00:00Z')['status'],'closed')
 def test_aware_offset_same_instant(self):self.assertEqual(resolve(self.s,'2027-01-04T09:00:00-05:00')['status'],'open')
 def test_naive_query_rejected(self):
  with self.assertRaises(ValueError):instant('2027-01-04T09:00:00')
 def test_ambiguous_and_nonexistent_boundaries(self):
  for value in [datetime(2026,11,1,1,30),datetime(2026,3,8,2,30)]:
   with self.subTest(value=value),self.assertRaises(ValueError):wall(value,zone('America/New_York'))
 def test_missing_zone_rejected(self):
  with self.assertRaises(ValueError):parse(self.html.replace('data-zone="America/New_York"',''),'https://example.test','x')
 def test_duplicate_day_rejected(self):
  with self.assertRaises(ValueError):parse(self.html.replace('</section>','<div data-weekday="0" data-state="closed"></div></section>'),'https://example.test','x')
 def test_equal_endpoints_not_24_hours(self):
  with self.assertRaises(ValueError):parse(self.html.replace('09:00-17:00','09:00-09:00'),'https://example.test','x')
 def test_exception_open_replaces_carry(self):
  self.s['exceptions']['2027-01-04']={'state':'open','windows':[['12:00','13:00']]};self.assertEqual(resolve(self.s,'2027-01-04T14:00:00Z')['status'],'closed')
 def test_output_not_overwritten(self):
  with tempfile.TemporaryDirectory() as d:
   out=Path(d)/'out';run(ROOT/'fixtures/manifest.json',ROOT/'fixtures/queries.json',out)
   with self.assertRaises(FileExistsError):run(ROOT/'fixtures/manifest.json',ROOT/'fixtures/queries.json',out)
if __name__=='__main__':unittest.main()
