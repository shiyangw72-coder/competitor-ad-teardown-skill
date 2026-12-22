"""No live traffic. User-facing results must distinguish detail, archive and feed."""
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import argparse
import io
import json
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import lookup as l
import teardown
import normalize_ads as n
import resources

AID="123456789123456"
TID="9876543210123456789"
TT=l.d.TK+TID+"/pc/en"
FB=l.d.ARCHIVE+"ad/"+AID
PP=l.PP+"tiktok-ads-examples/PumpWorks-tiktok-ads-"+AID
INDEX='<urlset><url><loc>'+PP+'</loc><image:title>Pump Works tiktok ads</image:title></url></urlset>'
SEARCH='<a aria-label="Pump Co Facebook ad: Our pump" href="/ad-library/ad/'+AID+'">A</a>'
DETAIL=('<p>Run by Pump Co on Facebook.</p><a href="'+l.d.FB+'?id='+AID+'">Source</a>'
        '<p>Meta Ad Library ID</p><p>'+AID+'</p><p>Platforms</p><p>Facebook</p><p>Ad text</p><p>Our pump.</p>')
ARCHIVE=('<link rel="canonical" href="'+PP+'"/><h2>Pump Works ads post on tiktok:</h2>'
    '<ul><li class="item-wrap card"><p class="nickname">Pump Works</p><span>May 10 2023-July 4 2023</span>'
    '<span class="name">US</span><p class="copy">Shop a pump today.</p></li></ul>')
FEED=('<article class="ad"><h3 class="truncate">Pump Inc</h3><span>TikTok</span>'
      '<p class="line-clamp-1 text">Buy a pump</p><dt>Total score</dt><dt>Last seen</dt>'
      '<dd>2024/12/11</dd></article>')
CARD=dict(platform="tiktok",id=TID,source_type="top_ads",source_url=TT,publisher="Example",
          country="US",source_checked=True,observed_at="2025-01-01",body="Pump range",is_active=None)


def fetch(url,kind,proxies=(),origin=None):
    assert l.urlsplit(url).hostname==origin
    if url.endswith("sitemap_examples_1.xml"):
        assert kind=="public_index"
        data=INDEX
    elif url==PP:
        data=ARCHIVE
    elif "/search?" in url:
        data=SEARCH
    elif url==FB:
        data=DETAIL
    elif url.startswith(l.SOCIAL):
        data=FEED
    else:
        raise AssertionError("unplanned request "+url)
    return data.encode(),url


class Public(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.out=self.base/"response"
        self.src=self.base/"urls.txt"
        self.p=argparse.ArgumentParser()
        l.commands(self.p.add_subparsers())
        for obj,key,fn in ((l.net,"fetch",fetch),(l.time,"sleep",lambda t:None)):
            fix=patch.object(obj,key,side_effect=fn)
            self.addCleanup(fix.stop)
            fake=fix.start()
            if key=="fetch":
                self.fetch=fake

    def go(self,*args,links=None):
        opt=[]
        if links is not None:
            self.src.write_text(links,encoding="utf8")
            opt=["--links",str(self.src)]
        parsed=self.p.parse_args(["lookup","--references-only","--term","pump","--country","US","--out",str(self.out),*opt,*args])
        with redirect_stdout(io.StringIO()):
            return l.run(parsed)

    def read(self,key="status"):
        return json.loads((self.out/(key+".json")).read_text(encoding="utf8"))

    def test_keyword_only(self):
        with patch("os.getenv",side_effect=AssertionError("credential lookup")):
            self.assertEqual(self.go(),0)
        self.assertEqual(self.read()["status"],"with_references")
        self.assertEqual(self.read()["official_gaps"],["facebook","tiktok"])
        self.assertFalse(self.read("ads"))
        self.assertEqual({a["provider"] for a in self.read("references")},{"crush","pipiads"})
        for a in self.read("references"):
            self.assertTrue(a["reference_only"])
            self.assertIsNone(a["is_active"])
            self.assertFalse(a["source_checked"])
            self.assertEqual(a["country"],"??")
        self.assertEqual(self.fetch.call_count,4)

    def test_official_hit_skips_archive(self):
        with patch("sources.public_card",return_value=CARD.copy()) as get:
            self.assertEqual(self.go("--platform","tiktok",links=TT+"?rid=a\n"+TT),0)
        self.fetch.assert_not_called()
        get.assert_called_once_with(TT,False,verify_copy=True)
        self.assertEqual(self.read()["status"],"official_details")
        self.assertEqual(self.read("ads")[0]["id"],TID)

    def test_no_browser_and_offline(self):
        self.assertEqual(self.go("--offline","--host-tools"),2)
        self.fetch.assert_not_called()
        self.assertEqual(self.read()["capabilities"]["http"],"not_attempted")
        self.assertEqual(self.read()["host_tools"],{"browser":False,"read":False,"search":False})

    def test_host_declaration_only(self):
        self.assertEqual(self.go("--host-tools","read","search","browser","--official-only"),2)
        self.fetch.assert_not_called()
        self.assertIn("optional_facebook_dialog",self.read()["next_steps"])
        self.assertFalse(self.read()["capabilities"]["browser_used"])
        self.assertFalse(any("pipiads" in s for s in self.read()["queries"]))

    def test_host_fb_url(self):
        self.assertEqual(self.go("--platform","facebook",links=FB+"?token=DONT_REPEAT"),0)
        self.assertEqual(self.fetch.call_count,1)
        self.assertNotIn("DONT_REPEAT","".join(p.read_text(encoding="utf8") for p in self.out.iterdir()))

    def test_skip_nonmatching_official(self):
        with patch("sources.public_card",return_value=dict(CARD,body="Travel permit")):
            self.assertEqual(self.go("--platform","tiktok",links=TT),0)
        self.assertEqual(self.read()["checks"][0]["result"],"no_text_match")
        self.assertEqual(self.read("references")[0]["provider"],"pipiads")

    def test_cross_market(self):
        with patch("sources.public_card",return_value=dict(CARD,country="GB")):
            self.go("--platform","tiktok","--official-only",links=TT)
        self.assertFalse(self.read("ads"))
        self.assertEqual(self.read("references")[0]["country"],"GB")
        self.assertIn("tiktok",self.read()["official_gaps"])
        self.fetch.assert_not_called()

    def test_blocked_host(self):
        with patch("sources.public_card",side_effect=ValueError("HTTP 429")) as get:
            self.assertEqual(self.go(links=TT+"\n"+TT.replace(TID,AID)),0)
        self.assertEqual(get.call_count,1)
        self.assertEqual(self.read()["checks"][0]["reason"],"HTTP 429")
        self.assertEqual(self.read()["counts"]["facebook"]["references"],1)

    def test_changed_archive_uses_feed(self):
        def different(url,*args,**kw):
            if url==PP:
                return b"<p>Login</p>",url
            return fetch(url,*args,**kw)
        self.fetch.side_effect=different
        self.assertEqual(self.go("--platform","tiktok"),2)
        self.assertFalse(self.read("references"))
        self.assertFalse(self.read("ads"))
        item=self.read("samples")[0]
        self.assertEqual(item["source_kind"],"list_only")
        self.assertNotIn("id",item)

    def test_unknown_network(self):
        self.fetch.side_effect=TimeoutError("private information")
        self.assertEqual(self.go(),2)
        self.assertEqual(self.read()["capabilities"]["http"],"unconfirmed")
        self.assertNotIn("private information",json.dumps(self.read()))
        self.assertEqual(self.fetch.call_count,3)

    def test_brand_only(self):
        def brand(url,*args,**kw):
            if "/search?" in url:
                return b'<a href="/ad-library/brand/pump">Pump</a>',url
            if url.endswith("/brand/pump"):
                return SEARCH.encode(),url
            return fetch(url,*args,**kw)
        self.fetch.side_effect=brand
        self.go("--platform","facebook")
        self.assertEqual(self.read()["checks"][1]["step"],"brand")
        self.assertEqual(self.read("references")[0]["id"],AID)

    def test_unsafe_links(self):
        for url in ["https://localhost/",TT.replace("ads.tiktok.com","ads.tiktok.com.evil"),
                    TT.replace(".com/",".com:443/"),PP.replace("PumpWorks","%2Fetc"),
                    PP.replace("PumpWorks",".."),FB+"/extra",PP.replace(".com/",".com@evil/")]:
            with self.subTest(url=url),self.assertRaises(ValueError):
                self.go(links=url)
        self.fetch.assert_not_called()

    def test_scope_rejection(self):
        for opts,url in [(("--platform","tiktok"),FB),(("--official-only",),PP),(("--platform","facebook"),TT)]:
            with self.assertRaises(ValueError):
                self.go(*opts,links=url)
        self.fetch.assert_not_called()

    def test_index_partial(self):
        with self.assertRaises(ValueError):
            l.archive_index(INDEX[:-10],["pump"])
        self.assertFalse(l.archive_index(INDEX.replace("www.pipiads.com","example.org"),["pump"]))
        self.assertFalse(l.archive_index(INDEX,["pumper"]))

    def test_pp_archive_not_ad_id(self):
        row=l.pipi_detail(ARCHIVE,PP,["pump"])
        self.assertEqual(row["archive_market"],"US")
        self.assertNotIn("id",row)
        self.assertIn("2023",row["archive_dates"])

    def test_local_name_verified(self):
        url=PP.replace("PumpWorks","PumpWorksMX")
        raw=ARCHIVE.replace(PP,url).replace("Pump Works</p>","Pump Works MX</p>")
        self.assertEqual(l.pipi_detail(raw,url,["pump"])["publisher"],"Pump Works MX")

    def test_ambiguous_archive(self):
        for raw in [ARCHIVE.replace(PP,PP+"9"),ARCHIVE.replace("Pump Works</p>","Another</p>"),
                    ARCHIVE.replace('class="copy"','class="title"'),ARCHIVE.replace('class="copy"','hidden class="copy"'),
                    ARCHIVE.replace("Shop a pump today.","-")]:
            with self.assertRaises(ValueError):
                l.pipi_detail(raw,PP,["pump"])

    def test_feed_platform(self):
        for raw in [FEED.replace("TikTok","Facebook"),FEED.replace("Last seen","Created"),
                    FEED.replace("2024/12/11","2024/13/11"),"<script>"+FEED+"</script>"]:
            self.assertFalse(l.public_samples(raw,l.SOCIAL+"tiktok","tiktok",["pump"]))

    def test_bad_terms(self):
        for value in ["api_key=abcdef","Bearer abcde","https://example.com","a"*101]:
            with self.assertRaises(ValueError):
                self.go("--term",value)
        self.fetch.assert_not_called()

    def test_leaves_user_directory(self):
        self.out.mkdir()
        with self.assertRaises(ValueError):
            self.go()
        self.fetch.assert_not_called()

    def test_encoded_phrases(self):
        self.go("--term","عرَبي","--term","cestas de mimbre","--term","服务","--offline")
        self.assertEqual(len(self.read()["queries"]),16)
        self.assertIn("服务",self.read()["terms"])

    def test_request_bounds(self):
        req=l.Requests()
        for i in range(32):
            req.get("facebook",l.CRUSH,"example",lambda:None)
        self.assertEqual(len(req.log),l.LIMIT)

    def test_package_and_date_policy(self):
        for name in ["references/public-lookup.md","scripts/lookup.py"]:
            self.assertIn(name,resources.FILES)
        self.assertEqual(teardown.date_policy({"version":"3.5.0"}),n.DATE_POLICY)


if __name__=="__main__":
    unittest.main()
