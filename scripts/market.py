"""Public search, followed by independent checks on individual ad pages. No accounts."""
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode
import json
import re
import unicodedata

import egress
import discover as d
import inspect_assets as net
import normalize_ads as n
import sources

REPO="www.adsrepository.com"
MEDIA="mediaadslibrary.com"
LABEL={"facebook":"Facebook","tiktok":"TikTok"}
UUID=r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}"
ADPATH=r"/ad/[a-z0-9-]{1,155}-[0-9]{6,25}"
TYPES={"card":"公开广告卡片标注的地区（非单条原页）","seen":"第三方记录的展示国家","target":"第三方记录的定向国家","region":"官方 Top Ads 地区"}


def get(host,path,proxy):
    if not (host==REPO and (path.startswith("/ads?") or re.fullmatch("/ads/"+UUID,path))
            or host==MEDIA and re.fullmatch(ADPATH+r"|/(?:facebook-ads/(?:country/)?|advertisers/)[a-z0-9-]{1,150}",path)):
        raise ValueError("Invalid public route")
    url="https://"+host+path
    buf,final=net.fetch(url,"landing",(host,) if proxy else (),origin=host,**net.proxy_options(proxy))
    if final!=url:
        raise ValueError("Changed URL")
    return buf.decode("utf8")


def arrays(raw,key):
    # Decode JSON only. Never evaluate script. Results are discovery hints, not evidence.
    for chunk in re.findall(r'<script\b[^>]*>self\.__next_f\.push\((.*?)\)</script>',raw,re.S):
        if key not in chunk:
            continue
        blob=json.loads(chunk)[1]
        marker='"'+key+'":['
        if marker in blob:
            group,end=json.JSONDecoder().raw_decode(blob,blob.index(marker)+len(marker)-1)
            if isinstance(group,list):
                yield group,blob[end:end+110]


class Filters(HTMLParser):
    def __init__(self,raw):
        super().__init__()
        self.term=[]
        self.country=[]
        self.select=False
        self.feed(raw)

    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="input" and a.get("id")=="ad-search" and a.get("name")=="q":
            self.term.append(a.get("value"))
        if tag=="select":
            self.select=a.get("id")=="country-filter"
        if tag=="option" and self.select and "selected" in a:
            self.country.append(a.get("value"))

    def handle_endtag(self,tag):
        if tag=="select":
            self.select=False


def plain(s):
    return isinstance(s,str) and 1<len(s.strip())<=30000 and not re.fullmatch(r'\$[a-z0-9]+|[-—.]+|unknown|n/a',s.strip(),re.I)


def match(body,name,terms):
    if not plain(name) or len(name)>180 or not plain(body):
        return None
    for kind,text in (("body",body),("publisher",name)):
        word=d.hit(text,terms)
        if word:
            return word,kind


def excerpt(body,word,field):
    body=body.strip()
    start=n.excerpt(body)
    if field=="publisher" or d.hit(start,[word]):
        return start
    # Retain the actual matching text, even if the keyword is late in the creative.
    words=list(re.finditer(r"\S+",body))
    for i,m in enumerate(words):
        part=body[m.start():words[min(i+10,len(words)-1)].end()][:90]
        if d.hit(part,[word]):
            left=max(0,i+5)
            nearer=body[words[min(left,len(words)-1)].start():words[min(i+15,len(words)-1)].end()][:90]
            return nearer if d.hit(nearer,[word]) else part
    return ""


def row(platform,provider,key,url,name,body,cc,basis,terms,**extra):
    found=match(body,name,terms)
    if not found:
        return None
    term,field=found
    quote=excerpt(body,term,field)
    if not quote:
        return None
    return dict(platform=platform,provider=provider,archive_id=key,source_url=url,
                publisher=name.strip(),body=quote,country=cc,country_basis=basis,
                matched_term=term,matched_in=field,source_type="historical",
                reference_only=True,source_checked=False,detail_checked=True,
                is_active=None,observed_at=date.today().isoformat(),**extra)


def conflict(name,body,cc):
    # A sighting can come from a travelling user. Reject obvious competing market signals.
    markers={r"R\$\s*\d":"BR",r"₱\s*\d":"PH",r"₹\s*\d":"IN",r"\d\s*₫":"VN",
             r"\bMXN\s*\d":"MX",r"\bBRL\s*\d":"BR",r"₦\s*\d":"NG",r"\bRM\s*\d":"MY",
             r"\bINR\s*\d":"IN",r"\bPHP\s*\d":"PH",r"฿\s*\d":"TH",r"₩\s*\d":"KR"}
    if any(code!=cc and re.search(pattern,body,re.I) for pattern,code in markers.items()):
        return True
    last=re.split(r"[|·–—]",name)[-1].strip()
    for i in (1,2,3,4):
        words=last.split()
        suffix=" ".join(words[-i:])
        if len(suffix)>3 and len(words)>i:
            code=sources.region_code(suffix)
            if code not in ("??",cc):
                return True
    return False


def foreign_store(domain,cc):
    # Conservative veto for clearly regional storefronts. Never a positive country proof.
    if not isinstance(domain,str):
        return False
    suffix=re.search(r"(?i)\.(?:com|co)\.([a-z]{2})$",domain.strip())
    if not suffix:
        return False
    label=suffix[1].upper()
    code="GB" if label=="UK" else sources.region_code(label)
    return code not in (cc,"??")


def repo_search(raw,platform,cc,term):
    filters=Filters(raw)
    if filters.term!=[term] or filters.country!=[cc]:
        raise ValueError("Search filters not confirmed")
    if "No ads match these filters yet." in raw:
        return []
    groups=list(arrays(raw,"initialAds"))
    if len(groups)!=1:
        raise ValueError("Missing public search results")
    ranked=[]
    for item in groups[0][0][:30]:
        key=item.get("id")
        countries=item.get("seen_countries")
        if (not isinstance(key,str) or not re.fullmatch(UUID,key) or
                'href="/ads/'+key+'"' not in raw or item.get("platform")!=platform+"-ads"
                or not isinstance(countries,dict) or type(countries.get(cc)) is not int or countries[cc]<1):
            continue
        name=item.get("advertiser_name")
        if isinstance(name,str) and name.startswith("$$"):
            name=name[1:]
            item=dict(item,advertiser_name=name)
        body=item.get("description")
        if not plain(name) or len(name)>180:
            continue
        has_name=bool(d.hit(name,[term]))
        has_copy=plain(body) and bool(d.hit(body,[term]))
        if not (has_name or has_copy or isinstance(body,str) and body.startswith("$")):
            continue
        if conflict(name,body if plain(body) else "",cc):
            continue
        early=has_copy and bool(d.hit(body[:106],[term]))
        ranked.append(((not (has_name and has_copy),not has_copy,not early,not has_name),item))
    unique={}
    repeats=[]
    for _,item in sorted(ranked,key=lambda pair:pair[0]):
        brand=d.norm(item["advertiser_name"])
        if brand not in unique:
            unique[brand]=item
        else:
            repeats.append(item)
    return list(unique.values())+repeats


def visible(raw,url):
    canon=re.findall(r'<link\b[^>]*\brel="canonical"[^>]*\bhref="([^"]+)"',raw)
    if canon not in ([url],[url.replace("https://www.adsrepository.com/","https://adsrepository.com/")]):
        raise ValueError("Detail URL mismatch")
    v=net.Visible(url)
    v.feed(raw)
    return v


def repo_detail(raw,item,platform,cc,term,screen=None):
    key=item["id"]
    url="https://"+REPO+"/ads/"+key
    page=visible(raw,url)
    lines=page.lines
    if "More ads from" in lines:
        lines=lines[:lines.index("More ads from")]
    start=lines.index("Ad details")
    stop=lines.index("Engagement over time")
    head=lines[:stop]
    fields=lines[start:lines.index("Free Chrome extension",start) if "Free Chrome extension" in lines[start:] else len(lines)]
    name=item["advertiser_name"].strip()
    first=head.index("First seen")
    # Some Facebook records display an extra "Ad Library" badge between platform and date.
    # Keep attribution local to this ad's header, never pick a platform from navigation.
    badge=platform=="facebook" and head[max(0,first-3):first]==[name,"Facebook","Ad Library"]
    if (fields.count("Advertiser")!=1 or fields[fields.index("Advertiser")+1]!=name
            or first<2 or name not in head[:first]
            or (head[first-1]!=LABEL[platform] and not badge) or fields.count("Seen in")!=1):
        raise ValueError("Attribution mismatch")
    seen=fields[fields.index("Seen in")+1:]
    labels=[]
    while len(seen)>=2 and re.fullmatch("[0-9,]+",seen[1]):
        labels.append(sources.region_code(seen[0]))
        seen=seen[2:]
    if cc not in labels:
        return None
    if "Domain" in fields and foreign_store(fields[fields.index("Domain")+1],cc):
        return None
    description=item.get("description")
    if not isinstance(description,str):
        return None
    choices=head[head.index("First seen")+2:]
    if plain(description):
        body=next((s for s in choices if d.norm(s)==d.norm(description)),"")
    elif re.fullmatch(r"\$[0-9a-f]+",description):
        body=choices[-1] if choices and len(choices[-1])>45 and not choices[-1].startswith("·") else ""
    else:
        return None
    if not body or body in (name,"Watch on TikTok","View post on Facebook") or conflict(name,body,cc):
        return None
    external=str(item.get("external_ad_id",""))
    pattern=(r"https://www\.facebook\.com/[a-zA-Z0-9.\-_]+/posts/" if platform=="facebook"
             else r"https://www\.tiktok\.com/@[a-zA-Z0-9._-]+/video/")
    post=next((a["to"] for a in page.actions if re.fullmatch(pattern+r"[0-9]{6,25}",a["to"])
               and a["to"].endswith("/"+external)),"")
    result=row(platform,"ad_repository",key,url,name,body,cc,"seen",[term],
               first_seen=fields[fields.index("First seen")+1],post_url=post)
    if result and screen:
        result["_reject"]=screen(dict(result,body=body))
    return result


def attempt(req,platform,host,kind,fn):
    before=len(req.log)
    result=req.get(platform,host,kind,fn)
    if len(req.log)>before and req.log[-1]["result"]=="read":
        req.log[-1]["hits"]=len(result) if isinstance(result,list) else int(bool(result))
    return result


def report(state,rows):
    lines=["# 公开广告检索 · "+state["observed_at"],"",
           "市场 "+state["requested_country"]+" · "+" / ".join(map(n.md,state["terms"])),"",
           ("仅列出能核对平台、国家和关键词的单条详情或带独立编号的公开广告卡片。展示地不证明定向或在投。" if rows else
            "本次没有取得合格记录。请按下方分平台结果区分网络问题与样本不足。"),""]
    lines.extend(["排查结论　"+state["diagnostic"]["summary"],""])
    if "volume" in state:
        v=state["volume"]
        lines+=["单条详情 "+str(v["single_details"])+" 条，独立编号广告卡片 "+str(v["public_cards"])+" 条。未核链接 "+str(v["unchecked"])+" 条、补充线索 "+str(v["other_leads"])+" 条均不计数。",""]
        lines+=["去重广告候选 "+str(v["candidates"])+" / "+str(v["goal"])+"。"
                +("已达到候选目标，仍需复核。" if v["met"] else "目标未达成或有平台缺口。")+"复核结果以 peers.json 为准。",""]
    for platform,result in state["outcomes"].items():
        lines+=["## "+LABEL[platform],""]
        searches=[e["hits"] for e in state["checks"] if e["platform"]==platform
                  and e["step"]=="search" and e["result"]=="read" and "hits" in e]
        if searches:
            lines+=["存档检索页初筛条数（按查询顺序）　"+"、".join(map(str,searches))+"。未核对详情的记录不计入样本。",""]
        lines+=[result,""]
        for item in rows:
            if item["platform"]!=platform:
                continue
            label=TYPES[item["country_basis"]]
            if item.get("card_checked"):
                label+=" · "+item["archive_id"]
            lines+=["- "+str(rows.index(item)+1)+" · ["+n.md(item["publisher"])+"]("+item["source_url"]+") · "+label+" "+item["country"]+
                    " · "+n.md(item["matched_term"])+"（"+("文案" if item["matched_in"]=="body" else "广告主")+"）",
                    "  "+n.md(n.excerpt(item["body"]) if item["country_basis"]=="region" else item["body"]),""]
    if state.get("searches"):
        lines+=["## 实际查过的词",""]
        for p in state["counts"]:
            words=[s["term"] for s in state["searches"] if s["platform"]==p]
            if words:
                lines+=["- "+LABEL[p]+"　"+n.md(" / ".join(words))]
        lines+=[""]
    if state.get("idea_count"):
        lines+=["另有 "+str(state["idea_count"])+" 条跨市场创意线索，见 ideas.md，不计入目标国家或 Facebook 版位。复核后可另用 run --lookup 查询目录 --ideas 数字编号 --task strategy --out 新目录。",""]
    if state.get("history_count"):
        lines+=["历史复核记录单列在 history.md，未作为今日命中。",""]
    if state.get("skipped"):
        lines+=["按本轮规则排除 "+str(len(state["skipped"]))+" 条，见 status.json。",""]
    if "volume" in state:
        lines+=["批量审阅可打开 candidates.csv，复核后以 peers.csv 和 peers.json 为准。成组卡片请在来源页核对标题、广告主和编号。",""]
    if rows:
        lines+=["按上方编号复核产品、买家和地区。仅保留同行，用 confirm-market --out 本次目录 --keep 编号。未复核前仅为候选。保留后读 reference.md，按目标执行 run --lookup 本次目录 --out 新目录。",""]
    messages={"no_coverage":"补充存档在该国没有可用覆盖","gaierror":"域名解析失败，检查出站网络",
              "Attribution mismatch":"部分候选署名或详情不一致，已排除",
              "Use a direct TikTok Top Ads detail URL":"TikTok 未返回单条详情，已排除"}
    for reason in sorted({ev.get("reason","") for ev in state["checks"]} - {""}):
        lines+=["- 检查信息 "+n.md(messages.get(reason,reason))]
    lines+=["未命中只说明本次缺少证据。请查看 status.json 的 checks，并在有搜索工具时补查官方详情。"]
    return "\n".join(lines)+"\n"


def run(a,terms,platforms,hints):
    import lookup
    if a.target_only and a.platform=="tiktok":
        raise ValueError("No supported TikTok targeting source. Region and observed country are different.")
    if a.target_only and a.official_only:
        raise ValueError("No supported official targeting source")
    if hints["facebook"] or (hints["pipiads"] and (not a.expand or a.target_only)):
        raise ValueError("For country-unknown historical links use --references-only")
    import expansion
    cfg=expansion.plan(a,terms)
    terms=cfg["terms"]
    progress=expansion.prior(a,cfg,platforms)
    if a.follow_up and progress.get("goal") and not a.goal:
        raise ValueError("Use --goal when following a volume search")
    req=lookup.Requests(market_mode=True,request_proxy=a.proxy)
    if a.goal:
        import volume
        req.budget=volume.budget(a.goal)
        progress.update(goal=a.goal,request_budget=req.budget,unchecked=[],lead_count=0)
    req.stopped.update(progress["blocked"])
    ideas,skips,log,history=[],[],[],[]
    cached=False
    if a.history:
        import history_index
        history=history_index.find(a.history,a.country,cfg,platforms,a.official_only,a.target_only)
        cached=history_index.usable(history,a.cache_days,platforms,cfg)
    rows=[]
    official=[]
    if a.goal:
        a.out.mkdir(parents=True,exist_ok=False)
        volume.checkpoint(a,req,[])
    if not (a.offline or cached):
        if "tiktok" in platforms and not a.target_only:
            official,_=lookup.top_ads(req,a,terms,hints["tiktok"])
            for ad in official[:a.limit]:
                if not plain(ad["publisher"]) or not plain(ad["body"]):
                    continue
                ad.update(detail_checked=True,country_basis="region",provider="tiktok_top_ads")
                rows.append(ad)
        if not a.official_only:
            if "facebook" in platforms and a.category:
                rows.extend(media(req,a,terms))
            if not a.target_only:
                engine=volume if a.goal else expansion
                rows,skips,log=engine.run(req,a,platforms,cfg,progress,rows,ideas,hints)
            if "facebook" in platforms and not a.catalog_only and not a.category and not any(r["platform"]=="facebook" for r in rows):
                extra=media(req,a,terms)
                if a.goal:
                    # A Facebook fallback can replace a surplus candidate but cannot exceed the total.
                    extra=[x for x in extra if not expansion.reason(x,cfg)
                           and expansion.key(x) not in progress["fingerprints"]
                           and expansion.identity(x) not in progress["fingerprints"]][:1]
                    if extra:
                        rows=rows[:a.goal-1]+extra
                        progress["fingerprints"]=sorted(set(progress["fingerprints"])|{
                            expansion.identity(extra[0]),expansion.key(extra[0])})
                        volume.checkpoint(a,req,rows)
                else:
                    rows.extend(extra)
    kept=[]
    for row in rows:
        cause=expansion.reason(row,cfg)
        if cause:
            skips.append(dict(platform=row["platform"],source_url=row["source_url"],cause=cause))
        else:
            kept.append(row)
    rows=kept
    progress["blocked"]=sorted(req.stopped)
    rows.sort(key=lambda r:platforms.index(r["platform"]))
    counts={}
    outcomes={}
    # A gallery or an index load cannot establish that either market was reachable.
    active=[v for v in req.log if v["step"] not in ("benchmark_leads","gallery","brand_directory","public_list","public_index","advertiser_archive")]
    for p in platforms:
        hits=[r for r in rows if r["platform"]==p]
        logs=[v for v in active if v["platform"]==p]
        counts[p]=dict(official=sum(r["country_basis"]=="region" for r in hits),
                       references=sum(r["country_basis"]!="region" for r in hits),
                       seen=sum(r["country_basis"]=="seen" for r in hits),
                       targeted=sum(r["country_basis"]=="target" for r in hits),matches=len(hits))
        if a.goal:
            counts[p]["cards"]=sum(r.get("card_checked") is True for r in hits)
        if hits:
            value="已核对 "+str(len(hits))+" 条候选广告，尚需复核商品"
        elif not logs and not a.target_only and REPO in req.stopped:
            value="共用的广告存档已停止访问，未另行请求。不能判断有无广告"
        elif not logs:
            value="命中历史，仅供参考" if cached else "离线" if a.offline else ("缺官方详情来源" if a.official_only else "没有可访问的适用来源或已达请求上限")
        elif any(v["result"]=="unavailable" for v in logs):
            value="有来源读取或解析失败，覆盖不完整"
        else:
            value="公开样本未匹配到可核对的国家与关键词"
        outcomes[p]=value
    missing=[p for p in platforms if not counts[p]["matches"]]
    gaps=[p for p in platforms if not counts[p]["official"]]
    http="reachable" if any(v["result"]!="unavailable" for v in active) else ("unconfirmed" if active else "not_attempted")
    code=("cached" if cached else "offline" if a.offline else "market_matches" if not missing else "partial" if rows else
          "unavailable" if http=="unconfirmed" else "not_attempted" if not active else
          "incomplete" if (any(v["result"]=="unavailable" for v in active) or req.count>=req.budget or REPO in req.stopped) else "no_match")
    queries=['site:ads.tiktok.com/business/creativecenter/topads/ "'+q+'" "'+country_name(a.country)+'"'
             for q in terms] if "tiktok" in platforms else []
    state=dict(status=code,requested_country=a.country,terms=terms,observed_at=date.today().isoformat(),
               counts=counts,missing=missing,official_gaps=gaps,outcomes=outcomes,checks=req.log,
               capabilities=dict(http=http,search_links_supplied=bool(hints["tiktok"]),browser_used=False,api_used=False),
               queries=queries,request_limit_reached=req.count>=req.budget,truncated=True,
               country_basis=TYPES,product_review_required=True,
               host_tools={k:(k in a.host_tools if a.host_tools is not None else None) for k in ("search","read","browser")},
               scope_digest=n.digest([terms,a.country,platforms,rows]))
    state.update(plan=cfg,progress=progress,searches=log,skipped=skips,
                 idea_count=len(ideas),history_count=len(history),ideas_digest=n.digest(ideas))
    if a.goal:
        state["proof_version"]=2
        volume.annotate(state,rows,a.goal,req.budget)
        code=state["status"]
    state["audit_digest"]=audit_digest(state)
    state["diagnostic"]=diagnose(req,code,missing,outcomes)
    state["diagnostic"].update(http=http,counts=counts,request_limit_reached=req.count>=req.budget,
                               idea_count=len(ideas),history_count=len(history))
    if a.goal:
        state["diagnostic"]["volume"]=state["volume"]
        if code=="below_goal":
            state["diagnostic"]["summary"]+="核验后数量不足或缺少平台，详情见 volume。"
            state["diagnostic"]["codes"].append("below_goal")
    if req.count>=req.budget:
        state["diagnostic"]["summary"]+="本轮已用完请求额度，可能有未核对的词或详情。"
        state["diagnostic"]["codes"].append("request_limit")
    if not a.goal:
        a.out.mkdir(parents=True,exist_ok=False)
    n.write_json(a.out/"diagnostic.json",state["diagnostic"])
    if a.goal:
        volume.spreadsheet(a.out/"candidates.csv",rows,range(1,len(rows)+1),"candidate")
        n.write_json(a.out/"unchecked.json",progress.get("unchecked",[]))
        n.write_json(a.out/"leads.json",getattr(a,"other_leads",[]))
    n.write_json(a.out/"ideas.json",ideas)
    if ideas:
        (a.out/"ideas.md").write_text(expansion.summary(ideas),encoding="utf8")
    if history:
        history_index.render(a.out,history)
    refs=[r for r in rows if r.get("reference_only")]
    official=[r for r in rows if not r.get("reference_only")]
    for name,data in (("ads",official),("references",refs),("matches",rows),("samples",[]),("status",state)):
        n.write_json(a.out/(name+".json"),data)
    (a.out/"NEXT.md").write_text(report(state,rows),encoding="utf8")
    if a.goal:
        (a.out/"partial.json").unlink(missing_ok=True)
    print(json.dumps(dict(status=code,counts=counts,missing=missing,http=http,ideas=len(ideas),history=len(history),diagnosis=state["diagnostic"]["codes"],**({"volume":state["volume"]} if a.goal else {})),ensure_ascii=False))
    return 2 if missing or (a.goal and not state["volume"]["met"]) else 0


def country_name(cc):
    if cc=="GB":
        return "United Kingdom"
    for line in (Path(__file__).resolve().parents[1]/"references/regions.tsv").read_text(encoding="utf8").splitlines():
        if line.startswith(cc+"\t"):
            return line.split("\t",1)[1]
    return cc


def slug(name):
    return re.sub('[^a-z0-9]+','-',unicodedata.normalize("NFKD",name.casefold()).encode("ascii","ignore").decode()).strip("-")[:100]


def media_ads(raw,terms,cc):
    options=[]
    for group,tail in arrays(raw,"ads"):
        gate=re.match(r',"gateAfter":(\d+)[,}]',tail)
        if not gate:
            continue
        # Discovery only. Never use gated entries or hidden text as evidence.
        for ad in group[:min(int(gate[1]),12)]:
            countries=ad.get("countries") or []
            brand=ad.get("pageName")
            key=ad.get("adArchiveId")
            if ("facebook" not in (ad.get("platforms") or []) or
                    not any(sources.region_code(c)==cc for c in countries)
                    or not isinstance(key,str) or not re.fullmatch("[0-9]{6,25}",key)
                    or not match(ad.get("body"),brand,terms) or not slug(brand)):
                continue
            options.append(("/ad/"+slug(brand)+"-"+key,brand))
    return options


def media_detail(raw,path,name,terms,cc):
    url="https://"+MEDIA+path
    key=path.rsplit("-",1)[1]
    v=visible(raw,url)
    lines=v.lines
    if not any(a["to"]==d.FB+"?id="+key for a in v.actions):
        raise ValueError("Missing Meta backlink")
    label=lines.index("Ad copy")
    stop=lines.index("Placements and targeting",label)
    fields=lines[stop+1:lines.index("Save this ad free",stop)]
    brand=lines.index("Facebook and Instagram ad")
    if (lines[brand-1]!=name or lines[brand+1]!=name or brand>=label or "Facebook" not in fields
            or not any(sources.region_code(c)==cc for c in fields)
            or not re.fullmatch(r"[1-9][0-9]* targeted",lines[lines.index("Countries")+1])):
        return None
    return row("facebook","media_ads_library",key,url,name,"\n".join(lines[label+1:stop]),
               cc,"target",terms,official_url=d.FB+"?id="+key,
               first_seen=lines[lines.index("First seen")+1])


def media_index(proxy,terms):
    url="https://"+MEDIA+"/sitemaps/advertisers-1.xml"
    data,final=net.fetch(url,"advertiser_index",(MEDIA,) if proxy else (),origin=MEDIA,**net.proxy_options(proxy))
    if final!=url or not data.rstrip().endswith(b"</urlset>"):
        raise ValueError("Incomplete advertiser index")
    labels=re.findall(r'<loc>https://mediaadslibrary\.com/advertisers/([a-z0-9-]{1,150})</loc>',data.decode("utf8"))
    words=[slug(t) for t in terms if len(slug(t))>2]
    hits=[]
    for label in labels:
        for i,word in enumerate(words):
            if "-"+word+"-" in "-"+label+"-":
                hits.append(((label!=word,i,len(label)),label))
                break
    return ["/advertisers/"+label for _,label in sorted(hits)[:3]]


def media(req,args,terms):
    cc=args.country
    hits=[]
    keys=set()

    def visit(path,kind):
        def discover_cards():
            raw=get(MEDIA,path,req.proxy(MEDIA,args.proxy))
            if kind=="country_page":
                v=net.Visible("https://"+MEDIA+path)
                v.feed(raw)
                if " 0 advertisers in our library target " in " "+" ".join(v.lines):
                    return ["no_coverage"]
            if "adArchiveId" not in raw and not re.search("(?i)facebook ads|Meta Ad Library",raw):
                raise ValueError("Not an advertising page")
            return media_ads(raw,terms,cc)
        options=attempt(req,"facebook",MEDIA,kind,discover_cards) or []
        if options==["no_coverage"]:
            req.log[-1].update(hits=0,reason="no_coverage")
            return False
        for link,name in options:
            if len(keys)>=3 or hits or MEDIA in req.stopped:
                break
            if link in keys:
                continue
            keys.add(link)
            found=attempt(req,"facebook",MEDIA,"target_detail",lambda:media_detail(
                get(MEDIA,link,req.proxy(MEDIA,args.proxy)),link,name,terms,cc))
            if found:
                hits.append(found)
        return True
    if args.category:
        visit("/facebook-ads/"+args.category,"public_cards")
    name=slug(country_name(cc))
    if not hits and name and not visit("/facebook-ads/country/"+name,"country_page"):
        return []
    if not hits and MEDIA not in req.stopped:
        paths=attempt(req,"facebook",MEDIA,"advertiser_index",lambda:media_index(req.proxy(MEDIA,args.proxy),terms)) or []
        for path in paths:
            if hits or MEDIA in req.stopped:
                break
            visit(path,"public_cards")
    return hits


def audit_digest(state):
    parts=[state[k] for k in ("scope_digest","progress","plan","ideas_digest","searches","skipped")]
    if state.get("proof_version")==2:
        parts.extend([state["volume"],state["counts"],state["checks"],state["status"]])
    return n.digest(parts)

def selection(folder,keep):
    """Bind an explicit relevance decision to one search, without changing retrieval evidence."""
    data=json.loads((folder/"matches.json").read_text(encoding="utf8"))
    state=json.loads((folder/"status.json").read_text(encoding="utf8"))
    cc=state["requested_country"]
    if ("progress" in state or "audit_digest" in state) and state.get("audit_digest")!=audit_digest(state):
        raise ValueError("Search plan or review scope changed")
    platforms=list(state["counts"])
    terms=state["terms"]
    if not platforms or state.get("scope_digest")!=n.digest([terms,cc,platforms,data]):
        raise ValueError("Changed search or results. Use an unmodified search directory")
    if not isinstance(keep,(list,tuple)) or any(type(i) is not int for i in keep) or len(set(keep))!=len(keep) or any(i<1 or i>len(data) for i in keep):
        raise ValueError("Use unique 1-based candidate numbers, or --keep alone for none")
    peers=[]
    import public_cards
    for i in sorted(keep):
        r=data[i-1]
        if r.get("provider")=="bigspy":
            evidence=public_cards.valid(r)
        else:
            evidence=r.get("detail_checked") is True and r.get("country_basis")!="card"
        if (not evidence or r.get("country")!=cc
                or r.get("country_basis") not in TYPES or r["platform"] not in platforms
                or r.get("matched_term") not in terms or r.get("matched_in") not in ("body","publisher")
                or not d.hit(r[r["matched_in"]],[r["matched_term"]])):
            raise ValueError("Insufficient evidence for selected candidate")
        peers.append(r)
    missing=[p for p in platforms if not any(r["platform"]==p for r in peers)]
    result=dict(status="reviewed" if not missing else "missing_peers",missing=missing,
                country=cc,terms=terms,kept=sorted(keep),review="operator_product_fit",
                scope_digest=state["scope_digest"],peers=peers)
    goal=state.get("progress",{}).get("goal")
    if goal:
        value=state.get("volume",{})
        if (value.get("goal")!=goal or value.get("candidates")!=len(data) or
                value.get("met")!=(len(data)>=goal and all(any(r["platform"]==p for r in data) for p in platforms))):
            raise ValueError("Volume report and candidate evidence disagree")
        result.update(goal=goal,goal_met=len(peers)>=goal and not missing)
        if not result["goal_met"] and not missing:
            result["status"]="below_goal"
    return result

def confirm(a):
    result=selection(a.out,a.keep)
    peers,missing=result["peers"],result["missing"]
    if peers:
        import handoff
        for r in peers:
            handoff.official(r)
    if peers and getattr(a,"history",None):
        import history_index
        history_index.directory(a.history)
    if "goal" in result and (a.out/"peers.csv").exists():
        raise FileExistsError("peers.csv already exists")
    if peers and (a.out/"reference.md").exists():
        raise FileExistsError("reference.md already exists")
    with (a.out/"peers.json").open("x",encoding="utf8") as out:
        json.dump(result,out,ensure_ascii=False,indent=2)
    if "goal" in result:
        import volume
        volume.spreadsheet(a.out/"peers.csv",peers,result["kept"],"reviewed")
    if peers:
        handoff.write_brief(a.out/"reference.md",result)
    if peers and getattr(a,"history",None):
        history_index.record(a.history,result)
    if (missing or result.get("goal_met") is False) and "progress" in json.loads((a.out/"status.json").read_text(encoding="utf8")):
        (a.out/"GAPS.md").write_text(("未达到复核目标。 " if result.get("goal_met") is False else "")+("缺少合格同行的平台　"+", ".join(missing) if missing else "")+
            "。补充新的目标词或场景词，使用 --follow-up 指向本目录，另选输出目录。不得重复请求已停止的来源。",encoding="utf8")
    print(json.dumps(dict(status=result["status"],kept=len(peers),missing=missing,
                          **({k:result[k] for k in ("goal","goal_met")} if "goal" in result else {}))))
    return 2 if missing or result.get("goal_met") is False else 0

def diagnose(req,code,missing,outcomes):
    """Small shareable report. Excludes search terms, addresses, ad text and raw errors."""
    reasons={i.get("reason","") for i in req.log if i["result"]=="unavailable"}
    messages={}
    for error in sorted(reasons):
        if error=="gaierror":
            messages["dns"]="无法解析网络地址，需要检查该运行环境的联网权限或获准出口。"
        elif error in ("missing_proxy","unsupported_proxy"):
            messages["egress_config"]="无法使用宿主指定的网络出口。请查看 network 下的 issue，勿发送代理地址和密码。"
        elif error=="tunnel_407":
            messages["egress_refused"]="宿主出口要求认证或未接受已有认证，已停止该站请求。"
        elif error.startswith("tunnel_"):
            messages["egress_refused"]="网络出口拒绝连接，已停止该站请求。"
        elif error.startswith("SSL") or error=="CertificateError":
            messages["tls"]="证书或 TLS 校验失败，需检查受信任证书链。"
        elif error=="TimeoutError":
            messages["timeout"]="连接或读取超时，无法判断有无广告。"
        elif error=="HTTP 429":
            messages["rate_limited"]="来源限流，本轮已停止访问。"
        elif error in ("HTTP 401","HTTP 403","HTTP 407","HTTP 451"):
            messages["denied"]="访问被拒绝，未换出口或绕过限制。"
        elif error.startswith("HTTP "):
            messages["http_error"]="来源返回 HTTP 错误。"
        elif error in ("ConnectionRefusedError","OSError","ConnectionError","RemoteDisconnected","ConnectionResetError"):
            messages["connection"]="网络连接失败或已断开。"
        else:
            messages["detail_unverified"]="部分页面没有可用详情，或页面格式、署名、筛选条件无法核对。"
    if code=="cached":
        messages["cached"]="本地历史已覆盖请求平台，本次没有联网。需最新数据请移除 --cache-days。"
    elif code=="offline":
        messages["offline"]="本轮没有联网。"
    elif code=="not_attempted":
        messages["not_attempted"]="没有适用的详情来源，未发起请求。"
    elif code=="no_match":
        messages["no_match"]="已读取公开页面，本次没有符合条件的样本。"
    elif code=="partial":
        messages["partial"]="有平台缺少合格详情。"
    elif code=="market_matches":
        messages["matches"]="所有请求平台取得了候选广告，仍需核对产品和买家。"
    if req.routes.get(REPO) and REPO in req.stopped and "tiktok" in missing:
        messages["source_stopped"]="双平台共用的广告存档已停止访问。"
    return dict(build=egress.BUILD,status=code,codes=list(messages),network=req.network,
                summary="".join(messages.values()),routes=req.routes,missing=missing,
                outcomes=outcomes,checks=req.log)
