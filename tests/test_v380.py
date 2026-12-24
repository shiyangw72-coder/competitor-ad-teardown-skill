"""Offline acceptance with fictitious ads, metric inputs and local artifacts."""
from pathlib import Path
import argparse
import sys
import unittest
from unittest.mock import patch
import wave

import test_v340 as old
import delivery
import guided
import handoff
import inspect_assets
import market
import normalize_ads as n
import performance as perf
from research import read
import teardown
import transcribe

BASE = dict(basis="example", currency="BRL", max_cac=500, close_rate="0.10",
            comparable=True, mature=True)
OBS = dict(BASE, spend=100, leads=4, spend_cap=240, window_closed=True, quality_ok=True, min_leads=4)
GROW = dict(OBS, tracking_ok=True, fatigue=False, daily=40, daily_cap=50, step_pct=15)


class Math(unittest.TestCase):
    def test_cost(self):
        self.assertEqual(perf.compute(BASE)["cost_limit"],"50.00")
        self.assertEqual(perf.compute(dict(BASE,max_cac="100.19",close_rate="0.23"))["cost_limit"],"23.04")
        self.assertEqual(perf.compute(BASE)["decision"],"plan")

    def test_strict_inputs(self):
        for fields in (dict(currency="usd"), dict(close_rate="10%"), dict(close_rate=10),
                       dict(close_rate=0), dict(close_rate=False), dict(leads=True), dict(leads=-1),
                       dict(window_closed="yes"), dict(basis="unconfirmed"), dict(comparable=False),
                       dict(mature=False), dict(min_leads=0), dict(step_pct=101),dict(spend=-1),
                       dict(spend=0), dict(spend="nan"), dict(daily=70),dict(max_cac="100.111"),
                       dict(spend=10.123), dict(extra=1), dict(max_cac=0.01,close_rate=0.01)):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                perf.compute(dict(GROW,**fields))
        for key in GROW.keys()-{"fatigue","tracking_ok"}:
            with self.subTest(key=key), self.assertRaises(ValueError):
                perf.compute({k:v for k,v in GROW.items() if k!=key})
        with self.assertRaises(ValueError):
            perf.compute(dict(BASE,daily=40,daily_cap=45,step_pct=10))

    def test_limits_and_attribution(self):
        for change,decision,reason in (
                (dict(spend=240,window_closed=False),"pause","cap_wait_for_attribution"),
                (dict(spend=250,leads=0),"pause","spend_cap"),
                (dict(leads=0),"wait","sample"), (dict(leads=3),"wait","sample"),
                (dict(leads=2,quality_ok=False),"pause","quality"),
                (dict(window_closed=False),"wait","attribution"),
                (dict(tracking_ok=False),"pause","tracking"),
                (dict(fatigue=True),"hold","fatigue"),
                (dict(spend=200),"hold","at_limit"),
                (dict(spend=200.01),"pause","over_limit"),
                (dict(daily_cap=40),"hold","no_headroom"),
                (dict(spend_cap=120),"hold","no_headroom")):
            r=perf.compute(dict(GROW,**change))
            self.assertEqual((r["decision"],r["reason"],r["next_daily"]),(decision,reason,None))
        self.assertIsNone(perf.compute(dict(GROW,leads=0))["cost_per_lead"])
        self.assertEqual(perf.compute(dict(GROW,spend=200.01))["cost_per_lead"],">50.00")
        self.assertEqual(perf.compute(dict(GROW,spend=250))["remaining"],"0.00")

    def test_increment_is_bounded(self):
        for fields,next_day in (({},"46.00"),(dict(daily_cap=43),"43.00"),(dict(spend_cap=142),"42.00")):
            r=perf.compute(dict(GROW,**fields))
            self.assertEqual((r["decision"],r["next_daily"]),("scale",next_day))
        self.assertEqual(perf.compute(OBS)["reason"],"missing_checks")
        self.assertEqual(perf.compute(dict(OBS,tracking_ok=True,fatigue=False))["reason"],"no_scale_authorization")

    def test_fields_cannot_override_decision(self):
        data=perf.advice(GROW)
        self.assertFalse(perf.validate(data,GROW))
        self.assertIn("假设算例",data["budget"]["cost_limit"])
        data["scale"]["increase"]="立即放量"
        self.assertTrue(perf.validate(data,GROW))
        self.assertTrue(perf.validate(dict(perf.advice(GROW),review=dict(daily="预算 500×10%=99")),GROW))
        for text in ("500 × 10% = 99元","５００ × １０％ ＝ ９９元","成本 × 任意数","仅看感觉"):
            self.assertTrue(perf.validate(dict(budget=dict(cost_limit=text)),None))


class Flow(old.Local):
    def setUp(self):
        super().setUp()
        self.search=self.base/"lookup"
        self.search.mkdir()
        self.case=self.base/"case"
        self.metrics=self.write("metrics.json",GROW)
        self.archive=market.row("facebook","ad_repository","22222222-1111-1111-1111-333333333333",
            "https://www.adsrepository.com/ads/22222222-1111-1111-1111-333333333333",
            "Pump Workshop","Pump parts for factories","MX","seen",["pump"])
        self.official=dict(platform="tiktok",provider="tiktok_top_ads",country="MX",country_basis="region",
            matched_term="pump",matched_in="body",source_type="top_ads",source_checked=True,detail_checked=True,
            source_url="https://ads.tiktok.com/business/creativecenter/topads/1234567891234567890/pc/en",
            id="1234567891234567890",publisher="Agua",body="Choose a water pump",keyword="pump",observed_at=str(old.DAY))
        self.parser=argparse.ArgumentParser()
        guided.commands(self.parser.add_subparsers())

    def query(self,rows,keep=None):
        n.write_json(self.search/"matches.json",rows)
        n.write_json(self.search/"ads.json",[r for r in rows if not r.get("reference_only")])
        state=dict(terms=["pump"],requested_country="MX",counts={"facebook":{},"tiktok":{}})
        state["scope_digest"]=n.digest([state["terms"],"MX",list(state["counts"]),rows])
        n.write_json(self.search/"status.json",state)
        if keep is not None:
            return market.confirm(argparse.Namespace(out=self.search,keep=keep))

    def command(self,*args):
        a=self.parser.parse_args(["run","--out",str(self.case)]+list(map(str,args)))
        return guided.run(a,teardown.analyze)

    def fill(self):
        plan=self.analyze()
        path=self.case/"review.json"
        form=read(path)
        for k in ("reviewer","limitations","next_step"):
            form[k]=plan[k]
        for row in form["copies"]:
            row.update(translation="工厂工业泵零件",structure="用途优先",risk="未核实参数")
        if "drafts" in form:
            for d in plan["drafts"]:
                d["ref"]=form["copies"][0]["ref"]
            form["drafts"]=plan["drafts"]
            for key,value in plan["advice"].items():
                if key not in ("budget","scale") or not form["advice"][key].get("increase",form["advice"][key].get("loss_cap","")):
                    form["advice"][key]=value
        n.write_json(path,form)
        return form

    def result(self,i=1):
        return self.case/("attempt-"+str(i))/"result"

    def test_archive_end_to_end_from_old_path(self):
        self.assertEqual(self.query([self.archive,self.official],[1]),2)
        self.assertEqual(self.command("--input",self.search/"ads.json","--metrics",self.metrics),2)
        self.assertFalse((self.case/"seed").exists())
        self.assertEqual(self.command(),2)
        self.assertFalse((self.result()/"strategy.md").exists())
        self.fill()
        self.assertEqual(self.command(),0)
        result=self.result(2)
        self.assertEqual(delivery.verify(result),0)
        text=(result/"strategy.md").read_text(encoding="utf8")
        for part in ("第三方存档","缺少已选同行的平台","tiktok","Pump Workshop","46.00","假设算例","复盘"):
            self.assertIn(part,text)
        self.assertNotIn("Agua",text)
        self.assertFalse((result/"report.md").exists())
        n.write_json(result/"evidence.json",[])
        self.assertEqual(delivery.verify(result),2)

    def test_copy_and_tampered_output(self):
        self.query([self.archive],[1])
        self.assertEqual(self.command("--lookup",self.search,"--task","copy"),2)
        self.fill()
        self.assertEqual(self.command(),0)
        path=self.result()/"strategy.md"
        self.assertNotIn("投放建议",path.read_text(encoding="utf8"))
        path.write_text("edited",encoding="utf8")
        self.assertEqual(delivery.verify(self.result()),2)

    def test_missing_or_no_match(self):
        for rows in ([],[self.archive]):
            self.query(rows)
            self.assertEqual(self.command("--lookup",self.search),2)
        self.query([self.archive],[])
        self.assertEqual(self.command("--lookup",self.search),2)
        self.assertFalse(self.case.exists())

    def test_wrong_scope(self):
        self.query([self.archive],[1])
        for task in ("market","media"):
            with self.assertRaises(ValueError):
                self.command("--lookup",self.search,"--task",task)
        self.assertEqual(self.command("--lookup",self.search,"--task","full"),2)
        self.fill()
        self.assertEqual(self.command(),2)
        self.assertFalse(read(self.result()/"validation.json")["passed"])

    def test_fake_and_modified_data(self):
        self.query([self.archive],[1])
        for bad in (dict(provider="tiktok_top_ads"),dict(source_checked=True),dict(country_basis="target"),
                    dict(source_url="https://example.org/ad"),dict(reference_only=False)):
            with self.assertRaises(ValueError):
                handoff.official(dict(self.archive,**bad))
        path=self.search/"peers.json"
        data=read(path)
        data["peers"][0]["body"]="pump edited"
        n.write_json(path,data)
        with self.assertRaises(ValueError):
            self.command("--lookup",self.search)

    def test_media_library(self):
        data=dict(self.archive,archive_id="123456789",country_basis="target",provider="media_ads_library",
                  source_url="https://mediaadslibrary.com/ad/pump-123456789")
        self.assertFalse(handoff.official(data))
        with self.assertRaises(ValueError):
            handoff.official(dict(data,archive_id="987654321"))

    def test_mixed_only_verified_go_to_analytics(self):
        self.query([self.archive,self.official],[1,2])
        self.assertEqual(self.command("--lookup",self.search,"--task","copy"),2)
        rows=read(self.case/"selected.json")
        self.assertEqual([r["id"] for r in rows],[self.official["id"]])
        self.assertTrue(rows[0]["relevant"])
        self.assertTrue((self.case/"review.json").exists())
        self.assertIn("Pump Workshop",(self.case/"reference.md").read_text(encoding="utf8"))

    def test_review_mutations(self):
        self.query([self.archive],[1])
        self.assertEqual(self.command("--lookup",self.search,"--metrics",self.metrics),2)
        form=self.fill()
        form["advice"]["budget"]["cost_limit"]="500 × 10% = 99 元"
        n.write_json(self.case/"review.json",form)
        self.assertEqual(self.command(),2)
        self.assertIn("复算",(self.result()/"partial.md").read_text(encoding="utf8"))
        n.write_json(self.metrics,dict(GROW,max_cac=600))
        with self.assertRaises(ValueError):
            self.command("--metrics",self.metrics)
        (self.case/"reference.md").write_text("changed",encoding="utf8")
        with self.assertRaises(ValueError):
            self.command()

    def test_missing_advice(self):
        self.query([self.archive],[1])
        self.command("--lookup",self.search,"--full-plan")
        form=self.fill()
        del form["advice"]["creative"]
        n.write_json(self.case/"review.json",form)
        self.assertEqual(self.command(),2)

    def test_full_bad_math(self):
        self.analyze()["advice"]["budget"]["cost_limit"]="500 × 10% = 99 元"
        self.prepare()
        self.assertIn("--metrics",self.finish())

    def test_full_metrics(self):
        self.analyze(cfg=dict(old.CFG,metrics=GROW))
        self.data["advice"].update(perf.advice(GROW))
        self.prepare()
        self.finish(True)
        self.assertIn("46.00",(self.out/"report.md").read_text(encoding="utf8"))

    def test_static_page_is_inert(self):
        folder=self.case/"assets"
        folder.mkdir(parents=True)
        item=dict(kind="landing",key="E1-landing",ref="E1")
        inspect_assets.save_item(folder,item,b"""<html lang="es"><p>View industrial pumps</p>
            <div hidden><input><button>Secret</button></div><input type="hidden" value="secret">
            <input value="private"><form action="/inbox?token=no"><button>Compare <b>models</b></button></form>
            <a href="javascript:void(0)">Details</a><script>hidden</script></html>""","https://example.org/")
        n.write_json(folder/"captures.json",dict(items=[item]))
        guided.gallery(self.case,None,None)
        index=read(self.case/"media-index.json")
        self.assertFalse(index["reviewed"])
        self.assertEqual(index["items"][0]["controls"],1)
        self.assertIn("Compare models",n.dump(index))
        for text in ("private","Secret","javascript:","token="):
            self.assertNotIn(text,n.dump(index))

    def test_audio_duration_is_clamped(self):
        wav=self.base/"sample.wav"
        with wave.open(str(wav),"wb") as f:
            f.setparams((1,2,16000,0,"NONE",""))
            f.writeframes(bytes(32000))
        self.assertEqual(transcribe.timed(wav,[dict(start=0,end=1.4,text="voice")])[0]["end"],1)
        with self.assertRaises(ValueError):
            transcribe.timed(wav,[dict(start=2,end=3,text="outside")])

    def test_optional_asr_is_not_a_review(self):
        a=self.parser.parse_args(["run","--out",str(self.case),"--input",str(self.metrics),"--product","pump"])
        with patch.dict("os.environ",{"AD_TEARDOWN_MODEL":str(self.base/"tiny.bin")}), patch.object(guided,"prepare",return_value=2):
            self.assertEqual(guided.run(a,teardown.analyze),2)
        self.assertEqual(a.model,self.base/"tiny.bin")

    def test_default_formula_and_scope(self):
        self.query([self.archive],[1])
        self.assertEqual(self.command("--lookup",self.search,"--full-plan"),2)
        self.assertIn("成交率",read(self.case/"review.json")["advice"]["budget"]["cost_limit"])
        self.fill()
        self.assertEqual(self.command(),0)
        self.assertNotIn("假设算例",(self.result()/"strategy.md").read_text(encoding="utf8"))
        with self.assertRaises(ValueError):
            self.command("--task","full")

    def test_official_reference_immutable(self):
        self.query([self.official],[1])
        self.assertEqual(self.command("--lookup",self.search,"--task","copy"),2)
        with self.assertRaises(ValueError):
            self.command("--task","full")
        (self.case/"reference.md").write_text("edited",encoding="utf8")
        with self.assertRaises(ValueError):
            self.command()
