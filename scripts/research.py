"""Evidence-based candidate screening, page sampling and independent-entity accounting."""
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit,unquote
import json
import re
import statistics
import unicodedata

import normalize_ads as n
import evidence
import sampling

TERMS = ("include","adjacent","exclude","seasonal")
STATES = ("direct","adjacent","exclude","unknown")
GENERIC = {"the","my","our","new","best","store","shop","online","official","group","global","brand",
           "services","home","company","fashion","international","co","limited","inc","ltd"}

def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))

def fold(text):
    return " ".join(re.findall(r"[^\W_]+",unicodedata.normalize("NFKC",str(text)).casefold()))

def profile(path=None, product=""):
    cfg=read(path) if path else {}
    if not isinstance(cfg,dict):
        raise ValueError("Expected a JSON profile object")
    if cfg.get("report_language","zh") not in ("zh","en","es"):
        raise ValueError("Available report labels: zh, en, es")
    if product:
        cfg["product"]=product
    if not isinstance(cfg.get("product",""),str):
        raise ValueError("Invalid product")
    if cfg.get("product") and not cfg.get("include"):
        cfg["include"]=[cfg["product"]]
    for k in TERMS:
        items=cfg.get(k,[])
        if not isinstance(items,list) or not all(isinstance(x,str) and fold(x) for x in items):
            raise ValueError(k+" must be an array of literal terms")
    for k in ("aliases","facts"):
        if not isinstance(cfg.get(k,{}),dict) or not all(isinstance(v,str) and v.strip()
                 for v in cfg.get(k,{}).values()):
            raise ValueError(k+" must map labels to text")
    for k in ("goal_groups","goal_brands"):
        if k in cfg and (type(cfg[k]) is not int or cfg[k]<1):
            raise ValueError(k+" must be positive")
    return cfg

def terms(text,words):
    def match(word):
        w=fold(word)
        if re.search(r"[\u3040-\u30ff\u3400-\u9fff\u0e00-\u0e7f]",w):
            return w in text
        return (" "+w+" ") in (" "+text+" ")
    return [w for w in words if match(w)]

def classify(row,cfg):
    # Never match on the query itself. It would make every hit appear relevant.
    material=[t["text"] for t in n.text_slots(row)]+[row.get("segment","")]
    material += [unquote(urlsplit(u).path) for u in row.get("destinations",[]) if n.clean_url(u)]
    text=fold(" ".join(material))
    cues={k:terms(text,cfg.get(k,[])) for k in TERMS}
    positive=bool(cues["include"])
    if n.is_catalog(row):
        label="catalog"
    elif positive and (cues["exclude"] or cues["adjacent"]):
        label="unknown"
    elif cues["exclude"]:
        label="exclude"
    elif cues["adjacent"]:
        label="adjacent"
    elif positive:
        label="direct"
    elif row.get("auto_relevant") is not None:
        label="direct" if row["auto_relevant"] else "exclude"
    else:
        label="unknown"
    return label,cues

def brand_groups(rows,cfg):
    """Conservative clusters. Name similarity never establishes ownership."""
    parents={}
    def root(x):
        parents.setdefault(x,x)
        while parents[x]!=x:
            parents[x]=parents[parents[x]]
            x=parents[x]
        return x
    def join(a,b):
        x,y=sorted([root(a),root(b)])
        parents[y]=x
    aliases={fold(k):fold(v) for k,v in cfg.get("aliases",{}).items()}
    prefixes=defaultdict(set)
    members=defaultdict(set)
    tokens=[]
    for a in rows:
        name=fold(a["publisher"])
        first=name.split()[0] if name else ""
        keys=["ad:"+a["ad_key"]]
        if name:
            keys.append("name:"+name)
        if name in aliases:
            keys.append("name:"+aliases[name])
        if len(first)>=4 and first not in GENERIC:
            prefixes[first].add(name)
        if a.get("page_id"):
            keys.append("page:"+a["platform"]+":"+a["page_id"])
        host=urlsplit(n.clean_url(a.get("link_url"))).hostname or ""
        host=host.removeprefix("www.")
        if host and host not in {"wa.me","api.whatsapp.com","www.facebook.com","facebook.com","m.me",
                "instagram.com","linktr.ee","t.me","youtube.com","youtu.be","forms.gle","docs.google.com","bit.ly","amazon.com"}:
            keys.append("host:"+host)
        if a.get("entity_id"):
            keys.append("entity:"+fold(a["entity_id"]))
        tokens.append((a,first,keys))
        for k in keys[1:]:
            join(keys[0],k)
    for a,first,keys in tokens:
        if len(prefixes[first])>1:
            join(keys[0],"prefix:"+first)
    for a,_,keys in tokens:
        cluster=root(keys[0])
        if a["publisher"]:
            members[cluster].add(a["publisher"])
        a["brand_cluster"]=n.digest(cluster)
    ids=defaultdict(set)
    for a,_,keys in tokens:
        if a.get("entity_id"):
            ids[root(keys[0])].add(fold(a["entity_id"]))
    for a,_,keys in tokens:
        cluster=root(keys[0])
        basis=a.get("entity_basis","")
        valid=bool(fold(a.get("entity_id","")) not in ("","unknown","na","none","待核")
                   and len(basis.strip())>=6 and not re.search(r"未核|待核|unknown|todo|仅名称|仅主页",basis,re.I)
                   and re.search(r"https?://[^ /]+/|(?:register|registry|filing|登记|注册|备案|档案|执照|证照|企业号|registro|编号|许可证).{0,40}[0-9]",basis,re.I)
                   and len(ids[cluster])==1
                   and not a.get("publisher_conflict") and a["publisher"])
        a["verified_entity"]=a["brand_cluster"] if valid else ""
    return [dict(cluster=n.digest(k),names=sorted(v),conflict=len(ids[k])>1)
            for k,v in sorted(members.items()) if len(v)>1 or len(ids[k])>1]

def key(r):
    return (r["country"],r["platform"],r["keyword"])

def ref_key(r):
    return (evidence.code(r),r["as_of"],r["fingerprint"],r["keyword"])

def prepare(rows,cfg,log,decisions=None,rejects=None):
    updates={}
    if decisions:
        data=read(decisions)
        if not isinstance(data,list):
            raise ValueError("Expected a review table")
        for item in data:
            ident=tuple(item[k] for k in ("ref","as_of","fingerprint","keyword"))
            if ident in updates:
                raise ValueError("Duplicate screening decision")
            updates[ident]=item
    used=set()
    template={}
    strict=bool(cfg or decisions or any(r["relevant"] is not None or r["auto_relevant"] is not None for r in rows))
    for r in rows:
        label,cues=classify(r,cfg)
        r["screen"]=label
        r["cues"]=cues
        if r["auto_relevant"] is None or cfg.get("include"):
            r["auto_relevant"]={"direct":True,"exclude":False,"adjacent":False}.get(label)
        ident=ref_key(r)
        item=updates.get(ident,{})
        if item:
            used.add(ident)
            choice=item.get("decision","unknown")
            if choice not in STATES or not isinstance(item.get("reason",""),str):
                raise ValueError("Bad review decision")
            reason=item.get("reason","").strip()
            if choice!="unknown" and (len(fold(reason))<3 or fold(reason) in ("unknown","todo","待核实","待补充","placeholder")):
                raise ValueError("Explain a screening decision")
            r["relevant"]={"direct":True,"exclude":False,"adjacent":False}.get(choice)
            r["review_reason"]=item.get("reason","")
            for k in ("entity_id","entity_basis","seller","angle"):
                if k in item:
                    if not isinstance(item[k],str):
                        raise ValueError("Expected text for "+k)
                    r[k]=item[k].strip()
        else:
            choice={True:"direct",False:"exclude",None:"unknown"}[r["relevant"]]
        if choice=="direct" and (label in ("adjacent","exclude") or
                (label=="unknown" and (cues["adjacent"] or cues["exclude"]))) and not item and cfg.get("include"):
            r["relevant"]=None
            choice="unknown"
        r["decision"]=choice
        if not n.is_catalog(r):
            template.setdefault(ident,dict(ref=ident[0],as_of=r["as_of"],fingerprint=ident[2],
                keyword=r["keyword"],country=r["country"],platform=r["platform"],id=r["id"],
                publisher=r["publisher"],excerpt=n.excerpt(n.first_copy(r)),suggestion=label,cues=cues,
                decision=choice,reason=r.get("review_reason") or ("原始记录已复核" if choice!="unknown" else ""),
                seller=r["seller"],angle=r["angle"],entity_id=r["entity_id"],entity_basis=r.get("entity_basis","")))
    if used!=set(updates):
        raise ValueError("Review rows no longer match the input or observation date")
    clusters=brand_groups(rows,cfg)
    checks=sampling.audit(rows)
    noisy={(q["country"],q["platform"],q["keyword"]) for q in checks["keywords"] if q["decision"]=="separate"}
    latest={}
    for r in rows:
        latest[r["ad_key"]]=max(r["as_of"],latest.get(r["ad_key"],""))
    for r in rows:
        r["isolated_query"]=key(r) in noisy
        r["target"]=bool(latest[r["ad_key"]]==r["as_of"] and r["relevant"] is True and not n.is_catalog(r) and not r["isolated_query"]
                         and not r["date_anomaly"] and r["source_type"] not in ("organic","search_result")
                         and not r.get("reference_only"))
        r["pool_ok"]=r["target"] if strict else True
    checks["sellers"]=sampling.audit([r for r in rows if r["target"]])["sellers"]
    checks["associated_pages"]=clusters
    checks["profile"]=cfg
    checks["basis"]="reviewed" if strict else "unreviewed_baseline"
    def more_pages(q):
        pages=q.get("pages")
        if not pages:
            return False
        if not isinstance(pages,list) or not isinstance(pages[-1],dict):
            return not q.get("coverage_checked")
        return bool(pages[-1].get("has_more"))
    checks["coverage_limited"]=bool(rejects or not log or any(
        q.get("truncated") or q.get("failed_queries") or q.get("total_is_capped") or q.get("status") in ("partial","failed","error") or
        q.get("stop_reason") in ("verify_billing","credits_exhausted") or
        more_pages(q)
        for q in log if isinstance(q,dict)))
    checks["coverage_confirmed"]=bool(log and all(
        (q.get("truncated") is False or q.get("stop_reason")=="end" or q.get("coverage_checked") is True)
        for q in log))
    checks["note"]="Only verified targets enter reviewed statistics. A name cluster cannot prove independence."
    return checks,list(template.values())

def active_ok(r):
    return r["target"] and n.eligible(r) and n.parse_date(r.get("observed_at")) is not None

def market_report(groups,checks):
    by=defaultdict(list)
    for row in groups:
        by[row["country"],row["platform"]].append(row)
    result=[]
    for (cc,platform),batch in sorted(by.items()):
        stages=Counter()
        entities=Counter()
        dates=[]
        grace=crossings=0
        seasonal=defaultdict(list)
        for g in batch:
            candidates=[r for r in g["variants"] if active_ok(r)]
            if n.is_catalog(g):
                reason="catalog"
            elif not candidates:
                reps=g["variants"]
                if any(r["target"] and r["stale_observation"] for r in reps):
                    reason="older_observation"
                elif any(r["target"] for r in reps):
                    reason="status_or_date"
                elif any(r["isolated_query"] for r in reps):
                    reason="isolated_query"
                elif any(r["relevant"] is None for r in reps):
                    reason="unreviewed"
                else:
                    reason="irrelevant"
            else:
                reason="verified"
                r=min(candidates,key=n.order)
                if r["verified_entity"]:
                    entities[r["verified_entity"]]+=1
                if r["days_running"] is not None:
                    lag=r.get("scavio_grace_days") or 0
                    grace+=bool(lag)
                    crossings+=r["days_running"]-lag<90<=r["days_running"]
                    dates.append(r["days_running"])
                    seasonal["flagged" if r["cues"]["seasonal"] else "unmarked"].append(r["days_running"])
            stages[reason]+=1
            g["screen_result"]=reason
        flags=[]
        if not checks["profile"].get("seasonal"):
            flags.append("季节因素未评估")
        if not checks["profile"].get("include") or cc=="??" or platform=="unknown":
            flags.append("缺少目标行业或市场")
        if any(not r["seller"] or r["seller"].casefold()=="unknown" for g in batch for r in g["variants"] if active_ok(r)):
            flags.append("卖家类型未复核")
        if stages["verified"]<20:
            flags.append("目标样本不足20组")
        if checks["coverage_limited"] or not checks["coverage_confirmed"]:
            flags.append("覆盖不足或未确认")
        if any(q["decision"]!="reviewed" for q in checks["keywords"]
               if (q["country"],q["platform"])==(cc,platform) and q["sample_size"]):
            flags.append("关键词抽检不完整或含隔离词")
        if sum(entities.values())<stages["verified"] or len(entities)<2:
            flags.append("独立主体证据不足")
        if entities and max(entities.values())*2>stages["verified"]:
            flags.append("单一主体超过半数")
        if stages["older_observation"]:
            flags.append("存在较早观察，当前状态未知")
        if stages["unreviewed"]:
            flags.append("存在未复核组")
        if len(dates)!=stages["verified"]:
            flags.append("起始日期覆盖不足")
        if not any(q["keyword"] for q in checks["keywords"] if (q["country"],q["platform"])==(cc,platform)):
            flags.append("检索口径未披露")
        if seasonal["flagged"]:
            flags.append("含季节或促销标记，须分层复核")
        result.append(dict(country=cc,platform=platform,groups=len(batch),stages=dict(stages),
            grace=grace,grace_crossings=crossings,direct_active=stages["verified"],entities=len(entities),dated=len(dates),
            median=statistics.median(dates) if dates else None,long=sum(x>=90 for x in dates),
            seasons={k:{"dated":len(v),"median":statistics.median(v) if v else None} for k,v in seasonal.items()},
            ranking_blocks=flags))
    return result

def summary(checks):
    lines=["## 目标样本与排除明细","","只统计已确认相关且有观察日在投的非目录组。时长是观察跨度，不代表素材寿命。",""]
    labels={"older_observation":"早于截止日，当前状态未知","catalog":"目录","status_or_date":"状态或日期不足","isolated_query":"隔离词",
            "unreviewed":"待核","irrelevant":"非目标","verified":"目标在投"}
    for m in checks["verified_markets"]:
        tally="，".join(f'{labels[k]} {v}' for k,v in m["stages"].items())
        lines.extend([f'### {n.md(m["country"])} / {n.md(m["platform"])}',
                      f'共 {m["groups"]} 组。{tally}。已核独立主体 {m["entities"]} 个。',
                      f'起始日可用 {m["dated"]} 组，已观察时长中位数 {m["median"] if m["dated"] else "未知"} 天，满 90 天 {m["long"]} 组。'])
        if m["grace"]:
            lines.append(f'采用第三方日期容差 {m["grace"]} 组，其中 {m["grace_crossings"]} 组因此跨过 90 天。')
        if checks["profile"].get("seasonal"):
            for k,v in m["seasons"].items():
                lines.append(("命中季节词" if k=="flagged" else "未命中季节词")+
                    f'　{v["dated"]} 组，中位数 {v["median"] if v["dated"] else "未知"} 天。')
        lines.append(("不排名。"+"、".join(m["ranking_blocks"]) if m["ranking_blocks"]
                      else "仅通过样本门槛，仍需核对跨市场可比性。")+"\n")
    return "\n".join(lines)


def baseline(rows):
    """Describe the source as recorded, separately from reviewed, current targets."""
    # Sample statistics never promote unreviewed material to independent evidence.
    raw=[dict(r,pool_ok=True,stale_observation=False,relevant=None) for r in rows]
    markets=defaultdict(list)
    for g in n.dedupe(raw):
        markets[g["country"],g["platform"]].append(g)
    result=[]
    for (cc,network),groups in sorted(markets.items()):
        info=n.statistics_for(groups)
        sample=[g for g in groups if not n.is_catalog(g)]
        active=[g for g in sample if n.eligible(g)]
        observed=[g for g in active if g.get("observed_at") and g.get("days_running") is not None]
        days=[g["days_running"] for g in observed]
        old=[g["file_days"] for g in sample if g.get("file_days") is not None and not g["date_anomaly"]]
        result.append(dict(country=cc,platform=network,hits=info["hits"],records=info["ad_records"],
            groups=len(groups),catalog=info["catalog"],active=len(active),
            inactive=sum(g["is_active"] is False and not g["date_anomaly"] for g in sample),
            unknown=sum(g["is_active"] is None or g["date_anomaly"] for g in sample),
            publishers=len({g["publisher"] for g in sample if g["publisher"]}),
            media=dict(Counter(g["media_type"] for g in sample)),dated=len(days),
            median=statistics.median(days) if days else None,long=sum(d>=90 for d in days),
            missing_observed=sum(not g["observed_at"] for g in sample),
            file_dated=len(old),file_median=statistics.median(old) if old else None,
            file_long=sum(d>=90 for d in old),earliest=min((g["as_of"] for g in observed),default=None),
            latest=max((g["as_of"] for g in observed),default=None)))
    return result

def baseline_text(markets):
    lines=["## 原表快看（未筛选行业）","",
        "按各广告最后一次记录统计，包含待核、非目标和隔离词。不能据此排名、推断当前状态或认定独立主体。","",
        "| 地区 / 平台 | 命中 | 广告记录 | 文案组 | 目录 | 标记在投 | 停投 | 状态待核 | 有日期 | 中位天数 | ≥90 天 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for m in markets:
        vals=[m["country"]+" / "+m["platform"]]+[m[k] for k in
             ("hits","records","groups","catalog","active","inactive","unknown","dated","median")]
        vals.append(f'{m["long"]}/{m["dated"]}' if m["dated"] else None)
        lines.append("| "+" | ".join(n.md(v if v is not None else "未知") for v in vals)+" |")
    lines+=["","状态按非目录文案组统计。天数只算有真实观察日、起始日且当时标记在投的组。"]
    if not markets:
        lines.append("无可用记录。请核查输入与查询状态。")
    for m in markets:
        key=n.md(m["country"]+" / "+m["platform"])
        types="，".join(f"{n.md(k)} {v}" for k,v in m["media"].items())
        lines+=["",f'- {key}　非目录发布者名称 {m["publishers"]} 个。{types}']
        if m["dated"]:
            lines.append(f'  - 观察日范围 {m["earliest"]} 至 {m["latest"]}。')
        if m["missing_observed"]:
            lines.append(f'  - {m["missing_observed"]} 组未提供观察日，未用今天补算。')
        if m["file_dated"]:
            lines.append(f'  - 原文件自报时长 {m["file_dated"]} 组，中位数 {m["file_median"]} 天，满 90 天 {m["file_long"]} 组。仅供参考，未并入已核统计。')
    return "\n".join(lines)+"\n"

def snapshot_rows(obj):
    if obj.get("demo") or not isinstance(obj["observations"],list):
        raise ValueError("Use a non-demo snapshot with observations")
    for row in obj["observations"]:
        if not isinstance(row,dict):
            raise ValueError("Invalid snapshot observation")
        out=dict(row,is_catalog=row.get("catalog"),source_checked=row.get("checked"))
        # Old calculated durations are not original provider values.
        out.pop("days_running",None)
        for k,many in (("body","bodies"),("title","titles"),("cta","ctas")):
            if row.get(many):
                out.pop(k,None)
        yield out

