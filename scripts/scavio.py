#!/usr/bin/env python3
"""Optional Scavio Meta Ad Library adapter, standard library only."""
import argparse
from datetime import date
import json
import os
from pathlib import Path
import re
import sys
import time
import tempfile
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener

from normalize_ads import check_error, sanitize, digest
from sources import market, NoRedirect

BASE = "https://api.scavio.dev/api/v1/meta-ads/"
ID = re.compile(r"[0-9]{3,25}")


class SourceFailure(ValueError):
    pass


def post(mode, body, key):
    if mode not in ("search", "advertiser", "ad"):
        raise SourceFailure("unsupported_endpoint")
    request = Request(BASE + mode, data=json.dumps(body).encode("utf-8"), method="POST",
                      headers={"Authorization": "Bearer " + key, "Content-Type": "application/json",
                               "Accept": "application/json"})
    try:
        with build_opener(NoRedirect()).open(request, timeout=45) as response:
            payload = response.read(12_000_001)
        if len(payload) > 12_000_000:
            raise SourceFailure("response_too_large")
        return json.loads(payload)
    except SourceFailure:
        raise
    except HTTPError as exc:
        raise SourceFailure("HTTP_" + str(exc.code)) from None
    except (URLError, OSError, ValueError, TimeoutError):
        raise SourceFailure("transport_or_response_error") from None


def count(v):
    return v if type(v) is int and v >= 0 else None


def rows_for(data, mode, requested):
    if mode == "ad":
        raw = [data]
    else:
        raw = data.get("ads")
        if not isinstance(raw, list):
            raise SourceFailure("missing_ads")
        if type(data.get("has_next_page")) is not bool:
            raise SourceFailure("pagination_status_unknown")
        if count(data.get("count")) is not None and len(raw) != data["count"]:
            raise SourceFailure("page_count_mismatch")
    for item in raw:
        if not isinstance(item, dict) or not ID.fullmatch(str(item.get("ad_archive_id",""))):
            raise SourceFailure("invalid_ad_id")
        if mode == "ad" and str(item["ad_archive_id"]) != requested:
            raise SourceFailure("ad_id_mismatch")
        if mode == "advertiser" and str(item.get("page_id")) != requested:
            raise SourceFailure("page_id_mismatch")
    return raw


def save(path, data):
    """Commit a whole JSON page set. Never truncate the previous checkpoint."""
    # The private handoff checks the exact bytes of the public export on any OS.
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False,
                                     encoding="utf-8", newline="\n") as tmp:
        temp = Path(tmp.name)
        try:
            json.dump(data,tmp,ensure_ascii=False,indent=2,allow_nan=False)
            tmp.flush()
            os.fsync(tmp.fileno())
        except BaseException:
            tmp.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp,path)
    finally:
        temp.unlink(missing_ok=True)


def prepare_ad(item, result, number, mode):
    check_error(item)
    ad = sanitize(item)
    for name in ("caption","description"):
        if name in ad:
            ad["link_"+name] = ad.pop(name)
    ad.update(platform="meta", country=result["country"], keyword=result["keyword"],
              observed_at=result["observed_at"], source_type="scavio_api", provider="scavio",
              source_url="https://www.facebook.com/ads/library/?id="+str(ad["ad_archive_id"]),
              source_checked=True, source_page=number, mode=mode)
    return ad


def version_key(ad):
    """Deduplicate identical material, independently of page number and capture metadata."""
    transient = {"source_page","observed_at","checked_at","timestamp","cursor","next_cursor",
                 "rank","position","page_number","request_id"}
    return digest({k:v for k,v in ad.items() if k not in transient})


def collect(mode, value, cc, status, limit, token, *, exact=False, get=post, delay=1.0, checkpoint=None, session=None):
    """Return an export with per-page usage. Never follow URLs from a response."""
    value = value.strip()
    if mode not in ("search", "ad", "advertiser") or not value or len(value)>200:
        raise SourceFailure("invalid_query")
    if not token or not token.strip():
        raise SourceFailure("SCAVIO_API_KEY_missing")
    if mode != "search" and not ID.fullmatch(value):
        raise SourceFailure("invalid_identifier")
    if not 1 <= limit <= 30 or status not in ("active","inactive","all"):
        raise SourceFailure("invalid_limit_or_status")
    if mode != "ad":
        cc = market(cc)
    first = {"search":"query","advertiser":"page_id","ad":"ad_archive_id"}[mode]
    fixed = {first:value}
    query = dict(fixed)
    if mode != "ad":
        query.update(country=cc, active_status=status)
    if mode == "search" and exact:
        query.update(search_type="keyword_exact_phrase")
    if token in json.dumps(query,ensure_ascii=False):
        raise SourceFailure("redaction_failed")
    today = date.today().isoformat()
    result = dict(provider="scavio", platform="meta", observed_at=today, country=cc if mode!="ad" else "??",
                  keyword=value if mode=="search" else mode+"="+value, filters=dict(query),
                  status="ok", pages=[], cost=0, remaining=None, total=None,
                  total_is_capped=None, truncated=False, data=[])
    import paging
    session=session or paging.Session()
    start=session.begin(result,limit,token)
    seen_cursors=session.cursors
    if start>1:
        seen_cursors.add(session.next)
        query=dict(fixed,cursor=session.next)
    seen_ids={str(a["ad_archive_id"]) for a in result["data"]}
    seen_versions={version_key(a) for a in result["data"]}
    for number in range(start,limit+1):
        session.store(result,"pending")
        if number > 1:
            time.sleep(delay)
        usage = None
        try:
            resp = get(mode, query, token)
            if not isinstance(resp,dict) or token in json.dumps(resp,ensure_ascii=False):
                raise SourceFailure("untrusted_response")
            check_error(resp)
            used = count(resp.get("credits_used"))
            balance = count(resp.get("credits_remaining"))
            result["remaining"] = balance
            result["cost"] = (result["cost"] + used
                              if used is not None and result["cost"] is not None else None)
            # Record a charged response even if the payload later proves unusable.
            usage = dict(page=number, count=None, credits_used=used, credits_remaining=balance,
                         has_more=None, accepted=0, new_ids=0)
            result["pages"].append(usage)
            data = resp.get("data")
            if not isinstance(data,dict):
                raise SourceFailure("unexpected_data")
            check_error(data)
            rows = rows_for(data,mode,value)
            more = mode != "ad" and data["has_next_page"]
            usage.update(count=len(rows),has_more=more)
            if not rows and more:
                raise SourceFailure("empty_intermediate_page")
            if number == 1:
                result["total"] = count(data.get("total_results"))
                result["total_is_capped"] = data.get("total_is_capped")

            # A page may contain updates to known ads. Retain updates before deciding to stop.
            ids = {str(r["ad_archive_id"]) for r in rows}
            fresh = ids - seen_ids
            versions = {}
            for item in rows:
                ad = prepare_ad(item,result,number,mode)
                key = version_key(ad)
                if key not in seen_versions:
                    versions.setdefault(key,ad)
            seen_versions.update(versions)
            seen_ids.update(ids)
            result["data"].extend(versions.values())
            result["unique_ads"] = len(seen_ids)
            result["truncated"] = more
            usage.update(accepted=len(versions),new_ids=len(fresh),
                         duplicates=len(rows)-len(versions))
            stalled = bool(ids and not fresh)
            if stalled:
                usage["no_new_ids"] = True

            session.capture(rows)
            session.next=data.get("next_cursor") if isinstance(data.get("next_cursor"),str) and data["next_cursor"].strip() else None
            stop=session.measure(result)
            # Reporting a billing anomaly takes priority over an ordinary page cap.
            if balance == 0 or used != 1 or balance is None:
                result["stop_reason"] = "credits_exhausted" if balance==0 else "verify_billing"
                break
            if not more:
                result["stop_reason"] = "end"
                break
            if stalled:
                if not versions:
                    raise SourceFailure("repeated_page")
                result["stop_reason"] = "no_new_ids"
                break
            if stop:
                result["stop_reason"]=stop
                break
            if number >= limit:
                result["stop_reason"] = "page_limit"
                break
            cursor = data.get("next_cursor")
            if not isinstance(cursor,str) or not cursor.strip() or cursor in seen_cursors:
                raise SourceFailure("missing_or_repeated_cursor")
            seen_cursors.add(cursor)
            query = dict(fixed, cursor=cursor)
        except (ValueError, OSError) as exc:
            reason = str(exc) if isinstance(exc, SourceFailure) else "provider_or_schema_error"
            if not result["data"]:
                raise SourceFailure(reason) from None
            if usage is not None:
                usage["issue"] = reason
            else:
                result["remaining"] = None
            result.update(truncated=True, stop_reason=reason, failed_page=number,
                          status="partial", cost_confirmed_only=True)
            break
        if checkpoint:
            if token in json.dumps(result,ensure_ascii=False):
                raise SourceFailure("redaction_failed")
            checkpoint(dict(result,status="partial",stop_reason="interrupted",cost_confirmed_only=True))
    if token in json.dumps(result,ensure_ascii=False):
        raise SourceFailure("redaction_failed")
    session.finish(result)
    return result


def credential(account=None):
    if not account:
        return os.getenv("SCAVIO_API_KEY")
    try:
        import keyring
        value=keyring.get_password("scavio",account)
    except Exception:
        raise SourceFailure("secure_storage_unavailable") from None
    if not value:
        raise SourceFailure("secure_entry_missing")
    return value

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--keyring-account",help="OS keyring account under service scavio, never the key itself")
    p.add_argument("--check-key",action="store_true",help="presence check only, no requests")
    group=p.add_mutually_exclusive_group()
    for name in ("query","page-id","ad-id"):
        group.add_argument("--"+name)
    p.add_argument("--country",type=market)
    p.add_argument("--status",choices=("active","inactive","all"),default="active")
    p.add_argument("--exact",action="store_true")
    p.add_argument("--pages",type=int,default=1, help="maximum paid requests, 1 to 30")
    p.add_argument("--out",type=Path)
    p.add_argument("--execute",action="store_true",help="authorize online requests within the page limit")
    import paging
    paging.options(p)
    a=p.parse_args()
    if a.check_key:
        if a.execute:
            p.error("--check-key cannot authorize a request")
        try:
            found=bool(credential(a.keyring_account))
        except SourceFailure:
            found=False
        print("Available locally. No call." if found else "Missing or inaccessible. No call.")
        return 0 if found else 2
    if a.keyring_account=="" or not a.out or not any((a.query,a.page_id,a.ad_id)):
        p.error("Choose --query, --page-id or --ad-id and --out")
    mode = "search" if a.query is not None else "advertiser" if a.page_id is not None else "ad"
    value = a.query if mode=="search" else a.page_id if mode=="advertiser" else a.ad_id
    if mode != "ad" and not a.country:
        p.error("--country is required for keyword and advertiser searches")
    if mode=="ad" and (a.country or a.pages!=1):
        p.error("Ad detail takes an archive ID only. Do not infer a market.")
    if not 1 <= a.pages <= 30 or not value.strip() or len(value.strip())>200:
        p.error("Invalid page count or query")
    if mode!="search" and (a.exact or not ID.fullmatch(value.strip())):
        p.error("Use a 3-25 digit identifier. --exact is for text only.")
    if not a.execute:
        print(f"Preview only. Scavio {mode}. At most {a.pages} requests. No API call or file written.")
        return 0
    if a.out.exists() or a.out.is_symlink() or not a.out.parent.is_dir():
        p.error("Use a new file in an existing directory")
    try:
        result=collect(mode,value,a.country,a.status,a.pages,credential(a.keyring_account),exact=a.exact,session=paging.configured(a),
                       checkpoint=lambda d:save(a.out,d))
        save(a.out,result)
        print("Scavio",sum(p.get("count") or 0 for p in result["pages"]),"hits,",
              result["unique_ads"],"unique ads,",len(result["data"]),"observations. Credits reported",result["cost"],
              "remaining",result["remaining"],"truncated",result["truncated"],
              "stop",result.get("stop_reason","end"))
        return 2 if result["status"]=="partial" or result.get("stop_reason") in (
            "verify_billing","credits_exhausted") else 0
    except KeyboardInterrupt:
        print("Interrupted. Review the partial file before any new query." if a.out.is_file()
              else "Interrupted before any checkpoint.",file=sys.stderr)
        return 130
    except (ValueError,OSError) as exc:
        print("Query failed. No zero-result claim.",str(exc),file=sys.stderr)
        return 1


if __name__=="__main__":
    sys.exit(main())
