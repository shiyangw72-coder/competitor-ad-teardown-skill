"""Four-channel relay orchestration: official API -> free lookup -> host browser import -> Scavio (opt-in).

Strictly Python stdlib only. Never scrapes websites automatically and never calls Scavio without
explicit user approval (--scavio-approved --scavio-max-credits N).
"""
from datetime import date
import json
import os
from pathlib import Path
import re
from urllib.parse import parse_qs, urlsplit

import discover as d
import expansion
import market
import normalize_ads as n
import research
import scavio
import sources

ORDER = ("official_api", "free_lookup", "host_browser", "scavio")
LABELS = {
    "official_api": "官方公开 API",
    "free_lookup": "免费公开 lookup",
    "host_browser": "宿主浏览器可见导入",
    "scavio": "Scavio（可选付费增强，默认关）",
}
MAX_BROWSER_IMPORT_BYTES = 2_000_000
MAX_BROWSER_IMPORT_RECORDS = 100
MAX_BROWSER_IMPORT_FILES = 8
NUM_ID_RE = re.compile(r"^[0-9]{6,25}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

REASON_TEXT = {
    "ok": "已取得去重广告",
    "goal_met_earlier": "前序渠道已凑满 goal，跳过",
    "offline": "离线模式，未访问",
    "cached": "已命中本地历史缓存，跳过",
    "links_only": "仅核对显式链接，跳过",
    "catalog_only": "仅查公开合集，跳过",
    "target_only": "仅查定向口径，跳过",
    "official_only": "严格官方模式，跳过",
    "disabled_by_mode": "当前运行模式禁用该渠道",
    "official_apis_off": "用户显式关闭 --official-apis off",
    "meta_official_token_missing": "未设置免费 META_AD_LIBRARY_TOKEN",
    "meta_official_commercial_unsupported_country": "Meta 官方 API 不开放该国商业广告（仅 EU/GB）",
    "tiktok_official_token_missing": "未设置 TikTok 官方 API 凭据",
    "tiktok_official_commercial_unsupported_country": "TikTok 官方 API 不开放该国商业库（仅 EEA/GB）",
    "tiktok_official_auth_failed": "TikTok 官方 API 鉴权失败",
    "snapchat_official_commercial_unsupported_country": "Snapchat 官方 API 不开放该国（仅 EU-27 + TR）",
    "no_match": "已访问但未匹配到合格去重广告",
    "all_filtered_or_duplicate": "命中的记录全部被规则排除或与前序渠道重复",
    "source_unavailable": "来源不可用或网络失败",
    "no_browser_import_supplied": "未提供 --browser-import 宿主浏览器可见导入文件",
    "scavio_requires_user_approval": "默认不自动开启；需用户确认预计积分后加 --scavio-approved --scavio-max-credits N",
    "scavio_api_key_missing": "已获批但环境变量缺少 SCAVIO_API_KEY",
    "scavio_platform_unsupported": "当前所选平台不包含 Facebook（Scavio 仅支持 Meta）",
    "scavio_error": "Scavio 接口调用失败或受限，已停止",
    "scavio_rate_limited": "Scavio 限流（HTTP 429），已立即停止并保留已取结果",
    "scavio_credits_exhausted": "Scavio 账户积分已耗尽，已立即停止并保留已取结果",
    "scavio_verify_billing": "Scavio 计费字段缺失或异常，已立即停止以防意外扣费",
    "scavio_auth_failed": "Scavio 鉴权失败（HTTP 401/403），请检查 SCAVIO_API_KEY",
    "inherited_from_relay": "已复用上轮 --from-relay 核验结果，未重复联网请求",
    "meta_token_expired": "Meta Token 无效或已过期，请重新生成 META_AD_LIBRARY_TOKEN",
    "meta_identity_verification_required": "Meta 拒绝访问：需先完成开发者身份与地点核验",
    "meta_rate_limited": "Meta 官方 API 限流，已立即停止访问",
    "meta_unsupported_version": "META_AD_LIBRARY_VERSION 版本不受支持，请改用如 v22.0",
    "tiktok_token_invalid": "TikTok 官方 API 凭据无效或权限不足",
    "tiktok_rate_limited": "TikTok 官方 API 限流，已立即停止访问",
    "tiktok_region_unsupported": "TikTok 官方研究 API 当前不支持该国家/地区（GB 可能受限）",
    "snapchat_region_unsupported": "Snapchat 官方 API 不支持该国家/地区（仅 EU-27 + TR）",
    "snapchat_rate_limited": "Snapchat 官方 API 限流，已立即停止访问",
    "free_lookup_platform_unsupported": "当前所选平台无免费公开存档支持（仅覆盖 Facebook / TikTok）",
    "rate_limited": "免费来源限流（HTTP 429），已立即停止访问",
    "source_incomplete": "部分免费来源读取失败，其余已读来源未匹配到合格广告",
    "request_limit": "已达到本轮请求预算上限",
}


def explain_reason(code):
    if not code:
        return ""
    if code in REASON_TEXT:
        return REASON_TEXT[code]
    parts = [REASON_TEXT.get(p.strip(), p.strip()) for p in str(code).split(",") if p.strip()]
    return "；".join(parts)


def _row_id_tokens(row):
    tokens = set()
    plat = row.get("platform", "")
    for field in ("archive_id", "post_id", "id"):
        val = str(row.get(field) or "").strip()
        if NUM_ID_RE.fullmatch(val):
            tokens.add(f"{plat}/post/{val}")
            tokens.add(f"{plat}/ad/{val}")
        elif plat == "snapchat" and val:
            tokens.add(f"snapchat/ad/{val}")
    return tokens


def merge_rows(rows, incoming, seen, used, limit=None):
    """Merge incoming candidates into rows with cross-channel deduplication and optional goal cap."""
    added = 0
    dupes = 0
    for item in incoming:
        if limit is not None and len(rows) >= limit:
            break
        key_tok = expansion.key(item)
        id_tok = expansion.identity(item)
        raw_tokens = _row_id_tokens(item)
        if key_tok in seen or id_tok in seen or (raw_tokens and (raw_tokens & used)):
            dupes += 1
            continue
        seen.update((key_tok, id_tok))
        used.update(raw_tokens)
        rows.append(item)
        added += 1
    return added, dupes


MONTHS = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}


def _validate_start_date(value, idx):
    if value is None or value == "":
        return None
    s = re.sub(r"^\s*started\s+running\s+on\s+", "", str(value), flags=re.I)
    s = re.sub(r"\s*开始投放\s*$", "", s).strip()
    if not s:
        return None
    parsed = None
    if DATE_RE.fullmatch(s):
        try:
            parsed = date.fromisoformat(s)
        except ValueError:
            parsed = None
    else:
        m_slash = re.fullmatch(r"(\d{4})/(\d{1,2})/(\d{1,2})", s)
        m_cn = re.fullmatch(r"(\d{4})年(\d{1,2})月(\d{1,2})日", s)
        m_us = re.fullmatch(r"([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})", s)
        m_uk = re.fullmatch(r"(\d{1,2})\s+([A-Za-z]{3,9})\.?,?\s+(\d{4})", s)
        try:
            if m_slash:
                parsed = date(int(m_slash.group(1)), int(m_slash.group(2)), int(m_slash.group(3)))
            elif m_cn:
                parsed = date(int(m_cn.group(1)), int(m_cn.group(2)), int(m_cn.group(3)))
            elif m_us and m_us.group(1).casefold() in MONTHS:
                parsed = date(int(m_us.group(3)), MONTHS[m_us.group(1).casefold()], int(m_us.group(2)))
            elif m_uk and m_uk.group(2).casefold() in MONTHS:
                parsed = date(int(m_uk.group(3)), MONTHS[m_uk.group(2).casefold()], int(m_uk.group(1)))
        except ValueError:
            parsed = None
    if parsed is None:
        raise ValueError(f"browser-import[{idx}]: invalid start_date format (use YYYY-MM-DD, Mon D YYYY, D Mon YYYY or YYYY年M月D日)")
    if parsed.year < 2004:
        raise ValueError(f"browser-import[{idx}]: start_date year out of range")
    if parsed > date.today():
        raise ValueError(f"browser-import[{idx}]: start_date cannot be in the future")
    return parsed.isoformat()


def _optional_card_extras(item, idx):
    extra = {}
    start_dt = _validate_start_date(item.get("start_date"), idx)
    if start_dt:
        extra["start_date"] = start_dt
    for key in ("title", "cta"):
        val = item.get(key)
        if isinstance(val, str) and val.strip():
            extra[key] = n.excerpt(val.strip()) if key == "title" else val.strip()[:60]
    return extra


def _parse_fb_card(item, idx, cc, cfg, today_str):
    if isinstance(item.get("text"), str) and item["text"].strip().startswith("Ad Details"):
        ad = d.browser_row(item, cfg["terms"], cc)
        aid = ad["id"]
        extra = {}
        for k in ("start_date", "title", "cta"):
            if ad.get(k):
                extra[k] = ad[k]
        if ad.get("is_active") is not None:
            extra["is_active"] = bool(ad["is_active"])
        row = market.row(
            "facebook", "host_browser_meta", aid, d.FB + "?id=" + aid,
            ad["publisher"], ad["body"], cc, "host_filter", cfg["terms"],
            id=aid, evidence_basis="host_browser_visible_dialog", **extra,
        )
        return row
    url_raw = str(item.get("url") or "").strip()
    parsed = urlsplit(url_raw)
    q = parse_qs(parsed.query, keep_blank_values=True)
    if (parsed.scheme != "https" or parsed.netloc not in ("www.facebook.com", "facebook.com", "m.facebook.com")
            or parsed.path.rstrip("/") != "/ads/library"):
        raise ValueError(f"browser-import[{idx}]: url must be official facebook.com/ads/library")
    if q.get("country") != [cc]:
        raise ValueError(f"browser-import[{idx}]: url country must match {cc}")
    if q.get("ad_type") not in (["all"], None) and q.get("ad_type") != ["all"]:
        raise ValueError(f"browser-import[{idx}]: url ad_type must be all")
    if q.get("active_status") not in (["active"], ["all"]):
        raise ValueError(f"browser-import[{idx}]: url active_status must be active or all")
    aid = str(item.get("id") or "").strip()
    if not NUM_ID_RE.fullmatch(aid):
        raise ValueError(f"browser-import[{idx}]: invalid numeric Library ID")
    if str(item.get("observed_at") or "").strip() != today_str:
        raise ValueError(f"browser-import[{idx}]: observed_at must be today ({today_str})")
    seen_cc = str(item.get("country_seen") or item.get("country") or "").strip()
    if sources.region_code(seen_cc) != cc:
        raise ValueError(f"browser-import[{idx}]: country_seen must match {cc}")
    plats = item.get("platforms")
    if isinstance(plats, list) and plats:
        norm_p = [str(p).strip().lower() for p in plats if isinstance(p, str)]
        if "facebook" not in norm_p:
            return None
    publisher = str(item.get("publisher") or "").strip()
    body = str(item.get("body") or "").strip()
    if not market.plain(publisher) or len(publisher) > 180:
        raise ValueError(f"browser-import[{idx}]: invalid visible publisher")
    if not market.plain(body) or len(body) > 5000:
        raise ValueError(f"browser-import[{idx}]: invalid visible ad body")
    extra = _optional_card_extras(item, idx)
    match_body = body
    raw_title = str(item.get("title") or "").strip()
    if raw_title and not d.hit(body, cfg["terms"]) and d.hit(raw_title, cfg["terms"]):
        match_body = f"{raw_title} — {body}"
    active_flag = None
    if "is_active" in item and isinstance(item["is_active"], bool):
        active_flag = item["is_active"]
    elif q.get("active_status") == ["active"]:
        active_flag = True
    # Match against cfg["terms"]; pop/assign is_active after market.row (which sets is_active=None).
    row = market.row(
        "facebook", "host_browser_meta", aid, d.FB + "?id=" + aid,
        publisher, match_body, cc, "host_filter", cfg["terms"],
        id=aid, evidence_basis="host_browser_visible_card", **extra,
    )
    if row and active_flag is not None:
        row["is_active"] = active_flag
    return row


def _parse_tt_card(item, idx, cc, cfg, today_str):
    url_raw = str(item.get("url") or "").strip()
    if not url_raw.startswith(d.TK):
        raise ValueError(f"browser-import[{idx}]: url must be official TikTok Top Ads detail")
    aid = sources.tiktok_id(url_raw)
    if str(item.get("id") or "").strip() != aid:
        raise ValueError(f"browser-import[{idx}]: TikTok id does not match url")
    if str(item.get("observed_at") or "").strip() != today_str:
        raise ValueError(f"browser-import[{idx}]: observed_at must be today ({today_str})")
    seen_cc = str(item.get("country_seen") or item.get("country") or "").strip()
    if sources.region_code(seen_cc) != cc:
        raise ValueError(f"browser-import[{idx}]: country_seen must match {cc}")
    publisher = str(item.get("publisher") or "").strip()
    body = str(item.get("body") or "").strip()
    if not market.plain(publisher) or len(publisher) > 180 or not market.plain(body) or len(body) > 5000:
        raise ValueError(f"browser-import[{idx}]: invalid TikTok visible publisher or body")
    extra = _optional_card_extras(item, idx)
    return market.row(
        "tiktok", "host_browser_tiktok", aid, d.top_url(aid),
        publisher, body, cc, "host_filter", cfg["terms"],
        id=aid, evidence_basis="host_browser_visible_card", **extra,
    )


def _parse_google_card(item, idx, cc, cfg, today_str):
    url_raw = str(item.get("url") or "").strip()
    m = re.fullmatch(r"https://adstransparency\.google\.com/advertiser/(AR[0-9]+)/creative/(CR[0-9]+)/?", url_raw)
    if not m:
        raise ValueError(f"browser-import[{idx}]: url must be official Google Ads Transparency creative URL")
    aid = str(item.get("id") or "").strip()
    if aid != m.group(2):
        raise ValueError(f"browser-import[{idx}]: Google creative id does not match url")
    if str(item.get("observed_at") or "").strip() != today_str:
        raise ValueError(f"browser-import[{idx}]: observed_at must be today ({today_str})")
    seen_cc = str(item.get("country_seen") or item.get("country") or "").strip()
    if sources.region_code(seen_cc) != cc:
        raise ValueError(f"browser-import[{idx}]: country_seen must match {cc}")
    publisher = str(item.get("publisher") or "").strip()
    body = str(item.get("body") or "").strip()
    if not market.plain(publisher) or len(publisher) > 180 or not market.plain(body) or len(body) > 5000:
        raise ValueError(f"browser-import[{idx}]: invalid Google visible publisher or body")
    extra = _optional_card_extras(item, idx)
    return market.row(
        "google", "host_browser_google", aid, url_raw.rstrip("/"),
        publisher, body, cc, "host_filter", cfg["terms"],
        id=aid, advertiser_id=m.group(1), evidence_basis="host_browser_visible_card", **extra,
    )


def _parse_linkedin_card(item, idx, cc, cfg, today_str):
    url_raw = str(item.get("url") or "").strip()
    m = re.fullmatch(r"https://(?:www\.)?linkedin\.com/ad-library/detail/([0-9]{6,25})/?", url_raw)
    if not m:
        raise ValueError(f"browser-import[{idx}]: url must be official LinkedIn Ad Library detail URL")
    aid = str(item.get("id") or "").strip()
    if aid != m.group(1):
        raise ValueError(f"browser-import[{idx}]: LinkedIn id does not match url")
    if str(item.get("observed_at") or "").strip() != today_str:
        raise ValueError(f"browser-import[{idx}]: observed_at must be today ({today_str})")
    seen_cc = str(item.get("country_seen") or item.get("country") or "").strip()
    if sources.region_code(seen_cc) != cc:
        raise ValueError(f"browser-import[{idx}]: country_seen must match {cc}")
    publisher = str(item.get("publisher") or "").strip()
    body = str(item.get("body") or "").strip()
    if not market.plain(publisher) or len(publisher) > 180 or not market.plain(body) or len(body) > 5000:
        raise ValueError(f"browser-import[{idx}]: invalid LinkedIn visible publisher or body")
    extra = _optional_card_extras(item, idx)
    return market.row(
        "linkedin", "host_browser_linkedin", aid, "https://www.linkedin.com/ad-library/detail/" + aid,
        publisher, body, cc, "host_filter", cfg["terms"],
        id=aid, evidence_basis="host_browser_visible_card", **extra,
    )


def load_browser_import(paths, cc, platforms, cfg):
    """Load validated host-browser visible cards from one or more local JSON files (zero automated scraping).

    Supports facebook (Meta Ad Library), tiktok (Top Ads), google (Ads Transparency), linkedin (Ad Library).
    Returns (rows, filtered_count).
    """
    file_list = [Path(paths)] if isinstance(paths, (str, Path)) else [Path(p) for p in paths]
    if not file_list or len(file_list) > MAX_BROWSER_IMPORT_FILES:
        raise ValueError(f"browser-import accepts 1..{MAX_BROWSER_IMPORT_FILES} JSON files")
    today_str = date.today().isoformat()
    out = []
    filtered = 0
    total_cards = 0
    for file_path in file_list:
        if not file_path.is_file():
            raise ValueError(f"browser-import file not found: {file_path.name}")
        if file_path.stat().st_size > MAX_BROWSER_IMPORT_BYTES:
            raise ValueError("browser-import file exceeds 2 MB limit")
        data = research.read(file_path)
        if not isinstance(data, list) or not data:
            raise ValueError("browser-import must be a non-empty JSON array of visible ad cards")
        total_cards += len(data)
        if total_cards > MAX_BROWSER_IMPORT_RECORDS:
            raise ValueError(f"browser-import total exceeds {MAX_BROWSER_IMPORT_RECORDS} visible ad cards")
        for idx, item in enumerate(data):
            if not isinstance(item, dict):
                raise ValueError(f"browser-import[{idx}]: expected object")
            plat = str(item.get("platform") or "").strip().lower()
            if plat not in ("facebook", "tiktok", "google", "linkedin"):
                raise ValueError(f"browser-import[{idx}]: platform must be facebook, tiktok, google or linkedin")
            if plat not in platforms:
                filtered += 1
                continue
            try:
                if plat == "facebook":
                    row = _parse_fb_card(item, idx, cc, cfg, today_str)
                elif plat == "tiktok":
                    row = _parse_tt_card(item, idx, cc, cfg, today_str)
                elif plat == "google":
                    row = _parse_google_card(item, idx, cc, cfg, today_str)
                else:
                    row = _parse_linkedin_card(item, idx, cc, cfg, today_str)
            except ValueError as exc:
                msg = str(exc)
                raise ValueError(msg if msg.startswith("browser-import[") else f"browser-import[{idx}]: {msg}") from None
            if not row:
                filtered += 1
                continue
            if expansion.reason(row, cfg) or market.conflict(row["publisher"], row["body"], cc):
                filtered += 1
                continue
            out.append(row)
    return out, filtered


def load_prior_relay(folder, cc, platforms, terms):
    """Validate and load a prior relay directory for zero-requery continuation (--from-relay)."""
    src = Path(folder)
    if not (src / "status.json").is_file() or not (src / "matches.json").is_file():
        raise ValueError("--from-relay requires a completed lookup directory with status.json and matches.json")
    if (src / "partial.json").exists():
        raise ValueError("--from-relay directory is incomplete (partial.json present)")
    state = research.read(src / "status.json")
    rows = research.read(src / "matches.json")
    if state.get("audit_digest") != market.audit_digest(state):
        raise ValueError("--from-relay status.json integrity check failed")
    prior_platforms = list(state.get("counts", {}))
    prior_terms = state.get("terms", [])
    if state.get("scope_digest") != n.digest([prior_terms, state.get("requested_country"), prior_platforms, rows]):
        raise ValueError("--from-relay matches.json integrity check failed")
    if state.get("requested_country") != cc:
        raise ValueError(f"--from-relay country mismatch: {state.get('requested_country')} != {cc}")
    if prior_platforms != platforms:
        raise ValueError(f"--from-relay platforms mismatch: {prior_platforms} != {platforms}")
    prior_relay = state.get("relay") or {}
    prior_chs = {c["channel"]: c for c in prior_relay.get("channels", []) if isinstance(c, dict) and "channel" in c}
    seen = set(state.get("progress", {}).get("fingerprints", []))
    used = set(state.get("progress", {}).get("visited", []))
    for r in rows:
        seen.update((expansion.key(r), expansion.identity(r)))
        used.update(_row_id_tokens(r))
    return dict(
        rows=list(rows),
        ch1=prior_chs.get("official_api"),
        ch2=prior_chs.get("free_lookup"),
        seen=seen,
        used=used,
        checks=list(state.get("checks", [])),
    )


def browser_routes(terms, cc, platforms):
    """Return official web URLs for normal host-browser viewing (Channel 3)."""
    routes = []
    for term in list(dict.fromkeys(terms))[:4]:
        plan = sources.build_plan([term], [cc])[0]
        entry = {"term": term}
        if "facebook" in platforms:
            entry["facebook"] = plan["meta"] + "&publisher_platforms%5B0%5D=facebook"
        if "tiktok" in platforms:
            entry["tiktok"] = plan["tiktok"]
        if "google" in platforms:
            entry["google"] = plan["google"]
        if "linkedin" in platforms:
            entry["linkedin"] = plan["linkedin"]
        if len(entry) > 1:
            routes.append(entry)
    return routes


def prepare_browser_kit(terms, cc, platforms, out_dir):
    """Write ready-to-open official browser links and a pre-filled import JSON template."""
    dest = Path(out_dir)
    if dest.exists():
        raise ValueError("Choose a fresh output directory for prepare-browser")
    if sources.region_code(cc) != cc:
        raise ValueError("Use a known two-letter country code")
    clean_terms = [t.strip() for t in terms if t and t.strip()][:4]
    if not clean_terms:
        raise ValueError("Supply at least one search term")
    routes = browser_routes(clean_terms, cc, platforms)
    today_str = date.today().isoformat()
    dest.mkdir(parents=True)
    md_lines = [
        f"# 第 3 渠道：宿主浏览器可见导入准备包 · {cc}",
        "",
        "请用浏览器**正常打开**以下官方公开页面，将页面可见广告卡片填入 `browser-import.template.json`（改名为 `cards.json`），然后传给 `lookup --browser-import cards.json`（支持加 `--from-relay 上轮目录` 秒级续跑）。",
        "",
        "**红线**：严禁脚本批量抓取、绕过登录/验证码或探测非公开接口。",
        "",
    ]
    for r in routes:
        md_lines.append(f"## 关键词：{n.md(r['term'])}")
        for p, label in (("facebook", "Meta 广告库"), ("tiktok", "TikTok Top Ads"),
                         ("google", "Google Ads Transparency"), ("linkedin", "LinkedIn Ad Library")):
            if r.get(p):
                md_lines.append(f"- [{label}]({r[p]})")
        md_lines.append("")
    md_lines.extend([
        "## 下一步秒级续跑命令示例",
        "",
        "```bash",
        f'python scripts/teardown.py lookup --from-relay <上轮目录> --country {cc} --term "{clean_terms[0]}" --platform both --goal 30 --browser-import cards.json --out <新目录>',
        "```",
        "",
    ])
    (dest / "routes.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    template = []
    first = routes[0]
    if "facebook" in platforms:
        template.append(dict(
            platform="facebook", id="100000000000001", observed_at=today_str,
            country_seen=cc, publisher="Example Advertiser",
            body=f"Replace with visible ad copy mentioning {clean_terms[0]}.",
            start_date=today_str, title="Optional headline", cta="Shop Now",
            url=first["facebook"],
        ))
    if "tiktok" in platforms:
        template.append(dict(
            platform="tiktok", id="7000000000000000001", observed_at=today_str,
            country_seen=cc, publisher="Example Advertiser",
            body=f"Replace with visible Ad caption mentioning {clean_terms[0]}.",
            url="https://ads.tiktok.com/business/creativecenter/topads/7000000000000000001/pc/en",
        ))
    if "google" in platforms:
        template.append(dict(
            platform="google", id="CR1000000001", observed_at=today_str,
            country_seen=cc, publisher="Example Advertiser",
            body=f"Replace with visible copy mentioning {clean_terms[0]}.",
            url="https://adstransparency.google.com/advertiser/AR1000000001/creative/CR1000000001",
        ))
    if "linkedin" in platforms:
        template.append(dict(
            platform="linkedin", id="9000000001", observed_at=today_str,
            country_seen=cc, publisher="Example Advertiser",
            body=f"Replace with visible copy mentioning {clean_terms[0]}.",
            url="https://www.linkedin.com/ad-library/detail/9000000001",
        ))
    n.write_json(dest / "browser-import.template.json", template)
    return dict(out=str(dest), routes=len(routes), templates=len(template))


def estimate_scavio_credits(deficit):
    """1 credit per search page (~20 ads/page), capped at 10 credits per estimate prompt."""
    if deficit <= 0:
        return 0
    return max(1, min(10, (deficit + 19) // 20))


def _parse_scavio_date(val):
    if val is None or val == "" or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        try:
            from datetime import datetime, timezone
            ts = val / 1000.0 if val > 10_000_000_000 else float(val)
            parsed = datetime.fromtimestamp(ts, timezone.utc).date()
        except (OSError, OverflowError, ValueError):
            return None
        return parsed.isoformat() if 2004 <= parsed.year and parsed <= date.today() else None
    s = str(val).strip()
    if DATE_RE.fullmatch(s[:10]):
        try:
            parsed = date.fromisoformat(s[:10])
        except ValueError:
            return None
        return parsed.isoformat() if 2004 <= parsed.year and parsed <= date.today() else None
    return None


def _assert_redacted(obj, secret):
    if secret and secret in json.dumps(obj, ensure_ascii=False, default=str):
        raise ValueError("redaction_failed")


def run_scavio_stage(a, platforms, cfg, target, rows, seen, used, *, _collect=None):
    """Channel 4 gate & optional executor. Never runs without explicit user approval."""
    deficit = max(0, target - len(rows))
    if deficit == 0:
        return dict(
            step=4, channel="scavio", label=LABELS["scavio"],
            status="skipped", added=0, duplicates_dropped=0,
            total_after=len(rows), estimated_credits=0,
            credit_rate="1 积分/次", reason="goal_met_earlier",
        ), None
    est = estimate_scavio_credits(deficit)
    key_present = bool(os.environ.get("SCAVIO_API_KEY", "").strip())
    approved = bool(getattr(a, "scavio_approved", False))
    max_credits = int(getattr(a, "scavio_max_credits", 0) or 0)
    if not (approved and max_credits > 0):
        plat_note = "（注：Scavio 仅覆盖 Facebook，不补齐 TikTok）" if "tiktok" in platforms else ""
        prompt = (
            f"前三渠道去重合计 {len(rows)} / {target} 条，仍差 {deficit} 条。"
            f"可选开启第 4 渠道 Scavio（1 积分/次，预计消耗 {est} 积分，仅在您明确同意后执行；"
            f"当前环境变量 SCAVIO_API_KEY {'已检测到' if key_present else '未检测到'}）{plat_note}。"
            f"如同意，请在原命令后追加 `--scavio-approved --scavio-max-credits {est}`。"
        )
        return dict(
            step=4, channel="scavio", label=LABELS["scavio"],
            status="awaiting_user_approval", added=0, duplicates_dropped=0,
            total_after=len(rows), deficit=deficit, estimated_credits=est,
            credit_rate="1 积分/次", key_present=key_present,
            reason="scavio_requires_user_approval",
        ), prompt
    if "facebook" not in platforms:
        return dict(
            step=4, channel="scavio", label=LABELS["scavio"],
            status="skipped", added=0, duplicates_dropped=0,
            total_after=len(rows), estimated_credits=est,
            credit_rate="1 积分/次", reason="scavio_platform_unsupported",
        ), None
    token = os.environ.get("SCAVIO_API_KEY", "").strip()
    if not token:
        return dict(
            step=4, channel="scavio", label=LABELS["scavio"],
            status="unavailable", added=0, duplicates_dropped=0,
            total_after=len(rows), estimated_credits=est,
            credit_rate="1 积分/次", key_present=False,
            reason="scavio_api_key_missing",
        ), None

    collector = _collect or scavio.collect
    credits_used = 0
    last_remaining = None
    last_stop_reason = ""
    total_added = 0
    total_dupes = 0
    status = "ok"
    reason = "ok"
    terms = expansion.distinct(list(cfg["core"][:4]) + list(cfg["brands"][:2]))
    for term in terms:
        if len(rows) >= target or credits_used >= max_credits:
            break
        remaining_credits = max_credits - credits_used
        # scavio.collect accepts 1..30 pages; bound strictly by remaining approved credits.
        page_cap = min(remaining_credits, max(1, (target - len(rows) + 19) // 20))
        try:
            export = collector("search", term, a.country, "active", page_cap, token)
        except Exception as exc:
            err_msg = str(exc)
            if "redaction_failed" in err_msg:
                raise
            if "HTTP_401" in err_msg or "HTTP_403" in err_msg:
                reason = "scavio_auth_failed"
                last_stop_reason = "auth_failed"
            elif "HTTP_429" in err_msg:
                reason = "scavio_rate_limited"
                last_stop_reason = "HTTP_429"
            else:
                reason = "scavio_error"
                last_stop_reason = "error"
            status = "partial" if total_added > 0 else "unavailable"
            break
        reported = export.get("cost") if isinstance(export, dict) else None
        remaining = export.get("remaining") if isinstance(export, dict) else None
        stop_r = str(export.get("stop_reason") or "") if isinstance(export, dict) else ""
        exp_status = str(export.get("status") or "ok") if isinstance(export, dict) else "ok"
        billing_unverified = False
        if isinstance(reported, int) and not isinstance(reported, bool) and reported >= 0:
            credits_used += reported
        else:
            billing_unverified = True
            credits_used += page_cap
        if isinstance(remaining, int) and not isinstance(remaining, bool) and remaining >= 0:
            last_remaining = remaining
        if stop_r:
            last_stop_reason = stop_r
        raw_ads = export.get("data") if isinstance(export, dict) and isinstance(export.get("data"), list) else []
        incoming = []
        for item in raw_ads:
            if not isinstance(item, dict):
                continue
            aid = str(item.get("ad_archive_id") or item.get("id") or "").strip()
            if not NUM_ID_RE.fullmatch(aid):
                continue
            snap = item.get("snapshot") if isinstance(item.get("snapshot"), dict) else {}
            pub = str(item.get("page_name") or snap.get("page_name") or "").strip()
            body_raw = item.get("body")
            if not body_raw and isinstance(snap.get("body"), dict):
                body_raw = snap["body"].get("text")
            if not body_raw and isinstance(item.get("ad_creative_bodies"), list) and item["ad_creative_bodies"]:
                body_raw = item["ad_creative_bodies"][0]
            body = str(body_raw or "").strip()
            if not market.plain(pub) or not market.plain(body):
                continue
            raw_title = str(snap.get("title") or item.get("title") or "").strip()
            match_body = body
            if raw_title and not d.hit(body, cfg["terms"]) and d.hit(raw_title, cfg["terms"]):
                match_body = f"{raw_title} — {body}"
            if expansion.reason(dict(publisher=pub, title=raw_title, body=match_body), cfg) or market.conflict(pub, match_body, a.country):
                continue
            extra = {}
            start_dt = _parse_scavio_date(item.get("start_date") or snap.get("start_date"))
            if start_dt:
                extra["start_date"] = start_dt
            if raw_title:
                extra["title"] = n.excerpt(raw_title)
            raw_cta = str(snap.get("cta_text") or item.get("cta_text") or "").strip()
            if raw_cta:
                extra["cta"] = raw_cta[:60]
            row = market.row(
                "facebook", "scavio_api", aid, d.FB + "?id=" + aid,
                pub, match_body, a.country, "scavio_api", cfg["terms"],
                id=aid, **extra,
            )
            if not row:
                continue
            row.update(
                source_type="scavio_api",
                source_checked=True,
                detail_checked=True,
                reference_only=True,
                is_active=item.get("is_active") if isinstance(item.get("is_active"), bool) else None,
            )
            _assert_redacted(row, token)
            incoming.append(row)
        added, dupes = merge_rows(rows, incoming, seen, used, limit=target)
        total_added += added
        total_dupes += dupes
        # Stop immediately on partial/billing/limit conditions after retaining merged ads.
        if stop_r == "HTTP_429":
            reason = "scavio_rate_limited"
            status = "partial" if total_added > 0 else "unavailable"
            break
        if stop_r == "credits_exhausted" or remaining == 0:
            reason = "scavio_credits_exhausted"
            status = "partial" if total_added > 0 else "unavailable"
            break
        if stop_r == "verify_billing" or billing_unverified:
            reason = "scavio_verify_billing"
            status = "partial" if total_added > 0 else "unavailable"
            break
        if exp_status == "partial":
            reason = "scavio_error"
            status = "partial" if total_added > 0 else "unavailable"
            break
    if total_added == 0 and status == "ok":
        reason = "all_filtered_or_duplicate" if total_dupes > 0 else "no_match"
    entry = dict(
        step=4, channel="scavio", label=LABELS["scavio"],
        status=status, added=total_added, duplicates_dropped=total_dupes,
        sources={"scavio_api": total_added} if total_added > 0 else {},
        total_after=len(rows), credits_used=credits_used,
        max_credits_approved=max_credits, credit_rate="1 积分/次",
        reason=reason,
    )
    if last_remaining is not None:
        entry["credits_remaining"] = last_remaining
    if last_stop_reason:
        entry["stop_reason"] = last_stop_reason
    _assert_redacted(entry, token)
    return entry, None


def build_summary(goal, channels, stopped_at, total_unique, browser_urls=None, scavio_prompt=None):
    return dict(
        order=list(ORDER),
        goal=goal,
        total_unique=total_unique,
        goal_met=total_unique >= goal,
        stopped_at=stopped_at,
        channels=channels,
        host_browser_routes=browser_urls or [],
        scavio_prompt=scavio_prompt,
    )


def diagnostic_summary(relay_info):
    """Term-free relay snapshot for diagnostic.json (omits search-term URLs)."""
    return dict(
        order=list(relay_info.get("order", ORDER)),
        goal=relay_info.get("goal"),
        total_unique=relay_info.get("total_unique"),
        goal_met=relay_info.get("goal_met"),
        stopped_at=relay_info.get("stopped_at"),
        channels=relay_info.get("channels", []),
        scavio_prompt=relay_info.get("scavio_prompt"),
    )


def render_markdown(relay_info):
    if not relay_info or not relay_info.get("channels"):
        return []
    lines = [
        "## 多渠道接力明细（按顺序执行，去重凑满 goal 即停）",
        "",
        f"目标 {relay_info['goal']} 条 · 最终去重合计 **{relay_info['total_unique']}** 条"
        + (f" · 已在渠道 `{relay_info['stopped_at']}` 达标并提前停止。" if relay_info.get("stopped_at") else " · 尚未达标。"),
        "",
        "| 顺序 | 渠道 | 状态 | 新增（去重） | 累计 | 原因 / 说明 |",
        "|---:|---|---|---:|---:|---|",
    ]
    for ch in relay_info["channels"]:
        why = explain_reason(ch.get("reason", ""))
        if ch.get("sources"):
            src_summary = "、".join(f"{k}:{v}" for k, v in ch["sources"].items())
            why = f"{why}（{src_summary}）"
        if ch.get("channel") == "scavio" and "credits_used" in ch:
            bill = f"实耗 {ch['credits_used']}/{ch.get('max_credits_approved', 0)} 积分"
            if ch.get("credits_remaining") is not None:
                bill += f"、剩余 {ch['credits_remaining']} 积分"
            why = f"{why}（{bill}）"
        lines.append(
            f"| {ch['step']} | {n.md(ch['label'])} | {ch['status']} | {ch['added']} | {ch['total_after']} | {n.md(why)} |"
        )
    lines.append("")
    if relay_info.get("host_browser_routes"):
        lines.append("第 3 渠道（宿主浏览器正常浏览官方页后导出 JSON 用 `--browser-import` 接力导入，严禁脚本批量抓取）：")
        for r in relay_info["host_browser_routes"]:
            parts = []
            if r.get("facebook"):
                parts.append(f"[Meta 广告库 · {n.md(r['term'])}]({r['facebook']})")
            if r.get("tiktok"):
                parts.append(f"[TikTok Top Ads · {n.md(r['term'])}]({r['tiktok']})")
            if parts:
                lines.append("- " + " / ".join(parts))
        lines.append("")
    if relay_info.get("scavio_prompt"):
        lines.append("> **第 4 渠道 Scavio 待用户确认**：" + n.md(relay_info["scavio_prompt"]))
        lines.append("")
    return lines
