"""Offline regression tests for v3.13.0 default 4-channel relay lookup."""
import argparse
from contextlib import redirect_stdout
from datetime import date
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import handoff
import lookup
import market
import official_apis
import relay
import scavio

FAKE_META_TOKEN = "EAAG_RELAY_SYNTHETIC_TOKEN_0001"
FAKE_SCAVIO_KEY = "SCV_RELAY_SYNTHETIC_KEY_99999"


def _meta_ad(aid, brand="UK Dress Co", body="Tailored linen dress"):
    return {
        "id": str(aid),
        "page_id": "1001",
        "page_name": brand,
        "ad_delivery_start_time": "2026-10-01T00:00:00+0000",
        "ad_creative_bodies": [body],
        "publisher_platforms": ["facebook"],
        "languages": ["en"],
    }


def _fb_card(aid, publisher="Artisan Basket Co", body="Handwoven wicker basket for home storage",
             cc="US", observed_at=None, url=None, start_date="2026-10-15"):
    return {
        "platform": "facebook",
        "id": str(aid),
        "url": url or f"https://www.facebook.com/ads/library/?active_status=active&ad_type=all&country={cc}&q=wicker+basket&publisher_platforms%5B0%5D=facebook",
        "observed_at": observed_at or date.today().isoformat(),
        "country_seen": cc,
        "publisher": publisher,
        "body": body,
        "start_date": start_date,
        "cta": "Shop now",
    }


class FourChannelRelay(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.parser = argparse.ArgumentParser()
        lookup.commands(self.parser.add_subparsers())
        s = patch("lookup.time.sleep")
        s.start()
        self.addCleanup(s.stop)

    def _run_lookup(self, *args):
        parsed = self.parser.parse_args(["lookup", *map(str, args)])
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = lookup.run(parsed)
        return code, buf.getvalue()

    def test_ch1_meets_goal_stops_early(self):
        def fake_meta(host, path, *, method="GET", body=None, headers=None, proxy=None, timeout=25, secrets=()):
            items = [_meta_ad(3000000000 + i, f"UK Shop {i}", f"Women's dress collection #{i}") for i in range(25)]
            if "after=" not in path:
                return {"data": items, "paging": {"cursors": {"after": "P2"}, "next": "https://graph.facebook.com/next"}}
            return {
                "data": [_meta_ad(3000000025 + i, f"UK Shop {25+i}", f"Women's dress collection #{25+i}") for i in range(10)],
                "paging": {},
            }

        browser_file = self.base / "unused_browser.json"
        browser_file.write_text(json.dumps([_fb_card(9999999991, "Ignored", "dress", cc="GB")]), encoding="utf-8")
        out = self.base / "ch1-stop"
        with patch.dict(os.environ, {"META_AD_LIBRARY_TOKEN": FAKE_META_TOKEN}, clear=False), \
             patch.object(official_apis, "_request_json", side_effect=fake_meta), \
             patch("volume.run", side_effect=AssertionError("Channel 2 must be skipped")), \
             patch.object(scavio, "collect", side_effect=AssertionError("Channel 4 must be skipped")):
            code, _ = self._run_lookup(
                "--country", "GB", "--term", "dress", "--platform", "facebook",
                "--goal", "30", "--browser-import", browser_file, "--out", out,
            )
        self.assertEqual(code, 0)
        st = json.loads((out / "status.json").read_text(encoding="utf-8"))
        r = st["relay"]
        self.assertTrue(r["goal_met"])
        self.assertEqual(r["stopped_at"], "official_api")
        self.assertEqual(r["total_unique"], 30)
        self.assertEqual([c["channel"] for c in r["channels"]], list(relay.ORDER))
        self.assertEqual(r["channels"][0]["added"], 30)
        for ch in r["channels"][1:]:
            self.assertEqual(ch["status"], "skipped")
            self.assertEqual(ch["added"], 0)
            self.assertEqual(ch["reason"], "goal_met_earlier")

    def test_ch1_to_ch2_to_ch3_merge_dedupe_and_stop(self):
        # Channel 1 unsupported for US; Channel 2 returns 20 ads (10 overlapping IDs/copy with Channel 3);
        # Channel 3 provides 20 cards (10 dupes + 10 net-new) -> total exactly 30, stops before Scavio!
        def fake_volume(req, a, platforms, cfg, progress, rows, ideas, hints):
            for i in range(20):
                aid = str(4000000000 + i)
                uuid_key = "00000000-0000-0000-0000-" + f"{i:012d}"
                rows.append(market.row(
                    "facebook", "ad_repository", uuid_key,
                    "https://www.adsrepository.com/ads/" + uuid_key,
                    f"Basket Seller {i}", f"Classic wicker basket style {i}", "US", "seen", cfg["terms"],
                    id=aid,
                ))
            return rows, [], []

        cards = []
        # 10 overlapping IDs with Channel 2
        for i in range(10):
            cards.append(_fb_card(4000000000 + i, f"Basket Seller {i}", f"Classic wicker basket style {i}"))
        # 15 unique new cards (only 10 should be taken to stop at goal=30!)
        for i in range(15):
            cards.append(_fb_card(5000000000 + i, f"Browser Brand {i}", f"Handcrafted wicker basket offer {i}"))
        browser_file = self.base / "us_cards.json"
        browser_file.write_text(json.dumps(cards), encoding="utf-8")

        out = self.base / "relay-3"
        with patch.dict(os.environ, {"META_AD_LIBRARY_TOKEN": FAKE_META_TOKEN}, clear=False), \
             patch("volume.run", side_effect=fake_volume), \
             patch("market.media", return_value=[]), \
             patch.object(scavio, "collect", side_effect=AssertionError("Channel 4 must be skipped")):
            code, _ = self._run_lookup(
                "--country", "US", "--term", "wicker basket", "--platform", "facebook",
                "--goal", "30", "--browser-import", browser_file, "--out", out,
            )
        self.assertEqual(code, 0)
        st = json.loads((out / "status.json").read_text(encoding="utf-8"))
        r = st["relay"]
        self.assertTrue(r["goal_met"])
        self.assertEqual(r["stopped_at"], "host_browser")
        self.assertEqual(r["total_unique"], 30)
        self.assertEqual(r["channels"][0]["added"], 0)
        self.assertEqual(r["channels"][0]["reason"], "meta_official_commercial_unsupported_country")
        self.assertEqual(r["channels"][1]["added"], 20)
        self.assertEqual(r["channels"][2]["added"], 10)
        self.assertEqual(r["channels"][2]["duplicates_dropped"], 10)
        self.assertEqual(r["channels"][3]["status"], "skipped")
        self.assertEqual(r["channels"][3]["reason"], "goal_met_earlier")
        # Confirm-market & handoff accept mixed channel records.
        sel = market.selection(out, list(range(1, 31)))
        self.assertEqual(len(sel["peers"]), 30)
        self.assertTrue(sel["goal_met"])
        for row in sel["peers"]:
            self.assertFalse(handoff.official(row))

    def test_ch4_stops_and_prompts_without_calling_scavio(self):
        cards = [_fb_card(6000000000 + i, f"Shop {i}", f"Wicker basket #{i}") for i in range(5)]
        browser_file = self.base / "five_cards.json"
        browser_file.write_text(json.dumps(cards), encoding="utf-8")
        out = self.base / "await-scavio"
        with patch("volume.run", side_effect=lambda req, a, pl, cfg, pr, rows, id_, hi: (rows, [], [])), \
             patch("market.media", return_value=[]), \
             patch.object(scavio, "collect", side_effect=AssertionError("Scavio must never run unapproved")):
            code, _ = self._run_lookup(
                "--country", "US", "--term", "wicker basket", "--platform", "facebook",
                "--goal", "30", "--browser-import", browser_file, "--out", out,
            )
        self.assertEqual(code, 2)
        st = json.loads((out / "status.json").read_text(encoding="utf-8"))
        self.assertIn("AWAITING_SCAVIO_APPROVAL", st["reason_codes"])
        ch4 = st["relay"]["channels"][3]
        self.assertEqual(ch4["status"], "awaiting_user_approval")
        self.assertEqual(ch4["deficit"], 25)
        self.assertEqual(ch4["estimated_credits"], 2)
        self.assertEqual(ch4["credit_rate"], "1 积分/次")
        md = (out / "NEXT.md").read_text(encoding="utf-8")
        self.assertIn("多渠道接力明细", md)
        self.assertIn("Scavio 待用户确认", md)
        self.assertIn("预计消耗 2 积分", md)

    def test_ch4_approved_runs_bounded_and_redacts_key(self):
        called_args = []

        def fake_scavio(mode, value, cc, status, limit, token, **kw):
            called_args.append((mode, value, cc, status, limit))
            data = [
                {
                    "ad_archive_id": str(7000000000 + i),
                    "page_name": f"Scavio Basket {i}",
                    "body": f"Premium wicker basket model {i}",
                    "is_active": True,
                }
                for i in range(25)
            ]
            # Include one duplicate ID from channel 3
            data.insert(0, {
                "ad_archive_id": "6000000000",
                "page_name": "Shop 0",
                "body": "Wicker basket #0",
                "is_active": True,
            })
            return {"cost": 2, "data": data}

        cards = [_fb_card(6000000000 + i, f"Shop {i}", f"Wicker basket #{i}") for i in range(5)]
        browser_file = self.base / "five_cards2.json"
        browser_file.write_text(json.dumps(cards), encoding="utf-8")
        out = self.base / "scavio-ok"
        with patch.dict(os.environ, {"SCAVIO_API_KEY": FAKE_SCAVIO_KEY}, clear=False), \
             patch("volume.run", side_effect=lambda req, a, pl, cfg, pr, rows, id_, hi: (rows, [], [])), \
             patch("market.media", return_value=[]), \
             patch.object(scavio, "collect", side_effect=fake_scavio):
            code, _ = self._run_lookup(
                "--country", "US", "--term", "wicker basket", "--platform", "facebook",
                "--goal", "30", "--browser-import", browser_file,
                "--scavio-approved", "--scavio-max-credits", "2", "--out", out,
            )
        self.assertEqual(code, 0)
        self.assertEqual(len(called_args), 1)
        self.assertEqual(called_args[0][4], 2)
        st = json.loads((out / "status.json").read_text(encoding="utf-8"))
        self.assertTrue(st["relay"]["goal_met"])
        self.assertEqual(st["relay"]["stopped_at"], "scavio")
        self.assertEqual(st["relay"]["channels"][3]["added"], 25)
        self.assertEqual(st["relay"]["channels"][3]["duplicates_dropped"], 1)
        self.assertEqual(st["relay"]["channels"][3]["credits_used"], 2)
        for name in ("status.json", "diagnostic.json", "matches.json", "NEXT.md"):
            self.assertNotIn(FAKE_SCAVIO_KEY, (out / name).read_text(encoding="utf-8"))

    def test_scavio_max_credits_without_approval_rejected(self):
        out = self.base / "reject"
        with self.assertRaises(ValueError):
            self._run_lookup(
                "--country", "US", "--term", "wicker basket", "--platform", "facebook",
                "--goal", "30", "--scavio-max-credits", "2", "--out", out,
            )

    def test_browser_import_validation(self):
        cfg = {"terms": ["wicker basket"], "exclude": ["basketball"], "require": []}
        bad_cases = [
            _fb_card(1234567, url="https://evil.example/ads/library?country=US&active_status=active&ad_type=all"),
            _fb_card(1234567, cc="GB"),
            _fb_card("notdigits"),
            _fb_card(1234567, observed_at="2020-01-01"),
            _fb_card(1234567, start_date="2099-01-01"),
        ]
        for idx, bad in enumerate(bad_cases):
            p = self.base / f"bad_{idx}.json"
            p.write_text(json.dumps([bad]), encoding="utf-8")
            with self.assertRaises(ValueError):
                relay.load_browser_import(p, "US", ["facebook"], cfg)
        # Valid + excluded card
        mixed = self.base / "mixed.json"
        mixed.write_text(json.dumps([
            _fb_card(8000000001, "Valid Basket", "Nice wicker basket"),
            _fb_card(8000000002, "Excluded", "wicker basket basketball game"),
        ]), encoding="utf-8")
        kept, filtered = relay.load_browser_import(mixed, "US", ["facebook"], cfg)
        self.assertEqual(len(kept), 1)
        self.assertEqual(filtered, 1)


if __name__ == "__main__":
    unittest.main()
