"""Public market proofs, offline fixtures only. Real checks are in live_lookup.py."""
import argparse
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import lookup
import market as m
import resources
import teardown

KEY="58790a37-0000-4444-abcd-000000000001"
URL="https://www.adsrepository.com/ads/"+KEY
ITEM=dict(id=KEY,platform="facebook-ads",external_ad_id="1200120012",
          description="Scented perfume for your next vacation.",advertiser_name="Sample Store",
          seen_countries={"BR":1})
PATH="/ad/sample-store-1234567890"


def data(field,items,extra=""):
    text='{"'+field+'":'+json.dumps(items)+extra+'}'
    return '<script>self.__next_f.push('+json.dumps([1,text])+')</script>'


def results(item=ITEM):
    return ('<input id="ad-search" name="q" value="perfume"><select id="country-filter">'
            '<option selected="" value="BR">Brazil</option></select><a href="/ads/'+KEY+'">Card</a>'+
            data('initialAds',[item]))


def detail(cc="Brazil",platform="Facebook",body=ITEM['description']):
    fields=[ITEM["advertiser_name"],platform,"First seen","15 Dec 2026",body,"Engagement over time",
            "Ad details","Advertiser",ITEM["advertiser_name"],"First seen from","BR","First seen","15 Dec 2026",
            "Seen in",cc,"1","Free Chrome extension"]
    return '<link rel="canonical" href="'+URL+'">'+''.join("<p>"+x+"</p>" for x in fields)


def targeting():
    return ('<link rel="canonical" href="https://mediaadslibrary.com'+PATH+'">'+
            ''.join('<p>'+s+'</p>' for s in (
                "Sample Store","Facebook and Instagram ad","Sample Store","First seen","Dec 15, 2026",
                "Countries","1 targeted","Ad copy",ITEM["description"],"Placements and targeting","Facebook",
                "🇧🇷","Brazil","Save this ad free"))+
            '<a href="https://www.facebook.com/ads/library/?id=1234567890">View on Meta</a>')


class Proof(unittest.TestCase):
    def test_country_and_term(self):
        self.assertEqual(m.repo_search(results(),"facebook","BR","perfume"),[ITEM])
        for cc,t in [("US","perfume"),("BR","coffee")]:
            with self.assertRaises(ValueError):
                m.repo_search(results(),"facebook",cc,t)

    def test_cross_platform(self):
        self.assertFalse(m.repo_search(results(),"tiktok","BR","perfume"))

    def test_wrong_territory(self):
        for countries in [{"US":1},{"BR":False},{"BR":0},{"BR":None},{}]:
            self.assertFalse(m.repo_search(results(dict(ITEM,seen_countries=countries)),"facebook","BR","perfume"))

    def test_no_text_hit(self):
        changed=dict(ITEM,description="A perfumery in São Paulo")
        self.assertFalse(m.repo_search(results(changed),"facebook","BR","perfume"))

    def test_no_hidden_result(self):
        self.assertFalse(m.repo_search(results().replace('href="/ads/','href="/store/'),"facebook","BR","perfume"))

    def test_different_currency(self):
        self.assertTrue(m.conflict("Example","R$34,90 now","US"))
        self.assertTrue(m.conflict("Example Philippines","Order now","US"))
        self.assertFalse(m.conflict("Example","R$34,90 now","BR"))

    def test_storefront_conflict(self):
        self.assertTrue(m.foreign_store("example.com.ar","US"))
        self.assertFalse(m.foreign_store("example.co.uk","GB"))
        self.assertFalse(m.foreign_store("example.org","MX"))
        raw=detail().replace("<p>Seen in","<p>Domain</p><p>other.com.ar</p><p>Seen in")
        self.assertFalse(m.repo_detail(raw,ITEM,"facebook","BR","perfume"))

    def test_strict_id(self):
        with self.assertRaises(ValueError):
            m.repo_detail(detail().replace(KEY,KEY[:-1]+"2"),ITEM,"facebook","BR","perfume")

    def test_seen_requires_detail(self):
        row=m.repo_detail(detail(),ITEM,"facebook","BR","perfume")
        self.assertTrue(row["detail_checked"] and row["reference_only"])
        self.assertEqual(row["country_basis"],"seen")
        self.assertNotIn("id",row)
        for raw in (detail("Chile"),detail(body="Changed perfume"),detail().replace("<p>Brazil</p>","<p hidden>Brazil</p>")):
            self.assertFalse(m.repo_detail(raw,ITEM,"facebook","BR","perfume"))

    def test_platform_label(self):
        with self.assertRaises(ValueError):
            m.repo_detail(detail(platform="TikTok"),ITEM,"facebook","BR","perfume")

    def test_wrong_extra_ad(self):
        raw=detail("Germany")+"<p>More ads from</p><p>Seen in</p><p>Brazil</p><p>1</p>"
        self.assertFalse(m.repo_detail(raw,ITEM,"facebook","BR","perfume"))

    def test_late_keyword(self):
        s="A small clue. "+("other words "*24)+"A new perfume with a twist"
        a=m.excerpt(s,"perfume","body")
        self.assertIn("perfume",a)
        self.assertIn(a,s)

    def test_gated_cards(self):
        item=dict(pageName="Sample Store",body="Sample perfume",platforms=["facebook"],
                  countries=["Brazil"],adArchiveId="1234567890")
        raw=data("ads",[item,dict(item,adArchiveId="55555555")],',"gateAfter":1')
        self.assertEqual(m.media_ads(raw,["perfume"],"BR"),[(PATH,"Sample Store")])
        self.assertFalse(m.media_ads(raw,["perfume"],"US"))
        self.assertFalse(m.media_ads(raw.replace("gateAfter","changed"),["perfume"],"BR"))

    def test_targeting_and_backlink(self):
        def parse(raw):
            return m.media_detail(raw,PATH,"Sample Store",["perfume"],"BR")
        self.assertEqual(parse(targeting())["country_basis"],"target")
        self.assertFalse(parse(targeting().replace('Brazil','Germany')))
        self.assertFalse(parse(targeting().replace('>Facebook<','>Instagram<')))
        with self.assertRaises(ValueError):
            parse(targeting().replace("id=1234567890","id=0123456789"))

    def test_allowlist(self):
        for host,path in [(m.MEDIA,"/login"),(m.REPO,"/ads/../../x"),("127.0.0.1","/ads?x=1"),(m.MEDIA,"/ads")]:
            with self.assertRaises(ValueError):
                m.get(host,path,False)
        with self.assertRaises(ValueError):
            m.net.fetch("https://example.org/sitemap.xml","advertiser_index",origin="example.org")

    def test_release_version_consistency(self):
        self.assertEqual(teardown.VERSION,m.egress.BUILD)
        for name in ("SKILL.md","skill.yaml"):
            self.assertIn('version: "'+teardown.VERSION+'"',(ROOT/name).read_text(encoding="utf8"))
        for name in ("README.md","README.en.md","MOBILE.txt","START.md"):
            start=(ROOT/name).read_text(encoding="utf8")[:300]
            self.assertIn("v"+teardown.VERSION,start)
            self.assertNotIn("netcheck",start)
        self.assertIn("scripts/egress.py",resources.FILES)

    def test_prior_release_dates(self):
        for v in ("3.7.0","v3.7.0",teardown.VERSION):
            self.assertEqual(teardown.date_policy(dict(version=v)),m.n.DATE_POLICY)

    def test_inventory(self):
        self.assertIn("scripts/market.py",resources.FILES)
        self.assertEqual(m.country_name("GB"),"United Kingdom")
        self.assertEqual(teardown.date_policy(dict(version="3.6.0")),m.n.DATE_POLICY)


class Flow(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.out=Path(self.temp.name)/"query"
        self.p=argparse.ArgumentParser()
        lookup.commands(self.p.add_subparsers())
        self.patch=patch("lookup.time.sleep",return_value=None)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.active="facebook"

    def fetch(self,url,*args,**kw):
        if "/ads?" in url:
            self.active="tiktok" if "tiktok-ads" in url else "facebook"
            content=results(dict(ITEM,platform=self.active+"-ads"))
        elif url==URL:
            content=detail(platform=m.LABEL[self.active])
        else:
            raise AssertionError("unexpected network destination")
        return content.encode(),url

    def go(self,*flags):
        a=self.p.parse_args(["lookup","--country","BR","--term","perfume","--out",str(self.out),*flags])
        with redirect_stdout(StringIO()):
            return lookup.run(a)

    def read(self,name):
        return json.loads((self.out/(name+".json")).read_text(encoding="utf8"))

    def review(self,*ids):
        with redirect_stdout(StringIO()):
            return m.confirm(argparse.Namespace(out=self.out,keep=ids))

    def test_two_platforms(self):
        with patch("inspect_assets.fetch",side_effect=self.fetch) as f:
            self.assertEqual(self.go(),0)
            self.assertEqual(f.call_count,4)
        self.assertEqual(self.read("ads"),[])
        self.assertEqual(self.read("status")["official_gaps"],["facebook","tiktok"])
        self.assertEqual(self.review(1,2),0)
        self.assertEqual(self.read("peers")["status"],"reviewed")

    def test_detail_counts_are_not_search_totals(self):
        with patch("inspect_assets.fetch",side_effect=self.fetch),patch("market.repo_search",return_value=[ITEM]*9):
            self.assertEqual(self.go("--platform","facebook"),0)
        info=self.read("diagnostic")
        self.assertEqual(info["http"],"reachable")
        self.assertEqual(info["checks"][0]["hits"],9)
        self.assertEqual(info["counts"]["facebook"]["matches"],1)
        self.assertEqual(info["counts"]["facebook"]["official"],0)
        self.assertEqual(info["counts"]["facebook"]["seen"],1)
        self.assertNotIn("perfume",json.dumps(info))
        self.assertIn("初筛条数",(self.out/"NEXT.md").read_text(encoding="utf8"))

    def test_failed_route_cannot_claim_empty_search(self):
        with patch.dict("os.environ",{"HTTPS_PROXY":"http://user:secret@proxy.example/private"},clear=True), \
             patch("inspect_assets.fetch",side_effect=AssertionError("must not connect")):
            self.assertEqual(self.go(),2)
        info=self.read("diagnostic")
        self.assertEqual(info["status"],"unavailable")
        self.assertEqual(info["http"],"unconfirmed")
        self.assertIn("source_stopped",info["codes"])
        self.assertFalse(any(e["platform"]=="tiktok" for e in info["checks"]))
        self.assertNotIn("secret",json.dumps(info))
        self.assertNotIn("初筛条数",(self.out/"NEXT.md").read_text(encoding="utf8"))

    def test_review_keeps_gap(self):
        with patch("inspect_assets.fetch",side_effect=self.fetch):
            self.go()
        self.assertEqual(self.review(1),2)
        self.assertEqual(self.read("peers")["missing"],["tiktok"])

    def test_review_must_bind(self):
        with patch("inspect_assets.fetch",side_effect=self.fetch):
            self.go()
        for ids in ((0,),(1,1),(3,)):
            with self.assertRaises(ValueError):
                self.review(*ids)
        state=self.read("status")
        state["requested_country"]="US"
        m.n.write_json(self.out/"status.json",state)
        with self.assertRaises(ValueError):
            self.review(1)

    def test_empty_country(self):
        with patch("inspect_assets.fetch",side_effect=lambda url,*a,**kw: ((results().split("<script>")[0]+"No ads match these filters yet.").encode(),url)):
            self.assertEqual(self.go("--platform","tiktok"),2)
        self.assertFalse(self.read("matches"))
        self.assertEqual(self.read("status")["status"],"no_match")

    def test_rate_limit(self):
        with patch("inspect_assets.fetch",side_effect=ValueError("HTTP 429")) as f:
            self.assertEqual(self.go("--platform","tiktok","--term","scent"),2)
            self.assertEqual(f.call_count,1)
        self.assertEqual(self.read("status")["status"],"unavailable")

    def test_offline(self):
        with patch("inspect_assets.fetch",side_effect=AssertionError):
            self.assertEqual(self.go("--offline"),2)
        self.assertEqual(self.read("status")["status"],"offline")

    def test_official_alone(self):
        with patch("inspect_assets.fetch",side_effect=AssertionError):
            self.assertEqual(self.go("--official-only"),2)
        self.assertEqual(self.read("status")["status"],"not_attempted")

    def test_target_only(self):
        with patch("inspect_assets.fetch",side_effect=AssertionError):
            with self.assertRaises(ValueError):
                self.go("--target-only","--platform","tiktok")


class NetworkDiagnostics(unittest.TestCase):
    def route(self,env,explicit=False):
        with patch.dict("os.environ",env,clear=True):
            return m.net.lookup_route(m.REPO,explicit)

    def test_default_network(self):
        self.assertEqual(self.route({}),"direct")
        self.assertEqual(self.route({},True),"missing_proxy")

    def test_use_configured_egress(self):
        self.assertEqual(self.route({"HTTPS_PROXY":"http://corporate.example:8080"}),"https_proxy")
        self.assertEqual(self.route({"https_proxy":"http://proxy.example/"}),"https_proxy")

    def test_skip_rule(self):
        for rule in ("*",m.REPO,m.REPO+":443",".adsrepository.com"):
            self.assertEqual(self.route({"HTTPS_PROXY":"http://proxy.example:8080","no_proxy":rule}),"no_proxy")

    def test_reject_malformed_proxy(self):
        for addr in ("http://x:%0A@proxy.example","http://p.example?key=test","socks4://proxy.example",
                     "http://demo:abc","http://x:0","http://[xyz","http://x#hidden"):
            self.assertEqual(self.route({"HTTPS_PROXY":addr}),"unsupported_proxy")

    def test_public_hosts_only(self):
        with self.assertRaises(ValueError):
            m.net.lookup_route("example.net")

    def test_shared_host_failure(self):
        import socket
        req=lookup.Requests(market_mode=True)
        def fail():
            raise socket.gaierror("private string")
        with patch.dict("os.environ",{},clear=True):
            req.get("facebook",m.REPO,"search",fail)
            req.get("tiktok",m.REPO,"search",lambda:self.fail("do not repeat"))
        self.assertEqual(req.count,1)
        a=m.diagnose(req,"unavailable",["facebook","tiktok"],{})
        self.assertIn("dns",a["codes"])
        self.assertIn("source_stopped",a["codes"])
        self.assertNotIn("private string",json.dumps(a))

    def test_block_without_exposing(self):
        req=lookup.Requests(market_mode=True)
        with patch.dict("os.environ",{"HTTPS_PROXY":"http://x:y@proxy.example/private"},clear=True):
            req.get("facebook",m.REPO,"search",lambda:self.fail("no fallback"))
        a=m.diagnose(req,"unavailable",["facebook"],{})
        self.assertIn("egress_config",a["codes"])
        self.assertNotIn("proxy.example",json.dumps(a))

    def test_distinct_errors(self):
        for reason,key in [("tunnel_407","egress_refused"),("HTTP 429","rate_limited"),
                 ("HTTP 403","denied"),("TimeoutError","timeout"),("SSLCertVerificationError","tls"),
                 ("Search filters not confirmed","detail_unverified")]:
            req=lookup.Requests(market_mode=True)
            req.log=[dict(result="unavailable",reason=reason)]
            self.assertIn(key,m.diagnose(req,"unavailable",[],{})["codes"])

    def test_read_empty(self):
        req=lookup.Requests(market_mode=True)
        req.log=[dict(result="read",hits=0)]
        self.assertEqual(m.diagnose(req,"no_match",["facebook"],{})["codes"],["no_match"])
