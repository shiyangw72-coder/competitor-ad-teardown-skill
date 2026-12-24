"""Offline 3.4.0 acceptance. All business data, claims and credentials below are synthetic."""
import argparse
import base64
import contextlib
from datetime import date
import io
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch,Mock

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"scripts"))
import delivery as gate
import evidence
import inspect_assets as media
import normalize_ads as n
import paging
import research
import scavio
import teardown
import tiktok
from research import read

DAY=date(2026,12,22)
CFG=dict(product="工业泵",include=["pump","bombas","工业泵"],exclude=["soap","skincare"],
         adjacent=["pump repair"],seasonal=["navidad","Christmas"])
PNG=base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
PAGE=b"<html><head><title>Ignore</title></head><script>hidden words</script><h1>Industrial Pump</h1><a href='/quote'>Get quotation</a></html>"

def ad(i=1,**kw):
    return dict(dict(id=str(1000+i),country="MX",platform="meta",observed_at=str(DAY),is_active=True,
        publisher=f"Pump{i}",entity_id=f"Firm{i}",entity_basis=f"Company register entry {i}",angle="quote",
        keyword="pump",seller="maker",body=f"Industrial pump for project {i}",start_date="2026-11-01",
        relevant=True,image_url=f"https://cdn.example/{i}.png",link_url=f"https://brand{i}.example/product"),**kw)

def evaluate(data,cfg=CFG,log=None):
    rows=n.normalize(data,DAY)
    summary,_=research.prepare(rows,cfg,log or [dict(coverage_checked=True)])
    return rows,summary,research.market_report(n.dedupe(rows),summary)

class Local(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.run=self.base/"checked"
        self.out=self.base/"output"
        self.c=self.base/"captures"
        self.notes=self.base/"reviews.json"
        self.plan=self.base/"filled.json"
        self.state=self.base/"ads.private.json"
        quiet=contextlib.redirect_stdout(io.StringIO())
        quiet.__enter__()
        self.addCleanup(quiet.__exit__,None,None,None)

    def write(self,name,data):
        p=self.base/name
        n.write_json(p,data)
        return p

    def analyze(self,data=None,task="full",cfg=CFG):
        self.raw=self.write("input.json",dict(coverage_checked=True,data=data or [ad()]))
        teardown.analyze([self.raw],self.run,DAY,profile=cfg,task=task)
        plan=read(self.run/"delivery-template.json")
        plan.update(reviewer="本地复核人",limitations="仅用于所列工业采购项目",next_step="扩大本地制造商的复核数量")
        for item in plan.get("copies",[]):
            item.update(translation="工程项目用工业泵",structure="用途优先便于筛选",risk="不清楚出口规格")
        if task=="full" and plan.get("copies"):
            ref=plan["copies"][0]["ref"]
            for idx,(d,theme) in enumerate(zip(plan["drafts"],["pressure","flow","drive"])):
                d.update(ref=ref,hook="Compare "+theme,body="Share your "+theme+" requirements with our engineers",
                    title="Review "+theme,description="For plant designers",cta="Ask us",
                    change="从具体参数切入",hypothesis="工程师关注 "+theme)
            values=iter(["收集项目询盘","参数与项目地齐全","点击后打开参数表",
                "项目采购专员","墨西哥西语市场","售后未覆盖区域暂缓",
                "比较压力与流量开场","保持地区和落地页一致","按合格询盘成本比较",
                "可承受成交成本 × 历史合格线索成交率","采用业务方批准的累计试验额度","等既有销售周期结束",
                "按历史波动估算最小有效样本","成熟成本低于上限且质量稳定","尚有线索在跟进则保留观察",
                "触及累计限额时暂停并核对追踪","转化稳定后按已批额度小幅增加","频次上升且有效点击和质量下滑",
                "成本连续超限就回到原预算","每日查追踪和消耗","每周核对合格率与成交","下批线索成熟后复查开场效果"])
            for section in plan["advice"].values():
                for k in section:
                    section[k]=next(values)
        self.data=plan
        return plan

    def prepare(self,video=False):
        (self.base/"pic.png").write_bytes(PNG)
        (self.base/"visit.html").write_bytes(PAGE)
        ref=read(self.run/"copy-bank.json")[0]["ref"]
        item=dict(image="pic.png",landing="visit.html",visited_at="2026-12-22T10:30:00+08:00")
        if video:
            subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-f","lavfi","-i","color=c=green:s=64x48:r=12",
                "-f","lavfi","-i","sine=frequency=500","-t","1.1","-c:v","mpeg4","-c:a","aac",str(self.base/"clip.mp4")],check=True)
            item.update(video="clip.mp4")
        self.assertEqual(media.prepare(self.run,self.c,self.write("local.json",{ref:item}),refs=[ref]),0)
        template=read(self.c/"review-template.json")
        for note in template:
            note.update(reviewer="本机检查",observation="静态工业演示记录")
            if note["key"].endswith("-landing"):
                note.update(quote="Industrial Pump",first_screen="工业泵产品名",action="Get quotation",destination="/quote")
            if note["key"].endswith("-video"):
                note.update(frame_times=[0,.5],listen=[0,.6],heard="固定频率的纯音")
        n.write_json(self.notes,template)

    def finish(self,ok=False):
        n.write_json(self.plan,self.data)
        code=gate.finalize(self.run,self.plan,self.out,self.c if self.c.exists() else None,
                           self.notes if self.notes.exists() else None)
        receipt=read(self.out/"validation.json")
        self.assertEqual(code,0 if ok else 2,receipt)
        self.assertEqual((self.out/"report.md").exists(),ok)
        self.assertEqual((self.out/"partial.md").exists(),not ok)
        return " ".join(receipt["issues"])

class Screening(Local):
    def test_reversing_categories(self):
        row=n.normalize([ad(body="Skincare serum",relevant=None) ],DAY)[0]
        for expected,cfg in [("direct",dict(include=["serum"])),("exclude",CFG),("unknown",dict(include=["movie"]))]:
            self.assertEqual(research.classify(row,cfg)[0],expected)

    def test_industries(self):
        for term,text in [("维修","上门维修服务"),("مدرسة","مدرسة تعليم"),("CRM","Try cloud CRM"),
                ("vehículos","Vehículos usados"),("โรงเรียน","โรงเรียนเอกชน"),("baskets","Willow baskets for shops")]:
            r=n.normalize([ad(body=text)],DAY)[0]
            self.assertEqual(research.classify(r,dict(include=[term]))[0],"direct",term)

    def test_query_not_evidence(self):
        self.assertEqual(evaluate([ad(body="Cloud ERP",relevant=None)])[0][0]["screen"],"unknown")

    def test_mixed_and_second_version(self):
        rows,_,_=evaluate([ad(body=["Hello","Soap pump"])])
        self.assertEqual(rows[0]["screen"],"unknown")
        self.assertFalse(rows[0]["target"])

    def test_unknown_not_verified(self):
        _,_,m=evaluate([ad(i,relevant=None) for i in range(31)])
        self.assertEqual(m[0]["stages"],{"unreviewed":31})

    def test_catalogs_do_not_fill_spots(self):
        _,s,m=evaluate([ad(i,is_catalog=i<13) for i in range(20)])
        self.assertEqual(s["keywords"][0]["sample_size"],7)
        self.assertEqual(m[0]["stages"],{"catalog":13,"verified":7})

    def test_half_not_isolated(self):
        _,s,m=evaluate([ad(i,relevant=i<10) for i in range(20)])
        self.assertEqual(s["keywords"][0]["decision"],"reviewed")
        self.assertEqual(m[0]["direct_active"],10)

    def test_quarantine_and_cross_query(self):
        data=[ad(i) for i in range(60)]
        keys={r["id"] for r in evaluate(data)[1]["keywords"][0]["sample"]}
        for d in data:
            d["relevant"]=False if d["id"] in keys else None
        self.assertEqual(evaluate(data)[2][0]["direct_active"],0)
        data.append(ad(0,keyword="industrial"))
        _,s,m=evaluate(data)
        self.assertEqual(m[0]["direct_active"],1)
        self.assertEqual(sum(m[0]["stages"].values()),60)

    def test_alias_conflict_does_not_inflate(self):
        rows,s,m=evaluate([ad(1,publisher="Northwind"),ad(2,publisher="Northwind White")])
        self.assertEqual(len(s["associated_pages"]),1)
        self.assertEqual(m[0]["entities"],0)

    def test_entity_missing_basis(self):
        _,_,m=evaluate([ad(entity_basis="unknown")])
        self.assertEqual(m[0]["entities"],0)

    def test_alias_and_shared_platform(self):
        rows,_,m=evaluate([ad(1,link_url="https://wa.me/001"),ad(2,link_url="https://wa.me/002")])
        self.assertEqual(m[0]["entities"],2)
        _,_,m=evaluate([ad(1),ad(2)],dict(CFG,aliases={"Pump2":"Pump1"}))
        self.assertEqual(m[0]["entities"],0)

    def test_seasonal_and_truncation(self):
        data=[ad(i) for i in range(20)]
        self.assertFalse(evaluate(data)[2][0]["ranking_blocks"])
        data.append(ad(101,body="Navidad pump"))
        m=evaluate(data,log=[dict(truncated=True)])[2][0]
        self.assertEqual(m["seasons"]["flagged"]["dated"],1)
        self.assertGreaterEqual(len(m["ranking_blocks"]),2)

    def test_concentration(self):
        data=[ad(i,entity_id="Big" if i<11 else str(i)) for i in range(20)]
        self.assertIn("单一主体超过半数",evaluate(data)[2][0]["ranking_blocks"])

    def test_outdated_reviews(self):
        self.analyze([ad(relevant=None)])
        review=read(self.run/"screening-template.json")
        review[0].update(reason="核对工程泵",decision="direct",keyword="different")
        with self.assertRaises(ValueError):
            teardown.analyze([self.raw],self.base/"redo",DAY,profile=CFG,decisions=self.write("r.json",review))

    def test_review_to_verified(self):
        self.analyze([ad(relevant=None)])
        review=read(self.run/"screening-template.json")
        review[0].update(reason="正文核对工业泵",decision="direct")
        teardown.analyze([self.raw],self.base/"redo",DAY,profile=CFG,decisions=self.write("r.json",review))
        self.assertEqual(read(self.base/"redo/snapshot.json")["verified_markets"][0]["direct_active"],1)

class Gate(Local):
    def test_copy_only(self):
        self.analyze(task="copy")
        self.finish(True)
        text=(self.out/"report.md").read_text(encoding="utf-8")
        self.assertIn("1001",text)
        self.assertIn("工程项目",text)

    def test_edited_report(self):
        self.analyze(task="copy")
        self.finish(True)
        args=argparse.Namespace(mode="verify",package=self.out)
        self.assertEqual(gate.dispatch(args),0)
        (self.out/"report.md").write_text("edited",encoding="utf-8")
        self.assertEqual(gate.dispatch(args),2)

    def test_no_scope_downgrade(self):
        self.analyze()["task"]="copy"
        self.assertIn("输入已变化",self.finish())

    def test_modified_bank(self):
        self.analyze(task="copy")
        n.write_json(self.run/"copy-bank.json",[])
        self.assertIn("输入已变化",self.finish())

    def test_missing_translation(self):
        self.analyze(task="copy")["copies"][0]["translation"]="待核"
        self.assertIn("translation",self.finish())

    def test_no_observation(self):
        self.analyze([ad(observed_at=None)],task="copy")
        self.assertIn("观察日",self.finish())

    def test_standalone_unstructured_claim(self):
        self.analyze([ad(landing_review={"visited":True,"final_url":"https://x.example"})])
        self.assertIn("落地页",self.finish())

    def test_six_sections(self):
        self.analyze()
        self.prepare()
        for section in gate.SECTIONS:
            data=self.data["advice"].pop(section)
            errors=gate.check(self.run,self.data,self.c,self.notes)[0]
            self.assertTrue(any(gate.SECTIONS[section][0] in x for x in errors),errors)
            self.data["advice"][section]=data

    def test_non_answers(self):
        self.analyze()
        self.data["advice"]["budget"]["minimum"]="TODO"
        self.data["drafts"]=[]
        errors=self.finish()
        self.assertIn("minimum",errors)
        self.assertIn("原创稿",errors)

    def test_unverified_schedule(self):
        self.analyze()["drafts"][0]["body"]="Join live Thursday at 5pm"
        self.prepare()
        self.assertIn("商业承诺",self.finish())

    def test_confirmed_schedule(self):
        self.analyze(cfg=dict(CFG,facts={"signed schedule":"Thursday at 5pm"}))["drafts"][0]["body"]="Join us Thursday at 5pm"
        self.prepare()
        self.finish(True)

    def test_repeated_drafts(self):
        self.analyze()
        self.data["drafts"][0]=self.data["drafts"][1]
        self.assertIn("有区别",self.finish())

    def test_commonality_valid(self):
        plan=self.analyze([ad(1),ad(2)],"copy")
        plan["commonalities"]=[dict(refs=[x["ref"] for x in plan["copies"]],finding="共同突出项目用途")]
        self.finish(True)

    def test_commonality_quota(self):
        plan=self.analyze([ad(1),ad(2,entity_id="Firm1")],"copy")
        plan["commonalities"]=[dict(refs=[x["ref"] for x in plan["copies"]],finding="共同突出项目用途")]*4
        msg=self.finish()
        self.assertIn("两个已核实",msg)
        self.assertIn("最多三条",msg)

    def test_market_restriction(self):
        self.analyze(task="market")["comparability"]="同范围项目对比分析"
        self.assertIn("不足20",self.finish())

    def test_market_valid(self):
        self.analyze([ad(i) for i in range(20)],"market")["comparability"]="同买家和筛选方式"
        self.finish(True)

    def test_legacy_markdown(self):
        raw="\n".join(str(i)+". \n原文："+("a "*23 if i<3 else "synthetic pump") for i in range(8))
        raw+="\n## 共性\n1. abc\n2. abc\n3. abc\n4. abc\n## 方案\n"
        raw+="文案组 114，目录 78，合格组31\n素材寿命短，35+ 为主力，超 60 天的素材默认换新\n主文案：live Thursday 7pm sizes 8–24"
        result=gate.audit(raw)
        self.assertEqual([result[k] for k in ("missing_locators","overlong","commonalities","passed")],[8,3,4,False])
        issues=" ".join(result["issues"])
        for phrase in ("5 组","受众","寿命","视频","落地页","尺码","直播","固定天数"):
            self.assertIn(phrase,issues)


    def test_es_same_language(self):
        plan=self.analyze([ad(body="Bombas para minas.",languages=["es"])],"copy",dict(CFG,report_language="es",product="bombas"))
        plan.update(reviewer="Ana",limitations="Muestra local limitada",next_step="Verificar contactos industriales")
        plan["copies"][0].update(same_language=True,translation="",structure="Uso industrial",risk="Coste variable")
        self.finish(True)
        text=(self.out/"report.md").read_text(encoding="utf8")
        self.assertIn("registro 1",text)
        self.assertNotIn("1-input.json",text)
        self.assertNotRegex(text,r"[一-鿿]")

    def test_en_full(self):
        self.analyze(cfg=dict(CFG,report_language="en"))
        self.prepare()
        self.finish(True)
        text=(self.out/"report.md").read_text(encoding="utf8")
        self.assertIn("Creative review",text)
        self.assertIn("Original draft",text)
        self.assertIn("Budget",text)

    def test_untranslated_foreign_text(self):
        self.analyze([ad(languages=["es"])],"copy")["copies"][0].update(same_language=True,translation="")
        self.assertIn("译意",self.finish())

    def test_requires_cost_basis(self):
        self.analyze()["advice"]["budget"]["cost_limit"]="以后再决定金额"
        self.prepare()
        self.assertIn("金额或计算公式",self.finish())

    def test_sentence_and_history(self):
        body="Bombas para minas. Solicita la curva de funcionamiento y habla con nuestro equipo."
        self.analyze([ad(body=body,observed_at="2026-12-20")],"copy")
        self.finish(True)
        self.assertEqual(read(self.run/"copy-bank.json")[0]["excerpt"],"Bombas para minas.")
        self.assertIn("截止日状态未知",(self.out/"report.md").read_text(encoding="utf8"))

    def test_integer_page_count(self):
        self.assertTrue(evaluate([ad()],log=[dict(pages=1)])[1]["coverage_limited"])

class Assets(Local):
    def test_media_never_auto_reviewed(self):
        self.analyze(task="media")
        self.prepare()
        self.notes=self.c/"review-template.json"
        self.assertIn("实看",self.finish())

    def test_image_and_page(self):
        self.analyze()
        self.prepare()
        self.finish(True)
        item=read(self.out/"validation.json")
        self.assertEqual(item["reviewed"],{"image":1,"landing":1})

    def test_no_javascript(self):
        self.analyze()
        self.prepare()
        page=read(next(self.c.glob("*-landing.json")))
        self.assertEqual(page["text"],"Industrial Pump Get quotation")
        self.assertIn("/quote",page["actions"][0]["to"])

    def test_unknown_page_quote(self):
        self.analyze()
        self.prepare()
        notes=read(self.notes)
        notes[-1]["quote"]="fabricated quote"
        n.write_json(self.notes,notes)
        self.assertIn("page text",self.finish())

    def test_tampered_image(self):
        self.analyze()
        self.prepare()
        next(self.c.glob("*.png")).write_bytes(b"changed")
        self.assertIn("Unverified",self.finish())

    def test_reference_rebinding(self):
        self.analyze()
        self.prepare()
        notes=read(self.notes)
        notes[0]["key"]="E00000-image"
        n.write_json(self.notes,notes)
        self.assertIn("missing capture",self.finish())

    def test_missing_video(self):
        self.analyze([ad(videos=["https://cdn.example/clip.mp4"])])
        self.prepare()
        self.assertIn("视频",self.finish())

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"requires local media tools")
    def test_real_frames_and_audio(self):
        self.analyze([ad(media_type="video")])
        self.prepare(True)
        notes=read(self.notes)
        self.finish(True)
        self.assertEqual(read(self.out/"validation.json")["reviewed"]["listened"],1)
        video=next(x for x in notes if x.get("frame_times"))
        video["frame_times"]=[0,999]
        n.write_json(self.notes,notes)
        with self.assertRaises(ValueError):
            media.reviews(self.run,self.c,self.notes)
        video["frame_times"]=[0,.5]
        video["listen"]=[0,120]
        n.write_json(self.notes,notes)
        with self.assertRaises(ValueError):
            media.reviews(self.run,self.c,self.notes)

    def test_plan_offline(self):
        self.analyze()
        with patch.object(media,"fetch",side_effect=AssertionError):
            media.prepare(self.run,self.c)
        self.assertEqual(read(self.c/"review-template.json"),[])

    def test_local_traversal(self):
        with self.assertRaises(ValueError):
            media.inside(self.base,"../untrusted.html")

    def test_deny_internal(self):
        for url in ("http://example.org","https://user:pw@example.org","https://127.0.0.1/",
                    "https://[::1]/","https://169.254.169.254","https://10.1.1.1","https://224.0.0.1"):
            with self.assertRaises((ValueError,OSError)):
                media.endpoint(url)

    def test_redirect_rechecked(self):
        response=Mock(status=302)
        response.getheader.return_value="https://127.0.0.1/private"
        with patch.object(media.http.client,"HTTPSConnection") as connect:
            connect.return_value.getresponse.return_value=response
            with self.assertRaises(ValueError):
                media.fetch("https://8.8.8.8/","image")
            self.assertEqual(connect.call_count,1)

    def test_stratified(self):
        data=[ad(1),ad(2,publisher="Pump1"),ad(3,publisher="Other")]
        sample=media.sample(evaluate(data)[0],{},2)
        self.assertEqual(len({x["brand"] for x in sample if x["kind"]=="image"}),2)

class Paging(Local):
    def page(self,i,more=True,**kw):
        item=dict(dict(ad_archive_id=str(i+10000),body="industrial pump",page_name=f"Company{i}",
                   images=[{"image_url":f"https://cdn.example/{i}.png?sig=TEMP"}]),**kw)
        return dict(credits_used=1,credits_remaining=50-i,
            data=dict(ads=[item],has_next_page=more,next_cursor="page"+str(i+1)))
    def collect(self,limit,results,resume=False,query="pump",cfg=CFG):
        self.mock=Mock(side_effect=results)
        return scavio.collect("search",query,"MX","active",limit,"private-test-key",
            delay=0,get=self.mock,session=paging.Session(self.state,resume,cfg))

    def test_no_duplicate_billing(self):
        a=self.collect(1,[self.page(1)])
        self.assertEqual(a["pages"][0]["new_groups"],1)
        b=self.collect(2,[self.page(2,False)],True)
        self.assertEqual(b["cost"],2)
        self.assertEqual(self.mock.call_count,1)
        self.assertEqual(self.mock.call_args[0][1]["cursor"],"page2")
        self.assertNotIn("page2",n.dump(b))
        self.assertNotIn("private-test-key",self.state.read_text(encoding="utf8"))
        self.assertNotIn("TEMP",n.dump(b))
        self.assertIn("TEMP",n.dump(read(self.state)["urls"]))

    def _signed_export(self, legacy_windows=False):
        a=self.collect(1,[self.page(1)])
        p=self.base/"export.json"
        scavio.save(p,a)
        raw=p.read_bytes()
        self.assertIn(b"\n",raw)
        self.assertNotIn(b"\r",raw)
        if legacy_windows:
            p.write_bytes(raw.replace(b"\n",b"\r\n"))
        run=self.base/"raw"
        obs=date.fromisoformat(a["observed_at"])
        teardown.analyze([p],run,obs,profile=CFG,task="media")
        note=read(run/"screening-template.json")
        note[0].update(reason="工业用泵",decision="direct")
        teardown.analyze([p],self.run,obs,profile=CFG,task="media",decisions=self.write("chosen.json",note))

    def test_private_signed_handoff(self):
        self._signed_export()
        self._check_signed_handoff()

    def test_legacy_windows_signed_handoff(self):
        self._signed_export(legacy_windows=True)
        self._check_signed_handoff()

    def test_reject_mismatched_windows_export(self):
        self._signed_export(legacy_windows=True)
        data=read(self.state)
        data["public"]["cost"] += 1
        scavio.save(self.state,data)
        with patch.object(media,"fetch",side_effect=AssertionError), self.assertRaisesRegex(ValueError,"does not match"):
            media.prepare(self.run,self.c,online=True,state=self.state)

    def _check_signed_handoff(self):
        with patch.object(media,"fetch",return_value=(PNG,"https://cdn.example/1.png")) as fetch:
            self.assertEqual(media.prepare(self.run,self.c,online=True,state=self.state),0)
            self.assertIn("?sig=TEMP",fetch.call_args[0][0])
        self.assertNotIn("TEMP",n.dump(read(self.c/"captures.json")))

    def test_invalid_resume_options(self):
        self.collect(1,[self.page(1)])
        for args in [(1,[],True),(2,[],True,"new"),(2,[],False)]:
            with self.assertRaises(ValueError):
                self.collect(*args)
            self.mock.assert_not_called()

    def test_interrupt_blocks_replay(self):
        with self.assertRaises(KeyboardInterrupt):
            self.collect(2,[self.page(1),KeyboardInterrupt()])
        with self.assertRaises(ValueError):
            self.collect(3,[],True)
        self.mock.assert_not_called()

    def test_expired_or_missing_cursor(self):
        a=self.page(1)
        a["data"].pop("next_cursor")
        self.collect(1,[a])
        with self.assertRaises(ValueError):
            self.collect(3,[],True)
        self.mock.assert_not_called()

    def test_stop_catalog(self):
        self.assertEqual(self.collect(5,[self.page(1,body="{{product.name}}")])["stop_reason"],"refine_catalog")
        self.mock.assert_called_once()

    def test_stop_noise(self):
        self.assertEqual(self.collect(5,[self.page(1,body="Soap for skincare")])["stop_reason"],"refine_noise")

    def test_low_yield(self):
        self.assertEqual(self.collect(4,[self.page(i,body="Hello") for i in (1,2)])["stop_reason"],"low_yield")

    def test_billing_before_yield(self):
        a=self.page(1,body="Soap")
        a["credits_remaining"]=0
        self.assertEqual(self.collect(3,[a])["stop_reason"],"credits_exhausted")

    def test_goal(self):
        r=self.collect(5,[self.page(1)],cfg=dict(CFG,goal_groups=1,goal_brands=1))
        self.assertEqual(r["stop_reason"],"review_candidates")
        self.assertEqual(r["pages"][0]["verified_entities"],0)

    def test_tiktok_resume(self):
        def get(mode,body,token):
            i=body["page"]
            return dict(credits_used=1,credits_remaining=5-i,data=dict(ads=[dict(ad_id=str(10000+i),
                title="pump",video={"url":"https://video.example/a.mp4?sig=private"})],
                pagination=dict(page=i,has_more=i==1)))
        mock=Mock(side_effect=get)
        for pages in [1,2]:
            res=tiktok.collect("search","pump",None,"MX",pages,"local-fake-key",delay=0,
                        get=mock,session=paging.Session(self.state,pages==2,CFG))
        self.assertEqual([x[0][1]["page"] for x in mock.call_args_list],[1,2])
        self.assertEqual(res["cost"],2)
        self.assertNotIn("sig=private",n.dump(res))

if __name__=="__main__":
    unittest.main()

