"""Comparable scopes, repeatable relevance checks, and seller segmentation."""
from collections import defaultdict, Counter
import json
import normalize_ads as n


def scope_info(snapshot):
    """Capture query-level intent, even for files that returned zero rows."""
    rows, queries = set(), set()
    keys = ("keyword","keywords","term","query","search_terms","country","market","platform",
            "provider","active_status","ad_type","search_type","media_type","advertiser","page_id",
            "ad_archive_id","language","from","to","date_min","date_max","region","ad_active_status",
            "search_term","q","terms","date_range","publisher_platforms","languages",
            "ad_reached_countries","sort_by","industry","mode","period","order_by","objective","ad_format")
    def canon(value):
        if isinstance(value,list):
            return sorted((canon(v) for v in value),key=n.dump)
        if isinstance(value,dict):
            return {k:canon(v) for k,v in value.items() if k not in (
                "cost","remaining","observed_at","timestamp","cursor","next_cursor","count","total","page")}
        if isinstance(value,str):
            return " ".join(value.split()).casefold()
        return value
    def collect(obj, context=None):
        if isinstance(obj,list):
            for item in obj:
                collect(item,context)
            return
        if isinstance(obj,str):
            obj={"keyword":obj}
        if not isinstance(obj,dict):
            return
        here=dict(context or {})
        for k in keys:
            if obj.get(k) not in (None,"",[],{}):
                here[k]=canon(obj[k])
        if obj.get("filters"):
            here["filters"]=canon(obj["filters"])
        if here:
            queries.add(n.dump(here))
        for k in ("query_log","queries","defaults"):
            if obj.get(k):
                collect(obj[k],here if k!="defaults" else {})
    collect(snapshot.get("queries",[]))
    collect(snapshot.get("query_log",[]))
    for r in snapshot.get("observations",[]):
        rows.add(tuple(canon(r.get(k,"")) for k in ("country","platform","keyword")))
    files = [json.loads(q) for q in sorted(queries)]
    selectors = {"keyword","keywords","term","query","search_terms","search_term","q","terms",
                 "advertiser","page_id","ad_archive_id","industry","mode","ad_id"}
    known = any(row[2] for row in rows) or any(selectors.intersection(f) or
                (isinstance(f.get("filters"),dict) and selectors.intersection(f["filters"])) for f in files)
    # A successful zero-result query has no row to repeat its declared scope.
    # Remove only redundant rows whose geography, network and term are declared.
    declared = set()
    for f in files:
        cc = f.get("country") or f.get("market") or "??"
        platform = f.get("platform") or "unknown"
        filters=f.get("filters") if isinstance(f.get("filters"),dict) else {}
        mode=f.get("mode") or filters.get("mode")
        if mode in ("top","search") and isinstance(cc,str) and isinstance(platform,str):
            # Industry-only searches and Top Ads declare a scope without a keyword.
            if mode=="top" or filters.get("industry") or f.get("industry"):
                declared.add((cc,platform,""))
        for k in ("keyword","term","query","search_terms","search_term","q"):
            if isinstance(f.get(k),str) and isinstance(cc,str) and isinstance(platform,str):
                declared.add((cc,platform,f[k]))
    return {"files":files, "rows":[list(r) for r in sorted(rows - declared)], "known":known}


def audit(ads):
    by_term=defaultdict(dict)
    for a in ads:
        key=(a["country"],a["platform"],a["keyword"])
        prev=by_term[key].get(a["ad_key"])
        if prev is None or a["as_of"]>prev["as_of"] or (a["as_of"]==prev["as_of"] and
                (a["relevant"] is not None,n.is_catalog(prev))>(prev["relevant"] is not None,n.is_catalog(a))):
            by_term[key][a["ad_key"]]=a
    checks=[]
    for (cc,p,q),items in sorted(by_term.items()):
        # Hash order avoids a strong first-page bias. Keep the same sample on re-import.
        candidates=[items[k] for k in sorted(items) if not n.is_catalog(items[k])]
        sample=candidates[:20]
        review=[]
        for r in sample:
            review.append(dict(id=r["id"],origin=r["origin"],row=r["row"],
                               auto=r["auto_relevant"],reviewed=r["relevant"]))
        def rate(k):
            known=[r[k] for r in review if r[k] is not None]
            return dict(noise=known.count(False), assessed=len(known),
                        rate=known.count(False)/len(known) if known else None)
        after=rate("reviewed")
        checks.append(dict(country=cc,platform=p,keyword=q,unique_records=len(items),
                           catalog_skipped=len(items)-len(candidates),sample_size=len(sample),before=rate("auto"),after=after,
                           decision="catalog_only" if not sample else "separate" if after["noise"]>len(sample)/2
                           else "needs_review" if after["assessed"]!=len(sample) else "reviewed",
                           sample=review))
    strata=defaultdict(list)
    for a in n.dedupe(ads):
        if n.eligible(a):
            strata[a["country"],a["platform"],a["seller"] or "unknown"].append(a)
    sellers=[]
    for (cc,p,seller),group in sorted(strata.items()):
        relevant=[a for a in group if a["relevant"] is True]
        angles=defaultdict(set)
        for a in relevant:
            if a["angle"] and a.get("verified_entity",a["entity_id"]):
                angles[a["angle"]].add(a.get("verified_entity",a["entity_id"]))
        sellers.append(dict(country=cc,platform=p,seller=seller,base=len(group),
                            reviewed_relevant=len(relevant),
                            top_segments=Counter(a["segment"] for a in relevant if a["segment"]).most_common(3),
                            entity_counts_by_angle={k:len(v) for k,v in angles.items()}))
    return dict(keywords=checks, sellers=sellers,
                note="Diagnostic only. Isolate noisy terms and verify entities before comparison.")
