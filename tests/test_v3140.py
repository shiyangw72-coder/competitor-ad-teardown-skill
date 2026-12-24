"""Offline regression tests for v3.14.0: --from-relay, multi-import, prepare-browser, insights board, doctor & docs."""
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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import handoff
import insights
import lookup
import market
import official_apis
import relay
import teardown


def _fb_card(aid, publisher="Craft Basket Co", body="Looking for a handwoven wicker basket? Free shipping!",
             start_date="2026-08-01", cta="Shop Now", cc="US"):
    return {
        "platform": "facebook",
        "id": str(aid),
        "observed_at": date.today().isoformat(),
        "country_seen": cc,
        "publisher": publisher,
        "body": body,
        "start_date": start_date,
        "cta": cta,
        "url": f"https://www.facebook.com/ads/library/?active_status=active&ad_type=all&country={cc}&q=wicker+basket&publisher_platforms%5B0%5D=facebook",
    }


class V3140Capabilities(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.parser = argparse.ArgumentParser()
        subs = self.parser.add_subparsers()
        lookup.commands(subs)
        s = patch("lookup.time.sleep")
        s.start()
        self.addCleanup(s.stop)

    def _run_lookup(self, *args):
        parsed = self.parser.parse_args(["lookup", *map(str, args)])
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = lookup.run(parsed)
        return code, buf.getvalue()

    def test_from_relay_skips_ch1_ch2_and_rejects_tamper(self):
        run1 = self.base / "run1"
        with patch("volume.run", side_effect=lambda req, a, pl, cfg, pr, rows, id_, hi: (rows, [], [])), \
             patch("market.media", return_value=[]):
            code1, _ = self._run_lookup(
                "--country", "US", "--term", "wicker basket", "--platform", "facebook",
                "--goal", "30", "--out", run1,
            )
        self.assertEqual(code1, 2)

        f1 = self.base / "batch1.json"
        f2 = self.base / "batch2.json"
        f1.write_text(json.dumps([_fb_card(8100000001, "Alpha Baskets", "Handwoven wicker basket for laundry")]), encoding="utf-8")
        f2.write_text(json.dumps([
            _fb_card(8100000001, "Alpha Baskets", "Handwoven wicker basket for laundry"),  # dupe across files
            _fb_card(8100000002, "Beta Baskets", "Tired of messy counters? Try our wicker basket!"),
        ]), encoding="utf-8")

        run2 = self.base / "run2"
        with patch("official_apis.collect", side_effect=AssertionError("Ch1 must NOT re-run")), \
             patch("volume.run", side_effect=AssertionError("Ch2 must NOT re-run")), \
             patch("market.media", side_effect=AssertionError("Ch2 media must NOT re-run")):
            code2, _ = self._run_lookup(
                "--from-relay", run1, "--country", "US", "--term", "wicker basket",
                "--platform", "facebook", "--goal", "30",
                "--browser-import", f1, "--browser-import", f2, "--out", run2,
            )
        self.assertEqual(code2, 2)
        st2 = json.loads((run2 / "status.json").read_text(encoding="utf-8"))
        self.assertEqual(st2["relay"]["channels"][0]["reason"], "inherited_from_relay")
        self.assertEqual(st2["relay"]["channels"][1]["reason"], "inherited_from_relay")
        self.assertEqual(st2["relay"]["channels"][2]["added"], 2)
        self.assertEqual(st2["relay"]["channels"][2]["duplicates_dropped"], 1)
        self.assertEqual(st2["relay"]["channels"][3]["status"], "awaiting_user_approval")

        # Tamper detection on run1
        tampered = self.base / "run1-bad"
        tampered.mkdir()
        (tampered / "status.json").write_text((run1 / "status.json").read_text(encoding="utf-8"), encoding="utf-8")
        (tampered / "matches.json").write_text('[{"fake": 1}]', encoding="utf-8")
        with self.assertRaises(ValueError):
            relay.load_prior_relay(tampered, "US", ["facebook"], ["wicker basket"])

    def test_google_and_linkedin_browser_import_in_relay(self):
        today = date.today().isoformat()
        g_file = self.base / "g.json"
        g_file.write_text(json.dumps([{
            "platform": "google",
            "id": "CR111222333",
            "observed_at": today,
            "country_seen": "US",
            "publisher": "Google Basket Shop",
            "body": "Natural wicker basket sets for home storage.",
            "url": "https://adstransparency.google.com/advertiser/AR111222333/creative/CR111222333",
        }]), encoding="utf-8")
        out_g = self.base / "run-g"
        code_g, _ = self._run_lookup(
            "--country", "US", "--term", "wicker basket", "--platform", "google",
            "--goal", "30", "--browser-import", g_file, "--out", out_g,
        )
        self.assertEqual(code_g, 2)
        mg = json.loads((out_g / "matches.json").read_text(encoding="utf-8"))
        self.assertEqual(len(mg), 1)
        self.assertEqual(mg[0]["provider"], "host_browser_google")
        self.assertFalse(handoff.official(mg[0]))

        l_file = self.base / "l.json"
        l_file.write_text(json.dumps([{
            "platform": "linkedin",
            "id": "9988776655",
            "observed_at": today,
            "country_seen": "US",
            "publisher": "Wholesale Wicker Co",
            "body": "Bulk wicker basket supplier for retail stores.",
            "url": "https://www.linkedin.com/ad-library/detail/9988776655",
        }]), encoding="utf-8")
        out_l = self.base / "run-l"
        code_l, _ = self._run_lookup(
            "--country", "US", "--term", "wicker basket", "--platform", "linkedin",
            "--goal", "30", "--browser-import", l_file, "--out", out_l,
        )
        self.assertEqual(code_l, 2)
        ml = json.loads((out_l / "matches.json").read_text(encoding="utf-8"))
        self.assertEqual(len(ml), 1)
        self.assertEqual(ml[0]["provider"], "host_browser_linkedin")
        self.assertFalse(handoff.official(ml[0]))

    def test_prepare_browser_generates_routes_and_template(self):
        kit = self.base / "kit"
        info = relay.prepare_browser_kit(["wicker basket"], "US", ["facebook", "google", "linkedin"], kit)
        self.assertEqual(info["templates"], 3)
        self.assertIn("Meta 广告库", (kit / "routes.md").read_text(encoding="utf-8"))
        tpl = json.loads((kit / "browser-import.template.json").read_text(encoding="utf-8"))
        self.assertEqual([x["platform"] for x in tpl], ["facebook", "google", "linkedin"])
        self.assertEqual(tpl[0]["observed_at"], date.today().isoformat())

    def test_insights_board_escaping_zero_external_and_confirm_output(self):
        xss_card = _fb_card(
            8200000001,
            "Craft<script>alert(1)</script>Co",
            "Looking for a wicker basket? Free shipping <b>now</b>!",
            start_date="2026-08-01",
            cta="Shop Now",
        )
        bf = self.base / "xss.json"
        bf.write_text(json.dumps([xss_card]), encoding="utf-8")
        out = self.base / "board-run"
        with patch("volume.run", side_effect=lambda req, a, pl, cfg, pr, rows, id_, hi: (rows, [], [])), \
             patch("market.media", return_value=[]):
            self._run_lookup(
                "--country", "US", "--term", "wicker basket", "--platform", "facebook",
                "--goal", "30", "--browser-import", bf, "--out", out,
            )
        confirm_args = argparse.Namespace(out=out, keep=[1], history=None)
        buf = io.StringIO()
        with redirect_stdout(buf):
            market.confirm(confirm_args)
        board = out / "peers-board.html"
        self.assertTrue(board.is_file())
        html_text = board.read_text(encoding="utf-8")
        self.assertNotIn("<script>alert(1)</script>", html_text)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html_text)
        # Zero external script/link/img resources.
        self.assertIsNone(re.search(r'<(?:script|img|link)\b[^>]+(?:src|href)="https?://', html_text, re.I))
        ref_md = (out / "reference.md").read_text(encoding="utf-8")
        self.assertIn("竞品情报速览", ref_md)
        self.assertIn("禁止归纳行业共性", ref_md)
        self.assertIn("不构成效果保证", ref_md)

    def test_doctor_shows_four_channel_readiness_without_leaking_secrets(self):
        fake_meta = "EAAG_DOCTOR_SECRET_NEVER_PRINT_123456"
        fake_sc = "SCV_DOCTOR_SECRET_NEVER_PRINT_654321"
        buf = io.StringIO()
        with patch.dict(os.environ, {"META_AD_LIBRARY_TOKEN": fake_meta, "SCAVIO_API_KEY": fake_sc}, clear=False), \
             redirect_stdout(buf):
            teardown.doctor()
        out = buf.getvalue()
        self.assertIn("4-Channel Relay Readiness:", out)
        self.assertIn("Meta EU/GB=configured", out)
        self.assertIn("OFF by default", out)
        self.assertNotIn(fake_meta, out)
        self.assertNotIn(fake_sc, out)

    def test_docs_and_examples_present_and_clean(self):
        for rel in (
            "references/setup-guide.md",
            "examples/browser-import-example.json",
            "examples/relay-report-example.md",
        ):
            p = ROOT / rel
            self.assertTrue(p.is_file(), rel)
            txt = p.read_text(encoding="utf-8")
            self.assertNotRegex(txt, r"\bEAAG[A-Za-z0-9]{20,}\b")
            self.assertNotRegex(txt, r"\bsk-[A-Za-z0-9]{20,}\b")
        json.loads((ROOT / "examples/browser-import-example.json").read_text(encoding="utf-8"))

    def test_meta_no_snapshot_url_eu_reach_and_title_match(self):
        captured_paths = []
        fake_tok = "EAAG_PHASE1_META_NO_LEAK_TOKEN_111"

        def fake_meta(host, path, *, method="GET", body=None, headers=None, proxy=None, timeout=25, secrets=()):
            captured_paths.append(path)
            return {
                "data": [{
                    "id": "9000000001",
                    "page_id": "555",
                    "page_name": "Euro Apparel",
                    "ad_delivery_start_time": "2026-10-01T00:00:00+0000",
                    "ad_creative_bodies": ["Elevate your wardrobe with timeless elegance today."],
                    "ad_creative_link_titles": ["Autumn Linen Dress Collection"],
                    "publisher_platforms": ["facebook"],
                    "eu_total_reach": 14500,
                }],
                "paging": {},
            }

        out = self.base / "meta-de-p1"
        with patch.dict(os.environ, {"META_AD_LIBRARY_TOKEN": fake_tok}, clear=False), \
             patch.object(official_apis, "_request_json", side_effect=fake_meta):
            self._run_lookup("--country", "DE", "--term", "dress", "--platform", "facebook",
                             "--official-only", "--goal", "30", "--out", out)
        self.assertTrue(captured_paths)
        from urllib.parse import parse_qs, urlsplit
        q = parse_qs(urlsplit(captured_paths[0]).query)
        self.assertNotIn("ad_snapshot_url", q["fields"][0])
        self.assertIn("eu_total_reach", q["fields"][0])
        self.assertEqual(q["search_type"], ["KEYWORD_UNORDERED"])
        self.assertEqual(q["limit"], ["50"])
        matches = json.loads((out / "matches.json").read_text(encoding="utf-8"))
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]["eu_total_reach"], 14500)
        self.assertIn("Autumn Linen Dress Collection", matches[0]["body"])
        self.assertNotIn(fake_tok, (out / "status.json").read_text(encoding="utf-8"))

    def test_meta_error_classification_and_stop(self):
        fake_tok = "EAAG_PHASE1_EXPIRED_999"
        for err_code, http_status, expected in (
            (190, 400, "meta_token_expired"),
            (10, 403, "meta_identity_verification_required"),
            (613, 429, "meta_rate_limited"),
        ):
            self.assertEqual(official_apis._classify_error(official_apis.META_HOST, http_status,
                                                           {"error": {"code": err_code}}), expected)
            out = self.base / ("meta-err-" + expected)
            with patch.dict(os.environ, {"META_AD_LIBRARY_TOKEN": fake_tok}, clear=False), \
                 patch.object(official_apis, "_request_json", side_effect=ValueError(expected)):
                self._run_lookup("--country", "GB", "--term", "dress", "--platform", "facebook",
                                 "--official-only", "--out", out)
            st = json.loads((out / "status.json").read_text(encoding="utf-8"))
            self.assertEqual(st["relay"]["channels"][0]["reason"], expected)
            self.assertEqual(st["checks"][0]["reason"], expected)
            self.assertEqual(len(st["checks"]), 1)
            self.assertNotIn(fake_tok, (out / "NEXT.md").read_text(encoding="utf-8"))

    def test_tiktok_gb_region_unsupported_graceful_stop(self):
        fake_tt = "TT_PHASE1_GB_TOKEN_222"
        self.assertEqual(official_apis._classify_error(
            official_apis.TIKTOK_API_HOST, 400,
            {"error": {"code": "invalid_params", "message": "country code GB unsupported"}},
        ), "tiktok_region_unsupported")
        out = self.base / "tt-gb-unsup"
        with patch.dict(os.environ, {"TIKTOK_COMMERCIAL_TOKEN": fake_tt}, clear=False), \
             patch.object(official_apis, "_request_json", side_effect=ValueError("tiktok_region_unsupported")):
            self._run_lookup("--country", "GB", "--term", "dress", "--platform", "tiktok",
                             "--official-only", "--out", out)
        st = json.loads((out / "status.json").read_text(encoding="utf-8"))
        self.assertEqual(st["relay"]["channels"][0]["reason"], "tiktok_region_unsupported")
        self.assertEqual(len(st["checks"]), 1)

    def test_snapchat_country_impressions_greece_el_and_8_pages(self):
        pages_seen = []

        def fake_snap(host, path, *, method="GET", body=None, headers=None, proxy=None, timeout=25, secrets=()):
            pg = len(pages_seen) + 1
            pages_seen.append(pg)
            return {
                "request_status": "SUCCESS",
                "paging": ({"next_link": f"https://adsapi.snapchat.com/v1/ads_library/ads/search?cursor=C{pg}"}
                           if pg < 8 else {}),
                "ad_previews": [{
                    "sub_request_status": "SUCCESS",
                    "ad_preview": {
                        "id": f"snap-gr-000{pg}",
                        "paying_advertiser_name": "Zalando SE",
                        "headline": f"Greek summer dress deal {pg}",
                        "name": f"GR_Dress_Campaign_{pg}",
                        "creative_type": "VIDEO",
                        "status": "ACTIVE",
                        "impressions_total": 5000,
                        "impressions_map": {"el": 3200 + pg, "de": 1000},
                    },
                }],
            }

        out = self.base / "snap-gr"
        with patch.object(official_apis, "_request_json", side_effect=fake_snap):
            self._run_lookup("--country", "GR", "--term", "Zalando", "--platform", "snapchat",
                             "--official-only", "--goal", "30", "--out", out)
        self.assertEqual(len(pages_seen), 8)
        matches = json.loads((out / "matches.json").read_text(encoding="utf-8"))
        self.assertEqual(len(matches), 8)
        self.assertEqual(matches[0]["country_impressions"], 3201)
        self.assertEqual(matches[0]["creative_type"], "VIDEO")
        self.assertEqual(matches[0]["ad_name"], "GR_Dress_Campaign_1")

    def test_probe_official_apis_redaction_and_states(self):
        fake_meta = "EAAG_PROBE_SECRET_888"

        def fake_get(host, path, **kw):
            if host == official_apis.META_HOST:
                raise ValueError("meta_token_expired")
            return {"ad_previews": [{"id": "s1"}]}

        with patch.dict(os.environ, {"META_AD_LIBRARY_TOKEN": fake_meta}, clear=False):
            res_de = official_apis.probe_official_apis("DE", ("meta", "tiktok", "snapchat"), _get=fake_get)
        self.assertEqual(res_de["platforms"]["meta"]["status"], "error")
        self.assertEqual(res_de["platforms"]["meta"]["code"], "meta_token_expired")
        self.assertEqual(res_de["platforms"]["tiktok"]["status"], "skipped")
        self.assertEqual(res_de["platforms"]["snapchat"]["status"], "ok")
        self.assertNotIn(fake_meta, json.dumps(res_de))

        res_us = official_apis.probe_official_apis("US", ("meta", "tiktok", "snapchat"), _get=fake_get)
        for p in ("meta", "tiktok", "snapchat"):
            self.assertEqual(res_us["platforms"][p]["status"], "unsupported_country")

    def test_ch1_to_ch2_handoff_preserves_official_rows_and_tracks_sources(self):
        fake_tok = "EAAG_PHASE2_HANDOFF_SECRET_777"

        def fake_meta(host, path, *, method="GET", body=None, headers=None, proxy=None, timeout=25, secrets=()):
            return {
                "data": [{
                    "id": str(9100000001 + i),
                    "page_id": str(700 + i),
                    "page_name": f"Official Brand {i}",
                    "ad_delivery_start_time": "2026-10-01T00:00:00+0000",
                    "ad_creative_bodies": [f"Tailored linen dress collection #{i}"],
                    "publisher_platforms": ["facebook"],
                } for i in range(5)],
                "paging": {},
            }

        def fake_cards(req, a, platforms, cfg, add, rows, supplement=False):
            if supplement:
                return
            for i in range(3):
                card = market.row(
                    "facebook", "bigspy", f"{i+1:032x}",
                    "https://bigspy.com/tools/facebook-ad-library",
                    f"Card Brand {i}", f"Evening dress sale #{i}", "GB", "card", cfg["terms"],
                    card_checked=True,
                )
                card["detail_checked"] = False
                add(card)

        def fake_vol_collect(req, a, platforms, cfg, progress, log, skips, seen, used, add, rows):
            # Include one duplicate of a Ch1 official ad (same archive_id / post_id)
            add(market.row(
                "facebook", "ad_repository", "9100000001",
                "https://www.adsrepository.com/ads/00000000-0000-0000-0000-000000000001",
                "Official Brand 0", "Tailored linen dress collection #0", "GB", "seen", cfg["terms"],
                id="9100000001",
            ))
            for i in range(2):
                add(market.row(
                    "facebook", "ad_repository", f"00000000-0000-0000-0000-0000000000{10+i}",
                    f"https://www.adsrepository.com/ads/00000000-0000-0000-0000-0000000000{10+i}",
                    f"Repo Brand {i}", f"Midi dress offer #{i}", "GB", "seen", cfg["terms"],
                    id=str(9200000001 + i),
                ))

        out = self.base / "ch1-to-ch2"
        with patch.dict(os.environ, {"META_AD_LIBRARY_TOKEN": fake_tok}, clear=False), \
             patch.object(official_apis, "_request_json", side_effect=fake_meta), \
             patch("public_cards.collect", side_effect=fake_cards), \
             patch("public_cards.leads", return_value=[]), \
             patch("volume.collect", side_effect=fake_vol_collect), \
             patch("public_directories.collect", return_value=None), \
             patch("expansion.suggestions", return_value=None), \
             patch("market.media", return_value=[]):
            code, _ = self._run_lookup(
                "--country", "GB", "--term", "dress", "--platform", "facebook",
                "--goal", "30", "--out", out,
            )
        self.assertEqual(code, 2)
        st = json.loads((out / "status.json").read_text(encoding="utf-8"))
        ch1, ch2 = st["relay"]["channels"][0], st["relay"]["channels"][1]
        self.assertEqual(ch1["added"], 5)
        self.assertEqual(ch2["added"], 5)
        self.assertEqual(ch2["total_after"], 10)
        self.assertEqual(ch2["sources"], {"bigspy": 3, "ad_repository": 2})
        self.assertGreaterEqual(ch2["duplicates_dropped"], 1)
        matches = json.loads((out / "matches.json").read_text(encoding="utf-8"))
        self.assertEqual(len(matches), 10)
        self.assertEqual(sum(1 for r in matches if r["country_basis"] == "official_api"), 5)
        diag_text = (out / "diagnostic.json").read_text(encoding="utf-8")
        self.assertNotIn("dress", diag_text.lower())
        self.assertNotIn(fake_tok, diag_text)
        md = (out / "NEXT.md").read_text(encoding="utf-8")
        self.assertIn("bigspy:3", md)
        self.assertIn("ad\\_repository:2", md)

    def test_ch2_precise_reasons_platform_unsupported_rate_limit_and_partial(self):
        # 1) Unsupported platform (google) -> skipped / free_lookup_platform_unsupported
        out_g = self.base / "ch2-google"
        self._run_lookup("--country", "US", "--term", "wicker basket", "--platform", "google",
                         "--goal", "30", "--out", out_g)
        st_g = json.loads((out_g / "status.json").read_text(encoding="utf-8"))
        self.assertEqual(st_g["relay"]["channels"][1]["status"], "skipped")
        self.assertEqual(st_g["relay"]["channels"][1]["reason"], "free_lookup_platform_unsupported")

        # 2) Rate limited (HTTP 429) -> unavailable / rate_limited
        out_429 = self.base / "ch2-429"
        with patch("public_cards.download", side_effect=ValueError("HTTP 429")), \
             patch("market.get", side_effect=ValueError("HTTP 429")), \
             patch("market.media", return_value=[]):
            self._run_lookup("--country", "US", "--term", "wicker basket", "--platform", "facebook",
                             "--goal", "30", "--out", out_429)
        st_429 = json.loads((out_429 / "status.json").read_text(encoding="utf-8"))
        self.assertEqual(st_429["relay"]["channels"][1]["status"], "unavailable")
        self.assertEqual(st_429["relay"]["channels"][1]["reason"], "rate_limited")

        # 3) Partial failure: 1 read (0 hits) + 1 unrecovered TimeoutError -> no_match / source_incomplete
        def fake_partial_cards(req, a, platforms, cfg, add, rows, supplement=False):
            if supplement:
                return
            req.log.append(dict(platform="facebook", host="bigspy.com", step="public_creatives", result="read", hits=0))
            req.log.append(dict(platform="facebook", host="www.adsrepository.com", step="search",
                                result="unavailable", reason="TimeoutError"))

        out_inc = self.base / "ch2-incomplete"
        with patch("public_cards.collect", side_effect=fake_partial_cards), \
             patch("public_cards.leads", return_value=[]), \
             patch("volume.collect", return_value=None), \
             patch("public_directories.collect", return_value=None), \
             patch("expansion.suggestions", return_value=None), \
             patch("market.media", return_value=[]):
            self._run_lookup("--country", "US", "--term", "wicker basket", "--platform", "facebook",
                             "--goal", "30", "--out", out_inc)
        st_inc = json.loads((out_inc / "status.json").read_text(encoding="utf-8"))
        self.assertEqual(st_inc["relay"]["channels"][1]["status"], "no_match")
        self.assertEqual(st_inc["relay"]["channels"][1]["reason"], "source_incomplete")

        # 4) Failed request recovered by retry -> no_match (NOT source_unavailable)
        def fake_recovered_cards(req, a, platforms, cfg, add, rows, supplement=False):
            if supplement:
                return
            req.log.append(dict(platform="facebook", host="bigspy.com", step="public_creatives",
                                result="unavailable", reason="TimeoutError", retry_scheduled=True))
            req.log.append(dict(platform="facebook", host="bigspy.com", step="public_creatives",
                                result="read", hits=0, retry_of=0))

        out_rec = self.base / "ch2-recovered"
        with patch("public_cards.collect", side_effect=fake_recovered_cards), \
             patch("public_cards.leads", return_value=[]), \
             patch("volume.collect", return_value=None), \
             patch("public_directories.collect", return_value=None), \
             patch("expansion.suggestions", return_value=None), \
             patch("market.media", return_value=[]):
            self._run_lookup("--country", "US", "--term", "wicker basket", "--platform", "facebook",
                             "--goal", "30", "--out", out_rec)
        st_rec = json.loads((out_rec / "status.json").read_text(encoding="utf-8"))
        self.assertEqual(st_rec["relay"]["channels"][1]["status"], "no_match")
        self.assertEqual(st_rec["relay"]["channels"][1]["reason"], "no_match")

    def test_discover_hit_multiword_plurals_and_de_womens_seeds(self):
        import discover as d
        import expansion as ex
        self.assertEqual(d.hit("Shop handwoven wicker baskets today", ["wicker basket"]), "wicker basket")
        self.assertEqual(d.hit("Autumn linen dresses on sale", ["linen dress"]), "linen dress")
        self.assertEqual(d.hit("New women's dresses available", ["women's dress"]), "women's dress")
        self.assertEqual(d.hit("wicker basketball", ["wicker basket"]), "")
        self.assertEqual(d.hit("pumpkin spice", ["pump"]), "")
        self.assertEqual(d.hit("carriage ride", ["car"]), "")

        def _plan(term, cc):
            return ex.plan(argparse.Namespace(recipe=None, country=cc, expand=True), [term])

        self.assertIn("women's clothing", _plan("女装", "GB")["queue"])
        self.assertIn("Damenmode", _plan("女装", "DE")["queue"])
        self.assertIn("Weidenkorb", _plan("柳编篮", "DE")["queue"])
        self.assertEqual(_plan("dress", "GB")["queue"], ["dress", "dresses"])

    def test_browser_import_visible_date_formats_and_title_fallback(self):
        self.assertEqual(relay._validate_start_date("Sep 24, 2026", 0), "2026-09-24")
        self.assertEqual(relay._validate_start_date("24 Sep 2026", 0), "2026-09-24")
        self.assertEqual(relay._validate_start_date("24 September 2026", 0), "2026-09-24")
        self.assertEqual(relay._validate_start_date("Started running on Oct 1, 2026", 0), "2026-10-01")
        self.assertEqual(relay._validate_start_date("2026/09/24", 0), "2026-09-24")
        self.assertEqual(relay._validate_start_date("2026年9月24日", 0), "2026-09-24")
        self.assertEqual(relay._validate_start_date("2026年10月9日开始投放", 0), "2026-10-09")
        for bad in ("2099-01-01", "Feb 30, 2026", "not-a-date", "1999-01-01"):
            with self.assertRaises(ValueError):
                relay._validate_start_date(bad, 0)

        today = date.today().isoformat()
        cfg = {"terms": ["dress"], "exclude": [], "require": []}
        fb_mobile = {
            "platform": "facebook",
            "id": "8300000001",
            "observed_at": today,
            "country_seen": "GB",
            "publisher": "London Atelier",
            "body": "Discover our latest autumn wardrobe arrivals today.",
            "title": "Tailored Satin Midi Dress",
            "start_date": "15 Oct 2026",
            "cta": "Shop now",
            "url": "https://m.facebook.com/ads/library/?active_status=active&ad_type=all&country=GB&q=dress",
        }
        row = relay._parse_fb_card(fb_mobile, 0, "GB", cfg, today)
        self.assertIsNotNone(row)
        self.assertEqual(row["start_date"], "2026-10-15")
        self.assertIn("Tailored Satin Midi Dress", row["body"])
        self.assertEqual(row["cta"], "Shop now")

        g_row = relay._parse_google_card({
            "platform": "google", "id": "CR123456", "observed_at": today, "country_seen": "GB",
            "publisher": "UK Style", "body": "New dress arrivals", "start_date": "Oct 2, 2026",
            "title": "UK Dress", "cta": "Learn more",
            "url": "https://adstransparency.google.com/advertiser/AR123456/creative/CR123456",
        }, 0, "GB", cfg, today)
        self.assertEqual(g_row["start_date"], "2026-10-02")
        self.assertEqual(g_row["cta"], "Learn more")

        l_row = relay._parse_linkedin_card({
            "platform": "linkedin", "id": "9988771122", "observed_at": today, "country_seen": "GB",
            "publisher": "Dress Wholesale", "body": "Bulk dress collection", "start_date": "3 Nov 2026",
            "title": "Wholesale Line", "cta": "Contact us",
            "url": "https://www.linkedin.com/ad-library/detail/9988771122",
        }, 0, "GB", cfg, today)
        self.assertEqual(l_row["start_date"], "2026-11-03")
        self.assertEqual(l_row["cta"], "Contact us")

    def test_ch3_relay_sources_telemetry_and_prepare_browser_snippet(self):
        bf = self.base / "ch3_gb.json"
        bf.write_text(json.dumps([
            _fb_card(8400000001, "Alpha Dress", "Silk midi dress for wedding guest", start_date="2026-08-01", cc="GB"),
            _fb_card(8400000002, "Beta Dress", "Flattering knit dress for everyday office", start_date="2026-12-01", cc="GB"),
        ]), encoding="utf-8")
        out = self.base / "ch3-src"
        with patch("volume.run", side_effect=lambda req, a, pl, cfg, pr, rows, id_, hi: (rows, [], [])), \
             patch("market.media", return_value=[]):
            self._run_lookup("--country", "GB", "--term", "dress", "--platform", "facebook",
                             "--goal", "30", "--browser-import", bf, "--out", out)
        st = json.loads((out / "status.json").read_text(encoding="utf-8"))
        self.assertEqual(st["relay"]["channels"][2]["sources"], {"host_browser_meta": 2})
        self.assertNotIn("dress", (out / "diagnostic.json").read_text(encoding="utf-8").lower())
        md = (out / "NEXT.md").read_text(encoding="utf-8")
        self.assertIn("host\\_browser\\_meta:2", md)

        kit = self.base / "kit-p3"
        relay.prepare_browser_kit(["dress"], "GB", ["facebook", "tiktok"], kit)
        routes_md = (kit / "routes.md").read_text(encoding="utf-8")
        self.assertIn("--from-relay", routes_md)
        self.assertIn("--browser-import cards.json", routes_md)

    def test_insights_board_v3_filters_export_and_xss_safety(self):
        res = {
            "country": "GB",
            "terms": ["dress"],
            "goal": 30,
            "peers": [
                {
                    "id": "1001", "platform": "facebook", "provider": "host_browser_meta",
                    "country_basis": "host_filter", "publisher": "Brand<script>x</script>",
                    "title": "Title<b>1</b>", "body": "Tailored silk dress for wedding guest",
                    "cta": "Shop<img src=x>", "start_date": "2026-08-01",
                    "observed_at": date.today().isoformat(),
                    "source_url": "https://www.facebook.com/ads/library/?id=1001",
                },
                {
                    "id": "1002", "platform": "facebook", "provider": "host_browser_meta",
                    "country_basis": "host_filter", "publisher": "Brand Two",
                    "title": "", "body": "=HYPERLINK(\"http://evil\") Looking for a linen dress?",
                    "cta": "Learn more", "start_date": "2026-12-20",
                    "observed_at": date.today().isoformat(),
                    "source_url": "https://www.facebook.com/ads/library/?id=1002",
                },
            ],
        }
        intel = insights.analyze_peers(res)
        self.assertEqual(intel["evergreen_90d_count"], 1)
        html_out = insights.render_board_html(res, intel)
        self.assertIn('id="hk"', html_out)
        self.assertIn('id="lb"', html_out)
        self.assertIn('id="copy-md"', html_out)
        self.assertIn('id="export-csv"', html_out)
        self.assertIn("safeCell", html_out)
        self.assertIn("=\\t\\r" if False else "^[=+\\-@\\t\\r]", html_out)
        self.assertNotIn("<script>x</script>", html_out)
        self.assertNotIn("<img src=x>", html_out)
        self.assertIn("&lt;script&gt;x&lt;/script&gt;", html_out)
        self.assertIsNone(re.search(r'<(?:script|img|link)\b[^>]+(?:src|href)="https?://', html_out, re.I))

    def test_scavio_partial_429_retains_page1_and_stops_immediately(self):
        import scavio
        calls = []
        fake_key = "SCV_PHASE4_TEST_KEY_429"

        def fake_collect(mode, term, cc, status, page_cap, token):
            calls.append((term, page_cap))
            return {
                "status": "partial",
                "stop_reason": "HTTP_429",
                "cost": 1,
                "remaining": None,
                "data": [
                    {"ad_archive_id": str(9500000001 + i), "page_name": f"Basket Co {i}",
                     "body": f"Handwoven wicker basket #{i}", "is_active": True}
                    for i in range(3)
                ],
            }

        out = self.base / "scavio-429"
        with patch.dict(os.environ, {"SCAVIO_API_KEY": fake_key}, clear=False), \
             patch("volume.run", side_effect=lambda req, a, pl, cfg, pr, rows, id_, hi: (rows, [], [])), \
             patch("market.media", return_value=[]), \
             patch.object(scavio, "collect", side_effect=fake_collect):
            code, _ = self._run_lookup(
                "--country", "US", "--term", "wicker basket", "--platform", "facebook",
                "--goal", "30", "--scavio-approved", "--scavio-max-credits", "5", "--out", out,
            )
        self.assertEqual(code, 2)
        self.assertEqual(len(calls), 1)
        st = json.loads((out / "status.json").read_text(encoding="utf-8"))
        ch4 = st["relay"]["channels"][3]
        self.assertEqual(ch4["status"], "partial")
        self.assertEqual(ch4["reason"], "scavio_rate_limited")
        self.assertEqual(ch4["added"], 3)
        self.assertEqual(ch4["credits_used"], 1)
        self.assertEqual(ch4["sources"], {"scavio_api": 3})
        self.assertNotIn(fake_key, (out / "status.json").read_text(encoding="utf-8"))

    def test_scavio_credits_exhausted_and_verify_billing_stop_immediately(self):
        import scavio
        fake_key = "SCV_PHASE4_TEST_KEY_BILL"
        for label, resp, expected_reason in (
            ("exhausted", {
                "status": "ok", "stop_reason": "credits_exhausted", "cost": 1, "remaining": 0,
                "data": [{"ad_archive_id": "9600000001", "page_name": "B1", "body": "wicker basket 1"},
                         {"ad_archive_id": "9600000002", "page_name": "B2", "body": "wicker basket 2"}],
            }, "scavio_credits_exhausted"),
            ("verify", {
                "status": "ok", "stop_reason": "verify_billing", "cost": None, "remaining": None,
                "data": [{"ad_archive_id": "9600000003", "page_name": "B3", "body": "wicker basket 3"}],
            }, "scavio_verify_billing"),
        ):
            calls = []

            def _fake(mode, term, cc, status, cap, token, _r=resp, _c=calls):
                _c.append(term)
                return _r

            out = self.base / ("scavio-" + label)
            with patch.dict(os.environ, {"SCAVIO_API_KEY": fake_key}, clear=False), \
                 patch("volume.run", side_effect=lambda req, a, pl, cfg, pr, rows, id_, hi: (rows, [], [])), \
                 patch("market.media", return_value=[]), \
                 patch.object(scavio, "collect", side_effect=_fake):
                self._run_lookup(
                    "--country", "US", "--term", "wicker basket", "--platform", "facebook",
                    "--goal", "30", "--scavio-approved", "--scavio-max-credits", "5", "--out", out,
                )
            self.assertEqual(len(calls), 1)
            ch4 = json.loads((out / "status.json").read_text(encoding="utf-8"))["relay"]["channels"][3]
            self.assertEqual(ch4["reason"], expected_reason)
            self.assertEqual(ch4["status"], "partial")
            if label == "exhausted":
                self.assertEqual(ch4["credits_remaining"], 0)

    def test_scavio_auth_failed_and_redaction_never_swallowed(self):
        import scavio
        fake_key = "SCV_PHASE4_AUTH_SECRET_999"
        out_auth = self.base / "scavio-auth"
        with patch.dict(os.environ, {"SCAVIO_API_KEY": fake_key}, clear=False), \
             patch("volume.run", side_effect=lambda req, a, pl, cfg, pr, rows, id_, hi: (rows, [], [])), \
             patch("market.media", return_value=[]), \
             patch.object(scavio, "collect", side_effect=scavio.SourceFailure("HTTP_401")):
            self._run_lookup(
                "--country", "US", "--term", "wicker basket", "--platform", "facebook",
                "--goal", "30", "--scavio-approved", "--scavio-max-credits", "2", "--out", out_auth,
            )
        ch4 = json.loads((out_auth / "status.json").read_text(encoding="utf-8"))["relay"]["channels"][3]
        self.assertEqual(ch4["status"], "unavailable")
        self.assertEqual(ch4["reason"], "scavio_auth_failed")
        for fn in ("status.json", "NEXT.md", "diagnostic.json"):
            self.assertNotIn(fake_key, (out_auth / fn).read_text(encoding="utf-8"))

        # Secret echo inside ad body MUST raise redaction_failed, never be swallowed
        out_leak = self.base / "scavio-leak"
        with patch.dict(os.environ, {"SCAVIO_API_KEY": fake_key}, clear=False), \
             patch("volume.run", side_effect=lambda req, a, pl, cfg, pr, rows, id_, hi: (rows, [], [])), \
             patch("market.media", return_value=[]), \
             patch.object(scavio, "collect", return_value={
                 "cost": 1, "remaining": 9,
                 "data": [{"ad_archive_id": "9700000001", "page_name": "Leaky Co",
                           "body": f"wicker basket {fake_key}"}],
             }):
            with self.assertRaises(ValueError) as ctx:
                self._run_lookup(
                    "--country", "US", "--term", "wicker basket", "--platform", "facebook",
                    "--goal", "30", "--scavio-approved", "--scavio-max-credits", "2", "--out", out_leak,
                )
            self.assertIn("redaction_failed", str(ctx.exception))

    def test_scavio_extracts_dates_title_fallback_and_platform_note(self):
        import scavio
        out_wait = self.base / "scavio-wait-both"
        with patch("volume.run", side_effect=lambda req, a, pl, cfg, pr, rows, id_, hi: (rows, [], [])), \
             patch("market.media", return_value=[]):
            self._run_lookup(
                "--country", "US", "--term", "wicker basket", "--platform", "both",
                "--goal", "30", "--out", out_wait,
            )
        st_w = json.loads((out_wait / "status.json").read_text(encoding="utf-8"))
        self.assertIn("仅覆盖 Facebook", st_w["relay"]["scavio_prompt"])
        self.assertNotIn("wicker basket", (out_wait / "diagnostic.json").read_text(encoding="utf-8").lower())

        fake_key = "SCV_PHASE4_META_FIELDS_123"
        out_ok = self.base / "scavio-fields"
        with patch.dict(os.environ, {"SCAVIO_API_KEY": fake_key}, clear=False), \
             patch("volume.run", side_effect=lambda req, a, pl, cfg, pr, rows, id_, hi: (rows, [], [])), \
             patch("market.media", return_value=[]), \
             patch.object(scavio, "collect", return_value={
                 "cost": 1, "remaining": 9,
                 "data": [{
                     "ad_archive_id": "9800000001",
                     "page_name": "Artisan Loom",
                     "body": "Refresh your living space today!",
                     "start_date": "2026-09-15T12:00:00Z",
                     "snapshot": {"title": "Handwoven Wicker Basket", "cta_text": "Shop Now"},
                     "is_active": True,
                 }],
             }):
            self._run_lookup(
                "--country", "US", "--term", "wicker basket", "--platform", "facebook",
                "--goal", "30", "--scavio-approved", "--scavio-max-credits", "2", "--out", out_ok,
            )
        rows = json.loads((out_ok / "matches.json").read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["start_date"], "2026-09-15")
        self.assertEqual(rows[0]["cta"], "Shop Now")
        self.assertIn("Handwoven Wicker Basket", rows[0]["body"])
        md = (out_ok / "NEXT.md").read_text(encoding="utf-8")
        self.assertIn("实耗 2/2 积分", md)

    def test_dedupe_variant_clustering_and_caveat(self):
        peers = [
            {"id": "1", "publisher": "Acc A", "body": "Buy handcrafted wicker storage basket for living room today!", "start_date": "2026-08-01", "observed_at": "2026-12-24"},
            {"id": "2", "publisher": "Acc B", "body": "Buy handcrafted wicker storage basket for living room today", "start_date": "2026-09-01", "observed_at": "2026-12-24"},
            {"id": "3", "publisher": "Brand X", "body": "Autumn linen midi dress with breathable fabric and pockets", "start_date": "2026-08-15", "observed_at": "2026-12-24"},
            {"id": "4", "publisher": "Brand X", "body": "Autumn linen midi dress with breathable fabric and pockets now", "start_date": "2026-09-10", "observed_at": "2026-12-24"},
            {"id": "5", "publisher": "Unique Co", "body": "Ceramic coffee pour over kettle designed for morning rituals", "start_date": "2026-12-10", "observed_at": "2026-12-24"},
        ]
        res = {"country": "US", "terms": ["basket"], "peers": peers}
        intel = insights.analyze_peers(res)
        self.assertEqual(intel["cross_account_clone_count"], 1)
        self.assertEqual(intel["same_brand_variant_count"], 1)
        self.assertIn("不能保证 100%", intel["dedupe_caveat"])

    def test_proxy_signal_inference_and_low_sample_guard(self):
        import media_plan
        rich = {
            "country": "DE",
            "terms": ["dress"],
            "peers": [
                {"id": "1", "platform": "facebook", "provider": "meta_official_api", "publisher": "Euro Style",
                 "body": "Tailored linen dress for everyday office", "cta": "Shop Now",
                 "start_date": "2026-07-01", "observed_at": "2026-12-24", "eu_total_reach": 60000, "is_active": True},
                {"id": "2", "platform": "facebook", "provider": "meta_official_api", "publisher": "Euro Style",
                 "body": "Breathable silk midi dress collection", "cta": "Shop Now",
                 "start_date": "2026-10-01", "observed_at": "2026-12-24", "eu_total_reach": 12000, "is_active": True},
                {"id": "3", "platform": "facebook", "provider": "meta_official_api", "publisher": "Euro Style",
                 "body": "Wool knit winter dress style", "cta": "Shop Now",
                 "start_date": "2026-11-01", "observed_at": "2026-12-24", "eu_total_reach": 5000, "is_active": True},
                {"id": "4", "platform": "facebook", "provider": "meta_official_api", "publisher": "Nordic Wear",
                 "body": "Classic satin evening dress", "cta": "Learn More",
                 "start_date": "2026-12-15", "observed_at": "2026-12-24", "is_active": True},
            ],
        }
        intel = insights.analyze_peers(rich)
        inf = intel["proxy_inference"]
        self.assertEqual(inf["funnel_type"], "ecommerce_direct")
        self.assertEqual(inf["ranked_winners"][0]["id"], "1")
        self.assertIn("疑问钩子", inf["gap_angles"])
        scripts = media_plan.build_video_scripts(rich, intel, inf)
        self.assertEqual(len(scripts), 3)
        board = insights.render_board_html(rich, intel)
        self.assertIn("效果代理信号反推", board)

        tiny = {"country": "US", "terms": ["basket"], "peers": [rich["peers"][0]]}
        tiny_intel = insights.analyze_peers(tiny)
        self.assertTrue(tiny_intel["low_sample"])
        tiny_scripts = media_plan.build_video_scripts(tiny, tiny_intel, tiny_intel["proxy_inference"])
        self.assertEqual(len(tiny_scripts), 1)

    def test_media_plan_unit_economics_and_zero_fabrication_mode(self):
        import media_plan
        bf = self.base / "mp_cards.json"
        bf.write_text(json.dumps([
            _fb_card(8500000001, "Alpha Baskets", "Handwoven wicker basket for storage", start_date="2026-08-01", cc="US"),
            _fb_card(8500000002, "Beta Baskets", "Looking for a tidy wicker basket?", start_date="2026-10-01", cc="US"),
            _fb_card(8500000003, "Gamma Baskets", "Amish wicker basket crafted to last", start_date="2026-09-01", cc="US"),
        ]), encoding="utf-8")
        run_dir = self.base / "mp-lookup"
        with patch("volume.run", side_effect=lambda req, a, pl, cfg, pr, rows, id_, hi: (rows, [], [])), \
             patch("market.media", return_value=[]):
            self._run_lookup("--country", "US", "--term", "wicker basket", "--platform", "facebook",
                             "--goal", "30", "--browser-import", bf, "--out", run_dir)
        with redirect_stdout(io.StringIO()):
            market.confirm(argparse.Namespace(out=run_dir, keep=[1, 2, 3], history=None))
        # confirm-market auto-creates media-plan.md (formula-only, zero fabricated dollars)
        auto_md = (run_dir / "media-plan.md").read_text(encoding="utf-8")
        self.assertIn("拒绝虚构具体金额", auto_md)
        self.assertIn("plan-ad", auto_md)

        # Missing one of aov/margin must fail loudly
        with self.assertRaises(ValueError):
            media_plan.generate(run_dir, self.base / "mp-bad", aov="45")

        # Full unit-economics plan
        plan_dir = self.base / "mp-out"
        summary = media_plan.generate(run_dir, plan_dir, aov="45", margin="0.55", currency="USD")
        self.assertTrue(summary["has_budget_calc"])
        self.assertEqual(summary["scripts"], 3)
        data = json.loads((plan_dir / "media-plan.json").read_text(encoding="utf-8"))
        bp = data["budget_plan"]
        self.assertEqual(bp["unit_profit"], "24.75")
        self.assertEqual(bp["target_cpa_low"], "14.85")
        self.assertEqual(bp["per_creative_stop_loss"], "37.12")
        md = (plan_dir / "media-plan.md").read_text(encoding="utf-8")
        self.assertIn("不构成效果保证", md)
        self.assertIn("24.75 USD", md)
        self.assertIn("37.12 USD", md)

    def test_delivery_optional_video_script_validation(self):
        import delivery
        copied = {"R1": dict(bodies=["Handwoven storage basket keeps every room clean and tidy"], titles=[], cta="")}
        good_form = {
            "drafts": [
                {
                    "ref": "R1", "hook": "A cleaner corner starts with texture",
                    "body": "Swap flimsy tubs for a sturdy woven organizer in your home.",
                    "title": "Woven organizer", "description": "Natural everyday storage", "cta": "Explore styles",
                    "change": "Adapted opening hook", "hypothesis": "Texture close-up raises hold rate",
                    "video_script": {
                        "hook_0_3s": "Close-up of messy shelf transitioning to woven storage",
                        "demo_3_12s": "Show everyday towels placed inside neatly",
                        "proof_12_20s": "Highlight sturdy rim stitching and natural weave",
                        "cta_end": "Invite viewers to explore sizes on the page",
                    },
                },
            ],
            "advice": {
                "creative": {"variable": "Texture open vs scene open", "control": "Same framing and lighting", "metric": "Hook hold rate"},
            },
        }
        errs, lines = delivery.campaign(good_form, copied, {}, light=True)
        self.assertEqual(errs, [])
        self.assertTrue(any("视频分镜骨架" in ln for ln in lines))

        bad_form = json.loads(json.dumps(good_form))
        bad_form["drafts"][0]["video_script"]["hook_0_3s"] = "Handwoven storage basket keeps every room clean and tidy 50% off in stock"
        bad_errs, _ = delivery.campaign(bad_form, copied, {}, light=True)
        self.assertTrue(any("疑似照抄同行" in e for e in bad_errs))
        self.assertTrue(any("video_script.hook_0_3s" in e and "未确认的数字" in e for e in bad_errs))

    def test_multilingual_hooks_vertical_detection_and_top_keywords(self):
        self.assertEqual(insights._classify_hook("Quer aprender inglês do zero?"), "疑问钩子")
        self.assertEqual(insights._classify_hook("Curso online com desconto e bônus hoje"), "促销优惠")
        self.assertEqual(insights._classify_hook("Handgemacht aus Baumwolle in hoher Qualität"), "材质工艺")
        self.assertEqual(insights._classify_hook("Presente de Natal criativo"), "节日礼赠")
        self.assertEqual(insights._classify_hook("Aprenda passo a passo sem sair de casa"), "场景痛点")
        self.assertEqual(insights._classify_hook("Você sabia que existe um método simples?"), "疑问钩子")
        self.assertEqual(insights._classify_hook("Möchtest du schneller planen?"), "疑问钩子")
        self.assertEqual(insights._classify_hook("Livraison gratuite dès aujourd'hui"), "促销优惠")

        br_res = {
            "country": "BR",
            "terms": ["curso online"],
            "peers": [
                {"id": "1", "publisher": "Escola A", "body": "Quer aprender programação passo a passo? Certificado incluído https://example.com/a", "start_date": "2026-09-01", "observed_at": "2026-12-24"},
                {"id": "2", "publisher": "Escola B", "body": "Domine Excel com certificado e suporte 12345 www.foo.com", "start_date": "2026-10-01", "observed_at": "2026-12-24"},
                {"id": "3", "publisher": "Escola C", "body": "Mentoria prática com certificado e projeto real para o mercado", "start_date": "2026-11-01", "observed_at": "2026-12-24"},
            ],
        }
        intel = insights.analyze_peers(br_res)
        self.assertEqual(intel["vertical"], "digital_course_saas")
        words = [item["word"] for item in intel["top_keywords"]]
        self.assertIn("certificado", words)
        self.assertNotIn("curso", words)
        self.assertNotIn("online", words)
        self.assertNotIn("https", words)
        self.assertNotIn("example", words)
        self.assertNotIn("12345", words)

        self.assertEqual(insights.detect_vertical(["wicker basket"], [])[0], "physical_home")
        self.assertEqual(insights.detect_vertical(["women's dress"], [])[0], "physical_apparel")
        self.assertEqual(insights.detect_vertical(["OEM supplier MOQ"], [])[0], "b2b_industrial")
        self.assertEqual(insights.detect_vertical(["mystery widget"], [])[0], "general_ecommerce")

        md_sum = "\n".join(insights.render_markdown_summary(intel))
        self.assertIn("数字课程 / SaaS / 培训", md_sum)
        self.assertIn("高频卖点词", md_sum)

    def test_vertical_tailored_scripts_never_mix_physical_into_courses(self):
        import media_plan
        br_res = {
            "country": "BR",
            "terms": ["curso"],
            "peers": [
                {"id": "1", "platform": "facebook", "provider": "ad_repository", "publisher": "Academia X",
                 "body": "Quer aprender design gráfico do zero com certificado e aulas práticas?", "cta": "Learn More",
                 "start_date": "2026-08-01", "observed_at": "2026-12-24"},
                {"id": "2", "platform": "facebook", "provider": "ad_repository", "publisher": "Academia Y",
                 "body": "Curso completo com bônus e suporte ao aluno passo a passo", "cta": "Learn More",
                 "start_date": "2026-09-10", "observed_at": "2026-12-24"},
                {"id": "3", "platform": "facebook", "provider": "ad_repository", "publisher": "Academia Z",
                 "body": "Aprenda marketing digital sem sair de casa com templates", "cta": "Sign Up",
                 "start_date": "2026-10-15", "observed_at": "2026-12-24"},
            ],
        }
        plan_obj = media_plan.build_plan(br_res)
        self.assertEqual(plan_obj["vertical"], "digital_course_saas")
        self.assertEqual(len(plan_obj["video_scripts"]), 3)
        joined = json.dumps(plan_obj["video_scripts"], ensure_ascii=False)
        for forbidden in ("材质纹理", "穿戴", "柳编", "面料"):
            self.assertNotIn(forbidden, joined)
        self.assertIn("Academia X", plan_obj["video_scripts"][0]["reference_ref"])
        self.assertTrue(plan_obj["video_scripts"][0]["suggested_keywords"])
        self.assertEqual(len(plan_obj["ab_test_matrix"]), 3)

        # Low sample guard strictly caps scripts and A/B rows to 1
        tiny = {"country": "BR", "terms": ["curso"], "peers": [br_res["peers"][0]]}
        tiny_plan = media_plan.build_plan(tiny)
        self.assertEqual(len(tiny_plan["video_scripts"]), 1)
        self.assertEqual(len(tiny_plan["ab_test_matrix"]), 1)

    def test_candidate_stage_next_md_warns_cross_account_clones(self):
        clone_text = "Handcrafted wicker storage basket built for tidy living rooms every day"
        state = {
            "observed_at": date.today().isoformat(),
            "requested_country": "US",
            "terms": ["wicker basket"],
            "diagnostic": {"summary": "ok", "coverage": {}},
            "reason_codes": ["NEED_REVIEW"],
            "outcomes": {"facebook": "已核对"},
            "counts": {"facebook": {"matches": 2}},
            "checks": [],
            "missing": [],
        }
        rows_clone = [
            {"platform": "facebook", "publisher": "Acc One", "source_url": "https://www.facebook.com/ads/library/?id=1",
             "country_basis": "host_filter", "country": "US", "matched_term": "wicker basket",
             "matched_in": "body", "body": clone_text, "title": "", "archive_id": "1"},
            {"platform": "facebook", "publisher": "Acc Two", "source_url": "https://www.facebook.com/ads/library/?id=2",
             "country_basis": "host_filter", "country": "US", "matched_term": "wicker basket",
             "matched_in": "body", "body": clone_text, "title": "", "archive_id": "2"},
        ]
        md_clone = market.report(state, rows_clone)
        self.assertIn("复核提醒：疑似跨号同文与近似变体簇", md_clone)
        self.assertIn("跨账号同文/近似", md_clone)
        self.assertIn("#1, #2", md_clone)

        rows_distinct = [
            rows_clone[0],
            {"platform": "facebook", "publisher": "Acc Three", "source_url": "https://www.facebook.com/ads/library/?id=3",
             "country_basis": "host_filter", "country": "US", "matched_term": "wicker basket",
             "matched_in": "body", "body": "Minimalist woven picnic hamper with leather straps and clasp", "title": "", "archive_id": "3"},
        ]
        md_clean = market.report(state, rows_distinct)
        self.assertNotIn("复核提醒：疑似跨号同文与近似变体簇", md_clean)

    def test_plan_ad_generates_3tier_budget_ab_matrix_and_safe_html(self):
        import media_plan
        bf = self.base / "mp_v2_cards.json"
        bf.write_text(json.dumps([
            _fb_card(8600000001, "Alpha<script>alert(1)</script>", "Handwoven wicker basket with sturdy handle", start_date="2026-08-01", cc="US"),
            _fb_card(8600000002, "Beta Baskets", "Looking for a tidy wicker basket organizer?", start_date="2026-10-01", cc="US"),
            _fb_card(8600000003, "Gamma Baskets", "Natural willow wicker basket for laundry room", start_date="2026-09-01", cc="US"),
        ]), encoding="utf-8")
        run_dir = self.base / "mp-v2-lookup"
        with patch("volume.run", side_effect=lambda req, a, pl, cfg, pr, rows, id_, hi: (rows, [], [])), \
             patch("market.media", return_value=[]):
            self._run_lookup("--country", "US", "--term", "wicker basket", "--platform", "facebook",
                             "--goal", "30", "--browser-import", bf, "--out", run_dir)
        with redirect_stdout(io.StringIO()):
            market.confirm(argparse.Namespace(out=run_dir, keep=[1, 2, 3], history=None))

        # Check clickable keyword chips in peers-board.html
        board_html = (run_dir / "peers-board.html").read_text(encoding="utf-8")
        self.assertIn("kw-chip", board_html)
        self.assertIn("高频卖点词（点击一键筛选）", board_html)
        self.assertNotIn("<script>alert(1)</script>", board_html)

        plan_dir = self.base / "mp-v2-out"
        summary = media_plan.generate(run_dir, plan_dir, aov="58", margin="0.55", currency="USD")
        self.assertEqual(summary["vertical"], "physical_home")
        data = json.loads((plan_dir / "media-plan.json").read_text(encoding="utf-8"))
        bp = data["budget_plan"]
        self.assertEqual(bp["unit_profit"], "31.90")
        self.assertEqual(bp["tiers"]["conservative"]["total_budget"], "63.80")
        self.assertEqual(bp["tiers"]["standard"]["total_budget"], "143.55")
        self.assertEqual(bp["tiers"]["scale_ready"]["total_budget"], "239.25")
        self.assertEqual(len(bp["funnel_diagnostics"]), 5)
        self.assertEqual(len(data["ab_test_matrix"]), 3)
        self.assertTrue(data["platform_playbooks"]["active"])

        html_path = plan_dir / "media-plan.html"
        self.assertTrue(html_path.is_file())
        plan_html = html_path.read_text(encoding="utf-8")
        self.assertNotIn("<script>alert(1)</script>", plan_html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", plan_html)
        self.assertIn("copy-scripts", plan_html)
        self.assertIn("63.80 USD", plan_html)
        self.assertIn("143.55 USD", plan_html)
        self.assertIn("239.25 USD", plan_html)
        self.assertIsNone(re.search(r'<(?:script|img|link)\b[^>]+(?:src|href)="https?://', plan_html, re.I))


if __name__ == "__main__":
    unittest.main()
