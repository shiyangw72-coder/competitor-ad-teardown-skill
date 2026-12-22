"""Contract checks for the guided command. No service or real account required."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import unittest
from unittest.mock import patch
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
sys.path.insert(0,str(ROOT/"tests"))
import delivery
import guided
import live_linkedin
import research
import scavio
import teardown
import transcribe
from test_v340 import Local,ad,read,PNG,CFG,DAY,evaluate

class Guided(Local):
    def args(self,*parts):
        parser=argparse.ArgumentParser()
        guided.commands(parser.add_subparsers())
        return parser.parse_args(["run","--out",str(self.out),*map(str,parts)])

    def step(self,*parts):
        return guided.run(self.args(*parts),teardown.analyze)

    def test_screen_batch(self):
        p=self.write("ads.json",[ad(i,relevant=None) for i in range(34)])
        cmd=["--input",p,"--product","pump"]
        self.assertEqual(self.step(*cmd),2)
        f=self.out/"screen.json"
        rows=read(f)
        self.assertEqual(len(rows),8)
        self.assertFalse((self.out/"review.json").exists())
        for r in rows:r.update(decision="direct",reason="Industrial supplier")
        self.write(f,rows)
        self.assertEqual(self.step(*cmd),2)
        self.assertEqual(len(read(self.out/"screen-2.json")),8)
        self.assertEqual(read(f),rows)

    def test_review_and_resume(self):
        p=self.write("a.json",[ad(relevant=None)])
        args=["--input",p,"--task","copy"]
        self.assertEqual(self.step(*args),2)
        f=self.out/"screen.json"
        rows=read(f)
        rows[0].update(decision="direct",reason="Explicit pump")
        self.write(f,rows)
        self.assertEqual(self.step(*args),2)
        self.assertEqual(self.step(),2)
        self.assertTrue((self.out/"attempt-1/result/partial.md").exists())
        f=self.out/"review.json"
        form=read(f)
        form.update(reviewer="Alex",limitations="One observation",next_step="Visit the company")
        form["copies"][0].update(translation="工业水泵",structure="项目场景",risk="规格未披露")
        self.write(f,form)
        self.assertEqual(self.step(),0)
        package=self.out/"attempt-2/result"
        self.assertEqual(delivery.verify(package),0)
        self.write(package/"evidence.json",[])
        self.assertEqual(delivery.verify(package),2)

    def test_scope_changed(self):
        p=self.write("a.json",[ad()])
        self.step("--input",p,"--task","copy")
        with self.assertRaises(ValueError):
            self.step("--input",p,"--task","media")

    def test_changed_capture(self):
        p=self.write("a.json",[ad()])
        self.step("--input",p,"--task","media")
        self.write(self.out/"assets/captures.json",[])
        with self.assertRaises(ValueError):
            self.step()

    def test_no_fetch_by_default(self):
        p=self.write("a.json",[ad()])
        with patch.object(guided.assets,"fetch",side_effect=AssertionError):
            self.assertEqual(self.step("--input",p,"--task","media"),2)
        self.assertIn("未取得", (self.out/"NEXT.md").read_text(encoding="utf8"))

    def test_topads_without_permission(self):
        with self.assertRaises(ValueError):
            self.step("--url","https://ads.tiktok.com/business/creativecenter/topads/12345/pc/en")
        self.assertFalse(self.out.exists())

    def test_no_extra_domain(self):
        with self.assertRaises(ValueError):
            self.step("--url","https://example.org/abc","--fetch")

    def test_public_id_cache(self):
        url="https://ads.tiktok.com/business/creativecenter/topads/123456/pc/en"
        def card(u,proxy,media):
            media["video"]="https://cdn.tiktokcdn.com/file?signature=private-example"
            return dict(id="123456",publisher="Ad Maker",source_url=u)
        args=self.args("--url",url,"--fetch")
        with patch.object(guided.sources,"public_card",side_effect=card) as get:
            f=guided.cards(args)[0]
            self.assertEqual(guided.cards(args),[f])
            get.assert_called_once()
            self.assertNotIn("private-example",f.read_text())
            with self.assertRaises(ValueError):
                guided.cards(self.args("--url",url.replace("123456","222222"),"--fetch"))

    def test_linkedin_archive_identity(self):
        source='<article><a href="https://www.linkedin.com/ad-library/detail/321"><img src="assets/ads/321.jpg"></a><div class="lx-advertiser">Demo Corp</div><p class="lx-body">Parts &amp; service</p></article>'
        result=live_linkedin.extract(source,"321")
        self.assertFalse(result["source_checked"])
        self.assertIsNone(result["is_active"])
        self.assertEqual(result["body"],"Parts & service")
        with self.assertRaises(ValueError):
            live_linkedin.extract(source,"123")

    def test_no_archived_market_claim(self):
        self.analyze([ad(source_type="linkedin_archive",provider="demandgap",platform="linkedin")])
        self.prepare()
        self.assertIn("第三方存档",self.finish())

    def test_weak_organization_label(self):
        rows,_,_=evaluate([ad(entity_basis="同业网站上写的公司名称")])
        self.assertFalse(rows[0]["verified_entity"])

    def test_related_organizations(self):
        rows,_,_=evaluate([ad(i,entity_id="Parent",entity_basis="https://group.example/about") for i in [1,2]])
        self.assertTrue(rows[0]["verified_entity"])
        self.assertEqual(rows[0]["verified_entity"],rows[1]["verified_entity"])

    def test_attribution_required(self):
        self.analyze([ad(entity_id="",entity_basis="")])
        self.prepare()
        self.assertIn("缺主体依据",self.finish())

    def test_attribution_must_match_page(self):
        plan=self.analyze([ad(entity_id="",entity_basis="")])
        plan["subjects"][plan["copies"][0]["ref"]]=dict(name="Unsupported",quote="© Unsupported")
        self.prepare()
        self.assertIn("缺主体依据",self.finish())

    def test_evidence_includes_page(self):
        self.analyze()
        self.prepare()
        self.finish(True)
        card=read(self.out/"evidence.json")[0]
        self.assertTrue(card["landing_review"]["visited"])
        self.assertEqual(card["entity"]["id"],"Firm1")
        self.assertEqual(len(card["reviews"]),2)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"media tools")
    def test_audio_cannot_be_omitted(self):
        self.analyze([ad(media_type="video")])
        self.prepare(video=True)
        rows=read(self.notes)
        next(r for r in rows if "listen" in r).update(listen=[],heard="")
        self.write(self.notes,rows)
        self.assertIn("必须回听",self.finish())

    def test_no_implicit_model_download(self):
        with self.assertRaises(ValueError):
            transcribe.local(self.base/"speech.wav",self.base/"missing.bin","en")

    def test_secure_storage_adapter(self):
        with patch.dict(sys.modules,{"keyring":SimpleNamespace(get_password=lambda s,a:s+"-"+a)}):
            self.assertEqual(scavio.credential("account"),"scavio-account")

    def test_no_key_material_in_error(self):
        def fail(*_):
            raise RuntimeError("fake-sensitive-value")
        with patch.dict(sys.modules,{"keyring":SimpleNamespace(get_password=fail)}):
            with self.assertRaises(scavio.SourceFailure) as problem:
                scavio.credential("local")
            self.assertNotIn("fake-sensitive-value",str(problem.exception))

