"""Bounded browser-free lookup. Discovered links are candidates, never evidence."""
from datetime import date
from html import unescape
import json
from pathlib import Path
import re
import time
import sys
from urllib.parse import quote, unquote, urlencode, urlsplit

import egress
import discover as d
import inspect_assets as net
import normalize_ads as n
import sources

PP="https://www.pipiads.com/"
SOCIAL="https://socialpeta.com/en/ad-library/"
CRUSH="trycrush.ai"
TIK="ads.tiktok.com"
PIPI="www.pipiads.com"
FEED="socialpeta.com"
LIMIT=16


def commands(modes):
    review=modes.add_parser("confirm-market",help="select comparable peers after reading NEXT.md")
    review.add_argument("--out",type=Path,required=True)
    review.add_argument("--history",type=Path,help="Index selected public references locally")
    review.add_argument("--keep",type=int,nargs="*",required=True)
    p=modes.add_parser("lookup",help="Search public sources without a browser or API key")
    p.add_argument("--term",action="append",required=True,help="public phrase, up to four aliases")
    p.add_argument("--country",required=True,type=sources.market)
    p.add_argument("--platform",choices=("facebook","tiktok","snapchat","google","linkedin","both","all"),default="both")
    p.add_argument("--official-apis",choices=("auto","on","off"),default="auto",
                   help="Use official public ad library APIs first (Meta EU/GB, TikTok EEA/GB, Snapchat keyless)")
    p.add_argument("--open-dataset",type=Path,
                   help="Optional local JSON/JSONL open dataset with an allowlisted license (CC-BY/MIT/Apache-2.0)")
    p.add_argument("--from-relay",type=Path,
                   help="Resume from a prior relay directory without re-running Channels 1-2 (verifies audit_digest)")
    p.add_argument("--browser-import",type=Path,action="append",
                   help="Relay Channel 3: host-browser visible official Meta/TikTok/Google/LinkedIn cards JSON (repeatable, up to 8 files)")
    p.add_argument("--scavio-approved",action="store_true",
                   help="Relay Channel 4: explicit user approval to call paid Scavio (1 credit/call) only if Channels 1-3 fall short")
    p.add_argument("--scavio-max-credits",type=int,default=0,
                   help="Maximum approved Scavio credits (1..30) when --scavio-approved is set")
    p.add_argument("--links",type=Path,help="optional URLs found by host search, one per line")
    p.add_argument("--links-only",action="store_true",help="Check supplied Facebook, Sprites or TikTok links without new searches")
    p.add_argument("--host-evidence",type=Path,help="Optional visible Facebook dialogs paired with official URLs in --links")
    p.add_argument("--host-tools",nargs="*",choices=("search","read","browser"),default=None,
                   help="available tools reported by the AI host. No browser is launched")
    p.add_argument("--official-only",action="store_true",help="never request a third-party archive")
    p.add_argument("--references-only",action="store_true",help="legacy exploratory mode without market acceptance")
    p.add_argument("--expand",action="store_true",help="Try local aliases, public galleries and brand searches")
    p.add_argument("--recipe",type=Path,help="Local, scenario, brand and product rules (implies --expand)")
    p.add_argument("--follow-up",type=Path,help="Continue a reviewed round without reusing its details")
    p.add_argument("--cache-days",type=int,help="Prefer complete reviewed local history up to 0-30 days old")
    p.add_argument("--history",type=Path,help="Read locally confirmed history separately")
    p.add_argument("--category",choices="skincare beauty haircare fashion shoes jewelry health-supplements fitness home-garden pets baby-kids food-drink electronics automotive travel finance real-estate education gaming entertainment ecommerce-general health-medical software-apps sports-outdoors local-services nonprofit".split(),help="optional extra public Facebook category")
    p.add_argument("--catalog",choices=("auto","retail","games","apps","off"),default="auto",
                   help="Extra public collections for --goal, automatically selected unless specified")
    p.add_argument("--catalog-only",action="store_true",help="Check public collections alone with --goal")
    quota=p.add_mutually_exclusive_group()
    quota.add_argument("--goal",type=int,choices=range(30,101),metavar="30..100",
                       help="verified candidate target across platforms, with bounded pagination")
    quota.add_argument("--limit",type=int,choices=(1,2,3,4),help="max records per platform (quick default 2)")
    p.add_argument("--target-only",action="store_true",help="exclude observed-only and Top Ads region data")
    p.add_argument("--offline",action="store_true",help="prepare searches locally without any traffic")
    p.add_argument("--index",type=int,choices=range(1,37),default=1,metavar="1..36",
                   help="one historical TikTok advertiser index slice per query")
    p.add_argument("--proxy",action="store_true",help="require configured host egress, respecting NO_PROXY")
    p.add_argument("--out",type=Path,required=True)


def pipi_url(url):
    """Only the exact advertiser route is public input. Rebuild it before any fetch."""
    path=urlsplit(url)
    if path.scheme!="https" or path.netloc!=PIPI:
        return ""
    slug=unquote(path.path)
    if (not re.fullmatch(r"/tiktok-ads-examples/[^/?#%\\\x00-\x1f]{1,150}-tiktok-ads-[0-9]{6,25}",slug)
            or ".." in slug):
        return ""
    return PP+quote(slug.lstrip("/"),safe="/-")


def links(path,platforms,official,goal=None):
    import host_links
    result={p:[] for p in ("tiktok","facebook","pipiads","meta")}
    if not path:
        return result
    if not path.is_file() or path.stat().st_size>32768:
        raise ValueError("Expected a small list of public links")
    lines=path.read_text(encoding="utf-8-sig").splitlines()
    limit=100 if goal else 30
    if len(lines)>limit:
        raise ValueError(f"At most {limit} search results")
    errors=[]
    for index,raw in enumerate(lines,1):
        try:
            url=raw.strip()
            if not url:
                continue
            if len(url)>2048 or re.search(r"[\x00-\x20\\]",url):
                raise ValueError("One public detail URL per line")
            u=urlsplit(url)
            clean=u._replace(query="",fragment="").geturl()
            if host_links.canonical(url,official):
                key,value="meta",host_links.canonical(url,official)
            elif url.startswith(d.TK):
                key,value="tiktok",d.top_url(url)
            elif not official and re.fullmatch(re.escape(d.ARCHIVE)+r"ad/[0-9]{6,25}/?",clean):
                key,value="facebook",clean.rstrip("/").split("/")[-1]
            elif not official and pipi_url(clean):
                key,value="pipiads",pipi_url(clean)
            else:
                raise ValueError("Unsupported link. Use only allowed public detail pages")
            if {"pipiads":"tiktok","meta":"facebook"}.get(key,key) not in platforms:
                raise ValueError("Link outside requested platform")
            if value not in result[key]:
                cap=min(goal,100) if goal and key=="tiktok" else 8 if key=="meta" else 4
                if len(result[key])>=cap:
                    raise ValueError(f"At most {cap} distinct links for {key}")
                result[key].append(value)
        except (ValueError,UnicodeError):
            errors.append(f"links line {index}: check HTTPS detail path, supported platform, mode and link cap")
    if errors:
        raise ValueError(f"INVALID_LINKS (Meta 8, TikTok {goal or 4}, other groups 4)\n"+"\n".join(errors))
    return result


def page(url,proxy,index=False):
    host=urlsplit(url).hostname
    if host not in (PIPI,FEED):
        raise ValueError("Unsupported origin")
    buf,final=net.fetch(url,"public_index" if index else "landing",(host,) if proxy else (),origin=host)
    if final!=url:
        raise ValueError("Changed document")
    return buf.decode("utf8","replace")


def archive_index(raw,terms):
    """A sitemap ranks candidate links only. Match human display names across languages."""
    if not raw.rstrip().endswith("</urlset>"):
        raise ValueError("Incomplete index")
    hits={}
    for block in raw.split("<url>")[1:]:
        title=re.search(r"<image:title>([^<]{1,220}) tiktok ads</image:title>",block,re.I)
        loc=re.search(r"<loc>([^<]{1,1024})</loc>",block)
        if not title or not loc:
            continue
        name=unescape(title[1]).strip()
        term=d.hit(name,terms)
        if not term:
            continue
        url=pipi_url(unescape(loc[1]))
        if url:
            hits.setdefault(d.norm(name),(terms.index(term),len(name),url))
    return [x[2] for x in sorted(hits.values())[:2]]


def field(s,tag,style):
    """Read one visible text node from the expected field, never an alt tag or JS object."""
    pattern=r"<"+tag+r'\b[^>]*\bclass="'+re.escape(style)+r'(?: [^"]*)?"[^>]*>([^<]{1,6000})</'+tag+">"
    values=re.findall(pattern,s)
    return unescape(values[0]).strip() if len(values)==1 else ""


def reference(platform,provider,url,brand,body,**extra):
    return dict(platform=platform,provider=provider,source_url=url,publisher=brand,
                body=n.excerpt(body),country="??",source_checked=False,is_active=None,
                source_type="historical",reference_only=True,observed_at=date.today().isoformat(),**extra)


def pipi_records(raw,url,terms):
    if not url or pipi_url(url)!=url:
        raise ValueError("Bad archive URL")
    canon=re.findall(r'<link\s+rel="canonical"\s+href="([^"]+)"',raw)
    headers=re.findall(r"<h2\b[^>]*>\s*([^<]{1,190}?) ads post on tiktok:\s*</h2>",raw,re.I)
    if len(canon)!=1 or pipi_url(canon[0])!=url or len(headers)!=1:
        raise ValueError("Mismatched archive label")
    visible=net.Visible(url)
    visible.feed(raw)
    def compact(s):
        return "".join(c for c in d.norm(s) if c.isalnum())
    heading=compact(unescape(headers[0]))
    slug=compact(unquote(url.rsplit("/",1)[1]).rsplit("-tiktok-ads-",1)[0])
    section=raw.split("ads post on tiktok:",1)[-1].partition("</ul>")[0]
    for index,block in enumerate(section.split('<li class="item-wrap ')[1:21],1):
        item,sep,_=block.partition("</li>")
        name,body=field(item,"p","nickname"),field(item,"p","copy")
        # A localized nickname may append another script. Require the entire nickname
        # to match the canonical slug, as well as its prefix matching the page header.
        person=compact(name)
        same=person==heading or (person==slug and len(heading)>=4 and person.startswith(heading))
        if (not sep or not same or not person or not body or body in ("-","—")
                or body not in visible.lines or name not in visible.lines):
            continue
        caption=d.hit(body,terms)
        match=caption or d.hit(name,terms)
        if not match:
            continue
        # The route identifies an advertiser archive, not an official ad ID.
        cc=field(item,"span","name")
        dates=re.findall(r"<span>\s*([A-Za-z]+ \d{1,2} \d{4}-[A-Za-z]+ \d{1,2} \d{4})\s*</span>",item)
        row=reference("tiktok","pipiads",url,name,body,archive_market=cc if re.fullmatch("[A-Z]{2}",cc) else "??",
                      archive_dates=dates[0] if len(dates)==1 else "",matched_term=match,
                      matched_in="body" if caption else "publisher")
        # Match country inside the same visible card only, not the advertiser summary.
        card=net.Visible(url)
        card.feed("<li "+item+"</li>")
        labels=re.findall(r'<span class="name">([A-Z]{2})</span>',item)
        if (name in card.lines and body in card.lines and row["archive_dates"] in card.lines and
                "Ad Impressions" in card.lines and all(label in card.lines for label in labels)):
            row.update(card_regions=list(dict.fromkeys(labels)),card_index=index)
        yield row


def pipi_detail(raw,url,terms):
    row=next(pipi_records(raw,url,terms),None)
    if row:
        return row
    raise ValueError("No matching, attributed archive copy")


def public_samples(raw,url,platform,terms):
    """A changing public list is weaker than a stable ad page. Keep it separate."""
    label={"facebook":"Facebook","tiktok":"TikTok"}[platform]
    if not url.startswith(SOCIAL+platform):
        raise ValueError("Wrong platform")
    rows=[]
    page_text=net.Visible(url)
    page_text.feed(raw)
    for section in raw.split("<article ")[1:41]:
        card,sep,_=section.partition("</article>")
        if not sep:
            continue
        brand=field(card,"h3","truncate")
        title=field(card,"p","line-clamp-1")
        desc=field(card,"p","line-clamp-3")
        if not brand or not title or brand not in page_text.lines or title not in page_text.lines:
            continue
        text=net.Visible(url)
        text.feed("<article "+card+"</article>")
        if text.lines.count(label)!=1 or label not in page_text.lines or brand not in text.lines:
            continue
        if "Last seen" not in text.lines or "Total score" not in text.lines:
            continue
        idx=text.lines.index("Last seen")
        if idx+1>=len(text.lines) or not re.fullmatch(r"\d{4}/\d{2}/\d{2}",text.lines[idx+1]):
            continue
        reported=text.lines[idx+1].replace("/","-")
        if not n.parse_date(reported) or n.parse_date(reported)>date.today():
            continue
        body=desc if desc and desc in text.lines and desc in page_text.lines else title
        if body not in text.lines or body in ("-","—"):
            continue
        match=d.hit(body,terms) or d.hit(brand,terms)
        if match:
            rows.append(reference(platform,"socialpeta",url,brand,body,source_field=(
                "description" if body!=title else "card_text"),last_seen=reported,
                matched_term=match,matched_in="body" if d.hit(body,terms) else "card_label",
                source_kind="list_only"))
    return rows


class Requests:
    """Use actual requests as connectivity checks. Never probe a browser, account or credential."""
    def __init__(self,market_mode=False,request_proxy=False):
        self.market_mode=market_mode
        self.request_proxy=request_proxy
        self.routes={}
        self.network={}
        self._selected={}
        self.stopped=set()
        self.last={}
        self.log=[]
        self.count=0
        self.budget=LIMIT
        self.interrupted={}
        self.retried=set()
        self.retryable=False

    def proxy(self,host,explicit):
        if not self.market_mode:
            return explicit
        return self._selected[host] if self.routes[host]=="https_proxy" else False

    def get(self,platform,host,kind,fn):
        # Only a timed-out public listing or an explicitly transient upstream response.
        # No retry of individual ads, ordinary 503s, 404s, TLS or access restrictions.
        start=self.count
        self.retryable=False
        result=self._once(platform,host,kind,fn)
        if (self.count>start and self.retryable and host not in self.retried and
                len(self.retried)<2 and self.count<self.budget):
            self.retried.add(host)
            self.log[-1]["retry_scheduled"]=True
            self.stopped.discard(host)
            self.interrupted[host]=1
            result=self._once(platform,host,kind,fn)
            self.log[-1]["retry_of"]=start
        return result

    def _once(self,platform,host,kind,fn):
        if host in self.stopped or self.count>=self.budget:
            return None
        delay=10 if host==PIPI else 1
        if self.interrupted.get(host,0):
            delay=max(delay,12)
        if host in self.last:
            time.sleep(max(0,delay-(time.monotonic()-self.last[host])))
        event=dict(platform=platform,host=host,step=kind)
        self.log.append(event)
        self.count+=1
        if self.budget>LIMIT:
            print(f"[{self.count}/{self.budget}] {platform} {host} {kind}",file=sys.stderr,flush=True)
        if self.market_mode:
            selected=egress.select(host,self.request_proxy)
            self._selected[host]=selected
            self.network[host]=selected.info()
            route=selected.kind
            self.routes[host]=route
            if route in ("unsupported_proxy","missing_proxy"):
                self.stopped.add(host)
                self._selected.pop(host,None)
                event.update(result="unavailable",reason=route,stage="configuration")
                return None
        try:
            result=fn()
            self.interrupted.pop(host,None)
            event["result"]="read"
            return result
        except d.ERRORS as exc:
            message=str(exc)
            error=message if re.fullmatch(r"HTTP [0-9]{3}",message) else type(exc).__name__
            if message in ("Search filters not confirmed","Missing public search results",
                    "Attribution mismatch","Detail URL mismatch","Missing Meta backlink",
                    "Use a direct TikTok Top Ads detail URL","Not an advertising page",
                    "trusted HTTP CONNECT proxy required in HTTPS_PROXY",
                    "meta_token_expired","meta_identity_verification_required","meta_rate_limited",
                    "meta_unsupported_version","tiktok_token_invalid","tiktok_rate_limited",
                    "tiktok_region_unsupported","snapchat_region_unsupported","snapchat_rate_limited"):
                error=message
            tunnel=re.match(r"Tunnel connection failed: ([0-9]{3})\b",message)
            if tunnel:
                error="tunnel_"+tunnel.group(1)
            event.update(result="unavailable",reason=error)
            self.retryable=(self.market_mode and self.budget>LIMIT
                and kind in ("search","public_creatives","country_page","public_cards")
                and isinstance(exc,(TimeoutError,net.TemporaryDetailError)))
            if (self.budget>LIMIT and host=="www.adsrepository.com" and kind=="detail"
                    and isinstance(exc,net.TemporaryDetailError) and not self.interrupted.get(host)
                    and sum(x.get("deferred",False) for x in self.log)<3):
                # Isolated gateway failure: abandon that ID. Back off before a different request.
                self.interrupted[host]=1
                event["deferred"]=True
            elif (error in ("HTTP 401","HTTP 403","HTTP 407","HTTP 429","HTTP 451",
                            "meta_token_expired","meta_identity_verification_required","meta_rate_limited",
                            "meta_unsupported_version","tiktok_token_invalid","tiktok_rate_limited",
                            "tiktok_region_unsupported","snapchat_region_unsupported","snapchat_rate_limited")
                    or isinstance(exc,OSError) or error.startswith("HTTP 5")):
                self.stopped.add(host)
            return None
        finally:
            self._selected.pop(host,None)
            self.last[host]=time.monotonic()



def fb_ids(raw,terms):
    anchors=d.SearchLinks()
    anchors.feed(raw)
    def order(aid):
        brand,_,caption=anchors.items[aid].partition(" Facebook ad")
        return (not d.hit(brand+" "+caption,terms),not caption.startswith(":"),not d.hit(brand,terms))
    return sorted(anchors.items,key=order)


def facebook(req,a,terms,hints):
    found=[]
    visited=set()

    def visit(ids):
        for aid in ids:
            if aid in visited:
                continue
            if len(visited)>=5 or len(found)>=2 or CRUSH in req.stopped:
                break
            visited.add(aid)
            row=req.get("facebook",CRUSH,"archive_detail",
                        lambda:d.archive_detail(aid,a.proxy,terms=terms))
            if row:
                match=d.hit(row["body"],terms) or d.hit(row["publisher"],terms)
                if match:
                    found.append(dict(row,reference_only=True,matched_term=match,
                                      matched_in="body" if d.hit(row["body"],terms) else "publisher"))
                else:
                    req.log[-1]["result"]="no_text_match"

    visit(hints[:2])
    for term in terms:
        if found or len(visited)>=5 or CRUSH in req.stopped:
            break
        raw=req.get("facebook",CRUSH,"keyword",
                    lambda:d.archive_get("search?"+urlencode({"q":term}),a.proxy))
        if not raw:
            continue
        visit(fb_ids(raw,terms)[:3])
        if found:
            break
        # Brand-only search responses can contain no direct ad links.
        slugs=re.findall(r'href="/ad-library/brand/([a-z0-9-]{1,130})"',raw)
        exact=next((s for s in slugs if s.replace("-","")==d.norm(term).replace(" ","")),None)
        if exact:
            raw=req.get("facebook",CRUSH,"brand",lambda:d.archive_get("brand/"+exact,a.proxy))
            if raw:
                visit(fb_ids(raw,terms)[:2])
    return found


def top_ads(req,a,terms,hints):
    official,refs=[],[]
    for url in hints:
        if TIK in req.stopped or req.count>=req.budget:
            break
        row=req.get("tiktok",TIK,"top_ads",lambda:sources.public_card(
            url,req.proxy(TIK,a.proxy),verify_copy=True,**({"requested":a.country} if getattr(a,"goal",None) else {})))
        if not row:
            continue
        term=d.hit(row["body"],terms) or d.hit(row["publisher"],terms)
        if not term:
            req.log[-1]["result"]="no_text_match"
            continue
        row.update(keyword=term,matched_term=term,matched_in="body" if d.hit(row["body"],terms) else "publisher")
        if not row["publisher"] or row["country"]!=a.country:
            refs.append(dict(row,reference_only=True,reason="no_advertiser" if not row["publisher"]
                             else "unknown_or_different_market"))
        else:
            official.append(row)
    return official,refs


def tiktok_archive(req,a,terms,hints):
    # Delay between requests to this source. One selected slice, never a full crawl.
    urls=hints[:2]
    if not urls:
        index=PP+f"sitemap_examples_{a.index}.xml"
        urls=req.get("tiktok",PIPI,"public_index",lambda:archive_index(page(index,a.proxy,True),terms)) or []
    for url in urls:
        item=req.get("tiktok",PIPI,"advertiser_archive",lambda:pipi_detail(page(url,a.proxy),url,terms))
        if item:
            return [item]
    return []


def sample_feed(req,a,platform,terms):
    for suffix in ("","?industry=ecommerce","?industry=tools"):
        url=SOCIAL+platform+suffix
        rows=req.get(platform,FEED,"sample_list",
                     lambda:public_samples(page(url,a.proxy),url,platform,terms))
        if rows:
            unique={}
            for row in rows:
                unique.setdefault((d.norm(row["publisher"]),d.norm(row["body"])),row)
            return list(unique.values())[:3]
    return []


def render(status,ads,refs,samples):
    lines=["# 公开广告检索 · "+status["observed_at"],"",
           "查询地区 "+status["requested_country"]+"。以下均为候选，需核对实际商品、买家与地区。不能推断在投、销量或完整覆盖。",""]
    for title,items in [("官方详情，页面地区匹配",ads),("历史存档或信息不完整，单列参考",refs),
                        ("公开列表线索，没有单条原广告编号",samples)]:
        if not items:
            continue
        lines+=["## "+title,""]
        for r in items:
            brand=r["publisher"] or "未披露发布者"
            provider=r.get("provider","官方")
            cc=r.get("archive_market",r["country"])
            note=r.get("archive_dates") or r.get("last_seen") or ""
            code=(" · "+r["id"]) if r.get("id") else ""
            lines+=[f'- {r["platform"]} · [{n.md(brand)}]({r["source_url"]}) · {provider}{code} · {n.md(cc)} {n.md(note)}',
                    "  "+n.md(n.excerpt(r["body"])),""]
            if r.get("official_url"):
                lines+=["  [Meta 回链，未复核]("+r["official_url"]+")",""]
    if status["missing"]:
        lines+=["未取得可核对的单条详情或存档页面　"+"、".join(status["missing"])+"。不要据此认定没有广告。",""]
    if status["official_gaps"]:
        lines+=["缺目标地区可核对的官方详情　"+"、".join(status["official_gaps"])+"。",""]
    lines+=["按实际可用工具继续搜索，自动核对原文、翻译并排除相邻品。仅用官方合格详情进入正式报告。"]
    return "仅探索参考，不能据此验收国家或同行。\n\n"+"\n".join(lines)+"\n"


def run(a):
    # Python 3.9 argparse treats an explicit value equal to its default as absent.
    if a.limit is None:
        a.limit=2
    if a.out.exists():
        raise ValueError("Use a fresh output directory")
    terms=list(dict.fromkeys(q.strip() for q in a.term))
    if (sources.region_code(a.country)!=a.country or len(terms)>4 or any(not q or len(q)>100
            or re.search(r"[\x00-\x1f\x7f]|://|(?i:bearer |api[_-]?key=|token=)",q) for q in terms)):
        raise ValueError("Use a two-letter country and 1–4 short public phrases only")
    platforms=(["facebook","tiktok"] if a.platform=="both"
               else ["facebook","tiktok","snapchat"] if a.platform=="all"
               else [a.platform])
    hints=links(a.links,platforms,a.official_only,a.goal)
    if a.links_only and (a.references_only or not any(hints.values()) or hints["facebook"] or hints["pipiads"] or a.category or a.catalog!="auto" or a.follow_up):
        raise ValueError("--links-only accepts supplied Facebook, Sprites and TikTok official links only")
    if a.host_evidence and (not hints["meta"] or a.offline):
        raise ValueError("Pair --host-evidence with --links for the current host session")
    if hints["meta"] and (a.target_only or a.references_only):
        raise ValueError("Use market lookup without --target-only or --references-only for Meta links")
    if a.cache_days is not None and (not a.history or not 0<=a.cache_days<=30 or a.follow_up or a.links):
        raise ValueError("Use --cache-days 0..30 with --history, without --links or --follow-up")
    if (a.catalog_only or a.catalog!="auto") and not a.goal:
        raise ValueError("--catalog requires --goal")
    if a.catalog_only and (a.catalog=="off" or a.links or a.category):
        raise ValueError("Select a collection without separate links or categories")
    if a.scavio_max_credits<0 or a.scavio_max_credits>30:
        raise ValueError("--scavio-max-credits must be between 0 and 30")
    if a.scavio_max_credits>0 and not a.scavio_approved:
        raise ValueError("Set --scavio-approved after confirming Scavio credit cost with the user")
    if a.scavio_approved and a.scavio_max_credits==0:
        raise ValueError("Set --scavio-max-credits 1..30 when --scavio-approved is set")
    if a.browser_import and a.references_only:
        raise ValueError("--browser-import requires market mode")
    if a.from_relay and (a.references_only or a.offline or a.follow_up):
        raise ValueError("--from-relay requires online market mode without --follow-up")
    if a.goal and (a.references_only or a.target_only or a.cache_days is not None
                   or (a.official_only and a.official_apis=="off")):
        raise ValueError("--goal needs a fresh country search, without restricted sources or cache reuse")
    a.expand=bool(a.expand or a.recipe or a.goal)
    if a.references_only and (a.expand or a.follow_up or a.history):
        raise ValueError("Expanded search requires market mode")
    if not a.references_only:
        import market
        return market.run(a,terms,platforms,hints)
    if a.target_only:
        raise ValueError("Reference mode cannot verify targeting")
    req=Requests()
    ads,refs,samples=[],[],[]
    if not a.offline:
        if "tiktok" in platforms:
            ads,refs=top_ads(req,a,terms,hints["tiktok"])
        if not a.official_only:
            if "facebook" in platforms:
                refs.extend(facebook(req,a,terms,hints["facebook"]))
            if "tiktok" in platforms and not ads:
                refs.extend(tiktok_archive(req,a,terms,hints["pipiads"]))
            for platform in platforms:
                if not any(r["platform"]==platform for r in ads+refs):
                    samples.extend(sample_feed(req,a,platform,terms))

    counts={p:dict(official=sum(r["platform"]==p for r in ads),
                   references=sum(r["platform"]==p for r in refs),
                   list_only=sum(r["platform"]==p for r in samples)) for p in platforms}
    missing=[p for p,c in counts.items() if not (c["official"] or c["references"])]
    gaps=[p for p,c in counts.items() if not c["official"]]
    state=("offline" if a.offline else "partial" if missing and (ads or refs or samples) else
           "no_verified_pages" if missing else "with_references" if gaps else "official_details")
    http="reachable" if any(r["result"] in ("read","no_text_match") for r in req.log) else (
        "unconfirmed" if req.log else "not_attempted")
    queries=[]
    for term in terms:
        if "tiktok" in platforms:
            queries.append(f'site:ads.tiktok.com/business/creativecenter/topads/ "Ad caption" "{term}"')
            if not a.official_only:
                queries.append(f'site:www.pipiads.com/tiktok-ads-examples/ "{term}"')
        if "facebook" in platforms:
            queries.append(f'site:facebook.com/ads/library/ "{term}"')
            if not a.official_only:
                queries.append(f'site:trycrush.ai/ad-library/ad/ "Facebook" "{term}"')
    inventory={k:(k in a.host_tools if a.host_tools is not None else None)
               for k in ("search","read","browser")}
    next_steps=[]
    if not a.offline:
        if gaps and inventory["search"] and not any(hints.values()):
            next_steps.append("search_public_details")
        if gaps and inventory["read"]:
            next_steps.append("verify_visible_fields")
        if "facebook" in gaps and inventory["browser"]:
            next_steps.append("optional_facebook_dialog")
    if ads or refs:
        next_steps.append("review_product_and_buyer")
    if missing:
        next_steps.append("disclose_gaps")
    status=dict(mode="references_only",market_accepted=False,status=state,host_tools=inventory,next_steps=next_steps,counts=counts,missing=missing,official_gaps=gaps,terms=terms,
                requested_country=a.country,observed_at=date.today().isoformat(),truncated=True,
                capabilities=dict(python=True,http=http,search_links_supplied=any(hints.values()),
                                  browser_used=False,api_used=False),
                index_slice=a.index if any(e["step"]=="public_index" for e in req.log) else None,
                checks=req.log,request_limit_reached=req.count>=LIMIT,queries=queries)
    status["reason_codes"]=["OFFLINE"] if a.offline else (["GAP_PLATFORM"] if missing else [])+(["CREATIVE_ONLY"] if refs or samples else [])+(["NEED_REVIEW"] if ads else [])
    a.out.mkdir(parents=True,exist_ok=False)
    for name,data in (("ads",ads),("references",refs),("samples",samples),("status",status)):
        n.write_json(a.out/(name+".json"),data)
    (a.out/"NEXT.md").write_text(render(status,ads,refs,samples),encoding="utf8")
    print(json.dumps(dict(status=state,counts=counts,official_gaps=gaps,http=http,reason_codes=status["reason_codes"]),ensure_ascii=False))
    return 2 if missing or a.offline else 0

