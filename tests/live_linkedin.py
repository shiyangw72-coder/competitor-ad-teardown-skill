"""Opt-in LinkedIn sample from a public third-party archive. Never attests to official access."""
import argparse
from datetime import date
from html import unescape
from pathlib import Path
import re
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from inspect_assets import fetch
from normalize_ads import write_json
from sources import matches

INDEX="https://demandgap.com/linkedin-ads-examples"
HOST="demandgap.com"

def extract(html,ident):
    link="https://www.linkedin.com/ad-library/detail/"+ident
    if not matches("linkedin",link,ident):
        raise ValueError("Expected an ad ID")
    img="assets/ads/"+ident+".jpg"
    records=set()
    for card in re.findall(r'<article\b[^>]*>(.*?)</article>',html,re.S):
        if not ('href="'+link+'"' in card and 'src="'+img+'"' in card):
            continue
        def field(k):
            values=re.findall(r'class="lx-'+k+r'">\s*([^<>]+)<',card)
            return unescape(values[0]).strip() if len(values)==1 else ""
        publisher,body=field("advertiser"),field("body")
        if publisher and body:
            records.add((publisher,body))
    if len(records)!=1:
        raise ValueError("Changed or ambiguous archive card")
    name,body=records.pop()
    return dict(id=ident,platform="linkedin",source_type="linkedin_archive",provider="demandgap",
                source_url=link,publisher=name,body=body,observed_at=date.today().isoformat(),
                image_url="https://"+HOST+"/"+img,media_type="image",source_checked=False,
                country="??",is_active=None)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--execute",action="store_true")
    p.add_argument("--proxy",action="store_true")
    p.add_argument("--id",default="1071486674")
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    print("Third-party archive only.",INDEX)
    if not a.execute:
        print("Preview only. Add --execute --out NEW.json to retrieve the archived card.")
        return 0
    if not a.id.isdigit() or not a.out or a.out.exists() or a.out.suffix!=".json":
        p.error("Provide a numeric ad ID and a new .json file")
    try:
        data,_=fetch(INDEX,"landing",(HOST,) if a.proxy else (),origin=HOST)
        row=extract(data.decode("utf8"),a.id)
        write_json(a.out,[row])
        print(row["publisher"],row["id"],"Original LinkedIn detail unverified.")
        return 0
    except Exception as exc:
        print("Unavailable or changed",type(exc).__name__)
        return 2

if __name__=="__main__":
    sys.exit(main())
