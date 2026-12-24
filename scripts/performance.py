"""Budget arithmetic and deterministic recommendations. Never operates an account."""
import json
import re
import unicodedata
from decimal import Decimal, ROUND_DOWN, localcontext

CORE = {"currency", "max_cac", "close_rate"}
OBS = {"spend", "leads", "spend_cap", "window_closed", "min_leads", "quality_ok"}
GROW = {"daily", "daily_cap", "step_pct"}
FLAGS = {"fatigue", "tracking_ok", "basis", "comparable", "mature"}


def number(data, key, zero=False):
    raw = data[key]
    if type(raw) not in (float, int, str) or not re.fullmatch(r"(?:0|[1-9]\d{0,11})(?:\.\d{1,8})?", str(raw), re.ASCII):
        raise ValueError("Invalid decimal: " + key)
    x = Decimal(str(raw))
    if not zero and not x:
        raise ValueError("Expected a positive value: " + key)
    return x


def money(x):
    return format(x.quantize(Decimal(".01"), rounding=ROUND_DOWN), "f")


def compute(m):
    """Rates are fractions; step_pct is the user-approved percentage ceiling."""
    if not isinstance(m, dict) or not CORE <= m.keys() or m.keys() - CORE - OBS - GROW - FLAGS:
        raise ValueError("Expected currency, max_cac, close_rate and supported metrics only")
    if not isinstance(m["currency"], str) or not re.fullmatch("[A-Z]{3}", m["currency"]):
        raise ValueError("Use a three-letter currency")
    for group in (OBS, GROW):
        if group & m.keys() and not group <= m.keys():
            raise ValueError("Missing inputs: " + ", ".join(sorted(group - m.keys())))
    if GROW <= m.keys() and not OBS <= m.keys():
        raise ValueError("Scaling requires observations")
    for key in ("window_closed", "quality_ok", "fatigue", "tracking_ok", "mature", "comparable"):
        if key in m and type(m[key]) is not bool:
            raise ValueError("Expected a boolean: " + key)
    if ({"fatigue","tracking_ok"} & m.keys()) and not OBS <= m.keys():
        raise ValueError("Checks require current observation data")
    if m.get("mature") is not True or m.get("comparable") is not True:
        raise ValueError("Require mature and comparable historical conversion data")
    if m.get("basis") not in ("business", "example"):
        raise ValueError("Label basis as business or example")
    with localcontext() as ctx:
        ctx.prec = 48
        a, p = number(m, "max_cac"), number(m, "close_rate")
        if a != Decimal(money(a)):
            raise ValueError("max_cac supports two decimals")
        if p > 1:
            raise ValueError("close_rate is a fraction, for example 0.10")
        cap = Decimal(money(a*p))
        if not cap:
            raise ValueError("Cost limit below currency precision")
        result = dict(currency=m["currency"], basis=m["basis"], cost_limit=money(cap),
                      decision="plan", reason="no_observations", next_daily=None)
        if not OBS <= m.keys():
            return result
        spend, ceiling = number(m, "spend", True), number(m, "spend_cap")
        count, minimum = m["leads"], m["min_leads"]
        if any(type(v) is not int or v < low or v > 10**12 for v, low in ((count,0),(minimum,1))):
            raise ValueError("Invalid lead count or sample threshold")
        if count and not spend:
            raise ValueError("Paid leads with zero spend: check attribution")
        if any(x != Decimal(money(x)) for x in (spend, ceiling)):
            raise ValueError("Spend amounts support two decimals")
        if GROW <= m.keys():
            day, day_cap, pct = [number(m, k) for k in ("daily","daily_cap","step_pct")]
            if day > day_cap or pct > 100 or any(x != Decimal(money(x)) for x in (day, day_cap)):
                raise ValueError("Invalid daily budget, ceiling or approved step")
        result["cost_per_lead"] = money(spend / count) if count else None
        if count and spend > cap*count and result["cost_per_lead"] == money(cap):
            result["cost_per_lead"] = ">"+money(cap)
        result["remaining"] = money(max(Decimal(0), ceiling-spend))
        if spend >= ceiling:
            action, why = "pause", "spend_cap" if m["window_closed"] else "cap_wait_for_attribution"
        elif m.get("tracking_ok") is False:
            action, why = "pause", "tracking"
        elif not m["window_closed"]:
            action, why = "wait", "attribution"
        elif count and not m["quality_ok"]:
            action, why = "pause", "quality"
        elif count < minimum:
            action, why = "wait", "sample"
        elif spend > cap*count:
            action, why = "pause", "over_limit"
        elif m.get("fatigue") is True:
            action, why = "hold", "fatigue"
        elif m.get("fatigue") is not False or m.get("tracking_ok") is not True:
            action, why = "hold", "missing_checks"
        elif spend == cap*count or not GROW <= m.keys():
            action, why = "hold", "at_limit" if spend == cap*count else "no_scale_authorization"
        else:
            proposed = Decimal(money(min(day_cap, ceiling-spend, day*(1+pct/100))))
            if proposed > day:
                action, why = "scale", "within_limits"
                result["next_daily"] = money(proposed)
            else:
                action, why = "hold", "no_headroom"
        result.update(decision=action,reason=why)
        return result


WHY = dict(no_observations="仅计算成本上限，未提供实投记录", spend_cap="已达累计支出上限，暂停新增支出并复核",
           cap_wait_for_attribution="已达累计上限，暂停新增支出并等待归因", tracking="暂停排查追踪",
           attribution="等待归因，不增加预算", sample="样本不足，观察且不突破累计上限",
           quality="暂停并检查线索质量", over_limit="合格询盘成本超限，暂停排查",
           fatigue="不加预算，排查素材疲劳及承接", missing_checks="先核对追踪和疲劳信号",
           at_limit="成本已到上限，暂不放量", no_scale_authorization="未给出放量额度，保持观察",
           within_limits="可考虑在剩余额度内小步试增，仍需本人决定", no_headroom="不加预算，后续消耗不得超过剩余额度")
LABELS={"plan":"仅规划","pause":"暂停","hold":"维持","wait":"观察","scale":"可试增"}


def summary(m, r, lang="zh"):
    if lang != "zh":
        return ["", "## "+("Budget calculation" if lang=="en" else "Cálculo de presupuesto"), "",
                "~~~json", json.dumps(dict(inputs=m,calculated=r), indent=2), "~~~"]
    txt = ["", "## 预算复算 · "+("假设算例，不能用于实投判断" if m["basis"]=="example" else "业务方提供，未接入广告账户"),"",
           f'- 合格线索成本上限　{m["max_cac"]} × {m["close_rate"]} = {r["cost_limit"]} {r["currency"]}（向下保留两位）']
    if "spend" in m:
        txt.extend([f'- 累计消耗 / 上限　{m["spend"]} / {m["spend_cap"]}，剩余 {r["remaining"]} {r["currency"]}',
            f'- 合格线索 / 最低样本　{m["leads"]} / {m["min_leads"]}，实际单价 {r["cost_per_lead"] or "无合格线索，不计算"}',
            '- 归因已满 / 质量达标 / 追踪正常 / 出现疲劳　'+" / ".join(
                {True:"是",False:"否",None:"未提供"}[m.get(k)] for k in ("window_closed","quality_ok","tracking_ok","fatigue"))])
    txt.append("- 判断　"+LABELS[r["decision"]]+" · "+WHY[r["reason"]])
    if "daily" in m and Decimal(r["remaining"]) < Decimal(str(m["daily"])):
        txt.append("- 剩余额度低于当前日预算，须先限制新增消耗，不能沿用原日额度。")
    if r["next_daily"]:
        txt.append(f'- 试增日预算上限　{m["daily"]} → {r["next_daily"]} {r["currency"]}，受批准增幅 {m["step_pct"]}%、日上限 {m["daily_cap"]} 和累计余额共同约束。')
    return txt


def advice(m):
    """Generate the only accepted quantitative fields when metrics are supplied."""
    r=compute(m)
    b=dict(cost_limit=f'{m["max_cac"]} × {m["close_rate"]} = {r["cost_limit"]} {r["currency"]}',
           loss_cap="未提供累计限额，先确认再测试", delay="等业务方设定的归因窗口结束",
           minimum="根据历史波动确定最低可比样本",pass_if="成本低于上限且合格质量稳定",
           wait_if="归因未满或未达到可比样本量",pause_if="触及累计上限即暂停新增支出并复核")
    if "spend" in m:
        b.update(loss_cap=f'累计支出不得超过 {m["spend_cap"]} {m["currency"]}',
                 minimum=f'最低可比样本 {m["min_leads"]} 条合格线索')
    scale=dict(increase=WHY[r["reason"]],fatigue="频次升高时同步检查有效点击、合格率与成本",
               rollback="质量恶化或成本超限时回到上次可控预算，触及累计上限则暂停")
    if r["next_daily"]:
        scale["increase"]+=f'，新日预算不超过 {r["next_daily"]} {r["currency"]}'
    if m["basis"]=="example":
        for section in (b,scale):
            for name in section:
                section[name]="假设算例 · "+section[name]
    return dict(budget=b,scale=scale)


def template(metrics):
    if metrics is not None:
        return advice(metrics)
    return {"budget":{"cost_limit":"可承受获客成本 × 成熟合格线索成交率"}}


def validate(data, m, *, light=False):
    errors=[]
    for key,section in data.items():
        if key in ("budget","scale") or not isinstance(section,dict):
            continue
        for field,value in section.items():
            text=unicodedata.normalize("NFKC",str(value))
            if re.search(r"\d\s*(?:%|元)?\s*[=＝]|(?:立即|直接|无条件)(?:放量|加预算)|(?:加预算|放量|止损|日预算).{0,6}\d",text):
                errors.append(f"advice.{key}.{field} 请将数值运算交给 --metrics，不能直接指定放量")
    if light:
        return errors
    if m is not None:
        for k,expected in advice(m).items():
            actual=data.get(k,{})
            for field in sorted(set(expected)|set(actual)):
                if field not in expected or actual.get(field)!=expected[field]:
                    errors.append(f"advice.{k}.{field} 与输入复算不一致，请恢复自动生成字段")
        return errors
    cost=data.get("budget",{}).get("cost_limit","")
    if (not isinstance(cost,str) or not re.search(r"×|\*|乘以|times|multiplicad",cost,re.I)
            or not re.search(r"成本|获客|CAC|cost|coste",cost,re.I)
            or not re.search(r"成交率|转化率|成单率|rate|tasa",cost,re.I)):
        errors.append("advice.budget.cost_limit 成本上限缺少金额或计算公式，缺数据时用每单可承受获客成本 × 成熟合格线索成交率")
    for k in ("budget","scale"):
        for field,v in data.get(k,{}).items():
            text=unicodedata.normalize("NFKC",str(v))
            if re.search(r"\d|[%‰=]|[零〇一二三四五六七八九十百千万两]+(?:元|块|美元|条|天|倍|成)|百分之|立即(?:放量|加预算)",text):
                errors.append(f"advice.{k}.{field} 数字预算、止损与放量请用 --metrics 复算，缺数据时只写条件和公式")
    return errors
