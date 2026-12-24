"""Offline regressions with fictional details. Real website checks are separate."""
import argparse
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"scripts"))
import discover as d
import sources
import normalize_ads as n
import teardown

AD="123456789123456"
TID="987654321987654321"
DAY=date.today().isoformat()
BODY="Find a pump with a washable filter."


def dialog():
    return dict(platform="facebook",observed_at=DAY,country_seen="US",search_text="pump",
        url=d.route("pump","US",["facebook"])["facebook"],platform_label="Platform: Facebook",
        id=AD,cta="Learn More",text="Ad Details\nClose\nActive\nLibrary ID: "+AD+
        "\nStarted running on Oct 9, 2020\nPlatforms\nPump Example\nSponsored\n\u200bLibrary ID: "+AD+
        "\nOpen Dropdown\n"+BODY+"\nLearn More\nClose")


def top(body=BODY,brand="Example",code=None):
    return dict(platform="tiktok",id=TID,country=code or "US",publisher=brand,body=body,
                source_checked=True,observed_at=DAY,source_type="top_ads",source_url=d.top_url(TID))


def page(codes,caption=BODY,brand="Example",aid=TID):
    data=dict(id=aid,brandName=brand,adTitle=caption,countryCode=codes)
    raw=json.dumps(dict(props=dict(pageProps=dict(data=dict(baseDetail=data)))))
    return ("<h1>About this ad</h1><p>Region</p><p>United States</p><p>Industry</p><p>Fixtures</p>"
            "<p>Brand name</p><p>Example</p><p>Ad caption</p><p>"+BODY+"</p><p>Ad performance</p>"
            '<script id="__NEXT_DATA__" type="application/json">'+raw+'</script>').encode()


class Free(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.out=self.root/"out"
        self.infile=self.root/"cards.json"
        self.p=argparse.ArgumentParser()
        d.commands(self.p.add_subparsers())
        self.stopnet=patch("inspect_assets.fetch",side_effect=AssertionError("unexpected network"))
        self.stopnet.start()
        self.addCleanup(self.stopnet.stop)

    def go(self,*parts,cards=None):
        extra=[]
        if cards is not None:
            self.infile.write_text(json.dumps(cards),encoding="utf8")
            extra=["--browser",str(self.infile)]
        args=self.p.parse_args(["find","--country","US","--term","pump","--out",str(self.out),*parts,*extra])
        with redirect_stdout(io.StringIO()):
            return d.run(args)

    def read(self,key="status"):
        return json.loads((self.out/(key+".json")).read_text(encoding="utf8"))

    def test_first_call_does_not_claim_live_data(self):
        with patch("os.getenv",side_effect=AssertionError("secret lookup")):
            self.assertEqual(self.go(),2)
        self.assertEqual(self.read()["status"],"needs_host")
        self.assertEqual(self.read("ads"),[])
        self.assertEqual(self.read()["missing"],["facebook","tiktok"])

    def test_public_filters(self):
        word="马达 café & x=y"
        routes=d.route(word,"MX",["facebook","tiktok"])
        f=parse_qs(urlsplit(routes["facebook"]).query)
        t=parse_qs(urlsplit(routes["tiktok"]).query)
        self.assertEqual((f["country"],f["q"],f["publisher_platforms[0]"]),(["MX"],[word],["facebook"]))
        self.assertEqual((t["keyword"],t["region"]),([word],["MX"]))

    def test_universal_phrases(self):
        for word,body in [("grúa","Grúa en venta"),("水泵","工厂水泵设备"),("CRM","cloud CRM"),
                          ("خدمات","عرض خدمات"),("hotel","two hotels"),("yoga","yoga studio"),("сауна","Сауна")]:
            self.assertEqual(d.hit(body,[word]),word)
        self.assertFalse(d.hit("pumpkin",["pump"]))
        self.assertFalse(d.hit("carriage",["car"]))

    def test_fb_normalized_and_usable(self):
        self.assertEqual(self.go("--platform","facebook",cards=[dialog()]),0)
        row=self.read("ads")[0]
        self.assertEqual((row["body"],row["cta"],row["start_date"]),(BODY,"Learn More","2020-10-09"))
        self.assertTrue(teardown.locator(n.normalize([row])[0]))
        self.assertNotIn("text",row)
        self.assertNotIn("search_type",row["source_url"])

    def test_scope_fails_closed(self):
        for k,v in [("country_seen","CA"),("platform_label","Platform: Instagram"),("id","0000000"),
                ("url",dialog()["url"].replace("country=US","country=CA")),("url",dialog()["url"]+"&q=foo"),
                ("url",dialog()["url"]+"&publisher_platforms[1]=instagram"),
                ("url",dialog()["url"].replace("facebook.com","facebook.com.example.org")),
                ("url",dialog()["url"].replace("active_status=active","active_status=inactive")),
                ("cta","Buy Now"),("search_text","bike"),("observed_at","2000-01-01")]:
            with self.subTest(k=k,v=v),self.assertRaises(ValueError):
                d.browser_row(dict(dialog(),**{k:v}),["pump"],"US")

    def test_bad_dialog(self):
        raw=dialog()["text"]
        for s in (raw.replace("Active","Inactive"),raw.replace(AD,"5555555",1),raw+raw,
                  raw.replace("Open Dropdown","Title"),raw.replace(BODY,"0:00 / 0:22"),
                  raw.replace(BODY,"https://example.org"),raw.replace("Sponsored","")):
            with self.assertRaises(ValueError):
                d.facebook(dict(dialog(),text=s),["pump"],"US")

    def test_platform_boundaries(self):
        with self.assertRaises(ValueError):
            self.go("--platform","tiktok",cards=[dialog()])
        with self.assertRaises(ValueError):
            self.go("--platform","facebook","--tiktok",TID)
        with self.assertRaises(ValueError):
            self.go("--platform","tiktok","--archive")

    def test_repeated_id(self):
        self.assertEqual(self.go(cards=[dialog(),dialog()]),2)
        self.assertEqual(self.read()["counts"],dict(facebook=1,tiktok=0))
        self.assertEqual(self.read()["checks"][-1]["result"],"duplicate")

    def test_conflict_not_merged(self):
        changed=dict(dialog(),text=dialog()["text"].replace(BODY,"New pump material"))
        self.assertEqual(self.go("--platform","facebook",cards=[dialog(),changed]),2)
        self.assertFalse(self.read("ads"))
        self.assertEqual(self.read()["checks"][-1]["result"],"conflicting_details")

    def test_public_crosscheck(self):
        url=d.top_url(TID)
        with patch("inspect_assets.fetch",return_value=(page(["US"]),url)):
            a=sources.public_card(url,verify_copy=True)
            b=sources.public_card(url)
        self.assertEqual((a["country"],a["body"],a["publisher"]),("US",BODY,"Example"))
        self.assertTrue(a["source_checked"])
        self.assertFalse(b["source_checked"])
        self.assertIsNone(a["is_active"])

    def test_public_wrong_detail(self):
        url=d.top_url(TID)
        for data,final in [(page(["US"],caption="wrong"),url),(page(["US"],brand="wrong"),url),
                (page(["US"],aid="4444444"),url),(page(["US"]),d.top_url(AD)),(b"<p>Log in</p>",url)]:
            with patch("inspect_assets.fetch",return_value=(data,final)),self.assertRaises(ValueError):
                sources.public_card(url,verify_copy=True)

    def test_market_no_inference(self):
        with patch("inspect_assets.fetch",return_value=(page(["CA","US"]),d.top_url(TID))):
            self.assertEqual(self.go("--platform","tiktok","--tiktok",TID),2)
        self.assertEqual(self.read("references")[0]["country"],"??")
        self.assertTrue(self.read("references")[0]["reference_only"])
        self.assertEqual(self.read("ads"),[])

    def test_two_sources_no_tokens(self):
        with patch("sources.public_card",return_value=top()) as get,patch("os.getenv",side_effect=AssertionError):
            self.assertEqual(self.go("--tiktok",TID,d.top_url(TID)+"?token=secret",cards=[dialog()]),0)
        self.assertEqual(self.read()["counts"],dict(facebook=1,tiktok=1))
        get.assert_called_once_with(d.top_url(TID),False,verify_copy=True)
        self.assertNotIn("secret","".join(p.read_text(encoding="utf8") for p in self.out.iterdir()))

    def test_bad_top_urls(self):
        for u in ["https://other.com/"+TID,"http://localhost",d.TK+"123",d.TK+"123456/path",
                  "https://ads.tiktok.com:443/business/creativecenter/topads/"+TID,"-1"]:
            with self.assertRaises(ValueError):
                self.go("--tiktok",u)

    def test_missing_or_offtopic(self):
        with patch("sources.public_card",side_effect=[top(body="Driving lessons"),top(brand="")]),patch("time.sleep"):
            self.assertEqual(self.go("--tiktok",TID,AD),2)
        self.assertEqual([c["result"] for c in self.read()["checks"]],["no_text_match","no_advertiser"])

    def test_limited_network(self):
        with patch("sources.public_card",side_effect=ValueError("HTTP 429")) as get:
            self.assertEqual(self.go("--tiktok",TID,AD,cards=[dialog()]),2)
        self.assertEqual(get.call_count,1)
        self.assertEqual(self.read()["missing"],["tiktok"])
        self.assertEqual(self.read()["checks"][0]["error"],"HTTP 429")
        self.assertEqual(self.read("ads")[0]["id"],AD)

    def test_limits(self):
        for items in [("--tiktok",*[TID]*9),("--term","x"*101),("--term","  "),("--term","x\ny")]:
            with self.assertRaises(ValueError):
                self.go(*items)
        with self.assertRaises(ValueError):
            self.go(cards=[dialog()]*25)

    def test_existing_directory_never_reused(self):
        self.go()
        with self.assertRaises(ValueError):
            self.go(cards=[dialog()])

    def test_archive_only_uses_ad_links(self):
        raw='<a aria-label="Test Facebook ad: Pump" href="/ad-library/ad/'+AD+'">one</a>'
        with patch("discover.archive_get",return_value=raw+raw+raw.replace('href="/','href="https://other.com/')):
            self.assertEqual(d.archive_search("pump",False),[AD])

    def test_archive_cannot_satisfy_official(self):
        raw='<a href="'+d.FB+'?id='+AD+'">Meta</a><p>Run by Example on Facebook.</p>'
        raw+='<p>Meta Ad Library ID</p><p>'+AD+'</p><p>Platforms</p><p>Facebook</p><p>Ad text</p><p>'+BODY+'</p>'
        with patch("discover.archive_get",return_value=raw),patch("time.sleep"),patch("discover.archive_search",return_value=[AD]):
            self.assertEqual(self.go("--platform","facebook","--archive"),2)
        r=self.read("references")[0]
        self.assertEqual((r["country"],r["is_active"],r["source_checked"]),("??",None,False))
        self.assertEqual(self.read("ads"),[])
        for bad in [raw.replace("?id=","?other="),raw.replace("Ad text","Headline"),raw.replace(">Facebook<",">Instagram<")]:
            with patch("discover.archive_get",return_value=bad),self.assertRaises(ValueError):
                d.archive_detail(AD,False)

    def test_tiktok_browser_copy_not_active(self):
        visible="About this ad\nRegion\nUS\nBrand name\nExample\nAd caption\n"+BODY+"\nAd performance"
        card=dict(platform="tiktok",observed_at=DAY,id=TID,url=d.top_url(TID),text=visible)
        self.assertEqual(self.go("--platform","tiktok",cards=[card]),0)
        self.assertIsNone(self.read("ads")[0]["is_active"])
        with self.assertRaises(ValueError):
            d.browser_row(dict(card,id=AD),["pump"],"US")

    def test_private_inputs_not_in_receipt(self):
        bad=dict(dialog(),url="https://private.invalid/?key=SECRET")
        self.assertEqual(self.go(cards=[bad]),2)
        self.assertNotIn("SECRET",json.dumps(self.read()))

    def test_conflicting_visible_market(self):
        with patch("inspect_assets.fetch",return_value=(page(["MX"]),d.top_url(TID))):
            self.assertEqual(self.go("--platform","tiktok","--tiktok",TID),2)
        self.assertEqual(self.read("references")[0]["country"],"??")

    def test_market_names(self):
        for label,cc in [("United States","US"),("United Kingdom","GB"),("Argentina","AR"),
                         ("KR","KR"),("Kuwait","KW"),("US, MX","??"),("View all (2)","??")]:
            self.assertEqual(sources.region_code(label),cc)
        self.assertEqual(self.go("--platform","facebook",cards=[dict(dialog(),country_seen="United States")]),0)

    def test_runtime(self):
        import resources
        self.assertIn("scripts/discover.py",resources.FILES)
        self.assertEqual(teardown.date_policy(dict(version="3.4.3")),n.DATE_POLICY)


if __name__=="__main__":
    unittest.main()
