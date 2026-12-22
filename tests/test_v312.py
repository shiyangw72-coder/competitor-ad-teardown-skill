"""Offline date-rule and cross-release checks. All inputs are synthetic."""
import os
from datetime import date, timedelta
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import normalize_ads as n
import teardown as app

DAY = date(2026, 12, 22)


def ad(lag=1, **values):
    base = dict(ad_archive_id="12345", country="US", platform="meta", page_name="Demo",
                provider="scavio", source_type="scavio_api", body="Example ad", is_active=True,
                observed_at=DAY.isoformat(), start_date=(DAY - timedelta(days=90)).isoformat(),
                end_date=(DAY - timedelta(days=lag)).isoformat() + "T07:00:00.000Z")
    return dict(base, **values)


def batch(lag, **values):
    return [ad(lag, ad_archive_id=str(10000 + i), body="Sample " + str(i), **values)
            for i in range(30)]


def snapshot(rows, cutoff=DAY, version=app.VERSION):
    data = n.normalize(rows, cutoff)
    # Reproduce earlier on-disk flags. Additional real-package checks run at release.
    for row in data:
        if version in ("3.1.0", "3.1.1"):
            for key in ("scavio_grace_days", "explicit_stop"):
                row.pop(key, None)
            end = n.parse_date(row["end_date"])
            if row["is_active"] is True and end and end < cutoff:
                bad = (cutoff-end).days > (2 if version=="3.1.1" else 0)
                row["date_anomaly"] = bad
                row["issues"] = ["active_after_end"] if bad else []
    return dict(version=version, observations=data, as_of=cutoff.isoformat(), demo=False)


class DateRules(unittest.TestCase):
    def test_scavio_30_rows_boundaries(self):
        for lag, count in ((0,30),(1,30),(2,30),(3,0)):
            with self.subTest(lag=lag):
                stats = n.statistics_for(n.dedupe(n.normalize(batch(lag), DAY)))
                self.assertEqual(stats["qualified"],count)
                self.assertEqual(stats["grace_groups"],30 if lag in (1,2) else 0)

    def test_official_api_strict(self):
        for lag in (1,2):
            record = ad(lag, source_type="api", provider="meta_official")
            record["ad_delivery_stop_time"] = record.pop("end_date")
            r = n.normalize([record],DAY)[0]
            self.assertIn("active_after_end",r["issues"])
            self.assertIsNone(r["days_running"])

    def test_unknown_or_conflicting_source_strict(self):
        for provider, kind in (("", "export"),("other","export"),("other","scavio_api"),
                               ("scavio","api"),("scavio","detail"),("ScavioX","export")):
            with self.subTest(provider=provider,kind=kind):
                item = n.normalize([ad(1,provider=provider,source_type=kind)],DAY)[0]
                self.assertTrue(item["date_anomaly"])
                self.assertFalse(n.eligible(item))

    def test_web_and_explicit_exports(self):
        for provider, kind in (("", "scavio_web"),("", "scavio_api"),("Scavio","export")):
            r = n.normalize([ad(2,provider=provider,source_type=kind)],DAY)[0]
            self.assertTrue(n.eligible(r))
            self.assertEqual(r["scavio_grace_days"],2)

    def test_real_stop_field_remains_strict(self):
        raw = ad(1)
        raw["ad_delivery_stop_time"] = raw.pop("end_date")
        self.assertFalse(n.eligible(n.normalize([raw],DAY)[0]))

    def test_missing_observation_disallows_grace(self):
        for day in (None, "", "not-a-date"):
            r = n.normalize([ad(1,observed_at=day)], DAY)[0]
            self.assertFalse(n.eligible(r))
            self.assertEqual(r["scavio_grace_days"],0)

    def test_observation_before_cutoff_is_stale(self):
        r = n.normalize([ad(2,observed_at="2026-12-21")], DAY)[0]
        self.assertTrue(r["stale_observation"])
        self.assertFalse(n.eligible(r))

    def test_invalid_dates_remain_invalid(self):
        for fields in (dict(start_date="2026-12-22"),dict(observed_at="2026-12-23"),
                       dict(start_date="2026-13-01"),dict(end_date="2026-02-31")):
            r = n.normalize([ad(1,**fields)], DAY)[0]
            self.assertTrue(r["date_anomaly"])
            self.assertFalse(n.eligible(r))
            self.assertEqual(r["scavio_grace_days"],0)

    def test_inactive_unknown_and_showcase_stay_out(self):
        for fields in (dict(is_active=False),dict(is_active=None),dict(source_type="top_ads"),
                       dict(reference_only=True)):
            r = n.normalize([ad(1,**fields)],DAY)[0]
            self.assertFalse(n.eligible(r))
            self.assertEqual(r["scavio_grace_days"],0)

    def test_no_end_or_future_end_no_allowance(self):
        for val in (None,"2026-12-22","2027-01-01"):
            r = n.normalize([ad(end_date=val)],DAY)[0]
            self.assertTrue(n.eligible(r))
            self.assertEqual((r["scavio_grace_days"],r["days_running"]),(0,90))

    def test_grace_counts_by_group(self):
        rows = [ad(2), ad(2,ad_archive_id="22222"), ad(1,ad_archive_id="33333",
                body="Older",start_date="2026-09-01")]
        data = n.normalize(rows,DAY)
        stats = n.statistics_for(n.dedupe(data))
        self.assertEqual((stats["grace_groups"],stats["grace_crossing_90"]),(2,1))
        self.assertIn("结束日早 2 天",app.copy_bank(data[:1])[1][0]["status"])


class History(unittest.TestCase):
    def test_old_vs_patch_same_30_scavio_records(self):
        rows = batch(1)
        old = snapshot(rows,version="3.1.0")
        new = snapshot(rows,version="3.1.1")
        original = n.dump(old)
        result = app.compare(old,new)
        self.assertEqual(result["events"],[])
        self.assertEqual(result["status_review"],[])
        self.assertTrue(result["date_policy_changed"])
        self.assertTrue(result["recompute_recommended"])
        self.assertEqual(n.dump(old),original)

    def test_old_patch_vs_current_non_scavio(self):
        rows = batch(2,provider="other",source_type="export")
        a,b = snapshot(rows,version="3.1.1"),snapshot(rows)
        self.assertEqual(app.compare(a,b)["events"],[])

    def test_legacy_uses_provider_from_original_file(self):
        old = snapshot([ad(provider="", source_type="export")],version="3.1.0")
        old["queries"] = [{"origin":"file","provider":"scavio"}]
        old["observations"][0].update(origin="file",raw_keys=["id","end_date","is_active"])
        later = DAY+timedelta(days=1)
        new = snapshot([ad(is_active=False,observed_at=later.isoformat())], later)
        self.assertEqual(app.compare(old,new)["events"][0]["events"],["confirmed_inactive"])

    def test_two_to_three_days_needs_review(self):
        old = snapshot([ad(2)])
        later = DAY+timedelta(days=1)
        new = snapshot([ad(2,observed_at=later.isoformat())],later)
        diff = app.compare(old,new)
        self.assertEqual(diff["events"],[])
        self.assertEqual(diff["status_review"][0]["id"],"12345")
        self.assertFalse(diff["recompute_recommended"])

    def test_actual_later_stop_preserved_across_versions(self):
        later = DAY+timedelta(days=1)
        new = snapshot([ad(is_active=False,observed_at=later.isoformat())],later)
        for version in ("3.1.0","3.1.1",app.VERSION):
            before = snapshot([ad(1)],version=version)
            diff = app.compare(before,new)
            self.assertEqual(diff["events"][0]["events"],["confirmed_inactive"])

    def test_previous_false_positive_cannot_confirm_stop(self):
        old = snapshot([ad(1,source_type="api",provider="meta_official")],version="3.1.1")
        later = DAY+timedelta(days=1)
        after = snapshot([ad(is_active=False,observed_at=later.isoformat())],later)
        self.assertEqual(app.compare(old,after)["events"],[])
        self.assertEqual(len(app.compare(old,after)["status_review"]),1)

    def test_conflicting_status_never_confirms_stop(self):
        old = snapshot([ad(1),ad(1,is_active=False)])
        later = DAY+timedelta(days=1)
        new = snapshot([ad(is_active=False,observed_at=later.isoformat())],later)
        self.assertEqual(app.compare(old,new)["events"],[])

    def test_unrelated_errors_not_erased(self):
        old = snapshot([ad(1)],version="3.1.0")
        old["observations"][0]["issues"].append("invalid_date")
        out = app.compare(old,snapshot([ad(1)]))
        self.assertEqual(out["events"],[])
        self.assertEqual(len(out["status_review"]),1)

    def test_missing_policy_warns_and_keeps_creative_changes(self):
        old = snapshot([ad()],version="3.1.0")
        old.pop("version")
        new = snapshot([ad(body="Different words")])
        result = app.compare(old,new)
        self.assertEqual(result["events"][0]["events"],["creative_or_url_changed"])
        self.assertTrue(result["date_policy_warning"])
        self.assertEqual(len(result["status_review"]),1)

    def test_unknown_to_known_is_not_delivery_change(self):
        diff = app.compare(snapshot([ad(is_active=None)]),snapshot([ad()]))
        self.assertEqual(diff["events"],[])
        self.assertEqual(len(diff["status_review"]),1)

    def test_same_policy_no_warning(self):
        s = snapshot([ad()])
        result = app.compare(s,s)
        self.assertEqual(result["date_policy_warning"],"")
        self.assertFalse(result["date_policy_changed"])
        self.assertFalse(result["events"])


class Pipeline(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)

    def test_json_envelope_and_csv_roundtrip(self):
        rows = [ad(1),ad(1,provider="other",ad_archive_id="56789",body="Other")]
        for row in rows:
            del row["source_type"],row["observed_at"]
        del rows[0]["provider"]
        p,out = self.base/"raw.json",self.base/"out"
        n.write_json(p,dict(provider="scavio",observed_at=DAY.isoformat(),data={"ads":rows}))
        self.assertEqual(app.analyze([p],out,DAY),0)
        snap = json.loads((out/"snapshot.json").read_text(encoding="utf-8"))
        self.assertEqual(snap["date_policy"],n.DATE_POLICY)
        self.assertEqual(snap["markets"][0]["qualified"],1)
        self.assertIn("跨过 90 天",(out/"summary.md").read_text(encoding="utf-8"))
        csv_data = n.load_ads(out/"observations.csv")
        self.assertEqual(csv_data[0]["scavio_grace_days"],"1")
        self.assertEqual([n.eligible(r) for r in n.normalize(csv_data,DAY)],[True,False])

    def test_nested_timestamp_has_priority(self):
        p = self.base/"raw.json"
        raw = ad(2)
        del raw["observed_at"]
        raw.update(snapshot={"checked_at":"2026-12-21"})
        n.write_json(p,dict(observed_at=DAY.isoformat(),data=[raw]))
        r = n.normalize(n.load_ads(p),DAY)[0]
        self.assertEqual(r["observed_at"],"2026-12-21")
        self.assertFalse(n.eligible(r))

    def test_diff_cli_warns_without_touching_snapshots(self):
        a,b,out = [self.base/k for k in ("a.json","b.json","changes.json")]
        n.write_json(a,snapshot(batch(2),version="3.1.0"))
        n.write_json(b,snapshot(batch(2)))
        orig = [p.read_bytes() for p in (a,b)]
        run = subprocess.run([sys.executable,"-B",str(ROOT/"scripts/teardown.py"),
                              "diff","--old",str(a),"--new",str(b),"--out",str(out)],
                             capture_output=True,text=True,encoding="utf-8",check=True,
                             env={**os.environ,"PYTHONUTF8":"1"})
        self.assertIn("重新分析",run.stderr)
        result = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(result["events"],[])
        self.assertEqual(orig,[p.read_bytes() for p in (a,b)])


if __name__=="__main__":
    unittest.main()
