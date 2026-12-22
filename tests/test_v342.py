"""Release entry points, player matching and review boundaries. No live calls."""
import contextlib
from datetime import date
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import inspect_assets as assets
import normalize_ads as n
import research
import sources
import teardown

KEY="1234567891011121314"
BASE="https://ads.tiktok.com/business/creativecenter/topads/"+KEY+"/pc/en"
CDN="https://media.tiktokcdn.com/video?signature=private-example"
CARD=dict(id=KEY,publisher="School",body="Explore the course.")

def player(**args):
    ad=dict(id=KEY,brandName="School",adTitle="Explore the course.",vid="clip",
            videoInfo=dict(vid="clip",videoUrl={"720p":CDN},cover=CDN.replace("video","photo")))
    ad.update(args)
    data=json.dumps(dict(props=dict(pageProps=dict(data=dict(baseDetail=ad)))))
    return '<script id="__NEXT_DATA__" type="application/json">'+data+'</script>'

class Installer(unittest.TestCase):
    def test_readme_commands(self):
        for doc in ["README.md","README.en.md","START.md"]:
            start=(ROOT/doc).read_text(encoding="utf8")[:1800]
            for line in ["scripts/install.py --agent codex --check",
                         "npx --yes skills add . -a codex -g -y --copy",
                         "npx skills add shiyangw72-coder/competitor-ad-teardown-skill"]:
                self.assertIn(line,start)
            self.assertIn("404",start)

    def run_install(self,folder,*flags):
        return subprocess.run([sys.executable,"-B",str(ROOT/"scripts/install.py"),"--target",
                               str(folder),"--check",*flags],check=True,capture_output=True,
                               encoding="utf8",timeout=60).stdout

    def test_check_installed_copy(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)/"skills"
            result=self.run_install(base)
            self.assertIn("Installation verified",result)
            self.assertIn(teardown.VERSION,result)
            self.assertTrue((base/"competitor-ad-teardown/NOTICE.md").is_file())
            self.assertFalse(list(base.rglob("copy-bank.json")))

    def test_dry_run_skips_check(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)/"empty"
            self.assertNotIn("Installation verified",self.run_install(base,"--dry-run"))
            self.assertFalse(base.exists())

    def test_live_check_is_opt_in(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/"preview"
            result=subprocess.run([sys.executable,"-B",str(ROOT/"tests/live_media.py"),"--out",str(dest)],
                                  check=True,capture_output=True,timeout=20)
            self.assertIn(b"Preview only",result.stdout)
            self.assertFalse(dest.exists())

    def test_previous_policy(self):
        self.assertEqual(teardown.date_policy({"version":"3.4.1"}),n.DATE_POLICY)

class Player(unittest.TestCase):
    def test_select_and_bind(self):
        self.assertEqual(sources.public_material(player(),CARD),dict(video=CDN,image=CDN.replace("video","photo")))

    def test_id_publisher_and_caption(self):
        for kw in [dict(id="234"),dict(brandName="Diff"),dict(adTitle="Other"),dict(vid="other")]:
            with self.assertRaises(ValueError):
                sources.public_material(player(**kw),CARD)

    def test_ambiguous_markup(self):
        for html in ["",player()+player(),player().replace("pageProps","next")]:
            with self.assertRaises(ValueError):
                sources.public_material(html,CARD)

    def test_no_foreign_or_plaintext_media(self):
        info=dict(vid="clip",videoUrl={"720p":"https://tiktokcdn.com.example.org/clip"},
                  cover="http://example.tiktokcdn.com/image")
        self.assertEqual(sources.public_material(player(videoInfo=info),CARD),{})

    def test_alternate_encoding(self):
        info=dict(vid="clip",videoUrl={"540p":CDN})
        self.assertEqual(sources.public_material(player(videoInfo=info),CARD),dict(video=CDN))

    def test_explicit_fetch(self):
        with self.assertRaisesRegex(ValueError,"requires --fetch"):
            assets.prepare(None,None,top_ads=True)

class Capture(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.run=self.base/"analysis"
        self.review=self.base/"view"
        row=dict(CARD,platform="tiktok",country="SE",source_type="top_ads",source_url=BASE,
                 media_type="video",source_checked=True,relevant=True,observed_at="2026-12-22")
        n.write_json(self.base/"ad.json",[row])
        output=contextlib.redirect_stdout(io.StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__,None,None,None)
        teardown.analyze([self.base/"ad.json"],self.run,date(2026,12,22),task="media")

    def test_no_automatic_player(self):
        rows=research.read(self.run/"snapshot.json")["observations"]
        self.assertFalse(assets.sample(rows,{},1))
        self.assertEqual(len(assets.sample(rows,{},1,top_ads=True)),2)
        rows[0]["checked"]=False
        self.assertFalse(assets.sample(rows,{},1,top_ads=True))

    def test_stale_detail(self):
        with patch.object(sources,"public_card",return_value=dict(CARD,body="Changed")) as get, \
                patch.object(assets,"fetch",side_effect=AssertionError):
            self.assertEqual(assets.prepare(self.run,self.review,online=True,top_ads=True),2)
            self.assertEqual(get.call_count,1)
            self.assertEqual(research.read(self.review/"review-template.json"),[])

    def test_cover_only_is_not_video(self):
        def just_cover(url,proxy,media):
            media.update(image=CDN)
            return CARD
        with patch.object(sources,"public_card",side_effect=just_cover), \
                patch.object(assets,"fetch",return_value=(b"\xff\xd8\xff"+b"x"*40,CDN)), \
                patch.object(assets.time,"sleep"):
            self.assertEqual(assets.prepare(self.run,self.review,online=True,top_ads=True),2)
        notes=self.review/"review-template.json"
        counts,seen=assets.reviews(self.run,self.review,notes)
        self.assertEqual((counts["cover"],counts["image"],counts["failed"],len(seen)),(1,0,1,0))
        for f in self.review.rglob("*.json"):
            self.assertNotIn("private-example",f.read_text(encoding="utf8"))
        n.write_json(notes,[dict(research.read(notes)[0],reviewer="QA",observation="Only the cover was reviewed")])
        import delivery
        plan=dict(research.read(self.run/"delivery-template.json"),reviewer="QA",
                  limitations="Cover only",next_step="Check for the clip")
        errors,_,counts=delivery.check(self.run,plan,self.review,notes)
        self.assertIn("样本含视频但缺少实看记录",errors)
        self.assertEqual(counts.get("cover"),1)

