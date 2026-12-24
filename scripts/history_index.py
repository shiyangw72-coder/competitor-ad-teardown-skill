"""Small local index of operator-confirmed public excerpts, separate from fresh market results."""
from datetime import date
import json
from pathlib import Path
import re

import discover as d
import expansion
import handoff
import normalize_ads as n
from research import read

STORE = "peer-index-v1"
FIELDS = ("provider","platform","country","country_basis","source_type","source_checked","reference_only",
          "source_url","publisher","observed_at","first_seen","matched_in","matched_term","archive_id","id","detail_checked","card_checked","country_code3","collection","page","region_codes","region_label","evidence_basis","matched_field","discovered_via")


def directory(parent, create=False):
    folder=parent/STORE
    if parent.is_symlink() or folder.is_symlink() or (folder.exists() and not folder.is_dir()):
        raise ValueError("Use a local history directory")
    if create:
        folder.mkdir(parents=True,exist_ok=True,mode=0o700)
    return folder


def project(row):
    handoff.official(row)
    if ((row.get("detail_checked") is not True and row.get("provider")!="bigspy") or row.get("platform") not in ("facebook","tiktok")
            or not re.fullmatch("[A-Z]{2}",row["country"])
            or date.fromisoformat(row["observed_at"])>date.today()):
        raise ValueError("Not a dated public observation")
    obj={k:row[k] for k in FIELDS if k in row}
    obj["body"]=row["body"] if len(row["body"])<=90 and len(row["body"].split())<=20 else n.excerpt(row["body"])
    return obj


def record(parent,result):
    folder=directory(parent,True)
    for raw in result["peers"]:
        obj=project(raw)
        path=folder/(obj["country"]+"-"+obj["platform"]+"-"+n.digest(obj)+".json")
        try:
            with path.open("x",encoding="utf8") as f:
                json.dump(obj,f,ensure_ascii=False)
        except FileExistsError:
            if path.is_symlink() or not path.is_file() or path.stat().st_size>16384 or read(path)!=obj:
                raise ValueError("Conflicting history file")


def find(parent,cc,cfg,platforms,official,target):
    folder=directory(parent)
    best={}
    for p in platforms:
        for path in folder.glob(f"{cc}-{p}-*.json"):
            if path.is_symlink() or not path.is_file() or path.stat().st_size>16384:
                continue
            try:
                obj=read(path)
                if (path.name!=cc+"-"+p+"-"+n.digest(obj)+".json" or obj!=project(obj)
                        or obj["country"]!=cc or obj["platform"]!=p or expansion.reason(obj,cfg)
                        or (official and not handoff.official(obj)) or (target and obj["country_basis"]!="target")
                        or not d.hit(obj["body"]+" "+obj["publisher"],cfg["terms"])):
                    continue
                key=expansion.key(obj)
                if key not in best or obj["observed_at"]>best[key]["observed_at"]:
                    best[key]=obj
            except d.ERRORS:
                continue
    return sorted(best.values(),key=lambda r:(r["observed_at"],r["source_url"]),reverse=True)[:100]


def usable(records,days,platforms,cfg):
    if days is None:
        return False
    fresh={r["platform"] for r in records if (date.today()-date.fromisoformat(r["observed_at"])).days<=days
           and d.hit(r["body"]+" "+r["publisher"],cfg["core"])}
    return set(platforms)<=fresh


def render(out,records):
    lines=["# 本地历史记录","","仅列此前人工或 AI 确认的广告短摘，保留原观察日期。未重新核实，不计本次命中或在投。",""]
    for row in records:
        lines.extend(["- "+row["observed_at"]+" · "+row["platform"]+" / "+row["country"]+
                      " · "+n.md(row["publisher"])+" · "+n.md(row["body"]),"  "+row["source_url"],""])
    n.write_json(out/"history.json",records)
    (out/"history.md").write_text("\n".join(lines),encoding="utf8")
