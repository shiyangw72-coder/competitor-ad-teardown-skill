"""Public search, followed by independent checks on individual ad pages. No accounts."""
from collections import Counter
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode
import json
import sys
import re
import unicodedata

import egress
import discover as d
import inspect_assets as net
import normalize_ads as n
import sources

REPO="www.adsrepository.com"
MEDIA="mediaadslibrary.com"
LABEL={"facebook":"Facebook","tiktok":"TikTok","snapchat":"Snapchat","google":"Google","linkedin":"LinkedIn"}
UUID=r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}"
ADPATH=r"/ad/[a-z0-9-]{1,155}-[0-9]{6,25}"
TYPES={"official_api":"平台官方公开广告库 API 返回的目标国家商业广告","scavio_api":"用户授权后由可选付费接口 Scavio 返回的商业广告","host_filter":"宿主读取的 Facebook 国家筛选结果（未经脚本独立联网复核）","card":"公开广告卡片标注的地区（非单条原页）","seen":"第三方记录的展示国家","target":"第三方记录的定向国家","region":"官方 Top Ads 地区"}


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


def reason_codes(code,missing,rows,checks,volume=None,ideas=0):
    """Independent flags can co-exist. Keep old status names for existing clients."""
    flags=[]
    if code in ("offline","cached"):
        return [code.upper()]
    if missing:
        flags.append("GAP_PLATFORM")
    if volume and len(rows)<volume["goal"]:
        flags.append("BELOW_GOAL")
    failed={i for i,e in enumerate(checks) if e.get("result")=="unavailable"}
    recovered={e.get("retry_of") for e in checks if e.get("result")=="read"}
    if failed & recovered:
        flags.append("RETRY_RECOVERED")
    if failed-recovered:
        flags.append("SOURCE_INCOMPLETE" if any(e["result"]=="read" for e in checks) else "SOURCE_UNAVAILABLE")
    if code in ("not_attempted","no_match","incomplete","unavailable"):
        flags.append({"not_attempted":"NOT_ATTEMPTED","no_match":"NO_MATCH",
                      "incomplete":"SEARCH_INCOMPLETE","unavailable":"SOURCE_UNAVAILABLE"}[code])
    if ideas and not rows:
        flags.append("CREATIVE_ONLY")
    if rows:
        flags.append("NEED_REVIEW")
    return list(dict.fromkeys(flags))


def coverage(checks):
    summary={}
    for event in checks:
        row=summary.setdefault(event["host"],dict(attempts=0,read=0,failed=0,retries=0,errors=[]))
        row["attempts"]+=1
        row["retries"]+=int("retry_of" in event)
        if event["result"]=="unavailable":
            row["failed"]+=1
            reason=event.get("reason","unknown")
            if reason not in row["errors"]:
                row["errors"].append(reason)
        else:
            row["read"]+=1
    return summary


def report(state,rows):
    lines=["# 公开广告检索 · "+state["observed_at"],"",
           "市场 "+state["requested_country"]+" · "+" / ".join(map(n.md,state["terms"])),"",
           ("仅列出能核对平台、国家和关键词的单条详情或带独立编号的公开广告卡片。展示地不证明定向或在投。" if rows else
            "本次没有取得合格记录。请按下方分平台结果区分网络问题与样本不足。"),""]
    lines.extend(["排查结论　"+state["diagnostic"]["summary"],"",
                  "状态码　"+" · ".join(state["reason_codes"]),"",
                  "公开覆盖随国家、品类和日期变化。来源未读、页面故障或样本不足均不能证明市场没有广告。",""])
    for host,info in state["diagnostic"]["coverage"].items():
        lines.append("- "+host+"　读取 "+str(info["read"])+"/"+str(info["attempts"])+" 次，重试 "+str(info["retries"])+" 次　"+"、".join(info["errors"]))
    lines+=["","检索配方 local、aliases、scenes、brands、require、exclude、context 每项最多 10 个短语，每条 1–100 字符。require 至少匹配一项，exclude 任一命中即剔除。",""]
    if "volume" in state:
        v=state["volume"]
        lines+=["单条详情 "+str(v["single_details"])+" 条，独立编号广告卡片 "+str(v["public_cards"])+" 条。未核链接 "+str(v["unchecked"])+" 条、补充线索 "+str(v["other_leads"])+" 条均不计数。",""]
        if v.get("verified_region_lists"):
            lines+=["其中官方多地名单明确包含目标国的广告 "+str(v["verified_region_lists"])+" 条，按广告 ID 只计一次，不能证明单独定向。",""]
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
            if item.get("region_codes"):
                label+=" · 官方多地区名单明确含 "+item["country"]+"（共 "+str(len(item["region_codes"]))+" 地）"
            if item.get("matched_field")=="headline":
                label+=" · 仅标题命中"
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
    if state.get("host_links"):
        lines+=["## 宿主搜索回流","", "见 link-report.json。ID 一致只确认记录对应关系，不能证明国家、在投、库存或销量。",""]
        for link in state["host_links"]:
            lines.append("- "+link["result"]+"　"+link["url"])
        lines.append("")
    if state.get("idea_count"):
        lines+=["另有 "+str(state["idea_count"])+" 条跨市场创意线索，见 ideas.md，不计入目标国家或 Facebook 版位。复核后可另用 run --lookup 查询目录 --ideas 数字编号 --task strategy --out 新目录。",""]
    if state.get("history_count"):
        lines+=["历史复核记录单列在 history.md，未作为今日命中。",""]
    if state.get("relay"):
        import relay as _relay
        lines.extend(_relay.render_markdown(state["relay"]))
    if state.get("official_coverage",{}).get("notes"):
        lines+=["## 官方公开 API 覆盖说明",""]
        for note in state["official_coverage"]["notes"]:
            lines.append("- "+n.md(note))
        lines.append("")
    if state.get("skipped"):
        lines+=["按本轮规则排除 "+str(len(state["skipped"]))+" 条，见 status.json。",""]
    if "volume" in state:
        lines+=["逐条保留有广告编号且明确涉及目标国的记录。多地区名单不等于专投，地区不明或只列他国的广告不得计数。",""]
        lines+=["批量审阅可打开 candidates.csv，复核后以 peers.csv 和 peers.json 为准。成组卡片请在来源页核对标题、广告主和编号。",""]
    if len(rows)==1:
        lines+=["单条参考仅支持个案分析。保留后默认给一条改写和一项素材建议，明确需要三稿六项用 --full-plan。",""]
    if len(rows)>=2:
        import insights as _insights
        _clusters=_insights.cluster_variants(rows)
        if _clusters:
            lines+=["## 复核提醒：疑似跨号同文与近似变体簇","",
                    "去重采用三层硬规则（同 ID / 同 URL / 同号同文精确指纹），不能保证 100% 语义或视频画面去重。以下候选文案高度相似，复核时请重点核对是否为同素材多号投放或同品牌微调变体：",""]
            for _cl in _clusters[:6]:
                _k_cn="跨账号同文/近似" if _cl["kind"]=="cross_account_clone" else "同品牌近似变体"
                _idxs=", ".join("#"+str(_i) for _i in _cl["peer_indices"][:8])
                _pubs=n.md("、".join(_cl["publishers"][:4]))
                lines.append("- **"+_k_cn+"**（"+str(_cl["size"])+" 条："+_idxs+" · "+_pubs+"）")
            lines.append("")
    if rows:
        lines+=["按上方编号复核产品、买家和地区。仅保留同行，用 confirm-market --out 本次目录 --keep 编号。未复核前仅为候选。保留后读 reference.md，按目标执行 run --lookup 本次目录 --out 新目录。",""]
    messages={"no_coverage":"补充存档在该国没有可用覆盖","gaierror":"域名解析失败，检查出站网络",
              "Attribution mismatch":"部分候选署名或详情不一致，已排除",
              "Use a direct TikTok Top Ads detail URL":"TikTok 未返回单条详情，已排除"}
    for reason in sorted({ev.get("reason","") for ev in state["checks"]} - {""}):
        lines+=["- 检查信息 "+n.md(messages.get(reason,reason))]
    if state["missing"] or "BELOW_GOAL" in state["reason_codes"]:
        lines+=["## 补查建议","","先看分平台缺口。可换当地具体品名、用途和品牌，不能用相邻品类凑数。若有宿主搜索工具，使用 status.json 的 queries。将公开单条链接每行一个保存到 found.urls，用 --links found.urls 传入新一轮。仅核回流链接可加 --links-only，遇拒绝或限流不得继续访问该站。",""]
    lines+=["未命中只说明本次缺少证据。请查看 status.json 的 checks，并在有搜索工具时补查官方详情。"]
    return "\n".join(lines)+"\n"


def meta_ids(rows):
    return {str(r[k]) for r in rows if r["platform"]=="facebook"
            for k in ("post_id","archive_id","id") if re.fullmatch("[0-9]{6,25}",str(r.get(k,"")))}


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
    import host_links
    meta_urls=hints.get("meta",[])
    dialogs=host_links.capture(getattr(a,"host_evidence",None),meta_urls,a.country,cfg)
    link_report=[]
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
    api_called=False
    api_notes=[]
    a.other_leads=[]
    import official_apis
    import relay
    target_n=a.goal if a.goal else a.limit*len(platforms)
    relay_channels=[]
    stopped_at=None
    browser_import_used=False
    scavio_prompt=None
    scavio_awaiting=False
    if getattr(a,"open_dataset",None):
        a.other_leads.extend(official_apis.load_open_dataset(a.open_dataset,a.country,platforms,cfg))
    prior_state=None
    if getattr(a,"from_relay",None):
        prior_state=relay.load_prior_relay(a.from_relay,a.country,platforms,terms)
        rows.extend(prior_state["rows"])
        progress["fingerprints"]=sorted(prior_state["seen"])
        progress["visited"]=sorted(prior_state["used"])
    if a.goal:
        a.out.mkdir(parents=True,exist_ok=False)
        volume.checkpoint(a,req,rows)
    if a.goal and not a.offline:
        print("候选目标按所选平台合计。公开来源覆盖随国家、行业、日期变化，可能为零。",file=sys.stderr)
    # Pre-supplied explicit host links (legacy --links / --host-evidence) count as Channel 3 pre-loaded hits.
    pre_dialog_added=0
    if meta_urls:
        before_links=len(rows)
        link_report=host_links.collect(req,a,cfg,meta_urls,dialogs,ideas,rows)
        rows=[r for r in rows if expansion.key(r) not in progress["fingerprints"]
              and expansion.identity(r) not in progress["fingerprints"]]
        pre_dialog_added=max(0,len(rows)-before_links)
    # Channel 1: official_api (when Token available or keyless EU Snapchat)
    ch1_before=len(rows)
    if prior_state is not None:
        ch1_prev=prior_state["ch1"] or {}
        ch1_status="skipped" if ch1_prev.get("added",0)==0 else "ok"
        ch1_reason="inherited_from_relay"
        relay_channels.append(dict(step=1,channel="official_api",label=relay.LABELS["official_api"],
            status=ch1_status,added=ch1_prev.get("added",0),duplicates_dropped=ch1_prev.get("duplicates_dropped",0),
            total_after=ch1_prev.get("total_after",ch1_prev.get("added",0)),reason=ch1_reason))
    else:
        if a.offline or cached:
            ch1_status,ch1_reason="skipped",("offline" if a.offline else "cached")
        elif a.links_only:
            ch1_status,ch1_reason="skipped","links_only"
        elif getattr(a,"catalog_only",False):
            ch1_status,ch1_reason="skipped","catalog_only"
        elif a.target_only:
            ch1_status,ch1_reason="skipped","target_only"
        elif getattr(a,"official_apis","auto")=="off":
            ch1_status,ch1_reason="skipped","official_apis_off"
        else:
            api_called,api_notes=official_apis.collect(req,a,platforms,cfg,progress,rows,skips,log)
            ch1_added=len(rows)-ch1_before
            if ch1_added>0:
                ch1_status,ch1_reason="ok","ok"
            elif api_notes:
                ch1_status,ch1_reason="skipped",",".join(dict.fromkeys(api_notes))
            elif api_called:
                ch1_status,ch1_reason="no_match","no_match"
            else:
                ch1_status,ch1_reason="no_match","no_match"
        ch1_added=len(rows)-ch1_before
        relay_channels.append(dict(step=1,channel="official_api",label=relay.LABELS["official_api"],
            status=ch1_status,added=ch1_added,duplicates_dropped=0,total_after=len(rows),reason=ch1_reason))
    if a.goal and len(rows)>=a.goal and not stopped_at:
        stopped_at="official_api"
    # Channel 2: free_lookup (skipped if goal met earlier or official_only)
    ch2_before_ids={id(r) for r in rows}
    ch2_skips_before=len(skips)
    ch2_checks_before=len(req.log)
    if prior_state is not None:
        ch2_prev=prior_state["ch2"] or {}
        ch2_status="skipped" if ch2_prev.get("added",0)==0 else "ok"
        ch2_reason="inherited_from_relay"
        relay_channels.append(dict(step=2,channel="free_lookup",label=relay.LABELS["free_lookup"],
            status=ch2_status,added=ch2_prev.get("added",0),duplicates_dropped=ch2_prev.get("duplicates_dropped",0),
            total_after=len(rows),reason=ch2_reason))
    elif stopped_at:
        relay_channels.append(dict(step=2,channel="free_lookup",label=relay.LABELS["free_lookup"],
            status="skipped",added=0,duplicates_dropped=0,total_after=len(rows),reason="goal_met_earlier"))
    elif a.offline or cached:
        relay_channels.append(dict(step=2,channel="free_lookup",label=relay.LABELS["free_lookup"],
            status="skipped",added=0,duplicates_dropped=0,total_after=len(rows),
            reason=("offline" if a.offline else "cached")))
    else:
        if "tiktok" in platforms and not a.target_only:
            official,_=lookup.top_ads(req,a,terms,hints["tiktok"])
            seen_fp=set(progress["fingerprints"])
            used_tok=set(progress["visited"])
            for ad in official[:(a.goal or a.limit)]:
                if not plain(ad["publisher"]) or not plain(ad["body"]):
                    continue
                ad.update(detail_checked=True,country_basis="region",provider="tiktok_top_ads")
                ad_keys={expansion.key(ad),expansion.identity(ad)}
                ad_ids=relay._row_id_tokens(ad)
                if (ad_keys & seen_fp) or (ad_ids and (ad_ids & used_tok)):
                    skips.append(dict(platform="tiktok",cause="duplicate",source_url=ad.get("source_url","")))
                    continue
                seen_fp.update(ad_keys)
                used_tok.update(ad_ids)
                rows.append(ad)
        if not a.official_only and not a.links_only:
            api_platforms=[p for p in platforms if p not in ("snapchat","google","linkedin")]
            if "facebook" in platforms and a.category:
                rows.extend(media(req,a,cfg["core"] if a.goal else terms,cfg=cfg,
                                  seen=progress["fingerprints"],posts=meta_ids(rows)))
            if not a.target_only and api_platforms and (not a.goal or len(rows)<a.goal):
                engine=volume if a.goal else expansion
                r_extra,s_extra,l_extra=engine.run(req,a,api_platforms,cfg,progress,rows,ideas,hints)
                rows=r_extra
                skips.extend(s_extra)
                log.extend(l_extra)
            sparse=a.goal and len(rows)<a.goal
            if "facebook" in platforms and not a.catalog_only and not a.category and (sparse or not any(r["platform"]=="facebook" for r in rows)):
                extra=media(req,a,cfg["core"] if a.goal else terms,cfg=cfg,
                            remaining=max(1,a.goal-len(rows)) if a.goal else None,
                            seen=progress["fingerprints"],posts=meta_ids(rows))
                if a.goal and extra:
                    # At the cap, trade one surplus hit only to complete a missing platform.
                    rows=rows[:a.goal-len(extra)]+extra
                    progress["fingerprints"]=sorted(set(progress["fingerprints"])|{
                        f(hit) for hit in extra for f in (expansion.identity,expansion.key)})
                    volume.checkpoint(a,req,rows)
                elif not a.goal:
                    rows.extend(extra)
        ch2_new_rows=[r for r in rows if id(r) not in ch2_before_ids]
        ch2_added=len(ch2_new_rows)
        ch2_sources=dict(Counter(r.get("provider","unknown") for r in ch2_new_rows))
        ch2_stage_skips=skips[ch2_skips_before:]
        ch2_dupes=sum(1 for s in ch2_stage_skips if s.get("cause") in ("duplicate","duplicate_or_filtered","duplicate_post"))
        ch2_filtered=len(ch2_stage_skips)-ch2_dupes
        ch2_checks=req.log[ch2_checks_before:]
        ch2_recovered={e["retry_of"] for e in req.log if "retry_of" in e and e["result"]=="read"}
        ch2_unrecovered_fail=[e for idx,e in enumerate(req.log)
                              if idx>=ch2_checks_before and idx not in ch2_recovered and e.get("result")=="unavailable"]
        ch2_reads=[e for idx,e in enumerate(req.log)
                   if idx>=ch2_checks_before and e.get("result")=="read"]
        if ch2_added>0:
            ch2_status,ch2_reason="ok","ok"
        elif a.links_only:
            ch2_status,ch2_reason="skipped","links_only"
        elif a.official_only:
            ch2_status,ch2_reason="skipped","official_only"
        elif not ch2_checks and not any(p in ("facebook","tiktok") for p in platforms):
            ch2_status,ch2_reason="skipped","free_lookup_platform_unsupported"
        elif any(e.get("reason")=="HTTP 429" for e in ch2_unrecovered_fail):
            ch2_status,ch2_reason="unavailable","rate_limited"
        elif ch2_unrecovered_fail and not ch2_reads:
            ch2_status,ch2_reason="unavailable","source_unavailable"
        elif ch2_unrecovered_fail and ch2_reads:
            ch2_status,ch2_reason="no_match","source_incomplete"
        elif req.count>=req.budget:
            ch2_status,ch2_reason="no_match","request_limit"
        elif (ch2_dupes+ch2_filtered)>0:
            ch2_status,ch2_reason="no_match","all_filtered_or_duplicate"
        else:
            ch2_status,ch2_reason="no_match","no_match"
        relay_channels.append(dict(step=2,channel="free_lookup",label=relay.LABELS["free_lookup"],
            status=ch2_status,added=ch2_added,duplicates_dropped=ch2_dupes,
            filtered_out=ch2_filtered,requests=len(ch2_checks),sources=ch2_sources,
            total_after=len(rows),reason=ch2_reason))
    if a.goal and len(rows)>=a.goal and not stopped_at:
        stopped_at="free_lookup"
    # Channel 3: host_browser visible official page import (no script scraping)
    ch3_added=pre_dialog_added
    ch3_dupes=0
    ch3_sources=dict(Counter(r.get("provider","unknown") for r in rows if r.get("country_basis")=="host_filter")) if pre_dialog_added else {}
    ch3_before_ids={id(r) for r in rows}
    browser_urls=[]
    if stopped_at:
        ch3_status,ch3_reason="skipped","goal_met_earlier"
    elif getattr(a,"browser_import",None):
        imported,filtered_imp=relay.load_browser_import(a.browser_import,a.country,platforms,cfg)
        seen_set=set(progress["fingerprints"])
        used_set=set(progress["visited"])
        # Seed seen/used from already-collected Channels 1-2 rows for strict cross-channel dedupe.
        for existing in rows:
            seen_set.update((expansion.key(existing),expansion.identity(existing)))
            used_set.update(relay._row_id_tokens(existing))
        add3,dup3=relay.merge_rows(rows,imported,seen_set,used_set,limit=a.goal or None)
        for r in rows:
            if id(r) not in ch3_before_ids:
                pv=r.get("provider","unknown")
                ch3_sources[pv]=ch3_sources.get(pv,0)+1
        progress["fingerprints"]=sorted(seen_set)
        progress["visited"]=sorted(used_set)
        ch3_added+=add3
        ch3_dupes+=dup3+filtered_imp
        browser_import_used=True
        if a.goal:
            volume.checkpoint(a,req,rows)
        if ch3_added>0:
            ch3_status,ch3_reason="ok","ok"
        else:
            ch3_status,ch3_reason="no_match","all_filtered_or_duplicate"
    elif pre_dialog_added>0:
        ch3_status,ch3_reason="ok","ok"
        browser_import_used=True
    else:
        ch3_status,ch3_reason="skipped","no_browser_import_supplied"
        if a.goal and len(rows)<a.goal:
            browser_urls=relay.browser_routes(cfg["terms"],a.country,platforms)
    relay_channels.append(dict(step=3,channel="host_browser",label=relay.LABELS["host_browser"],
        status=ch3_status,added=ch3_added,duplicates_dropped=ch3_dupes,
        sources=ch3_sources,total_after=len(rows),reason=ch3_reason))
    if a.goal and len(rows)>=a.goal and not stopped_at:
        stopped_at="host_browser"
    # Channel 4: Scavio (paid optional enhancement, OFF by default; asks user with estimated credits)
    if stopped_at:
        ch4_entry=dict(step=4,channel="scavio",label=relay.LABELS["scavio"],
            status="skipped",added=0,duplicates_dropped=0,total_after=len(rows),
            estimated_credits=0,credit_rate="1 积分/次",reason="goal_met_earlier")
    elif a.offline or cached or a.links_only or a.official_only or getattr(a,"catalog_only",False):
        why=("offline" if a.offline else "cached" if cached else "links_only" if a.links_only
             else "official_only" if a.official_only else "catalog_only")
        ch4_entry=dict(step=4,channel="scavio",label=relay.LABELS["scavio"],
            status="skipped",added=0,duplicates_dropped=0,total_after=len(rows),
            estimated_credits=0,credit_rate="1 积分/次",reason=why)
    else:
        seen_set=set(progress["fingerprints"])
        used_set=set(progress["visited"])
        for existing in rows:
            seen_set.update((expansion.key(existing),expansion.identity(existing)))
            used_set.update(relay._row_id_tokens(existing))
        ch4_entry,scavio_prompt=relay.run_scavio_stage(a,platforms,cfg,target_n,rows,seen_set,used_set)
        progress["fingerprints"]=sorted(seen_set)
        progress["visited"]=sorted(used_set)
        if ch4_entry["status"]=="awaiting_user_approval":
            scavio_awaiting=True
        if ch4_entry["added"]>0 and a.goal:
            volume.checkpoint(a,req,rows)
        if a.goal and len(rows)>=a.goal and not stopped_at:
            stopped_at="scavio"
    relay_channels.append(ch4_entry)
    if a.goal and a.links_only:
        import volume
        rows=volume.distinct_links(rows,cfg,a.goal,platforms)
    if not a.goal and dialogs:
        selected=[]
        fingerprints=set()
        for row in rows:
            stamp=expansion.identity(row)
            if stamp not in fingerprints and sum(r["platform"]==row["platform"] for r in selected)<a.limit:
                selected.append(row)
                fingerprints.add(stamp)
        rows=selected
    if a.links_only or dialogs:
        progress["fingerprints"]=sorted(set(progress["fingerprints"])|{f(r) for r in rows for f in (expansion.key,expansion.identity)})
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
    recovered={e["retry_of"] for e in req.log if "retry_of" in e and e["result"]=="read"}
    active=[v for i,v in enumerate(req.log) if i not in recovered and v["step"] not in ("host_link","benchmark_leads","gallery","brand_directory","public_list","public_index","advertiser_archive")]
    for p in platforms:
        hits=[r for r in rows if r["platform"]==p]
        logs=[v for v in active if v["platform"]==p]
        counts[p]=dict(official=sum(r["country_basis"] in ("region","official_api") for r in hits),
                       references=sum(r["country_basis"] not in ("region","official_api") for r in hits),
                       seen=sum(r["country_basis"]=="seen" for r in hits),
                       targeted=sum(r["country_basis"]=="target" for r in hits),matches=len(hits))
        if any(r["country_basis"]=="official_api" for r in hits):
            counts[p]["official_api"]=sum(r["country_basis"]=="official_api" for r in hits)
        if any(r["country_basis"]=="host_filter" for r in hits):
            counts[p]["host_dialogs"]=sum(r["country_basis"]=="host_filter" for r in hits)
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
    if link_report and req.log and not a.offline:
        http="reachable" if any(e["result"]=="read" for e in req.log) else "unconfirmed"
    if not rows and not active and link_report and not a.offline:
        http=("reachable" if any(e["result"]=="read" for e in req.log) else "unconfirmed" if req.log else "not_attempted")
        code="creative_only" if ideas else "unavailable" if req.log and http=="unconfirmed" else "unverified_links"
        outcomes["facebook"]="只取得地区未核的创意" if ideas else "已提交链接，未取得可用于本市场的证据"
    if code=="no_match" and any(v["result"]=="unavailable" for i,v in enumerate(req.log) if i not in recovered):
        code="incomplete"
    if "facebook" in platforms and not a.target_only:
        for q in terms[:8]:
            queries.append('site:facebook.com/ads/library/ "'+q+'"')
            if not a.official_only:
                queries.append('site:sprites.ai inurl:/ad/ "'+q+'" "'+country_name(a.country)+'"')
    state=dict(status=code,requested_country=a.country,terms=terms,observed_at=date.today().isoformat(),
               counts=counts,missing=missing,official_gaps=gaps,outcomes=outcomes,checks=req.log,
               capabilities=dict(http=http,search_links_supplied=any(hints.values()),browser_used=browser_import_used,api_used=api_called or ch4_entry.get("credits_used",0)>0),
               queries=queries,request_limit_reached=req.count>=req.budget,truncated=True,
               country_basis=TYPES,product_review_required=True,
               host_tools={k:(k in a.host_tools if a.host_tools is not None else None) for k in ("search","read","browser")},
               scope_digest=n.digest([terms,a.country,platforms,rows]))
    relay_info=relay.build_summary(target_n,relay_channels,stopped_at,len(rows),
                                   browser_urls=browser_urls,scavio_prompt=scavio_prompt)
    state["relay"]=relay_info
    if browser_import_used:
        state["capabilities"]["host_dialogs_supplied"]=True
    official_cov=official_apis.coverage_guidance(a.country,platforms)
    if api_notes:
        official_cov["runtime_codes"]=list(dict.fromkeys(api_notes))
    state["official_coverage"]=official_cov
    state.update(plan=cfg,progress=progress,searches=log,skipped=skips,
                 idea_count=len(ideas),history_count=len(history),ideas_digest=n.digest(ideas))
    if a.other_leads and not progress.get("lead_count"):
        progress["lead_count"]=len(a.other_leads)
    if a.goal:
        state["proof_version"]=2
        volume.annotate(state,rows,a.goal,req.budget)
        code=state["status"]
    if link_report:
        state["host_links"]=link_report
        state["capabilities"]["host_dialogs_supplied"]=bool(dialogs)
    state["feedback_version"]=1
    state["audit_digest"]=audit_digest(state)
    state["reason_codes"]=reason_codes(code,missing,rows,req.log,state.get("volume"),len(ideas))
    if any(link["result"]=="conflict" for link in link_report):
        state["reason_codes"].append("LINK_CONFLICT")
    if code=="unverified_links":
        state["reason_codes"].append("UNVERIFIED_LINK")
    if req.count>=req.budget:
        state["reason_codes"].append("REQUEST_LIMIT")
    if scavio_awaiting and a.goal and len(rows)<a.goal:
        state["reason_codes"].append("AWAITING_SCAVIO_APPROVAL")
    state["diagnostic"]=diagnose(req,code,missing,outcomes)
    state["diagnostic"].update(coverage=coverage(req.log),reason_codes=state["reason_codes"])
    state["diagnostic"].update(http=http,counts=counts,request_limit_reached=req.count>=req.budget,
                               idea_count=len(ideas),history_count=len(history),
                               official_coverage=official_cov,relay=relay.diagnostic_summary(relay_info))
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
    elif a.other_leads:
        n.write_json(a.out/"leads.json",a.other_leads)
    if link_report:
        n.write_json(a.out/"link-report.json",link_report)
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
    print(json.dumps(dict(status=code,reason_codes=state["reason_codes"],counts=counts,missing=missing,http=http,ideas=len(ideas),history=len(history),diagnosis=state["diagnostic"]["codes"],**({"volume":state["volume"]} if a.goal else {})),ensure_ascii=False))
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


def target_market(label):
    # A region prefix is valid only for an explicitly known subdivision.
    if not isinstance(label,str):
        return "??"
    if re.fullmatch(r"(?:Northern Ireland|England|Scotland|Wales), United Kingdom",label.strip(),re.I):
        return "GB"
    return sources.region_code(label)


def media_ads(raw,terms,cc,*,headlines=False):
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
            if (not isinstance(countries,list) or not isinstance(ad.get("platforms"),list)
                    or "facebook" not in ad["platforms"] or
                    not any(target_market(c)==cc for c in countries)
                    or not isinstance(key,str) or not re.fullmatch("[0-9]{6,25}",key)
                    or not plain(brand) or not slug(brand)):
                continue
            headline=ad.get("title")
            if not match(ad.get("body"),brand,terms) and not (headlines and match(headline,brand,terms)):
                continue
            pair=("/ad/"+slug(brand)+"-"+key,brand)
            options.append(pair+(headline if plain(headline) else "",) if headlines else pair)
    return options


def media_detail(raw,path,name,terms,cc,headline=""):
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
            or not any(target_market(c)==cc for c in fields)
            or not re.fullmatch(r"[1-9][0-9]* targeted",lines[lines.index("Countries")+1])):
        return None
    copy="\n".join(lines[label+1:stop])
    meta=dict(official_url=d.FB+"?id="+key,first_seen=lines[lines.index("First seen")+1])
    result=row("facebook","media_ads_library",key,url,name,copy,cc,"target",terms,**meta)
    # A headline is a separate visible field, never concatenate it to invent new copy.
    if (not result and headline and brand>=3 and lines[brand-3]==headline
            and d.hit(headline,terms) and lines.count(headline)==1):
        result=row("facebook","media_ads_library",key,url,name,headline,cc,"target",terms,
                   matched_field="headline",**meta)
    return result


def media_index(proxy,terms,limit=3):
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
    return ["/advertisers/"+label for _,label in sorted(hits)[:limit]]


def media(req,args,terms,*,cfg=None,remaining=None,seen=(),posts=()):
    import expansion as ex
    cc=args.country
    bulk=bool(getattr(args,"goal",None)) and cfg is not None
    limit=min(remaining or args.goal,40) if bulk else 1
    max_details=min(48,limit+8) if bulk else 3
    # Leave room for the other platform and the general search on a category-first run.
    stop=min(req.budget,req.count+(min(52,req.budget//2) if args.category else 50)) if bulk else req.budget
    hits=[]
    keys=set(posts)
    fingerprints=set(seen)
    checked=set()
    preferred=[]
    def done():
        return len(hits)>=limit or len(checked)>=max_details or req.count>=stop or MEDIA in req.stopped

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
            return media_ads(raw,terms,cc,headlines=bulk)
        if done():
            return True
        options=attempt(req,"facebook",MEDIA,kind,discover_cards) or []
        if options==["no_coverage"]:
            req.log[-1].update(hits=0,reason="no_coverage")
            return False
        for link,name,*headline in options:
            if done():
                break
            key=link.rsplit("-",1)[1]
            if key in keys:
                continue
            keys.add(key)
            checked.add(key)
            found=attempt(req,"facebook",MEDIA,"target_detail",lambda:media_detail(
                get(MEDIA,link,req.proxy(MEDIA,args.proxy)),link,name,terms,cc,*headline))
            if found and not (bulk and (ex.reason(found,cfg) or conflict(found["publisher"],found["body"],cc))):
                tokens={ex.identity(found),ex.key(found)}
                if not tokens & fingerprints:
                    hits.append(found)
                    fingerprints.update(tokens)
                    preferred.append(name)
        return True
    # In volume mode, prefer the market and explicitly named brands. Failure on
    # a broad category page must not consume the only chance to check that market.
    if args.category and not bulk:
        visit("/facebook-ads/"+args.category,"public_cards")
    name=slug(country_name(cc))
    if not done() and name and not visit("/facebook-ads/country/"+name,"country_page"):
        return hits
    if not done():
        # Additional directories supply only search terms, not verified placements.
        related=[x["publisher"] for x in getattr(args,"other_leads",[]) if
                 x.get("provider")=="openadlibrary" and x.get("country")==cc and
                 x.get("platform")=="meta" and ex.safe(x.get("publisher"))]
        words=ex.distinct(cfg["brands"]+preferred+related[:4]+terms) if bulk else terms
        paths=attempt(req,"facebook",MEDIA,"advertiser_index",lambda:media_index(req.proxy(MEDIA,args.proxy),words,14 if bulk else 3)) or []
        for path in paths:
            if done():
                break
            visit(path,"public_cards")
    if args.category and bulk and not done():
        visit("/facebook-ads/"+args.category,"public_cards")
    return hits


def audit_digest(state):
    parts=[state[k] for k in ("scope_digest","progress","plan","ideas_digest","searches","skipped")]
    if state.get("proof_version")==2:
        parts.extend([state["volume"],state["counts"],state["checks"],state["status"]])
    if "feedback_version" in state:
        parts.append(state["feedback_version"])
    if "host_links" in state:
        parts.append(state["host_links"])
    return n.digest(parts)

def selection(folder,keep):
    """Bind an explicit relevance decision to one search, without changing retrieval evidence."""
    if (folder/"partial.json").exists():
        raise ValueError("Search has not completed")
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
        if r.get("region_codes") is not None or r.get("evidence_basis")=="public_html_region_list":
            evidence=evidence and sources.valid_regions(r)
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
    if state.get("feedback_version"):
        flags=[]
        if missing:
            flags.append("GAP_PLATFORM")
        if goal and len(peers)<goal:
            flags.append("BELOW_GOAL")
        if len(peers)==1:
            flags.append("SINGLE_SAMPLE")
        if not peers:
            flags.append("NO_SELECTION")
        result["reason_codes"]=flags or ["REVIEWED"]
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
        import insights
        st_path=a.out/"status.json"
        relay_info=json.loads(st_path.read_text(encoding="utf8")).get("relay") if st_path.is_file() else None
        intel=insights.analyze_peers(result,relay_info)
        board_path=a.out/"peers-board.html"
        if not board_path.exists():
            board_path.write_text(insights.render_board_html(result,intel,relay_info),encoding="utf8")
        plan_path=a.out/"media-plan.md"
        if not plan_path.exists():
            import media_plan
            plan_path.write_text(media_plan.render_markdown(media_plan.build_plan(result,relay_info)),encoding="utf8")
    if peers and getattr(a,"history",None):
        history_index.record(a.history,result)
    if (missing or result.get("goal_met") is False) and "progress" in json.loads((a.out/"status.json").read_text(encoding="utf8")):
        (a.out/"GAPS.md").write_text(("未达到复核目标。 " if result.get("goal_met") is False else "")+("缺少合格同行的平台　"+", ".join(missing) if missing else "")+
            "。补充新的目标词或场景词，使用 --follow-up 指向本目录，另选输出目录。不得重复请求已停止的来源。",encoding="utf8")
    flags=result.get("reason_codes")
    if flags is None:  # Older files keep their original selection shape.
        flags=(["GAP_PLATFORM"] if missing else [])
        if len(peers)<result.get("goal",0):
            flags.append("BELOW_GOAL")
        if len(peers)==1:
            flags.append("SINGLE_SAMPLE")
        if not peers:
            flags.append("NO_SELECTION")
    from collections import Counter
    platforms=json.loads((a.out/"status.json").read_text(encoding="utf8"))["counts"]
    counts={p:sum(r["platform"]==p for r in peers) for p in platforms}
    print(json.dumps(dict(status=result["status"],kept=len(peers),missing=missing,
                          kept_by_platform=counts,evidence=dict(Counter(r["country_basis"] for r in peers)),
                          reason_codes=flags or ["REVIEWED"],
                          **({k:result[k] for k in ("goal","goal_met")} if "goal" in result else {}))))
    return 2 if missing or result.get("goal_met") is False else 0

def diagnose(req,code,missing,outcomes):
    """Small shareable report. Excludes search terms, addresses, ad text and raw errors."""
    recovered={e["retry_of"] for e in req.log if "retry_of" in e and e["result"]=="read"}
    reasons={i.get("reason","") for j,i in enumerate(req.log) if i["result"]=="unavailable" and j not in recovered}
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
    if recovered:
        messages["retry_recovered"]="临时故障重试后已读取。"
    if code=="incomplete":
        messages["incomplete"]="覆盖不完整，不能判断市场有无广告。"
    if code=="creative_only":
        messages["creative_only"]="仅取得创意参考，缺少国家证据。"
    elif code=="unverified_links":
        messages["unverified_links"]="给定链接未提供完整市场证据。"
    elif code=="cached":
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
