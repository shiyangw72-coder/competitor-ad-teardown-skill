"""Country + keyword filters over public, attributed ad cards. No login or private APIs."""
from datetime import datetime, timezone
import json
import re
from pathlib import Path
from functools import lru_cache

import catalogues
import discover as d
import expansion
import inspect_assets as net
import market
import normalize_ads as n

SITE="bigspy.com"
EU="huggingface.co"
BENCH="https://"+EU+"/datasets/bryanphandhy/meta-winning-ads-eu-reach-b2b-benchmark/raw/main/data/meta_winning_ads_benchmark.jsonl"
KEY=r"[a-f0-9]{32}"


@lru_cache(maxsize=256)
def alpha3(country):
    table=Path(__file__).resolve().parents[1]/"references/alpha3.tsv"
    return dict(line.split() for line in table.read_text(encoding="ascii").splitlines()).get(country)


def address(platform,topic,page):
    if platform not in ("facebook","tiktok") or topic not in ("games","apps","retail") or type(page) is not int or not 1<=page<=5:
        raise ValueError("Invalid public collection")
    suffix={"games":"-game-app","apps":"-tool-app","retail":""}[topic]
    tools="" if (platform,topic)==("tiktok","retail") else "tools/"
    return "https://"+SITE+"/"+tools+platform+"-ad-library"+suffix+("?page="+str(page) if page>1 else "")


def valid(row):
    return (row.get("provider")=="bigspy" and row.get("card_checked") is True
            and row.get("detail_checked") is False and row.get("country_basis")=="card"
            and row.get("source_type")=="historical" and row.get("reference_only") is True
            and row.get("source_checked") is False and row.get("is_active") is None
            and isinstance(row.get("archive_id"),str) and bool(re.fullmatch(KEY,row["archive_id"]))
            and row["source_url"]==address(row["platform"],row["collection"],row["page"])
            and row.get("country_code3") and row["country_code3"]==alpha3(row["country"]))


def parse(raw,platform,topic,page,cc,cfg):
    url=address(platform,topic,page)
    canonical=re.findall(r'<link\s+rel="canonical"\s+href="([^"]+)"',raw)
    if canonical not in ([address(platform,topic,1)],[url]) or not re.search(
            r'aria-label="Page '+str(page)+r'" aria-current="page">'+str(page)+r'</a>',raw):
        raise ValueError("Changed public collection")
    data=re.findall(r'<script type="application/json" data-detail-config>(.*?)</script>',raw,re.S)
    if len(data)!=1:
        raise ValueError("Missing public card records")
    region=alpha3(cc)
    ads=json.loads(data[0])["ads"]
    if not region or not isinstance(ads,list) or len(ads)>120:
        raise ValueError("Unexpected market data")
    ids={}
    for item in ads:
        if isinstance(item,dict) and re.fullmatch(KEY,str(item.get("ad_key",""))):
            k=item["ad_key"]
            ids[k]=item if k not in ids else None
    whole=catalogues.visible(raw,url)
    rows=[]
    for block in re.findall(r'(<article\b[^>]*\bdata-creative-card\b.*?</article>)',raw,re.S)[:20]:
        keys=re.findall(r'\bdata-ad-key="('+KEY+')"',block)
        if len(keys)!=1 or not ids.get(keys[0]):
            continue
        k=keys[0]
        item=ids[k]
        if (item.get("platform")!=platform or not isinstance(item.get("countries"),list)
                or region not in item["countries"] or 'data-library-open="'+k+'"' not in block
                or '/images/platform/'+platform+'.svg' not in block):
            continue
        lines=catalogues.visible(block,url).lines
        title=item.get("title")
        if (not lines or lines[0] not in (item.get("page_name"),item.get("advertiser_name"))
                or not market.plain(title) or title not in lines or title not in whole.lines
                or lines[0] not in whole.lines or "Last Seen" not in lines):
            continue
        name=lines[0]
        start=item.get("first_seen")
        end=item.get("last_seen")
        if not (type(start) is type(end) is int and 1262304000<=start<=end<=int(datetime.now(timezone.utc).timestamp())):
            continue
        # Require keyword in the visible creative or the advertiser, and screen the extra copy too.
        text=" ".join(s for s in (title,item.get("body"),item.get("message")) if market.plain(s))
        if expansion.reason(dict(publisher=name,body=text),cfg) or market.conflict(name,text,cc):
            continue
        row=market.row(platform,"bigspy",k,url,name,title,cc,"card",cfg["core"],
            collection=topic,page=page,country_code3=region,card_checked=True,
            first_seen=datetime.fromtimestamp(start,timezone.utc).date().isoformat(),
            last_seen=datetime.fromtimestamp(end,timezone.utc).date().isoformat())
        if row:
            row.update(detail_checked=False,matched_field="card_title")
            rows.append(row)
    return rows


def topic(a,cfg):
    if a.catalog!="auto":
        return a.catalog
    text=" ".join(cfg["core"])
    if d.hit(text,["game","games","gaming","rpg","手游","游戏","jogos","jeu","juego","spiele"]):
        return "games"
    if d.hit(text,["app","apps","application","software","aplicativo","软件","应用"]):
        return "apps"
    return "retail"


def download(req,a,host,url,kind="landing"):
    proxy=req.proxy(host,a.proxy)
    data,final=net.fetch(url,kind,(host,) if proxy else (),origin=host,**net.proxy_options(proxy))
    if url!=final:
        raise ValueError("Changed collection address")
    return data.decode("utf8")


def collect(req,a,platforms,cfg,add,rows,*,supplement=False):
    group=topic(a,cfg)
    if group=="off":
        return
    # Only the actually displayed page, never undisplayed records in the page payload.
    pages=5 if a.catalog!="auto" or group!="retail" else 1
    start=1
    if supplement:
        if pages!=1 or a.catalog_only:
            return
        # Revisit neither page one nor a failed directory. Try further public pages
        # only when the first pass through the dedicated archive came up short.
        start,pages=2,5
        platforms=[p for p in platforms if any(e["platform"]==p and e["host"]==SITE
                        and e["result"]=="read" for e in req.log)]
    for i in range(start,pages+1):
        for p in list(platforms):
            if len(rows)>=a.goal or req.count>=req.budget or SITE in req.stopped:
                return
            url=address(p,group,i)
            result=market.attempt(req,p,SITE,"public_creatives",
                lambda:parse(download(req,a,SITE,url),p,group,i,a.country,cfg))
            if result is None:
                platforms=[other for other in platforms if other!=p]
            else:
                for hit in result:
                    missing=set(platforms)-{x["platform"] for x in rows}
                    if len(rows)+len(missing-{p})<a.goal:
                        add(hit)


def european(raw,cc,terms):
    """Independent open benchmark. A brand without ad copy is a lead only."""
    result={}
    for line in raw.splitlines()[:200]:
        item=json.loads(line)
        if not isinstance(item,dict):
            continue
        key=item.get("ad_archive_id")
        name=item.get("page_name")
        url=item.get("ad_library_url")
        if (not market.plain(name) or len(name)>180 or not isinstance(key,str)
                or not re.fullmatch("[0-9]{6,25}",key) or url!=d.FB+"?id="+key
                or item.get("top_eu_country")!=cc or "FACEBOOK" not in str(item.get("platforms","")).split(", ")):
            continue
        word=d.hit(name,terms)
        if word:
            result[key]=dict(platform="facebook",provider="meta_eu_benchmark",source_url=BENCH,
                archive_id=key,official_url=url,country=cc,country_basis="top_eu_country",
                publisher=name,matched_term=word,detail_checked=False,reference_only=True)
    return list(result.values())


def leads(req,a,platforms,cfg):
    if "facebook" not in platforms or a.catalog=="off" or a.country not in ("DE","ES","FR","IT","IE"):
        return []
    return market.attempt(req,"facebook",EU,"benchmark_leads",lambda:european(
        download(req,a,EU,BENCH,"benchmark"),a.country,cfg["core"]+cfg["brands"])) or []
