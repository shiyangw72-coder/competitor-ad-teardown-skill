"""Offline regression tests for v3.12.0 official APIs, licensed open datasets and host imports."""
import argparse
from contextlib import redirect_stdout
from datetime import date
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import discover
import egress
import handoff
import lookup
import market
import official_apis
import resources

FAKE_META_TOKEN = "EAAG_SYNTHETIC_TEST_TOKEN_DO_NOT_LEAK_98765"
FAKE_TT_TOKEN = "TT_SYNTHETIC_TEST_TOKEN_DO_NOT_LEAK_12345"


def _meta_item(aid, brand="Example UK Dress", body="Tailored linen dress for autumn wear",
               platforms=("facebook",), stop_time=None, start_time="2026-10-01T00:00:00+0000"):
    item = {
        "id": str(aid),
        "page_id": "1122334455",
        "page_name": brand,
        "ad_delivery_start_time": start_time,
        "ad_creative_bodies": [body],
        "ad_creative_link_titles": ["Autumn Dress Collection"],
        "publisher_platforms": list(platforms),
        "languages": ["en"],
    }
    if stop_time:
        item["ad_delivery_stop_time"] = stop_time
    return item


def _snap_entry(aid, brand="Example DE Apparel", headline="New midi dress collection for winter",
                impressions_map=None, status="ACTIVE"):
    if impressions_map is None:
        impressions_map = {"de": 12000, "fr": 0}
    return {
        "sub_request_status": "SUCCESS",
        "ad_preview": {
            "id": aid,
            "paying_advertiser_name": brand,
            "profile_name": brand,
            "headline": headline,
            "status": status,
            "start_date": "2026-10-01T00:00:00.000Z",
            "impressions_total": sum(impressions_map.values()),
            "impressions_map": impressions_map,
            "call_to_action": "SHOP NOW",
        },
    }


def _tt_item(aid, brand="Example Dress Studio", caption="Lightweight summer dress in new shades",
             status="active"):
    return {
        "ad": {
            "id": str(aid),
            "caption": caption,
            "status": status,
            "first_shown_date": "20261001",
            "last_shown_date": "20261115",
        },
        "advertiser": {
            "business_id": "99887766",
            "business_name": brand,
        },
    }


class OfficialAPIsUnit(unittest.TestCase):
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

    def test_egress_allowlist_includes_official_hosts(self):
        for host in (official_apis.META_HOST, official_apis.SNAP_HOST, official_apis.TIKTOK_API_HOST):
            self.assertIn(host, egress.HOSTS)

    def test_meta_official_gb_pagination_dedupe_filter_and_redaction(self):
        calls = []

        def fake_get(host, path, *, method="GET", body=None, headers=None, proxy=None, timeout=25, secrets=()):
            self.assertEqual(host, official_apis.META_HOST)
            self.assertEqual(method, "GET")
            self.assertEqual(headers["Authorization"], "Bearer " + FAKE_META_TOKEN)
            calls.append(path)
            q = parse_qs(urlsplit(path).query)
            self.assertEqual(q["ad_reached_countries"], ['["GB"]'])
            self.assertEqual(q["ad_type"], ["ALL"])
            if "after" not in q:
                return {
                    "data": [
                        _meta_item(1000000001, "Brand A", "Classic wool dress in London", ("facebook", "instagram")),
                        _meta_item(1000000002, "IG Only Brand", "Evening dress for parties", ("instagram",)),
                        _meta_item(1000000003, "Stopped Brand", "Pleated dress archived", ("facebook",),
                                   stop_time="2026-10-20T00:00:00+0000"),
                    ],
                    "paging": {
                        "cursors": {"after": "CUR_PAGE_2"},
                        "next": "https://graph.facebook.com/v22.0/ads_archive?after=CUR_PAGE_2",
                    },
                }
            # Page 2 repeats ID 1000000001 (must dedupe) and adds a new ad.
            return {
                "data": [
                    _meta_item(1000000001, "Brand A", "Classic wool dress in London", ("facebook",)),
                    _meta_item(1000000004, "Brand B", "Floral midi dress for weekend", ("facebook",)),
                ],
                "paging": {},
            }

        out = self.base / "meta-gb"
        with patch.dict(os.environ, {"META_AD_LIBRARY_TOKEN": FAKE_META_TOKEN}, clear=False), \
             patch.object(official_apis, "_request_json", side_effect=fake_get), \
             patch("inspect_assets.fetch", side_effect=AssertionError("third-party fetch forbidden")):
            code, _ = self._run_lookup(
                "--country", "GB", "--term", "dress", "--platform", "facebook",
                "--official-only", "--limit", "4", "--out", out,
            )
        self.assertEqual(code, 0)
        self.assertGreaterEqual(len(calls), 2)
        matches = json.loads((out / "matches.json").read_text(encoding="utf-8"))
        self.assertEqual([r["archive_id"] for r in matches], ["1000000001", "1000000003", "1000000004"])
        self.assertTrue(matches[0]["is_active"])
        self.assertFalse(matches[1]["is_active"])
        for row in matches:
            self.assertEqual(row["provider"], "meta_official_api")
            self.assertEqual(row["country_basis"], "official_api")
            self.assertEqual(row["source_type"], "api")
            self.assertTrue(handoff.official(row))
        status = json.loads((out / "status.json").read_text(encoding="utf-8"))
        self.assertTrue(status["capabilities"]["api_used"])
        self.assertEqual(status["counts"]["facebook"]["official"], 3)
        self.assertEqual(status["counts"]["facebook"]["official_api"], 3)
        sel = market.selection(out, [1, 2, 3])
        self.assertEqual(len(sel["peers"]), 3)
        # Ensure token never leaked to any output artifact.
        for name in ("status.json", "diagnostic.json", "matches.json", "ads.json", "NEXT.md"):
            content = (out / name).read_text(encoding="utf-8")
            self.assertNotIn(FAKE_META_TOKEN, content)

    def test_meta_official_us_commercial_guard(self):
        out = self.base / "meta-us"
        with patch.dict(os.environ, {"META_AD_LIBRARY_TOKEN": FAKE_META_TOKEN}, clear=False), \
             patch.object(official_apis, "_request_json", side_effect=AssertionError("US commercial must not call Meta API")), \
             patch("inspect_assets.fetch", side_effect=AssertionError("third-party fetch forbidden")):
            code, _ = self._run_lookup(
                "--country", "US", "--term", "willow basket", "--platform", "facebook",
                "--official-only", "--out", out,
            )
        self.assertEqual(code, 2)
        status = json.loads((out / "status.json").read_text(encoding="utf-8"))
        self.assertFalse(status["official_coverage"]["meta_commercial_api_supported"])
        self.assertIn("meta_official_commercial_unsupported_country",
                      status["official_coverage"].get("runtime_codes", []))
        self.assertIn("官方公开 API 覆盖说明", (out / "NEXT.md").read_text(encoding="utf-8"))
        self.assertNotIn(FAKE_META_TOKEN, (out / "diagnostic.json").read_text(encoding="utf-8"))

    def test_meta_token_redaction_on_error(self):
        with self.assertRaises(ValueError) as ctx:
            raise ValueError(official_apis._safe_error("bad header " + FAKE_META_TOKEN, (FAKE_META_TOKEN,)))
        self.assertNotIn(FAKE_META_TOKEN, str(ctx.exception))
        with self.assertRaises(ValueError):
            official_apis._assert_redacted({"msg": FAKE_META_TOKEN}, (FAKE_META_TOKEN,))

    def test_snapchat_keyless_official_isolation(self):
        def fake_snap(host, path, *, method="GET", body=None, headers=None, proxy=None, timeout=25, secrets=()):
            self.assertEqual(host, official_apis.SNAP_HOST)
            self.assertEqual(method, "POST")
            self.assertNotIn("cursor", body)
            if "cursor=" not in path:
                return {
                    "request_status": "SUCCESS",
                    "paging": {"next_link": "https://adsapi.snapchat.com/v1/ads_library/ads/search?cursor=SNAP_P2"},
                    "ad_previews": [
                        _snap_entry("snap-ad-0001", "DressCo DE", "Summer dress collection", {"de": 12000, "fr": 0}),
                        _snap_entry("snap-ad-0002", "ZeroImpressions", "Summer dress FR only", {"de": 0, "fr": 5000}),
                    ],
                }
            return {
                "request_status": "SUCCESS",
                "paging": {},
                "ad_previews": [
                    _snap_entry("snap-ad-0003", "DressCo DE Two", "Evening dress offer", {"de": 8000, "fr": 0}),
                ],
            }

        out = self.base / "snap-de"
        with patch.object(official_apis, "_request_json", side_effect=fake_snap), \
             patch("inspect_assets.fetch", side_effect=AssertionError("unexpected fetch")):
            code, _ = self._run_lookup(
                "--country", "DE", "--term", "dress", "--platform", "snapchat",
                "--official-only", "--limit", "4", "--out", out,
            )
        self.assertEqual(code, 0)
        status = json.loads((out / "status.json").read_text(encoding="utf-8"))
        self.assertEqual(list(status["counts"]), ["snapchat"])
        self.assertEqual(status["counts"]["snapchat"]["official_api"], 2)
        matches = json.loads((out / "matches.json").read_text(encoding="utf-8"))
        self.assertEqual([r["archive_id"] for r in matches], ["snap-ad-0001", "snap-ad-0003"])
        for row in matches:
            self.assertEqual(row["platform"], "snapchat")
            self.assertTrue(handoff.official(row))

    def test_snapchat_gb_us_regional_guard(self):
        for cc in ("GB", "US"):
            out = self.base / ("snap-guard-" + cc.lower())
            with patch.object(official_apis, "_request_json", side_effect=AssertionError(f"{cc} must not call Snap API")), \
                 patch("inspect_assets.fetch", side_effect=AssertionError("unexpected fetch")):
                code, _ = self._run_lookup(
                    "--country", cc, "--term", "dress", "--platform", "snapchat",
                    "--official-only", "--out", out,
                )
            self.assertEqual(code, 2)
            st = json.loads((out / "status.json").read_text(encoding="utf-8"))
            self.assertFalse(st["official_coverage"]["snapchat_commercial_api_supported"])
            self.assertIn("snapchat_official_commercial_unsupported_country",
                          st["official_coverage"].get("runtime_codes", []))

    def test_tiktok_commercial_api_eea_and_us_guard(self):
        def fake_tt(host, path, *, method="GET", body=None, headers=None, proxy=None, timeout=25, secrets=()):
            self.assertEqual(host, official_apis.TIKTOK_API_HOST)
            self.assertEqual(headers["Authorization"], "Bearer " + FAKE_TT_TOKEN)
            return {
                "error": {"code": "ok"},
                "data": {
                    "has_more": False,
                    "ads": [_tt_item(740000000123456, "Dress Studio", "New linen dress arrivals")],
                },
            }

        out_de = self.base / "tt-de"
        with patch.dict(os.environ, {"TIKTOK_COMMERCIAL_TOKEN": FAKE_TT_TOKEN}, clear=False), \
             patch.object(official_apis, "_request_json", side_effect=fake_tt), \
             patch("inspect_assets.fetch", side_effect=AssertionError("unexpected fetch")):
            code, _ = self._run_lookup(
                "--country", "DE", "--term", "dress", "--platform", "tiktok",
                "--official-only", "--limit", "2", "--out", out_de,
            )
        self.assertEqual(code, 0)
        matches = json.loads((out_de / "matches.json").read_text(encoding="utf-8"))
        self.assertEqual(len(matches), 1)
        self.assertTrue(handoff.official(matches[0]))
        self.assertNotIn(FAKE_TT_TOKEN, (out_de / "status.json").read_text(encoding="utf-8"))

        out_us = self.base / "tt-us"
        with patch.dict(os.environ, {"TIKTOK_COMMERCIAL_TOKEN": FAKE_TT_TOKEN}, clear=False), \
             patch.object(official_apis, "_request_json", side_effect=AssertionError("US must not call TikTok Commercial API")), \
             patch("inspect_assets.fetch", side_effect=AssertionError("unexpected fetch")):
            code_us, _ = self._run_lookup(
                "--country", "US", "--term", "dress", "--platform", "tiktok",
                "--official-only", "--out", out_us,
            )
        self.assertEqual(code_us, 2)
        st_us = json.loads((out_us / "status.json").read_text(encoding="utf-8"))
        self.assertIn("tiktok_official_commercial_unsupported_country",
                      st_us["official_coverage"].get("runtime_codes", []))

    def test_official_only_with_goal_fills_40_without_third_party(self):
        def fake_meta(host, path, *, method="GET", body=None, headers=None, proxy=None, timeout=25, secrets=()):
            q = parse_qs(urlsplit(path).query)
            if "after" not in q:
                items = [_meta_item(2000000000 + i, f"UK Shop {i}", f"Women's dress style {i}", ("facebook",))
                         for i in range(25)]
                return {"data": items, "paging": {"cursors": {"after": "PAGE2"}, "next": "https://graph.facebook.com/next"}}
            items = [_meta_item(2000000025 + i, f"UK Shop {25+i}", f"Women's dress style {25+i}", ("facebook",))
                     for i in range(20)]
            return {"data": items, "paging": {}}

        out = self.base / "goal-official"
        with patch.dict(os.environ, {"META_AD_LIBRARY_TOKEN": FAKE_META_TOKEN}, clear=False), \
             patch.object(official_apis, "_request_json", side_effect=fake_meta), \
             patch("inspect_assets.fetch", side_effect=AssertionError("must never hit third-party HTML")):
            code, _ = self._run_lookup(
                "--country", "GB", "--term", "dress", "--platform", "facebook",
                "--official-only", "--goal", "40", "--out", out,
            )
        self.assertEqual(code, 0)
        st = json.loads((out / "status.json").read_text(encoding="utf-8"))
        self.assertTrue(st["volume"]["met"])
        self.assertEqual(st["counts"]["facebook"]["official_api"], 40)
        self.assertTrue(all(c["host"] == official_apis.META_HOST for c in st["checks"]))

    def test_open_dataset_license_allowlist_and_isolation(self):
        good = self.base / "open.jsonl"
        good.write_text(
            json.dumps({"_meta": {"license": "CC-BY-4.0"}}) + "\n"
            + json.dumps({
                "id": "OD-1", "platform": "facebook", "country": "US",
                "publisher": "Artisan Basketry", "body": "Handwoven willow basket for home storage",
                "source_url": "https://example.org/open/1",
            }) + "\n"
            + json.dumps({
                "id": "OD-2", "platform": "facebook", "country": "DE",
                "publisher": "DE Basket", "body": "Handwoven willow basket DE",
            }) + "\n",
            encoding="utf-8",
        )
        out = self.base / "with-open"
        with patch("inspect_assets.fetch", side_effect=AssertionError("unexpected fetch")):
            code, _ = self._run_lookup(
                "--country", "US", "--term", "willow basket", "--platform", "facebook",
                "--official-only", "--open-dataset", good, "--out", out,
            )
        self.assertEqual(code, 2)
        status = json.loads((out / "status.json").read_text(encoding="utf-8"))
        # Open dataset must NOT inflate official/verified candidate counts!
        self.assertEqual(status["counts"]["facebook"]["matches"], 0)
        leads = json.loads((out / "leads.json").read_text(encoding="utf-8"))
        self.assertEqual(len(leads), 1)
        self.assertEqual(leads[0]["source_type"], "historical_open_data")
        self.assertTrue(leads[0]["reference_only"])
        self.assertEqual(leads[0]["license"], "CC-BY-4.0")

        bad = self.base / "unlicensed.jsonl"
        bad.write_text(json.dumps({
            "id": "BAD-1", "platform": "facebook", "country": "US",
            "publisher": "X", "body": "willow basket",
        }) + "\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            official_apis.load_open_dataset(bad, "US", ["facebook"], {"terms": ["willow basket"], "exclude": [], "require": []})

    def test_discover_google_and_linkedin_visible_imports(self):
        today = date.today().isoformat()
        g_file = self.base / "google.json"
        g_file.write_text(json.dumps([
            {
                "id": "CR123456789",
                "url": "https://adstransparency.google.com/advertiser/AR999888777/creative/CR123456789",
                "observed_at": today,
                "country": "US",
                "publisher": "Wicker Craft Co",
                "body": "Shop handcrafted willow basket sets for storage.",
            },
            {
                "id": "CR999",
                "url": "https://evil.example/advertiser/AR1/creative/CR999",
                "observed_at": today,
                "country": "US",
                "publisher": "Bad",
                "body": "willow basket",
            },
        ]), encoding="utf-8")
        l_file = self.base / "linkedin.json"
        l_file.write_text(json.dumps([
            {
                "id": "987654321",
                "url": "https://www.linkedin.com/ad-library/detail/987654321",
                "observed_at": today,
                "country": "US",
                "publisher": "Wholesale Basket Inc",
                "body": "Bulk willow basket supply for retail buyers.",
            }
        ]), encoding="utf-8")
        p = argparse.ArgumentParser()
        discover.commands(p.add_subparsers())
        out = self.base / "find-us"
        args = p.parse_args([
            "find", "--term", "willow basket", "--country", "US",
            "--google", str(g_file), "--linkedin", str(l_file), "--out", str(out),
        ])
        with redirect_stdout(io.StringIO()):
            discover.run(args)
        st = json.loads((out / "status.json").read_text(encoding="utf-8"))
        self.assertEqual(st["counts"]["google"], 1)
        self.assertEqual(st["counts"]["linkedin"], 1)
        self.assertEqual(st["counts"]["facebook"], 0)
        self.assertEqual(st["counts"]["tiktok"], 0)

    def test_no_secrets_in_runtime_files(self):
        secret_patterns = [
            re.compile(r"\bEAAG[A-Za-z0-9]{20,}\b"),
            re.compile(r"\bsk-[A-Za-z0-9]{20,}\b"),
            re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
            re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"),
        ]
        for rel in resources.FILES:
            text = (ROOT / rel).read_text(encoding="utf-8", errors="ignore")
            for pat in secret_patterns:
                self.assertIsNone(pat.search(text), f"Possible secret in {rel}")


if __name__ == "__main__":
    unittest.main()
