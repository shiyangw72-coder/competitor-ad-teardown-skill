"""Bounded, fair multi-page lookup. Never accept search cards as reviewed details."""
from collections import deque, Counter
from html import unescape
import re
from urllib.parse import parse_qsl, urlencode, urlsplit

import discover as d
import expansion as ex
import market
import public_cards
import normalize_ads as n


def budget(goal):
    if type(goal) is not int or not 30 <= goal <= 100:
        raise ValueError("Expected 30..100")
    return min(180, 2 * goal + 18)


def checkpoint(a,req,rows):
    # Keep only a small read-only fallback. No query state is trusted for automatic resume.
    tmp=a.out/".next-partial"
    with tmp.open("x",encoding="utf8") as f:
        import json
        json.dump(dict(status="interrupted_if_present",goal=a.goal,country=a.country,
                       attempts=req.count,candidates=len(rows),reviewed=False,records=rows),f,ensure_ascii=False)
    tmp.replace(a.out/"partial.json")


def cursor(raw, platform, cc, term):
    """Only carry the cursor from a public link. Never follow a supplied URL."""
    links=re.findall(r'<a\b[^>]*\bhref="([^"]{1,2048})"[^>]*>\s*Next page\s*</a>',raw,re.I)
    if len(links)!=1:
        return ""
    path=unescape(links[0])
    if not path.startswith("/ads?") or "#" in path:
        return ""
    pairs=parse_qsl(urlsplit(path).query,keep_blank_values=True)
    vals=dict(pairs)
    token=vals.pop("cursor","")
    if (len(pairs)!=4 or vals!={"platform":platform+"-ads","country":cc,"q":term}
            or not re.fullmatch(r"[A-Za-z0-9_+/-]{4,500}={0,2}",token)):
        return ""
    return token


def page(req,a,p,term,token,layer,page_no,log):
    args=dict(platform=p+"-ads",q=term,country=a.country)
    if token:
        args["cursor"]=token
    step=len(req.log)
    more=[]
    def read():
        raw=market.get(market.REPO,"/ads?"+urlencode(args),req.proxy(market.REPO,a.proxy))
        items=market.repo_search(raw,p,a.country,term)
        more.append(cursor(raw,p,a.country,term))
        return items
    items=market.attempt(req,p,market.REPO,"search",read) or []
    if len(req.log)>step:
        log.append(dict(platform=p,term=term,layer=layer,initial=len(items),check=step,page=page_no))
    return items,more[0] if more else ""


def pool(req,a,p,cfg,progress,log,skips,seen,used):
    """Yield one public page at a time, before contacting individual detail pages."""
    done={d.norm(t) for t in progress["attempted"][p]}
    terms=[t for t in cfg["queue"] if d.norm(t) not in done or t in progress["remaining"][p]]
    progress["remaining"][p]=[]
    todo=[(t,"scene" if t in cfg["scenes"] else "product") for t in ex.distinct(terms)[:8]]
    todo.extend((t,"brand") for t in cfg["brands"][:2] if d.norm(t) not in done)
    pages=0
    for term,layer in todo:
        token=""
        tokens=set()
        for number in range(1,10):
            if market.REPO in req.stopped or req.count>=req.budget or pages>=14:
                return
            items,nxt=page(req,a,p,term,token,layer,number,log)
            if term not in progress["attempted"][p]:
                progress["attempted"][p].append(term)
            pages+=1
            batch=[]
            for item in items:
                key=p+"/"+item["id"]
                external=str(item.get("external_ad_id") or "")
                post=p+"/post/"+external if re.fullmatch("[0-9]{6,25}",external) else ""
                desc=item.get("description")
                full=""
                if market.plain(desc) and not desc.startswith("$"):
                    pre=dict(publisher=item["advertiser_name"],body=desc)
                    if ex.reason(pre,cfg) or market.foreign_store(item.get("domain"),a.country):
                        skips.append(dict(platform=p,cause="prefilter"))
                        continue
                    full=n.digest([p,d.norm(pre["publisher"]),d.norm(desc),"full"])
                if key in used or (post and post in used) or (full and full in seen):
                    continue
                batch.append((item,key,post,full,term,layer))
            if batch and term not in progress["remaining"][p]:
                progress["remaining"][p].append(term)
            yield batch
            if not nxt or nxt in tokens:
                break
            tokens.add(nxt)
            token=nxt


def details(req,a,p,stack,cfg,skips,seen,used):
    while stack and req.count<req.budget and market.REPO not in req.stopped:
        item,key,post,full,term,layer=stack.popleft()
        if key in used or (post and post in used) or (full and full in seen):
            continue
        used.add(key)
        hit=market.attempt(req,p,market.REPO,"detail",lambda:market.repo_detail(
            market.get(market.REPO,"/ads/"+item["id"],req.proxy(market.REPO,a.proxy)),
            item,p,a.country,term,lambda row:ex.reason(row,cfg)))
        if not hit:
            return None
        cause=hit.pop("_reject","")
        if layer=="brand":
            real=d.hit(hit["body"],cfg["core"])
            if not real:
                cause="brand_only"
            else:
                hit.update(matched_term=real,matched_in="body")
        if layer=="scene" and (hit["matched_in"]!="body" or
               not (cfg["require"] or d.hit(hit["body"],cfg["core"]))):
            cause="scene_only"
        if cause:
            skips.append(dict(platform=p,cause=cause,source_url=hit["source_url"]))
            return None
        if post:
            used.add(post)
            hit["post_id"]=post.rsplit("/",1)[1]
        if full:
            seen.add(full)
        hit.update(discovery=layer)
        return hit
    return None


def collect(req,a,platforms,cfg,progress,log,skips,seen,used,add,rows):
    streams={p:pool(req,a,p,cfg,progress,log,skips,seen,used) for p in platforms}
    pending={p:deque() for p in platforms}
    queued=set()
    def advance(p):
        group=next(streams[p],None)
        if group is None:
            del streams[p]
            return
        for data in group:
            item,key,post,full,term,layer=data
            if key in queued or (post and post in queued) or (full and full in queued):
                continue
            queued.update((key,post,full))
            pending[p].append(data)
    # Collect enough distinct links before any slow detail requests.
    while streams and req.count<req.budget:
        for p in list(streams):
            if len(pending[p])<a.goal:
                advance(p)
        if sum(map(len,pending.values()))>=a.goal+max(6,a.goal//4) or all(len(pending[p])>=a.goal for p in streams):
            break
    while (streams or any(pending.values())) and len(rows)<a.goal and req.count<req.budget:
        if market.REPO in req.stopped:
            break
        by_count=sorted(platforms,key=lambda p:sum(r["platform"]==p for r in rows))
        for p in by_count:
            if len(rows)>=a.goal or req.count>=req.budget or market.REPO in req.stopped:
                break
            if not pending[p] and p in streams:
                # Do not interrupt verified work to repeatedly broaden a sparse platform.
                # Exhaust queued results first once both sides have already been sampled.
                if (any(pending.values()) and any(r["platform"]==p for r in rows)
                        and any(r["platform"]!=p for r in rows)):
                    continue
                advance(p)
            hit=details(req,a,p,pending[p],cfg,skips,seen,used)
            if hit:
                add(hit)
    progress["unchecked"]=[]
    for p in platforms:
        for item,key,post,full,term,layer in pending[p]:
            if key not in used:
                progress["unchecked"].append(dict(platform=p,archive_id=item["id"],
                    source_url="https://"+market.REPO+"/ads/"+item["id"],term=term,detail_checked=False))
        progress["remaining"][p]=ex.distinct(
            [r["term"] for r in progress["unchecked"] if r["platform"]==p]+
            (progress["remaining"][p] if p in streams else []))


def run(req,a,platforms,cfg,progress,initial,ideas,hints):
    rows,skips,log=[],[],[]
    used=set(progress["visited"])
    seen=set(progress["fingerprints"])
    def add(hit):
        key=ex.identity(hit)
        link=ex.key(hit)
        if key in seen or link in seen or ex.reason(hit,cfg):
            skips.append(dict(platform=hit["platform"],cause="duplicate_or_filtered",source_url=hit["source_url"]))
            return
        rows.append(hit)
        checkpoint(a,req,rows)
        seen.update((key,link))
    for item in initial:
        add(item)
    a.lookup_plan=cfg
    a.other_leads=[]
    public_cards.collect(req,a,platforms,cfg,add,rows)
    progress["collection"]=public_cards.topic(a,cfg)
    progress["lead_count"]=0
    progress["catalog_only"]=a.catalog_only
    if len(rows)<a.goal:
        a.other_leads=public_cards.leads(req,a,platforms,cfg)
        progress["lead_count"]=len(a.other_leads)
    if a.catalog_only:
        progress.update(visited=sorted(used),fingerprints=sorted(seen))
        return rows,skips,log
    if len(rows)<a.goal:
        collect(req,a,platforms,cfg,progress,log,skips,seen,used,add,rows)
    if len(rows)<a.goal and req.count<req.budget:
        ex.suggestions(req,a,cfg,platforms,hints,ideas)
        progress["lead_count"]=len(a.other_leads)
    progress.update(visited=sorted(used),fingerprints=sorted(seen))
    return rows,skips,log


def annotate(state,rows,goal,cap):
    met=len(rows)>=goal and not state["missing"]
    state["volume"]=dict(goal=goal,candidates=len(rows),met=met,request_budget=cap,
        checks=len(state["checks"]),single_details=sum(r.get("detail_checked") is True for r in rows),
        public_cards=sum(r.get("card_checked") is True for r in rows),
        other_leads=state["progress"].get("lead_count",0),sources=dict(Counter(r["provider"] for r in rows)),
        pages=len(state["searches"]),unchecked=len(state["progress"].get("unchecked",[])),advertiser_labels=len({d.norm(r["publisher"]) for r in rows}))
    if rows and not met:
        state["status"]="below_goal"


def spreadsheet(path,records,indices,stage):
    """Compact review file. IDs are text, late terms are retained, spreadsheet formulas are inert."""
    import csv
    with path.open("x",newline="",encoding="utf-8-sig") as f:
        writer=csv.writer(f)
        writer.writerow(["number","stage","platform","country","country_basis","publisher",
                         "matched_term","matched_in","copy_excerpt","source","evidence","id",
                         "url","page","first_seen","observed_at"])
        for i,r in zip(indices,records):
            ident=str(r.get("archive_id") or r.get("id") or "")
            if ident.isnumeric():
                ident="'"+ident
            values=[i,stage,r["platform"],r["country"],r["country_basis"],r["publisher"],
                    r["matched_term"],r["matched_in"],r["body"] if r["source_type"]=="historical" else n.excerpt(r["body"]),
                    r["provider"],"public_card" if r.get("card_checked") else "detail",
                    ident,r["source_url"],r.get("page",""),r.get("first_seen",""),r.get("observed_at","")]
            writer.writerow([n.safe_cell(v) for v in values])
