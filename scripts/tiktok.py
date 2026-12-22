#!/usr/bin/env python3
"""Opt-in Scavio TikTok queries. Each accepted page is checkpointed by the CLI."""
import argparse
from datetime import date
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener

from normalize_ads import check_error, clean_url, country_codes, sanitize
from scavio import SourceFailure, count, save
from sources import market, NoRedirect

BASE = "https://api.scavio.dev/api/v1/tiktok/ads/"
ID = re.compile(r"[0-9]{3,25}")


def post(mode, body, key):
    if mode not in ("search", "top", "detail"):
        raise SourceFailure("unsupported_endpoint")
    req = Request(BASE + mode, data=json.dumps(body).encode(), method="POST",
                  headers={"Authorization":"Bearer "+key, "Content-Type":"application/json",
                           "Accept":"application/json"})
    try:
        with build_opener(NoRedirect()).open(req, timeout=45) as response:
            payload = response.read(12_000_001)
        if len(payload) > 12_000_000:
            raise SourceFailure("response_too_large")
        return json.loads(payload)
    except SourceFailure:
        raise
    except HTTPError as exc:
        raise SourceFailure("HTTP_"+str(exc.code)) from None
    except (URLError, OSError, ValueError, TimeoutError):
        raise SourceFailure("transport_or_response_error") from None


def parameters(mode, keyword, industry, cc, pages, period, order_by, objective, ad_format, limit):
    if mode not in ("search","top","detail") or type(pages) is not int or not 1 <= pages <= 30:
        raise SourceFailure("invalid_mode_or_page_limit")
    keyword = (keyword or "").strip()
    industry = (industry or "").strip()
    extra = {"period":period,"order_by":order_by,"objective":objective,"ad_format":ad_format}
    if mode != "search" and any(v is not None for v in extra.values()):
        raise SourceFailure("search_filters_only")
    if mode == "detail":
        if not ID.fullmatch(keyword) or industry or cc not in ("??",None,"") or pages != 1 or limit is not None:
            raise SourceFailure("detail_requires_ad_id_only")
        return {"ad_id":keyword}
    if not cc or not re.fullmatch("[A-Za-z]{2}",cc):
        raise SourceFailure("country_required")
    if industry and not re.fullmatch("[A-Za-z0-9_-]{1,100}", industry):
        raise SourceFailure("use_industry_key")
    if limit is not None and (type(limit) is not int or not 1 <= limit <= 50):
        raise SourceFailure("limit_1_to_50")
    body = {"country":market(cc),"limit":limit or 20}
    if industry:
        body["industry"] = industry
    if mode == "top":
        if keyword:
            raise SourceFailure("top_has_no_keyword_filter")
        return body
    if not keyword and not industry:
        raise SourceFailure("keyword_or_industry_required")
    if keyword:
        body["keyword"] = keyword
    if period is not None and period not in (7,30,180):
        raise SourceFailure("invalid_period")
    body["period"] = 180 if period is None else period
    for k in ("order_by","objective","ad_format"):
        if extra[k] is not None:
            if not str(extra[k]).strip():
                raise SourceFailure("empty_filter")
            body[k] = str(extra[k]).strip()
    return body


def map_row(item, cc, keyword, mode="search", page=1):
    if not isinstance(item,dict) or not ID.fullmatch(str(item.get("ad_id",""))):
        raise SourceFailure("invalid_ad_id")
    check_error(item)
    video = item.get("video") if isinstance(item.get("video"),dict) else {}
    countries = country_codes(item.get("countries"))
    query_cc = cc if mode != "detail" else ""
    if query_cc and countries and query_cc not in countries:
        raise SourceFailure("country_mismatch")
    if query_cc:
        country = query_cc
    else:
        country = countries[0] if len(countries)==1 else "??"
    # Signed links belong only in optional private continuation state. Reports use clean_url.
    url = video.get("url")
    fields = ("objective","objective_key","industry_key","ctr","likes","comments",
              "shares","highlight_text","transcript","transcript_source","subtitles")
    record = sanitize({k:item.get(k) for k in fields})
    record["reported_countries"] = sanitize(item.get("countries") or [])
    record.update(id=str(item["ad_id"]), publisher=item.get("brand") or "", platform="tiktok",
                  country=country, countries=countries, query_country=query_cc,
                  keyword=keyword or "", mode=mode, title=item.get("title") or "", body="",
                  is_active=None, start_date=None, end_date=None, media_type="video",
                  link_url=clean_url(item.get("landing_page")), video_id=video.get("id"),
                  duration=video.get("duration"), videos=[clean_url(url)] if isinstance(url,str) and clean_url(url) else [],
                  images=[clean_url(video.get("cover"))] if clean_url(video.get("cover")) else [],
                  provider="scavio", source_type="tiktok_ads", source_page=page)
    return record


def unpack(resp, mode, body, token):
    if not isinstance(resp,dict) or token in json.dumps(resp,ensure_ascii=False):
        raise SourceFailure("untrusted_response")
    check_error(resp)
    data = resp.get("data")
    if not isinstance(data,dict):
        raise SourceFailure("missing_data")
    check_error(data)
    if mode=="detail":
        if str(data.get("ad_id")) != body["ad_id"]:
            raise SourceFailure("ad_id_mismatch")
        return [map_row(data,None,None,mode)],False,None
    items, pagination = data.get("ads"),data.get("pagination")
    if not isinstance(items,list):
        raise SourceFailure("missing_ads")
    if not isinstance(pagination,dict) or type(pagination.get("has_more")) is not bool:
        raise SourceFailure("pagination_unknown")
    if count(pagination.get("page")) != body["page"]:
        raise SourceFailure("unexpected_page_number")
    more = pagination["has_more"]
    if more and not items:
        raise SourceFailure("empty_intermediate_page")
    return ([map_row(item,body["country"],body.get("keyword"),mode,body["page"]) for item in items],
            more,count(pagination.get("total_count")))


def collect(mode, keyword, industry, cc, pages, token, *, get=post, period=None, order_by=None,
            objective=None, ad_format=None, limit=None, checkpoint=None, delay=0.25, session=None):
    fixed = parameters(mode,keyword,industry,cc,pages,period,order_by,objective,ad_format,limit)
    if not token or not token.strip():
        raise SourceFailure("missing_api_key")
    if token in json.dumps(fixed,ensure_ascii=False):
        raise SourceFailure("redaction_failed")
    result = dict(provider="scavio",platform="tiktok",observed_at=date.today().isoformat(),
                  country=fixed.get("country","??"),keyword=fixed.get("keyword",""),
                  filters=dict(fixed,mode=mode), mode=mode, pages=[], page_limit=pages,
                  cost=0,remaining=None,total=None,truncated=False,status="ok",data=[])
    import paging
    session=session or paging.Session()
    start=session.begin(result,pages,token)
    seen={r["id"] for r in result["data"]}
    for page in range(start,pages+1):
        session.store(result,"pending")
        body = fixed.copy() if mode=="detail" else dict(fixed,page=page)
        if page>1:
            time.sleep(delay)
        try:
            resp = get(mode,body,token)
            rows,more,total = unpack(resp,mode,body,token)
            used,remaining = count(resp.get("credits_used")),count(resp.get("credits_remaining"))
            result["cost"] = (result["cost"]+used if used is not None and result["cost"] is not None else None)
            result["remaining"] = remaining
            if page==1:
                result["total"] = total
            fresh = []
            for row in rows:
                if row["id"] not in seen:
                    fresh.append(row)
                    seen.add(row["id"])
            result["pages"].append(dict(page=page, count=len(rows), accepted=len(fresh),
                                        has_more=more, credits_used=used, credits_remaining=remaining))
            if rows and not fresh:
                raise SourceFailure("repeated_page")
            result["data"].extend(fresh)
            session.capture(resp.get("data"))
            stop=session.measure(result)
        except (ValueError,OSError,TypeError) as exc:
            reason = str(exc) if isinstance(exc,SourceFailure) else "provider_or_schema_error"
            if not result["data"]:
                raise SourceFailure(reason) from None
            result.update(status="partial",failed_page=page,stop_reason=reason,
                          truncated=True,cost_confirmed_only=True,remaining=None)
            break
        result["truncated"] = more
        if not more and remaining!=0 and remaining is not None and used==1:
            result["stop_reason"] = "end"
            break
        if remaining==0 or remaining is None or used!=1 or page==pages or stop:
            result["stop_reason"] = ("credits_exhausted" if remaining==0 else
                                     "verify_billing" if remaining is None or used!=1 else stop or "page_limit")
            break
        if checkpoint:
            checkpoint(dict(result,status="partial",stop_reason="interrupted",cost_confirmed_only=True))
    session.finish(result)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode",choices=("search","top","detail"),default="search")
    p.add_argument("--keyword")
    p.add_argument("--industry",help="provider industry key, e.g. label_22108000000")
    p.add_argument("--ad-id")
    p.add_argument("--country",type=market)
    p.add_argument("--pages",type=int,default=1)
    p.add_argument("--period",type=int,choices=(7,30,180))
    p.add_argument("--order-by")
    p.add_argument("--objective")
    p.add_argument("--ad-format")
    p.add_argument("--limit",type=int)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--execute",action="store_true")
    import paging
    paging.options(p)
    a = p.parse_args()
    if (a.mode=="detail" and a.keyword is not None) or (a.mode!="detail" and a.ad_id is not None):
        p.error("Use --ad-id only for detail, and --keyword only for search")
    value = a.ad_id if a.mode=="detail" else a.keyword
    args = (a.mode,value,a.industry,a.country,a.pages)
    options = dict(period=a.period,order_by=a.order_by,objective=a.objective,ad_format=a.ad_format,limit=a.limit)
    try:
        parameters(*args,**options)
    except SourceFailure as exc:
        p.error(str(exc))
    if not a.execute:
        print(f"Preview only. Scavio TikTok {a.mode}. At most {a.pages} requests. No API call or file written.")
        return 0
    if a.out.exists() or a.out.is_symlink() or not a.out.parent.is_dir():
        p.error("Use a new file in an existing directory")
    try:
        result = collect(*args,os.getenv("SCAVIO_API_KEY"),checkpoint=lambda d:save(a.out,d),session=paging.configured(a),**options)
        save(a.out,result)
        print("TikTok ads",len(result["data"]),"credits reported",result["cost"],"remaining",
              result["remaining"],"truncated",result["truncated"],"stop",result["stop_reason"])
        return 2 if result["status"]=="partial" or result["stop_reason"] in (
            "credits_exhausted","verify_billing") else 0
    except (ValueError,OSError) as exc:
        print("No complete query. Check any partial checkpoint.",exc,file=sys.stderr)
        return 1


if __name__=="__main__":
    sys.exit(main())
