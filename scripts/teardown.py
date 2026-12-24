#!/usr/bin/env python3
"""Find public ad details or run the offline evidence pipeline. The host AI supplies analysis and translation."""
import argparse
import csv
import hashlib
import json
import shutil
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

import normalize_ads as n
from sources import matches
from library_view import render
from resources import FILES, VERSION
import evidence
import research
from sampling import audit, scope_info

ROOT = Path(__file__).resolve().parents[1]


def doctor():
    print("competitor-ad-teardown", VERSION, "| Python", sys.version.split()[0])
    for tool in ("ffmpeg", "ffprobe", "whisper"):
        print(tool, "available" if shutil.which(tool) else "optional / not found")
    import importlib.util
    for module in ("pywhispercpp","keyring"):
        print(module,"available" if importlib.util.find_spec(module) else "optional / not found")
    import egress
    print("Lookup build",egress.BUILD,"| Network configuration only, no requests.")
    for host in sorted(egress.HOSTS):
        route=egress.select(host)
        print(host,route.kind,route.protocol or "-",route.issue or "-")
    print("Public HTTP lookup available in Python. Host search and browser capabilities require tool inventory. No remote calls.")
    import os
    print("Scavio API key:", "configured" if os.getenv("SCAVIO_API_KEY") else "optional / absent")
    meta_ok = "configured" if os.getenv("META_AD_LIBRARY_TOKEN", "").strip() else "absent"
    tt_ok = "configured" if (os.getenv("TIKTOK_COMMERCIAL_TOKEN", "").strip() or (os.getenv("TIKTOK_CLIENT_KEY", "").strip() and os.getenv("TIKTOK_CLIENT_SECRET", "").strip())) else "absent"
    sc_ok = "configured" if os.getenv("SCAVIO_API_KEY", "").strip() else "absent"
    print("4-Channel Relay Readiness:")
    print(f"  Channel 1 (Official API): Meta EU/GB={meta_ok}, TikTok EEA/GB={tt_ok}, Snapchat EU-27+TR=keyless ready")
    print("  Channel 2 (Free Lookup): ready")
    print("  Channel 3 (Host Browser Import): ready (--browser-import / prepare-browser)")
    print(f"  Channel 4 (Scavio Paid Opt-In): OFF by default (1 credit/call; SCAVIO_API_KEY={sc_ok})")
    missing = [name for name in FILES if not (ROOT/name).is_file()]
    if missing:
        raise ValueError("Missing " + ", ".join(missing))


def matching_slots(a,review):
    quote=review.get("excerpt")
    for slot in n.text_slots(a):
        if quote and quote not in slot["text"]:
            continue
        if all(review.get("excerpt_"+k,slot[k])==slot[k] for k in ("field","card","version")):
            yield slot


def validate_review(a, review):
    if not isinstance(review, dict):
        raise ValueError("review must be an object")
    fields = ["excerpt", "translation", "structure", "weakness", "change", "draft"]
    if any(not isinstance(review.get(f, ""), str) for f in fields):
        raise ValueError("review fields must be text")
    quote = review.get("excerpt", "")
    selectors = ["excerpt_field","excerpt_card","excerpt_version"]
    if any(k in review and (type(review[k]) is not int or review[k]<1) for k in selectors[1:]):
        raise ValueError("Card and version numbers start at 1")
    if (quote or any(k in review for k in selectors)) and (
            not quote.strip() or len(quote) > 90 or len(quote.split()) > 20
            or next(matching_slots(a,review),None) is None):
        raise ValueError("excerpt must match one original field verbatim and be short")
    return {k: review[k] for k in fields+selectors if review.get(k)}


def select_excerpt(a,review):
    options = list(matching_slots(a,review))
    if not options:
        return None
    slot=options[0]
    short=review.get("excerpt") or n.excerpt(slot["text"])
    label="正文短摘" if slot["field"]=="body" else (
        "标题摘录" if slot["has_body"] else "标题摘录，未取得正文")
    if slot["card"] is not None:
        label=f'轮播第 {slot["card"]} 张 · '+label
    if slot["total"]>1:
        label+=f'（第 {slot["version"]}/{slot["total"]} 版）'
    positions=[{k:v[k] for k in ("field","card","version")} for v in options if short in v["text"]]
    if len(positions)>1:
        label+=f'（另有 {len(positions)-1} 处同文）'
    return {**slot,"short":short,"label":label,"positions":positions}


def locator(a):
    return (a["checked"] and a["source_type"] in ("top_ads", "detail", "api", "scavio_api", "scavio_web")
            and bool(n.parse_date(a["observed_at"])) and not a["date_anomaly"]
            and matches(a["platform"], a["source_url"], a["id"]))


def copy_bank(ads, details=None):
    if details is None:
        ads,supplements = evidence.partition(ads)
        details = evidence.enrich(ads,supplements)
    lines = ["# 同行文案参考", "", "“可回查”表示采集者标记已核对，且链接格式、编号及摘录通过本地检查。程序没有重新访问网页。"
             "榜单不证明在投，评分、节省与功效均为广告主陈述。译文、点评和原创稿与摘录分开。", ""]
    seen, records = set(), []
    latest = {}
    for a in ads:
        latest[a["ad_key"]] = max(latest.get(a["ad_key"], ""), a["as_of"])
    flags = defaultdict(set)
    current = [a for a in ads if latest[a["ad_key"]] == a["as_of"]]
    for a in current:
        if a["is_active"] is not None:
            flags[a["ad_key"]].add(a["is_active"])
    for a in sorted(current, key=lambda r: (not r.get("target",False), not locator(r), not bool(r.get("review")),
                         not bool(r["body"]),r.get("mode")!="detail",r["ad_key"],r["fingerprint"])):
        if (n.is_catalog(a) or a["relevant"] is False
                or a["source_type"] in ("organic", "search_result")):
            continue
        review = a.get("review", {})
        slot=select_excerpt(a,review)
        if not slot:
            continue
        short,field,field_label = slot["short"],slot["field"],slot["label"]
        key = (a["platform"], a["id"] or a["ad_key"], a["country"])
        if key in seen:
            continue
        seen.add(key)
        label = ("历史示例" if a.get("reference_only") else
                 "Scavio 第三方记录" if n.scavio_record(a) else
                 "榜单参考" if a["source_type"] == "top_ads" else "广告记录")
        bits = flags[a["ad_key"]]
        state = {True:"记录在投", False:"记录停投", None:"状态未知"}[a["is_active"]]
        if len(bits) > 1 or a["date_anomaly"]:
            state = "状态待核"
        if a.get("stale_observation") and not a.get("reference_only"):
            state += "（仅观察日，截止日状态未知）"
        status = "可回查" if locator(a) else "待核来源"
        if a.get("scavio_grace_days") and len(bits) == 1 and not a["date_anomaly"]:
            state += f'（结束日早 {a["scavio_grace_days"]} 天，按 Scavio 状态保留）'
        if n.scavio_record(a):
            status = "第三方返回，原平台未复核" if locator(a) else "第三方来源待核"
        if a["source_type"]=="tiktok_ads" and n.scavio_record(a):
            status="第三方返回，原平台未复核"
        if a["source_type"]=="linkedin_archive":
            status="第三方存档，LinkedIn 原平台未复核"
        code = evidence.code(a)
        extra = dict(details.get((a["ad_key"],a["as_of"]),{}))
        for k in ("transcript","subtitles"):
            if k in extra:
                extra[k]=evidence.snippets(extra[k])
        extra["display_fields"]=evidence.fields(details.get((a["ad_key"],a["as_of"]),{}))
        records.append(dict(ref=code, source_status=status, label=label, status=state, id=a["id"],
                            publisher=a["publisher"], url=a["source_url"], origin=a["origin"],
                            row=a["row"], excerpt=short, excerpt_field=field, excerpt_label=field_label,
                            excerpt_version=slot["version"], excerpt_card=slot["card"],
                            excerpt_matches=slot["positions"],
                            source_type=a["source_type"], provider=a["provider"], review=review, **extra,
                            country=a["country"], platform=a["platform"], observed=a["observed_at"],
                            start=a["start_date"], title=n.excerpt(slot["title"]), cta=n.excerpt(slot["cta"])))
        lines.extend([f'## {code} · {n.md(a["publisher"] or "发布者未知")} · {label} · {status} · {state}', "",
            f'- {n.md(a["platform"])} / {n.md(a["country"] if a["country"]!="??" else "地区未知")} / ID {n.md(a["id"] or "未提供")} / '
            f'观察 {n.md(a["observed_at"] or "未知")} / 起始 {n.md(a["start_date"] or "未知")}',
            f'- 定位 {n.md(a["origin"].split("-",1)[-1])} 第 {a["row"]} 条' ])
        if a["source_url"]:
            safe_url = a["source_url"].replace("<", "%3C").replace(">", "%3E").replace(" ", "%20")
            lines.append(f'- 来源 <{safe_url}>')
        lines.append(f'- {field_label} “{n.md(short)}”')
        if field!="title":
            lines.append(f'- 标题 {n.md(n.excerpt(slot["title"]) or "未见")}')
        lines.append(f'- 按钮 {n.md(n.excerpt(slot["cta"]) or "未见")}')
        for label,value in extra["display_fields"]:
            lines.append("- " + label + "　" + n.md(value))
        for field, desc in [("translation", "中文意思"), ("structure", "可借的写法"),
                            ("weakness", "限制"), ("change", "改动与理由"), ("draft", "原创草稿")]:
            if field in review:
                lines.append("- " + desc + "　" + n.md(review[field]))
        lines.append("")
    if not records:
        lines.append("没有可用的文字记录。请勿把原创建议当成同行原文。")
    return "\n".join(lines) + "\n", records


def summary(groups):
    by = defaultdict(list)
    for r in groups:
        by[(r["country"], r["platform"])].append(r)
    return [dict(country=m, platform=p, **n.statistics_for(rows)) for (m,p), rows in sorted(by.items())]


def analyze(inputs, out, day, country="", platform="", keyword="", demo=False, notes=None, profile=None, decisions=None, task="full",quick=False):
    if out.exists():
        raise ValueError("Use a new output directory for every run")
    ads, rejects, files, log = [], [], [], []
    for i, path in enumerate(inputs, 1):
        unsuccessful = []
        rows=None
        origin = f"{i}-{path.name}"
        meta = {}
        if path.suffix.lower() not in (".csv",".jsonl",".ndjson"):
            container = json.loads(path.read_text(encoding="utf-8-sig"))
            if isinstance(container,dict):
                if quick and "observations" in container and "families" in container:
                    rows=list(research.snapshot_rows(container))
                keep = ("pages","coverage_checked","keyword","keywords","query","queries","search_terms","term","country",
                        "market","platform","observed_at","cost","remaining","truncated","filters",
                        "status","total","total_is_capped","query_log","provider","stop_reason",
                        "credits_used","credits_remaining","active_status","search_type","media_type",
                        "ad_type","advertiser","page_id","ad_archive_id","language","from","to",
                        "date_min","date_max","region","ad_active_status","search_term","q","terms",
                        "date_range","publisher_platforms","languages","ad_reached_countries","sort_by",
                        "industry","mode","period","order_by","objective","ad_format","page_limit")
                meta = n.sanitize({k:container[k] for k in keep if k in container})
                nested = container.get("data")
                if isinstance(nested,dict):
                    for k in keep:
                        if k not in meta and k in nested:
                            meta[k] = n.sanitize(nested[k])
                    if nested.get("has_next_page") is True:
                        meta["truncated"] = True
                    if "total_is_capped" in nested:
                        meta["total_is_capped"] = nested["total_is_capped"]
        if rows is None:
            rows=n.load_ads(path,unsuccessful)
        if unsuccessful:
            meta["failed_queries"] = n.sanitize(unsuccessful)
            meta["truncated"] = True
        meta["origin"] = origin
        meta["defaults"] = {"keyword":keyword, "country":country, "platform":platform}
        log.append(meta)
        def default(keys, fallback):
            return next((meta[k] for k in keys.split() if isinstance(meta.get(k),str)
                         and meta[k].strip()),fallback)
        part = n.normalize(rows, day, default("country market",country), default("platform",platform),
                           rejects, origin, default("keyword term query search_terms search_term q",keyword))
        for a in part:
            raw = rows[a["row"] - 1]
            value=str(raw.get("days_running","")).strip()
            if value.isascii() and value.removesuffix(".0").isdigit() and len(value.removesuffix(".0"))<=6:
                a["file_days"]=int(value.removesuffix(".0"))
            if quick and n.active_value(raw.get("reference_only")) is True:
                raise ValueError("Historical examples are isolated. Use demo, not quick.")
            a["reference_only"] = demo or n.active_value(raw.get("reference_only")) is True
            if a["reference_only"]:
                a.update(is_active=None, days_running=None)
            if quick:
                continue
            try:
                a["review"] = validate_review(a, raw.get("review", {}))
            except ValueError as exc:
                raise ValueError(f'{origin} row {a["row"]}: {exc}') from None
        files.append(dict(origin=origin, sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                          raw=len(rows), accepted=len(part), rejected=len(rows) - len(part)))
        ads.extend(part)
    if not demo and any(a["reference_only"] for a in ads):
        raise ValueError("Historical examples are isolated. Use demo, not analyze.")
    primary,supplements = evidence.partition(ads)
    raw_markets=research.baseline(primary) if not demo else []
    if quick:
        report=research.baseline_text(raw_markets)
        if any(m.get("truncated") or m.get("total_is_capped") or m.get("failed_queries") for m in log):
            report+="\n**范围有限，存在截断、封顶或失败的查询。**\n"
        if any(n.scavio_record(a) for a in ads):
            report+="\n含第三方记录，原平台未复核。\n"
        report+=f"\n拒收 {len(rejects)} 条，另有 {len(supplements)} 条补充详情。仅做描述统计，未进行正式验收。\n"
        out.mkdir(parents=True)
        (out/"summary.md").write_text(report,encoding="utf-8")
        n.write_json(out/"stats.json",dict(version=VERSION,mode="quick",as_of=day.isoformat(),
             raw_markets=raw_markets,rejected=rejects,supplements=len(supplements),inputs=files))
        print(report)
        return 2 if rejects else 0
    reviewed = evidence.apply_notes(primary,notes)
    details = evidence.enrich(primary,supplements,reviewed)
    checks,screen_template=research.prepare(primary,profile or {},log,decisions,rejects)
    groups = n.dedupe(primary)
    checks["verified_markets"]=research.market_report(groups,checks)
    report = n.report_skeleton(primary, groups, keyword, country, day, rejects, diagnostic=not demo)
    if supplements:
        report += (f'\n另有 {len(supplements)} 条跨地区或地区待核的详情，保留在补充证据中，不重复计数。'
                   '仅对披露市场与列表相符的记录补充指标。\n')
    bank, records = copy_bank(primary,details)
    if not demo:
        # The analysis stage must never look like a completed research assignment.
        report=("**底表 · 未验收。不能作为最终报告或排名。**\n\n"+research.baseline_text(raw_markets)+"\n"+research.summary(checks)+
                "\n## 导入诊断（含待核数据，不用于市场判断）\n\n"+report)
    if any(n.scavio_record(a) for a in ads):
        report = "**含 Scavio 第三方记录，状态按该来源展示，原平台未复核。**\n\n" + report
    if any(m.get("total_is_capped") is True for m in log):
        report = "**来源标记总量封顶，不把显示值当准确总数。**\n\n" + report
    for m in log:
        if m.get("provider")=="scavio":
            def number(key):
                return m[key] if m.get(key) is not None else "未知"
            report += f'\nScavio · {n.md(m.get("keyword"))} · 报告消耗 {number("cost")} 积分，余额 {number("remaining")}，停止原因 {n.md(m.get("stop_reason","已结束"))}。\n'

    if demo:
        report = "**离线历史示例。没有查询用户市场。**\n\n" + report
    failed = [q for m in log for q in m.get("failed_queries",[])]
    if failed:
        terms = "、".join(n.md(" ".join(filter(None,(q["country"],q["term"],q["status"])))) for q in failed)
        report = (f"**查询未全部成功，{len(failed)} 项失败或不完整。只有能归入成功查询的记录参与分析，不可排名。**"
                  f"\n\n未完成的查询　{terms}\n\n" + report)
    if any(m.get("truncated") and not m.get("failed_queries") for m in log):
        report = "**输入含分页截断，仅代表已取得的样本。**\n\n" + report
    out.mkdir(parents=True)
    (out/"summary.md").write_text(report, encoding="utf-8")
    (out/"copy-bank.md").write_text(bank, encoding="utf-8")
    evidence.export(out,primary,details)
    n.write_json(out/"sampling.json", checks)
    n.write_json(out/"screening-template.json",screen_template)
    n.write_json(out/"copy-bank.json", records)
    (out/"copy-bank.html").write_text(render(records), encoding="utf-8")
    n.write_json(out/"snapshot.json", dict(version=VERSION,task=task,
                 basis=checks["basis"],raw_markets=raw_markets,verified_markets=checks["verified_markets"], date_policy=n.DATE_POLICY, as_of=day.isoformat(), demo=demo,
                 inputs=files, queries=log, rejected=rejects, observations=primary, supplemental_details=supplements,
                 reviewed_evidence=[dict(ad_key=k,as_of=d,**v) for (k,d),v in sorted(reviewed.items())],
                 unique_ad_ids=len({(r["platform"],r["id"]) for r in primary if r["id"]}),
                 families=[{k:v for k,v in g.items() if k != "variants"} for g in groups],
                 markets=summary(groups)))
    # CSV is a flat view. Keep the source pair together when applying reviewed notes.
    def flat(row):
        overlay=reviewed.get((row["ad_key"],row["as_of"]),{})
        if "transcript" in overlay:
            overlay=dict(overlay,transcript_source=overlay.get("transcript_source") or "未注明来源")
        return {**row,**overlay}
    n.export_csv(out/"observations.csv", (flat(r) for r in ads))
    if not demo:
        import delivery
        delivery.initialize(out,task)
    print(f"{len(ads)} observations, {len(groups)} copy groups, {len(records)} references, {len(rejects)} rejected")
    print(out)
    return 2 if rejects else 0


LEGACY_POLICIES = {
    "3.0.0": "strict",
    "3.1.0": "strict",
    "3.1.1": "all-sources-2d",
    "3.1.2": n.DATE_POLICY,
    "3.2.0": n.DATE_POLICY,
    "3.3.0": n.DATE_POLICY,
    "3.3.1": n.DATE_POLICY,
    "3.3.2": n.DATE_POLICY,
    "3.3.3": n.DATE_POLICY,
    "3.3.4": n.DATE_POLICY,
    "3.4.0": n.DATE_POLICY,
    "3.4.1": n.DATE_POLICY,
    "3.4.2": n.DATE_POLICY,
    "3.4.3": n.DATE_POLICY,
    "3.5.0": n.DATE_POLICY,
    "3.6.0": n.DATE_POLICY,
    "3.7.0": n.DATE_POLICY,
    VERSION: n.DATE_POLICY,
}


def date_policy(snapshot):
    name = snapshot.get("date_policy")
    if isinstance(name, str) and name:
        return name
    return LEGACY_POLICIES.get(str(snapshot.get("version", "")).lstrip("v"), "unknown")


def comparison_status(row, policy):
    """Evaluate only the disputed active/end condition. Never rewrite the input."""
    value = row.get("is_active")
    if type(value) is not bool:
        return None
    previous_error = bool(row.get("date_anomaly"))
    issues = set(row.get("issues") or [])
    if (previous_error and not issues) or issues - {"active_after_end"}:
        return None
    if not value:
        return None if previous_error or issues else False
    end, observed = n.parse_date(row.get("end_date")), n.parse_date(row.get("as_of"))
    if not (end and observed and end < observed):
        return None if previous_error or issues else True
    if policy not in LEGACY_POLICIES.values():
        return None
    return True if n.grace_days(row, observed, end) else None


def index(snapshot):
    rows = defaultdict(list)
    policy = date_policy(snapshot)
    sources = {q["origin"]: q for q in snapshot.get("queries", [])
               if isinstance(q, dict) and q.get("origin")}
    for a in snapshot["observations"]:
        if a["id"] and not a.get("reference_only"):
            rows[a["ad_key"]].append(a)
    result = {}
    for key, group in rows.items():
        last = max(a["as_of"] for a in group)
        current = [a for a in group if a["as_of"] == last]
        states, flags, dates = set(), set(), set()
        for a in current:
            if type(a.get("is_active")) is bool:
                flags.add(a["is_active"])
            record = a
            # Early exports sometimes saved provider only in the file's query log.
            meta = sources.get(a.get("origin"), {})
            if not a.get("provider") and "provider" not in a.get("raw_keys", []):
                record = dict(a, provider=meta.get("provider"))
            state = comparison_status(record, policy)
            if state is not None:
                states.add(state)
                seen = n.parse_date(record.get("observed_at"))
                if seen and seen.isoformat()==last:
                    dates.add(seen)
        state = next(iter(states)) if len(states) == len(flags) == 1 else None
        info = dict(current[0], transition_date=next(iter(dates)) if len(dates)==1 else None)
        result[key] = (info, state, {n.digest([a[x] for x in (
            "bodies","titles","ctas","images","videos","destinations","cards","angle")]) for a in current})
    return result


def compare(old, new):
    if old["demo"] or new["demo"] or old["as_of"] > new["as_of"]:
        raise ValueError("Use chronological, non-demo snapshots")
    a,b = index(old),index(new)
    policies = (date_policy(old), date_policy(new))
    needs_rebuild = any(p != n.DATE_POLICY for p in policies)
    warning = ""
    if needs_rebuild:
        warning = ("旧版或未知日期规则。状态对比按当前规则复核，证据不足的记录单列待核。"
                   "比较历史汇总之前，请用原始导出、原观察日和当前版本重新分析两批数据。")
    events, review = [], []
    for key in sorted(a.keys() | b.keys()):
        row = (b.get(key) or a[key])[0]
        info = {x: row[x] for x in ("country", "platform", "id", "publisher", "source_url")}
        if key not in b:
            changes = ["not_seen"]
        elif key not in a:
            changes = ["new_to_sample"]
        else:
            changes = []
            if a[key][2] != b[key][2]:
                changes.append("creative_or_url_changed")
            if a[key][1] is None or b[key][1] is None:
                # Unknown/conflicting evidence is not an observed change in delivery.
                if a[key][1] != b[key][1] or a[key][0]["is_active"] != b[key][0]["is_active"]:
                    review.append(dict(info, before=a[key][1], after=b[key][1],
                                       reason="unresolved_status_or_date"))
            elif a[key][1] != b[key][1]:
                earlier,later = a[key][0]["transition_date"],b[key][0]["transition_date"]
                if not earlier or not later or later<=earlier:
                    review.append(dict(info,before=a[key][1],after=b[key][1],
                                       reason="missing_or_unordered_observation_dates"))
                else:
                    changes.append("confirmed_inactive" if a[key][1] is True and b[key][1] is False
                                   else "status_changed")
        if changes:
            events.append(dict(info, events=changes))
    def tags(s, field):
        return {(r["country"], r["platform"], r[field]) for r in s["observations"]
                if r.get(field) and r.get("id") and not r.get("reference_only")}
    prev, curr = scope_info(old), scope_info(new)
    changed = prev != curr
    scope_status = "changed" if changed else ("same" if prev["known"] else "unknown")

    return dict(start=old["as_of"], end=new["as_of"], events=events,
                status_review=review, date_policy_before=policies[0], date_policy_after=policies[1],
                comparison_date_policy=n.DATE_POLICY, date_policy_changed=policies[0] != policies[1],
                recompute_recommended=needs_rebuild, date_policy_warning=warning,
                new_publishers=sorted(tags(new,"publisher")-tags(old,"publisher")),
                new_angles=sorted(tags(new,"angle")-tags(old,"angle")),
                scope_changed=changed if scope_status!="unknown" else None, scope_status=scope_status,
                scope_before=prev,scope_after=curr,
                coverage_warning=any(q.get("truncated") for sn in (old,new)
                                     for q in sn.get("queries",[]) if isinstance(q,dict)),
                excluded_no_id=[sum(not r["id"] for r in s["observations"]) for s in (old,new)],
                note="Missing means not seen in this sample. Verify geography, query coverage and dates.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    modes = p.add_subparsers(dest="mode",required=True)
    modes.add_parser("doctor")
    calc=modes.add_parser("budget",help="Recalculate operator-supplied limits, no account actions")
    calc.add_argument("--metrics",type=Path,required=True)
    q=modes.add_parser("quick",help="describe legacy exports or snapshots without review or ranking")
    q.add_argument("--input",type=Path,nargs="+",required=True)
    q.add_argument("--out",type=Path,required=True)
    q.add_argument("--as-of",type=date.fromisoformat,default=date.today())
    q.add_argument("--country",default="")
    q.add_argument("--platform",default="")
    a = modes.add_parser("analyze")
    a.add_argument("--input",type=Path,nargs="+",required=True)
    a.add_argument("--profile",type=Path)
    a.add_argument("--product",default="")
    a.add_argument("--decisions",type=Path)
    a.add_argument("--task",choices=("copy","media","market","full"),default="full")
    a.add_argument("--notes",type=Path,nargs="+",help="Reviewed JSON keyed by evidence ref, identity and date")
    a.add_argument("--country",default="")
    a.add_argument("--platform",default="")
    a.add_argument("--keyword",default="")
    b = modes.add_parser("demo")
    a.add_argument("--as-of",type=date.fromisoformat,default=date.today())
    for s in (a, b):
        s.add_argument("--out",type=Path,required=True)
    c = modes.add_parser("diff")
    for name in ("old","new","out"):
        c.add_argument("--"+name,type=Path,required=True)
    import lookup
    lookup.commands(modes)
    pb=modes.add_parser("prepare-browser",help="Write official browser URLs and a pre-filled --browser-import template")
    pb.add_argument("--term",action="append",required=True)
    pb.add_argument("--country",required=True)
    pb.add_argument("--platform",action="append",choices=("facebook","tiktok","google","linkedin"))
    pb.add_argument("--out",type=Path,required=True)
    pa=modes.add_parser("plan-ad",help="Build proxy-signal inference, video script skeletons and test budget plan from confirmed peers")
    pa.add_argument("--lookup",type=Path,required=True,help="Confirmed lookup directory containing peers.json")
    pa.add_argument("--out",type=Path,required=True)
    pa.add_argument("--aov",help="Optional average order value for unit-economics test budget math")
    pa.add_argument("--margin",help="Optional gross margin fraction in (0, 1], e.g. 0.55")
    pa.add_argument("--currency",default="USD")
    pa.add_argument("--daily-budget",help="Optional preferred daily test budget")
    pa.add_argument("--goal-type",choices=("purchase","lead"),default="purchase")
    ta=modes.add_parser("test-api",help="Read-only connectivity self-check for Channel 1 official APIs (no Scavio)")
    ta.add_argument("--country",default="DE")
    ta.add_argument("--platform",choices=("meta","tiktok","snapchat","all"),default="all")
    ta.add_argument("--proxy",action="store_true")
    import discover
    discover.commands(modes)
    import delivery
    delivery.commands(modes)
    import guided
    guided.commands(modes)
    args = p.parse_args()
    try:
        if args.mode=="confirm-market":
            import market
            return market.confirm(args)
        if args.mode=="lookup":
            return lookup.run(args)
        if args.mode=="prepare-browser":
            import relay
            plats=args.platform or ["facebook","tiktok"]
            print(json.dumps(relay.prepare_browser_kit(args.term,args.country.upper(),plats,args.out),ensure_ascii=False))
            return 0
        if args.mode=="plan-ad":
            import media_plan
            res=media_plan.generate(args.lookup,args.out,aov=args.aov,margin=args.margin,
                                    currency=args.currency,daily_budget=args.daily_budget,goal_type=args.goal_type)
            print(json.dumps(res,ensure_ascii=False))
            return 0
        if args.mode=="test-api":
            import official_apis
            plats=("meta","tiktok","snapchat") if args.platform=="all" else (args.platform,)
            res=official_apis.probe_official_apis(args.country.upper(),plats,args.proxy)
            print(json.dumps(res,ensure_ascii=False,indent=2))
            has_err=any(v.get("status")=="error" for v in res["platforms"].values())
            return 2 if has_err else 0
        if args.mode=="budget":
            import performance
            values=research.read(args.metrics)
            print(json.dumps(performance.compute(values),ensure_ascii=False,indent=2))
            return 0
        if args.mode=="find":
            return discover.run(args)
        if args.mode=="run":
            return guided.run(args,analyze)
        if args.mode in ("finalize","audit","verify"):
            return delivery.dispatch(args)
        if args.mode == "doctor":
            doctor()
        elif args.mode == "demo":
            return analyze([ROOT/"examples/public-copy.json"], args.out, date(2026,12,22),demo=True)
        elif args.mode=="quick":
            return analyze(args.input,args.out,args.as_of,args.country,args.platform,quick=True)
        elif args.mode == "analyze":
            return analyze(args.input,args.out,args.as_of,args.country,args.platform,args.keyword,notes=args.notes,profile=research.profile(args.profile,args.product),decisions=args.decisions,task=args.task)
        else:
            if args.out.exists():
                raise ValueError("Choose a new file")
            result = compare(*(json.loads(p.read_text(encoding="utf-8-sig")) for p in (args.old,args.new)))
            n.write_json(args.out, result)
            if result["date_policy_warning"]:
                print(result["date_policy_warning"], file=sys.stderr)
            print(len(result["events"]), "ad IDs changed,", len(result["status_review"]), "need status review")
        return 0
    except (csv.Error, OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        print("Cannot complete:", e, file=sys.stderr)
        print(json.dumps({"reason_codes":["INVALID_RECIPE" if str(e).startswith("INVALID_RECIPE") else "INVALID_LINKS" if str(e).startswith("INVALID_LINKS") else "INPUT_OR_IO_ERROR"]}),file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
