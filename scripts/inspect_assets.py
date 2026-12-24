#!/usr/bin/env python3
"""Plan or prepare a bounded sample. A saved file never counts as a review."""
from collections import Counter, defaultdict, deque
from datetime import datetime,timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit,urljoin
from urllib.request import getproxies
import egress
import argparse
import hashlib
import json
import http.client
import ipaddress
import re
import socket
import ssl
import sys
import time

import evidence
import normalize_ads as n
import research
import extract_frames

LIMITS={"image":12_000_000,"video":80_000_000,"landing":2_000_000}
def sha(path):
    with path.open("rb") as stream:
        return hashlib.sha256(stream.read()).hexdigest()

def inside(root,rel):
    if not isinstance(rel,str) or Path(rel).is_absolute():
        raise ValueError("relative file required")
    p=(root/rel).resolve()
    if not p.is_relative_to(root.resolve()) or not p.is_file():
        raise ValueError("unavailable or outside approved directory")
    return p

def endpoint(url,proxy_hosts=()):
    p=urlsplit(url)
    if (p.scheme!="https" or not p.hostname or p.port not in (443,None)
            or "@" in p.netloc or "\\" in url or not url.isascii() or re.search(r"[\x00-\x20\x7f]",url)):
        raise ValueError("only public HTTPS")
    if proxy_hosts:
        # An approved egress proxy performs DNS and public-address enforcement.
        # Trust only exact public DNS names selected by the operator, including redirects.
        h=p.hostname
        if (h not in proxy_hosts or not re.fullmatch(r"(?:[a-z0-9][a-z0-9-]*\.)+[a-z]{2,63}",h)
                or h.endswith((".internal",".local",".localhost",".home",".lan",".test",".invalid"))):
            raise ValueError("unapproved proxy destination")
        return p,None
    addresses=socket.getaddrinfo(p.hostname,443,type=socket.SOCK_STREAM)
    for a in addresses:
        address=ipaddress.ip_address(a[4][0])
        if (not address.is_global or address.is_multicast or address.is_reserved or
                (address.version==6 and (address.sixtofour or address.teredo or
                 address.ipv4_mapped or address in ipaddress.ip_network("64:ff9b::/96")))):
            raise ValueError("not a public destination")
    return p,addresses[0][4][0]

def lookup_route(host,requested=False):
    return egress.select(host,requested).kind


def proxy_options(proxy):
    return {"market_route":proxy} if isinstance(proxy,egress.Route) else {}


class TemporaryDetailError(ValueError):
    """A single upstream error without a rate limit, challenge or retry instruction."""


def fetch(url,kind,proxy_hosts=(),origin=None,*,market_route=None):
    if kind=="benchmark":
        import public_cards
        if origin!=public_cards.EU or url!=public_cards.BENCH:
            raise ValueError("Unexpected benchmark")
    advertisers=kind=="advertiser_index"
    if advertisers and (origin!="mediaadslibrary.com" or url!="https://mediaadslibrary.com/sitemaps/advertisers-1.xml"):
        raise ValueError("Unexpected advertiser index")
    index=kind=="public_index"
    if index and (origin!="www.pipiads.com" or not re.fullmatch(r"https://www[.]pipiads[.]com/sitemap_examples_[0-9]{1,2}[.]xml",url)):
        raise ValueError("Unexpected index")
    cap=128_000 if kind=="benchmark" else 8_000_000 if advertisers else 3_000_000 if index else LIMITS[kind]
    search=origin in {"www.adsrepository.com","mediaadslibrary.com"}
    deadline=time.monotonic()+45
    for _ in range(4):
        p,ip=endpoint(url,proxy_hosts)
        if origin and p.hostname!=origin:
            raise ValueError("unexpected redirect")
        context=ssl.create_default_context()
        if market_route is not None:
            if proxy_hosts!=(p.hostname,) or p.hostname!=origin or origin not in egress.HOSTS:
                raise ValueError("Unexpected public host")
            destination=endpoint(url)[1] if market_route.protocol=="socks5" else None
            c=egress.PublicConnection(origin,market_route,40 if search else 15,context,destination)
        elif proxy_hosts:
            proxy=urlsplit(getproxies().get("https",""))
            if proxy.scheme!="http" or not proxy.hostname or "@" in proxy.netloc or proxy.path not in ("","/"):
                raise ValueError("trusted HTTP CONNECT proxy required in HTTPS_PROXY")
            c=http.client.HTTPSConnection(proxy.hostname,proxy.port or 80,timeout=40 if search else 25 if index else 15,context=context)
            c.set_tunnel(p.hostname,443)
        else:
            c=http.client.HTTPSConnection(p.hostname,timeout=40 if search else 25 if index else 10,context=context)
            c._create_connection=lambda *args,**kwargs:socket.create_connection((ip,443),timeout=10)
        try:
            c.request("GET",(p.path or "/")+("?"+p.query if p.query else ""),
                      headers={"User-Agent":"AdReview/3.11","Accept-Encoding":"identity"})
            resp=c.getresponse()
            if resp.status in (301,302,303,307,308) and resp.getheader("Location"):
                if origin=="www.facebook.com":
                    raise ValueError("Official detail not visible")
                url=urljoin(url,resp.getheader("Location"))
                continue
            if (origin=="www.adsrepository.com" and resp.status in (502,503,504) and
                    not any(resp.getheader(k) is not None for k in ("Retry-After","cf-mitigated","WWW-Authenticate","X-RateLimit-Remaining"))):
                body=resp.read(4096).lower()
                if not re.search(b"captcha|rate.limit|too many|access denied|challenge|forbidden|blocked|try again later|verify you|unusual traffic",body):
                    raise TemporaryDetailError("HTTP "+str(resp.status))
            if resp.status!=200:
                raise ValueError("HTTP "+str(resp.status))
            ct=resp.headers.get_content_type()
            if kind=="benchmark":
                if ct not in ("text/plain","application/json","application/x-ndjson","application/octet-stream"):
                    raise ValueError("Expected a public JSON lines file")
            elif index or advertisers:
                if ct not in ("application/xml","text/xml"):
                    raise ValueError("Unexpected index type")
            elif not (ct in ("text/html","text/plain","application/xhtml+xml") if kind=="landing"
                    else ct.startswith(kind+"/") or ct=="application/octet-stream"):
                raise ValueError("content type mismatch")
            if int(resp.getheader("Content-Length","0"))>cap:
                raise ValueError("too large")
            buf=bytearray()
            while len(buf)<=cap and time.monotonic()<deadline:
                piece=resp.read1(min(65536,cap-len(buf)+1))
                if not piece:
                    return bytes(buf),n.clean_url(url)
                buf.extend(piece)
            raise ValueError("transfer limit")
        finally:
            c.close()
    raise ValueError("redirect limit")

class Visible(HTMLParser):
    skip={"style","script","template","noscript","svg","head"}
    def __init__(self,url):
        super().__init__()
        self.url=url
        self.stack=[]
        self.parts=[]
        self.lines=[]
        self.actions=[]
        self.active=[]
        self.controls=0
        self.lang=""
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=="html":
            self.lang=attrs.get("lang","")
        hidden=bool(self.stack or tag in self.skip or "hidden" in attrs or attrs.get("aria-hidden")=="true" or
                    re.search(r"display\s*:\s*none|visibility\s*:\s*hidden",attrs.get("style") or "",re.I))
        if not hidden and (tag in ("textarea","select") or (tag=="input" and
                (attrs.get("type") or "text").lower() not in ("hidden","submit","reset","button","image"))):
            self.controls+=1
        if tag in ("img","input","meta","link","br","hr","source","area","param","base","wbr","embed","col","track"):
            return
        if hidden:
            self.stack.append(tag)
        elif tag in ("a","form","button"):
            target=attrs.get("href") or attrs.get("action") or attrs.get("formaction")
            action=dict(tag=tag,to=n.clean_url(urljoin(self.url,target)) if target else "",label="")
            self.actions.append(action)
            self.active.append(action)
    def handle_endtag(self,tag):
        if not self.stack and self.active and self.active[-1]["tag"]==tag:
            self.active.pop()
        if self.stack and self.stack[-1]==tag:
            self.stack.pop()
    def handle_data(self,data):
        if not self.stack:
            if self.active and self.active[-1]["tag"]!="form":
                a=self.active[-1]
                a["label"]=" ".join((a["label"]+" "+data).split())[:120]
            self.parts.extend(data.split())
            if data.strip():
                self.lines.append(data.strip())

def sample(rows,local,limit,refs=None,top_ads=False):
    chosen=[]
    known=set()
    for kind,attr in zip(LIMITS,("images","videos","destinations")):
        buckets=defaultdict(deque)
        for r in sorted(rows,key=lambda a:(not a["target"],not research.active_ok(a),a["ad_key"])):
            ref=evidence.code(r)
            if not r["target"] or (refs and ref not in refs) or (ref,kind) in known:
                continue
            mapping=local.get(ref,{})
            urls=[u for u in r[attr] if n.clean_url(u)]
            linked=(top_ads and not urls and not mapping.get(kind) and kind in ("image","video")
                    and r["source_type"]=="top_ads" and r["platform"]=="tiktok" and r.get("checked"))
            if not linked and not urls and not mapping.get(kind):
                continue
            known.add((ref,kind))
            url=next(iter(urls),"")
            bucket=(r["brand_cluster"],r["segment"] or r["seller"])
            buckets[bucket].append(dict(key=ref+"-"+kind,ref=ref,kind=kind,url=url,
                **({"role":"video_cover" if kind=="image" else "ad_video"} if linked else {}),
                brand=r["brand_cluster"],id=r["id"],segment=r["segment"],origin=r["origin"],row=r["row"]))
        for _ in range(limit):
            if not buckets:
                break
            k=next(iter(buckets))
            q=buckets.pop(k)
            chosen.append(q.popleft())
            if q:
                buckets[k]=q
    return chosen

def save_item(out,item,buf,final_url):
    key,kind=item["key"],item["kind"]
    if not buf or len(buf)>LIMITS[kind]:
        raise ValueError("missing or too large")
    paths=[]
    if kind=="landing":
        if not n.clean_url(final_url):
            raise ValueError("missing page address")
        parser=Visible(final_url)
        parser.feed(buf.decode("utf-8-sig","replace"))
        text=" ".join(parser.parts)
        if len(text)<12 or re.search(r"verify you are human|captcha|access denied|just a moment|登录后继续",text[:350],re.I):
            raise ValueError("blocked or insufficient text")
        path=out/(key+".json")
        n.write_json(path,dict(text=text,actions=parser.actions[:100],language=parser.lang,control_count=parser.controls))
        paths=[path]
        item.update(page=path.name,final_url=final_url)
    elif kind=="image":
        ext=next((s for magic,s in [(b"\xff\xd8\xff",".jpg"),(b"\x89PNG\r\n\x1a\n",".png"),
             (b"GIF8",".gif")] if buf.startswith(magic)),None)
        if buf.startswith(b"RIFF") and buf[8:12]==b"WEBP":
            ext=".webp"
        if not ext or len(buf)<32:
            raise ValueError("unsupported image")
        path=out/(key+ext)
        path.write_bytes(buf)
        paths=[path]
    else:
        if buf[4:8]!=b"ftyp" and not buf.startswith(b"\x1aE\xdf\xa3"):
            raise ValueError("expected MP4 or WebM")
        path=out/(key+(".mp4" if buf[4:8]==b"ftyp" else ".webm"))
        path.write_bytes(buf)
        folder=out/key
        extract_frames.extract(path,folder,audio=True)
        info=research.read(folder/"manifest.json")
        paths=[path]+sorted(folder.iterdir())
        item.update(times=[f["requested_second"] for f in info["frames"]],duration=info["duration"],
                    audio_present=info["audio_present"],audio=bool(info["local_audio"]))
        if not item["times"]:
            raise ValueError("no frames")
    item["files"]={p.relative_to(out).as_posix():sha(p) for p in paths}
    item["status"]="prepared"

def prepare(run,out,local=None,online=False,state=None,limit=3,refs=None,proxy_hosts=(),top_ads=False):
    if top_ads and not online:
        raise ValueError("--top-ads requires --fetch")
    if not 1<=limit<=20:
        raise ValueError("Use 1 to 20 per type")
    snap=research.read(run/"snapshot.json")
    rows=snap["observations"]
    mapping=research.read(local) if local else {}
    if not isinstance(mapping,dict) or not set(mapping).union(refs or [])<={evidence.code(r) for r in rows if r["target"]}:
        raise ValueError("Select only reviewed references from this run")
    urls={}
    if state:
        data=research.read(state)
        # New exports use LF. Accept the exact legacy Windows rendering as well.
        public = json.dumps(data["public"], ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")
        inputs = {f["sha256"] for f in snap["inputs"]}
        if (hashlib.sha256(public).hexdigest() not in inputs and
                hashlib.sha256(public.replace(b"\n", b"\r\n")).hexdigest() not in inputs):
            raise ValueError("Private state does not match a public export")
        urls=data["urls"]
    items=sample(rows,mapping,limit,refs,top_ads)
    indexed={(r["origin"],r["row"]):r for r in rows}
    # Only in memory, no temporary CDN URLs in either manifest or snapshot.
    players={}
    out.mkdir(parents=True,exist_ok=False)
    template=[]
    blocked=set()
    for item in items:
        kind,ref,url=item["kind"],item["ref"],item["url"]
        item.update(status="planned")
        entry=mapping.get(ref,{})
        host=""
        try:
            now=datetime.now(timezone.utc).isoformat()
            if entry.get(kind):
                path=inside(local.parent,entry[kind])
                if path.stat().st_size>LIMITS[kind]:
                    raise ValueError("too large")
                buf=path.read_bytes()
                final=n.clean_url(entry.get("url") or url) if kind=="landing" else url
                if kind=="landing":
                    now=entry.get("visited_at","")
                    if not isinstance(now,str) or not now or not datetime.fromisoformat(now.replace("Z","+00:00")).tzinfo:
                        raise ValueError("require a timestamp with timezone")
                if kind=="landing" and (not n.clean_url(final) or (url and final!=url and not real(entry.get("redirect_note"),6))):
                    raise ValueError("Describe redirect")
                item.update(method="local")
            elif online and (url or item.get("role")):
                if item.get("role"):
                    from sources import public_card
                    row=indexed[item["origin"],item["row"]]
                    host="ads.tiktok.com"
                    if host in blocked or (proxy_hosts and host not in proxy_hosts):
                        raise ValueError("unapproved player host")
                    if ref not in players:
                        players[ref]={}
                        media={}
                        card=public_card(row["source_url"],bool(proxy_hosts),media)
                        if card["id"]!=row["id"] or card["publisher"]!=row["publisher"] or card["body"]!=row["body"]:
                            raise ValueError("detail changed")
                        players[ref]=media
                    target=players[ref][kind]
                else:
                    target=urls.get(url,url)
                    if n.clean_url(target)!=url:
                        raise ValueError("unverified media URL")
                host=urlsplit(target).hostname
                if host in blocked:
                    raise ValueError("network blocked")
                item.update(method="https")
                if item.get("role"):
                    buf,final=fetch(target,kind,proxy_hosts,origin=host)
                else:
                    buf,final=fetch(target,kind,proxy_hosts) if proxy_hosts else fetch(target,kind)
                time.sleep(.25)
            else:
                continue
            item.update(accessed=now)
            save_item(out,item,buf,final)
            review=dict(key=item["key"],reviewer="",observation="")
            if kind=="landing":
                review.update(quote="",first_screen="",action="",destination="")
            if kind=="video":
                review.update(frame_times=[],listen=[],heard="")
            template.append(review)
        except (ValueError,OSError,http.client.HTTPException,KeyError,TypeError,IndexError) as exc:
            reason=re.fullmatch(r"HTTP \d{3}",str(exc))
            if str(exc) in ("HTTP 403","HTTP 429","HTTP 401"):
                blocked.add(host)
            item.update(status="failed",error=str(exc) if reason else "unavailable, restricted, invalid or unsupported")
    n.write_json(out/"captures.json",dict(snapshot=sha(run/"snapshot.json"),items=items))
    n.write_json(out/"review-template.json",template)
    print(dict(Counter(x["status"] for x in items)),"reviews 0")
    return 2 if not items or any(i["status"]=="failed" for i in items) else 0

def real(v,length=3):
    return isinstance(v,str) and len(research.fold(v))>=length and not re.search(
        r"(?:^(?:无|无内容|待完善|略|xxx|abc|none|填入内容|未提供|没有|省略|同上)$|^待[填核补定](?:实|充|写|认)?$|^未[核看访听](?:实|证|问)?$|占位|请填写|示例|随便|\b(?:unknown|todo|tbd|null|n/?a|placeholder|test)\b|^(.)\1+$)",v.strip(),re.I)

def reviews(run,folder,path):
    manifest=research.read(folder/"captures.json")
    if manifest["snapshot"]!=sha(run/"snapshot.json"):
        raise ValueError("Captures belong to a different analysis")
    prepared={x["key"]:x for x in manifest["items"] if x["status"]=="prepared"}
    valid={}
    for review in research.read(path):
        key=review["key"]
        if key not in prepared or key in valid:
            raise ValueError("Duplicate or missing capture "+key)
        if not review.get("reviewer") and not review.get("observation"):
            continue
        item=prepared[key]
        files=item["files"]
        kind=item["kind"]
        if (not files or item.get("method") not in ("https","local") or not item.get("accessed") or not real(review.get("reviewer"),1) or not real(review.get("observation"),6)
                or not all(sha(inside(folder,k))==v for k,v in files.items())):
            raise ValueError("Unverified files or observation "+key)
        if kind=="image" and not any(k.startswith(key+".") and k.endswith((".png",".jpg",".webp",".gif")) for k in files):
            raise ValueError("Missing local image")
        if kind=="video":
            info=research.read(inside(folder,key+"/manifest.json"))
            if (key+"/manifest.json" not in files or not all(key+"/"+f["file"] in files for f in info["frames"])
                    or item["times"]!=[f["requested_second"] for f in info["frames"]]):
                raise ValueError("Video frames do not match capture")
            times=review["frame_times"]
            if (not isinstance(times,list) or len(set(times))<2 or any(type(t) not in (int,float) for t in times)
                    or not set(times)<=set(item["times"])):
                raise ValueError("Review at least two recorded frame times "+key)
            if item["audio_present"]!=info["audio_present"] or item["audio"]!=bool(info["local_audio"]):
                raise ValueError("Audio flags changed "+key)
            if item["audio"] and (key+"/speech.wav" not in files or not item["audio_present"]):
                raise ValueError("Missing audio "+key)
            if item.get("asr"):
                draft=research.read(inside(folder,item["asr"]))
                if (item["asr"] not in files or draft["ref"]!=item["ref"]
                        or draft["audio_sha256"]!=files[key+"/speech.wav"]):
                    raise ValueError("Transcript does not match audio "+key)
            span=review.get("listen")
            if span or review.get("heard"):
                if (not item["audio"] or not isinstance(span,list) or len(span)!=2 or
                    not all(type(t) in (int,float) for t in span) or not 0<=span[0]<span[1]<=min(180,item["duration"])
                    or not real(review.get("heard"))):
                    raise ValueError("Invalid listening evidence "+key)
        if kind=="landing":
            if (item["page"] not in files or not n.clean_url(item["final_url"]) or not
                    datetime.fromisoformat(item["accessed"].replace("Z","+00:00")).tzinfo):
                raise ValueError("Missing saved page")
            text=research.read(inside(folder,item["page"]))["text"]
            if not all(real(review.get(k),2) for k in ("quote","first_screen","action","destination")) or review["quote"] not in text:
                raise ValueError("Supply exact page text, first screen, action and destination "+key)
        valid[key]=(item,review)
    counts=Counter("cover" if i.get("role")=="video_cover" else i["kind"] for i in prepared.values())
    counts["downloaded"]=sum(i.get("method")=="https" and i["kind"]!="landing" for i in prepared.values())
    counts["local"]=sum(i.get("method")=="local" and i["kind"]!="landing" for i in prepared.values())
    counts["frames"]=sum(len(i.get("times",[])) for i in prepared.values())
    counts["failed"]=sum(i.get("status")=="failed" for i in manifest["items"])
    return counts,list(valid.values())

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("run","out","local","state"):
        p.add_argument("--"+name,type=Path,required=name in ("run","out"))
    p.add_argument("--limit",type=int,default=3,help="sample per kind")
    p.add_argument("--refs",nargs="+")
    p.add_argument("--proxy-host",action="append",default=[],help="explicit host via trusted public-only HTTPS_PROXY")
    p.add_argument("--top-ads",action="store_true",help="also prepare the public video and cover of a checked TikTok detail")
    p.add_argument("--fetch",action="store_true",help="authorize bounded public HTTPS downloads")
    a=p.parse_args()
    try:
        return prepare(a.run,a.out,a.local,a.fetch,a.state,a.limit,a.refs,a.proxy_host,a.top_ads)
    except (ValueError,OSError,KeyError,TypeError,AttributeError) as err:
        print("Check source or mapping:",err,file=sys.stderr)
        return 1

if __name__=="__main__":
    sys.exit(main())

