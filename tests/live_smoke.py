"""Opt-in integration check. Only the listed public HTML is fetched, never a paid endpoint."""
from pathlib import Path
import argparse
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import sources
import research

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--execute",action="store_true")
    p.add_argument("--proxy",action="store_true")
    args=p.parse_args()
    cards=research.read(Path(__file__).resolve().parents[1]/"examples/public-copy.json")[:3]
    matched=0
    for card in cards:
        print(card["source_url"].split("?")[0])
        if not args.execute:
            continue
        try:
            item=sources.public_card(card["source_url"],args.proxy)
            if (item["id"]==card["id"] and card["body"] in item["body"]
                    and item["publisher"]==card["publisher"] and item.get("link_url")):
                matched+=1
                print("Matched ID, publisher, excerpt and a visible landing link.")
            else:
                print("Changed or incomplete detail. Review manually.")
        except Exception as exc:
            print("Unavailable",type(exc).__name__)
            if str(exc) in ("HTTP 403","HTTP 429","HTTP 401"):
                break
        time.sleep(1)
    if args.execute:
        print(matched,"of",len(cards),"matched")
        return 0 if matched==len(cards) else 2
    print("Preview only. Add --execute to check these public pages.")
    return 0

if __name__=="__main__":
    sys.exit(main())

