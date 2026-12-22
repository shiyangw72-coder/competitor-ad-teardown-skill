"""Join reviewed evidence by ad identity. Do not fetch URLs or execute input content."""
from collections import defaultdict
import json
import math
from pathlib import Path

import normalize_ads as n

MEASURES = ("objective","ctr","likes","comments","shares","countries","industry_key",
            "objective_key","video_id","duration","highlight_text")
LABELS = (("objective","目标"),("ctr","CTR 原值"),("likes","点赞"),("comments","评论"),
          ("shares","分享"),("duration","时长（秒）"),("countries","披露地区"),
          ("industry_key","行业键"),("highlight_text","平台亮点"))
LANDING = ("final_url","language","currency","promise","quote_method","action",
           "field_count","trust","min_order","consistency","redirects")


def code(row):
    return "E" + row["ad_key"][:10]


def listed(v):
    return v is not None and v != "" and v != [] and v != {}


def snippets(value):
    """Short excerpts for display. Full transcription stays in private observations."""
    if isinstance(value,dict):
        value = value.get("segments",value.get("text"))
    if isinstance(value,str):
        return n.excerpt(value)
    result = []
    for item in value if isinstance(value,list) else []:
        if not isinstance(item,dict) or not isinstance(item.get("text"),str):
            continue
        start,end = item.get("start"),item.get("end")
        if not all(type(x) in (int,float) and math.isfinite(x) for x in (start,end)) or not 0<=start<end:
            continue
        result.append(f'{start:g}–{end:g}s {n.excerpt(item["text"])}')
    return " / ".join(result if len(result)<=2 else [result[0],result[-1]])


def landing(row):
    data = row.get("landing_review")
    if not isinstance(data,dict) or data.get("visited") is not True:
        return {"visited":False}
    url = n.clean_url(data.get("final_url"))
    if not url:
        return {"visited":False,"issue":"missing_final_url"}
    out = dict(visited=True,final_url=url)
    for k in LANDING[1:]:
        v = data.get(k)
        if k=="field_count":
            if type(v) is int and v>=0:
                out[k]=v
        elif k=="redirects" and isinstance(v,list):
            out[k]=[n.clean_url(u) for u in v if n.clean_url(u)]
        elif isinstance(v,str) and v.strip():
            out[k]=v.strip()
    return out


def partition(ads):
    """Multi-market/unknown detail rows remain supporting evidence, never extra sellers."""
    markets = defaultdict(set)
    def identity(r):
        return (r["platform"],r["id"],r["as_of"])
    for r in ads:
        if r["country"]!="??" and r["id"]:
            markets[identity(r)].add(r["country"])
    primary,supplements = [],[]
    by_key = defaultdict(list)
    for r in ads:
        hits = markets.get(identity(r),set())
        tik_detail = (r["source_type"]=="tiktok_ads" and r.get("mode") in ("detail",None,""))
        meta_detail = (r["platform"] in ("meta","facebook","instagram") and
                       (r["source_type"]=="detail" or r.get("mode") in ("ad","detail") or
                        (n.scavio_record(r) and r.get("keyword")=="ad="+r["id"])))
        if hits and r["country"]=="??" and (tik_detail or meta_detail):
            verified = sorted(set(r.get("countries",[])) & hits) if tik_detail else []
            supplements.append(dict(r,matched_markets=verified))
            continue
        primary.append(r)
        by_key[r["ad_key"],r["as_of"]].append(r)

    # A sparse detail row must not erase the only known name. Keep provenance.
    for group in by_key.values():
        named = sorted((r for r in group if r["publisher"]),
                       key=lambda r:(r["publisher"],r["origin"],r["row"]))
        names = sorted({a["publisher"] for a in named})
        for r in group:
            if len(names)>1:
                r["publisher_conflict"] = names
            elif len(names)==1 and not r["publisher"]:
                src = named[0]
                r["reported_publisher"] = ""
                r["publisher"] = src["publisher"]
                r["publisher_origin"] = dict(origin=src["origin"],row=src["row"])
                r["fingerprint"] = n.fingerprint(r)
    return primary,supplements


def enrich(ads, supplements, notes=None):
    """Merge only matching records. Transcripts and provenance are inseparable."""
    grouped = defaultdict(list)
    by_id = defaultdict(list)
    for r in ads:
        grouped[r["ad_key"],r["as_of"]].append(r)
    for r in supplements:
        by_id[r["platform"],r["id"],r["as_of"]].append(r)
    result = {}
    for key,rows in grouped.items():
        r=rows[0]
        extras = [a for a in by_id.get((r["platform"],r["id"],r["as_of"]),[])
                  if r["platform"]=="tiktok" and r["country"] in a["matched_markets"]]
        ordered=sorted(rows+extras,key=lambda v:(v.get("mode")!="detail",v["fingerprint"],
                         n.dump([v.get("transcript"),v.get("transcript_source"),v.get("landing_review")])))
        entry={}
        for k in MEASURES+("subtitles","link_url","publisher_origin","publisher_conflict"):
            value=next((a[k] for a in ordered if listed(a.get(k))),None)
            if value is not None:
                entry[k]=value
        entry["landing_review"]=next((landing(a) for a in ordered if landing(a)["visited"]),{"visited":False})
        reviewed=(notes or {}).get(key,{})
        for k in ("landing_review","subtitles"):
            if k in reviewed:
                entry[k]=reviewed[k]
        candidates=[a for a in [reviewed]+ordered if listed(a.get("transcript"))]
        if candidates:
            chosen=candidates[0]
            entry["transcript"]=chosen["transcript"]
            source=chosen.get("transcript_source")
            entry["transcript_source"]=source.strip() if isinstance(source,str) and source.strip() else "未注明来源"
            if chosen is reviewed:
                entry["transcript_origin"]="notes"
            else:
                entry["transcript_origin"]=dict(origin=chosen["origin"],row=chosen["row"])
            if any(other["transcript"]!=chosen["transcript"] for other in candidates[1:]):
                entry["transcript_conflict"]=True
        entry["evidence_rows"]=[{"origin":a["origin"],"row":a["row"],"source":a["source_type"],
                                 "page":a.get("source_page"),"fingerprint":a["fingerprint"]}
                                for a in ordered]
        # Keep one ad card but make alternative observations discoverable.
        versions={}
        for a in ordered:
            if (a["relevant"] is False or n.is_catalog(a)
                    or a["source_type"] in ("search_result","organic")):
                continue
            if n.first_copy(a):
                versions.setdefault(a["fingerprint"],dict(origin=a["origin"],row=a["row"]))
        if len(versions)>1:
            entry["copy_versions"]=list(versions.values())
        entry["market_scope"]="ad" if len(entry.get("countries",[]))>1 else "reported"
        result[key]=entry
    return result


def fields(row):
    pairs=[]
    for key,label in LABELS:
        v=row.get(key)
        if listed(v):
            pairs.append((label,", ".join(map(str,v)) if isinstance(v,list) else str(v)))
    if row.get("copy_versions"):
        locs=row["copy_versions"]
        pairs.append(("同编号文案记录",f'共 {len(locs)} 组，分别见 '+ "、".join(
                     f'{loc["origin"]} 第 {loc["row"]} 条' for loc in locs)))
    if row.get("publisher_origin"):
        src=row["publisher_origin"]
        pairs.append(("发布者来源",f'{src["origin"]} 第 {src["row"]} 条'))
    if row.get("publisher_conflict"):
        pairs.append(("发布者待核"," / ".join(row["publisher_conflict"])))
    if row.get("transcript_conflict"):
        pairs.append(("转写有差异","展示补充转写，原记录保留在快照中" if row.get("transcript_origin")=="notes"
                      else "来源文字不一致，需回听核对"))
    if row.get("market_scope")=="ad":
        pairs.append(("指标范围","多地区广告整体数据，未拆到单个国家"))
    for key,label in (("transcript","口播转写短摘"),("subtitles","画面字幕短摘")):
        quote=snippets(row.get(key))
        if quote:
            pairs.append((label,quote))
    if row.get("transcript_source"):
        pairs.append(("转写来源",row["transcript_source"]))
    page=row.get("landing_review") or {}
    if page.get("visited"):
        for k,label in (("final_url","已访落地页（输入声明，需附核验材料）"),("promise","首屏承诺"),("quote_method","报价方式"),
                        ("action","承接动作"),("field_count","表单字段数"),("trust","背书"),
                        ("min_order","起订量"),("consistency","广告与页面一致性"),
                        ("language","页面语言"),("currency","币种")):
            if listed(page.get(k)):
                pairs.append((label,str(page[k])))
    elif row.get("link_url"):
        pairs.append(("落地页","有链接，未核实页面内容"))
    return pairs


def apply_notes(ads, paths):
    if not paths:
        return {}
    updates=defaultdict(dict)
    index=defaultdict(list)
    for r in ads:
        index[code(r)].append(r)
    used=set()
    for path in paths:
        items=json.loads(Path(path).read_text(encoding="utf-8-sig"))
        for item in items if isinstance(items,list) else [items]:
            if not isinstance(item,dict) or not isinstance(item.get("ref"),str):
                raise ValueError("Expected an evidence object with a ref")
            matches=index.get(item["ref"],[])
            if not matches:
                raise ValueError("Unknown evidence reference")
            current=max(a["as_of"] for a in matches)
            target=next(a for a in matches if a["as_of"]==current)
            if any(item.get(k)!=target[k] for k in ("platform","country","id","as_of")):
                raise ValueError("Evidence identity or observation date differs")
            if listed(item.get("transcript_source")) and not listed(item.get("transcript")):
                raise ValueError("Transcript source requires text in the same note")
            if listed(item.get("transcript_source")) and not isinstance(item["transcript_source"],str):
                raise ValueError("Expected a text transcript source")
            for k in ("transcript","transcript_source","subtitles","landing_review"):
                if k not in item or not listed(item[k]):
                    continue
                if k=="transcript":
                    if isinstance(item[k],(dict,list)):
                        from transcribe import segments
                        item[k]=segments(item[k])
                    elif not isinstance(item[k],str) or not item[k].strip():
                        raise ValueError("Empty transcript")
                if k=="landing_review":
                    if not isinstance(item[k],dict):
                        raise ValueError("Expected an object for landing_review")
                    if item[k].get("visited") is not True:
                        continue
                    if not landing(item)["visited"]:
                        raise ValueError("Visited page requires an actual final_url")
                    item[k]=landing(item)
                if (item["ref"],k) in used:
                    raise ValueError("Duplicate note for this reference and field")
                used.add((item["ref"],k))
                updates[target["ad_key"],current][k]=n.sanitize(item[k])
    return dict(updates)


def export(out, ads, extra):
    seen=set()
    records,template=[],[]
    for r in sorted(ads,key=lambda a:a["as_of"],reverse=True):
        if r["ad_key"] in seen:
            continue
        seen.add(r["ad_key"])
        identity=dict(ref=code(r),**{k:r[k] for k in ("platform","country","id","as_of")})
        data=extra[r["ad_key"],r["as_of"]]
        records.append(dict(identity,publisher=r["publisher"],**data))
        form=dict(visited=False,**{k:None for k in LANDING})
        template.append(dict(identity,landing_review=form,transcript=None,transcript_source=None,subtitles=None))
    n.write_json(out/"evidence.json",records)
    n.write_json(out/"evidence-template.json",template)
    lines=["# 落地页与视频证据","","未访问时保留未核实。转写与字幕独立于广告正文。","",
           "| 编号 | 广告主 | 平台 | 地区 | 观察日 | 落地页 | 首屏承诺 | 报价 | 承接 | 字段数 | 口播转写 | 转写来源 | 字幕 |",
           "|"+"---|"*13]
    for r in records:
        page=r["landing_review"]
        vals=[r["ref"],r["publisher"],r["platform"],r["country"],r["as_of"],page.get("final_url","未核实"),page.get("promise"),
              page.get("quote_method"),page.get("action"),page.get("field_count"),
              snippets(r.get("transcript")),(r.get("transcript_source") or "")+
              ("（另有不同转写，待核）" if r.get("transcript_conflict") else ""),snippets(r.get("subtitles"))]
        lines.append("| "+" | ".join(n.md(v if listed(v) else "未见") for v in vals)+" |")
    (out/"evidence.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
