"""Check public host-discovered links. A matching ID alone never proves a market."""
import re
from urllib.parse import urlsplit, parse_qs

import catalogues as c
import discover as d
import expansion
import inspect_assets as net
import market
import normalize_ads as n
import research

FB="www.facebook.com"
SP_PATH=r"/([a-z0-9][a-z0-9-]{0,98}[a-z0-9])-ads(?:/ad/([0-9]{6,25}))?"
META_PROVIDERS=("sprites_detail","meta_public")


def canonical(url,official=False):
    p=urlsplit(url)
    if p.scheme!="https" or any(k in url for k in ("\\","\n","\r","\t")):
        return ""
    if p.netloc in (FB,"facebook.com") and p.path in ("/ads/library","/ads/library/"):
        ids=parse_qs(p.query,keep_blank_values=True).get("id",[])
        if len(ids)==1 and re.fullmatch("[0-9]{6,25}",ids[0]):
            return d.FB+"?id="+ids[0]
    if not official and p.netloc in (c.SP,"sprites.ai") and re.fullmatch(SP_PATH+"/?",p.path):
        return "https://"+c.SP+p.path.rstrip("/")
    return ""


def after(lines,label):
    if lines.count(label)!=1 or lines[-1]==label:
        raise ValueError("Ambiguous ad field")
    return lines[lines.index(label)+1]


def sprite(raw,url):
    """Visible single-ad publisher and caption, bound to the path and actual Meta link."""
    page=market.visible(raw,url)
    lines=page.lines
    aid=d.ident(url.rsplit("/",1)[1])
    links=[a for a in page.actions if a["tag"]=="a" and canonical(a["to"],True)]
    if (after(lines,"Meta Ad Library ID")!=aid or len(links)!=1 or
            canonical(links[0]["to"],True)!=d.FB+"?id="+aid or
            links[0]["label"]!=aid or lines.count("Ad "+aid)!=1):
        raise ValueError("Missing Meta backlink")
    name=after(lines,"Advertiser")
    body=after(lines,"Sponsored")
    pos=lines.index("Sponsored")
    if "What the ad says" in lines:
        block=lines[lines.index("What the ad says")+1:][:12]
        if not any(d.norm(body)==d.norm(s.strip("“”")) for s in block):
            raise ValueError("Attribution mismatch")
    if (pos<1 or pos>=lines.index("Advertiser") or lines[pos-1]!=name
            or not after(lines,"Source").startswith("Meta Ad Library")
            or not re.search(r"\b(?:Facebook|Instagram)\b",after(lines,"Format"))
            or not market.plain(name) or len(name)>180 or not market.plain(body)
            or body in ("…See more","Shop now","Learn more","Sponsored")):
        raise ValueError("Attribution mismatch")
    return aid,name,body


def direct(raw,url):
    # A JS shell, search listing, login or related cards are not a detail.
    page=c.visible(raw,url)
    aid=d.ident(url.rsplit("=",1)[1])
    lines=page.lines
    labels=[s for s in lines if s.startswith("Library ID:")]
    if (any(s.casefold() in ("log in to continue","verify you are human","captcha","access denied") for s in lines)
            or lines.count("Ad Details")!=1 or labels!=["Library ID: "+aid]*2
            or lines.count("Sponsored")!=1):
        raise ValueError("No visible Meta detail")
    i=lines.index("Sponsored")
    if (i<3 or lines.index("Ad Details")>=lines.index(labels[0]) or lines.index(labels[0])>=i-1
            or lines[i+1:i+3]!=[labels[1],"Open Dropdown"] or len(lines)<=i+3):
        raise ValueError("Attribution mismatch")
    brand,body=lines[i-1],lines[i+3]
    if (not market.plain(brand) or len(brand)>180 or not market.plain(body)
            or re.match(r"(?i)^(?:about the advertiser|this ad has|shop now$|learn more$|see more$|close$|https?://)",body)):
        raise ValueError("Attribution mismatch")
    return aid,brand,body


def capture(path,urls,cc,cfg):
    """Optional host-visible official dialog in the existing find --browser format."""
    if not path:
        return {}
    if not path.is_file() or path.stat().st_size>250000:
        raise ValueError("Expected a small JSON list of visible dialogs")
    records=research.read(path)
    if not isinstance(records,list) or not 1<=len(records)<=8:
        raise ValueError("Expected 1..8 host dialogs")
    out={}
    for i,data in enumerate(records):
        try:
            if (data.get("platform")!="facebook" or
                    not isinstance(data.get("text"),str) or len(data["text"])>20000):
                raise ValueError
            ad=d.browser_row(data,cfg["terms"],cc)
            key=ad["id"]
            if (ad["source_url"] not in urls or key in out or expansion.reason(ad,cfg)
                    or not market.match(ad["body"],ad["publisher"],cfg["terms"])):
                raise ValueError
            out[key]=(ad["publisher"],ad["body"])
        except d.ERRORS:
            raise ValueError(f"host-evidence[{i}]: verify official link ID, country, platform, keyword and visible ad dialog") from None
    return out


def load(req,url):
    host=urlsplit(url).netloc
    if canonical(url)!=url:
        raise ValueError("Unexpected host link")
    route=req.proxy(host,req.request_proxy)
    data,final=net.fetch(url,"landing",(host,) if route else (),origin=host,**net.proxy_options(route))
    if final!=url:
        raise ValueError("Changed link")
    raw=data.decode("utf8")
    if host==FB:
        return direct(raw,url)
    return sprite(raw,url)


def valid_idea(r):
    url=r.get("source_url","")
    aid=r.get("archive_id","")
    provider=r["provider"]
    return bool(isinstance(aid,str) and re.fullmatch("[0-9]{6,25}",aid)
            and url and canonical(url)==url and r.get("official_url")==d.FB+"?id="+aid
            and ((provider=="sprites_detail" and url.startswith("https://"+c.SP+"/") and url.endswith("/ad/"+aid))
                 or (provider=="meta_public" and url==r["official_url"])))


def collect(req,a,cfg,urls,dialogs,ideas,rows):
    """Group by ID, quarantine conflicts and keep unverified links outside the count."""
    import lookup
    reports=[]
    records={}
    for url in urls:
        report=dict(url=url,result="not_checked")
        reports.append(report)
        if a.offline:
            continue
        host=urlsplit(url).netloc
        if host==c.SP and "/ad/" not in url:
            start=req.count
            label=re.fullmatch(SP_PATH,urlsplit(url).path)[1]
            found=c.gallery(req,host,label,cfg["terms"])
            if req.count==start:
                continue
            report.update(result="gallery" if req.log[-1]["result"]=="read" else "unavailable")
            for idea in found:
                if not expansion.reason(idea,cfg) and all(expansion.identity(idea)!=expansion.identity(x) for x in ideas):
                    ideas.append(idea)
            continue
        aid=url.split("=")[-1] if host==FB else url.rsplit("/",1)[1]
        report["archive_id"]=aid
        if host==FB and aid in dialogs:
            entry=(aid,*dialogs[aid])
            report["basis"]="host_dialog"
        else:
            start=req.count
            entry=req.get("facebook" if host==FB else "meta",host,"host_link",lambda:load(req,url))
            if not entry:
                if req.count>start:
                    report["result"]="unverified"
                continue
        report["result"]="read"
        records.setdefault(aid,[]).append((report,*entry[1:]))
    for aid,group in records.items():
        if len({(d.norm(name),d.norm(body)) for _,name,body in group})!=1:
            for r,_,_ in group:
                r["result"]="conflict"
            continue
        report,name,body=group[0]
        match=market.match(body,name,cfg["terms"])
        if not match or expansion.reason(dict(body=body,publisher=name),cfg):
            for r,_,_ in group:
                r["result"]="not_relevant"
            continue
        official=d.FB+"?id="+aid
        if aid in dialogs:
            row=market.row("facebook","meta_dialog",aid,official,name,body,a.country,
                           "host_filter",cfg["terms"])
            if row:
                rows.append(row)
                for r,_,_ in group:
                    r["result"]="host_candidate"
            continue
        term,field=match
        url=next((r["url"] for r,_,_ in group if r["url"]==official),report["url"])
        idea=lookup.reference("meta","meta_public" if url==official else "sprites_detail",
                url,name,market.excerpt(body,term,field),archive_id=aid,official_url=official,
                source_kind="single_detail",matched_term=term,matched_in=field)
        if idea["body"] and valid_idea(idea):
            if not any(expansion.identity(x)==expansion.identity(idea) for x in ideas):
                ideas.append(idea)
            for r,_,_ in group:
                r["result"]="creative_only"
    return reports
