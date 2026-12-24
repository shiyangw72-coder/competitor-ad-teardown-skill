"""Official public ad library APIs, licensed open datasets, and regional coverage guidance.

Strictly Python stdlib only. Zero embedded keys or user business data.
Credentials are read exclusively from runtime environment variables and redacted from all outputs.
"""
from datetime import date, datetime, timedelta, timezone
import http.client
import json
import os
from pathlib import Path
import re
import socket
import ssl
import time
from urllib.parse import parse_qs, urlencode, urlsplit

import discover as d
import egress
import expansion
import inspect_assets as net
import market
import normalize_ads as n

META_HOST = "graph.facebook.com"
SNAP_HOST = "adsapi.snapchat.com"
TIKTOK_API_HOST = "open.tiktokapis.com"

META_COMMERCIAL_COUNTRIES = frozenset((
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR",
    "HU", "IE", "IT", "LV", "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK",
    "SI", "ES", "SE", "GB",
))

TIKTOK_COMMERCIAL_COUNTRIES = frozenset((
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR",
    "HU", "IS", "IE", "IT", "LV", "LI", "LT", "LU", "MT", "NL", "NO", "PL",
    "PT", "RO", "SK", "SI", "ES", "SE", "GB",
))

SNAP_COMMERCIAL_COUNTRIES = (META_COMMERCIAL_COUNTRIES - frozenset(("GB",))) | frozenset(("TR",))

ALLOWED_OPEN_LICENSES = frozenset((
    "CC-BY-4.0", "CC-BY-SA-4.0", "CC0-1.0", "MIT", "Apache-2.0", "ODC-BY-1.0",
))

MAX_JSON_BYTES = 10_000_000
MAX_OPEN_DATASET_BYTES = 20_000_000
SNAP_ID_RE = re.compile(r"^[A-Za-z0-9_-]{6,80}$")
NUM_ID_RE = re.compile(r"^[0-9]{6,25}$")
API_VER_RE = re.compile(r"^v[0-9]+\.[0-9]+$")

FATAL_API_CODES = frozenset((
    "meta_token_expired",
    "meta_identity_verification_required",
    "meta_rate_limited",
    "meta_unsupported_version",
    "tiktok_token_invalid",
    "tiktok_rate_limited",
    "tiktok_region_unsupported",
    "snapchat_region_unsupported",
    "snapchat_rate_limited",
))

ERROR_HINTS = {
    "meta_token_expired": "Meta Token 无效或已过期，请在 developers.facebook.com 重新生成 META_AD_LIBRARY_TOKEN",
    "meta_identity_verification_required": "Meta 拒绝访问：需先完成身份和地点确认（Identity Confirmation）并确认应用权限",
    "meta_rate_limited": "Meta 官方 API 触发限流，已立即停止访问，请稍后再试",
    "meta_unsupported_version": "META_AD_LIBRARY_VERSION 不受支持，请改为当前可用版本（如 v22.0）",
    "tiktok_token_invalid": "TikTok 官方 API 凭据无效或权限不足，请检查 TIKTOK_COMMERCIAL_TOKEN / 审批范围",
    "tiktok_rate_limited": "TikTok 官方 API 触发限流，已立即停止访问",
    "tiktok_region_unsupported": "TikTok 官方研究 API 当前不支持该国家/地区（如 GB 可能受限，仅 EEA 稳定可用）",
    "snapchat_region_unsupported": "Snapchat 官方 Ads Library API 不支持该国家/地区（仅 EU-27 + TR）",
    "snapchat_rate_limited": "Snapchat 官方 API 触发限流，已立即停止访问",
    "meta_official_token_missing": "未设置免费 META_AD_LIBRARY_TOKEN（EU/GB 商业库需用户自备开发者 Token）",
    "meta_official_commercial_unsupported_country": "Meta 官方 API 不开放该国商业广告（仅 EU-27 + GB）",
    "tiktok_official_token_missing": "未设置 TikTok 官方研究 API 凭据",
    "tiktok_official_commercial_unsupported_country": "TikTok 官方 API 不开放该国商业库（仅 EEA + GB）",
    "snapchat_official_commercial_unsupported_country": "Snapchat 官方 API 不开放该国（仅 EU-27 + TR）",
    "tiktok_official_auth_failed": "TikTok 官方 API Client Credentials 换取 Token 失败",
}


def _classify_error(host, status, payload):
    """Classify non-200 official API errors into safe enum codes without leaking secrets."""
    err_obj = payload.get("error") if isinstance(payload, dict) and isinstance(payload.get("error"), dict) else {}
    code = err_obj.get("code")
    msg = str(err_obj.get("message") or "").casefold()
    if host == META_HOST:
        if code == 190 or status == 401:
            return "meta_token_expired"
        if code in (10, 200) or status == 403:
            return "meta_identity_verification_required"
        if code in (4, 17, 613) or status == 429:
            return "meta_rate_limited"
        if code == 2635:
            return "meta_unsupported_version"
    elif host == TIKTOK_API_HOST:
        if status == 401 or code in ("access_token_invalid", "scope_not_authorized"):
            return "tiktok_token_invalid"
        if status == 429 or code == "rate_limit_exceeded":
            return "tiktok_rate_limited"
        if status == 400 and (code in ("invalid_params",) or any(k in msg for k in ("country", "region", "unsupported"))):
            return "tiktok_region_unsupported"
    elif host == SNAP_HOST:
        if status == 400:
            return "snapchat_region_unsupported"
        if status == 429:
            return "snapchat_rate_limited"
    return "HTTP " + str(status)


def _env_present(name):
    return bool(os.environ.get(name, "").strip())


def _safe_error(msg, secrets=()):
    text = str(msg)
    for s in secrets:
        if s and s in text:
            return "redacted_error"
    return text


def _assert_redacted(obj, secrets):
    active = [s for s in secrets if s]
    if not active:
        return
    blob = json.dumps(obj, ensure_ascii=False, default=str)
    for s in active:
        if s in blob:
            raise ValueError("redaction_failed")


def _parse_iso_date(value):
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip()
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", raw)
    if m:
        try:
            return date.fromisoformat(m.group(1)).isoformat()
        except ValueError:
            return None
    if re.fullmatch(r"\d{8}", raw):
        try:
            return date(int(raw[:4]), int(raw[4:6]), int(raw[6:8])).isoformat()
        except ValueError:
            return None
    return None


def _request_json(host, path, *, method="GET", body=None, headers=None, proxy=None,
                  timeout=25, secrets=()):
    """Bounded HTTPS JSON request without redirects. Never leaks secrets."""
    if host not in (META_HOST, SNAP_HOST, TIKTOK_API_HOST):
        raise ValueError("Unexpected official API host")
    if not path.startswith("/") or "\r" in path or "\n" in path or " " in path:
        raise ValueError("Invalid API path")
    url = "https://" + host + path
    route = proxy if isinstance(proxy, egress.Route) else egress.select(host, False)
    if route.kind in ("unsupported_proxy", "missing_proxy"):
        raise ValueError(route.kind)
    proxy_hosts = (host,) if route.kind == "https_proxy" else ()
    _, ip = net.endpoint(url, proxy_hosts)
    context = ssl.create_default_context()
    if route.kind == "https_proxy":
        destination = net.endpoint(url)[1] if route.protocol == "socks5" else None
        conn = egress.PublicConnection(host, route, timeout, context, destination)
    else:
        conn = http.client.HTTPSConnection(host, 443, timeout=timeout, context=context)
        conn._create_connection = lambda *args, **kwargs: socket.create_connection((ip, 443), timeout=timeout)
    req_headers = {
        "User-Agent": "competitor-ad-teardown/" + egress.BUILD,
        "Accept": "application/json",
        "Accept-Encoding": "identity",
    }
    if headers:
        req_headers.update(headers)
    payload = None
    if body is not None:
        if isinstance(body, (dict, list)):
            payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
            req_headers.setdefault("Content-Type", "application/json")
        elif isinstance(body, bytes):
            payload = body
        elif isinstance(body, str):
            payload = body.encode("utf-8")
    try:
        conn.request(method, path, body=payload, headers=req_headers)
        resp = conn.getresponse()
        if resp.status in (301, 302, 303, 307, 308):
            raise ValueError("HTTP " + str(resp.status))
        if resp.status != 200:
            raw_err = b""
            try:
                raw_err = resp.read(4096)
            except OSError:
                raw_err = b""
            err_payload = None
            if raw_err:
                try:
                    parsed = json.loads(raw_err.decode("utf-8", "replace"))
                    if isinstance(parsed, dict):
                        err_payload = parsed
                except ValueError:
                    err_payload = None
            raise ValueError(_classify_error(host, resp.status, err_payload))
        cl = resp.getheader("Content-Length")
        if cl and cl.isdigit() and int(cl) > MAX_JSON_BYTES:
            raise ValueError("response_too_large")
        buf = bytearray()
        while len(buf) <= MAX_JSON_BYTES:
            chunk = resp.read1(min(65536, MAX_JSON_BYTES - len(buf) + 1))
            if not chunk:
                break
            buf.extend(chunk)
        if len(buf) > MAX_JSON_BYTES:
            raise ValueError("response_too_large")
        data = json.loads(buf.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("unexpected_schema")
        _assert_redacted(data, secrets)
        return data
    except ValueError as exc:
        msg = str(exc)
        if msg == "redaction_failed":
            raise ValueError("redaction_failed") from None
        raise ValueError(_safe_error(msg, secrets)) from None
    except (OSError, http.client.HTTPException, UnicodeDecodeError, RecursionError):
        raise ValueError("transport_or_response_error") from None
    finally:
        conn.close()


def _record_skip(skips, platform, source_url, cause):
    skips.append(dict(platform=platform, source_url=source_url, cause=cause))


def _meta_version():
    ver = os.environ.get("META_AD_LIBRARY_VERSION", "v22.0").strip() or "v22.0"
    if not API_VER_RE.fullmatch(ver):
        raise ValueError("Invalid META_AD_LIBRARY_VERSION")
    return ver


def _extract_meta_copy(item):
    bodies = [x.strip() for x in (item.get("ad_creative_bodies") or [])
              if isinstance(x, str) and market.plain(x)]
    titles = [x.strip() for x in (item.get("ad_creative_link_titles") or [])
              if isinstance(x, str) and market.plain(x)]
    descs = [x.strip() for x in (item.get("ad_creative_link_descriptions") or [])
             if isinstance(x, str) and market.plain(x)]
    body = bodies[0] if bodies else (titles[0] if titles else (descs[0] if descs else ""))
    title = titles[0] if titles else ""
    return body, title


def collect_meta(req, a, cfg, rows, skips, log, seen, used, *, _get=None):
    """Query Meta Official Ad Library API for EU/GB commercial ads (free, user-supplied token)."""
    fetcher = _get or _request_json
    cc = a.country
    if cc not in META_COMMERCIAL_COUNTRIES:
        return False, ["meta_official_commercial_unsupported_country"]
    token = os.environ.get("META_AD_LIBRARY_TOKEN", "").strip()
    if not token:
        return False, ["meta_official_token_missing"]
    ver = _meta_version()
    limit = a.goal or a.limit
    terms = expansion.distinct(list(cfg["core"][:6]) + list(cfg["brands"][:4]))
    # Intentionally omit ad_snapshot_url because Meta embeds access_token inside it.
    field_list = [
        "id", "page_id", "page_name", "ad_creation_time",
        "ad_delivery_start_time", "ad_delivery_stop_time",
        "ad_creative_bodies", "ad_creative_link_titles",
        "ad_creative_link_captions", "ad_creative_link_descriptions",
        "publisher_platforms", "languages",
    ]
    if cc != "GB":
        field_list.append("eu_total_reach")
    fields = ",".join(field_list)
    called = False
    notes = []
    statuses = ("ACTIVE", "ALL") if a.goal else ("ACTIVE",)
    for active_status in statuses:
        if active_status == "ALL" and sum(r["platform"] == "facebook" for r in rows) >= limit:
            break
        for term in terms:
            if (META_HOST in req.stopped or req.count >= req.budget
                    or len(rows) >= limit or sum(r["platform"] == "facebook" for r in rows) >= limit):
                return called, list(dict.fromkeys(notes))
            after = ""
            seen_cursors = set()
            for page_no in range(1, 6):
                if META_HOST in req.stopped or req.count >= req.budget or len(rows) >= limit:
                    return called, list(dict.fromkeys(notes))
                params = {
                    "ad_reached_countries": json.dumps([cc]),
                    "ad_type": "ALL",
                    "ad_active_status": active_status,
                    "search_type": "KEYWORD_UNORDERED",
                    "search_terms": term,
                    "limit": "50",
                    "fields": fields,
                }
                if after:
                    params["after"] = after
                path = "/" + ver + "/ads_archive?" + urlencode(params)
                headers = {"Authorization": "Bearer " + token}
                called = True

                def _fetch(p=path, h=headers):
                    proxy = req.proxy(META_HOST, a.proxy)
                    data = fetcher(META_HOST, p, method="GET", headers=h, proxy=proxy, secrets=(token,))
                    n.check_error(data)
                    if not isinstance(data.get("data"), list):
                        raise ValueError("unexpected_schema")
                    return data

                step_before = len(req.log)
                resp = market.attempt(req, "facebook", META_HOST, "official_api", _fetch)
                if resp is None:
                    if len(req.log) > step_before:
                        err_code = req.log[-1].get("reason", "")
                        if err_code in FATAL_API_CODES:
                            notes.append(err_code)
                    break
                items = resp.get("data") or []
                added_page = 0
                for item in items:
                    if len(rows) >= limit:
                        break
                    if not isinstance(item, dict):
                        continue
                    aid = str(item.get("id", "")).strip()
                    if not NUM_ID_RE.fullmatch(aid):
                        continue
                    plat_list = [str(p).strip().lower() for p in (item.get("publisher_platforms") or [])
                                 if isinstance(p, str)]
                    if "facebook" not in plat_list:
                        _record_skip(skips, "facebook", "https://www.facebook.com/ads/library/?id=" + aid,
                                     "non_facebook_placement")
                        continue
                    page_name = item.get("page_name")
                    if not market.plain(page_name):
                        continue
                    body, title = _extract_meta_copy(item)
                    if not body:
                        continue
                    match_body = body
                    if title and not d.hit(body, cfg["terms"]) and d.hit(title, cfg["terms"]):
                        match_body = f"{title} — {body}"
                    if expansion.reason(dict(publisher=page_name, title=title, body=match_body), cfg):
                        _record_skip(skips, "facebook", "https://www.facebook.com/ads/library/?id=" + aid,
                                     "filtered")
                        continue
                    if market.conflict(page_name, title + " " + body, cc):
                        _record_skip(skips, "facebook", "https://www.facebook.com/ads/library/?id=" + aid,
                                     "market_conflict")
                        continue
                    source_url = "https://www.facebook.com/ads/library/?id=" + aid
                    row = market.row(
                        "facebook", "meta_official_api", aid, source_url,
                        page_name, match_body, cc, "official_api", cfg["terms"],
                    )
                    if not row:
                        continue
                    start_dt = _parse_iso_date(item.get("ad_delivery_start_time"))
                    stop_dt = _parse_iso_date(item.get("ad_delivery_stop_time"))
                    row.update(
                        id=aid,
                        source_type="api",
                        reference_only=False,
                        source_checked=True,
                        detail_checked=True,
                        is_active=(stop_dt is None),
                        publisher_platforms=plat_list,
                    )
                    if title:
                        row["title"] = n.excerpt(title)
                    if start_dt:
                        row["start_date"] = start_dt
                    if stop_dt:
                        row["end_date"] = stop_dt
                    if isinstance(item.get("eu_total_reach"), int) and not isinstance(item.get("eu_total_reach"), bool) and item["eu_total_reach"] >= 0:
                        row["eu_total_reach"] = item["eu_total_reach"]
                    if item.get("page_id") is not None and re.fullmatch(r"[0-9]{1,30}", str(item["page_id"])):
                        row["page_id"] = str(item["page_id"])
                    if isinstance(item.get("languages"), list):
                        row["languages"] = [str(x)[:10] for x in item["languages"] if isinstance(x, str)][:10]
                    _assert_redacted(row, (token,))
                    key_tok = expansion.key(row)
                    id_tok = expansion.identity(row)
                    post_tok = "facebook/post/" + aid
                    if post_tok in used or key_tok in seen or id_tok in seen:
                        continue
                    used.add(post_tok)
                    seen.update((key_tok, id_tok))
                    rows.append(row)
                    added_page += 1
                log.append(dict(platform="facebook", term=term, layer="official_api",
                                active_status=active_status, page=page_no,
                                initial=len(items), added=added_page))
                if not items:
                    break
                paging = resp.get("paging") or {}
                cursors = paging.get("cursors") if isinstance(paging, dict) else {}
                nxt = cursors.get("after") if isinstance(cursors, dict) else ""
                if not (isinstance(paging, dict) and paging.get("next") and isinstance(nxt, str) and nxt):
                    break
                if nxt in seen_cursors:
                    break
                seen_cursors.add(nxt)
                after = nxt
    return called, list(dict.fromkeys(notes))


def collect_snapchat(req, a, cfg, rows, skips, log, seen, used, *, _get=None):
    """Query Snapchat Ads Library public official REST API (keyless, EU-27 + TR)."""
    fetcher = _get or _request_json
    cc = a.country
    if cc not in SNAP_COMMERCIAL_COUNTRIES:
        return False, ["snapchat_official_commercial_unsupported_country"]
    snap_cc = "el" if cc == "GR" else cc.lower()
    limit = a.goal or a.limit
    terms = expansion.distinct(list(cfg["brands"][:6]) + list(cfg["core"][:6]))[:8]
    end_dt = datetime.now(timezone.utc).replace(microsecond=0)
    start_dt = end_dt - timedelta(days=365)
    start_iso = start_dt.isoformat().replace("+00:00", "Z")
    end_iso = end_dt.isoformat().replace("+00:00", "Z")
    max_pages = 8 if a.goal else 4
    called = False
    notes = []
    for term in terms:
        if (SNAP_HOST in req.stopped or req.count >= req.budget
                or len(rows) >= limit or sum(r["platform"] == "snapchat" for r in rows) >= limit):
            return called, list(dict.fromkeys(notes))
        cursor = ""
        seen_cursors = set()
        for page_no in range(1, max_pages + 1):
            if SNAP_HOST in req.stopped or req.count >= req.budget or len(rows) >= limit:
                return called, list(dict.fromkeys(notes))
            path = "/v1/ads_library/ads/search" + ("?" + urlencode({"cursor": cursor}) if cursor else "")
            payload = {
                "paying_advertiser_name": term,
                "countries": [cc.lower()],
                "start_date": start_iso,
                "end_date": end_iso,
            }
            called = True

            def _fetch(p=path, body=payload):
                proxy = req.proxy(SNAP_HOST, a.proxy)
                data = fetcher(SNAP_HOST, p, method="POST", body=body, proxy=proxy)
                if data.get("request_status") not in ("SUCCESS", None) or not isinstance(data.get("ad_previews"), list):
                    raise ValueError("unexpected_schema")
                return data

            step_before = len(req.log)
            resp = market.attempt(req, "snapchat", SNAP_HOST, "official_api", _fetch)
            if resp is None:
                if len(req.log) > step_before:
                    err_code = req.log[-1].get("reason", "")
                    if err_code in FATAL_API_CODES:
                        notes.append(err_code)
                break
            previews = resp.get("ad_previews") or []
            added_page = 0
            for entry in previews:
                if len(rows) >= limit:
                    break
                if not isinstance(entry, dict):
                    continue
                if entry.get("sub_request_status") not in ("SUCCESS", None):
                    continue
                ad = entry.get("ad_preview") if isinstance(entry.get("ad_preview"), dict) else entry
                aid = str(ad.get("id", "")).strip()
                if not SNAP_ID_RE.fullmatch(aid):
                    continue
                imp_map = ad.get("impressions_map")
                if not isinstance(imp_map, dict):
                    imp_map = ad.get("impressionsByCountry")
                country_imp = None
                if isinstance(imp_map, dict) and imp_map:
                    keys_lower = {str(k).lower(): v for k, v in imp_map.items()}
                    val = keys_lower.get(snap_cc)
                    if cc == "GR" and (not isinstance(val, (int, float)) or isinstance(val, bool) or val <= 0):
                        val = keys_lower.get("gr")
                    if not isinstance(val, (int, float)) or isinstance(val, bool) or val <= 0:
                        _record_skip(skips, "snapchat", "https://" + SNAP_HOST + "/v1/ads_library/ads/" + aid,
                                     "country_mismatch")
                        continue
                    country_imp = int(val)
                advertiser = str(
                    ad.get("paying_advertiser_name") or ad.get("profile_name") or ad.get("payingAdvertiser") or ""
                ).strip()
                if not market.plain(advertiser):
                    continue
                headline = str(ad.get("headline") or ad.get("name") or ad.get("adName") or "").strip()
                if not market.plain(headline):
                    continue
                if expansion.reason(dict(publisher=advertiser, body=headline), cfg):
                    _record_skip(skips, "snapchat", "https://" + SNAP_HOST + "/v1/ads_library/ads/" + aid,
                                 "filtered")
                    continue
                if market.conflict(advertiser, headline, cc):
                    _record_skip(skips, "snapchat", "https://" + SNAP_HOST + "/v1/ads_library/ads/" + aid,
                                 "market_conflict")
                    continue
                source_url = "https://" + SNAP_HOST + "/v1/ads_library/ads/" + aid
                row = market.row(
                    "snapchat", "snapchat_official_api", aid, source_url,
                    advertiser, headline, cc, "official_api", cfg["terms"],
                )
                if not row:
                    continue
                status_str = str(ad.get("status") or "").upper()
                start_d = _parse_iso_date(ad.get("start_date") or ad.get("startDate"))
                end_d = _parse_iso_date(ad.get("end_date") or ad.get("endDate"))
                row.update(
                    id=aid,
                    source_type="api",
                    reference_only=False,
                    source_checked=True,
                    detail_checked=True,
                    is_active=True if status_str == "ACTIVE" else (False if status_str == "PAUSED" else None),
                )
                if start_d:
                    row["start_date"] = start_d
                if end_d:
                    row["end_date"] = end_d
                imp_total = ad.get("impressions_total")
                if not isinstance(imp_total, int) or isinstance(imp_total, bool):
                    imp_total = ad.get("impressionsTotal")
                if isinstance(imp_total, int) and not isinstance(imp_total, bool) and imp_total >= 0:
                    row["impressions_total"] = imp_total
                if country_imp is not None:
                    row["country_impressions"] = country_imp
                ctype = ad.get("creative_type") or ad.get("ad_type")
                if isinstance(ctype, str) and ctype.strip():
                    row["creative_type"] = ctype.strip()[:40]
                ad_name = ad.get("name")
                if isinstance(ad_name, str) and ad_name.strip() and ad_name.strip() != headline:
                    row["ad_name"] = ad_name.strip()[:120]
                cta = ad.get("call_to_action") or ad.get("callToAction")
                if isinstance(cta, str) and cta.strip():
                    row["cta"] = cta.strip()[:60]
                key_tok = expansion.key(row)
                id_tok = expansion.identity(row)
                raw_tok = "snapchat/ad/" + aid
                if raw_tok in used or key_tok in seen or id_tok in seen:
                    continue
                used.add(raw_tok)
                seen.update((key_tok, id_tok))
                rows.append(row)
                added_page += 1
            log.append(dict(platform="snapchat", term=term, layer="official_api",
                            page=page_no, initial=len(previews), added=added_page))
            if not previews:
                break
            paging = resp.get("paging") or {}
            next_link = paging.get("next_link") if isinstance(paging, dict) else ""
            nxt = ""
            if isinstance(next_link, str) and next_link:
                nxt = (parse_qs(urlsplit(next_link).query).get("cursor") or [""])[0]
            if not nxt or nxt in seen_cursors:
                break
            seen_cursors.add(nxt)
            cursor = nxt
    return called, list(dict.fromkeys(notes))


def _tiktok_token(req, a, _get=None):
    fetcher = _get or _request_json
    direct = os.environ.get("TIKTOK_COMMERCIAL_TOKEN", "").strip()
    if direct:
        return direct, (direct,)
    ck = os.environ.get("TIKTOK_CLIENT_KEY", "").strip()
    cs = os.environ.get("TIKTOK_CLIENT_SECRET", "").strip()
    if not (ck and cs):
        return "", ()
    form = urlencode({"client_key": ck, "client_secret": cs, "grant_type": "client_credentials"})

    def _exchange():
        proxy = req.proxy(TIKTOK_API_HOST, a.proxy)
        return fetcher(
            TIKTOK_API_HOST, "/v2/oauth/token/", method="POST",
            body=form, headers={"Content-Type": "application/x-www-form-urlencoded"},
            proxy=proxy, secrets=(ck, cs),
        )

    resp = market.attempt(req, "tiktok", TIKTOK_API_HOST, "official_api_auth", _exchange)
    if not resp:
        return "", (ck, cs)
    tok = resp.get("access_token")
    if not isinstance(tok, str) or not tok.strip():
        return "", (ck, cs)
    tok = tok.strip()
    return tok, (ck, cs, tok)


def collect_tiktok_commercial(req, a, cfg, rows, skips, log, seen, used, *, _get=None):
    """Query TikTok Commercial Content Library API (EEA/GB, gated free researcher credentials)."""
    fetcher = _get or _request_json
    cc = a.country
    if cc not in TIKTOK_COMMERCIAL_COUNTRIES:
        return False, ["tiktok_official_commercial_unsupported_country"]
    has_creds = _env_present("TIKTOK_COMMERCIAL_TOKEN") or (
        _env_present("TIKTOK_CLIENT_KEY") and _env_present("TIKTOK_CLIENT_SECRET")
    )
    if not has_creds:
        return False, ["tiktok_official_token_missing"]
    token, secrets = _tiktok_token(req, a, _get=_get)
    if not token:
        return True, ["tiktok_official_auth_failed"]
    limit = a.goal or a.limit
    terms = expansion.distinct(list(cfg["core"][:6]) + list(cfg["brands"][:4]))
    fields = ",".join((
        "ad.id", "ad.first_shown_date", "ad.last_shown_date", "ad.status",
        "ad.reach", "advertiser.business_id", "advertiser.business_name", "ad.videos",
    ))
    end_dt = date.today()
    start_dt = end_dt - timedelta(days=365)
    called = True
    notes = []
    for term in terms:
        if (TIKTOK_API_HOST in req.stopped or req.count >= req.budget
                or len(rows) >= limit or sum(r["platform"] == "tiktok" for r in rows) >= limit):
            return called, list(dict.fromkeys(notes))
        cursor = 0
        search_id = ""
        seen_cursors = set()
        for page_no in range(1, 5):
            if TIKTOK_API_HOST in req.stopped or req.count >= req.budget or len(rows) >= limit:
                return called, list(dict.fromkeys(notes))
            body = {
                "search_term": term,
                "filters": {
                    "country_code": cc,
                    "ad_published_date_range": {
                        "min": start_dt.strftime("%Y%m%d"),
                        "max": end_dt.strftime("%Y%m%d"),
                    },
                },
                "max_count": 20,
            }
            if cursor:
                body["cursor"] = cursor
            if search_id:
                body["search_id"] = search_id
            path = "/v2/research/adlib/ad/query/?" + urlencode({"fields": fields})
            headers = {"Authorization": "Bearer " + token}

            def _fetch(p=path, payload=body, h=headers):
                proxy = req.proxy(TIKTOK_API_HOST, a.proxy)
                data = fetcher(TIKTOK_API_HOST, p, method="POST", body=payload, headers=h,
                            proxy=proxy, secrets=secrets)
                err = data.get("error")
                if isinstance(err, dict) and err.get("code") not in (None, "ok"):
                    raise ValueError(_classify_error(TIKTOK_API_HOST, 400, data))
                inner = data.get("data")
                if not isinstance(inner, dict) or not isinstance(inner.get("ads"), list):
                    raise ValueError("unexpected_schema")
                return inner

            step_before = len(req.log)
            inner = market.attempt(req, "tiktok", TIKTOK_API_HOST, "official_api", _fetch)
            if inner is None:
                if len(req.log) > step_before:
                    err_code = req.log[-1].get("reason", "")
                    if err_code in FATAL_API_CODES:
                        notes.append(err_code)
                break
            ads = inner.get("ads") or []
            added_page = 0
            for item in ads:
                if len(rows) >= limit:
                    break
                if not isinstance(item, dict):
                    continue
                ad_obj = item.get("ad") if isinstance(item.get("ad"), dict) else {}
                adv_obj = item.get("advertiser") if isinstance(item.get("advertiser"), dict) else {}
                aid = str(ad_obj.get("id", "")).strip()
                if not NUM_ID_RE.fullmatch(aid):
                    continue
                business_name = str(adv_obj.get("business_name") or "").strip()
                if not market.plain(business_name):
                    continue
                # Never fabricate ad caption when TikTok Commercial Content API omits body text.
                caption = str(ad_obj.get("caption") or ad_obj.get("title") or "").strip()
                match_text = caption if market.plain(caption) else business_name
                if expansion.reason(dict(publisher=business_name, body=match_text), cfg):
                    _record_skip(skips, "tiktok", "https://library.tiktok.com/ads/detail/?ad_id=" + aid,
                                 "filtered")
                    continue
                if market.conflict(business_name, match_text, cc):
                    _record_skip(skips, "tiktok", "https://library.tiktok.com/ads/detail/?ad_id=" + aid,
                                 "market_conflict")
                    continue
                source_url = "https://library.tiktok.com/ads/detail/?ad_id=" + aid
                row = market.row(
                    "tiktok", "tiktok_commercial_api", aid, source_url,
                    business_name, match_text, cc, "official_api", cfg["terms"],
                )
                if not row:
                    continue
                st_raw = str(ad_obj.get("status") or "").lower()
                first_d = _parse_iso_date(ad_obj.get("first_shown_date"))
                last_d = _parse_iso_date(ad_obj.get("last_shown_date"))
                row.update(
                    id=aid,
                    source_type="api",
                    reference_only=False,
                    source_checked=True,
                    detail_checked=True,
                    caption_missing=(not market.plain(caption)),
                    is_active=True if st_raw in ("active", "in_delivery") else (False if st_raw in ("inactive", "removed") else None),
                )
                if first_d:
                    row["start_date"] = first_d
                if last_d:
                    row["end_date"] = last_d
                if isinstance(adv_obj.get("business_id"), (str, int)):
                    row["page_id"] = str(adv_obj["business_id"])
                reach_obj = ad_obj.get("reach")
                if isinstance(reach_obj, dict):
                    by_cc = reach_obj.get("unique_users_seen_by_country")
                    if isinstance(by_cc, dict):
                        val = by_cc.get(cc) or by_cc.get(cc.lower())
                        if isinstance(val, (int, str)):
                            row["country_reach"] = str(val)[:40]
                _assert_redacted(row, secrets)
                key_tok = expansion.key(row)
                id_tok = expansion.identity(row)
                raw_tok = "tiktok/ad/" + aid
                if raw_tok in used or key_tok in seen or id_tok in seen:
                    continue
                used.add(raw_tok)
                seen.update((key_tok, id_tok))
                rows.append(row)
                added_page += 1
            log.append(dict(platform="tiktok", term=term, layer="official_api",
                            page=page_no, initial=len(ads), added=added_page))
            if not ads or not inner.get("has_more"):
                break
            nxt_cursor = inner.get("cursor")
            if not isinstance(nxt_cursor, int) or nxt_cursor in seen_cursors:
                break
            seen_cursors.add(nxt_cursor)
            cursor = nxt_cursor
            if isinstance(inner.get("search_id"), str) and inner["search_id"]:
                search_id = inner["search_id"]
    return called, list(dict.fromkeys(notes))


def probe_official_apis(country="DE", platforms=("meta", "tiktok", "snapchat"), proxy=False, _get=None):
    """Read-only connectivity self-check for Channel 1 official APIs (max 1 minimal request per platform)."""
    cc = str(country or "DE").upper()
    fetcher = _get or _request_json
    results = {}
    secrets = []
    meta_tok = os.environ.get("META_AD_LIBRARY_TOKEN", "").strip()
    tt_tok = os.environ.get("TIKTOK_COMMERCIAL_TOKEN", "").strip()
    tt_ck = os.environ.get("TIKTOK_CLIENT_KEY", "").strip()
    tt_cs = os.environ.get("TIKTOK_CLIENT_SECRET", "").strip()
    secrets.extend([x for x in (meta_tok, tt_tok, tt_ck, tt_cs) if x])

    for p in platforms:
        if p == "meta":
            if cc not in META_COMMERCIAL_COUNTRIES:
                results[p] = dict(status="unsupported_country", code="meta_official_commercial_unsupported_country",
                                  hint=ERROR_HINTS["meta_official_commercial_unsupported_country"])
            elif not meta_tok:
                results[p] = dict(status="skipped", code="meta_official_token_missing",
                                  hint=ERROR_HINTS["meta_official_token_missing"])
            else:
                t0 = time.monotonic()
                try:
                    ver = _meta_version()
                    params = dict(ad_reached_countries=json.dumps([cc]), ad_type="ALL",
                                  ad_active_status="ACTIVE", search_type="KEYWORD_UNORDERED",
                                  search_terms="shop", limit="1", fields="id,page_name")
                    path = "/" + ver + "/ads_archive?" + urlencode(params)
                    route = egress.select(META_HOST, proxy)
                    data = fetcher(META_HOST, path, method="GET",
                                   headers={"Authorization": "Bearer " + meta_tok},
                                   proxy=route if route.kind == "https_proxy" else None,
                                   secrets=(meta_tok,))
                    n.check_error(data)
                    cnt = len(data.get("data") or [])
                    results[p] = dict(status="ok", code="ok", returned=cnt,
                                      latency_ms=int((time.monotonic() - t0) * 1000),
                                      hint="Meta 官方 API 连通正常")
                except ValueError as exc:
                    code = _safe_error(str(exc), secrets)
                    results[p] = dict(status="error", code=code,
                                      latency_ms=int((time.monotonic() - t0) * 1000),
                                      hint=ERROR_HINTS.get(code, "Meta 官方 API 探测失败"))
        elif p == "tiktok":
            if cc not in TIKTOK_COMMERCIAL_COUNTRIES:
                results[p] = dict(status="unsupported_country", code="tiktok_official_commercial_unsupported_country",
                                  hint=ERROR_HINTS["tiktok_official_commercial_unsupported_country"])
            elif not (tt_tok or (tt_ck and tt_cs)):
                results[p] = dict(status="skipped", code="tiktok_official_token_missing",
                                  hint=ERROR_HINTS["tiktok_official_token_missing"])
            else:
                t0 = time.monotonic()
                try:
                    route = egress.select(TIKTOK_API_HOST, proxy)
                    pr = route if route.kind == "https_proxy" else None
                    active_tok = tt_tok
                    if not active_tok:
                        form = urlencode({"client_key": tt_ck, "client_secret": tt_cs, "grant_type": "client_credentials"})
                        tok_resp = fetcher(TIKTOK_API_HOST, "/v2/oauth/token/", method="POST",
                                           body=form, headers={"Content-Type": "application/x-www-form-urlencoded"},
                                           proxy=pr, secrets=(tt_ck, tt_cs))
                        active_tok = str(tok_resp.get("access_token") or "").strip()
                        if not active_tok:
                            raise ValueError("tiktok_official_auth_failed")
                        secrets.append(active_tok)
                    end_d = date.today()
                    start_d = end_d - timedelta(days=30)
                    payload = dict(search_term="shop", filters=dict(country_code=cc, ad_published_date_range=dict(
                        min=start_d.strftime("%Y%m%d"), max=end_d.strftime("%Y%m%d"))), max_count=1)
                    data = fetcher(TIKTOK_API_HOST, "/v2/research/adlib/ad/query/?fields=ad.id",
                                   method="POST", body=payload,
                                   headers={"Authorization": "Bearer " + active_tok},
                                   proxy=pr, secrets=tuple(secrets))
                    err = data.get("error")
                    if isinstance(err, dict) and err.get("code") not in (None, "ok"):
                        raise ValueError(_classify_error(TIKTOK_API_HOST, 400, data))
                    cnt = len((data.get("data") or {}).get("ads") or [])
                    results[p] = dict(status="ok", code="ok", returned=cnt,
                                      latency_ms=int((time.monotonic() - t0) * 1000),
                                      hint="TikTok 官方 API 连通正常")
                except ValueError as exc:
                    code = _safe_error(str(exc), secrets)
                    results[p] = dict(status="error", code=code,
                                      latency_ms=int((time.monotonic() - t0) * 1000),
                                      hint=ERROR_HINTS.get(code, "TikTok 官方 API 探测失败"))
        elif p == "snapchat":
            if cc not in SNAP_COMMERCIAL_COUNTRIES:
                results[p] = dict(status="unsupported_country", code="snapchat_official_commercial_unsupported_country",
                                  hint=ERROR_HINTS["snapchat_official_commercial_unsupported_country"])
            else:
                t0 = time.monotonic()
                try:
                    end_dt = datetime.now(timezone.utc).replace(microsecond=0)
                    start_dt = end_dt - timedelta(days=365)
                    payload = dict(
                        paying_advertiser_name="Zalando",
                        countries=[cc.lower()],
                        start_date=start_dt.isoformat().replace("+00:00", "Z"),
                        end_date=end_dt.isoformat().replace("+00:00", "Z"),
                    )
                    route = egress.select(SNAP_HOST, proxy)
                    data = fetcher(SNAP_HOST, "/v1/ads_library/ads/search", method="POST",
                                   body=payload, proxy=route if route.kind == "https_proxy" else None)
                    cnt = len(data.get("ad_previews") or [])
                    results[p] = dict(status="ok", code="ok", returned=cnt,
                                      latency_ms=int((time.monotonic() - t0) * 1000),
                                      hint="Snapchat 免密钥官方 API 连通正常")
                except ValueError as exc:
                    code = _safe_error(str(exc), secrets)
                    results[p] = dict(status="error", code=code,
                                      latency_ms=int((time.monotonic() - t0) * 1000),
                                      hint=ERROR_HINTS.get(code, "Snapchat 官方 API 探测失败"))
    out = dict(country=cc, platforms=results)
    _assert_redacted(out, tuple(secrets))
    return out


def collect(req, a, platforms, cfg, progress, rows, skips, log):
    """Run eligible official public API adapters first. Returns (api_called, status_codes)."""
    seen = set(progress.get("fingerprints", ()))
    used = set(progress.get("visited", ()))
    called = False
    codes = []
    if "facebook" in platforms:
        c, notes = collect_meta(req, a, cfg, rows, skips, log, seen, used)
        called = called or c
        codes.extend(notes)
    if "tiktok" in platforms:
        c, notes = collect_tiktok_commercial(req, a, cfg, rows, skips, log, seen, used)
        called = called or c
        codes.extend(notes)
    if "snapchat" in platforms:
        c, notes = collect_snapchat(req, a, cfg, rows, skips, log, seen, used)
        called = called or c
        codes.extend(notes)
    progress["fingerprints"] = sorted(seen)
    progress["visited"] = sorted(used)
    return called, codes


def load_open_dataset(path, cc, platforms, cfg):
    """Load a local JSON/JSONL open dataset after strict license allowlist verification."""
    p = Path(path)
    if not p.is_file():
        raise ValueError("Open dataset file not found")
    if p.stat().st_size > MAX_OPEN_DATASET_BYTES:
        raise ValueError("Open dataset too large (limit 20 MB)")
    raw = p.read_text(encoding="utf-8-sig")
    top_license = ""
    records = []
    if p.suffix.lower() == ".jsonl":
        for idx, line in enumerate(raw.splitlines(), 1):
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            if not isinstance(obj, dict):
                raise ValueError("Invalid JSONL line " + str(idx))
            if idx == 1 and "_meta" in obj and isinstance(obj["_meta"], dict):
                top_license = str(obj["_meta"].get("license", "")).strip()
                continue
            records.append(obj)
    else:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            top_license = str(parsed.get("license", "")).strip()
            data = parsed.get("records") if "records" in parsed else parsed.get("data")
            if not isinstance(data, list):
                raise ValueError("Open dataset JSON object must contain records/data array")
            records = data
        elif isinstance(parsed, list):
            records = parsed
        else:
            raise ValueError("Unsupported open dataset JSON format")
    if top_license and top_license not in ALLOWED_OPEN_LICENSES:
        raise ValueError("Disallowed open dataset license: " + top_license)
    if not records:
        if not top_license:
            raise ValueError("Open dataset requires explicit license in allowlist")
        return []
    leads = []
    for item in records[:5000]:
        if not isinstance(item, dict):
            continue
        lic = str(item.get("license") or top_license).strip()
        if lic not in ALLOWED_OPEN_LICENSES:
            raise ValueError("Missing or disallowed license on open dataset record")
        item_cc = str(item.get("country") or "").strip().upper()
        if item_cc != cc:
            continue
        plat = str(item.get("platform") or "").strip().lower()
        if plat == "meta":
            plat = "facebook"
        if plat not in platforms:
            continue
        publisher = str(item.get("publisher") or item.get("page_name") or "").strip()
        body = str(item.get("body") or item.get("text") or "").strip()
        if not market.plain(publisher) or not market.plain(body):
            continue
        if expansion.reason(dict(publisher=publisher, body=body), cfg):
            continue
        term = d.hit(body, cfg["terms"]) or d.hit(publisher, cfg["terms"])
        if not term:
            continue
        source_url = n.clean_url(str(item.get("source_url") or ""))
        lead = dict(
            platform=plat,
            provider="licensed_open_dataset",
            source_type="historical_open_data",
            reference_only=True,
            detail_checked=False,
            country_basis="open_dataset",
            license=lic,
            country=cc,
            publisher=publisher,
            body=market.excerpt(body, term, "body" if d.hit(body, [term]) else "publisher") or n.excerpt(body),
            matched_term=term,
            source_url=source_url,
            archive_id=str(item.get("id") or item.get("archive_id") or "").strip(),
            observed_at=_parse_iso_date(item.get("observed_at")) or date.today().isoformat(),
        )
        leads.append(lead)
    return leads


def coverage_guidance(cc, platforms):
    """Structured regional API availability and compliant next-step guidance."""
    meta_ok = cc in META_COMMERCIAL_COUNTRIES
    tt_ok = cc in TIKTOK_COMMERCIAL_COUNTRIES
    snap_ok = cc in SNAP_COMMERCIAL_COUNTRIES
    meta_tok = _env_present("META_AD_LIBRARY_TOKEN")
    tt_tok = _env_present("TIKTOK_COMMERCIAL_TOKEN") or (
        _env_present("TIKTOK_CLIENT_KEY") and _env_present("TIKTOK_CLIENT_SECRET")
    )
    notes = []
    if "facebook" in platforms:
        if meta_ok and not meta_tok:
            notes.append(
                f"{cc} 属于 Meta 官方商业广告库 API 覆盖区（EU/GB 近 1 年全量商业广告）。"
                "设置免费环境变量 META_AD_LIBRARY_TOKEN（用户自备开发者账号并完成身份核验）即可走官方 API 放量，包内零密钥。"
            )
        elif meta_ok and meta_tok:
            notes.append(f"{cc} 已检测到 META_AD_LIBRARY_TOKEN，优先走 Meta 官方 Ad Library API。")
        else:
            notes.append(
                f"{cc} 不在 Meta 官方商业广告库 API 覆盖范围内（US/BR 等仅开放政治/社会议题广告 API）。"
                "合规免费方案请使用 `find` 导入官方网页宿主可见卡片；如需自动批量补齐可由用户确认后开启可选 Scavio（默认关闭，1 积分/次，用前必报）。"
            )
    if "tiktok" in platforms:
        if tt_ok and not tt_tok:
            notes.append(
                f"{cc} 可尝试 TikTok Commercial Content API（需用户自备官方审批凭据 TIKTOK_COMMERCIAL_TOKEN 或 TIKTOK_CLIENT_KEY/SECRET；"
                "注意部分接口对 GB 可能存在地区限制，以实测响应为准）。"
            )
        elif tt_ok and tt_tok:
            notes.append(f"{cc} 已检测到 TikTok 官方研究 API 凭据，优先走官方 Commercial Content API。")
        else:
            notes.append(
                f"{cc} 不在 TikTok Commercial Content API 商业库覆盖范围内（仅覆盖 EEA 等地区）。"
                "可通过 Top Ads 官方详情页单条核验或 `find` 宿主可见导入补齐。"
            )
    if "snapchat" in platforms:
        if snap_ok:
            notes.append(
                f"{cc} 属于 Snapchat 官方 Ads Library REST API 覆盖区（EU-27 + TR，免 OAuth 密钥）。"
                "按 paying_advertiser_name 查询，单列 snapchat 平台不混入 Facebook/TikTok。"
            )
        else:
            notes.append(
                f"{cc} 不在 Snapchat 官方 Ads Library REST API 公开覆盖范围内（仅 EU-27 + TR；GB/US 返回 HTTP 400）。"
            )
    return dict(
        country=cc,
        meta_commercial_api_supported=meta_ok,
        tiktok_commercial_api_supported=tt_ok,
        snapchat_commercial_api_supported=snap_ok,
        snapchat_public_api_available=True,
        credentials_detected=dict(meta=meta_tok, tiktok=tt_tok),
        notes=notes,
    )
