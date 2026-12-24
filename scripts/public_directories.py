"""Small public directories. A directory cannot prove a market or a placement."""
import re
from html import unescape

import catalogues
import discover as d
import expansion
import lookup
import market
import public_cards

TAP="socialtap.dev"
OAL="openadlibrary.com"
TOP="https://"+TAP+"/tools/tiktok-top-ads/"


def cards(raw,url,pattern):
    # Verify canonical, visibility and per-card fields. Never evaluate script or follow arbitrary links.
    page=market.visible(raw,url)
    parts=re.findall(pattern,raw,re.S)
    if not 1<=len(parts)<=60:
        raise ValueError("Unrecognized public directory")
    for section in parts:
        block=catalogues.visible(section,url)
        if block.lines and all(s in page.lines for s in block.lines):
            yield section,block


def discover(raw,cfg):
    """This public page may return the same examples for every query. Ignore its region label."""
    results={}
    for section,visible in cards(raw,TOP,r'(<article class="tv-ad">.*?</article>)'):
        lines=visible.lines
        if len(lines)<6 or lines[4]!="TikTok" or lines[0]=="Advertiser not shown":
            continue
        key=re.fullmatch(r"Library ID ([0-9]{15,22})",lines[1])
        if not key or not d.hit(lines[3]+" "+lines[0],cfg["core"]):
            continue
        url=d.TK+key[1]+"/pc/en"
        if [a["to"] for a in visible.actions if a.get("tag")=="a"]==[url]:
            results[url]=(lines[0],lines[3]) if url not in results else None
    return [(url,*v) for url,v in results.items() if v]


def directory_url(platform):
    if platform not in ("tiktok","facebook"):
        raise ValueError("Invalid platform")
    return "https://"+OAL+"/"+("tiktok" if platform=="tiktok" else "meta")+"-ad-library"


def leads(raw,platform,country,cfg):
    """A card without its own ad identifier is a research lead only. Never infer Facebook from Meta."""
    url=directory_url(platform)
    badge="TikTok" if platform=="tiktok" else "Meta"
    hits=[]
    for section,visible in cards(raw,url,r'(<article class="hw-card"[^>]*>.*?</article>)'):
        if visible.lines[0]!=badge:
            continue
        names=re.findall(r'<span class="hw-name"[^>]*>([^<]{2,180})</span>',section)
        segments=re.findall(r'<div class="hw-copy">(.*?)</div>',section,re.S)
        if len(segments)!=1:
            continue
        copies=[unescape(x) for x in re.findall(
            r'<p(?: class="[^"]{1,60}")?>([^<]{2,2000})</p>',segments[0]) if d.hit(unescape(x),cfg["core"])]
        regions=re.findall(r'<span class="hw-flag"[^>]*></span>([A-Z]{2})</span>',section)
        if len(names)!=1 or not copies or country not in regions or country not in visible.lines:
            continue
        name,body=unescape(names[0]),copies[-1]
        if name not in visible.lines or body not in visible.lines or market.conflict(name,body,country):
            continue
        term=d.hit(body,cfg["core"])
        if not term or expansion.reason(dict(publisher=name,body=body),cfg):
            continue
        hits.append(dict(platform=badge.lower(),provider="openadlibrary",publisher=name,
                         body=market.excerpt(body,term,"body"),country=country,source_url=url,
                         matched_term=term,detail_checked=False,reference_only=True,
                         reason="no_unique_ad_id" if platform=="tiktok" else "no_id_or_facebook_placement"))
    return hits


def collect(req,a,cfg,platforms,hints,add,rows):
    if a.catalog_only or a.catalog=="off" or len(rows)>=a.goal:
        return
    def get(host,url):
        return public_cards.download(req,a,host,url)
    if "tiktok" in platforms and lookup.TIK not in req.stopped:
        found=market.attempt(req,"tiktok",TAP,"public_index",
                             lambda:discover(get(TAP,TOP),cfg)) or []
        for url,name,body in found[:4]:
            if url in hints["tiktok"] or len(rows)>=a.goal or req.count>=req.budget:
                continue
            official,_=lookup.top_ads(req,a,cfg["core"],[url])
            for item in official:
                # Attribution and caption must independently agree with the original page.
                if (d.norm(item["publisher"])==d.norm(name) and d.norm(item["body"])==d.norm(body)
                        and not market.conflict(name,body,a.country)):
                    item.update(detail_checked=True,country_basis="region",
                                provider="tiktok_top_ads",discovered_via=TAP)
                    add(item)
    for p in platforms:
        if len(rows)>=a.goal or req.count>=req.budget:
            return
        result=market.attempt(req,p,OAL,"public_list",
            lambda:leads(get(OAL,directory_url(p)),p,a.country,cfg)) or []
        for item in result:
            if not any(old.get("body") and expansion.identity(item)==expansion.identity(old)
                       for old in rows+a.other_leads):
                a.other_leads.append(item)
