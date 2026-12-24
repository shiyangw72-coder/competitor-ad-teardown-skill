"""Offline tests for public discovery, country evidence and bulk checks."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import test_market as fb
import test_v350 as tt
import discover
import handoff
import history_index
import lookup
import market
import public_directories as directories
import sources

CFG=dict(core=["perfume"],require=[],exclude=[],brands=[])
URL=discover.top_url("7855245810033541211")
LABEL="Example seller"
TEXT="New perfume for the season"


def tap():
    return ('<link rel="canonical" href="'+directories.TOP+'"><article class="tv-ad">'
            '<strong>'+LABEL+'</strong><span>Library ID 7855245810033541211</span>'
            '<span>Video</span><strong>'+TEXT+'</strong><span>TikTok</span><p>United Kingdom</p>'
            '<a href="'+URL+'">See ad</a></article>')


def listing():
    return ('<link rel="canonical" href="'+directories.directory_url("facebook")+'">'
            '<article class="hw-card"><span>Meta</span><span class="hw-name">A company</span>'
            '<div class="hw-copy"><p>Our perfume for sale</p></div>'
            '<span class="hw-fact"><span class="hw-flag"></span>GB</span></article>')


class Discovery(unittest.TestCase):
    def test_tap_key_and_caption(self):
        self.assertEqual(directories.discover(tap(),CFG),[(URL,LABEL,TEXT)])

    def test_mismatched_link_or_domain(self):
        for bad in (URL.replace("7855","9755"),URL+"?countryCode=GB","https://third-party.example/"):
            self.assertFalse(directories.discover(tap().replace(URL,bad),CFG))

    def test_hidden_is_not_public(self):
        self.assertFalse(directories.discover(tap().replace("<strong>New","<strong hidden>New"),CFG))

    def test_multiple_canonicals(self):
        with self.assertRaises(ValueError):
            directories.discover(tap()+tap(),CFG)

    def test_duplicate_id(self):
        self.assertFalse(directories.discover(tap()+tap()[tap().index("<article"):],CFG))

    def test_unsupported_path(self):
        with self.assertRaises(ValueError):
            directories.directory_url("other")

    def test_no_region_inference(self):
        row=directories.leads(listing(),"facebook","GB",CFG)[0]
        self.assertEqual(row["platform"],"meta")
        self.assertFalse(row["detail_checked"])
        self.assertTrue(row["reference_only"])
        self.assertFalse(directories.leads(listing(),"facebook","US",CFG))

    def test_exclude_or_hidden(self):
        self.assertFalse(directories.leads(listing(),"facebook","GB",dict(CFG,exclude=["sale"])))
        self.assertFalse(directories.leads(listing().replace("<p>","<p hidden>"),"facebook","GB",CFG))

    def verified(self,code="GB",name=LABEL,caption=TEXT):
        a=argparse.Namespace(country="GB",proxy=False,goal=40,catalog="auto",catalog_only=False,other_leads=[])
        req=lookup.Requests(True)
        rows=[]
        example=dict(tt.top(caption,name,code),source_url=URL,id=sources.tiktok_id(URL))
        with patch("public_cards.download",side_effect=[tap(),"<html></html>"]),patch(
                "sources.public_card",return_value=example),patch("lookup.time.sleep"):
            directories.collect(req,a,CFG,["tiktok"],dict(tiktok=[]),rows.append,rows)
        return rows

    def test_requires_original(self):
        self.assertFalse(self.verified(code="DE"))
        self.assertFalse(self.verified(name="Other store"))
        self.assertFalse(self.verified(caption=TEXT+" edited"))
        result=self.verified()[0]
        self.assertTrue(handoff.official(result))
        self.assertEqual(result["discovered_via"],"socialtap.dev")

    def test_disabled_directory(self):
        with patch("public_cards.download",side_effect=AssertionError):
            for flag in (True,False):
                a=argparse.Namespace(catalog_only=flag,catalog="off" if not flag else "auto")
                directories.collect(None,a,CFG,[],{},None,[])


class Regions(unittest.TestCase):
    def grouped(self,codes,requested="GB",counter=2,mutate=lambda x:x):
        raw=tt.page(codes).replace(b"United States",f"View all ({counter})".encode())
        url=discover.top_url(tt.TID)
        with patch("inspect_assets.fetch",return_value=(mutate(raw),url)):
            item=sources.public_card(url,verify_copy=True,requested=requested)
        return dict(item,provider="tiktok_top_ads",detail_checked=True,country_basis="region")

    def test_scoped_region(self):
        item=self.grouped(["DE","GB"])
        self.assertEqual(item["country"],"GB")
        self.assertTrue(handoff.official(item))
        self.assertTrue(sources.valid_regions(history_index.project(item)))

    def test_no_implicit_match(self):
        for codes in (["CA","US"],["GB","GB"],["GB","??"],["GB",None],["GB","FR","DE"]):
            self.assertEqual(self.grouped(codes)["country"],"??")
        self.assertEqual(self.grouped(["GB","US"],None)["country"],"??")

    def test_hidden_count_or_mismatched_count(self):
        self.assertEqual(self.grouped(["GB","US"],counter=4)["country"],"??")
        self.assertEqual(self.grouped(["GB","US"],mutate=lambda b:b.replace(
            b'<p>View all',b'<p hidden>View all'))["country"],"??")

    def test_country_must_be_in_its_own_field(self):
        row=self.grouped(["GB","US"],mutate=lambda b:b.replace(b"Region",b"Objective"))
        self.assertEqual(row["country"],"??")

    def test_mismatched_original(self):
        with self.assertRaises(ValueError):
            self.grouped(["GB","DE"],mutate=lambda b:b.replace(b'"brandName": "Example"',b'"brandName": "Other"'))

    def test_stale_evidence(self):
        item=self.grouped(["DE","GB"])
        for change in [dict(country="JP"),dict(region_codes=["US","MX"]),dict(region_codes=[]),
                       dict(region_label="View all (3)"),dict(evidence_basis="other")]:
            with self.assertRaises(ValueError):
                handoff.official(dict(item,**change))

    def test_volume_links(self):
        links=[discover.top_url(str(7400000000000000000+i)) for i in range(100)]
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"links"
            path.write_text("\n".join(links),encoding="utf8")
            self.assertEqual(lookup.links(path,["tiktok"],False,100)["tiktok"],links)
            with self.assertRaises(ValueError):
                lookup.links(path,["tiktok"],False,30)
            with self.assertRaises(ValueError):
                lookup.links(path,["tiktok"],False)
            path.write_text("\n".join(links+links[:1]),encoding="utf8")
            with self.assertRaises(ValueError):
                lookup.links(path,["tiktok"],False,100)

    def test_continue_after_quick_limit(self):
        args=argparse.Namespace(goal=35,country="US",proxy=False)
        req=lookup.Requests(True)
        urls=[discover.top_url(str(7400000000000000000+i)) for i in range(6)]
        with patch("lookup.time.sleep"),patch("sources.public_card",side_effect=[
              dict(tt.top(TEXT+str(i)),source_url=url,id=sources.tiktok_id(url)) for i,url in enumerate(urls)]):
            self.assertEqual(len(lookup.top_ads(req,args,["perfume"],urls)[0]),6)


class CountryArchive(unittest.TestCase):
    def test_region_is_explicit(self):
        self.assertEqual(market.target_market("Northern Ireland, United Kingdom"),"GB")
        self.assertEqual(market.target_market("France, United Kingdom"),"??")
        self.assertEqual(market.target_market("Northern Ireland"),"??")
        self.assertEqual(market.target_market(None),"??")

    def test_uk_detail(self):
        value=fb.targeting().replace("Brazil","Northern Ireland, United Kingdom")
        self.assertTrue(market.media_detail(value,fb.PATH,"Sample Store",["perfume"],"GB"))
        self.assertFalse(market.media_detail(value,fb.PATH,"Sample Store",["perfume"],"IE"))

    def test_headline_bound_to_original(self):
        raw=fb.targeting().replace("<p>Sample Store</p>","<p>Blue scarf</p><p>Shop</p><p>Sample Store</p>",1)
        args=(fb.PATH,"Sample Store",["scarf"],"BR","Blue scarf")
        self.assertEqual(market.media_detail(raw,*args)["matched_field"],"headline")
        self.assertFalse(market.media_detail(raw.replace("Blue scarf","Red scarf"),*args))
        self.assertFalse(market.media_detail(raw.replace("<p>Blue","<p hidden>Blue"),*args))

    def test_brand_lookup_is_not_item_evidence(self):
        args=argparse.Namespace(category=None,country="BR",goal=40,proxy=False)
        req=lookup.Requests(True)
        with patch("market.get",return_value="Meta Ad Library"),patch("lookup.time.sleep"),patch(
                "market.media_index",return_value=["/advertisers/other-brand"]) as fn:
            self.assertFalse(market.media(req,args,CFG["core"],cfg=dict(CFG,brands=["Other Brand"])))
        self.assertEqual(fn.call_args.args[1][0],"Other Brand")

    def collect(self,count=3):
        args=argparse.Namespace(category=None,country="BR",goal=40,proxy=False)
        req=lookup.Requests(True)
        req.budget=98
        options=[dict(pageName="Sample Store",platforms=["facebook"],countries=["Brazil"],
                      adArchiveId=str(1234567890+i),body="Different perfume") for i in range(4)]
        def get(host,path,proxy):
            if not path.startswith("/ad/"):
                return fb.data("ads",options,',"gateAfter":3')
            key=path.rsplit("-",1)[1]
            return fb.targeting().replace("1234567890",key).replace("Scented",key+" scented")
        with patch("market.get",side_effect=get),patch("lookup.time.sleep"),patch("market.media_index",return_value=[]):
            return market.media(req,args,["perfume"],cfg=CFG,remaining=count)

    def test_multiple_without_gated_records(self):
        self.assertEqual([r["archive_id"] for r in self.collect(5)],["1234567890","1234567891","1234567892"])

    def test_respect_remaining(self):
        self.assertEqual(len(self.collect(2)),2)

    def test_cross_source_ids(self):
        rows=[dict(platform="facebook",archive_id="12345678"),dict(platform="tiktok",id="55555555"),
              dict(platform="facebook",archive_id=fb.KEY,post_id="87654321")]
        self.assertEqual(market.meta_ids(rows),{"12345678","87654321"})


class BulkLinks(unittest.TestCase):
    def setUp(self):
        self.item=dict(tt.top(TEXT),platform="tiktok",provider="tiktok_top_ads",matched_in="body")

    def test_aggregate_dedup_and_filter(self):
        import volume
        items=[self.item,dict(self.item,source_url=URL),dict(self.item,body="Other perfume"),
               dict(self.item,body="Skip this",source_url=URL)]
        actual=volume.distinct_links(items,dict(CFG,exclude=["skip"]),30,["tiktok"])
        self.assertEqual(actual,[self.item])

    def test_fairness_when_full(self):
        import volume
        rows=[dict(self.item,body="Caption "+str(i),source_url="https://example.org/"+str(i)) for i in range(31)]
        fbrow=dict(self.item,platform="facebook",archive_id="782959222333")
        result=volume.distinct_links(rows+[fbrow],CFG,30,["facebook","tiktok"])
        self.assertEqual(len(result),30)
        self.assertIn(fbrow,result)

    def test_only_links_end_to_end(self):
        parser=argparse.ArgumentParser()
        lookup.commands(parser.add_subparsers())
        with TemporaryDirectory() as tmp:
            path=Path(tmp)
            urls=[discover.top_url(str(7400000000000000000+i)) for i in range(7)]
            (path/"urls").write_text("\n".join(urls),encoding="utf8")
            a=parser.parse_args(["lookup","--term","perfume","--country","US","--platform","tiktok",
                 "--goal","30","--links-only","--links",str(path/"urls"),"--out",str(path/"run")])
            items=[dict(tt.top(TEXT+str(i//2)),source_url=url,id=sources.tiktok_id(url)) for i,url in enumerate(urls)]
            with patch("lookup.time.sleep"),patch("sources.public_card",side_effect=items),patch(
                    "inspect_assets.fetch",side_effect=AssertionError):
                self.assertEqual(lookup.run(a),2)
            self.assertEqual(len(market.selection(a.out,[1,2,3,4])["peers"]),4)
            with self.assertRaises(ValueError):
                market.selection(a.out,[5])
