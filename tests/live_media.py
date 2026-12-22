"""Opt-in public integration test. Requires FFmpeg. No credentials or paid calls."""
import argparse
from datetime import date
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import inspect_assets as assets
import normalize_ads as n
import research
import sources
import teardown

LANDING="https://www.ciscoscoffee.com.au/product-category/coffee/tasters"
DETAIL="https://ads.tiktok.com/business/creativecenter/topads/7360523332113055752/pc/en"

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--execute",action="store_true")
    p.add_argument("--out",type=Path)
    p.add_argument("--proxy-host",action="append",default=[])
    args=p.parse_args()
    print(DETAIL,LANDING,sep="\n")
    if not args.execute:
        print("Preview only. Add --execute --out NEW_FOLDER for public detail, cover, video, audio extraction and page.")
        return 0
    if not args.out or args.out.exists():
        p.error("A new --out directory is required")
    hosts=args.proxy_host
    if hosts and "ads.tiktok.com" not in hosts:
        p.error("Explicit approval of ads.tiktok.com required in proxy mode")
    card=next(c for c in research.read(ROOT/"examples/public-copy.json") if c["id"]=="7360523332113055752")
    row=sources.public_card(DETAIL,bool(hosts))
    if (row["id"]!=card["id"] or row["publisher"]!=card["publisher"] or card["body"] not in row["body"]
            or row.get("link_url","").split("?")[0].rstrip("/")!=LANDING):
        raise ValueError("Public reference changed")
    # This check is scoped to the pinned historical case, never a fresh market survey.
    row.update(source_checked=True,relevant=True,link_url=LANDING,review={"excerpt":card["body"]})
    out=args.out.resolve()
    out.mkdir(parents=True)
    n.write_json(out/"reference.json",[row])
    teardown.analyze([out/"reference.json"],out/"analysis",date.today(),task="media")
    status=assets.prepare(out/"analysis",out/"review",online=True,limit=1,proxy_hosts=hosts,top_ads=True)
    got=research.read(out/"review/captures.json")["items"]
    for item in got:
        print(item["kind"],item["status"],item.get("error",""),"frames",len(item.get("times",[])))
    if (status or {i["kind"] for i in got}!={"image","video","landing"} or
        not any(i.get("role")=="video_cover" for i in got) or
        not any(i.get("role")=="ad_video" and i.get("audio") and len(i.get("times",[]))>=2 for i in got)):
        print("Incomplete. Inspect the local manifest. No review has been asserted.")
        return 2
    print("Preparation passed. Inspect the local files before recording any observations.")
    return 0

if __name__=="__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print("Cannot verify this public source.",type(exc).__name__,file=sys.stderr)
        sys.exit(2)

