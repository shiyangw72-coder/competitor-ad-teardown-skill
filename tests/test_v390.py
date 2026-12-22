"""Offline adversarial fixtures. No credentials, external requests or saved live results."""
import argparse
from contextlib import redirect_stdout
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs,urlsplit

import test_market as old
import catalogues as c
import expansion as ex
import guided
import handoff
import history_index as history
import lookup
import market
import normalize_ads as n
from research import read
import teardown

SP='<link rel="canonical" href="https://www.sprites.ai/pump-ads"><h2>Meta Ad Library</h2>'
CARD=('<article><p>Hydro</p><span>Sponsored</span><p class="whitespace-pre-line">Choose a pump for the factory</p>'
      '<span>Active</span><span>example.com</span><b>Industrial pump</b><p>Shop now</p></article>')
WS=('<link rel="canonical" href="https://whatscales.io/brands/hydro"><h1>Hydro ads</h1><p>Meta Ad Library</p>'
    '<article><span class="brand">Hydro</span><p class="copy"><strong>Industrial pump</strong>'
    'Talk to an engineer</p><a href="https://www.facebook.com/ads/library/?id=1234567890">See in Ad Library ↗</a></article>')


class Sources(unittest.TestCase):
    def test_card(self):
        r=c.parse(SP+CARD+CARD,c.SP,'pump',['pump'])
        self.assertEqual(len(r),1)
        self.assertEqual((r[0]['country'],r[0]['platform'],r[0]['source_checked']),('??','meta',False))
        self.assertIn("Choose",r[0]["body"])
        with self.assertRaises(ValueError):
            handoff.official(r[0])

    def test_script_not_evidence(self):
        for block in ('<script>'+CARD+'</script>',CARD.replace("Sponsored","Blog"),
                      CARD.replace('article','aside'),CARD.replace('Choose','<span hidden>Choose').replace('factory','factory</span>')):
            self.assertFalse(c.parse(SP+block,c.SP,"pump",['pump']))

    def test_wrong_page(self):
        with self.assertRaises(ValueError):
            c.parse(SP+CARD,c.SP,"robots",["pump"])
        with self.assertRaises(ValueError):
            c.parse(WS.replace("Meta Ad Library","irrelevant page"),c.WS,"hydro",["pump"])

    def test_advertiser(self):
        r=c.parse(WS,c.WS,"hydro",["pump"])
        self.assertEqual(r[0]["matched_in"],"title")
        self.assertTrue(r[0]["official_url"].endswith("1234567890"))
        for raw in [WS.replace("Hydro ads","Somebody ads"),WS.replace("www.facebook.com","fake.example"),
                    WS.replace("class=\"copy\"","class=\"description\""),WS.replace("See in Ad","Another")]:
            self.assertEqual(c.parse(raw,c.WS,"hydro",["pump"]),[])

    def test_directory(self):
        page=b'<link rel="canonical" href="https://whatscales.io/brands"><a href="/brands/hydro">Hydro pumps</a><a href="https://example.com/">other pump</a>'
        with patch("inspect_assets.fetch",return_value=(page,"https://whatscales.io/brands")):
            self.assertEqual(c.directory(lookup.Requests(True),["pump"]),["hydro"])

    def test_music_or_label_not_ad(self):
        self.assertFalse(c.parse(WS.replace("Talk to an engineer","Call today"),c.WS,'hydro',['engineer']))
        self.assertFalse(c.parse(SP+CARD+'<p>Notes on gardens</p>',c.SP,"pump",["gardens"]))

    def test_fixed_hosts(self):
        self.assertEqual(c.address(c.WS,"plants / @ example.com"),"https://whatscales.io/brands/plants-example-com")
        with self.assertRaises(ValueError):
            c.address("other.example","pump")


class Flow(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.base=Path(t.name)
        self.out=self.base/"query"
        self.p=argparse.ArgumentParser()
        sub=self.p.add_subparsers()
        lookup.commands(sub)
        guided.commands(sub)
        for name,kwargs in (("lookup.time.sleep",dict(return_value=None)),
                            ("market.media",dict(return_value=[])),("inspect_assets.fetch",dict(side_effect=AssertionError)),
                            ("expansion.suggestions",dict(return_value=None))):
            wrapper=patch(name,**kwargs)
            wrapper.start()
            self.addCleanup(wrapper.stop)
        ctx=redirect_stdout(io.StringIO())
        ctx.__enter__()
        self.addCleanup(ctx.__exit__,None,None,None)
        self.searched=[]

    def args(self,*opts,word="perfume",cc="BR"):
        return self.p.parse_args(["lookup","--term",word,"--country",cc,"--out",str(self.out)]+list(map(str,opts)))

    def file(self,name,data):
        path=self.base/name
        n.write_json(path,data)
        return path

    def get(self,host,path,proxy):
        self.assertEqual(host,market.REPO)
        if path.startswith("/ads?"):
            args=parse_qs(urlsplit(path).query)
            term=args['q'][0]
            self.searched.append(term)
            i=int(term=="perfume")
            self.item=dict(old.ITEM,id=old.KEY[:-1]+str(i),description=term+" for the factory",
                           platform=args["platform"][0])
            return old.results(self.item).replace(old.KEY,self.item["id"]).replace('value="perfume"','value="'+term+'"')
        return old.detail(platform=market.LABEL[self.item["platform"].split("-")[0]],body=self.item["description"]).replace(old.KEY,self.item["id"])

    def go(self,*opts):
        with patch("market.get",side_effect=self.get):
            return lookup.run(self.args(*opts))

    def confirm(self,*indices):
        return market.confirm(argparse.Namespace(out=self.out,keep=indices,history=self.base/"history"))

    def test_first_hit_does_not_stop_other_terms(self):
        self.assertEqual(self.go("--term","pump"),0)
        self.assertEqual(self.searched,["perfume","perfume","pump","pump"])
        self.assertEqual(len(read(self.out/"matches.json")),4)
        self.assertNotIn("perfume",n.dump(read(self.out/"diagnostic.json")))

    def test_excluded_keeps_searching(self):
        recipe=self.file("recipe.json",dict(local=["perfume","pump"],exclude=["perfume"]))
        self.assertEqual(self.go("--recipe",recipe,"--limit","1"),0)
        s=read(self.out/"status.json")
        self.assertEqual(len(s["skipped"]),2)
        self.assertTrue(all(x["matched_term"]=="pump" for x in read(self.out/"matches.json")))

    def test_screen_full_body_before_excerpt(self):
        text="perfume packaging for a factory. "+"word "*45+"wrong market"
        hit=market.repo_detail(old.detail(body=text),dict(old.ITEM,description=text),"facebook","BR","perfume",
            lambda r:ex.reason(r,dict(require=[],exclude=["wrong market"])))
        self.assertEqual(hit["_reject"],"excluded")
        self.assertNotIn("wrong market",hit["body"])

    def test_multi_industry_local_terms(self):
        for word,cc,expected in [("车险","BR","seguro auto"),("课程","MX","curso"),("二手车","CO","autos usados"),
                   ("咖啡","FR","café"),("柳编篮","US","willow basket"),("工业泵","MX","bomba industrial")]:
            self.assertEqual(ex.plan(self.args("--expand",word=word,cc=cc),[word])["queue"][0],expected)
        recipe=self.file("rx.json",dict(local=["発注管理"],aliases=["在庫管理"],scenes=["受発注"],require=["管理"]))
        args=self.args("--recipe",recipe,"--offline",word="采购系统",cc="JP")
        self.assertEqual(lookup.run(args),2)
        self.assertEqual(read(self.out/"status.json")["plan"]["queue"],["発注管理","在庫管理","受発注"])

    def test_invalid_recipe(self):
        for data in (dict(aliases=["https://sample.com"]),dict(merchant="x"),dict(topic="../secret"),dict(local="pump"),
                     dict(exclude=["abc\nxyz"]),dict(aliases=["x"]*11),dict(brands=["api_key=something"])):
            with self.assertRaises(ValueError):
                lookup.run(self.args("--recipe",self.file("bad.json",data)))

    def test_brand_only_is_not_a_product(self):
        recipe=self.file("rx.json",dict(brands=["Hydro"]))
        self.assertEqual(self.go("--recipe",recipe),0)
        self.assertIn("Hydro",self.searched)
        self.assertEqual(len(read(self.out/"matches.json")),2)
        self.assertIn("brand_only",[x["cause"] for x in read(self.out/"status.json")["skipped"]])

    def test_follow_up(self):
        self.go("--term","pump","--limit","1")
        old_folder=self.out
        self.assertEqual(self.confirm(),2)
        self.out=self.base/"second"
        self.go("--term","pump","--follow-up",old_folder)
        self.assertEqual(self.searched,["perfume","perfume","pump","pump"])
        self.assertTrue(all(x["matched_term"]=="pump" for x in read(self.out/"matches.json")))
        self.assertEqual(read(self.out/"status.json")["progress"]["round"],2)

    def test_foreign_scope_cannot_resume(self):
        self.go()
        self.confirm()
        prev=self.out
        self.out=self.base/"second"
        with self.assertRaises(ValueError):
            lookup.run(self.args("--follow-up",prev,cc="JP"))

    def test_follow_up_respects_block(self):
        with patch("market.get",side_effect=ValueError("HTTP 429")) as f:
            self.assertEqual(lookup.run(self.args()),2)
            self.assertEqual(f.call_count,1)
            self.confirm()
            prev=self.out
            self.out=self.base/"second"
            self.assertEqual(lookup.run(self.args("--term","pump","--follow-up",prev)),2)
            self.assertEqual(f.call_count,1)

    def test_budget(self):
        with patch("lookup.LIMIT",3):
            self.go("--term","pump")
        s=read(self.out/"status.json")
        self.assertEqual(len(s["checks"]),3)
        self.assertTrue(s["request_limit_reached"])

    def test_history_dedup_and_cached_scope(self):
        self.go()
        self.assertEqual(self.confirm(1,2),0)
        folder=self.base/"history"
        history.record(folder,read(self.out/"peers.json"))
        files=list((folder/history.STORE).glob("*.json"))
        self.assertEqual(len(files),2)
        self.out=self.base/"cache"
        self.assertEqual(lookup.run(self.args("--cache-days",0,"--history",folder)),2)
        s=read(self.out/"status.json")
        self.assertEqual((s["status"],s["checks"],s["history_count"]),("cached",[],2))
        self.assertEqual(read(self.out/"matches.json"),[])
        self.assertEqual(s["missing"],["facebook","tiktok"])
        self.assertNotIn("post_url",n.dump(read(self.out/"history.json")))

    def test_ignored_history(self):
        self.go()
        self.confirm(1)
        folder=self.base/"history"
        self.out=self.base/"other"
        lookup.run(self.args("--history",folder,"--offline",cc="US"))
        self.assertFalse((self.out/"history.json").exists())
        self.out=self.base/"official"
        lookup.run(self.args("--history",folder,"--offline","--official-only"))
        self.assertFalse((self.out/"history.json").exists())
        next((folder/history.STORE).glob("*.json")).write_text("edited",encoding="utf8")
        self.out=self.base/"again"
        lookup.run(self.args("--history",folder,"--offline"))
        self.assertFalse((self.out/"history.json").exists())

    def test_tamper(self):
        self.go()
        path=self.out/"status.json"
        s=read(path)
        s["progress"]["blocked"]=["example.org"]
        n.write_json(path,s)
        with self.assertRaises(ValueError):
            self.confirm(1)

    def test_ideas_do_not_certify_a_market(self):
        idea=c.parse(SP+CARD,c.SP,"pump",["pump"])[0]
        def inject(req,a,cfg,platforms,hints,ideas):
            ideas.append(idea)
        with patch("expansion.suggestions",side_effect=inject),patch("market.repo_search",return_value=[]):
            self.assertEqual(self.go("--expand","--term","pump"),2)
        self.assertFalse(read(self.out/"matches.json"))
        self.assertEqual(len(read(self.out/"ideas.json")),1)
        args=["run","--lookup",str(self.out),"--ideas","1","--task"]
        dest=self.base/"case"
        with self.assertRaises(ValueError):
            guided.run(self.p.parse_args(args+["full","--out",str(dest)]),teardown.analyze)
        self.assertEqual(guided.run(self.p.parse_args(args+["strategy","--out",str(dest)]),teardown.analyze),2)
        self.assertEqual(read(dest/"review.json")["copies"][0]["ref"],"I1")
        self.assertIn("国家、定向和在投状态均未核实",(dest/"reference.md").read_text(encoding="utf8"))
        n.write_json(self.out/"ideas.json",[dict(idea,country="BR")])
        with self.assertRaises(ValueError):
            handoff.selected_ideas(self.out,[1])
