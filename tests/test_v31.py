"""Release regressions. No network or real keys are used."""
from datetime import date
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import install
import build_release
import normalize_ads as n
import sampling
import scavio
import sources
import teardown as app

DAY = date(2026, 12, 22)
KEY = "offline-fixture-credential-0041"
URL = "https://ads.tiktok.com/business/creativecenter/topads/7360523332113055752/pc/en"


def row(id="111", **fields):
    return dict(dict(id=id, publisher="Example", country="MX", platform="meta", is_active=True,
                     keyword="same row", body=["first", "second"], title=["one", "two"]), **fields)


class CopyTests(unittest.TestCase):
    def groups(self, **fields):
        return n.dedupe(n.normalize([row(), row("222", **fields)], DAY))

    def test_body_tail_differs(self):
        self.assertEqual(len(self.groups(body=["first", "another"])), 2)

    def test_title_tail_differs(self):
        self.assertEqual(len(self.groups(title=["one", "another"])), 2)

    def test_full_aliases(self):
        self.assertEqual(len(self.groups(body=None, title=None,
            ad_creative_bodies=["FIRST", "second"], ad_creative_link_titles=["one", "two"])), 1)

    def test_preserve_order_and_repeated_slots(self):
        for arr in (["second","first"], ["first","second","first"],["first","first","second"]):
            self.assertEqual(len(self.groups(body=arr)), 2)

    def test_carousel_second_card(self):
        first = row(cards=[{"body":"a"}, {"headline":"x"}])
        second = row("222", cards=[{"body":"a"}, {"headline":"y"}])
        self.assertEqual(len(n.dedupe(n.normalize([first,second],DAY))), 2)

    def test_single_id_keyword_hits_keep_versions(self):
        rows = [row(),row(body=["first","more"],keyword="other"),row("222")]
        groups = n.dedupe(n.normalize(rows,DAY))
        self.assertEqual(len(groups),2)
        self.assertEqual(sum(g["variant_count"] for g in groups),2)
        self.assertEqual(sum(g["hit_count"] for g in groups),3)


class Files(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def batch(self, data, **kwargs):
        path = self.tmp/"raw.json"
        out = self.tmp/("new"+str(len(list(self.tmp.iterdir()))))
        n.write_json(path, data)
        self.assertEqual(app.analyze([path],out,DAY,**kwargs),0)
        return json.loads((out/"snapshot.json").read_text(encoding="utf-8"))

    def test_file_query_changes_even_with_same_rows(self):
        for name in ("query","keyword","search_terms"):
            a,b = (self.batch({"data":[row()],name:q}) for q in ("coffee","tea"))
            self.assertEqual(app.compare(a,b)["scope_status"],"changed")
            self.assertEqual(app.compare(a,b)["events"],[])

    def test_file_keyword_inherited(self):
        a = self.batch(dict(data=[{"id":"123"}],keyword="term",country="DE",platform="meta"))
        r = a["observations"][0]
        self.assertEqual((r["keyword"],r["country"],r["platform"]),("term","DE","meta"))

    def test_query_log_zero_rows(self):
        a,b = (self.batch({"data":[],"query_log":[dict(query=q)]}) for q in ("coffee","tea"))
        self.assertIs(app.compare(a,b)["scope_changed"],True)

    def test_default_zero_rows(self):
        a,b = (self.batch([], keyword=q) for q in ("coffee","tea"))
        self.assertIs(app.compare(a,b)["scope_changed"],True)

    def test_nested_file_query(self):
        a,b = (self.batch({"data":{"ads":[],"query":{"keyword":q}}}) for q in ("cat","dog"))
        self.assertIs(app.compare(a,b)["scope_changed"],True)

    def test_filter_and_country_changes(self):
        a,b = (self.batch(dict(query="coffee",data=[],filters=dict(active_status=s)))
               for s in ("all","active"))
        self.assertTrue(app.compare(a,b)["scope_changed"])
        c,d = (self.batch(dict(query="coffee",data=[],country=cc)) for cc in ("MX","CO"))
        self.assertTrue(app.compare(c,d)["scope_changed"])

    def test_cost_and_observation_are_not_filters(self):
        a = self.batch(dict(query=" Tea ",cost=5,data=[],observed_at="2026-11-01"))
        b = self.batch(dict(query="tea",cost=2,data=[],truncated=True))
        result = app.compare(a,b)
        self.assertEqual(result["scope_status"],"same")
        self.assertTrue(result["coverage_warning"])

    def test_no_query_is_unknown(self):
        for obj in ([],{"data":[],"country":"MX","platform":"meta"}):
            a = self.batch(obj)
            self.assertIsNone(app.compare(a,a)["scope_changed"])

    def test_notices_and_versions_installed(self):
        install.install(ROOT,self.tmp/"skills")
        dest = self.tmp/"skills"/install.NAME
        for k in ("NOTICE.md","LICENSE","skill.yaml","SKILL.md","examples/public-copy.json"):
            self.assertEqual((dest/k).read_bytes(),(ROOT/k).read_bytes())
        for k in ("skill.yaml","SKILL.md"):
            self.assertIn(f'version: "{app.VERSION}"',(dest/k).read_text(encoding="utf-8"))
        self.assertIn("metadata:\n  version:",(dest/"SKILL.md").read_text(encoding="utf-8"))
        files = install.FILES + build_release.EXTRA
        self.assertEqual(len(files),len(set(files)))
        self.assertTrue(all((ROOT/f).is_file() for f in files))

    def test_upgrade_restores_notice_keeps_notes(self):
        parent = self.tmp/"skills"
        install.install(ROOT,parent)
        dest = parent/install.NAME
        (dest/"NOTICE.md").unlink()
        (dest/"notes.txt").write_text("mine",encoding="utf-8")
        old = install.install(ROOT,parent,force=True)
        self.assertEqual((dest/"NOTICE.md").read_bytes(),(ROOT/"NOTICE.md").read_bytes())
        for d in (dest,old):
            self.assertEqual((d/"notes.txt").read_text(encoding="utf-8"),"mine")

    def test_cli_preview_never_calls_service(self):
        path = self.tmp/"preview.json"
        with patch.object(sys,"argv",["scavio","--query","baskets","--country","MX","--out",str(path)]), \
                patch.object(scavio,"collect") as call:
            self.assertEqual(scavio.main(),0)
            call.assert_not_called()
        self.assertFalse(path.exists())

    def test_same_declared_query_can_return_no_ads(self):
        base = dict(country="MX",platform="meta",keyword="same row")
        a = self.batch(dict(base,data=[row()]))
        b = self.batch(dict(base,data=[]))
        result = app.compare(a,b)
        self.assertEqual(result["scope_status"],"same")
        self.assertEqual(result["events"][0]["events"],["not_seen"])

    def test_captured_demo_not_accepted(self):
        for flag in ({"sample":True},{"status":"sample"},{"status":"planned"},{"status":"preview"}):
            p = self.tmp/"captured.json"
            n.write_json(p,dict(flag,data=[row()]))
            with self.assertRaises(ValueError):
                n.load_ads(p)

    def test_scavio_cli_through_analyze(self):
        p = self.tmp/"web.json"
        argv = ["scavio","--query","baskets","--country","MX","--out",str(p),"--execute"]
        with patch.object(sys,"argv",argv), patch.dict(os.environ,{"SCAVIO_API_KEY":KEY}), \
                patch.object(scavio,"build_opener") as opener:
            resp = opener.return_value.open.return_value.__enter__.return_value
            resp.read.return_value = json.dumps(page()).encode("utf-8")
            self.assertEqual(scavio.main(),0)
        out = self.tmp/"result"
        self.assertEqual(app.analyze([p],out,date.today()),0)
        info = json.loads((out/"snapshot.json").read_text(encoding="utf-8"))
        self.assertEqual(info["queries"][0]["cost"],1)
        self.assertEqual(info["markets"][0]["qualified"],1)
        self.assertIn("原平台未复核",(out/"summary.md").read_text(encoding="utf-8"))
        for file in out.iterdir():
            self.assertNotIn(KEY,file.read_text(encoding="utf-8"))

    def test_tiktok_direct_stdin(self):
        f = self.tmp/"out.json"
        record = dict(id="7360523332113055752",detail_seen=True,ad_caption="prueba",
                      caption_evidence="una prueba",brand="Example")
        subprocess.run([sys.executable,"-B",str(ROOT/"scripts/sources.py"),"capture","--fields","-",
                        "--url",URL,"--out",str(f)],input=json.dumps(record),text=True,check=True)
        r = n.load_ads(f)[0]
        self.assertEqual(r["body"],"prueba")
        self.assertIsNone(r["is_active"])


class SamplingTests(unittest.TestCase):
    def test_noise_before_and_after(self):
        rows = [row(str(i), auto_relevant=i>=8, relevant=i>=12) for i in range(20)]
        k = sampling.audit(n.normalize(rows,DAY))["keywords"][0]
        self.assertEqual((k["before"]["rate"],k["after"]["rate"],k["decision"]),(.4,.6,"separate"))

    def test_stable_and_limited(self):
        rows = n.normalize([row(str(i)) for i in range(45)]+[row("0")],DAY)
        k = sampling.audit(rows)["keywords"][0]
        self.assertEqual(k,sampling.audit(list(reversed(rows[:-1])))["keywords"][0])
        self.assertEqual((k["sample_size"],k["unique_records"]),(20,45))
        self.assertEqual(k["decision"],"needs_review")
        self.assertIsNone(k["after"]["rate"])

    def test_independent_sellers(self):
        rows = [row(str(i),seller=s,body=str(i),entity_id="one",relevant=True,angle="sale")
                for i,s in enumerate(["service","service","product_b2b"])]
        sellers = sampling.audit(n.normalize(rows, DAY))["sellers"]
        self.assertEqual(len(sellers),2)
        self.assertTrue(all(x["entity_counts_by_angle"]["sale"]==1 for x in sellers))


class TikTokTests(unittest.TestCase):
    def test_reject_wrong_id_caption_or_unverified_detail(self):
        obj = dict(id="7360523332113055752",detail_seen=True,ad_caption="words",caption_evidence="words")
        for change in [dict(id="123"),dict(ad_caption="word not seen"),dict(detail_seen=False)]:
            with self.assertRaises(ValueError):
                sources.capture_fields(dict(obj,**change),URL,DAY)

    def test_region_never_from_query(self):
        obj = dict(id="7360523332113055752",detail_seen=True,ad_caption="words",
                   caption_evidence="words",region="View all (4)")
        self.assertEqual(sources.capture_fields(obj,URL+"?countryCode=US",DAY)["country"],"??")

    def test_inline_chinese_and_spanish(self):
        for text in ("关于此广告\n品牌名称：Sample\n广告文案：ok\n广告效果",
                     "Acerca de este anuncio\nTexto del anuncio: ok\nRendimiento del anuncio"):
            self.assertEqual(sources.capture_tiktok(text,URL,DAY)["body"],"ok")

    def test_stop_on_ambiguous_or_new_layout(self):
        for text in ("Ad caption\ncopy","关于此广告\n广告标题：测试\n广告表现",
                     "About this ad\nAd caption\nx\nAd caption\ny\nAd performance"):
            with self.assertRaises(ValueError):
                sources.capture_tiktok(text,URL,DAY)


def page(ad="101",more=False,balance=4):
    ads = [] if not ad else [dict(ad_archive_id=ad,page_id="456",page_name="Example",
                                  body="Synthetic words",caption="store.invalid",is_active=True,
                                  videos=[{"hd_url":"https://example.org/test.mp4?token=private"}])]
    return dict(data=dict(ads=ads,has_next_page=more,next_cursor="mock-next" if more else None,
                          count=len(ads),total_results=1000,total_is_capped=True),
                credits_used=1,credits_remaining=balance)


class ScavioTests(unittest.TestCase):
    def fetch(self, call, pages=2):
        return scavio.collect("search","baskets","MX","active",pages,KEY,
                              exact=True,get=call,delay=0)

    def test_page_request_and_billing(self):
        call = Mock(side_effect=[page(more=True),page("102",balance=3)])
        res = self.fetch(call)
        self.assertEqual((len(res["data"]),res["cost"],res["remaining"]),(2,2,3))
        self.assertTrue(res["total_is_capped"])
        self.assertFalse(res["truncated"])
        self.assertEqual(call.call_args_list[0].args[1],dict(query="baskets",country="MX",
                         active_status="active",search_type="keyword_exact_phrase"))
        self.assertEqual(call.call_args_list[1].args[1],dict(query="baskets",cursor="mock-next"))
        for s in (KEY,"mock-next","token=private"):
            self.assertNotIn(s,n.dump(res))
        record = n.normalize(res["data"],date.today())[0]
        self.assertEqual(record["videos"],["https://example.org/test.mp4"])
        entry = app.copy_bank([record])[1][0]
        self.assertIn("原平台未复核",entry["source_status"])
        self.assertIn("<option>"+entry["source_status"]+"</option>",app.render([entry]))

    def test_fixed_host_bearer_post(self):
        with patch.object(scavio,"build_opener") as opener:
            response = opener.return_value.open.return_value.__enter__.return_value
            response.read.return_value = json.dumps(page()).encode("utf-8")
            scavio.post("search",{"query":"demo"},KEY)
            req = opener.return_value.open.call_args.args[0]
            self.assertEqual(req.full_url,"https://api.scavio.dev/api/v1/meta-ads/search")
            self.assertEqual(req.get_method(),"POST")
            self.assertEqual(req.get_header("Authorization"),"Bearer "+KEY)
            self.assertEqual(json.loads(req.data),{"query":"demo"})
            self.assertIsInstance(opener.call_args.args[0],sources.NoRedirect)

    def test_no_key_no_request(self):
        call = Mock()
        with self.assertRaises(scavio.SourceFailure):
            scavio.collect("search","demo","US","active",1,None,get=call)
        call.assert_not_called()

    def test_limit_credits_and_unknown_prices(self):
        for count,balance,spent,reason in [(1,2,1,"page_limit"), (4,0,1,"credits_exhausted"),
                                         (4,None,1,"verify_billing"), (4,4,2,"verify_billing")]:
            call = Mock(return_value=dict(page(more=True,balance=balance),credits_used=spent))
            result = self.fetch(call,count)
            self.assertEqual(result["stop_reason"],reason)
            self.assertTrue(result["truncated"])
            self.assertEqual(call.call_count,1)

    def test_429_after_success_is_partial(self):
        call = Mock(side_effect=[page(more=True),scavio.SourceFailure("HTTP_429")])
        res = self.fetch(call)
        self.assertEqual((res["status"],res["failed_page"],len(res["data"])),("partial",2,1))
        self.assertIsNone(res["remaining"])
        with self.assertRaises(ValueError):
            n.check_error(res)

    def test_upstream_failure_never_looks_empty(self):
        for invalid in (dict(error="denied"),dict(data={"ads":[]}),dict(data=None),
                        dict(page(),debug=KEY),dict(page(),data=dict(page()["data"],count=5))):
            with self.assertRaises(scavio.SourceFailure) as err:
                self.fetch(Mock(return_value=invalid))
            self.assertNotIn(KEY,str(err.exception))

    def test_reject_unverified_sample(self):
        with self.assertRaises(scavio.SourceFailure):
            self.fetch(Mock(return_value=dict(page(),status="sample")))

    def test_accepted_zero(self):
        empty = page(None)
        empty["data"].update(total_results=0,total_is_capped=False)
        self.assertEqual(self.fetch(Mock(return_value=empty))["data"],[])

    def test_detail_and_advertiser(self):
        for mode,query,body in [("advertiser","456",page()),("ad","101",dict(data=page()["data"]["ads"][0]))]:
            call = Mock(return_value=body)
            res = scavio.collect(mode,query,"US","all",1,KEY,get=call)
            self.assertEqual(res["data"][0]["country"],"??" if mode=="ad" else "US")
            with self.assertRaises(scavio.SourceFailure):
                scavio.collect(mode,"999","US","all",1,KEY,get=call)

    def test_caption_is_not_body(self):
        response = page()
        response["data"]["ads"][0]["body"] = None
        r = self.fetch(Mock(return_value=response))
        self.assertEqual(n.normalize(r["data"],date.today())[0]["body"],"")

    def test_repeated_pages_and_cursor_stop(self):
        for ad,reason in (("101","repeated_page"),("102","missing_or_repeated_cursor")):
            call = Mock(side_effect=[page(more=True),page(ad,more=True)])
            res = self.fetch(call,4)
            self.assertEqual(res["stop_reason"],reason)
            self.assertEqual(call.call_count,2)


if __name__=="__main__":
    unittest.main()
