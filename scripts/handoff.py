"""Reviewed public results. Keep archives outside the official evidence pool."""
import re

import delivery
import market
import normalize_ads as n
import performance
import research
import sources
from inspect_assets import sha, real

read = research.read
write = n.write_json
LIMIT = ("本页记录核对过的广告文案。第三方存档仅作历史参考，地区标签不能证明实际定向。"
         "未单独验证在投、成效、素材、口播、落地页或主体独立性，不排名、不推算收益。")


def locate(a):
    if a.lookup:
        return a.lookup
    if a.input and len(a.input) == 1:
        path = a.input[0]
        if path.name in ("peers.json", "ads.json", "matches.json", "references.json") and (
                path.parent/"matches.json").is_file() and (path.parent/"status.json").is_file():
            return path.parent


def official(r):
    url = r["source_url"]
    if not url or n.clean_url(url) != url:
        raise ValueError("无效的广告详情来源")
    if r["provider"] == "tiktok_top_ads":
        if (r["platform"] == "tiktok" and r["country_basis"] == "region" and
                r.get("source_checked") is True and r.get("source_type") == "top_ads" and
                not r.get("reference_only") and sources.tiktok_id(url) == r.get("id")):
            return True
    elif r.get("reference_only") is True and r.get("source_checked") is False and r.get("source_type") == "historical":
        if r["provider"]=="bigspy":
            import public_cards
            if public_cards.valid(r):
                return False
        key = r.get("archive_id","")
        if (r["provider"] == "ad_repository" and re.fullmatch(market.UUID, key) and
                url == "https://"+market.REPO+"/ads/"+key and r["country_basis"] == "seen"):
            return False
        if (r["provider"] == "media_ads_library" and r["platform"] == "facebook" and
                re.fullmatch("https://"+re.escape(market.MEDIA)+market.ADPATH, url) and
                url.rsplit("-", 1)[1] == key and r["country_basis"] == "target"):
            return False
    raise ValueError("来源、编号或证据等级不一致，请重新查证")


class NoSelection(ValueError):
    """The query needs a decision or has no selected evidence."""


def reviewed(folder):
    if not (folder/"peers.json").is_file():
        if not read(folder/"matches.json"):
            raise NoSelection("本次无可复核样本，请查看查询目录的 diagnostic.json，不能生成投放报告")
        raise NoSelection("先核对商品和买家，执行 confirm-market --out 查询目录 --keep 编号")
    result = read(folder/"peers.json")
    if result != market.selection(folder, result["kept"]):
        raise ValueError("复核内容与原查询不一致")
    if not result["peers"]:
        raise NoSelection("没有选中同行，不生成报告")
    seen = set()
    import expansion
    for r in result["peers"]:
        official(r)
        unique=expansion.key(r)
        if unique in seen or not r["body"].strip() or not r["publisher"].strip():
            raise ValueError("重复记录或缺少原文与署名")
        seen.add(unique)
    return result


def selected_ideas(src,indices):
    import lookup
    raw=read(src/"ideas.json")
    state=read(src/"status.json")
    market.selection(src,[])
    if (state["ideas_digest"]!=n.digest(raw) or len(indices)!=len(set(indices))
            or not 1<=len(indices)<=8 or min(indices)<1 or max(indices)>len(raw)):
        raise ValueError("Use one to eight unique I numbers from this unchanged search")
    peers=[]
    for index in indices:
        r=raw[index-1]
        provider,url=r["provider"],r["source_url"]
        valid=(r["platform"]=="meta" and "facebook" in state["counts"] and (
            (provider=="sprites" and re.fullmatch(r"https://www[.]sprites[.]ai/[a-z0-9-]+-ads",url)) or
            (provider=="whatscales" and re.fullmatch(r"https://whatscales[.]io/brands/[a-z0-9-]+",url))))
        valid=valid or (r["platform"]=="tiktok" and "tiktok" in state["counts"] and (
            (provider=="pipiads" and url and lookup.pipi_url(url)==url) or
            (provider=="socialpeta" and url==lookup.SOCIAL+"tiktok")))
        if (not valid or r["country"]!="??" or r["reference_only"] is not True or r["source_checked"] is not False
                or r["source_type"]!="historical" or r.get("is_active") is not None
                or not market.plain(r["publisher"]) or not market.plain(r["body"])):
            raise ValueError("Invalid gallery reference")
        peers.append(r)
    return dict(country="地区未核",ideas=True,peers=peers,kept=indices,missing=[],terms=state["terms"],
                scope_digest=state["scope_digest"],review="creative_only")


def number(data,index):
    return ("I" if data.get("ideas") else "R")+str(index)


def brief(data, notes=None):
    lines = ["# 同行文案参考 · "+n.md(data["country"]), "", LIMIT, "",
             "关键词　"+n.md(" / ".join(data["terms"])), ""]
    if data.get("ideas"):
        lines+=["**跨市场创意参考。国家、定向和在投状态均未核实。Meta 样本未确认 Facebook 或 Instagram 具体版位。**",""]
    if data.get("goal"):
        lines+=["本轮复核保留 "+str(len(data["peers"]))+" / "+str(data["goal"])+" 条，"+
                ("达到目标。" if data.get("goal_met") else "未达到目标或缺少平台。")+"同一品牌的多条广告只代表素材版本。",""]
    if data["missing"]:
        lines += ["**缺少已选同行的平台**　"+n.md(", ".join(data["missing"])), ""]
    for index, row in zip(data["kept"], data["peers"]):
        ref = number(data,index)
        kind = "官方详情" if row.get("provider") == "tiktok_top_ads" else "第三方存档"
        lines += ["### "+ref+" · "+n.md(row["publisher"])+" · "+n.md(row["platform"]), "",
                  "- "+kind+" · "+(row["provider"]+" · 国家未核" if data.get("ideas") else market.TYPES[row["country_basis"]])+" · 核对日 "+n.md(row.get("observed_at")),
                  "- 来源　"+n.md(row.get("source_url")), "- 文案　"+n.md(n.excerpt(row["body"]) if kind=="官方详情" else row.get("body"))]
        if data.get("ideas") and row.get("title"):
            lines += ["- 标题　"+n.md(row["title"])]
        if row.get("card_checked"):
            lines+=["- 广告卡片编号　"+row["archive_id"]+"，仅为公开页标注的地区。"]
        if row.get("first_seen"):
            lines += ["- 存档首次记录　"+n.md(row["first_seen"])]
        if notes:
            lines += ["- "+label+"　"+n.md(notes[ref][field]) for field, label in
                      (("translation","译意"), ("structure","结构"), ("risk","局限"))]
        lines += [""]
    return lines


def write_brief(path, data):
    with path.open("x", encoding="utf8") as stream:
        stream.write("\n".join(brief(data))+"\n")


def start(root, data, task, cfg, wait):
    if cfg.get("report_language", "zh") != "zh":
        raise ValueError("The reference strategy has Chinese headings. Use a zh profile.")
    refs = [number(data,i) for i in data["kept"]]
    form = dict(reviewer="", limitations="", next_step="",
                copies=[dict(ref=r, translation="", structure="", risk="") for r in refs])
    message = "先读 reference.md，按编号写译意、结构和风险。填 review.json 的复核者、局限和下一步。"
    if task != "copy":
        form["drafts"] = [dict(ref=refs[i % len(refs)], **dict.fromkeys(delivery.DRAFT,"")) for i in range(3)]
        advice = {k:dict.fromkeys(fields,"") for k,(_,fields) in delivery.SECTIONS.items()}
        for key,values in performance.template(cfg.get("metrics")).items():
            advice[key].update(values)
        if "metrics" in cfg:
            message += "预算与放量已复算，勿改。"
        else:
            message += "没有经营数据，预算和放量只写公式与条件。"
        form["advice"] = advice
        message += "完成三至五稿和六项投放建议。各项要求如下。\n"
        message += "\n".join(name+"　"+"、".join(fields.values()) for name,fields in delivery.SECTIONS.values())
    if task == "full":
        message += "仅有存档，完整报告无法验收。可改用新目录 --task strategy 单独验收参考方案。"
    root.mkdir(parents=True, exist_ok=False)
    write_brief(root/"reference.md", data)
    state = dict(data=data, task=task, profile=cfg, reference=sha(root/"reference.md"))
    write(root/"strategy-job.json", dict(state=state, digest=n.digest(state)))
    write(root/"review.json", form)
    return wait(root, message+' 完成后运行 python scripts/teardown.py run --out "'+str(root)+'"。')


def finish(root, state, wait):
    data, cfg, task = state["data"], state["profile"], state["task"]
    refs = [number(data,i) for i in data["kept"]]
    errors = []
    form = read(root/"review.json")
    lines = []
    try:
        if not all(real(form.get(k), low) for k,low in (("reviewer",1),("limitations",6),("next_step",5))):
            errors.append("缺少复核者、证据限制或下一步")
        if [c["ref"] for c in form["copies"]] != refs or any(not real(c.get(k),3)
                for c in form["copies"] for k in ("translation","structure","risk")):
            errors.append("请按原编号逐条复核译意、结构和风险")
        errors += delivery.risks(n.dump(form))
        if not errors:
            lines = brief(data, {c["ref"]:c for c in form["copies"]})
            lines += ["复核　"+n.md(form["reviewer"]), "", "局限　"+n.md(form["limitations"]), "",
                      "下一步　"+n.md(form["next_step"]), ""]
        if task != "copy":
            copied = {ref:dict(bodies=[r["body"]],titles=[],cta="") for ref,r in zip(refs,data["peers"])}
            issues, sections = delivery.campaign(form,copied,cfg)
            errors.extend(issues)
            lines.extend(sections)
            if cfg.get("facts"):
                lines += ["","## 业务方确认的文案依据",""]+["- "+n.md(k)+"　"+n.md(v) for k,v in cfg["facts"].items()]
            if "metrics" in cfg:
                lines.extend(performance.summary(cfg["metrics"],performance.compute(cfg["metrics"])))
    except (TypeError, KeyError, AttributeError, IndexError, ValueError):
        errors.append("请保留 review.json 的字段和数据结构")
    if task == "full":
        errors.append("无官方详情证据，未验收为完整报告。请另开目录使用 --task strategy，或补充可核实的素材与页面。")
    folder = root/("attempt-"+str(1+len(list(root.glob("attempt-*")))))
    folder.mkdir()
    write(folder/"plan.json",form)
    out = folder/"result"
    out.mkdir()
    name = "partial.md" if errors else "strategy.md"
    if errors:
        lines = ["# 未通过验收",""]+["- "+e for e in errors]
    else:
        title = "仅文案参考" if task == "copy" else "文案与投放测试方案"
        lines[0] = "# "+title+" · 非完整实看报告 · "+data["country"]
        write(out/"evidence.json",dict(selection=data, profile=cfg, review=form, task=task))
    (out/name).write_text("\n".join(lines)+"\n",encoding="utf8")
    write(out/"validation.json",dict(passed=not errors,scope="strategy",requested=task,issues=errors,
          file=name,sha256=sha(out/name),plan_sha256=sha(folder/"plan.json"),
          evidence_sha256=None if errors else sha(out/"evidence.json")))
    if errors:
        return wait(root,"\n".join(lines))
    if delivery.verify(out):
        return wait(root,"文件复验未通过")
    msg = "参考范围验收通过，非完整实看报告。文件在 "+folder.name+"/result/"+name
    (root/"NEXT.md").write_text(msg+"\n",encoding="utf8")
    print(out/name)
    return 0


def route(a, config, wait):
    root, src = a.out, locate(a)
    def get_selection():
        return selected_ideas(src,a.ideas) if a.ideas else reviewed(src)
    job = root/"strategy-job.json"
    if job.is_file():
        obj = read(job)
        state = obj["state"]
        if (a.fetch or a.local) and state["task"] == "strategy" and (state["data"].get("ideas") or any(official(r) for r in state["data"]["peers"])) and not a.task:
            raise ValueError("要新增实看范围请使用新目录和 --task full")
        if (n.digest(state) != obj["digest"] or sha(root/"reference.md") != state["reference"] or
                (src and get_selection() != state["data"]) or (a.task and a.task != state["task"]) or
                (a.metrics and read(a.metrics) != state["profile"].get("metrics")) or
                (a.product and a.product != state["profile"].get("product")) or
                (a.profile and config(a) != state["profile"]) or (not src and (a.input or a.url))):
            raise ValueError("参考材料或范围已变动，请另开目录")
        (root/"NEXT.md").write_text("正在复验，暂勿交付",encoding="utf8")
        return finish(root,state,wait)
    try:
        data = get_selection()
    except NoSelection as exc:
        print(str(exc))
        return 2
    if not a.product and not a.profile:
        a.product = data["terms"][0]
    direct = [] if data.get("ideas") else [dict(r,relevant=True,review_reason="confirm-market") for r in data["peers"] if official(r)]
    if a.metrics and a.task in ("media","market","copy"):
        raise ValueError("--metrics requires a strategy or full report")
    if not direct or a.task == "strategy" or (not a.task and not (a.fetch or a.local)):
        if a.task in ("market","media"):
            raise ValueError("存档无法核实在投统计或素材，请另用 strategy")
        return start(root,data,a.task or "strategy",config(a),wait)
    path = root/"selected.json"
    if root.exists():
        if not path.is_file() or read(path) != direct or read(root/"selection.json") != data:
            raise ValueError("已选记录变化，请更换目录")
    else:
        root.mkdir(parents=True)
        write(path,direct)
        write(root/"selection.json",data)
        write_brief(root/"reference.md",data)
    a.from_lookup = True
    a.input = [path]
    return None
