#!/usr/bin/env python3
"""Build search routes, ingest visible Top Ads text, or query the opt-in Meta API."""
import argparse
import http.client
import json
import os
import re
import sys
import time
from datetime import date
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from normalize_ads import check_error, clean_url, sanitize, write_json


def market(s):
    s = s.upper()
    if not re.fullmatch("[A-Z]{2}", s):
        raise argparse.ArgumentTypeError("Use a two-letter market code")
    return s


def build_plan(terms, countries, brand=""):
    plan = []
    for cc in countries:
        for term in terms:
            meta = urlencode({"active_status": "active", "ad_type": "all", "country": cc,
                              "q": term, "search_type": "keyword_unordered"})
            tik = urlencode({"region": cc, "keyword": term})
            plan.append(dict(country=cc, keyword=term, advertiser=brand or None,
                meta="https://www.facebook.com/ads/library/?" + meta,
                scavio_web="https://scavio.dev/tools/competitor-ads-lookup" if brand else None,
                scavio_query={"query":term,"country":cc,"active_status":"active"},
                tiktok="https://ads.tiktok.com/business/creativecenter/inspiration/topads/pc/en?" + tik,
                tiktok_search='site:ads.tiktok.com/business/creativecenter/topads/ "Ad caption" ' + term,
                linkedin="https://www.linkedin.com/ad-library/home",
                linkedin_filters={"keyword":term,"country":cc,"advertiser":brand or None},
                google="https://adstransparency.google.com/?region=" + cc,
                google_search=brand or "Identify a brand or domain first",
                status="planned", retrieved=None, spend=None, balance=None))
    return plan


def matches(platform, url, ad_id):
    """Validate public locator syntax. This does not fetch or authenticate evidence."""
    url = clean_url(url)
    if not ad_id or not url.startswith("https://"):
        return False
    p = urlsplit(url)
    platform = platform.lower()
    if platform == "tiktok" and p.hostname == "ads.tiktok.com":
        m = re.fullmatch(r"/business/creativecenter/topads/(\d+)(?:/[\w-]+){0,3}/?", p.path)
        return bool(m and m[1] == ad_id)
    if platform in ("meta", "facebook", "instagram") and p.hostname in ("facebook.com", "www.facebook.com"):
        return p.path.rstrip("/") == "/ads/library" and parse_qs(p.query).get("id") == [ad_id] and ad_id.isdigit()
    if platform == "linkedin" and p.hostname in ("www.linkedin.com","linkedin.com"):
        match = re.fullmatch(r"/ad-library/detail/([0-9]+)/?", p.path)
        return bool(match and match[1] == str(ad_id))
    if platform == "google" and p.hostname == "adstransparency.google.com":
        return bool(re.fullmatch(r"/advertiser/AR\d+/creative/CR\d+/?", p.path)
                    and p.path.rstrip("/").split("/")[-1] == ad_id)
    return False


def tiktok_id(url):
    url=clean_url(url)
    match=re.search(r"/topads/([0-9]+)",url)
    if not match or not matches("tiktok",url,match[1]):
        raise ValueError("Use a direct TikTok Top Ads detail URL")
    return match[1]


def capture_fields(obj,url,checked_on):
    """Import a visible ad card selected by the host, independent of its display locale."""
    ad_id=tiktok_id(url)
    if not isinstance(obj,dict) or obj.get("detail_seen") is not True:
        raise ValueError("Read the detail page first. No preview/search snippets.")
    if str(obj.get("id",""))!=ad_id:
        raise ValueError("Observed ID and detail URL do not match")
    body=obj.get("ad_caption")
    if not isinstance(body,str) or body.strip().casefold() in ("","-","—","n/a","null") or len(body)>3000:
        raise ValueError("No single caption field. Inspect the card manually.")
    if not isinstance(obj.get("caption_evidence"),str) or body.strip() not in obj["caption_evidence"]:
        raise ValueError("Caption does not match the visible field")
    region=obj.get("region") or "??"
    if not isinstance(region,str) or re.search(r"(?i)view all|ver tod|查看全部|展开|afficher tout",region):
        region="??"
    def single(name):
        val=obj.get(name)
        return val.strip() if isinstance(val,str) and val.strip() not in ("-","—") else ""
    return dict(id=ad_id,platform="tiktok",publisher=single("brand"),country=region.strip() or "??",
                body=body.strip(),observed_at=checked_on.isoformat(),source_type="top_ads",
                source_url=clean_url(url),source_checked=True,is_active=None,media_type="video",
                segment=single("industry"),evidence_basis="visible_field")


def capture_tiktok(text,url,checked_on):
    """Strict compatibility path for formatted, localized, visible text."""
    labels=[
        ("About this ad","Ad caption","Ad performance","Brand name","Region","Industry"),
        ("Acerca de este anuncio","Texto del anuncio","Rendimiento del anuncio","Nombre de la marca","Región","Sector"),
        ("关于此广告","广告文案","广告表现","品牌名称","地区","行业"),
        ("关于此广告","广告文案","广告效果","品牌名称","地区","行业"),
        ("À propos de cette annonce","Légende de l’annonce","Performances de l’annonce","Nom de marque","Région","Secteur")
    ]
    lines=[re.sub(r"^L\d+:\s*","",s.strip()).strip() for s in text.splitlines()]
    lines=[s for s in lines if s]
    def value(line,label):
        m=re.fullmatch(r"(?i)"+re.escape(label)+r"(?:\s*[:：]\s*|\s+)?(.*)",line)
        if not m or (len(line)>len(label) and line[len(label)] not in " \t:："):
            return None
        return m[1].strip()
    for header,cap,final,brand,region,industry in labels:
        starts=[i for i,s in enumerate(lines) if s.lstrip("# ").rstrip(":：").casefold()==header.casefold()]
        if not starts:
            continue
        if len(starts)!=1:
            raise ValueError("Multiple ad sections")
        info=lines[starts[0]+1:]
        loc=[i for i,s in enumerate(info) if value(s,cap) is not None]
        if len(loc)!=1:
            continue
        left=loc[0]
        stops=[i for i,s in enumerate(info) if i>left and s.rstrip(":：").casefold()==final.casefold()]
        if len(stops)!=1:
            continue
        fields=info[:left]
        def field(name):
            for i,line in enumerate(fields):
                v=value(line,name)
                if v is None:
                    continue
                if not v and i+1<len(fields):
                    v=fields[i+1]
                if not v or any(value(v,lab) is not None for lab in
                                (brand,region,industry,"Objective","Landing Page","View all","目标")):
                    return ""
                return v
            return ""
        fragments=[value(info[left],cap)]+info[left+1:stops[0]]
        caption="\n".join(v for v in fragments if v)
        if len(fragments)>10 or re.search(r"(?im)^(?:likes|comments|shares|CTR|budget|landing page|objective|likes:|comments:)\b",caption):
            raise ValueError("Ambiguous section. Use the field importer.")
        obj=dict(id=tiktok_id(url),detail_seen=True,ad_caption=caption,caption_evidence=caption,
                 brand=field(brand),region=field(region),industry=field(industry))
        record=capture_fields(obj,url,checked_on)
        record["evidence_basis"]="visible_text"
        return record
    raise ValueError("Unrecognized layout. Use --fields with a reviewed ad card.")


def region_code(text):
    """Do not infer a country from the query, landing URL or displayed language."""
    label=" ".join(text.split()).casefold()
    names=(Path(__file__).resolve().parents[1]/"references/regions.tsv").read_text(encoding="utf8")
    for line in names.splitlines():
        if not line.startswith("#") and "\t" in line:
            code,name=line.split("\t",1)
            if label in (code.casefold(),name.casefold()):
                return code
    return "??"


def public_material(html,record,*,identity_only=False,region_list=False):
    """Read player data accompanying one public detail. Never return unrelated feed videos."""
    block=re.findall(r"""<script\b[^>]*\bid=["']__NEXT_DATA__["'][^>]*>(.*?)</script>""",html,re.S|re.I)
    if len(block)!=1:
        raise ValueError("public player data missing")
    try:
        ad=json.loads(block[0])["props"]["pageProps"]["data"]["baseDetail"]
        if (str(ad["id"])!=record["id"] or ad["brandName"]!=record["publisher"]
                or " ".join(ad["adTitle"].split())!=" ".join(record["body"].split())):
            raise ValueError("player identity mismatch")
        if identity_only:
            codes=ad.get("countryCode")
            if region_list:
                if (isinstance(codes,list) and 1<len(codes)<=250 and all(
                        isinstance(x,str) and re.fullmatch("[A-Z]{2}",x) and region_code(x)==x
                        for x in codes) and len(set(codes))==len(codes)):
                    return codes
                return []
            if isinstance(codes,list) and len(codes)==1 and re.fullmatch("[A-Z]{2}",str(codes[0])):
                return codes[0]
            return "??"
        info=ad["videoInfo"]
        if not ad.get("vid") or ad["vid"]!=info["vid"]:
            raise ValueError("player identity mismatch")
        variants=info.get("videoUrl",{})
        if not isinstance(variants,dict):
            raise ValueError("player format changed")
        links=dict(image=info.get("cover"),video=next((variants[k] for k in
            ("720p","1080p","540p","480p","360p") if variants.get(k)),None))
        return {k:u for k,u in links.items() if isinstance(u,str) and u.startswith("https://")
                and (urlsplit(u).hostname or "").endswith(".tiktokcdn.com") and clean_url(u)}
    except (KeyError,TypeError,AttributeError,ValueError,RecursionError):
        raise ValueError("player identity or format unavailable") from None


def valid_regions(row):
    codes=row.get("region_codes")
    return (row.get("provider")=="tiktok_top_ads" and row.get("country_basis")=="region"
            and row.get("platform")=="tiktok" and row.get("source_checked") is True
            and row.get("evidence_basis")=="public_html_region_list"
            and isinstance(codes,list) and 1<len(codes)<=250 and row.get("country") in codes
            and row.get("region_label")==f"View all ({len(codes)})" and
            all(isinstance(x,str) and re.fullmatch("[A-Z]{2}",x) and region_code(x)==x for x in codes)
            and len(set(codes))==len(codes))


def public_card(url,proxy=False,media=None,*,verify_copy=False,requested=None):
    """Read only an explicit Top Ads public detail. No JS, cookies or login flow."""
    from inspect_assets import Visible,fetch,proxy_options
    ident=tiktok_id(url)
    url=urlsplit(url)._replace(query="",fragment="").geturl()
    host="ads.tiktok.com"
    buf,final=fetch(url,"landing",(host,) if proxy else (),origin=host,**proxy_options(proxy))
    if tiktok_id(final)!=ident:
        raise ValueError("Ad ID changed")
    page=Visible(final)
    page.feed(buf.decode("utf-8","replace"))
    row=capture_tiktok("\n".join(page.lines),final,date.today())
    if media is not None:
        media.update(public_material(buf.decode("utf-8","replace"),row))
    row["evidence_basis"]="public_html"
    row["source_checked"]=False
    if verify_copy:
        code=public_material(buf.decode("utf-8","replace"),row,identity_only=True)
        row.update(region_label=row["country"],country=code if region_code(row["country"])==code else "??",
                   evidence_basis="public_html_caption_match",source_checked=True)
        # Never interpret a URL parameter, language or a bare "View all" as a country.
        # A grouped region needs the exact field count AND the same ad's full country list.
        if requested and row["country"]=="??" and page.lines.count("Region")==1:
            index=page.lines.index("Region")
            codes=public_material(buf.decode("utf-8","replace"),row,identity_only=True,region_list=True)
            if (requested in codes and page.lines[index+1:index+3]==[f"View all ({len(codes)})","Industry"]
                    and page.lines.index("About this ad")<index<page.lines.index("Ad caption")):
                row.update(country=requested,region_label=f"View all ({len(codes)})",
                           region_codes=codes,evidence_basis="public_html_region_list")
    # Keep only a clearly labelled visible destination also present in the anchors.
    if page.lines.count("Landing Page")==1:
        label=page.lines.index("Landing Page")
        dest=clean_url(next(iter(page.lines[label+1:]),""))
        if dest and any(x["to"]==dest for x in page.actions):
            row["link_url"]=dest
    return row


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request_meta(url, token):
    req = Request(url, headers={"Authorization": "Bearer " + token, "Accept": "application/json"})
    try:
        with build_opener(NoRedirect()).open(req, timeout=25) as response:
            data = response.read(8_000_001)
            if len(data) > 8_000_000:
                raise ValueError("response_too_large")
            return json.loads(data)
    except HTTPError as exc:
        raise ValueError("HTTP_" + str(exc.code)) from None
    except (URLError, ValueError, OSError, TimeoutError):
        raise ValueError("transport_or_response_error") from None


def fetch_meta(term, cc, token, version, pages=1, get=request_meta, delay=1.0):
    if not token or not re.fullmatch(r"v\d{1,3}\.\d{1,2}", version):
        raise ValueError("Set META_AD_LIBRARY_TOKEN and specify a supported Graph version")
    if not 1 <= pages <= 10:
        raise ValueError("pages must be between 1 and 10")
    params = dict(ad_type="ALL", ad_active_status="ACTIVE", search_terms=term,
                  ad_reached_countries=json.dumps([market(cc)]), limit=25,
                  fields="id,page_id,page_name,ad_delivery_start_time,ad_delivery_stop_time,"
                         "ad_creative_bodies,ad_creative_link_titles,languages,publisher_platforms")
    rows, log, seen = [], [], set()
    today = date.today().isoformat()
    for number in range(1, pages + 1):
        if number > 1:
            time.sleep(delay)
        url = "https://graph.facebook.com/" + version + "/ads_archive?" + urlencode(params)
        data = get(url, token)
        check_error(data)
        if not isinstance(data, dict) or not isinstance(data.get("data"), list):
            raise ValueError("unexpected_schema")
        for row in data["data"]:
            if not isinstance(row, dict) or not str(row.get("id", "")).isdigit():
                raise ValueError("missing_ad_id")
            r = sanitize(row)
            r.update(platform="meta", country=cc, source_type="api", observed_at=today,
                     keyword=term, source_checked=True, is_active=True,
                     source_url="https://www.facebook.com/ads/library/?id=" + str(row["id"]))
            rows.append(r)
        paging = data.get("paging") or {}
        if not isinstance(paging, dict):
            raise ValueError("unexpected_paging")
        more = bool(paging.get("next")) and bool(data["data"])
        log.append(dict(page=number, count=len(data["data"]), has_more=more))
        if not more:
            break
        if number < pages:
            cursors = paging.get("cursors") or {}
            cursor = cursors.get("after") if isinstance(cursors, dict) else None
            if not isinstance(cursor, str) or not cursor or cursor in seen:
                raise ValueError("missing_or_repeated_cursor")
            seen.add(cursor)
            params["after"] = cursor
    result = dict(status="ok", country=cc, keyword=term, platform="meta", provider="meta_official",
                  filters={"ad_active_status":"ACTIVE","ad_type":"ALL"}, observed_at=today, pages=log,
                  truncated=more, cost=None, remaining=None, data=rows)
    if token in json.dumps(result, ensure_ascii=False):
        raise ValueError("redaction_failed")
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    subs = p.add_subparsers(dest="mode", required=True)
    a = subs.add_parser("plan")
    a.add_argument("--term", action="append", required=True)
    a.add_argument("--country", type=market, action="append", required=True)
    a.add_argument("--brand", default="")
    b = subs.add_parser("capture")
    source=b.add_mutually_exclusive_group(required=True)
    source.add_argument("--live",action="store_true",help="GET one public TikTok Top Ads detail and parse displayed fields")
    b.add_argument("--proxy",action="store_true",help="use an approved HTTPS_PROXY for ads.tiktok.com")
    source.add_argument("--text", type=Path, help="visible detail text, or - for stdin")
    source.add_argument("--fields", type=Path, help="one observed card in JSON, or - for stdin")
    b.add_argument("--url", required=True)
    b.add_argument("--observed", type=date.fromisoformat, default=date.today())
    c = subs.add_parser("meta")
    c.add_argument("--term", required=True)
    c.add_argument("--country", type=market, required=True)
    c.add_argument("--version", required=True, help="e.g. v27.0, check current API support")
    c.add_argument("--pages", type=int, default=1)
    for sub in (a, b, c):
        sub.add_argument("--out", type=Path, required=True)
    x = p.parse_args()
    try:
        if x.out.exists():
            raise ValueError("Choose a new output file")
        if x.mode == "plan":
            obj = {"queries": build_plan(x.term, x.country, x.brand)}
        elif x.mode=="capture" and x.live:
            if x.observed!=date.today():
                raise ValueError("Online observations must use the retrieval date")
            obj=[public_card(x.url,x.proxy)]
        elif x.mode == "capture":
            src=x.fields or x.text
            content=sys.stdin.read() if str(src)=="-" else src.read_text(encoding="utf-8-sig")
            record=(capture_fields(json.loads(content),x.url,x.observed) if x.fields
                    else capture_tiktok(content,x.url,x.observed))
            obj=[record]
        else:
            obj = fetch_meta(x.term, x.country, os.getenv("META_AD_LIBRARY_TOKEN"), x.version, x.pages)
        write_json(x.out, obj)
        print(x.out)
    except (ValueError, OSError,http.client.HTTPException) as exc:
        print("No usable result:", str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
