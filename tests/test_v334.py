"""Offline acceptance cases for 3.3.4. No accounts, real data or network calls."""
import contextlib
from datetime import date
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import normalize_ads as n
import scavio
import teardown as app
import tiktok as tt

DAY=date(2026,12,22)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def row(**kw):
    return dict(dict(platform="meta",country="MX",id="1001",publisher="Test",body="Baskets",
                     observed_at=DAY.isoformat(),is_active=True),**kw)


class LocalExport(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path=Path(folder.name)
        self.index=0

    def analyze(self,data,notes=None,rc=0):
        self.index+=1
        p=self.path/f"{self.index}.json"
        n.write_json(p,data)
        paths=[]
        if notes:
            paths.append(self.path/"notes.json")
            n.write_json(paths[0],notes)
        out=p.with_suffix("")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(app.analyze([p],out,DAY,notes=paths),rc)
        return out

    def test_mixed_queries_only_accept_matching_successful_data(self):
        logs=[dict(keyword="one",status="ok"),dict(keyword="two",status_code=429)]
        data=[row(keyword="one"),row(id="1002",keyword="two"),row(id="1003")]
        out=self.analyze(dict(data=data,query_log=logs),rc=2)
        snap=read(out/"snapshot.json")
        self.assertEqual([a["id"] for a in snap["observations"]],["1001"])
        self.assertEqual([x["row"] for x in snap["rejected"]],[2,3])
        self.assertTrue(app.compare(snap,snap)["coverage_warning"])
        self.assertIn("429",(out/"summary.md").read_text(encoding="utf-8"))

    def test_failed_nested_log_rejected(self):
        with self.assertRaises(ValueError):
            self.analyze(dict(data=dict(ads=[],query_log=[dict(status="timeout")])))

    def test_explicit_zero_survives(self):
        out=self.analyze(dict(data=[],query_log=[dict(keyword="coffee",status="zero")]))
        self.assertEqual(read(out/"snapshot.json")["observations"],[])

    def test_cutoff_does_not_establish_order(self):
        a,b=[read(self.analyze([r])/"snapshot.json") for r in (
             row(observed_at=None),row(is_active=False))]
        change=app.compare(a,b)
        self.assertFalse(change["events"])
        self.assertEqual(change["status_review"][0]["reason"],"missing_or_unordered_observation_dates")

    def test_file_observation_can_confirm_change(self):
        a,b=[read(self.analyze(dict(observed_at=d,data=[dict(id="102",is_active=v)]))/"snapshot.json")
             for d,v in (("2026-12-20",True),("2026-12-21",False))]
        self.assertEqual(app.compare(a,b)["events"][0]["events"],["confirmed_inactive"])

    def test_local_ids_prevent_note_collisions(self):
        rows=[row(id="",local_id=k) for k in ("left","right")]
        refs=read(self.analyze(rows)/"evidence-template.json")
        self.assertEqual(len({a["ref"] for a in refs}),2)
        rows[0].update(angle="design",seller="local",review=dict(translation="收纳篮"))
        self.assertEqual(refs,read(self.analyze(rows)/"evidence-template.json"))

    def test_carousel_exact_version_and_cta(self):
        src=row(cards=[dict(title="First"),dict(title=["Buy","Wholesale"],cta="Contact")],
                review=dict(excerpt="Wholesale",excerpt_card=2,excerpt_version=2,excerpt_field="title"))
        out=self.analyze([src])
        card=read(out/"copy-bank.json")[0]
        self.assertEqual((card["excerpt_card"],card["excerpt_version"],card["title"],card["cta"]),
                         (2,2,"Wholesale","Contact"))
        for f in ("copy-bank.html","copy-bank.md"):
            self.assertIn("轮播第 2 张",(out/f).read_text(encoding="utf-8"))

    def test_carousel_forged_position_rejected(self):
        with self.assertRaises(ValueError):
            self.analyze([row(cards=[dict(title="first"),dict(title="second")],
                              review=dict(excerpt="first",excerpt_card=2))])

    def test_same_words_different_fields(self):
        out=self.analyze([row(body="Sample",title="Sample",review=dict(excerpt="Sample"))])
        self.assertEqual(len(read(out/"copy-bank.json")[0]["excerpt_matches"]),2)

    def test_localized_meta_detail_not_counted_as_extra_market(self):
        detail=row(country="??",provider="scavio",source_type="scavio_api",keyword="ad=1001")
        out=self.analyze([detail,row(),row(country="US")])
        snap=read(out/"snapshot.json")
        self.assertEqual(snap["unique_ad_ids"],1)
        self.assertEqual(len(snap["supplemental_details"]),1)
        self.assertEqual({m["country"] for m in snap["markets"]},{"US","MX"})
        self.assertEqual(snap["supplemental_details"][0]["matched_markets"],[])

    def test_no_join_across_platform_or_day(self):
        detail=row(country="??",source_type="detail")
        snap=read(self.analyze([detail,row(platform="tiktok"),row(observed_at="2026-12-21")])/"snapshot.json")
        self.assertEqual(snap["supplemental_details"],[])

    def test_preserve_unmatched_detail(self):
        snap=read(self.analyze([row(country="??",source_type="detail")])/"snapshot.json")
        self.assertEqual(len(snap["observations"]),1)
        self.assertEqual(snap["observations"][0]["country"],"??")

    def test_name_provenance_and_conflicts(self):
        d=row(mode="detail",publisher="")
        c=read(self.analyze([d,row()])/"copy-bank.json")[0]
        self.assertEqual(c["publisher_origin"]["row"],2)
        c=read(self.analyze([d,row(),row(publisher="Another")])/"copy-bank.json")[0]
        self.assertEqual(c["publisher_conflict"],["Another","Test"])

    def test_notes_are_order_independent_and_preserve_raw(self):
        rows=[row(),row(mode="detail",transcript="Original speech",transcript_source="Provider")]
        note=read(self.analyze(rows)/"evidence-template.json")[0]
        note.update(transcript=[dict(start=1,end=2,text="Corrected speech")],transcript_source="Reviewed")
        for order in (rows,rows[::-1]):
            out=self.analyze(order,note)
            result=read(out/"copy-bank.json")[0]
            self.assertEqual(result["transcript_source"],"Reviewed")
            self.assertIn("Corrected speech",result["transcript"])
            self.assertTrue(result["transcript_conflict"])
            self.assertIn("Original speech",(out/"snapshot.json").read_text(encoding="utf-8"))

    def test_do_not_attach_missing_source(self):
        rows=[row(transcript="ABC",transcript_source="Old")]
        note=read(self.analyze(rows)/"evidence-template.json")[0]
        note.update(transcript="Updated")
        self.assertEqual(read(self.analyze(rows,note)/"evidence.json")[0]["transcript_source"],"未注明来源")
        note.update(transcript=None,transcript_source="Reviewed")
        with self.assertRaises(ValueError):
            self.analyze(rows,note)

    def test_tiktok_provider_speech(self):
        obs=tt.map_row(dict(ad_id="202512",title="Catalog",transcript="Hello",transcript_source="Provider"),"MX","q")
        c=read(self.analyze([obs])/"copy-bank.json")[0]
        self.assertEqual((c["transcript"],c["transcript_source"]),("Hello","Provider"))

    def test_observation_same_id_new_media(self):
        def page(url,page_id):
            return dict(credits_remaining=9-page_id,credits_used=1,
                        data=dict(has_next_page=True,next_cursor=f"c{page_id}",
                                  ads=[dict(ad_archive_id="901",body="A",videos=[url])]))
        get=Mock(side_effect=[page("a.mp4",1),page("b.mp4",2)])
        r=scavio.collect("search","baskets","MX","active",5,"offline-key-value",get=get,delay=0)
        self.assertEqual(get.call_count,2)
        self.assertEqual(r["unique_ads"],1)
        self.assertTrue(r["truncated"])
        self.assertEqual([a["videos"][0] for a in r["data"]],["a.mp4","b.mp4"])
        self.assertEqual(r["cost"],sum(p["credits_used"] for p in r["pages"]))

    def test_checkpoint_exists_before_follow_up(self):
        f=self.path/"checkpoint.json"
        def get(mode,params,key):
            if "cursor" in params:
                self.assertEqual(read(f)["status"],"partial")
                self.assertEqual(read(f)["pages"][0]["accepted"],1)
                with self.assertRaises(ValueError):
                    n.load_ads(f)
                raise scavio.SourceFailure("HTTP_429")
            return dict(credits_used=1,credits_remaining=9,
                        data=dict(ads=[dict(ad_archive_id="500")],has_next_page=True,next_cursor="c1"))
        r=scavio.collect("search","basket","MX","active",2,"offline-key-value",get=get,
                         checkpoint=lambda d:scavio.save(f,d),delay=0)
        self.assertEqual(r["stop_reason"],"HTTP_429")
        self.assertEqual(len(r["data"]),1)


    def test_placeholder_only_carousel_is_not_copy(self):
        data=[row(body="",cards=[dict(title="{{product.name}}")])]
        out=self.analyze(data)
        self.assertEqual(read(out/"copy-bank.json"),[])
        self.assertEqual(read(out/"snapshot.json")["markets"][0]["catalog"],1)

    def test_multiple_versions_one_ad_visible_locations(self):
        rows=[row(body="First version"),row(body="Updated version"),row(body="First version")]
        out=self.analyze(rows)
        cards=read(out/"copy-bank.json")
        self.assertEqual(len(cards),1)
        self.assertEqual(len(cards[0]["copy_versions"]),2)
        self.assertIn("同编号文案记录",(out/"copy-bank.html").read_text(encoding="utf-8"))
        self.assertEqual(read(out/"snapshot.json")["markets"][0]["ad_records"],1)

    def test_same_day_is_not_a_confirmed_stop(self):
        old=read(self.analyze([row()])/"snapshot.json")
        new=read(self.analyze([row(is_active=False)])/"snapshot.json")
        diff=app.compare(old,new)
        self.assertFalse(diff["events"])
        self.assertEqual(len(diff["status_review"]),1)

    def test_charged_duplicate_page_with_cursor_keeps_balance(self):
        def page(ids,remaining):
            return dict(credits_used=1,credits_remaining=remaining,
                        data=dict(has_next_page=True,next_cursor="cursor"+str(remaining),
                                  ads=[dict(ad_archive_id=i,body="A") for i in ids]))
        get=Mock(side_effect=[page(["501","502"],9),page(["502","501"],8)])
        result=scavio.collect("search","baskets","MX","active",4,"offline-test-key",get=get,delay=0)
        self.assertEqual(result["remaining"],8)
        self.assertEqual(result["pages"][-1]["accepted"],0)
        self.assertEqual(result["pages"][-1]["issue"],"repeated_page")
        self.assertEqual(result["cost"],sum(x["credits_used"] for x in result["pages"]))


if __name__=="__main__":
    unittest.main()

