"""Keyless lookup for a host with web search and a browser. No account or API adapter."""
import http.client
from datetime import date
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import time
import unicodedata
from urllib.parse import parse_qs, urlencode, urlsplit

import inspect_assets
import normalize_ads as n
import sources

FB="https://www.facebook.com/ads/library/"
TK="https://ads.tiktok.com/business/creativecenter/topads/"
ARCHIVE="https://trycrush.ai/ad-library/"
ERRORS=(ValueError,OSError,http.client.HTTPException,IndexError,KeyError,TypeError,AttributeError,RecursionError)


def commands(modes):
    p=modes.add_parser("find",help="keyless Facebook and TikTok ad lookup with the host's web tools")
    p.add_argument("--term",action="append",required=True,help="local phrase or alias, repeat up to four times")
    p.add_argument("--country",type=sources.market,required=True)
    p.add_argument("--platform",choices=["facebook","tiktok","both"],default="both")
    p.add_argument("--browser",type=Path,help="visible official detail records from this session")
    p.add_argument("--google",type=Path,help="visible Google Ads Transparency records JSON (host-observed, no auto-scraping)")
    p.add_argument("--linkedin",type=Path,help="visible LinkedIn Ad Library records JSON (host-observed, no auto-scraping)")
    p.add_argument("--tiktok",nargs="+",help="fetch up to 8 public Top Ads IDs or detail URLs")
    p.add_argument("--archive",action="store_true",help="search a third-party public Facebook archive for the first phrase")
    p.add_argument("--proxy",action="store_true",help="approved HTTPS_PROXY for the selected public hosts only")
    p.add_argument("--out",type=Path,required=True)


def norm(s):
    return " ".join(unicodedata.normalize("NFKC",s).casefold().split())


def hit(s,terms):
    # Whole words for space-delimited text. Keep CJK and Thai phrases searchable.
    value=norm(s)
    for term in terms:
        word=norm(term)
        if re.search(r"[\u0e00-\u0eff\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]",word):
            if word in value:
                return term
        elif re.search(r"(?<!\w)"+re.escape(word)+(r"(?:s|es)?" if re.fullmatch(r"(?:[a-z']{2,} )*[a-z]{4,}",word) else "")+r"(?!\w)",value):
            return term
    return ""


def route(term,cc,platforms):
    plan=sources.build_plan([term],[cc])[0]
    item=dict(term=term)
    if "facebook" in platforms:
        item["facebook"]=plan["meta"]+"&publisher_platforms%5B0%5D=facebook&is_targeted_country=false"
    if "tiktok" in platforms:
        item["tiktok"]=plan["tiktok"]+"&period=30"
        item["search"]=plan["tiktok_search"]
    return item


def ident(value):
    if not isinstance(value,str) or not re.fullmatch("[0-9]{6,25}",value):
        raise ValueError("Invalid ad ID")
    return value


def top_url(value):
    if value.startswith("https://") and not re.fullmatch(
            re.escape(TK)+r"[0-9]+(?:/(?:mobile|pc)(?:/[a-zA-Z-]+)?)?/?(?:[?#].*)?",value):
        raise ValueError("Not an official Top Ads detail URL")
    ad_id=ident(sources.tiktok_id(value) if value.startswith("https://") else value)
    return TK+ad_id+"/pc/en"


def facebook(data,terms,cc):
    """Bind a single visible dialog to the filtered official results and card ID."""
    url=urlsplit(data["url"])
    q=parse_qs(url.query,keep_blank_values=True)
    term=data["search_text"]
    filters={k:v for k,v in q.items() if k.startswith("publisher_platforms")}
    if (url.scheme!="https" or url.netloc not in ("www.facebook.com","facebook.com")
            or url.path.rstrip("/")!="/ads/library" or term not in terms or q.get("q")!=[term]
            or q.get("country")!=[cc] or q.get("active_status")!=["active"]
            or filters!={"publisher_platforms[0]":["facebook"]} or "id" in q
            or q.get("ad_type")!=["all"] or data["platform_label"]!="Platform: Facebook" or sources.region_code(data["country_seen"])!=cc):
        raise ValueError("Check the actual country, search field and Facebook filter")
    aid=ident(data["id"])
    lines=[s.strip() for s in data["text"].replace("\u200b","").splitlines() if s.strip()]
    ids=[s for s in lines if s.startswith("Library ID:")]
    if (not lines or lines[0]!="Ad Details" or ids!=["Library ID: "+aid]*2
            or lines.count("Sponsored")!=1 or lines.count("Ad Details")!=1):
        raise ValueError("Read one matching ad dialog")
    pos=lines.index("Sponsored")
    if (pos<4 or lines[lines.index(ids[0])-1]!="Active" or lines.index(ids[0])>=pos-1
            or lines[pos+1:pos+3]!=[ids[1],"Open Dropdown"]):
        raise ValueError("Ambiguous ad layout")
    brand,body=lines[pos-1],lines[pos+3]
    if (len(brand)>180 or brand in ("-","Platforms","Sponsored","Transparency by location","This ad has multiple versions")
            or len(body)>5000 or re.match(r"(?i)^(?:\d+:\d+ /|about the advertiser|this ad has|shop now$|learn more$|see more$|close$|https?://|[\w.-]+\.[a-z]{2,}$)",body)):
        raise ValueError("No unambiguous copy")
    extra={"publisher_platforms":["facebook"]}
    start=next((m for s in lines[:pos] if (m:=re.fullmatch(
        r"Started running on ([A-Z][a-z]{2}) ([0-9]{1,2}), ([0-9]{4})",s))),None)
    if start:
        month="Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split().index(start[1])+1
        stamp=date(int(start[3]),month,int(start[2]))
        if stamp>date.today():
            raise ValueError("Future start")
        extra["start_date"]=stamp.isoformat()
    for key in ("title","cta"):
        if key in data:
            if not data[key] or data[key] not in lines[pos+4:]:
                raise ValueError("Field not in dialog")
            extra[key]=data[key]
    return dict(platform="facebook",id=aid,publisher=brand,body=body,is_excerpt=True,**extra,
                source_url=FB+"?id="+aid,country=cc,market_basis="visible_search_filter",
                observed_at=date.today().isoformat(),source_type="detail",is_active=True,
                source_checked=True,keyword=term,evidence_basis="host_visible_dialog")


def google_card(data,terms,cc):
    """Validate one host-observed Google Ads Transparency creative record. Never fetches."""
    if data.get("observed_at")!=date.today().isoformat():
        raise ValueError("Only today's visible cards")
    url=str(data.get("url") or "").strip()
    m=re.fullmatch(r"https://adstransparency\.google\.com/advertiser/(AR[0-9]+)/creative/(CR[0-9]+)/?",url)
    if not m:
        raise ValueError("Invalid Google Ads Transparency URL")
    aid=str(data.get("id") or "").strip()
    if aid!=m.group(2):
        raise ValueError("Mismatched Google creative ID")
    seen_cc=str(data.get("country") or sources.region_code(str(data.get("country_seen") or ""))).upper()
    if sources.region_code(seen_cc)!=seen_cc:
        seen_cc="??"
    publisher=str(data.get("publisher") or "").strip()
    body=str(data.get("body") or "").strip()
    if not publisher or len(publisher)>180 or not body or len(body)>5000:
        raise ValueError("Missing Google advertiser or visible copy")
    return dict(platform="google",id=aid,advertiser_id=m.group(1),publisher=publisher,body=body,
                is_excerpt=True,source_url=url.rstrip("/"),country=seen_cc,
                market_basis="host_visible_card",observed_at=date.today().isoformat(),
                source_type="detail",is_active=None,source_checked=False,
                evidence_basis="host_visible_google_card",keyword=hit(body,terms) or hit(publisher,terms))


def linkedin_card(data,terms,cc):
    """Validate one host-observed LinkedIn Ad Library detail record. Never fetches."""
    if data.get("observed_at")!=date.today().isoformat():
        raise ValueError("Only today's visible cards")
    url=str(data.get("url") or "").strip()
    m=re.fullmatch(r"https://(?:www\.)?linkedin\.com/ad-library/detail/([0-9]{6,25})/?",url)
    if not m:
        raise ValueError("Invalid LinkedIn Ad Library URL")
    aid=str(data.get("id") or "").strip()
    if aid!=m.group(1):
        raise ValueError("Mismatched LinkedIn ad ID")
    seen_cc=str(data.get("country") or sources.region_code(str(data.get("country_seen") or ""))).upper()
    if sources.region_code(seen_cc)!=seen_cc:
        seen_cc="??"
    publisher=str(data.get("publisher") or "").strip()
    body=str(data.get("body") or "").strip()
    if not publisher or len(publisher)>180 or not body or len(body)>5000:
        raise ValueError("Missing LinkedIn advertiser or visible copy")
    return dict(platform="linkedin",id=aid,publisher=publisher,body=body,
                is_excerpt=True,source_url="https://www.linkedin.com/ad-library/detail/"+aid,
                country=seen_cc,market_basis="host_visible_card",
                observed_at=date.today().isoformat(),source_type="detail",
                is_active=None,source_checked=False,
                evidence_basis="host_visible_linkedin_card",keyword=hit(body,terms) or hit(publisher,terms))


def _load_card_list(path,label):
    if not path.is_file() or path.stat().st_size>1000000:
        raise ValueError("Limit "+label+" records to 1 MB")
    data=json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data,list) or len(data)>24 or any(not isinstance(x,dict) for x in data):
        raise ValueError("Expected an array of up to 24 "+label+" records")
    return data


def browser_row(d,terms,cc):
    if d["observed_at"]!=date.today().isoformat():
        raise ValueError("Only today's visible cards")
    if d["platform"]=="facebook":
        return facebook(d,terms,cc)
    url=top_url(d["url"])
    if sources.tiktok_id(url)!=ident(d["id"]) or not d["url"].startswith(TK):
        raise ValueError("Mismatched TikTok detail")
    row=sources.capture_tiktok(d["text"],url,date.today())
    # Unknown names and multi-region labels remain references.
    label=row["country"]
    row.update(region_label=label,country=sources.region_code(label))
    return row


class SearchLinks(HTMLParser):
    """Parse only public, labelled result anchors. Never follow arbitrary hrefs."""
    def __init__(self):
        super().__init__()
        self.items={}

    def handle_starttag(self,tag,attrs):
        if tag!="a":
            return
        fields=dict(attrs)
        m=re.fullmatch(r"/ad-library/ad/([0-9]{6,25})/?",fields.get("href") or "")
        label=fields.get("aria-label") or ""
        if m and " Facebook ad" in label:
            self.items[m[1]]=label


def archive_get(path,proxy):
    host="trycrush.ai"
    url=ARCHIVE+path
    data,final=inspect_assets.fetch(url,"landing",(host,) if proxy else (),origin=host)
    if final!=url:
        raise ValueError("Archive request changed")
    return data.decode("utf8","replace")


def archive_search(term,proxy):
    parser=SearchLinks()
    parser.feed(archive_get("search?"+urlencode(dict(q=term)),proxy))
    def priority(aid):
        brand,_,title=parser.items[aid].partition(" Facebook ad")
        return (not (hit(title,[term]) or hit(brand,[term])),not title.startswith(":"),not hit(brand,[term]))
    return sorted(parser.items,key=priority)[:3]


def archive_detail(aid,proxy,*,terms=None):
    url=ARCHIVE+"ad/"+ident(aid)
    page=inspect_assets.Visible(url)
    page.feed(archive_get("ad/"+aid,proxy))
    lines=page.lines
    if (lines.count("Meta Ad Library ID")!=1 or lines.count("Ad text")!=1
            or not any(a["to"]==FB+"?id="+aid for a in page.actions)):
        raise ValueError("Missing archive evidence")
    i=lines.index("Meta Ad Library ID")
    j=lines.index("Ad text")
    if (lines[i+1:i+3]!=[aid,"Platforms"] or not re.search(r"\bFacebook\b",lines[i+3]) or j<=i+3):
        raise ValueError("Archive ID or platform mismatch")
    brands=[m[1] for s in lines[:i] if (m:=re.match(r"Run by (.{1,180}) on Facebook\.",s))]
    if len(brands)!=1 or lines[j+1].startswith(("Where the ad","Read full ad","More from")):
        raise ValueError("Archive copy unavailable")
    copy=lines[j+1]
    if terms and not hit(n.excerpt(copy),terms) and hit(copy,terms):
        # Prefer a verbatim excerpt around the matched phrase.
        positions=[copy.casefold().find(t.casefold()) for t in terms if t.casefold() in copy.casefold()]
        if positions:
            copy=copy[min(positions):] or copy
    return dict(platform="facebook",id=aid,publisher=brands[0],body=n.excerpt(copy),is_excerpt=True,
                provider="crush",source_url=url,official_url=FB+"?id="+aid,source_type="historical",
                observed_at=date.today().isoformat(),country="??",source_checked=False,is_active=None)


def run(a):
    if a.out.exists():
        raise ValueError("Use a fresh output directory")
    if sources.region_code(a.country)!=a.country:
        raise ValueError("Use a known two-letter country code")
    terms=list(dict.fromkeys(t.strip() for t in a.term))
    if (len(terms)>4 or any(not t or len(t)>100 or re.search(r"[\x00-\x1f]",t) for t in terms)
            or len(a.tiktok or [])>8):
        raise ValueError("Supply 1–4 short public terms and at most 8 TikTok details")
    platforms=["facebook","tiktok"] if a.platform=="both" else [a.platform]
    if (a.tiktok and "tiktok" not in platforms) or (a.archive and "facebook" not in platforms):
        raise ValueError("Source outside requested platforms")
    cards=[]
    if a.browser:
        if not a.browser.is_file() or a.browser.stat().st_size>1000000:
            raise ValueError("Limit browser records to 1 MB")
        cards=json.loads(a.browser.read_text(encoding="utf-8-sig"))
        if not isinstance(cards,list) or len(cards)>24 or any(
                not isinstance(d,dict) or d.get("platform") not in platforms for d in cards):
            raise ValueError("Expected an array of up to 24 official detail records")
    google_cards=_load_card_list(a.google,"Google Ads Transparency") if a.google else []
    linkedin_cards=_load_card_list(a.linkedin,"LinkedIn Ad Library") if a.linkedin else []
    if google_cards and "google" not in platforms:
        platforms.append("google")
    if linkedin_cards and "linkedin" not in platforms:
        platforms.append("linkedin")
    urls=list(dict.fromkeys(top_url(u) for u in a.tiktok or []))
    routes=[route(t,a.country,platforms) for t in terms]
    ads,refs,log=[],[],[]
    seen={}

    def check(platform,kind,fn):
        try:
            row=fn()
            aid=row["id"]
            key=(platform,aid)
            term=hit(row["body"],terms) or hit(row["publisher"],terms)
            signature=(norm(row["publisher"]),norm(row["body"]))
            if key in seen:
                if seen[key]==signature or kind=="archive":
                    state="duplicate"
                else:
                    state="conflicting_details"
                    ads[:]=[r for r in ads if (r["platform"],r["id"])!=key]
                    seen[key]=None
            elif not term:
                state="no_text_match"
            elif not row["publisher"]:
                state="no_advertiser"
            else:
                row.setdefault("keyword",term)
                row["matched_term"]=term
                if kind=="archive" or row["country"]!=a.country:
                    refs.append(dict(row,reference_only=True))
                    state="archive_only" if kind=="archive" else "outside_or_unknown_market"
                else:
                    seen[key]=signature
                    ads.append(row)
                    state="detail"
            log.append(dict(platform=platform,via=kind,id=aid,result=state))
        except ERRORS as exc:
            # Do not propagate arbitrary server content or user URLs into the receipt.
            msg=str(exc)
            reason=msg if re.fullmatch("HTTP [0-9]{3}",msg) else type(exc).__name__
            log.append(dict(platform=platform,via=kind,result="unverified",error=reason))
            return reason
        return ""

    for i,url in enumerate(urls):
        if i:
            time.sleep(1)
        if check("tiktok","official",lambda:sources.public_card(url,a.proxy,verify_copy=True)) in ("HTTP 403","HTTP 429"):
            break
    for d in cards:
        check(d["platform"],"browser",lambda d=d:browser_row(d,terms,a.country))
    for d in google_cards:
        check("google","google_visible",lambda d=d:google_card(d,terms,a.country))
    for d in linkedin_cards:
        check("linkedin","linkedin_visible",lambda d=d:linkedin_card(d,terms,a.country))
    if a.archive:
        try:
            ids=archive_search(terms[0],a.proxy)
            if not ids:
                log.append(dict(platform="facebook",via="archive",result="no_public_links"))
            for aid in ids:
                time.sleep(1)
                if check("facebook","archive",lambda:archive_detail(aid,a.proxy)) in ("HTTP 403","HTTP 429"):
                    break
        except ERRORS as exc:
            log.append(dict(platform="facebook",via="archive",result="unavailable",error=type(exc).__name__))
    refs=list({(r["platform"],r["id"]):r for r in refs if (r["platform"],r["id"]) not in seen}.values())
    counts={p:sum(r["platform"]==p for r in ads) for p in platforms}
    missing=[p for p in platforms if not counts[p]]
    status="needs_host" if not log else "partial" if missing else "details_found"
    result=dict(status=status,counts=counts,missing=missing,requested_country=a.country,
                observed_at=date.today().isoformat(),references=len(refs),truncated=True,routes=routes,checks=log)
    a.out.mkdir(parents=True)
    n.write_json(a.out/"ads.json",ads)
    n.write_json(a.out/"references.json",refs)
    n.write_json(a.out/"status.json",result)
    lines=["# 公开广告检索","","只列已读详情，仍需按产品和买家核对。Facebook 地区取自搜索筛选，TikTok 精选不代表在投。",""]
    for p,num in counts.items():
        lines.append("## "+p+" · "+str(num))
        if not num:
            lines.append("未取得符合条件的详情，不能据此认定没有广告。由 AI 继续使用下方入口。")
        for r in ads:
            if r["platform"]==p:
                lines+=["",f'- [{n.md(r["publisher"])} · {r["id"]}]({r["source_url"]})　{n.md(n.excerpt(r["body"]))}']
        lines.append("")
    if refs:
        lines+=["## 仅供参考，未计入以上结果",""]
        for r in refs:
            why="第三方存档，原平台未核" if r.get("provider") else "地区不符或未确认"
            lines+=[f'- [{n.md(r["publisher"])} · {r["id"]}]({r["source_url"]})　{why}']
    if missing:
        lines+=["","## 下一步由 AI 执行","","打开官方入口，核对实际筛选，查单条详情。搜索摘要不能当正文。保存本批证据，在新目录汇总。",""]
        for item in routes:
            for p in missing:
                if p in item:
                    lines+=["- ["+p+" · "+n.md(item["term"])+"]("+item[p]+")"]
                    if p=="tiktok":
                        lines+=["- "+n.md(item["search"])]
                elif p=="google":
                    lines+=["- [google · "+n.md(item["term"])+"](https://adstransparency.google.com/?region="+a.country+")"]
                elif p=="linkedin":
                    lines+=["- [linkedin · "+n.md(item["term"])+"](https://www.linkedin.com/ad-library/home)"]
    lines+=["","按原始详情复核业务相关性。答复给原文短摘、译意和链接。需要报告请用 run 继续。"]
    (a.out/"NEXT.md").write_text("\n".join(lines)+"\n",encoding="utf8")
    print(json.dumps(result,ensure_ascii=False))
    return 2 if missing else 0

