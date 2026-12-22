"""Release tests use synthetic inputs, pinned public excerpts and mocked API pages."""
import csv
import hashlib
from datetime import date
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import extract_frames as media
import install
import normalize_ads as n
import sources
import teardown as app
from library_view import SCRIPT

DAY = date(2026,12,22)


def row(key="101", **changes):
    return dict(dict(id=key, platform="meta", country="US", publisher="Demo", body="Sample",
                     is_active=True, start_date="2026-10-01"), **changes)


def snap(rows, day=DAY):
    return dict(as_of=day.isoformat(), observations=n.normalize(rows, day),demo=False)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


class Local(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp = Path(t.name)/"space 测试"
        self.tmp.mkdir()

    def cli(self, script, *args, status=0):
        r = subprocess.run([sys.executable, "-B", str(ROOT/"scripts"/script), *map(str,args)],
                           cwd=self.tmp, capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode,status,(r.stdout,r.stderr))
        return r

    def test_cross_market_and_platform_separation(self):
        ads=n.normalize([row(),row(country="GB"),row(platform="google")],DAY)
        self.assertEqual(len(n.dedupe(ads)),3)

    def test_dates(self):
        ads=n.normalize([row(is_active="false"),row(start_date="2027-01-01"),
                         row(observed_at="2026-10-07"),row(is_active="unknown")],DAY)
        self.assertEqual([a['days_running'] for a in ads],[None,None,6,None])
        self.assertEqual([n.eligible(a) for a in ads],[False,False,False,False])

    def test_label_contradiction(self):
        self.assertIsNone(n.dedupe(n.normalize([row(),row(is_active=False)],DAY))[0]["is_active"])

    def test_latest_observation_controls(self):
        result=n.dedupe(n.normalize([row(observed_at="2026-10-22"),row(is_active=False)],DAY))
        self.assertFalse(n.eligible(result[0]))

    def test_real_start_not_created(self):
        a=n.normalize([dict(id="7",created_at="2026-01-01",is_active=True)],DAY)[0]
        self.assertIsNone(a['days_running'])

    def test_no_id_reproducible(self):
        data=[{"body":"same","page_id":"P1"},{"body":"same","page_id":"P2"}]
        self.assertEqual(n.normalize(data,DAY), n.normalize(json.loads(json.dumps(data)),DAY))
        self.assertEqual(len(n.dedupe(n.normalize(data,DAY))),2)

    def test_nested_snapshot(self):
        a=n.normalize([dict(adArchiveID=7,snapshot=dict(page_name="Test",body={"text":"Hi"},
                         cards=[{"video_hd_url":"https://media.example/1"}]))],DAY)[0]
        self.assertEqual((a['id'],a['body'],a['videos']),("7","Hi",["https://media.example/1"]))

    def test_coverage(self):
        rows=[row(str(i),body=str(i),start_date=None if i else "2026-01-01") for i in range(10)]
        ads=n.normalize(rows,DAY)
        self.assertIn("日期可用 1/10",n.report_skeleton(ads,n.dedupe(ads),as_of=DAY))

    def test_template_quarantined(self):
        rows=[row(str(i),body="{{product.name}}"+str(i)) for i in range(20)]
        stats=n.statistics_for(n.dedupe(n.normalize(rows,DAY)))
        self.assertEqual((stats["catalog"],stats["qualified"]),(20,0))

    def test_epoch(self):
        self.assertEqual(n.parse_date("1767225600000").isoformat(),"2026-01-01")

    def test_csv_bom_and_raw_rows(self):
        path=self.tmp/"export.csv"
        path.write_text("id,body,is_active\n001,Test,false\n",encoding="utf-8-sig")
        ad=n.normalize(n.load_ads(path),DAY)[0]
        self.assertEqual(ad['id'],"001")
        self.assertFalse(ad['is_active'])

    def test_csv_safe_text(self):
        path=self.tmp/"out.csv"
        n.export_csv(path,n.normalize([row(body="=1+1",title=" +text",publisher="A|B")],DAY))
        with path.open(encoding="utf-8-sig") as f:
            record=next(csv.DictReader(f))
        self.assertEqual(record["body"],"'=1+1")
        self.assertTrue(record["title"].startswith("'"))
        self.assertIn("\\|",n.md(record["publisher"]))

    def test_jsonl_error(self):
        p=self.tmp/"a.jsonl"
        p.write_text('{"id":"1"}\n{"success":false}\n')
        with self.assertRaises(ValueError):
            n.load_ads(p)

    def test_input_untouched(self):
        path=self.tmp/"original.json"
        n.write_json(path,[row()])
        self.cli("normalize_ads.py","--input",path,"--out",path,status=1)
        self.assertEqual(read(path),[row()])

    def test_market_case(self):
        src=ROOT/"tests/market_rows.json"
        out=self.tmp/"case"
        self.cli("teardown.py","analyze","--input",src,"--as-of",DAY,"--out",out)
        markets=read(out/"snapshot.json")["markets"]
        self.assertEqual([(m["country"],m["qualified"],m["long"],m["median"]) for m in markets],
                         [("CO",2,1,79),("PE",2,0,39.5)])

    def test_partial_failure(self):
        src=self.tmp/"ads.json"
        n.write_json(src,[row(),None,{},row(body=1)])
        out=self.tmp/"run"
        self.cli("teardown.py","analyze","--input",src,"--out",out,status=2)
        self.assertEqual(len(read(out/"snapshot.json")["rejected"]),3)

    def test_truncation_visible(self):
        src=self.tmp/"ads.json"
        n.write_json(src,dict(data=[row()],truncated=True))
        out=self.tmp/"run"
        self.cli("teardown.py","analyze","--input",src,"--out",out)
        self.assertIn("截断",(out/"summary.md").read_text(encoding="utf-8"))

    def test_demo_separation(self):
        out=self.tmp/"demo"
        self.cli("teardown.py","demo","--out",out)
        self.assertTrue(all(m['qualified']==0 for m in read(out/"snapshot.json")['markets']))
        bank=read(out/"copy-bank.json")
        self.assertGreaterEqual(len(bank),3)
        self.assertTrue(all(a["source_status"]=="可回查" and a['review']['translation'] for a in bank))
        self.cli("teardown.py","analyze","--input",ROOT/"examples/public-copy.json","--out",self.tmp/"live",status=1)
        self.cli("teardown.py","demo","--out",out,status=1)

    def test_fabricated_quote_refused(self):
        data=self.tmp/"ads.json"
        n.write_json(data,[row(review=dict(excerpt="Different copy"))])
        self.cli("teardown.py","analyze","--input",data,"--out",self.tmp/"report",status=1)
        self.assertFalse((self.tmp/"report").exists())

    def test_unverified_and_search(self):
        data=n.normalize([row(),row("2",source_type="search_result"),row("3",source_type="organic")],DAY)
        notes=app.copy_bank(data)[1]
        self.assertEqual(len(notes),1)
        self.assertEqual(notes[0]['source_status'],"待核来源")

    def test_html_safe(self):
        data=n.normalize([row(body="<i>Test</i>",publisher="A & B")],DAY)
        html=app.render(app.copy_bank(data)[1])
        self.assertIn("&lt;i&gt;",html)
        self.assertNotIn("<i>Test",html)
        self.assertIn("A &amp; B",html)

    @unittest.skipUnless(shutil.which("node"),"Node optional for view behavior")
    def test_search_filter(self):
        handler = """
        const form={addEventListener(){}},input={...form,value:'milk'},select={...form,value:''};
        const a={textContent:'milk tea',dataset:{kind:'checked'}},b={textContent:'coffee',dataset:{kind:'draft'}};
        const counts={},empty={};
        const document={querySelector:key=>({form,input,select,output:counts})[key],querySelectorAll:()=>[a,b],
                        getElementById:()=>empty};
        """
        checks = """
        if(a.hidden||!b.hidden||counts.textContent!=='1 / 2') throw Error('term');
        select.value='draft';filter();if(empty.hidden) throw Error('no results');
        input.value='';filter();if(!a.hidden||b.hidden) throw Error('state');
        """
        js = handler + SCRIPT.split("<script>")[1].split("</script>")[0] + checks
        subprocess.run(["node","-e",js],check=True,timeout=10)

    def test_status_diff(self):
        old=snap([row(observed_at="2026-12-21"),row("2"),row("4")],date(2026,12,21))
        new=snap([row(is_active=False,observed_at="2026-12-22"),row("3"),row("4",body="New")])
        result=app.compare(old,new)
        self.assertEqual({e["id"]:e["events"][0] for e in result["events"]},
                         {"101":"confirmed_inactive","2":"not_seen","3":"new_to_sample","4":"creative_or_url_changed"})

    def test_no_backward_status(self):
        result=app.compare(snap([row()]),snap([row(is_active=False,observed_at="2026-12-10")]))
        self.assertEqual(result["events"],[])
        self.assertEqual(result["status_review"][0]["reason"],"missing_or_unordered_observation_dates")

    def test_plan_unicode(self):
        url=sources.build_plan(["café & té"],["MX"])[0]["meta"]
        self.assertEqual(parse_qs(urlsplit(url).query)["q"],["café & té"])

    def test_tiktok_import(self):
        text="About this ad\nRegion\nView all (3)\nBrand name Example\nAd caption\nHello\nAd performance"
        url="https://ads.tiktok.com/business/creativecenter/topads/12345/pc/en?countryCode=US"
        data=sources.capture_tiktok(text,url,DAY)
        self.assertEqual((data["body"],data["publisher"],data["country"]),("Hello","Example","??"))
        self.assertFalse(n.eligible(n.normalize([{**data,"is_active":True}],DAY)[0]))
        with self.assertRaises(ValueError):
            sources.capture_tiktok(text.replace("Ad caption",""),url,DAY)

    def test_direct_locator(self):
        self.assertTrue(sources.matches("meta","https://www.facebook.com/ads/library/?id=123","123"))
        self.assertFalse(sources.matches("meta","https://www.facebook.com/ads/library/?id=123","456"))
        self.assertTrue(sources.matches("google","https://adstransparency.google.com/advertiser/AR12/creative/CR12","CR12"))
        self.assertFalse(sources.matches("meta","https://www.facebook.com.example/?id=123","123"))

    def test_meta_mock_paging(self):
        calls=[]
        def fake(url,token):
            calls.append(url)
            self.assertEqual(urlsplit(url).hostname,"graph.facebook.com")
            self.assertNotIn(token,url)
            if len(calls)==1:
                return {"data":[{"id":"1"}],"paging":{"next":"https://example.invalid",
                                                       "cursors":{"after":"abc"}}}
            self.assertIn("after=abc",url)
            return {"data":[{"id":"2"}]}
        obj=sources.fetch_meta("query","DE","fake-api-value","v27.0",2,fake,0)
        self.assertEqual(len(obj["data"]),2)
        self.assertNotIn("fake-api-value",json.dumps(obj))
        self.assertFalse(obj["truncated"])

    def test_api_error(self):
        def error(*args):
            return dict(data=[],error=dict(message="test"))
        with self.assertRaises(ValueError):
            sources.fetch_meta("query","DE","fake-api-value","v27.0",get=error)
        with self.assertRaises(ValueError):
            sources.fetch_meta("query","DE","","v27.0")

    def test_redaction(self):
        out=n.sanitize(dict(access_token="private", url="https://test.example/?access_token=private&id=1"))
        self.assertNotIn("private",json.dumps(out))
        self.assertIn("id=1",out["url"])

    def test_fresh_install_and_cli(self):
        dest=self.tmp/"skills"
        self.cli("install.py","--target",dest,"--dry-run")
        self.assertFalse(dest.exists())
        self.cli("install.py","--target",dest)
        self.cli("install.py","--target",dest,status=1)
        cmd=[sys.executable,"-B",str(dest/install.NAME/"scripts/teardown.py")]
        subprocess.run(cmd+["doctor"],cwd=self.tmp,check=True,capture_output=True)
        subprocess.run(cmd+["demo","--out","results"],cwd=self.tmp,check=True,capture_output=True)
        self.assertTrue((self.tmp/"results/copy-bank.html").exists())

    def test_upgrade_preserves_local_files(self):
        dest=self.tmp/"skills"
        install.install(ROOT,dest)
        custom=dest/install.NAME/"scripts/query_local.py"
        custom.write_text("# local\n")
        backup=install.install(ROOT,dest,True)
        self.assertEqual(custom.read_text(),"# local\n")
        self.assertTrue((backup/"scripts/query_local.py").is_file())
        (dest/install.NAME/"SKILL.md").write_text("---\nname: competitor-ad-teardown\n---\nLocally changed")
        with self.assertRaises(ValueError):
            install.install(ROOT,dest,True)

    def test_failed_swap_rollback(self):
        dest=self.tmp/"skills"
        install.install(ROOT,dest)
        move=os.replace
        def mocked(src,dst):
            if ".teardown-stage-" in str(src):
                raise OSError("test-only swap failure")
            return move(src,dst)
        with patch.object(install.os,"replace",side_effect=mocked):
            with self.assertRaises(OSError):
                install.install(ROOT,dest,True)
        self.assertTrue(install.identity(dest/install.NAME))

    def test_invalid_timestamp(self):
        with self.assertRaises(ValueError):
            media.timestamps(3,"nan",[])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"optional FFmpeg")
    def test_media(self):
        video=self.tmp/"short.mp4"
        subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-f","lavfi","-i",
                        "testsrc=size=160x90:rate=10:duration=1","-f","lavfi","-i",
                        "sine=frequency=500:duration=1","-pix_fmt","yuv420p","-c:v","mpeg4",str(video)],
                       check=True,timeout=30)
        frames=self.tmp/"frames"
        self.cli("extract_frames.py","--video",video,"--out-dir",frames,"--scenes","--audio")
        info=read(frames/"manifest.json")
        self.assertGreaterEqual(len(info["frames"]),3)
        self.assertEqual(len(list(frames.glob("*.jpg"))),info["requested"])
        self.assertTrue((frames/"speech.wav").exists())
        self.cli("extract_frames.py","--video",video,"--out-dir",self.tmp/"short","--at","0.5,3,5.5",status=2)

    def test_resource_paths(self):
        for ref in re.findall(r"\]\((references/[^)]+)\)",(ROOT/"SKILL.md").read_text(encoding="utf-8")):
            self.assertTrue((ROOT/ref).is_file())
            self.assertIn(ref,install.FILES)

    def test_trusted_text_verbatim(self):
        a=n.normalize([row(body="One  simple\ntest")],DAY)[0]
        self.assertIn(app.copy_bank([a])[1][0]["excerpt"],a["body"])

    def test_copy_conflict(self):
        ads=n.normalize([row(),row(is_active=False)],DAY)
        self.assertEqual(app.copy_bank(ads)[1][0]["status"],"状态待核")

    def test_cutoff(self):
        ad=n.normalize([row(observed_at="2026-12-21")],DAY)[0]
        self.assertFalse(n.eligible(ad))
        self.assertEqual(ad["days_running"],81)

    def test_meta_truncated(self):
        def first(*args):
            return {"data":[{"id":"551"}],"paging":{"next":"https://example.invalid"}}
        result=sources.fetch_meta("query","DE","fake-api-value","v27.0",get=first)
        self.assertTrue(result["truncated"])
        self.assertEqual(result["data"][0]["source_url"],"https://www.facebook.com/ads/library/?id=551")

    def test_diff_cli(self):
        for name,rows in (("a",[row()]),("b",[row("102",country="MX")])):
            n.write_json(self.tmp/f"{name}.json",snap(rows))
        out=self.tmp/"diff.json"
        self.cli("teardown.py","diff","--old",self.tmp/"a.json","--new",self.tmp/"b.json","--out",out)
        self.assertTrue(read(out)["scope_changed"])
        self.assertEqual(len(read(out)["events"]),2)

    def test_install_unrelated(self):
        dest=self.tmp/"other"/install.NAME
        dest.mkdir(parents=True)
        (dest/"SKILL.md").write_text("unrelated")
        with self.assertRaises(ValueError):
            install.install(ROOT,dest.parent,True)
        self.assertEqual((dest/"SKILL.md").read_text(),"unrelated")

    def test_upgrade_legacy_custom_file(self):
        dest=self.tmp/"old"/install.NAME
        (dest/"scripts").mkdir(parents=True)
        (dest/"SKILL.md").write_text("---\nname: competitor-ad-teardown\nmetadata:\n  version: 2.0.2\n---\n")
        custom=dest/"scripts/query_local.py"
        custom.write_text("# local only")
        backup=install.install(ROOT,dest.parent,True)
        self.assertEqual(custom.read_text(),"# local only")
        self.assertIn("2.0.2",(backup/"SKILL.md").read_text())

    def test_approved_demo_urls_and_fields(self):
        data=read(ROOT/"examples/public-copy.json")
        for item in data:
            self.assertTrue(item["reference_only"])
            self.assertTrue(sources.matches(item["platform"],item["source_url"],item["id"]))
            self.assertIn(item["review"]["excerpt"],item["body"])
            self.assertIn(item["source_url"],(ROOT/"NOTICE.md").read_text(encoding="utf-8"))


class ReleaseMetadata(unittest.TestCase):
    def test_verbatim_gnu_license(self):
        # https://www.gnu.org/licenses/agpl-3.0.txt, including leading spaces and final LF.
        data = (ROOT / "LICENSE").read_bytes()
        self.assertTrue(data.startswith(b"                    GNU AFFERO GENERAL PUBLIC LICENSE\n"))
        self.assertEqual(hashlib.sha256(data).hexdigest(),
                         "0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0")
        self.assertIn("LICENSE", install.FILES)

    def test_bilingual_notice(self):
        self.assertIn("NOTICE.md", install.FILES)
        notice = (ROOT / "NOTICE.md").read_text(encoding="utf-8").split("\n## ", 1)[0]
        for required in ("Copyright (C) 2026 shiyangw72-coder",
                         "https://github.com/shiyangw72-coder/competitor-ad-teardown-skill",
                         "保留版权和许可声明", "修改日期", "第 13 条", "相应的源代码",
                         "copyright and license notices", "dates of the changes",
                         "section 13", "corresponding source code"):
            self.assertIn(required, notice)

    def test_project_license_statements(self):
        # Check project claims throughout the documents, not third-party license credits.
        legacy = r"\bMIT\b"
        claims = (legacy + r"\s+(?:license\s+)?(?:covers|governs|applies to)\s+(?:the |this |our )?project"
                  r"|(?:\b(?:this|our|the) project\b|本项目|本仓库)[^.\n。]{0,100}" + legacy)
        for name in ("NOTICE.md", "README.md", "README.en.md"):
            with self.subTest(file=name):
                text = (ROOT / name).read_text(encoding="utf-8")
                self.assertNotRegex(text, re.compile(claims, re.I))
                if name == "NOTICE.md":
                    license_section = text.split("\n## ", 1)[0]
                else:
                    self.assertIn("[AGPL-3.0](LICENSE)", text.splitlines()[2])
                    license_section = text.rsplit("\n## ", 1)[-1]
                self.assertIn("AGPL-3.0", license_section)
                self.assertNotRegex(license_section, re.compile(legacy, re.I))

    def test_release_version_consistency(self):
        for name in ("SKILL.md", "skill.yaml"):
            text = (ROOT / name).read_text(encoding="utf-8")
            self.assertRegex(text, r'(?m)^\s*version: "' + re.escape(app.VERSION) + r'"$')
        for name in ("START.md", "MOBILE.txt", "README.md", "README.en.md", "TESTING.md"):
            intro = (ROOT / name).read_text(encoding="utf-8").splitlines()[:3]
            self.assertIn("v" + app.VERSION, "\n".join(intro), name)
        headings = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8").splitlines()
        self.assertTrue(next(line for line in headings if line.startswith("## ")).startswith(
            "## " + app.VERSION + " "))
