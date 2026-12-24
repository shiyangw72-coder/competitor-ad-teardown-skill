"""Generate a scoped deliverable from a locked analysis. Unstructured prose cannot pass."""
from collections import Counter
from pathlib import Path
import json
import re
import normalize_ads as n
import evidence
import performance
import research
import inspect_assets as assets
from inspect_assets import real,sha

INPUTS=("snapshot.json","copy-bank.json","sampling.json","evidence.json")
SCOPES=dict(copy="同行文案",media="素材实看",market="市场样本",full="完整反推")
DRAFT=dict(hook="开场",body="正文",title="标题",description="描述",cta="行动引导",
           change="改动理由",hypothesis="验证假设")
SECTIONS={
    "objective":("目标与承接",dict(goal="目标",event="有效事件",first_action="点击后第一步")),
    "audience":("受众与地区",dict(buyer="买家假设",region="地区与语言",exclusions="暂不覆盖及原因")),
    "creative":("素材测试",dict(variable="变量",control="固定条件",metric="比较指标")),
    "budget":("预算与判定",dict(cost_limit="成本上限或公式",loss_cap="累计风险上限",delay="归因延迟",
        minimum="最小比较量",pass_if="达标条件",wait_if="观察条件",pause_if="暂停条件")),
    "scale":("放量与疲劳",dict(increase="增量条件",fatigue="疲劳信号",rollback="回退点")),
    "review":("复盘",dict(daily="每日异常",weekly="每周质量",next_check="下一次验证"))}
RISKS={
    "出镜者无法证明后台受众":r"(?:\d+\s*\+|年龄段|出镜).{0,28}(?:主力|核心人群|定向)|(?:主力|定向).{0,18}出镜",
    "不可将观察跨度写成寿命":r"素材.{0,8}寿命(?:短|长|为|只有|约|\s*\d)|中位数寿命|creative lifespan (?:is|of)",
    "未知后台流量与排他结论":r"冷流量.{0,28}(?:只有|仅有|只做)|只适合.{0,20}(?:品牌|投放|价格带)|完全对立|只有.{0,20}冷流量",
    "固定天数或倍数无法替代业务依据":r"(?:跑满|超|达到).{0,12}\d+\s*(?:天|倍).{0,20}(?:就换|默认换|直接停|必须停)",
    "不得保证转化或收益":r"保证(?:赚钱|转化|收益|成交)|guaranteed (?:sales|roi|returns)"}
PROMISE=re.compile(r"\d|[%$€£¥]|(?:mon|tues|wednes|thurs|fri|satur|sun)day|周[一二三四五六日天]|"
                   r"\b(?:free|guarantee[d]?|certified|in stock|discount|lifetime|tomorrow|live tonight)\b|"
                   r"现货|免费|折扣|包邮|认证|送达|保修|保证|限时|最低价|直播|gratis|garantizado|descuento",re.I)

# Distinguish availability checks from availability claims. Mask only a narrow
# non-assertive phrase. Every other claim in the same field is still checked.
CHECK_STOCK=re.compile(
    r"\b(?:check|ask|see|find out)\s+(?:if|whether)\s+(?:[\w'-]+\s+){1,6}(?:is|are)\s+in stock\b"
    r"|\b(?:notify|tell|alert) me when (?:[\w'-]+\s+){1,6}(?:is |are )?(?:back )?in stock\b"
    r"|(?:查看|查询|咨询|确认)(?:商品|该商品|产品)?是否有现货",re.I)
SCARCITY=re.compile(
    r"\b(?:when (?:it(?:['’]s| is)|they(?:['’]re| are)) gone|while (?:stocks?|supplies) last|"
    r"selling (?:out )?fast|only a few (?:left|remain)|last (?:few|chance)|almost sold out|"
    r"low stock|limited (?:stock|supply)|back in stock|sold out|no restocks?|"
    r"en stock|hasta agotar existencias|últimas unidades|em estoque|últimas peças|"
    r"en rupture de stock|auf lager|nur solange der vorrat reicht)\b|库存紧张|售完即止|仅剩|即将售罄|错过不再",re.I)
SOFT=re.compile(r"\b(?:hurry|don't miss out|don’t miss out|act now|exclusive offer|be quick)\b|抓紧|别错过|抢先入手",re.I)


def rules():
    return ("## 填写与验收规则（字段下标从 0 开始）\n"
            "- reviewer 写复核人，limitations 至少 6 个有效字符，next_step 至少 5 个。保留 copies 原编号。译意、结构、风险每项至少 3 个有效字符。\n"
            "- drafts 每项至少 2 个有效字符，正文至少 6 个。正文、验证假设各稿须不同。hook/body/title/description/cta 禁未核数字、货币、百分比、日期及商业承诺。\n"
            "- 硬规则包括 free、guarantee、certified、in stock、discount、lifetime、tomorrow、live tonight、星期、现货、免费、折扣、包邮、认证、送达、保修、保证、限时、最低价、直播及稀缺表述。"
            "例如 when it’s gone 与 while stocks last。只可逐字采用本方已确认的 profile.facts，不能拿同行 ID 当本方依据。\n"
            "- 请结合语境复核所有语言。询问库存如 Check if your size is in stock 可用。Hurry、别错过等催促语需在对应稿加 claim_note 说明语境（至少 8 个有效字符），或改写。备注不能豁免硬规则。\n"
            "- advice 各字段至少 4 个有效字符，不重复。没有 --metrics 时 budget/scale 仅写条件和公式，禁止数字、金额阈值、百分号、千分号、等号和立即放量。"
            "有 --metrics 时保留自动复算字段。单例简版只填 creative 的变量、固定条件、比较指标。\n"
            "- 配方 local、aliases、scenes、brands、require、exclude、context 每项最多 10 个短语，每条 1–100 字符。")


def claims(text,facts):
    import unicodedata
    text=unicodedata.normalize("NFKC",text)
    for value in sorted(facts.values(),key=len,reverse=True):
        exact=unicodedata.normalize("NFKC",value)
        # Never let a confirmed number inside a larger one mask that larger claim.
        text=re.sub(r"(?<![\d.])"+re.escape(exact)+r"(?!\d|[.,]\d)"," ",text)
    text=CHECK_STOCK.sub(" ",text)
    return bool(PROMISE.search(text) or SCARCITY.search(text)),bool(SOFT.search(text))


def risks(text):
    return [k for k,v in RISKS.items() if re.search(v,text,re.I)]

def lock(run):
    return {name:sha(run/name) for name in INPUTS}

def initialize(run,task):
    snap=research.read(run/"snapshot.json")
    targets={(a["origin"],a["row"]) for a in snap["observations"] if a["target"]}
    plan=dict(task=task,inputs=lock(run),reviewer="",limitations="",next_step="",commonalities=[])
    if task in ("copy","full"):
        plan["copies"]=[dict(ref=r["ref"],translation=r["review"].get("translation",""),
            structure=r["review"].get("structure",""),risk=r["review"].get("weakness",""))
            for r in research.read(run/"copy-bank.json") if (r["origin"],r["row"]) in targets][:8]
    if task=="full":
        plan["drafts"]=[dict(ref="",**dict.fromkeys(DRAFT,"")) for _ in range(3)]
        plan["advice"]={k:dict.fromkeys(fields,"") for k,(_,fields) in SECTIONS.items()}
        metrics=research.read(run/"sampling.json")["profile"].get("metrics")
        for key,values in performance.template(metrics).items():
            plan["advice"][key].update(values)
        plan["subjects"]={c["ref"]:dict(name="",quote="") for c in plan["copies"] if not any(
            r["target"] and r["verified_entity"] and evidence.code(r)==c["ref"] for r in snap["observations"])}
    if task=="market":
        plan["comparability"]=""
    n.write_json(run/"delivery-template.json",plan)

def source(a):
    number,name=a["origin"].split("-",1)
    return f'文件 {number} · {name} · 第 {a["row"]} 条 · {a["platform"]} / {a["country"]} · ID {a["id"] or "未披露"} · {a["observed_at"] or "未知"}'

def campaign(plan,copied,cfg,*,light=False):
    """Validate all supplied fields before returning. Never certify a thin full plan."""
    errors=[]
    lines=["## 原创测试稿",""]
    def need(ok,msg):
        if not ok:
            errors.append(msg)
    def required(obj,fields,label,minlen):
        for k in fields:
            need(real(obj.get(k),minlen),label+"."+k+f" 缺少有效内容（至少 {minlen} 个有效字符）")
    drafts=plan.get("drafts")
    if not isinstance(drafts,list):
        errors.append("drafts 应为列表")
        drafts=[]
    need(len(drafts)==1 if light else 3<=len(drafts)<=5,
         "drafts 单例简版只填一版原创稿" if light else "drafts 需要3至5版原创稿")
    bodies=set()
    hypotheses=set()
    for idx,d in enumerate(drafts):
        label=f"drafts[{idx}]"
        if not isinstance(d,dict):
            errors.append(label+" 应为对象")
            d={}
        ref=d.get("ref","")
        required(d,DRAFT,label,2)
        need(isinstance(ref,str) and ref in copied,label+".ref 缺少本次选用的文案编号")
        body=research.fold(d.get("body",""))
        hyp=research.fold(d.get("hypothesis",""))
        need(len(body)>=6,label+".body 正文至少 6 个有效字符")
        need(body not in bodies,label+".body 正文须有区别")
        need(hyp not in hypotheses,label+".hypothesis 验证假设须有区别")
        bodies.add(body)
        hypotheses.add(hyp)
        for k in ("hook","body","title","description","cta"):
            field=d.get(k,"")
            if not isinstance(field,str):
                continue
            compact=research.fold(field)
            if any((compact and compact==research.fold(t["text"]) and k=="body") or
                    (len(research.fold(t["text"]))>=16 and research.fold(t["text"]) in compact)
                    for a in copied.values() for t in n.text_slots(a)):
                errors.append(label+"."+k+" 疑似照抄同行")
            hard,soft=claims(field,cfg.get("facts",{}))
            need(not hard,label+"."+k+" 有未确认的数字、时间或商业承诺。请改写或提供本方事实依据")
            if soft:
                need(real(d.get("claim_note"),8),label+"."+k+" 可能暗示紧迫性。请改写或填写 "+label+".claim_note 说明语境")
        lines+=[f'### 第 {idx+1} 稿 · {n.md(ref)}',""]+[f'- {cn}　{n.md(d.get(k))}' for k,cn in DRAFT.items()]+[""]
        vs=d.get("video_script")
        if isinstance(vs,dict):
            vs_fields=(("hook_0_3s","0–3s 视觉与钩子"),("demo_3_12s","3–12s 核心演示"),
                       ("proof_12_20s","12–20s 信任细节"),("cta_end","结尾 CTA"))
            vs_lines=[]
            for vk,vcn in vs_fields:
                vtxt=vs.get(vk,"")
                if not isinstance(vtxt,str) or not vtxt.strip():
                    continue
                vcompact=research.fold(vtxt)
                if any((len(research.fold(t["text"]))>=16 and research.fold(t["text"]) in vcompact)
                       for a in copied.values() for t in n.text_slots(a)):
                    errors.append(label+".video_script."+vk+" 疑似照抄同行")
                vhard,vsoft=claims(vtxt,cfg.get("facts",{}))
                need(not vhard,label+".video_script."+vk+" 有未确认的数字、时间或商业承诺。请改写或提供本方事实依据")
                if vsoft:
                    need(real(d.get("claim_note"),8),label+".video_script."+vk+" 可能暗示紧迫性。请改写或填写 "+label+".claim_note 说明语境")
                vs_lines.append(f"- {vcn}　{n.md(vtxt)}")
            if vs_lines:
                lines+=["#### 视频分镜骨架",""]+vs_lines+[""]
        if d.get("claim_note"):
            lines+=["- 语境复核　"+n.md(d["claim_note"]),""]
    lines+=["## 单例素材测试建议（不提供预算或放量结论）" if light else "## 投放建议（仅供测试，未操作账户）",""]
    advice=plan.get("advice")
    if not isinstance(advice,dict):
        errors.append("advice 应为对象")
        advice={}
    if light:
        need(set(advice)<= {"creative"},"advice 单例简版仅填 creative。完整方案请用 --full-plan 在新目录开始")
    values={}
    cleaned={}
    for section,(cn,fields) in SECTIONS.items():
        if light and section!="creative":
            continue
        data=advice.get(section,{})
        if not isinstance(data,dict):
            errors.append("advice."+section+" 应为对象")
            data={}
        cleaned[section]=data
        required(data,fields,cn+" advice."+section,4)
        for k in fields:
            value=research.fold(data.get(k,""))
            if value:
                path="advice."+section+"."+k
                if value in values:
                    errors.append(path+" 与 "+values[value]+" 建议子项重复")
                values[value]=path
        lines+=["### "+cn,""]+["- "+label+"　"+n.md(data.get(k)) for k,label in fields.items()]+[""]
    errors.extend(performance.validate(cleaned,cfg.get("metrics"),light=light))
    return errors,lines


def check(run,plan,captures=None,reviews=None):
    snap=research.read(run/"snapshot.json")
    if snap["demo"] or plan.get("inputs")!=lock(run) or plan.get("task")!=snap["task"]:
        return ["任务或输入已变化，请重新生成模板"],[],{}
    task=snap["task"]
    checks=research.read(run/"sampling.json")
    cfg=checks["profile"]
    bank={b["ref"]:b for b in research.read(run/"copy-bank.json")}
    rows=snap["observations"]
    targets=[r for r in rows if r["target"]]
    bypos={(r["origin"],r["row"]):r for r in targets}
    errors=[]
    def need(ok,msg):
        if not ok:
            errors.append(msg)
        return bool(ok)
    def required(obj,fields,label,minlen=2):
        for k in fields:
            need(real(obj.get(k),minlen),label+" 缺少有效内容 "+k)
    required(plan,("reviewer",),task,1)
    required(plan,("limitations","next_step"),task,5)
    prepared=Counter()
    seen=[]
    need(targets,"没有已复核的直接同行，请先使用 screening-template.json")
    if task in ("full","market"):
        need(cfg.get("product") and cfg.get("include"),"缺少本次产品与目标词")
        need(all(x["decision"]!="needs_review" for x in checks["keywords"]),"完成各词非目录抽检")
        need(all(r["country"]!="??" and r["platform"]!="unknown" for r in targets),"市场或平台待核")
    if task=="market":
        required(plan,("comparability",),"市场比较",6)
        for m in checks["verified_markets"]:
            errors.extend(m["country"]+" / "+m["platform"]+" "+v for v in m["ranking_blocks"])
    lines=[f'# {SCOPES[task]} · {n.md(cfg.get("product","广告研究"))}',"",
        "截止日 "+n.md(snap["as_of"])+"。复核人 "+n.md(plan.get("reviewer"))+"。公开样本无法证明实际投放设置、利润或连续消耗。",""]
    if any(n.scavio_record(r) for r in rows):
        lines+=["含第三方返回，原平台未复核。",""]
    if checks["coverage_limited"] or not checks["coverage_confirmed"]:
        lines+=["**覆盖有限或未确认。仅描述取得的样本，不做市场排名。**",""]
    archived=[r for r in targets if r["source_type"]=="linkedin_archive"]
    if archived:
        need(task in ("media","copy") and not plan.get("commonalities"),"第三方存档只能用于单例文案或素材复核")
        need(all(r["platform"]=="linkedin" and r.get("provider")=="demandgap" and not r["checked"]
                 and r["is_active"] is None and r["country"]=="??"
                 and r["source_url"]=="https://www.linkedin.com/ad-library/detail/"+r["id"]
                 and r["id"].isdigit() for r in archived),"LinkedIn 存档身份或状态不符")
        lines+=["第三方历史存档，LinkedIn 原页未核实。https://demandgap.com/linkedin-ads-examples",""]
    copied={}
    if task in ("copy","full"):
        lines+=["## 同行原文与解读",""]
        need(plan.get("copies"),"缺少带来源的同行文案")
        items=plan.get("copies",[])
        if not isinstance(items,list):
            errors.append("copies 应为列表")
            items=[]
        for i,item in enumerate(items):
            if not isinstance(item,dict) or not isinstance(item.get("ref"),str):
                errors.append(f"copies[{i}].ref 缺少原始编号")
                continue
            ref=item["ref"]
            card=bank.get(ref)
            a=bypos.get((card["origin"],card["row"])) if card else None
            if not need(a and ref not in copied and evidence.code(a)==ref,"未知、未复核或重复编号 "+str(ref)):
                continue
            if "same_language" in item:
                need(type(item["same_language"]) is bool,ref+" 同语种标记须为布尔值")
                if item["same_language"] and a["languages"]:
                    need(any(str(s).lower().split("-")[0]==cfg.get("report_language","zh") for s in a["languages"]),
                         ref+" 披露语言与报告语种不同，请附译意")
            fields=("structure","risk") if item.get("same_language") is True else ("translation","structure","risk")
            required(item,fields,ref)
            quote=card["excerpt"]
            need(quote.strip() and len(quote)<=90 and len(quote.split())<=20 and any(
                quote in slot["text"] for slot in n.text_slots(a)),ref+" 摘录须逐字来自单一字段且不超过90字符和20词")
            need(a.get("source_type") not in ("api","scavio_api","top_ads","scavio_web","detail")
                 or card["source_status"] in ("可回查","第三方返回，原平台未复核"),ref+" 详情来源未通过编号与链接核对")
            need(n.parse_date(a["observed_at"]) and a["publisher"] and not a.get("publisher_conflict")
                 and (a["id"] or (a["origin"] and a["row"])) and (task=="copy" or a["country"]!="??") and a["platform"]!="unknown",
                 ref+" 缺少观察日、发布者、平台或原始位置")
            if a["country"]=="??":
                lines+=["广告地区未披露，仅用于文案参考。",""]
            copied[ref]=a
            lines += [f'### {ref} · {n.md(a["publisher"])}', "",
                n.md(source(a))+" · "+n.md(card["source_status"])+" · "+("仅确认观察日记录，截止日状态未知" if a["stale_observation"] else n.md(card["status"])),
                n.md(a["source_url"]) or "仅有文件定位，未核原页",
                "起始日 "+n.md(a["start_date"] or "未知")+"　标题 "+n.md(card["title"] or "未见")+"　按钮 "+n.md(card["cta"] or "未见"),"",
                n.md(card["excerpt_label"])+"　"+n.md(quote),"",
                "原文与报告同语种。" if item.get("same_language") is True else "译意　"+n.md(item.get("translation")),"",
                "结构　"+n.md(item.get("structure"))+"　风险　"+n.md(item.get("risk")),""]
    lines += [research.summary(checks),"",f'原始 {sum(x["raw"] for x in snap["inputs"])} 条，拒收 {len(snap["rejected"])} 条，'
              f'补充详情 {len(snap["supplemental_details"])} 条，可识别广告 ID {snap["unique_ad_ids"]} 个。',""]
    for q in snap["queries"]:
        pages=q.get("pages",[])
        page_count=len(pages) if isinstance(pages,list) else pages if type(pages) is int else "未知"
        lines+=["- "+n.md(q["origin"].split("-",1)[-1])+"　"+n.md(q.get("keyword"))+"　"+str(page_count)+
            " 页有记录。停止原因 "+n.md(q.get("stop_reason","未提供"))+"，费用 "+n.md(q.get("cost","未知"))+
            "，余额 "+n.md(q.get("remaining","未知"))+"，未完成查询 "+str(len(q.get("failed_queries",[])))+" 项。"]
        for p in pages if isinstance(pages,list) else []:
            if isinstance(p,dict) and "new_groups" in p:
                lines.append(f'  - 第 {n.md(p.get("page"))} 页。新增候选组 {n.md(p["new_groups"])}，品牌净增 {n.md(p.get("net_brands"))}，'
                             f'已核主体净增 {n.md(p.get("net_entities"))}，目录 {n.md(p.get("catalogs"))}，费用 {n.md(p.get("credits_used"))}。')
    for q in checks["keywords"]:
        lines.append("- "+n.md(f'{q["country"]} / {q["platform"]} / {q["keyword"] or "未提供词"}')+
            f'　跳过目录 {q["catalog_skipped"]}，抽检 {q["sample_size"]}，已判 {q["after"]["assessed"]}，非目标 {q["after"]["noise"]}。'+q["decision"])
    lines+=["","疑似关联页仅作保守归并。"]
    for group in checks["associated_pages"]:
        lines.append("- "+n.md(" / ".join(group["names"]))+("　主体证据冲突" if group["conflict"] else ""))
    if task=="market":
        lines+=["","可比性审查　"+n.md(plan.get("comparability"))]
    claims=plan.get("commonalities",[])
    need(isinstance(claims,list) and len(claims)<=3,"共性最多三条")
    lines+=["","## 样本共性" if claims else "未提出跨主体共性。",""]
    for claim in claims:
        required(claim,("finding",),"共性",5)
        refs=claim["refs"]
        group=[copied.get(ref) or next((r for r in targets if evidence.code(r)==ref),None) for ref in refs]
        if not need(isinstance(refs,list) and len(set(refs))==len(refs) and all(group) and len(group)>=2,
                    "每条共性需要至少两个有效证据编号"):
            continue
        ids={r["verified_entity"] for r in group}
        need(not any(r.get("isolated_query") or r.get("date_anomaly") or r.get("publisher_conflict")
                     or r.get("source_type") in ("organic","search_result") for r in group),"共性存在异常证据")
        need("" not in ids and len(ids)>=2,"共性缺少两个已核实的独立主体")
        need(all(n.parse_date(r["observed_at"]) and r["seller"].casefold() not in ("","unknown","待核")
                 and r["angle"] and not r["stale_observation"] and r["country"]!="??" and r["platform"]!="unknown" for r in group)
                 and len({(r["country"],r["platform"],r["as_of"],r["seller"],r["segment"],r["angle"]) for r in group})==1,
             "共性的市场、日期、卖家类型、细分与角度必须可比")
        lines.append("- "+n.md(claim.get("finding"))+f'（{len(ids)} 个主体）')
        for ref,r in zip(refs,group):
            lines.append("  - "+n.md(ref+" · "+source(r)+" · "+r["publisher"]+" · "+r["angle"]+" · "+r["entity_id"]+" · "+r["entity_basis"]))
    counts=Counter()
    owners=[]
    if task in ("media","full"):
        if captures and reviews:
            try:
                prepared,seen=assets.reviews(run,captures,reviews)
            except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
                errors.append("素材证据错误 "+str(exc))
        else:
            errors.append("缺少素材包或逐项实看记录")
        lines+=["","## 实看与承接",""]
        reviewed_refs=set()
        pages={}
        for item,note in seen:
            kind=item["kind"]
            ref=item["ref"]
            a=bypos.get((item["origin"],item["row"]))
            if not need(a and ref==evidence.code(a) and item["key"]==ref+"-"+kind and n.parse_date(a["observed_at"])
                        and item["id"]==a["id"] and kind in assets.LIMITS
                        and (not item["url"] or item["url"] in a[{"image":"images","video":"videos","landing":"destinations"}[kind]]),
                        "素材未关联到有观察日的目标广告"):
                continue
            if kind in ("image","video") and item.get("role")!="video_cover":
                reviewed_refs.add(ref)
            if kind=="landing":
                pages[ref]=item
            role=item.get("role")
            if role:
                need(a["source_type"]=="top_ads" and a["checked"] and item["method"]=="https"
                     and role=={"image":"video_cover","video":"ad_video"}.get(kind),"素材类型与来源不符")
            counts["cover" if role=="video_cover" else kind]+=1
            errors.extend(risks(n.dump(note)))
            display="视频封面" if role=="video_cover" else kind
            lines+=["- "+n.md(ref+" · "+a["publisher"]+" · "+source(a)+" · "+display+" · "+item["method"]+" · "+item["accessed"]+
                " · "+note["reviewer"])+"　"+n.md(note["observation"])]
            if a["source_url"]:
                lines+=["  - "+n.md(a["source_url"])]
            if a.get("verified_entity"):
                lines+=["  - 主体依据　"+n.md(a["entity_id"]+" · "+a["entity_basis"])]
            if kind=="video":
                lines+=["  - 抽帧实看（秒）　"+n.md(note["frame_times"])]
                if item.get("audio_present"):
                    need(item.get("audio") and note.get("listen") and note.get("heard"),ref+" 视频有音轨，必须回听并记录时间段和听到的内容")
                if item.get("asr"):
                    lines+=["  - 有本机转写草稿，未以机器结果代替回听。"]
                if note.get("listen"):
                    counts["listened"]+=1
                    lines+=["  - 回听（秒）　"+n.md(note["listen"])+"　"+n.md(note["heard"])]
                elif item["audio_present"]:
                    lines+=["  - 未回听，禁止推断口播。"]
                else:
                    lines+=["  - 未检测到音轨。"]
            elif kind=="landing":
                lines+=["  - "+n.md(item["final_url"])+"　原文　"+n.md(note["quote"]),
                        "  - 首屏　"+n.md(note["first_screen"])+"　动作　"+n.md(note["action"])+"　去向　"+n.md(note["destination"])]
        need(counts["image"]+counts["video"],"没有任何已实看的图像或视频")
        for k,cn in (("image","图片"),("video","视频")):
            if any(a[k+"s"] or k in a["media_type"] for a in targets):
                need(counts[k],"样本含"+cn+"但缺少实看记录")
        if prepared["video"]>counts["video"]:
            need(False,"仍有已准备的视频缺少逐条实看或回听记录")
        if task=="full":
            need(counts["landing"],"没有已核实的落地页或承接页面")
            need(prepared["landing"]==counts["landing"],"存在已准备但未核对的落地页")
            need(reviewed_refs.intersection(copied).intersection(pages),"至少一条引用文案需要同时关联实看素材和落地页")
            for ref,row in copied.items():
                if row.get("verified_entity"):
                    owners.append((ref,row["entity_id"],row["entity_basis"]))
                    continue
                op=plan.get("subjects",{}).get(ref,{})
                name,quote=op.get("name",""),op.get("quote","")
                page=pages.get(ref)
                if not need(page and not row.get("publisher_conflict") and real(name,2) and real(quote,6)
                            and name.casefold() in quote.casefold() and name.strip()!=quote.strip()
                            and len(quote)<=150 and quote in research.read(assets.inside(captures,page["page"]))["text"]
                            and re.search(r"©|copyright|operated by|trading as|registered|公司|运营|经营|版权所有|operado por|razón social|商号",quote,re.I),
                            ref+" 缺主体依据。核对登记资料，或在 subjects 填入对应页面上的运营方与逐字署名"):
                    continue
                owners.append((ref,name,page["final_url"]+" · "+quote))
            lines+=["","### 主体核对","","网页署名只核对单条归属。跨主体结论另需独立证据。"]+[
                "- "+n.md(" · ".join(x)) for x in owners]
        lines+=["",f'素材下载成功 {prepared["downloaded"]}，本地导入 {prepared["local"]}，实际抽帧 {prepared["frames"]} 张，准备失败 {prepared["failed"]} 项。',
                f'已准备独立图片 {prepared["image"]}、视频封面 {prepared["cover"]}、视频 {prepared["video"]}、页面 {prepared["landing"]}。'
               f'实看独立图片 {counts["image"]}、视频封面 {counts["cover"]}、视频 {counts["video"]}，回听 {counts["listened"]}，核页 {counts["landing"]}。'
               "未列出的素材和页面均未核。",""]
    if task=="full":
        problems,sections=campaign(plan,copied,cfg)
        errors.extend(problems)
        lines.extend(sections)
    errors.extend(risks(n.dump(plan)))
    if cfg.get("facts") and task=="full":
        lines+=["","## 本次业务方确认的承诺与出处",""]+["- "+n.md(k)+"　"+n.md(v) for k,v in cfg["facts"].items()]
    lines+=["","## 限制与下一步","",n.md(plan.get("limitations")),"",n.md(plan.get("next_step")),""]
    lang=cfg.get("report_language","zh")
    if not errors and lang in ("en","es"):
        from localized import render
        lines=render(lang,task,plan,snap,checks,bank,targets,copied,prepared,seen,counts,SECTIONS,DRAFT)
        if archived:
            lines+=["LinkedIn · Third-party archive / Archivo externo · https://demandgap.com/linkedin-ads-examples"]
        if owners:
            lines+=["","### "+("Advertiser evidence" if lang=="en" else "Evidencia del anunciante")]+[
                "- "+n.md(" · ".join(x)) for x in owners]
    if task=="full" and cfg.get("metrics") is not None:
        lines.extend(performance.summary(cfg["metrics"],performance.compute(cfg["metrics"]),lang))
    return list(dict.fromkeys(errors)),lines,dict(counts)

def finalize(run,plan,out,captures=None,reviews=None):
    try:
        errors,lines,stats=check(run,research.read(plan),captures,reviews)
    except (OSError,TypeError,ValueError,KeyError,AttributeError,IndexError) as exc:
        errors,lines,stats=["材料缺失或结构有误 "+str(exc)],[],{}
    out.mkdir(parents=True,exist_ok=False)
    name="partial.md" if errors else "report.md"
    if errors:
        lines=["# 部分完成 · 未通过验收","","请按下列清单补证。原始记录保留在分析目录。",""]+["- "+n.md(x) for x in errors]
    elif research.read(run/"sampling.json")["profile"].get("report_language","zh")=="zh":
        lines=["**结构与证据关联检查通过。内容真实性、翻译与语义由复核人负责。**",""]+lines
    if not errors:
        # The read-only baseline remains unchanged. Attach the final, reviewed facts by reference.
        cards={c["ref"]:c for c in research.read(run/"evidence.json")}
        approved=research.read(plan)
        snapshot=research.read(run/"snapshot.json")
        for r in snapshot["observations"]:
            ref=evidence.code(r)
            if r.get("target") and r.get("verified_entity") and ref in cards:
                cards[ref]["entity"]=dict(id=r["entity_id"],basis=r["entity_basis"])
        if snapshot["task"] in ("full","media"):
            _,checked=assets.reviews(run,captures,reviews)
            for item,note in checked:
                card=cards[item["ref"]]
                card.setdefault("reviews",[]).append(dict(kind=item["kind"],role=item.get("role"),
                     files=item["files"],accessed=item["accessed"],review=note))
                if item["kind"]=="landing":
                    card["landing_review"]=dict(visited=True,final_url=item["final_url"],quote=note["quote"],
                         first_screen=note["first_screen"],action=note["action"],destination=note["destination"])
                    owner=approved.get("subjects",{}).get(item["ref"])
                    if snapshot["task"]=="full" and owner and item["ref"] in {c["ref"] for c in approved["copies"]} and not card.get("entity"):
                        card["page_attribution"]=dict(name=owner["name"],quote=owner["quote"],independence_verified=False)
                if item.get("asr"):
                    card["local_asr"]=research.read(assets.inside(captures,item["asr"]))
        n.write_json(out/"evidence.json",list(cards.values()))
    (out/name).write_text("\n".join(lines)+"\n",encoding="utf-8")
    n.write_json(out/"validation.json",dict(passed=not errors,reason_codes=["VALIDATION_FAILED" if errors else "VERIFIED"],issues=errors,reviewed=stats,
        evidence_sha256=None if errors else sha(out/"evidence.json"),
        file=name,sha256=sha(out/name),plan_sha256=sha(plan) if plan.is_file() else None))
    print(out/name)
    for e in errors:
        print("-",e)
    return 2 if errors else 0


def audit(text):
    """Lint unstructured reports. Absence of a match can never certify an arbitrary file."""
    messages=risks(text)
    blocks=re.split(r"(?m)^\s*\d+[.、]\s*",text)
    quotes=[]
    missing=0
    for block in blocks:
        m=re.search(r"(?im)(?:原文(?:短摘)?|original|excerpt)\s*[：:]\s*(.+)",block)
        if m:
            quotes.append(m[1].strip())
            if not re.search(r"https?://|\bE[a-f0-9]{10}\b|(?:广告\s*)?\bID\b\s*[：:#]?\s*[\w-]+|第?\s*\d+\s*行",block,re.I):
                missing+=1
    long=sum(len(q)>90 or len(q.split())>20 for q in quotes)
    if missing:
        messages.append(f"{missing} 条原文缺少可回查位置")
    if long:
        messages.append(f"{long} 条摘录超过90字符或20词")
    section=re.search(r"(?ims)^##[^\n]*(?:共性|commonalities)[^\n]*\n(.*?)(?=^##|\Z)",text)
    count=len(re.findall(r"(?m)^\s*(?:\d+[.、]|[-*])\s*",section[1])) if section else 0
    if count>3:
        messages.append(f"{count} 条共性超过三条")
    if count and not re.search(r"entity_basis|主体依据|主体证明",text):
        messages.append("缺独立主体核验依据")
    if not re.search(r"(?i)(?:视频|帧|frame).{0,25}\d+(?:\.\d+)?\s*(?:s\b|秒)",text):
        messages.append("未找到视频实看时间证据")
    if not re.search(r"(?i)(?:落地页|首屏|最终网址|landing).{0,150}https?://",text):
        messages.append("未找到落地页核验证据")
    if re.search(r"(?im)(?:主文案|正文|body).*(?:live\s+\w+day|周[一二三四五六日].*直播|\d+\s*[ap]m)",text):
        messages.append("核对直播时间或日程承诺")
    if re.search(r"(?i)(?:sizes?|尺码)\s*\d+\s*[-–到至]\s*\d+",text):
        messages.append("核对尺码或供货范围承诺")
    m=re.search(r"文案组\s*(\d+) .{0,20}?目录(?:模板)?\s*(\d+).{0,22}?合格[^\d\n]{0,12}(\d+)",text,re.X)
    if m:
        gap=int(m[1])-int(m[2])-int(m[3])
        if gap>0:
            messages.append(f"请核查另 {gap} 组的排除明细")
    return dict(passed=False,mode="lint_only",reason_codes=["LINT_ONLY"],excerpts=len(quotes),missing_locators=missing,
                overlong=long,commonalities=count,issues=messages+["非结构化文档只能提示风险，须回到原始证据验收"])

def commands(modes):
    cmd=modes.add_parser("finalize",help="check evidence and generate the scoped report")
    for k in ("run","plan","out","captures","reviews"):
        cmd.add_argument("--"+k,type=Path,required=k in ("run","plan","out"))
    lint=modes.add_parser("audit",help="flag risks in legacy Markdown, never certify")
    lint.add_argument("--input",type=Path,required=True)
    lint.add_argument("--out",type=Path)
    verify=modes.add_parser("verify",help="check the generated report against its local manifest")
    verify.add_argument("--package",type=Path,required=True)

def verify(folder):
    data=research.read(folder/"validation.json")
    filename="strategy.md" if data.get("scope")=="strategy" else "report.md"
    path=folder/filename
    ok=(data["passed"] is True and not data["issues"] and data["file"]==path.name
        and path.is_file() and not path.is_symlink() and data["sha256"]==sha(path))
    if ok and data.get("scope")=="strategy" and not data.get("evidence_sha256"):
        ok=False
    if ok and ("evidence_sha256" in data or (folder/"evidence.json").exists()):
        proof=folder/"evidence.json"
        ok=proof.is_file() and not proof.is_symlink() and data.get("evidence_sha256")==sha(proof)
    if ok and data.get("scope")=="strategy" and (folder.parent/"plan.json").exists():
        plan=folder.parent/"plan.json"
        ok=not plan.is_symlink() and data.get("plan_sha256")==sha(plan)
    print("Consistent" if ok else "Incomplete or changed")
    if not ok:
        print(json.dumps(dict(reason_codes=["VERIFY_FAILED"])))
    return 0 if ok else 2

def dispatch(args):
    if args.mode=="audit":
        obj=audit(args.input.read_text(encoding="utf-8-sig"))
        if args.out:
            with args.out.open("x",encoding="utf-8") as stream:
                json.dump(obj,stream,ensure_ascii=False,indent=2)
        print(json.dumps(obj,ensure_ascii=False,indent=2))
        return 2
    if args.mode=="verify":
        return verify(args.package)
    return finalize(args.run,args.plan,args.out,args.captures,args.reviews)

