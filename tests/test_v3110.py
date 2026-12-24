"""Local synthetic cases for host evidence, coverage gaps and limited-sample review."""
import argparse
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import test_v350 as fixture
import delivery
import discover as d
import expansion
import guided
import handoff
import host_links as h
import inspect_assets as net
import lookup
import market
import normalize_ads as n
import performance
from research import read
import teardown

AD=fixture.AD
URL="https://www.sprites.ai/pump-example-ads/ad/"+AD
META=d.FB+"?id="+AD
BODY=fixture.BODY


def sprite(name="Pump Example",body=BODY):
    return (f'<link rel="canonical" href="{URL}"><p>Ad {AD}</p>'
            f'<p>{name}</p><span>Sponsored</span><p>{body}</p><dt>Advertiser</dt><dd>{name}</dd>'
            '<dt>Format</dt><dd>Image ad on Facebook and Instagram</dd>'
            f'<dt>Meta Ad Library ID</dt><dd><a href="{META}">{AD}</a></dd>'
            '<p>Source</p><p>Meta Ad Library, read this week</p>'
            f'<h2>What the ad says</h2><blockquote>{body}</blockquote>')


class Network(unittest.TestCase):
    def setUp(self):
        s=patch("lookup.time.sleep")
        self.sleep=s.start()
        self.addCleanup(s.stop)
        self.req=lookup.Requests(market_mode=True)
        self.req.budget=78

    def test_timeout_once(self):
        attempts=iter([TimeoutError("private"),["ok"]])
        def call():
            item=next(attempts)
            if isinstance(item,Exception):
                raise item
            return item
        self.assertEqual(market.attempt(self.req,"facebook",market.REPO,"search",call),["ok"])
        self.assertEqual(self.req.count,2)
        self.assertNotIn("private",str(self.req.log))
        self.assertGreater(self.sleep.call_args[0][0],10)
        self.assertEqual(self.req.log[1]["retry_of"],0)
        self.assertEqual(market.coverage(self.req.log)[market.REPO]["retries"],1)
        self.assertIn("RETRY_RECOVERED",market.reason_codes("no_match",[],[],self.req.log))

    def test_transient_at_most_once(self):
        def call():
            raise net.TemporaryDetailError("HTTP 503")
        for _ in range(4):
            self.req.get("facebook",market.REPO,"search",call)
        self.assertEqual(self.req.count,2)
        self.assertIn(market.REPO,self.req.stopped)

    def test_never_retry_restrictions(self):
        for err in ("HTTP 401","HTTP 403","HTTP 404","HTTP 407","HTTP 429","HTTP 451","HTTP 503"):
            r=lookup.Requests(True)
            r.budget=78
            def fail():
                raise ValueError(err)
            r.get("facebook",market.REPO,"search",fail)
            self.assertEqual(r.count,1)
            if err!="HTTP 404":
                self.assertIn(market.REPO,r.stopped)

    def test_no_retry_past_budget(self):
        self.req.count=77
        def fail():
            raise TimeoutError
        self.req.get("facebook",market.REPO,"search",fail)
        self.assertEqual(self.req.count,78)

    def test_reasons_combine(self):
        codes=market.reason_codes("below_goal",["tiktok"],[1],[],dict(goal=40))
        self.assertEqual(set(codes),{"BELOW_GOAL","NEED_REVIEW","GAP_PLATFORM"})
        self.assertEqual(delivery.audit("junk")["reason_codes"],["LINT_ONLY"])


class LinkFlow(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.parser=argparse.ArgumentParser()
        m=self.parser.add_subparsers()
        lookup.commands(m)
        guided.commands(m)
        self.out=self.folder/"lookup"
        self.urls=self.folder/"links.txt"
        self.host=self.folder/"host.json"
        self.plan=self.folder/"plan"
        for p in (patch("lookup.time.sleep"),patch("inspect_assets.fetch",side_effect=AssertionError("unexpected access"))):
            p.start()
            self.addCleanup(p.stop)

    def go(self,urls,*opts):
        self.urls.write_text(urls,encoding="utf8")
        args=self.parser.parse_args(["lookup","--term","pump","--country","US","--links-only",
              "--out",str(self.out),"--links",str(self.urls),*map(str,opts)])
        with redirect_stdout(io.StringIO()):
            return lookup.run(args)

    def run_job(self,*args):
        options=self.parser.parse_args(["run","--out",str(self.plan),*map(str,args)])
        with redirect_stdout(io.StringIO()):
            return guided.run(options,teardown.analyze)

    def test_canonical(self):
        self.assertEqual(h.canonical(META+"&token=private#fragment"),META)
        self.assertEqual(h.canonical(URL+"?auth=private"),URL)
        self.assertEqual(h.canonical(URL,True),"")
        for bad in [META+"&id="+AD,URL+"/more",URL.replace(".ai/",".ai.evil/"),URL.replace("https:","http:"),
                    META.replace("www.","user@"),META.replace("id=","id=x"),"https://localhost/ads/library/?id=1234567890",
                    META.replace(".com/",".com:443/"),URL.replace("/ad/","/../ad/")]:
            with self.assertRaises(ValueError):
                self.go(bad)

    def test_sprite_binds_fields(self):
        self.assertEqual(h.sprite(sprite(),URL),(AD,"Pump Example",BODY))
        for raw in (sprite().replace(META,d.FB+"?id=98798798787"),sprite().replace("Pump Example","Other",1),
                    sprite().replace(BODY,"Another caption",1),sprite().replace('rel="canonical"','rel="x"'),
                    sprite().replace("Sponsored","not sponsored"),sprite().replace("Meta Ad Library ID","Other ID"),
                    sprite().replace("<dt>Advertiser","<dt hidden>Advertiser")):
            with self.assertRaises(ValueError):
                h.sprite(raw,URL)

    def test_offline_and_scope(self):
        for opt in ("--official-only","--target-only"):
            with self.assertRaises(ValueError):
                self.go(URL,opt)
        with self.assertRaises(ValueError):
            self.go(META,"--platform","tiktok")
        self.assertEqual(self.go(URL,"--offline"),2)
        self.assertEqual(read(self.out/"status.json")["checks"],[])

    def test_mirror_never_proves_country(self):
        with patch("inspect_assets.fetch",return_value=(sprite().encode(),URL)) as fetch:
            self.assertEqual(self.go(URL+"?token=private\n"+URL),2)
            self.assertEqual(fetch.call_count,1)
        self.assertFalse(read(self.out/"matches.json"))
        self.assertEqual(read(self.out/"status.json")["status"],"creative_only")
        self.assertNotIn("private",(self.out/"link-report.json").read_text(encoding="utf8"))
        self.assertEqual(handoff.selected_ideas(self.out,[1])["peers"][0]["archive_id"],AD)
        self.assertEqual(self.run_job("--lookup",self.out,"--task","strategy","--ideas",1),2)
        self.assertIn("claim_note",(self.plan/"NEXT.md").read_text(encoding="utf8"))

    def test_inaccessible_meta_keeps_mirror(self):
        def get(url,*args,**kwargs):
            if url==META:
                raise ValueError("HTTP 403")
            return sprite().encode(),URL
        with patch("inspect_assets.fetch",side_effect=get):
            self.go(META+"\n"+URL)
        status=read(self.out/"status.json")
        self.assertIn("SOURCE_INCOMPLETE",status["reason_codes"])
        self.assertIn("CREATIVE_ONLY",status["reason_codes"])
        self.assertEqual(status["idea_count"],1)
        self.assertNotIn("private",str(status["diagnostic"]))

    def test_official_page_without_market_is_creative_only(self):
        html="".join("<p>"+line.replace("\u200b","")+"</p>" for line in fixture.dialog()["text"].splitlines())
        with patch("inspect_assets.fetch",return_value=(html.encode(),META)):
            self.go(META,"--official-only")
        self.assertFalse(read(self.out/"matches.json"))
        self.assertEqual(handoff.selected_ideas(self.out,[1])["peers"][0]["provider"],"meta_public")

    def test_host_evidence_rejects_wrong_scope(self):
        for change in [dict(country_seen="JP"),dict(observed_at="2000-01-01"),dict(platform_label="Instagram"),
                       dict(id="888888888"),dict(text="an ad"),dict(search_text="unrelated")]:
            n.write_json(self.host,[dict(fixture.dialog(),**change)])
            with self.assertRaises(ValueError):
                self.go(META,"--host-evidence",self.host)

    def test_conflicting_id(self):
        n.write_json(self.host,[fixture.dialog()])
        with patch("inspect_assets.fetch",return_value=(sprite(body="Another pump offer").encode(),URL)):
            self.go(META+"\n"+URL,"--host-evidence",self.host)
        self.assertIn("LINK_CONFLICT",read(self.out/"status.json")["reason_codes"])
        for name in ("ideas","matches"):
            self.assertFalse(read(self.out/(name+".json")))

    def review(self):
        n.write_json(self.host,[fixture.dialog()])
        with patch("inspect_assets.fetch",return_value=(sprite().encode(),URL)):
            self.go(URL+"\n"+META,"--host-evidence",self.host,"--goal",40)
        self.assertEqual(read(self.out/"matches.json")[0]["country_basis"],"host_filter")
        self.assertFalse(read(self.out/"ads.json"))
        with redirect_stdout(io.StringIO()):
            self.assertEqual(market.confirm(argparse.Namespace(out=self.out,keep=[1])),2)
        self.assertIn("SINGLE_SAMPLE",handoff.reviewed(self.out)["reason_codes"])

    def test_light_end_to_end(self):
        self.review()
        self.assertEqual(self.run_job("--lookup",self.out,"--task","strategy"),2)
        form=read(self.plan/"review.json")
        self.assertEqual(len(form["drafts"]),1)
        self.assertEqual(list(form["advice"]),["creative"])
        self.assertEqual(read(self.plan/"step.json")["reason_codes"],["NEED_REVIEW"])
        form.update(reviewer="工程复核",limitations="只有一条记录无法推断效果",next_step="另查其他主体的文案")
        form["copies"][0].update(translation="过滤工业泵",structure="用途开头",risk="流量未知")
        form["drafts"][0].update(hook="Which filter fits?",body="Compare pump designs for your process",
            title="Compare pumps",description="Choose by flow",cta="Ask an engineer",change="突出参数",hypothesis="技术人员更关注选型")
        form["advice"]["creative"].update(variable="测试提问式开场",control="保持同一受众",metric="合格询盘率")
        n.write_json(self.plan/"review.json",form)
        self.assertEqual(self.run_job(),0)
        result=self.plan/"attempt-1/result"
        self.assertEqual(delivery.verify(result),0)
        self.assertIn("单例简版",(result/"strategy.md").read_text(encoding="utf8"))
        self.assertFalse((result/"report.md").exists())
        self.assertEqual(read(self.plan/"step.json")["reason_codes"],["VERIFIED"])
        with self.assertRaises(ValueError):
            self.run_job("--full-plan")

    def test_explicit_full_and_malformed_form(self):
        self.review()
        self.run_job("--lookup",self.out,"--task","strategy","--full-plan")
        form=read(self.plan/"review.json")
        self.assertEqual(len(form["drafts"]),3)
        self.assertEqual(len(form["advice"]),6)
        form["copies"]=[None]
        form["drafts"][0]=None
        form["advice"]["budget"]["delay"]="3 days"
        form["advice"]["scale"]["increase"]="=100"
        n.write_json(self.plan/"review.json",form)
        self.assertEqual(self.run_job(),2)
        prob=read(self.plan/"attempt-1/result/validation.json")
        for field in ("copies[0].translation","drafts[0]","drafts[2].body","advice.budget.delay","advice.scale.increase","reviewer","limitations"):
            self.assertIn(field,str(prob["issues"]))
        self.assertEqual(prob["reason_codes"],["VALIDATION_FAILED"])


class CopyRules(unittest.TestCase):
    def test_non_assertive(self):
        for s in ("Check if your size is in stock","Ask whether the item is in stock","查看是否有现货"):
            self.assertFalse(delivery.claims(s,{})[0],s)
        self.assertTrue(delivery.claims("Check if your size is in stock and get 50% off",{})[0])

    def test_direct_claims(self):
        for s in ("in stock","When it’s gone, it’s gone","when it's gone","while supplies last","现货","售完即止","hasta agotar existencias","últimas peças","仅剩几件"):
            self.assertTrue(delivery.claims(s,{})[0],s)
        self.assertTrue(delivery.claims("Hurry",{})[1])
        self.assertTrue(delivery.claims("In stock",{"meta":"12345678901"})[0])
        self.assertFalse(delivery.claims("Now in stock",{"business confirmation":"in stock"})[0])

    def test_numeric_errors(self):
        errors=performance.validate(dict(budget=dict(cost_limit="a=b",delay="1"),scale=dict(increase="３％")),None)
        for name in ("cost_limit","delay","increase"):
            self.assertIn(name,str(errors))

    def test_all_recipe_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"bad.json"
            n.write_json(path,dict(require=["abc"]*12,exclude=["def"]*11,brands=["https://private.local"],junk=[]))
            with self.assertRaises(ValueError) as e:
                expansion.plan(argparse.Namespace(recipe=path),["pumps"])
            for key in ("require","exclude","brands[0]","Unknown"):
                self.assertIn(key,str(e.exception))
            self.assertNotIn("private.local",str(e.exception))

    def test_plural(self):
        self.assertEqual(expansion.plural("dress"),["dresses"])
        self.assertEqual(expansion.plural("dresses"),["dress"])


class ExtraCases(unittest.TestCase):
    def test_successful_first_retail_page_enables_supplement(self):
        import public_cards as pc
        req=lookup.Requests(True)
        req.log=[dict(platform="facebook",host=pc.SITE,result="read")]
        args=argparse.Namespace(catalog="auto",catalog_only=False,country="GB",goal=40)
        cfg=dict(core=["garden"])
        with patch("market.attempt",return_value=[]) as calls:
            pc.collect(req,args,["facebook","tiktok"],cfg,lambda x:None,[],supplement=True)
        self.assertEqual(calls.call_count,4)
        self.assertTrue(all(c.args[1]=="facebook" for c in calls.call_args_list))

    def test_skip_unavailable_collection(self):
        import public_cards as pc
        req=lookup.Requests(True)
        args=argparse.Namespace(catalog="auto",catalog_only=False,country="GB",goal=40)
        with patch("market.attempt",side_effect=AssertionError):
            pc.collect(req,args,["tiktok"],dict(core=["garden"]),lambda x:None,[],supplement=True)

    def test_link_errors_combined(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"urls"
            p.write_text("https://localhost?token=redacted\n"+URL+"\nhttp://bad.example/",encoding="utf8")
            with self.assertRaises(ValueError) as exc:
                lookup.links(p,["facebook"],False)
            self.assertIn("line 1",str(exc.exception))
            self.assertIn("line 3",str(exc.exception))
            self.assertNotIn("redacted",str(exc.exception))

    def test_claim_note_only_resolves_reviewable_wording(self):
        draft=dict(ref="R1",hook="Hurry",body="Compare designs for your project",title="View designs",
                   description="Find the right fit",cta="Talk to us",change="场景切入",hypothesis="工程客户重视适配")
        form=dict(drafts=[draft],advice=dict(creative=dict(variable="测试不同开头",control="保持相同地区",metric="合格询盘比率")))
        data=dict(R1=dict(bodies=["Industrial equipment"],titles=[],cta=""))
        errors=lambda:delivery.campaign(form,data,{},light=True)[0]
        self.assertIn("claim_note",str(errors()))
        draft["claim_note"]="用于情绪表达，无库存与折扣陈述"
        self.assertFalse(errors())
        draft["hook"]="When it's gone, it's gone"
        self.assertTrue(errors())

    def test_reference_cannot_authorize_brand_claim(self):
        self.assertTrue(delivery.claims("Only a few left",{ "competitor": META })[0])
        self.assertTrue(delivery.claims("Get 15% off",{"offer":"5% off"})[0])
