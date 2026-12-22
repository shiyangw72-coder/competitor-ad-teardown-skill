"""Offline compatibility and safeguards. Public integration is a separate opt-in test."""
import contextlib
from datetime import date
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import research
import normalize_ads as n
import inspect_assets as assets
import teardown
import sources

DAY=date(2026,12,22)
URL="https://ads.tiktok.com/business/creativecenter/topads/1234567891011121314/pc/en"
HTML=b"""<head><title>ignored</title></head><h2>About this ad</h2>
<div>Region</div><span>Sweden</span><div>Industry</div><span>Education</span>
<div>Brand name</div><span>School</span><span>Landing Page</span>
<a href="https://school.example/course">https://school.example/course</a>
<script>Ad caption</script><div>Ad caption</div><b>Explore the course.</b><div>Ad performance</div>"""

class Compatibility(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.base=Path(t.name)
        self.data=ROOT/"tests/market_rows.json"
        self.out=self.base/"out"
        stack=contextlib.redirect_stdout(io.StringIO())
        stack.__enter__()
        self.addCleanup(stack.__exit__,None,None,None)

    def simple(self,x):
        path=self.base/"input.json"
        n.write_json(path,x)
        teardown.analyze([path],self.out,DAY,quick=True)
        return research.read(self.out/"stats.json")["raw_markets"]

    def test_quick_only_two_files(self):
        with patch.object(research,"prepare",side_effect=AssertionError):
            teardown.analyze([self.data],self.out,DAY,quick=True)
        self.assertEqual(sorted(f.name for f in self.out.iterdir()),["stats.json","summary.md"])
        self.assertEqual([m["median"] for m in research.read(self.out/"stats.json")["raw_markets"]],[79,39.5])

    def test_old_snapshot(self):
        run=self.base/"old"
        teardown.analyze([self.data],run,DAY)
        d=research.read(run/"snapshot.json")
        d.update(version="3.3.4")
        d.pop("raw_markets")
        self.assertEqual([m["median"] for m in self.simple(d)],[79,39.5])

    def test_quick_separate_from_review(self):
        teardown.analyze([self.data],self.out,DAY,profile={"include":["cestas"]})
        snap=research.read(self.out/"snapshot.json")
        self.assertEqual(sum(m["active"] for m in snap["raw_markets"]),4)
        self.assertFalse(any(m["direct_active"] for m in snap["verified_markets"]))
        self.assertIn("39.5",(self.out/"summary.md").read_text(encoding="utf8"))

    def test_missing_date_preserve_file_days(self):
        result=self.simple([dict(id=1,days_running=20.0),dict(id=2,days_running="60")])[0]
        self.assertEqual(result["file_median"],40)
        self.assertEqual(result["unknown"],2)
        self.assertIsNone(result["median"])

    def test_original_csv(self):
        p=self.base/"advert.csv"
        p.write_text("publisher,body,days_running\nAlpha,Course,350\nBeta,Clinic,286\n",encoding="utf-8-sig")
        teardown.analyze([p],self.out,DAY,quick=True)
        self.assertEqual(research.read(self.out/"stats.json")["raw_markets"][0]["file_median"],318)

    def test_catalog_not_in_old_median(self):
        m=self.simple([dict(id=1,days_running=50),dict(id=2,days_running=90,is_catalog=True)])[0]
        self.assertEqual((m["catalog"],m["file_median"]),(1,50))

    def test_unknown_does_not_become_current(self):
        m=self.simple([dict(id=1,start_date="2026-10-01",is_active=True)])[0]
        self.assertEqual((m["active"],m["missing_observed"],m["median"]),(1,1,None))

    def test_no_failed_query_as_empty(self):
        with self.assertRaises(ValueError):
            self.simple(dict(data=[],query_log=[dict(status="failed",keyword="empty")]))
        self.assertFalse(self.out.exists())

    def test_demo_snapshot_rejected(self):
        with self.assertRaises(ValueError):
            self.simple(dict(observations=[],families=[],demo=True))

    def test_older_cutoff_keeps_observed_age(self):
        m=self.simple([dict(id=1,is_active=True,start_date="2026-02-01",observed_at="2026-02-12")])[0]
        self.assertEqual(m["median"],11)

    def test_partial_sample_disclosed(self):
        self.simple(dict(truncated=True,data=[dict(id=1)]))
        self.assertIn("截断",(self.out/"summary.md").read_text(encoding="utf8"))

    def test_live_parser_not_verified_by_default(self):
        with patch.object(assets,"fetch",return_value=(HTML,URL)) as get:
            row=sources.public_card(URL+"?rid=abc")
            self.assertEqual(get.call_args[0][0],URL)
        self.assertEqual(row["body"],"Explore the course.")
        self.assertFalse(row["source_checked"])
        self.assertEqual(row["link_url"],"https://school.example/course")
        self.assertIsNone(row["is_active"])

    def test_live_redirect_mismatch(self):
        with patch.object(assets,"fetch",return_value=(HTML,URL.replace("123","456"))):
            with self.assertRaises(ValueError):
                sources.public_card(URL)

    def test_live_login_wall(self):
        with patch.object(assets,"fetch",return_value=(b"sign in",URL)):
            with self.assertRaises(ValueError):
                sources.public_card(URL)

    def test_reject_proxy_unlisted(self):
        for url in ["https://unlisted.org","https://127.0.0.1","https://localhost","https://hr.internal"]:
            with self.assertRaises(ValueError):
                assets.endpoint(url,["public.org","127.0.0.1","localhost","hr.internal"])

    def test_trim_connector(self):
        line="Our new spring workshop makes building paper kits easy with detailed instructions and model patterns."
        self.assertTrue(n.excerpt(line).endswith("easy"))

if __name__=="__main__":
    unittest.main()

