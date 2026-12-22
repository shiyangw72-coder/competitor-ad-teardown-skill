#!/usr/bin/env python3
"""Self-tests for normalize_ads.py. Run: python3 tests/run_tests.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from normalize_ads import dedupe, is_catalog, load_ads, normalize, report_skeleton  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    return bool(cond)


def main():
    ok = True
    ads = normalize(load_ads(os.path.join(HERE, "sample_ads.json")))
    deduped = dedupe(ads)
    ok &= check("sample loads 3 ads", len(ads) == 3)
    ok &= check("variants dedupe to 2 families", len(deduped) == 2)
    a = [x for x in deduped if x["publisher"] == "Brand A"][0]
    ok &= check("variant count counted", a["variant_count"] == 2)
    ok &= check("earliest representative kept", a["start_date"] == "2026-01-05")
    ok &= check("video media detected", a["media_type"] == "video")

    # nested shape {"data": {"ads": [...]}} and hd_url/display_format aliases
    import json
    import tempfile
    nested = {"data": {"ads": [{
        "ad_archive_id": "9", "page_name": "Brand C", "start_date": "2026-01-01",
        "body": "x", "title": "y", "display_format": "VIDEO",
        "videos": [{"hd_url": "https://example.com/c.mp4"}],
    }]}}
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(nested, f)
        path = f.name
    ads2 = normalize(load_ads(path))
    ok &= check("nested data.ads loads", len(ads2) == 1)
    ok &= check("display_format normalized", ads2[0]["media_type"] == "video")
    ok &= check("hd_url extracted", ads2[0]["videos"] == ["https://example.com/c.mp4"])
    os.unlink(path)

    # empty sample must warn, not emit meaningless percentages
    empty_report = report_skeleton([], [], "nothing", "US")
    ok &= check("empty sample warns", "样本为空" in empty_report)
    ok &= check("empty sample has no fake share", "头部发布者占比" not in empty_report)

    reg = normalize([
        {"id": "1", "publisher": "A", "body": "x", "title": "t", "media_type": "catalog_ad", "start_date": "2026-01-01"},
        {"id": "2", "publisher": "B", "body": "y", "title": "t", "media_type": "video", "start_date": "2026-06-01", "end_date": "2026-01-01"},
        {"id": "3", "publisher": "C", "body": "same", "title": "same", "media_type": "catalog", "start_date": "2026-01-01"},
        {"id": "4", "publisher": "C", "body": "same", "title": "same", "media_type": "video", "start_date": "2026-02-01"},
    ])
    ok &= check("catalog_ad recognized as catalog", is_catalog(reg[0]))
    ok &= check("end before start gives no fabricated days", reg[1]["days_running"] is None)
    ok &= check("same copy catalog vs video stay separate", len(dedupe(reg)) == 4)
    print("ALL PASS" if ok else "FAILURES PRESENT")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
