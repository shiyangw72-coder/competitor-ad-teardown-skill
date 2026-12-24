"""Offline release gates. No live ad snapshots, secrets, or browser dependencies."""
import argparse
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit, parse_qs, urlencode

import test_market as old
import expansion
import history_index
import handoff
import inspect_assets as net
import lookup
import market
import normalize_ads as n
import public_cards as c
from research import read
import volume


def link(p="facebook",term="perfume",cc="BR",next_id="page02"):
    q=urlencode(dict(platform=p+"-ads",q=term,country=cc,cursor=next_id))
    return '<noscript><a href="/ads?'+q.replace("&","&amp;")+'">Next page</a></noscript>'


def catalog(visible=True,cc="GBR",title="Puzzle Game 800",identifier="a"*32,platform="facebook"):
    item=dict(ad_key=identifier,platform=platform,countries=[cc],first_seen=1669991000,
        last_seen=1731025500,title=title,advertiser_name="Gamer Studios",page_name="Gamer Studios")
    head='<link rel="canonical" href="'+c.address(platform,"games",1)+'"><a aria-label="Page 1" aria-current="page">1</a>'
    card=('<article data-creative-card data-ad-key="'+identifier+'"><button data-library-open="'+identifier+'">'
          '<p>Gamer Studios</p><span>'+title+'</span><img src="/images/platform/'+platform+'.svg"><span>Last Seen</span></button></article>')
    blob='<script type="application/json" data-detail-config>'+json.dumps(dict(ads=[item]))+'</script>'
    return head+(card if visible else "")+blob


class Collection(unittest.TestCase):
    def parse(self,html,cc="GB"):
        return c.parse(html,"facebook","games",1,cc,dict(core=["puzzle"],exclude=[],require=[]))

    def test_real_keys_required(self):
        self.assertEqual(self.parse(catalog(visible=False)),[])
        self.assertEqual(self.parse(catalog().replace('data-library-open="a','data-library-open="b')),[])
        self.assertEqual(self.parse(catalog().replace("Puzzle Game","Example",1)),[])
        self.assertEqual(self.parse(catalog().replace("<article ","<article hidden ")),[])

    def test_exact_country_and_campaign(self):
        self.assertEqual(self.parse(catalog(),"US"),[])
        self.assertEqual(self.parse(catalog(cc="GB")),[])
        self.assertEqual(self.parse(catalog().replace('"platform": "facebook"','"platform": "tiktok"')),[])
        self.assertEqual(self.parse(catalog(title="Arcade Game")),[])
        row=self.parse(catalog())[0]
        self.assertTrue(c.valid(row))
        self.assertFalse(handoff.official(row))
        self.assertFalse(row["detail_checked"])
        self.assertTrue(row["card_checked"])

    def test_cards_distinct_from_details(self):
        item=self.parse(catalog())[0]
        for copy in (dict(item,source_url="https://example.org/"),dict(item,country="ZZ"),
                     dict(item,archive_id=""),dict(item,detail_checked=True),dict(item,source_checked=True)):
            with self.assertRaises(ValueError):
                handoff.official(copy)
        self.assertNotEqual(expansion.key(item),expansion.key(dict(item,archive_id="b"*32)))

    def test_invalid_pagination(self):
        with self.assertRaises(ValueError):
            self.parse(catalog().replace("Page 1","Page 2"))
        for path in [("facebook","../host",1),("both","games",1),("facebook","apps",6)]:
            with self.assertRaises(ValueError):
                c.address(*path)

    def test_eu_benchmark_is_not_an_ad_with_copy(self):
        r=dict(ad_archive_id="1234567890",page_name="Example Bike",ad_library_url="https://www.facebook.com/ads/library/?id=1234567890",
               top_eu_country="DE",platforms="FACEBOOK, INSTAGRAM")
        items=c.european(json.dumps(r),"DE",["bike"])
        self.assertEqual(len(items),1)
        self.assertFalse(items[0]["detail_checked"])
        with self.assertRaises(ValueError):
            handoff.official(items[0])
        self.assertFalse(c.european(json.dumps(r),"IT",["bike"]))
        self.assertFalse(c.european(json.dumps(r),"DE",["shoe"]))
        for bad in [dict(r,platforms="INSTAGRAM"),dict(r,ad_archive_id="2222222222"),dict(r,ad_library_url="https://example.org/")]:
            self.assertFalse(c.european(json.dumps(bad),"DE",["bike"]))

    def test_benchmark_exact_route(self):
        for url in ("https://example.org",c.BENCH+"?redirect=1"):
            with self.assertRaises(ValueError):
                net.fetch(url,"benchmark",origin=c.EU)


class Volume(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name)
        self.out=self.base/"q"
        self.parser=argparse.ArgumentParser()
        lookup.commands(self.parser.add_subparsers())
        self.existing={}
        for key,kwargs in [
            ("lookup.time.sleep",dict(return_value=None)),("inspect_assets.fetch",dict(side_effect=AssertionError)),
            ("market.media",dict(return_value=[])),("expansion.suggestions",dict(return_value=None))]:
            m=patch(key,**kwargs)
            m.start()
            self.addCleanup(m.stop)

    def go(self,*options,path=None):
        args=self.parser.parse_args(["lookup","--country","BR","--term","perfume","--out",str(path or self.out),*options])
        with contextlib.redirect_stdout(io.StringIO()):
            return lookup.run(args)

    def serve(self,host,path,proxy):
        self.assertEqual(host,market.REPO)
        if not path.startswith("/ads?"):
            item=self.existing[path.split("/")[-1]]
            return old.detail(platform="Facebook" if item["platform"]=="facebook-ads" else "TikTok",
               body=item["description"]).replace(old.KEY,item["id"]).replace(old.ITEM["advertiser_name"],item["advertiser_name"])
        params=parse_qs(urlsplit(path).query)
        p=params["platform"][0].split("-")[0]
        page=int(params.get("cursor",["page01"])[0][4:])
        vals=[]
        for j in range(20):
            num=100000000000+(10000 if p=="facebook" else 0)+20*page+j
            key=old.KEY[:-12]+str(num)
            self.existing[key]=item=dict(old.ITEM,id=key,external_ad_id=str(num),
                 advertiser_name="Brand "+str(num),platform=p+"-ads",
                 description="Perfume for everyday use "+str(num))
            vals.append(item)
        cards="".join('<a href="/ads/'+x["id"]+'">Card</a>' for x in vals)
        return old.results().split("<a href")[0]+cards+old.data("initialAds",vals)+(
            link(p,next_id="page%02d"%(page+1)) if page<8 else "")

    def test_budget(self):
        self.assertEqual(volume.budget(100),180)
        for x in (True,0,-1,29,101,1000):
            with self.assertRaises(ValueError):
                volume.budget(x)

    def test_link_scope(self):
        self.assertEqual(volume.cursor(link(),"facebook","BR","perfume"),"page02")
        for bad in (link("tiktok"),link(cc="US"),link(term="coffee"),link(next_id="../x"),
                    link().replace("/ads?","https://other.org/ads?"),link()+link(),
                    link().replace("cursor=","q=x&amp;cursor="),link().replace("/ads?","//ads?")):
            self.assertEqual(volume.cursor(bad,"facebook","BR","perfume"),"")

    def test_bounds_and_scope(self):
        for opt in (["--limit","2"],["--goal","29"],["--goal","101"]):
            with self.assertRaises(SystemExit),contextlib.redirect_stderr(io.StringIO()):
                self.go("--goal","30",*opt)
        for opt in (["--references-only"],["--target-only"],["--official-only","--official-apis","off"]):
            with self.assertRaises(ValueError):
                self.go("--goal","30",*opt)
        with self.assertRaises(ValueError):
            self.go("--catalog-only")

    def test_hundred_unique_verified(self):
        with patch("market.get",side_effect=self.serve):
            self.assertEqual(self.go("--goal","100","--catalog","off"),0)
        s=read(self.out/"status.json")
        self.assertTrue(s["volume"]["met"])
        self.assertEqual([s["counts"][p]["matches"] for p in ("facebook","tiktok")],[50,50])
        self.assertGreaterEqual(s["volume"]["pages"],6)
        self.assertEqual(len({r["post_id"] for r in read(self.out/"matches.json")}),100)
        self.assertTrue(market.selection(self.out,list(range(1,101)))["goal_met"])
        self.assertFalse(market.selection(self.out,list(range(1,100)))["goal_met"])
        self.assertFalse(read(self.out/"ads.json"))
        self.assertEqual(len(read(self.out/"references.json")),100)

    def test_single_platform_and_legacy(self):
        with patch("market.get",side_effect=self.serve):
            self.assertEqual(self.go("--goal","30","--platform","tiktok","--catalog","off"),0)
            self.go("--limit","4",path=self.base/"small")
        s=read(self.out/"status.json")
        self.assertEqual(list(s["counts"]),["tiktok"])
        self.assertEqual(s["volume"]["candidates"],30)
        self.assertLessEqual(len(read(self.base/"small"/"status.json")["checks"]),16)

    def test_rate_limit_preserves_partial(self):
        hits=[]
        def fetch(*args):
            hits.append(args[1])
            if len(hits)==6:
                raise ValueError("HTTP 429")
            return self.serve(*args)
        with patch("market.get",side_effect=fetch):
            self.assertEqual(self.go("--goal","30","--catalog","off"),2)
        self.assertEqual(len(hits),6)
        s=read(self.out/"status.json")
        self.assertFalse(s["volume"]["met"])
        self.assertEqual(s["status"],"below_goal")
        self.assertEqual(len(read(self.out/"matches.json")),3)
        self.assertGreater(len(read(self.out/"unchecked.json")),0)
        self.assertIn("rate_limited",s["diagnostic"]["codes"])

    def test_repeat_page_and_same_post(self):
        def same(*args):
            res=self.serve(*args)
            if args[1].startswith("/ads?"):
                import re
                res=re.sub(r'1[0-9]{11}',"123123123123",res)
            return res
        with patch("market.get",side_effect=same):
            self.assertEqual(self.go("--goal","30","--catalog","off"),2)
        self.assertLessEqual(len(read(self.out/"matches.json")),2)

    def test_offline(self):
        self.assertEqual(self.go("--goal","100","--offline"),2)
        self.assertEqual(read(self.out/"status.json")["volume"]["checks"],0)
        self.assertEqual(read(self.out/"matches.json"),[])

    def test_tamper(self):
        with patch("market.get",side_effect=self.serve):
            self.go("--goal","30","--catalog","off")
        path=self.out/"status.json"
        state=read(path)
        state["progress"]["goal"]=1
        n.write_json(path,state)
        with self.assertRaises(ValueError):
            market.selection(self.out,[1])

    def test_transient_does_not_retry_id(self):
        r=lookup.Requests()
        r.budget=volume.budget(30)
        def fail():
            raise net.TemporaryDetailError("HTTP 503")
        for i in range(3):
            r.get("facebook",market.REPO,"detail",fail)
        self.assertEqual(r.count,2)
        self.assertIn(market.REPO,r.stopped)

    def test_denial_stops_at_first_failure(self):
        for error in ("HTTP 401","HTTP 403","HTTP 429","HTTP 503"):
            r=lookup.Requests()
            r.budget=volume.budget(30)
            def fail():
                raise ValueError(error)
            r.get("facebook",market.REPO,"detail",fail)
            self.assertIn(market.REPO,r.stopped)


class Health(unittest.TestCase):
    def test_badge(self):
        raw=old.detail().replace('<p>Facebook</p>','<p>Facebook</p><p>Ad Library</p>')
        self.assertIsNotNone(market.repo_detail(raw,old.ITEM,'facebook','BR','perfume'))
        for other in (raw.replace("Facebook","TikTok"),raw.replace("Ad Library","Sponsored"),
                      raw.replace("<p>Facebook","<p>wrong</p><p>Facebook")):
            with self.assertRaises(ValueError):
                market.repo_detail(other,old.ITEM,"facebook","BR","perfume")

    def test_legacy_country_card(self):
        import test_v360 as fixtures
        text=fixtures.ARCHIVE.replace("</li>",'<span>Ad Impressions</span><span class="name">GB</span></li>')
        items=list(lookup.pipi_records(text,fixtures.PP,["pump"]))
        self.assertEqual(items[0]["card_regions"],["US","GB"])
        self.assertTrue(items[0]["reference_only"])
        altered=text.replace('class="name">GB','class="name" hidden>GB')
        self.assertNotIn("GB",next(lookup.pipi_records(altered,fixtures.PP,["pump"])).get("card_regions",[]))

    def test_csv_safe(self):
        import csv
        row=market.repo_detail(old.detail(),old.ITEM,"facebook","BR","perfume")
        row.update(publisher="=1+1",body="+SUM(A1)",archive_id="12450000000888888888")
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"check.csv"
            volume.spreadsheet(path,[row],[14],"reviewed")
            with path.open(encoding="utf-8-sig") as f:
                out=next(csv.DictReader(f))
                self.assertEqual(out["id"],"'"+row["archive_id"])
                self.assertEqual(out["publisher"],"'=1+1")
                self.assertEqual(out["number"],"14")
                self.assertEqual(out["copy_excerpt"],"'+SUM(A1)")

    def test_volume_report_binding(self):
        case=Volume()
        case.setUp()
        self.addCleanup(case.doCleanups)
        with patch("market.get",side_effect=case.serve):
            case.go("--goal","30","--catalog","off")
        out=case.out
        self.assertFalse((out/"partial.json").exists())
        self.assertTrue((out/"candidates.csv").exists())
        state=read(out/"status.json")
        state["volume"]["met"]=False
        n.write_json(out/"status.json",state)
        with self.assertRaises(ValueError):
            market.selection(out,[])

    def test_checkpoint_survives_interruption(self):
        case=Volume()
        case.setUp()
        self.addCleanup(case.doCleanups)
        class Interrupted(Exception):
            pass
        calls=[]
        def fetch(*args):
            calls.append(1)
            if len(calls)==5:
                raise Interrupted()
            return case.serve(*args)
        with patch("market.get",side_effect=fetch),self.assertRaises(Interrupted):
            case.go("--goal","30","--catalog","off")
        data=read(case.out/"partial.json")
        self.assertEqual(data["candidates"],2)
        self.assertFalse(data["reviewed"])
        self.assertFalse((case.out/"peers.json").exists())


class CrossSource(unittest.TestCase):
    def setUp(self):
        self.case=Volume()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.q=self.case.out

    def test_real_bundle_card_review(self):
        def raw(req,a,host,url,kind="landing"):
            if "?page=" in url:
                return ""
            p="facebook" if "facebook" in url else "tiktok"
            return catalog(cc="BRA",title="Perfume for summer",platform=p)
        with patch("public_cards.download",side_effect=raw):
            self.assertEqual(self.case.go("--goal","30","--catalog","games","--catalog-only"),2)
        state=read(self.q/"status.json")
        self.assertEqual(state["volume"]["public_cards"],2)
        self.assertEqual(state["volume"]["single_details"],0)
        self.assertEqual(market.confirm(argparse.Namespace(out=self.q,keep=[1,2],history=self.case.base/"history")),2)
        self.assertEqual(len(handoff.reviewed(self.q)["peers"]),2)
        self.assertTrue((self.q/"peers.csv").is_file())
        self.assertEqual(len(list((self.case.base/"history"/history_index.STORE).glob("*.json"))),2)

    def test_card_fetch_denied_does_not_block_independent_source(self):
        with patch("public_cards.download",side_effect=ValueError("HTTP 403")) as mock,patch("market.get",side_effect=self.case.serve):
            self.assertEqual(self.case.go("--goal","30"),0)
        self.assertEqual(mock.call_count,1)
        self.assertEqual(read(self.q/"status.json")["volume"]["single_details"],30)

    def test_followup_never_counts_previous_records(self):
        with patch("market.get",side_effect=self.case.serve):
            self.case.go("--goal","30","--catalog","off")
            market.confirm(argparse.Namespace(out=self.q,keep=list(range(1,31))))
            path=self.case.base/"next"
            self.case.go("--goal","30","--catalog","off","--follow-up",str(self.q),path=path)
            prior={r["archive_id"] for r in read(self.q/"matches.json")}
            later={r["archive_id"] for r in read(path/"matches.json")}
            self.assertEqual(len(later),30)
            self.assertFalse(prior & later)

    def test_multiple_markets_in_archive_are_not_targeting(self):
        self.assertEqual(c.alpha3("US"),"USA")
        self.assertEqual(c.alpha3("BR"),"BRA")
        self.assertIsNone(c.alpha3("ZZ"))
        self.assertFalse(c.valid(dict(provider="unknown")))

    def test_single_source_overflow(self):
        orig=self.case.serve
        def source(host,path,proxy):
            if "facebook-ads" in path:
                return old.results().split("<a href")[0]+"No ads match these filters yet."
            return orig(host,path,proxy)
        with patch("market.get",side_effect=source),patch("market.media",return_value=[market.repo_detail(old.detail(),old.ITEM,"facebook","BR","perfume")]):
            self.assertEqual(self.case.go("--goal","30","--catalog","off"),0)
        self.assertEqual(len(read(self.q/"matches.json")),30)
        self.assertEqual(read(self.q/"status.json")["counts"]["facebook"]["matches"],1)
