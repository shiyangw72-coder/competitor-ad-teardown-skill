"""Extra public references. A gallery is never country or placement proof."""
import re
from urllib.parse import urlsplit

import discover as d
import inspect_assets as net
import market
import normalize_ads as n

SP = "www.sprites.ai"
WS = "whatscales.io"


def address(host, label):
    slug = market.slug(label)
    if len(slug) < 2 or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,98}[a-z0-9]",slug):
        return ""
    if host == SP:
        return "https://"+SP+"/"+slug+"-ads"
    if host == WS:
        return "https://"+WS+"/brands/"+slug
    raise ValueError("Unexpected gallery")


def visible(html,url):
    v=net.Visible(url)
    v.feed(html)
    return v


def text_field(html,tag,cls,url):
    blocks=re.findall(r'<'+tag+r'\b[^>]*\bclass="'+cls+r'"[^>]*>(.*?)</'+tag+'>',html,re.S)
    return visible(blocks[0],url).lines if len(blocks)==1 else []


def parse(raw,host,label,terms):
    """Read visible card fields only, never markup payloads or editorial annotations."""
    import lookup
    url=address(host,label)
    page=market.visible(raw,url)
    if not url or not re.search(r"Meta(?:'s)? Ad Library", " ".join(page.lines),re.I):
        raise ValueError("Not an advertising page")
    known=set()
    cards=[]
    for pos,block in enumerate(re.findall(r"<article\b[^>]*>(.*?)</article>",raw,re.S)[:80],1):
        v=visible(block,url)
        lines=v.lines
        if len(lines)<4:
            continue
        extra={}
        if host==SP:
            if lines[1]!="Sponsored" or lines.count("Sponsored")!=1:
                continue
            brand,body=lines[0],lines[2]
            # Bind the byline, ad text and product label to one visible article.
            if not re.search(r"<p\b[^>]*\bwhitespace-pre-line\b",block):
                continue
            captions=[visible(x,url).lines for x in re.findall(
                r'<p\b[^>]*\bwhitespace-pre-line\b[^>]*>(.*?)</p>',block,re.S)]
            if not any(c and c[0]==body for c in captions):
                continue
            title=next((lines[i+1] for i,line in enumerate(lines[:-1])
                        if re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,16}",line,re.I)), "")
            if title in ("Shop now","Learn more","Sign up","Buy now","…See more"):
                title=""
        else:
            names=text_field(block,"span","brand",url)
            copy=text_field(block,"p","copy",url)
            ids=[a["to"] for a in v.actions if re.fullmatch(
                r"https://www\.facebook\.com/ads/library/\?id=[0-9]{6,25}",a["to"])]
            if len(names)!=1 or not copy or len(ids)!=1 or not any("See in Ad Library" in l for l in lines):
                continue
            brand=names[0]
            if not any(d.norm(line)==d.norm(brand+" ads") or d.norm(line).startswith(d.norm(brand+" ads:"))
                       for line in page.lines):
                continue
            title,body=(copy[0],copy[1]) if len(copy)>1 else ("",copy[0])
            extra["official_url"]=ids[0]
        if not (market.plain(brand) and len(brand)<=150 and market.plain(body)
                and all(x in page.lines and x in lines for x in (brand,body))):
            continue
        field,word=next(((k,d.hit(s,terms)) for k,s in (("body",body),("title",title),("publisher",brand))
                         if d.hit(s,terms)),("",None))
        if not word:
            continue
        key=(d.norm(brand),d.norm(body))
        if key in known:
            continue
        known.add(key)
        item=lookup.reference("meta","sprites" if host==SP else "whatscales",url,brand,body,
              title=n.excerpt(title) if title else "", source_kind="gallery", position=pos,
              matched_term=word,matched_in=field,**extra)
        if field=="body":
            item["body"]=market.excerpt(body,word,field)
        if item["body"] and d.hit(item[field],[word]):
            cards.append(item)
    # Show different publishers before variants.
    first={}
    for r in cards:
        first.setdefault(d.norm(r["publisher"]),r)
    return (list(first.values())+[r for r in cards if r not in first.values()])[:8]


def gallery(req,host,label,terms):
    url=address(host,label)
    if not url:
        return []
    def load():
        proxy=req.proxy(host,req.request_proxy)
        content,final=net.fetch(url,"landing",(host,) if proxy else (),origin=host,**net.proxy_options(proxy))
        if final!=url:
            raise ValueError("Changed gallery URL")
        return parse(content.decode("utf8"),host,label,terms)
    return market.attempt(req,"meta",host,"gallery",load) or []


def tiktok(req,a,terms,hints):
    """One historical slice and one public list, without granting market status."""
    import lookup
    def download(url,index=False):
        host=urlsplit(url).hostname
        route=req.proxy(host,a.proxy)
        content,final=net.fetch(url,"public_index" if index else "landing",
                    (host,) if route else (),origin=host,**net.proxy_options(route))
        if final!=url:
            raise ValueError("Changed archive address")
        return content.decode("utf8")
    items=[]
    feed=lookup.SOCIAL+"tiktok"
    rows=market.attempt(req,"tiktok",lookup.FEED,"public_list",
        lambda:lookup.public_samples(download(feed),feed,"tiktok",terms)) or []
    items.extend(rows[:3])
    urls=hints["pipiads"]
    if not urls:
        path=lookup.PP+f"sitemap_examples_{a.index}.xml"
        urls=market.attempt(req,"tiktok",lookup.PIPI,"public_index",
              lambda:lookup.archive_index(download(path,True),terms)) or []
    batch=bool(getattr(a,"goal",None))
    for url in urls[:2 if batch else 1]:
        if not batch:
            row=market.attempt(req,"tiktok",lookup.PIPI,"advertiser_archive",
                lambda:lookup.pipi_detail(download(url),url,terms))
            if row:
                items.append(row)
            continue
        import expansion
        hits=market.attempt(req,"tiktok",lookup.PIPI,"advertiser_archive",
            lambda:list(lookup.pipi_records(download(url),url,terms))) or []
        for row in hits:
            if a.country in row.get("card_regions",[]):
                if (expansion.reason(row,a.lookup_plan) or
                        not d.hit(row["body"]+" "+row["publisher"],a.lookup_plan["core"])):
                    continue
                row.update(country=a.country,country_basis="archive_card",detail_checked=False)
                if not any(expansion.identity(r)==expansion.identity(row) for r in a.other_leads if r.get("body")):
                    a.other_leads.append(row)
            elif not any(i["source_url"]==url for i in items):
                items.append(row)
    return items


def directory(req,terms):
    """Use actual visible brand links, not guesses built from an unrelated shop name."""
    url="https://"+WS+"/brands"
    def load():
        route=req.proxy(WS,req.request_proxy)
        raw,final=net.fetch(url,"landing",(WS,) if route else (),origin=WS,**net.proxy_options(route))
        if final!=url:
            raise ValueError("Changed directory URL")
        page=market.visible(raw.decode("utf8"),url)
        names=[]
        for action in page.actions:
            if action.get("tag")!="a" or not action.get("label"):
                continue
            path=re.fullmatch(re.escape(url)+r"/([a-z0-9-]{2,100})",action["to"])
            if path and (d.hit(action["label"],terms) or d.hit(path[1].replace("-"," "),terms)):
                names.append(path[1])
        return list(dict.fromkeys(names))
    return market.attempt(req,"meta",WS,"brand_directory",load) or []
