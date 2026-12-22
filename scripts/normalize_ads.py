#!/usr/bin/env python3
"""Local, auditable ad normalization. Python 3.9+, no network or extra packages."""
import argparse
import csv
import hashlib
import html
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode


def dump(v):
    return json.dumps(v, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def digest(v):
    return hashlib.sha256(dump(v).encode()).hexdigest()[:24]


def write_json(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def clean_url(v):
    """No credentials, hidden fragments, or common tokens in reports."""
    try:
        p = urlsplit(str(v or "").strip())
        if p.scheme not in ("https", "http") or not p.hostname or p.username or p.password:
            return ""
        keep = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
                if not re.search(r'token|key|auth|session|sig(nature)?$|^x-(amz|goog)-|^policy$|^expires$|^oh$|^oe$|^_nc_|secret|password|^utm_|clid$', k, re.I)]
        return urlunsplit((p.scheme, p.netloc, p.path, urlencode(keep), ""))
    except ValueError:
        return ""


def sanitize(v):
    if isinstance(v, dict):
        return {k: sanitize(t) for k, t in v.items()
                if not re.search(r'(?i)token|secret|password|cookie|api.?key|authorization', k)}
    if isinstance(v, list):
        return [sanitize(t) for t in v]
    if isinstance(v, str) and v.lower().startswith(("http://", "https://")):
        return clean_url(v)
    return v


def md(v):
    text = re.sub(r"\s+", " ", str(v if v is not None else "")).strip()
    return re.sub(r'([\\|`*\[\]_])', r'\\\1', html.escape(text, quote=False))


def safe_cell(value):
    s = str(value if value is not None else "")
    return "'" + s if s.lstrip(" \t\n\r\ufeff").startswith(("=", "+", "-", "@")) else s


def strings(v, keys=("text", "title", "name", "type", "value")):
    if isinstance(v, (tuple, list)):
        for el in v:
            yield from strings(el, keys)
    elif isinstance(v, dict):
        for k in keys:
            if v.get(k):
                yield from strings(v[k], keys)
                break
    elif isinstance(v, str) and v.strip():
        yield v.strip()


def values(d, names, keys=None):
    return list(dict.fromkeys(x for k in names.split()
                              for x in (strings(d.get(k), keys) if keys else strings(d.get(k)))))


def text_versions(d, names):
    # Preserve repeated slots within an array. Collapse identical mirrored fields only.
    result, aliases = [], set()
    for key in names.split():
        slots = tuple(strings(d.get(key)))
        if slots and slots not in aliases:
            result.extend(slots)
            aliases.add(slots)
    return result


def first(d, names, default=""):
    for name in names.split():
        v = d.get(name)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return str(v)
        s = next(strings(v), "")
        if s:
            return s
    return default


def parse_date(v):
    if not v:
        return None
    try:
        s = str(v).strip()
        if re.fullmatch(r"\d{10,13}(?:\.\d+)?", s):
            ts = float(s)
            return datetime.fromtimestamp(ts / 1000 if ts > 10**10 else ts, timezone.utc).date()
        if re.fullmatch(r"\d{4}-\d\d-\d\d(?:[T ].*)?", s):
            return date.fromisoformat(s[:10])
    except (ValueError, OSError, OverflowError):
        pass
    return None


def active_value(v):
    flag = str(v).strip().lower()
    if flag in ("1", "true", "active", "running", "live", "在投", "投放中"):
        return True
    if flag in ("0", "false", "inactive", "ended", "paused", "stopped", "已停投", "停投"):
        return False
    return None


def is_catalog(ad):
    mt = str(ad.get("media_type") or "").lower()
    return bool(re.search(r"catalog|dynamic|(?:^|[^a-z])(?:dco|dpa)(?:[^a-z]|$)", mt)
                or ad.get("catalog") is True)


# A provider-specific allowance for observed date lag, not a claim of continuous delivery.
SCAVIO_GRACE_DAYS = 2
DATE_POLICY = "scavio-observed-v1"


def is_scavio(row):
    kind = str(row.get("source_type") or "export").strip().lower()
    provider = str(row.get("provider") or "").strip().lower()
    if kind in ("scavio_api", "scavio_web"):
        return provider in ("", "scavio")
    return kind == "export" and provider == "scavio"


def scavio_record(row):
    """Provider attribution must not expand the Meta-only date allowance."""
    if row.get("source_type") == "tiktok_ads":
        return str(row.get("provider") or "").lower() == "scavio"
    return is_scavio(row)


def country_codes(raw):
    if isinstance(raw,str):
        if raw.strip().startswith("["):
            try:
                raw = json.loads(raw)
            except ValueError:
                return []
        else:
            raw = re.split(r"[,;|]",raw)
    if not isinstance(raw,list):
        return []
    result = []
    for value in raw:
        if isinstance(value,dict):
            value = first(value,"code country_code region_code iso2 country")
        if isinstance(value,str) and re.fullmatch("[A-Za-z]{2}",value.strip()):
            result.append(value.strip().upper())
    return sorted(set(result))


DETAIL_FIELDS = ("objective","objective_key","industry_key","ctr","likes","comments","shares",
                 "highlight_text","video_id","duration","mode","query_country","countries",
                 "transcript","subtitles","landing_review","transcript_source","reported_countries")


def grace_days(row, observed, end):
    """Return a positive calendar-day allowance only for explicitly dated Scavio records."""
    if row.get("platform") == "tiktok":
        return 0
    if not (row.get("is_active") is True and is_scavio(row) and end and observed):
        return 0
    # Older snapshots kept raw field names but had no explicit-stop marker.
    if row.get("explicit_stop", "ad_delivery_stop_time" in (row.get("raw_keys") or [])):
        return 0
    if parse_date(row.get("observed_at")) != observed:
        return 0
    lag = (observed - end).days
    return lag if 0 < lag <= SCAVIO_GRACE_DAYS else 0


def with_source_defaults(row, defaults):
    """Inherit declared JSON envelope metadata without overriding row-level evidence."""
    if not defaults or not isinstance(row, dict):
        return row
    snapshot = row.get("snapshot")
    keys = set(row) | (set(snapshot) if isinstance(snapshot, dict) else set())
    inherited = {k:v for k,v in defaults.items() if k not in keys}
    if keys.intersection(("checked_at","observed_date")):
        inherited.pop("observed_at",None)
    return {**inherited, **row}


def inspect_log(entries):
    """Keep failed attempts separate from successful zero-result requests."""
    if isinstance(entries,dict):
        entries = [entries]
    if not isinstance(entries,list):
        return [],[]
    good,bad = [],[]
    for item in entries:
        if not isinstance(item,dict):
            continue
        nested = item.get("query_log")
        if nested:
            success,failed = inspect_log(nested)
            good.extend(success)
            bad.extend(failed)
        try:
            check_error(item)
        except ValueError:
            bad.append(item)
        else:
            if not nested:
                good.append(item)
    return good,bad


def in_query(row, query):
    # For a mixed log, require a shared identifier or a matching term and no contradictions.
    def key(d,fields):
        return first(d,fields).strip().casefold()
    a,b = key(row,"query_id request_id"),key(query,"query_id request_id")
    if a and b:
        return a==b
    shared = False
    for fields in ("keyword query term search_term q search_terms","country market","platform network"):
        v,w = key(row,fields),key(query,fields)
        if v and w:
            if v!=w:
                return False
            if fields.startswith("keyword"):
                shared = True
    return shared


def load_ads(path, query_audit=None):
    path = Path(path)
    with path.open(encoding="utf-8-sig", newline="") as f:
        if path.suffix.lower() == ".csv":
            return list(csv.DictReader(f))
        if path.suffix.lower() in (".jsonl", ".ndjson"):
            rows = [json.loads(line) for line in f if line.strip()]
            for row in rows:
                check_error(row)
            return rows
        data = json.load(f)
    defaults = {}
    mixed = []
    for _ in range(6):
        if isinstance(data, list):
            rows = [with_source_defaults(r, defaults) for r in data]
            for good,bad in mixed:
                for i,row in enumerate(rows):
                    if not isinstance(row,dict):
                        continue
                    if not any(in_query(row,q) for q in good) or any(in_query(row,q) for q in bad):
                        # Preserve the original row position for rejection reporting.
                        rows[i] = dict(row, error="query_unconfirmed")
            return rows
        if not isinstance(data, dict):
            break
        check_error(data)
        for name in ("query_log","queries"):
            good,bad = inspect_log(data.get(name))
            if not bad:
                continue
            if not good:
                raise ValueError("All logged queries failed or were incomplete. Not a zero result.")
            mixed.append((good,bad))
            if query_audit is not None:
                query_audit.extend(dict(status=first(q,"status status_code") or "unverified",
                                        term=first(q,"keyword query term search_term q"),
                                        country=first(q,"country market")) for q in bad)
        for field in ("source_type", "provider", "observed_at"):
            if isinstance(data.get(field), str) and data[field].strip():
                defaults[field] = data[field]
        if "families" in data and "observations" in data:
            raise ValueError("This is a snapshot. Use the raw export for analysis or diff for snapshots.")
        data = next((data[k] for k in ("data", "ads", "results", "items", "rows")
                     if isinstance(data.get(k), (list, dict))), None)
    raise ValueError("Expected an array, data/ads/results/items/rows, JSONL or CSV")


def check_error(d):
    if not isinstance(d, dict):
        return
    if (d.get("is_sample") is True or d.get("sample") is True or
            str(d.get("status","")).lower() in ("sample","captured example","planned","preview")):
        raise ValueError("Example or plan, not a returned query")
    if (d.get("error") or d.get("errors") or d.get("success") is False or d.get("ok") is False
            or str(d.get("status", "")).lower() in ("failed", "error", "denied", "blocked", "partial", "timeout", "rate_limited", "unauthorized", "forbidden")
            or re.fullmatch("[45][0-9][0-9]", str(d.get("status_code", d.get("status", ""))))):
        raise ValueError("Upstream error or incomplete response. Check the query log. Not a zero result.")


def normalize(raw_ads, as_of=None, country="", platform="", rejected=None, origin="", keyword=""):
    as_of = as_of or date.today()
    result = []
    for pos, raw in enumerate(raw_ads, 1):
        try:
            if not isinstance(raw, dict):
                raise ValueError("record is not an object")
            check_error(raw)
            if None in raw:
                raise ValueError("extra CSV column")
            item = normalize_one(raw, as_of, country, platform, keyword)
            item["origin"] = origin
            item["row"] = pos
            result.append(item)
        except (ValueError, TypeError, OverflowError) as exc:
            if rejected is not None:
                rejected.append({"origin": origin, "row": pos, "reason": str(exc)})
    return result


def normalize_one(raw, as_of, country, platform, keyword):
    snap = raw.get("snapshot")
    d = {**(snap if isinstance(snap, dict) else {}), **raw}
    for field in ("body", "title", "headline", "ad_creative_bodies", "ad_creative_link_titles"):
        if field in d and d[field] is not None and not isinstance(d[field], (str, dict, list)):
            raise ValueError("invalid text field " + field)
    bodies = text_versions(d, "body bodies ad_creative_bodies text primary_text ad_caption")
    if not bodies and not d.get("ad_archive_id"):
        bodies = text_versions(d, "caption description")
    titles = text_versions(d, "title titles ad_creative_link_titles headline link_title")
    ctas = values(d, "cta cta_text call_to_action button_text cta_type")
    cards = d.get("cards") if isinstance(d.get("cards"), list) else []
    def links(names):
        keys = ("url", "video_url", "image_url", "hd_url", "sd_url", "src", "video_hd_url",
                "video_sd_url", "original_image_url", "resized_image_url")
        return list(dict.fromkeys(s for obj in [d] + cards if isinstance(obj, dict)
                                  for v in values(obj, names, keys) if (s := clean_url(v) or (
                                      v if ":" not in v and not v.startswith("//") else ""))))
    videos = links("videos video_urls video_url video_hd_url video_sd_url")
    images = links("images image_urls image_url original_image_url resized_image_url")
    destinations = links("link_url landing_page_url link url landing_page")
    ad_id = first(d, "ad_archive_id adArchiveID ad_id archive_id id")
    source = clean_url(first(d, "source_url ad_library_url permalink ad_snapshot_url snapshot_url"))
    if not any((bodies, titles, videos, images, ad_id, source, cards)):
        raise ValueError("empty or unrecognized ad")
    pub = first(d, "publisher page_name advertiser brand pageName brand_name")
    mode = first(d, "media_type mediaType display_format format type").lower()
    mt = mode or ("carousel" if cards else "video" if videos else "image" if images else "unknown")
    start_str = first(d, "start_date ad_delivery_start_time startDate")
    end_str = first(d, "end_date ad_delivery_stop_time endDate")
    start, end = parse_date(start_str), parse_date(end_str)
    seen_str = first(d, "observed_at checked_at observed_date")
    seen = parse_date(seen_str)
    observed = min(as_of, seen) if seen else as_of
    flag = next((d[k] for k in ("is_active", "active", "isActive", "status", "ad_status")
                 if k in d and d[k] not in ("", None)), None)
    active = active_value(flag)
    kind = first(d, "source_type", "export").lower()
    if (urlsplit(source).hostname == "ads.tiktok.com" and "/creativecenter/topads/" in urlsplit(source).path):
        kind = "top_ads"
    if kind in ("top_ads", "tiktok_ads", "showcase", "historical", "organic", "demo", "search_result") or active_value(d.get("reference_only")) is True:
        active = None
    issue = []
    if (start_str and not start) or (end_str and not end) or (seen_str and not seen):
        issue.append("invalid_date")
    if start and end and end < start:
        issue.append("end_before_start")
    if start and start > observed:
        issue.append("future_start")
    if seen and seen > as_of:
        issue.append("future_observation")
    provider = first(d, "provider")
    explicit_stop = bool(first(d, "ad_delivery_stop_time")) or active_value(d.get("explicit_stop")) is True
    lag = grace_days(dict(is_active=active, source_type=kind, provider=provider,
                          platform=first(d,"platform network",platform).lower(),
                          observed_at=seen_str, explicit_stop=explicit_stop), observed, end)
    if active is True and end and end < observed and not lag:
        issue.append("active_after_end")
    if active is False and end and end > observed:
        issue.append("inactive_future_end")
    days = None
    if not issue and start:
        if active is True:
            days = (observed - start).days
        elif end and end <= observed:
            days = (end - start).days
    ad = dict(id=ad_id, publisher=pub, page_id=first(d, "page_id pageId advertiser_id"),
              entity_id=first(d, "entity_id"), entity_basis=first(d, "entity_basis entity_source"), platform=first(d, "platform network", platform or "unknown").lower(),
              platform_original=first(d, "platform network", platform or "unknown"),
              country=first(d, "country market region", country or "??").upper(),
              languages=values(d, "languages language lang"), source_type=kind,
              keyword=first(d, "keyword query", keyword), source_url=source,
              checked=active_value(d.get("source_checked")) is True, observed_at=seen_str or None,
              as_of=observed.isoformat(), stale_observation=bool(seen and seen < as_of),
              start_date=start.isoformat() if start else None,
              end_date=end.isoformat() if end else None, is_active=active, days_running=days,
              date_anomaly=bool(issue), issues=issue, bodies=bodies, titles=titles, ctas=ctas,
              body=next(iter(bodies), ""), title=next(iter(titles), ""), cta=next(iter(ctas), ""),
              link_url=next(iter(destinations), ""), destinations=destinations, media_type=mt,
              placements=values(d, "publisher_platform publisher_platforms placements"),
              provider=provider, source_page=first(d,"source_page"), explicit_stop=explicit_stop,
              scavio_grace_days=lag if not issue else 0,
              collation_id=first(d,"collation_id"), collation_count=first(d,"collation_count"),
              auto_relevant=active_value(d.get("auto_relevant")),
              videos=videos, images=images, cards=sanitize(cards), raw_keys=sorted(raw),
              relevant=active_value(d.get("relevant")), seller=first(d, "seller seller_type"),
              segment=first(d, "segment subcategory"), angle=first(d, "angle"),
              catalog=active_value(d.get("is_catalog")) is True or bool(re.search(
                  r"\{\{\s*(?:product|item|catalog)\.", " ".join(bodies + titles), re.I)))
    for field in DETAIL_FIELDS:
        value = d.get(field)
        if isinstance(value,str) and field in ("landing_review","transcript","subtitles","countries") and value.strip().startswith(("[","{")):
            try:
                value = json.loads(value)
            except ValueError:
                pass
        if value is not None:
            ad[field] = sanitize(value)
    if cards and any(re.search(r"\{\{\s*(?:product|item|catalog)\.",v["text"],re.I)
                     for v in text_slots(ad) if v["card"] is not None):
        ad["catalog"]=True
    if kind=="tiktok_ads":
        # 3.3.0 details used ?? and could also reflect an unverified CLI country.
        countries = country_codes(d.get("countries"))
        ad["countries"] = countries
        if len(countries)==1 and ad["country"]=="??":
            ad["country"] = countries[0]
        elif countries and ad["country"] not in countries:
            ad["country"] = "??"
        if ad.get("mode")=="detail":
            ad["keyword"] = ""
            ad["country"] = countries[0] if len(countries)==1 else "??"
    # Reviews and annotations are editable. They must not change the evidence identity.
    local = first(d,"local_id")
    if ad_id:
        identity = ad_id
    elif local:
        identity = ["local",local]
    else:
        identity = ["material",pub,ad["page_id"],source,bodies,titles,ctas,mt,
                    videos,images,destinations,ad["cards"],start_str]
    ad["local_id"] = local
    ad["ad_key"] = digest([ad["platform"], ad["country"], identity])
    ad["fingerprint"] = fingerprint(ad)
    return ad


def card_texts(card):
    return (text_versions(card,"body bodies text primary_text ad_creative_bodies ad_caption"),
            text_versions(card,"title titles headline ad_creative_link_titles link_title"))


def text_slots(ad):
    """Number versions within each field, retaining the original 1-based carousel position."""
    def slots(bodies,titles,index,cta):
        for field,versions in (("body",bodies),("title",titles)):
            for version,text in enumerate(versions,1):
                yield dict(text=text,field=field,card=index,version=version,total=len(versions),
                           has_body=bool(bodies),title=text if field=="title" else next(iter(titles),""),
                           cta=cta)
    yield from slots(ad["bodies"],ad["titles"],None,ad["cta"])
    for index,card in enumerate(ad.get("cards") or [],1):
        if isinstance(card,dict):
            bodies,titles=card_texts(card)
            yield from slots(bodies,titles,index,first(card,"cta cta_text call_to_action button_text cta_type"))


def first_copy(ad):
    return next((v["text"] for v in text_slots(ad)),"")


def fingerprint(ad):
    publisher = ad.get("page_id") or ad.get("publisher", "").casefold()
    def canon(items):
        return [re.sub(r"\s+", " ", str(x)).strip().casefold() for x in items if x]
    bodies = canon(ad.get("bodies") or [ad.get("body")])
    titles = canon(ad.get("titles") or [ad.get("title")])
    # Never pair unrelated arrays. Retain order and per-card position explicitly.
    cards = []
    for card in ad.get("cards") or []:
        if isinstance(card,dict):
            cards.append([canon(items) for items in card_texts(card)])
    key = ad.get("ad_key") or ad.get("id") or digest(ad)
    scope = [ad.get("platform"), ad.get("country"), "catalog" if is_catalog(ad) else ad.get("media_type")]
    has_text = bodies or titles or any(any(c) for c in cards)
    return digest(scope + ([publisher,bodies,titles,cards] if publisher and has_text else [key]))



def eligible(a):
    return (a["is_active"] is True and not a["date_anomaly"] and not is_catalog(a)
            and a.get("pool_ok",True) and a["relevant"] is not False and not a.get("stale_observation"))


def order(a):
    return (not eligible(a), a["date_anomaly"], a["start_date"] or "9999",
            a.get("mode") != "detail", a["ad_key"])


def dedupe(ads):
    # Keep every observation. The same ID seen in multiple keyword searches is one ad.
    by_id = defaultdict(list)
    for a in ads:
        by_id[a["ad_key"]].append(a)
    groups = defaultdict(list)
    for hits in by_id.values():
        latest = max(a["as_of"] for a in hits)
        now = [a for a in hits if a["as_of"] == latest]
        rep = min(now, key=order).copy()
        flags = {a["is_active"] for a in now if a["is_active"] is not None}
        if len(flags) > 1:
            rep.update(is_active=None, days_running=None, issues=rep["issues"] + ["status_conflict"])
        texts = sorted({a["fingerprint"] for a in now})
        if len(texts)>1:
            rep["fingerprint"] = digest(["co-observed",texts])
        rep["hits"] = hits
        groups[rep["fingerprint"]].append(rep)
    out = []
    for group in groups.values():
        top = min(group, key=order)
        row = {k: v for k, v in top.items() if k != "hits"}
        row.update(variant_count=len(group), variant_ids=sorted(v["id"] for v in group if v["id"]),
                   hit_count=sum(len(v["hits"]) for v in group), variants=group)
        out.append(row)
    return sorted(out, key=lambda a: (not eligible(a), -(a["days_running"] if a["days_running"] is not None else -1),
                                      -a["variant_count"], a["fingerprint"]))


def statistics_for(rows):
    core = [a for a in rows if eligible(a)]
    days = [a["days_running"] for a in core if a["days_running"] is not None]
    pubs = Counter(a["publisher"] for a in core if a["publisher"])
    entities = Counter(a["entity_id"] for a in core if a["entity_id"])
    return dict(ad_records=sum(r["variant_count"] for r in rows),
                hits=sum(r["hit_count"] for r in rows), families=len(rows), catalog=sum(map(is_catalog, rows)), qualified=len(core),
                dated=len(days), long=sum(v >= 90 for v in days),
                grace_groups=sum(bool(a.get("scavio_grace_days")) for a in core),
                grace_crossing_90=sum(1 for a in core if a.get("scavio_grace_days")
                    and a["days_running"] is not None
                    and a["days_running"] - a["scavio_grace_days"] < 90 <= a["days_running"]),
                median=statistics.median(days) if days else None,
                publishers=dict(pubs), entities=dict(entities), unknown_publisher=sum(not a["publisher"] for a in core),
                media=dict(Counter(a["media_type"] for a in core)),
                languages=dict(Counter(x for a in core for x in (a["languages"] or ["unknown"]))),
                segments=dict(Counter(a["segment"] or "unknown" for a in core)),
                sellers=dict(Counter(a["seller"] or "unknown" for a in core)),
                ctas=dict(Counter(a["cta"] or "unknown" for a in core)))


def report_skeleton(ads, deduped, keyword="", country="", as_of=None, rejected=None, diagnostic=False):
    lines = ["# 同行广告样本核对", "", f"观察截止日 {as_of or date.today()} · {md(keyword or '按明细')} · {md(country or '按明细')}",
             f"\n输入 {len(ads)+len(rejected or [])} 行，有效 {len(ads)} 行，拒收 {len(rejected or [])} 行，合并为 {len(deduped)} 个文案组。"]
    if not deduped:
        return "\n".join(lines + ["", "样本为空。请检查查询状态和拒收记录，无法判断市场需求或归纳同行共性。", ""])
    slices = defaultdict(list)
    for a in deduped:
        slices[a["country"], a["platform"]].append(a)
    for (market, network), group in sorted(slices.items()):
        s = statistics_for(group)
        dated, count = s["dated"], s["qualified"]
        rate = f'{s["long"]}/{dated}（{s["long"]/dated:.0%}）' if dated else "未知"
        pubs = s["publishers"]
        top = f"{max(pubs.values())}/{count}" if pubs else "未知"
        lines.extend(["", f"## {md(market)} · {md(network)}", ""])
        if network=="tiktok" and not dated:
            records = [item for g in group for item in g["variants"]]
            publishers = {r["publisher"] for r in records if r["publisher"]}
            lines.extend([f'广告记录 {len(records)} 条，文案组 {len(group)}，已知发布者名称 {len(publishers)} 个。',
                          "以下为可见样本。缺少可用投放日期，无法比较时长。互动指标不代表花费或成交。",
                          "", "| 广告 ID | 发布者 | 标题短摘 | 目标 | CTR 原值 | 赞 | 评论 | 分享 |",
                          "|---|---|---|---|---|---|---|---|"])
            for r in records:
                vals = [r["id"],r["publisher"],excerpt(r["title"]),r.get("objective"),
                        r.get("ctr"),r.get("likes"),r.get("comments"),r.get("shares")]
                lines.append("| " + " | ".join(md(v if v not in (None,"") else "未见") for v in vals) + " |")
            continue
        if s["grace_groups"]:
            lines.append(f'其中 {s["grace_groups"]} 个在投组采用 Scavio 日期容差，结束日早于观察日 1–2 天。'
                         f'按观察日计算，有 {s["grace_crossing_90"]} 组因此跨过 90 天门槛。'
                         '时长为观察跨度，无法据此确认连续投放。\n')
        if diagnostic:
            lines.append(f'导入 {s["hits"]} 次命中，共 {len(group)} 组。未按时长排序。')
            continue
        lines.extend([
                      f'命中 {s["hits"]} 次，广告记录 {s["ad_records"]} 条，文案组 {len(group)}，其中目录 {s["catalog"]}，标记在投且通过基础过滤 {count}。',
                      (f'日期可用 {dated}/{count}，时长中位数 {s["median"] if dated else "未知"}，满 90 天 {rate}。'
                       if count else '没有可用于在投时长统计的记录。'),
                      f'已知发布者名称 {len(pubs)}，名称未知 {s["unknown_publisher"]}，最多同名占 {top}。独立主体需另核。',
                      "样本不足，不排名。" if count < 20 else "仅达到数量门槛，仍需复核主体、语言、相关性和取样范围。",
                      "", "### 投放最久的广告（有日期的在投非模板文案组）", "",
                      "| 发布者 | ID | 起始日期 | 天数 | 不同记录数 | 命中次数 | 类型 | 文案短摘 |",
                      "|---|---|---|---|---|---|---|---|"])
        for a in [r for r in group if eligible(r) and r["days_running"] is not None][:15]:
            lines.append("| " + " | ".join(md(x) for x in [a["publisher"] or "未知", a["id"] or "未知",
                         a["start_date"], a["days_running"], a["variant_count"], a["hit_count"],
                         a["media_type"], excerpt(first_copy(a))]) + " |")
        if not dated:
            lines.append("| 暂无合格记录 | | | | | | | |")
        stale = sum(bool(a.get("stale_observation")) for a in group)
        if stale:
            lines.append(f"\n{stale} 组的代表观察早于截止日，未计入当日在投。")
    return "\n".join(lines + ["", "日期差仅表示观察跨度，无法证明连续消耗、订单或利润。数据来自输入声明，未自动验证广告主身份。", ""])


def excerpt(s):
    s = str(s).strip()
    words = list(re.finditer(r"\S+", s))
    if not words:
        return ""
    end = words[min(14, len(words)-1)].end()
    if end > 64:
        end = max((m.end() for m in words if m.end() <= 64), default=64)
    if end<len(s):
        # Keep the excerpt verbatim and prefer complete sentences over trailing fragments.
        endings=[m.end() for m in re.finditer(r"[.!?。！？](?=\s|$)|[。！？]",s[:end]) if m.end()>=6]
        if endings:
            end=endings[-1]
        else:
            tail=re.search(r"(?i)(?:\s+(?:with|and|or|for|the|to|of|a|an|con|para|de|del|la|los|y|el))+$",s[:end])
            if tail and tail.start()>=6:
                end=tail.start()
    return s[:end]


def export_csv(path, ads):
    fields = "platform country id publisher page_id entity_id start_date end_date is_active days_running media_type title body cta link_url source_url observed_at keyword origin row source_type provider explicit_stop scavio_grace_days date_anomaly".split()
    fields.extend(DETAIL_FIELDS)
    fields.extend(("screen","decision","isolated_query","target","brand_cluster","verified_entity","entity_basis"))
    fields.extend(("source_page","local_id","publisher_origin","publisher_conflict"))
    with Path(path).open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(fields)
        for a in ads:
            values = [a.get(k) for k in fields]
            w.writerow([safe_cell(dump(v) if isinstance(v,(dict,list)) else v) for v in values])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", required=True)
    for opt in ("out", "json-out", "csv-out", "keyword", "platform", "country"):
        p.add_argument("--" + opt, default="")
    p.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    args = p.parse_args()
    try:
        rejected = []
        outfiles = [Path(v).resolve() for v in (args.out,args.json_out,args.csv_out) if v]
        if Path(args.input).resolve() in outfiles or len(set(outfiles)) != len(outfiles):
            raise ValueError("Use distinct input and output paths")
        raw = load_ads(args.input)
        ads = normalize(raw, args.as_of, args.country, args.platform, rejected, Path(args.input).name, args.keyword)
        groups = dedupe(ads)
        text = report_skeleton(ads, groups, args.keyword, args.country, args.as_of, rejected)
        if args.out:
            Path(args.out).write_text(text, encoding="utf-8")
        else:
            print(text)
        if args.json_out:
            write_json(args.json_out, groups)
        if args.csv_out:
            export_csv(args.csv_out, ads)
        for row in rejected:
            print(row, file=sys.stderr)
        print(f"raw={len(raw)} accepted={len(ads)} deduped={len(groups)}", file=sys.stderr)
        return 2 if rejected else 0
    except (ValueError, OSError, csv.Error) as e:
        print("Input error:", e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
