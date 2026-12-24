"""Additional v3.3.3 checks. Synthetic data and local files only."""
from datetime import date
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"scripts"))
import evidence
import install
import normalize_ads as n
import sources
import teardown as app
import tiktok as tt
import transcribe

DAY=date(2026,12,22)
KEY="not-a-live-scavio-token-33001"


def ad(key="111", **changes):
    return dict(dict(ad_id=key,title="New offer",brand="Example",ctr=0,likes=0,
                     video={"duration":12.4,"id":"v100"},objective="conversion"),**changes)


def page(i,items,more=False,cost=1):
    return dict(credits_used=cost,credits_remaining=5,
                data=dict(ads=items,pagination=dict(has_more=more,page=i,total_count=3)))


def get_pages(replies,**kw):
    it=iter(replies)
    return tt.collect("search","demo",None,"MX",3,KEY,get=lambda *args:next(it),delay=0,**kw)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


class Pages(unittest.TestCase):
    def test_explicit_filters_overlap(self):
        result=get_pages([page(1,[ad(),ad("222")],True),page(2,[ad("222"),ad("333")])],
                         period=7,order_by="for_you",objective="conversion",limit=2)
        self.assertEqual([r["id"] for r in result["data"]],["111","222","333"])
        self.assertEqual(result["cost"],2)
        self.assertEqual(result["pages"][1]["accepted"],1)
        self.assertEqual(result["filters"]["period"],7)
        self.assertEqual(result["filters"]["order_by"],"for_you")
        self.assertFalse(result["truncated"])

    def test_page_mismatch_after_checkpoint(self):
        checkpoints=[]
        out=get_pages([page(1,[ad()],True), page(3,[ad("222")])],
                      checkpoint=lambda v:checkpoints.append(json.dumps(v)))
        self.assertEqual(out["status"],"partial")
        self.assertEqual(out["stop_reason"],"unexpected_page_number")
        self.assertEqual(json.loads(checkpoints[0])["status"],"partial")
        self.assertEqual(len(out["data"]),1)

    def test_missing_fee_unknown(self):
        res=get_pages([page(1,[ad()],True,None)])
        self.assertIsNone(res["cost"])
        self.assertEqual(res["stop_reason"],"verify_billing")

    def test_unexpected_fee(self):
        res=get_pages([page(1,[ad()],True,2)])
        self.assertEqual((res["cost"],res["stop_reason"]),(2,"verify_billing"))

    def test_reject_nested_error_or_sample(self):
        for fields in [{"error":"not available"},{"sample":True},{"status":"preview"}]:
            row=page(1,[ad()])
            row["data"].update(fields)
            with self.assertRaises(tt.SourceFailure):
                get_pages([row])

    def test_missing_pagination(self):
        with self.assertRaises(tt.SourceFailure):
            get_pages([dict(data=dict(ads=[ad()]))])

    def test_secret_never_persisted(self):
        with self.assertRaises(tt.SourceFailure):
            get_pages([page(1,[ad(title=KEY)])])

    def test_incompatible_flags(self):
        for mode,word,cc,opts in (("top","not-supported","MX",{}),
                ("top",None,"MX",{"period":7}),("detail","111","MX",{}),
                ("search","a","MX",{"period":60})):
            with self.assertRaises(tt.SourceFailure):
                tt.collect(mode,word,None,cc,1,KEY,get=lambda *args:self.fail("unexpected query"),**opts)

    def test_no_wrong_market(self):
        with self.assertRaises(tt.SourceFailure):
            get_pages([page(1,[ad(countries=["CA"])])])

    def test_no_fabricated_time(self):
        item=tt.map_row(ad(countries=["MX"]),"MX","demo")
        item.update(is_active=True,end_date="2026-12-21",observed_at=DAY.isoformat())
        record=n.normalize([item],DAY)[0]
        self.assertIsNone(record["is_active"])
        self.assertEqual(record["scavio_grace_days"],0)


class Pipeline(unittest.TestCase):
    def setUp(self):
        context=tempfile.TemporaryDirectory()
        self.addCleanup(context.cleanup)
        self.tmp=Path(context.name)
        self.raw=self.tmp/"ads.json"
        n.write_json(self.raw,[tt.map_row(ad(),"MX","demo")])

    def run_analysis(self,name="run",notes=None):
        out=self.tmp/name
        self.assertEqual(app.analyze([self.raw],out,DAY,notes=notes),0)
        return out

    def test_multi_market_stays_separate(self):
        rows=[tt.map_row(ad(),cc,"demo") for cc in ("US","MX")]
        rows.append(tt.map_row(ad(countries=["MX","US"],comments=4),None,None,"detail"))
        n.write_json(self.raw,rows)
        out=self.run_analysis()
        snap=read(out/"snapshot.json")
        cards=read(out/"copy-bank.json")
        self.assertEqual({r["country"] for r in cards},{"US","MX"})
        self.assertEqual(len(snap["supplemental_details"]),1)
        self.assertTrue(all(r["market_scope"]=="ad" and r["comments"]==4 for r in cards))

    def test_unknown_detail_not_made_country_evidence(self):
        n.write_json(self.raw,[tt.map_row(ad(),"MX","demo"),
                               tt.map_row(ad(comments=7),None,None,"detail")])
        out=self.run_analysis()
        cards=read(out/"copy-bank.json")
        self.assertEqual(len(cards),1)
        self.assertNotIn("comments",cards[0])
        self.assertEqual(read(out/"snapshot.json")["supplemental_details"][0]["matched_markets"],[])

    def test_preserve_zero_metrics_and_csv(self):
        out=self.run_analysis()
        row=read(out/"copy-bank.json")[0]
        self.assertEqual(row["ctr"],0)
        self.assertEqual(row["duration"],12.4)
        self.assertEqual(n.load_ads(out/"observations.csv")[0]["likes"],"0")
        self.assertNotIn("投放最久",(out/"summary.md").read_text(encoding="utf-8"))
        self.assertIn("标题摘录",(out/"copy-bank.html").read_text(encoding="utf-8"))

    def test_notes_identity(self):
        note=read(self.run_analysis()/"evidence-template.json")[0]
        for key in ("id","platform","country","as_of","ref"):
            p=self.tmp/(key+".json")
            n.write_json(p,dict(note,**{key:"wrong"}))
            with self.assertRaises(ValueError):
                self.run_analysis("bad-"+key,[p])

    def test_landing_and_speech(self):
        template=self.run_analysis()/"evidence-template.json"
        note=read(template)[0]
        note["landing_review"].update(visited=True,final_url="https://example.org/page?token=test",
                                      promise="<shop>",action="Apply",field_count=0)
        note["subtitles"]="On-screen only"
        landing=self.tmp/"page.json"
        n.write_json(landing,note)
        speech,segments=self.tmp/"speech.json",self.tmp/"segments.json"
        n.write_json(segments,{"segments":[{"start":0.5,"end":2,"text":"Voice only"}]})
        subprocess.run([sys.executable,"-B",str(ROOT/"scripts/transcribe.py"),"--template",str(template),
                        "--ref",note["ref"],"--out",str(speech),"--segments",str(segments)],check=True)
        out=self.run_analysis("combined",[landing,speech])
        card=read(out/"copy-bank.json")[0]
        self.assertEqual(card["excerpt"],"New offer")
        self.assertIn("Voice only",card["transcript"])
        self.assertEqual(card["subtitles"],"On-screen only")
        self.assertEqual(card["landing_review"]["final_url"],"https://example.org/page")
        html=(out/"copy-bank.html").read_text(encoding="utf-8")
        self.assertIn("&lt;shop&gt;",html)
        self.assertNotIn("<shop>",html)
        self.assertIn("0.5–2s",html)

    def test_no_unvisited_claims(self):
        self.assertEqual(evidence.landing({"landing_review":{"promise":"made up"}}),{"visited":False})
        self.assertFalse(evidence.landing({"landing_review":{"visited":True,"final_url":"file:///local"}})["visited"])

    def test_segment_validation(self):
        for obj in ([],[{"start":2,"end":1,"text":"bad"}],[{"text":"missing time"}]):
            with self.assertRaises(ValueError):
                transcribe.segments(obj)

    def test_no_automatic_model_install(self):
        with patch("transcribe.shutil.which",return_value=None),patch("transcribe.subprocess.run") as run:
            with self.assertRaises(ValueError):
                transcribe.local(self.tmp/"dummy.wav",None)
            run.assert_not_called()

    def test_linkedin_locator_and_plan(self):
        plan=sources.build_plan(["office desk"],["US"])[0]
        self.assertIn("linkedin.com/ad-library",plan["linkedin"])
        self.assertEqual(plan["linkedin_filters"]["country"],"US")
        url="https://www.linkedin.com/ad-library/detail/1600913504"
        self.assertTrue(sources.matches("linkedin",url,"1600913504"))
        self.assertFalse(sources.matches("linkedin",url,"111"))
        self.assertFalse(sources.matches("linkedin",url.replace(".com/",".com.invalid/"),"1600913504"))

    def test_doctor_inventory(self):
        install.install(ROOT,self.tmp)
        dest=self.tmp/install.NAME
        for item in ("scripts/tiktok.py","references/landing-transcript-linkedin.md"):
            (dest/item).unlink()
        with patch.object(app,"ROOT",dest), self.assertRaises(ValueError) as err:
            app.doctor()
        self.assertIn("scripts/tiktok.py",str(err.exception))
        self.assertIn("landing-transcript-linkedin.md",str(err.exception))

    def test_filter_only_scope(self):
        a,b=[{"queries":[{"filters":{"mode":"top","industry":v}}],"observations":[],
              "as_of":DAY.isoformat(),"demo":False} for v in ("label_100","label_200")]
        self.assertEqual(app.compare(a,b)["scope_status"],"changed")
        self.assertEqual(app.compare(a,a)["scope_status"],"same")


class ReorderedRepeatPage(unittest.TestCase):
    def test_reordered_page_is_repeated(self):
        import scavio
        def page(ids, cursor):
            return {"credits_used": 1, "credits_remaining": 9,
                    "data": {"ads": [{"ad_archive_id": i, "page_id": "1"} for i in ids],
                             "has_next_page": True, "next_cursor": cursor, "total_results": 2}}
        pages = [page(["101", "102"], "c1"), page(["102", "101"], "c2")]
        result = scavio.collect("search", "cat bed", "US", "active", 5, "test-token-xyz",
                                get=lambda m, b, k: pages.pop(0), delay=0)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["stop_reason"], "repeated_page")
        self.assertEqual(len(result["data"]), 2)


if __name__=="__main__":
    unittest.main()
