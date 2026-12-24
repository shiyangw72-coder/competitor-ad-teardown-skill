"""Actionable media-buying plan, country strategy, unit-economics budget & video script blueprints.

Strictly Python stdlib only. Zero fabricated ROI/ROAS/spend claims.
All inferences derive from observable proxy signals (longevity, variant stacking, official reach, CTA)
and operator-supplied assumptions (AOV, gross margin), clearly labeled as test recommendations.
All HTML output escapes untrusted ad text and loads zero external scripts, styles, fonts, or images.
"""
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_DOWN
import html
from pathlib import Path

import handoff
import insights
import normalize_ads as n
import research

RELATED_MARKETS = {
    "US": (("CA", "英语同语系，客群偏好相近，可作低成本试水"), ("AU", "英语电商成熟，注意季节与南北半球反季"), ("GB", "英语市场，注意英镑定价与拼写本地化")),
    "GB": (("IE", "邻近英语市场，物流与文化相近"), ("AU", "英语市场，注意反季选品"), ("CA", "英语市场，注意运费与税务")),
    "DE": (("AT", "德语同语系，合规与文案可直接迁移测试"), ("CH", "德语区高客单备选，注意非欧盟关税与法/意语")),
    "FR": (("BE", "法语区邻近市场，可作小预算扩量测试"), ("CH", "法语区高客单备选，注意关税"), ("CA", "魁北克法语市场，注意加元与文案本地化")),
    "ES": (("MX", "西语同语系，注意拉美口吻与支付习惯本地化"), ("CO", "西语新兴市场，需重测客单价")),
    "BR": (("PT", "葡语同语系，必须把 PT-BR 改写为 PT-PT 再测"),),
    "MX": (("CO", "西语拉美相邻市场"), ("CL", "西语拉美高电商渗透市场"), ("ES", "欧洲西语市场，需按欧元重构定价")),
    "IT": (("CH", "意语区高客单备选"),),
    "NL": (("BE", "荷语区邻近市场，可做小预算迁移测试"),),
}

VERTICAL_SCRIPTS = {
    "digital_course_saas": {
        "材质工艺": dict(
            hook="前 3 秒屏幕录屏展示课程模块/工具工作台界面，字幕点出一个具体方法差异（严禁照抄竞品原句）",
            demo="3–12 秒快剪实操流程：输入 → 步骤拆解 → 成品输出/练习结果，体现课程或软件上手门槛低",
            proof="12–20 秒展示可核验的课程大纲目录、配套模板/练习截图或公开试听片段（禁虚构收入/就业保证）",
            cta="20–25 秒自然收口：引导进入页面查看课程大纲与试学入口（不写未证实的限额或涨价倒计时）",
            variable="界面实操开场 vs 讲师口播痛点开场",
        ),
        "场景痛点": dict(
            hook="前 3 秒口播或字幕直戳学习/效率卡点（如零基础不知道从哪学起、重复操作耗时）",
            demo="3–12 秒切入录屏演示，展示按步骤跟做后从卡顿到跑通一个最小任务的对比",
            proof="12–20 秒列出 2 个具体适用场景与交付物（如课表节数、可下载模板或支持答疑方式）",
            cta="20–25 秒引导点击查看完整学习路径与免费试看说明",
            variable="卡点痛点开场 vs 结果演示先导开场",
        ),
        "疑问钩子": dict(
            hook="前 3 秒真人出镜或画外音抛一个学员最常纠结的问题（如“零基础到底能不能跟上？”）",
            demo="3–12 秒用课程节奏拆解图 + 1 段真实实操录屏正面解答学习门槛与时间安排",
            proof="12–20 秒说明答疑机制、回放有效期或试用边界（严格按本方真实规则表述）",
            cta="20–25 秒引导点击了解报名条件与课程详情",
            variable="问句角度（零基础焦虑 vs 时间投入焦虑）",
        ),
        "促销优惠": dict(
            hook="前 3 秒展示本方已核实的课程权益组合/早鸟试学包清单（未确认绝不写数字折扣或返现）",
            demo="3–12 秒快速浏览核心模块与附赠学习资料，强调学习效率价值",
            proof="12–20 秒展示真实课表结构与工具演示画面，避免纯喊口号",
            cta="20–25 秒引导点击了解当期活动说明（须先核实真实有效）",
            variable="权益清单表达 vs 单核心模块演示",
        ),
        "节日礼赠": dict(
            hook="前 3 秒切入换季/新年/开学自我提升节点，字幕点明“给自己的技能升级计划”",
            demo="3–12 秒展示 7 天/30 天学习计划表与一段实操画面，让目标显得可执行",
            proof="12–20 秒突出模块清晰、可利用碎片时间跟学的结构优势（禁虚构收益承诺）",
            cta="20–25 秒引导查看当期学习计划与课程目录",
            variable="时间节点切入 vs 长期能力切入",
        ),
        "直白卖点": dict(
            hook="前 3 秒直接亮出课程/工具核心主题与适用人群，字幕一句说清“教什么 + 给谁用”",
            demo="3–12 秒 3 个短画面连切：模块结构 / 真实录屏操作 / 产出示例",
            proof="12–20 秒展示学习时长、语言版本与支持设备等可核验信息，降低报名顾虑",
            cta="20–25 秒清晰引导点击了解课程详情或申请试用",
            variable="首屏大字承诺句式与录屏节奏",
        ),
    },
    "physical_apparel": {
        "材质工艺": dict(
            hook="前 3 秒近景展示面料垂坠感、走线与领口/袖口细节（严禁照抄竞品原句），字幕点出穿着体感",
            demo="3–12 秒真人试穿走动展示版型活动度、腰线比例与多角度上身效果",
            proof="12–20 秒补充可核验细节（尺码范围、面料成分标牌、洗护说明或自然光实拍，禁虚构产地认证）",
            cta="20–25 秒引导进入详情页查看尺码表与配色库存",
            variable="面料垂坠特写开场 vs 整身试穿走动开场",
        ),
        "场景痛点": dict(
            hook="前 3 秒直拍“早起不知穿什么/换季显臃肿/场合不合适”的真实穿搭困扰",
            demo="3–12 秒同机位换装对比，展现上身后利落度与显瘦比例",
            proof="12–20 秒快切 2–3 个高频穿搭场合（通勤/约会/周末出街）证明一衣多穿",
            cta="20–25 秒引导点击查看完整版型与多场合搭配",
            variable="换装痛点开场 vs 成品穿搭先导开场",
        ),
        "疑问钩子": dict(
            hook="前 3 秒模特出镜或画外音抛买家顾虑（如“小个子/梨形身材能驾驭吗？”）",
            demo="3–12 秒用真实身高体重参考对比上身效果，演示不同搭配方式",
            proof="12–20 秒特写腰节、口袋、拉链、防走光或内衬细节，直接回应顾虑",
            cta="20–25 秒引导点击查看尺码建议与实拍细节",
            variable="身材焦虑问法 vs 场合搭配问法",
        ),
        "促销优惠": dict(
            hook="前 3 秒展示当季胶囊系列/多色搭配组（仅引用本方已确认的真实活动，未确认绝不写数字折扣）",
            demo="3–12 秒快速轮播主推款上身动态与核心色系切换",
            proof="12–20 秒补充自然光面料特写与退换规则说明，稳住品质感",
            cta="20–25 秒引导查看当期活动款与尺码",
            variable="多色轮播表达 vs 单爆款精讲表达",
        ),
        "节日礼赠": dict(
            hook="前 3 秒切入聚会/婚礼宾客/节日出行氛围，字幕点明场合亮点",
            demo="3–12 秒展示走动转身时的裙摆/廓形动态与配饰搭法",
            proof="12–20 秒强调耐穿不过季、方便收纳打理的实穿理由（禁虚构送达时效承诺）",
            cta="20–25 秒引导查看节日场合系列与配色",
            variable="聚会氛围开场 vs 实穿百搭开场",
        ),
        "直白卖点": dict(
            hook="前 3 秒模特全身 C 位定格 + 半秒动态转身，字幕说清“品类 + 版型卖点”",
            demo="3–12 秒 3 镜头快切：全身比例 / 面料近景 / 细节亮点",
            proof="12–20 秒给出可核验的身高参考、面料与尺码区间，降低退货犹豫",
            cta="20–25 秒清晰引导点击了解尺码与配色",
            variable="动态走秀节奏 vs 静态穿搭展示",
        ),
    },
    "physical_home": {
        "材质工艺": dict(
            hook="前 3 秒微距特写编织纹理、收边结构与自然光泽（严禁照抄竞品原句），字幕点出工艺耐用点",
            demo="3–12 秒双手按压回弹/提手承重实测/装入真实日用品的容量演示",
            proof="12–20 秒补充尺寸参照、底脚/内衬做工特写与真实使用环境实拍（禁虚构认证与销量）",
            cta="20–25 秒引导查看尺寸规格、套装搭配与适配空间",
            variable="编织微距开场 vs 居家摆放全景开场",
        ),
        "场景痛点": dict(
            hook="前 3 秒直拍玄关/洗衣区/台面杂乱的真实痛点画面，字幕一句点破困扰",
            demo="3–12 秒同机位 before/after：把散落物品收纳进筐后瞬间整洁的对比",
            proof="12–20 秒连切客厅/卧室/浴室等 2–3 个房间复用画面，证明容量实用不吃灰",
            cta="20–25 秒引导查看多尺寸组合与摆放建议",
            variable="杂乱对比开场 vs 整洁空间先导开场",
        ),
        "疑问钩子": dict(
            hook="前 3 秒画外音问买家最关心的现实问题（如“这么大能放几条毛毯？会变形吗？”）",
            demo="3–12 秒实地把毛毯/衣物/玩具一件件塞入，同时展示拎起后的结构稳固度",
            proof="12–20 秒给出现实尺寸标尺或对比常见家具高度，并说明日常清洁方法",
            cta="20–25 秒引导点击查看完整尺寸图与场景搭配",
            variable="容量测试问法 vs 耐用易打理问法",
        ),
        "促销优惠": dict(
            hook="前 3 秒展示大小套组整齐叠放/组合陈列感（仅引用本方真实活动，未确认绝不写数字折扣）",
            demo="3–12 秒快速演示大/中/小号各自装什么、如何套叠省空间",
            proof="12–20 秒特写收边与提手做工，强化“买一套能用很久”的价值感",
            cta="20–25 秒引导查看当期组合方案与规格",
            variable="套组性价比表达 vs 单品精致度表达",
        ),
        "节日礼赠": dict(
            hook="前 3 秒营造乔迁/节日家居布置氛围，字幕点明“实用又耐看的居家好礼”",
            demo="3–12 秒演示装入小物品作为礼篮或装饰角落的自然光画面",
            proof="12–20 秒突出材质耐看、日常高频使用的礼赠理由（禁虚构送达时效承诺）",
            cta="20–25 秒引导查看节日礼赠尺寸与搭配",
            variable="乔迁送礼切入 vs 居家换新切入",
        ),
        "直白卖点": dict(
            hook="前 3 秒把产品放在采光最好的居家 C 位，字幕一句说清“是什么 + 放哪用”",
            demo="3–12 秒 3 短镜头连切：全景摆放 / 编织细节 / 装入物品过程",
            proof="12–20 秒用双手抱持或家具参照给出直观比例感，减少尺寸误判",
            cta="20–25 秒清晰引导点击查看尺寸与款式",
            variable="自然光暖调 vs 干净白底特写",
        ),
    },
    "b2b_industrial": {
        "材质工艺": dict(
            hook="前 3 秒产线/车间实拍或核心部件精密特写（严禁照抄竞品原句），字幕点出关键工艺标准",
            demo="3–12 秒连续展示关键加工步骤、质检卡尺测量或运行测试画面",
            proof="12–20 秒列出可核验的产能、MOQ、定制项或真实出货打包实拍（禁虚构认证与出口额）",
            cta="20–25 秒引导采购方点击获取规格表或申请拿样",
            variable="车间产线开场 vs 成品性能实测开场",
        ),
        "场景痛点": dict(
            hook="前 3 秒直点采购/运营常见痛点（交期不稳、良率波动、小批难定制）",
            demo="3–12 秒用流程镜头展示我方如何完成打样、品控留档与标准化包装出货",
            proof="12–20 秒列出 2 个可核验配合条件（最小起订量、样品周期范围、沟通语言）",
            cta="20–25 秒引导点击提交询盘需求获取报价参考",
            variable="采购痛点开场 vs 交付能力先导开场",
        ),
        "疑问钩子": dict(
            hook="前 3 秒业务代表出镜抛买家高频问题（如“支持 OEM 贴牌和小单试采吗？”）",
            demo="3–12 秒配合样品墙与车间画面，逐条给出清晰答复（MOQ/包装/检测流程）",
            proof="12–20 秒展示质检记录表样张、防震出口包装细节与售后响应说明",
            cta="20–25 秒引导点击预约沟通或申请寄样",
            variable="起订量疑问 vs 品质一致性疑问",
        ),
        "促销优惠": dict(
            hook="前 3 秒展示当期可核实的试单/样品支持政策（未确认绝不写具体免单或返点数字）",
            demo="3–12 秒快剪主力 SKU 参数差异与批量包装规格",
            proof="12–20 秒补充品控抽检与装箱实拍，体现正规工厂交付能力",
            cta="20–25 秒引导点击联系业务核对当期打样与阶梯报价",
            variable="试单政策切入 vs 阶梯供货能力切入",
        ),
        "节日礼赠": dict(
            hook="前 3 秒切入旺季备货节点提醒，字幕点明“提前锁定产线排期更稳妥”",
            demo="3–12 秒展示批量成品整柜/托盘打包流程与检验环节",
            proof="12–20 秒强调常规备货周期与标准件供应稳定性（禁承诺不可控船期）",
            cta="20–25 秒引导点击提前核对规格与排期",
            variable="旺季备货提醒 vs 常规补货效率",
        ),
        "直白卖点": dict(
            hook="前 3 秒工厂全景/核心产品 C 位展示，字幕直写“产品 + 核心参数 + 合作模式”",
            demo="3–12 秒 3 镜头连切：设备/产品外观 / 关键结构 / 质检测试",
            proof="12–20 秒标清 MOQ、支持定制范围与样品流程，过滤低意向询盘",
            cta="20–25 秒清晰引导点击获取完整参数册与报价单",
            variable="参数直给节奏 vs 工厂实力背书节奏",
        ),
    },
    "general_ecommerce": {
        "材质工艺": dict(
            hook="前 3 秒特写微距镜头展示产品核心质感/细节（严禁照抄竞品原句），字幕抛出一个差异点",
            demo="3–12 秒展示真实使用/上手过程与结构细节，对比普通款与本品的体验差异",
            proof="12–20 秒补充可核验的细节证据（尺寸/做工特写/真实实拍反馈，禁虚构认证与销量）",
            cta="20–25 秒自然收口：引导进入详情页查看规格与款式（不写未证实折扣或库存稀缺）",
            variable="细节微距特写开场 vs 使用场景开场",
        ),
        "场景痛点": dict(
            hook="前 3 秒直拍日常困扰的真实场景，字幕用一句白话点破问题",
            demo="3–12 秒同一机位切换“使用本品后”的直观改善效果，突出便利度",
            proof="12–20 秒连续展示 2 个日常高频使用场景，证明实用性",
            cta="20–25 秒引导查看完整款式与适配场景",
            variable="痛点对比开场 vs 效果先导开场",
        ),
        "疑问钩子": dict(
            hook="前 3 秒真人出镜或画外音抛一个买家真实会纠结的问题（如“怎么选不踩雷？”）",
            demo="3–12 秒用实拍逐一演示解答：从尺寸比例、核心功能到实际效果",
            proof="12–20 秒展示最容易被担心的 1 个顾虑如何被解决",
            cta="20–25 秒引导点击查看选购指南与款式",
            variable="痛点问法 vs 选择焦虑问法",
        ),
        "促销优惠": dict(
            hook="前 3 秒展示多件组合/套装感与价值锚点（仅引用本方已确认真实优惠，未确认绝不写数字折扣）",
            demo="3–12 秒快速过一遍核心卖点与搭配清单",
            proof="12–20 秒展示细节品质与开箱完整度，避免廉价感",
            cta="20–25 秒引导点击了解本方当期活动详情（须先核实真实有效）",
            variable="价值套装表达 vs 单品卖点表达",
        ),
        "节日礼赠": dict(
            hook="前 3 秒营造拆礼/送礼氛围，字幕点明送给谁或什么场合最稳妥（仅应季节点使用）",
            demo="3–12 秒演示开箱质感、包装细节与实际使用画面",
            proof="12–20 秒突出耐看/实用的礼赠理由（禁虚构送达时效承诺）",
            cta="20–25 秒引导查看礼赠款与规格选项",
            variable="送礼对象切入 vs 自我犒劳切入",
        ),
        "直白卖点": dict(
            hook="前 3 秒直接把产品放在清晰 C 位，字幕一句说清“是什么 + 谁需要”",
            demo="3–12 秒 3 个短镜头连切核心特性（外观 / 细节 / 实际使用态）",
            proof="12–20 秒用真实比例参照降低买家下单犹豫",
            cta="20–25 秒清晰引导点击了解详情",
            variable="画面节奏与首屏字幕表述",
        ),
    },
}

SCRIPT_TEMPLATES = VERTICAL_SCRIPTS["general_ecommerce"]

PLATFORM_PLAYBOOKS = {
    "facebook": dict(
        label="Meta（Facebook / Instagram）",
        creative_spec="主力 9:16 Reels（20–25 秒）+ 1 张 4:5/1:1 主卖点静图作格式对照；前 3 秒静音也能靠大字字幕看懂。",
        testing_tip="建议用单变量测试分组（同一着陆页下测 3 条不同 Hook），等归因窗口跑满再判胜负，别频繁半天改预算。",
        signal_note="若具备 EU/GB 官方曝光字段（`eu_total_reach`）或 `90d+` 长跑样本，优先对标其结构而非抄原句。",
    ),
    "tiktok": dict(
        label="TikTok",
        creative_spec="强原生 UGC 竖屏 9:16（15–25 秒），口播节奏偏快，前 2 秒必须给动作/对比/反差。",
        testing_tip="避免精修硬广画风；优先测“手机实拍 + 自然光线 + 口语字幕”的 3 种开头，保留完整 CTA 尾帧。",
        signal_note="注意 `top_ads` 属官方公开创意榜单，不等于实时转化数据，需结合本方完播率与 2 秒/6 秒停留复核。",
    ),
    "snapchat": dict(
        label="Snapchat",
        creative_spec="全屏 9:16 竖屏（10–15 秒更紧凑），首帧直接抛视觉冲突或商品，减少缓慢铺垫。",
        testing_tip="EU-27 + TR 市场可免费调用免密钥官方公开 API 拿竞品历史参考；小预算先验 CTR 与着陆页加载速度。",
        signal_note="以单次国家曝光权重和广告形式（VIDEO / IMAGE）作辅助参考，切勿把历史曝光当作当下 ROI。",
    ),
}

COMPLIANCE_GUARD = "严禁照抄竞品原句；严禁虚构折扣、库存、送达时效、认证或效果保证；所有建议均为待验证测试方案。"


def _to_decimal(val, label):
    if val is None or isinstance(val, bool):
        raise ValueError(f"Invalid {label}")
    try:
        x = Decimal(str(val).strip())
    except (InvalidOperation, ValueError):
        raise ValueError(f"Invalid decimal for {label}: {val}") from None
    if not x.is_finite():
        raise ValueError(f"Non-finite decimal for {label}")
    return x


def _money(x):
    return format(x.quantize(Decimal("0.01"), rounding=ROUND_DOWN), "f")


def _build_tier(label_zh, creatives, mult, unit_profit, cc, daily_override=None, note=""):
    per_c = (unit_profit * mult).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
    total = (per_c * Decimal(creatives)).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
    if daily_override is not None:
        daily = daily_override
    else:
        daily = max(Decimal("20.00"), (total / Decimal("4")).quantize(Decimal("0.01"), rounding=ROUND_DOWN))
    days = int((total / daily).to_integral_value(rounding=ROUND_CEILING))
    days = max(3, min(14, days))
    return dict(
        label_zh=label_zh,
        currency=cc,
        creatives=creatives,
        multiplier=str(mult),
        per_creative_budget=_money(per_c),
        total_budget=_money(total),
        daily_budget=_money(daily),
        days=days,
        note=note,
    )


def _build_funnel_diagnostics(unit_profit, target_low, target_high, cc, goal_type):
    conv_word = "成交" if goal_type == "purchase" else "合格线索"
    return [
        dict(
            stage="1. 曝光 → 点击（Hook & CTR）",
            signal="前 3 秒停留率 / Thumb-stop 与链接点击率明显偏低",
            symptom="开场画面太平、字幕没说清对象或利益点，用户直接划走",
            action="优先只改前 3 秒画面与首句钩子（保住后面演示不动），重测 2–3 个角度",
        ),
        dict(
            stage="2. 点击 → 落地页加载（LPV Rate）",
            signal="广告后台点击不少，但站内真实到达数显著偏低",
            symptom="移动端打开慢、首屏弹窗遮挡或投放链接跳转异常",
            action="先排查首屏加载速度与链接一致性，修好再加预算",
        ),
        dict(
            stage="3. 落地页 → 加购/填表（意向率）",
            signal="到达充足，但加购率/开始填表率长期低迷",
            symptom="广告承诺与落地页首屏脱节、缺尺码/规格/价格透明说明",
            action="补齐核心规格参照、真实实拍细节与清晰行动按钮",
        ),
        dict(
            stage=f"4. 意向 → 有效{conv_word}（转化率）",
            signal="加购或发起结账正常，但最终支付/有效留资卡住",
            symptom="运费/税费突增、结账步骤过多、表单字段太长或信任感不足",
            action="核对总价透明度与退换/隐私说明；留资品类精简非必要字段",
        ),
        dict(
            stage="5. 利润与 CPA 纪律",
            signal=f"CPA 高于健康目标上限 {_money(target_high)} {cc} 或逼近保本线 {_money(unit_profit)} {cc}",
            symptom="素材疲劳、受众过窄或折扣侵蚀了实际毛利",
            action=f"健康目标保持在 {_money(target_low)}–{_money(target_high)} {cc}；触及止损线暂停排查而非盲目加价",
        ),
    ]


def compute_unit_budget(aov, margin, currency="USD", daily_budget=None, goal_type="purchase", *, low_sample=False):
    """Derive disciplined initial test budget from operator-supplied AOV and gross margin."""
    cc = str(currency or "USD").strip().upper()
    if len(cc) != 3 or not cc.isalpha():
        raise ValueError("currency must be a 3-letter ISO code (e.g. USD, GBP, EUR)")
    if goal_type not in ("purchase", "lead"):
        raise ValueError("goal_type must be purchase or lead")
    aov_d = _to_decimal(aov, "aov")
    margin_d = _to_decimal(margin, "margin")
    if aov_d <= 0:
        raise ValueError("aov must be > 0")
    if not (Decimal("0") < margin_d <= Decimal("1")):
        raise ValueError("margin must be a fraction in (0, 1], e.g. 0.55 for 55%")
    unit_profit = (aov_d * margin_d).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
    if unit_profit <= 0:
        raise ValueError("Derived unit_profit <= 0; check aov and margin")
    target_low = (unit_profit * Decimal("0.60")).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
    target_high = (unit_profit * Decimal("0.75")).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
    min_spend = unit_profit
    stop_loss = (unit_profit * Decimal("1.50")).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
    creatives = 1 if low_sample else 3
    total_test = (stop_loss * Decimal(creatives)).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
    daily_override = None
    if daily_budget is not None and str(daily_budget).strip() != "":
        daily_override = _to_decimal(daily_budget, "daily_budget").quantize(Decimal("0.01"), rounding=ROUND_DOWN)
        if daily_override <= 0:
            raise ValueError("daily_budget must be > 0")
        daily = daily_override
    else:
        daily = max(Decimal("20.00"), (total_test / Decimal("4")).quantize(Decimal("0.01"), rounding=ROUND_DOWN))
    days = int((total_test / daily).to_integral_value(rounding=ROUND_CEILING))
    days = max(3, min(7, days))

    tiers = dict(
        conservative=_build_tier(
            "保守试水档（2 条 × 1.0×保本 CPA）", 2, Decimal("1.00"), unit_profit, cc,
            daily_override=daily_override,
            note="适合首次进场或低预算验证点击与意向信号",
        ),
        standard=_build_tier(
            "标准验证档（3 条 × 1.5×保本 CPA）", 3, Decimal("1.50"), unit_profit, cc,
            daily_override=daily_override,
            note="推荐主力测试口径，覆盖主力/对比/空白 3 角度",
        ),
        scale_ready=_build_tier(
            "扩量预备档（5 条 × 1.5×保本 CPA）", 5, Decimal("1.50"), unit_profit, cc,
            daily_override=daily_override,
            note="仅在标准档已跑出达标素材与稳定转化后再启用",
        ),
    )
    funnel_diagnostics = _build_funnel_diagnostics(unit_profit, target_low, target_high, cc, goal_type)

    return dict(
        basis="operator_unit_economics_assumption",
        currency=cc,
        goal_type=goal_type,
        aov=_money(aov_d),
        margin=str(margin_d),
        unit_profit=_money(unit_profit),
        breakeven_cpa=_money(unit_profit),
        target_cpa_low=_money(target_low),
        target_cpa_high=_money(target_high),
        per_creative_min_spend=_money(min_spend),
        per_creative_stop_loss=_money(stop_loss),
        initial_test_creatives=creatives,
        suggested_total_test_budget=_money(total_test),
        suggested_daily_budget=_money(daily),
        suggested_test_days=days,
        tiers=tiers,
        funnel_diagnostics=funnel_diagnostics,
        scale_rule="连续达标且 CPA 低于目标区间上限、归因窗口已满后，每次仅小步上调 15%–20%；触及疲劳或成本回升立即回退",
        stop_rule=f"单条素材花满 {_money(stop_loss)} {cc}（1.5×保本 CPA）仍无有效{'成交' if goal_type=='purchase' else '合格线索'}，先停投排查首屏与着陆页",
        disclaimer="基于您输入的客单价与毛利率倒推的测试纪律参考，非保底收益承诺；实投须结合真实退款率、运费与平台归因窗口调整。",
    )


def _format_ref(winners, idx):
    if not winners:
        return "样本不足"
    w = winners[min(idx, len(winners) - 1)]
    pub = str(w.get("publisher") or "").strip()
    days_txt = f"{w['days']}d" if w.get("days") is not None else "日期未核"
    return f"R{w['num']} · {pub} · {days_txt}" if pub else f"R{w['num']} · {days_txt}"


def build_video_scripts(result, intel, inference):
    """Build 3 vertical-tailored short-video script skeletons (1 only when low_sample is True)."""
    vertical = intel.get("vertical") or "general_ecommerce"
    tpl_map = VERTICAL_SCRIPTS.get(vertical, VERTICAL_SCRIPTS["general_ecommerce"])
    suggested_kws = [item["word"] for item in (intel.get("top_keywords") or [])[:4]]
    winners = inference.get("ranked_winners") or []
    sustained = inference.get("sustained_hooks") or {}
    hook_dist = intel.get("hook_distribution") or {}
    ordered_hooks = list(dict.fromkeys(list(sustained.keys()) + list(hook_dist.keys())))
    primary_hook = ordered_hooks[0] if ordered_hooks else "直白卖点"
    if primary_hook not in tpl_map:
        primary_hook = "直白卖点"
    gap_angles = [g for g in (inference.get("gap_angles") or []) if g in tpl_map]
    if intel.get("low_sample"):
        tpl = tpl_map[primary_hook]
        return [dict(
            index=1,
            vertical=vertical,
            title=f"单例测试脚本：{primary_hook}方向",
            angle=primary_hook,
            reference_ref=_format_ref(winners, 0),
            suggested_keywords=suggested_kws,
            format_hint="9:16 竖屏短视频（18–25 秒），字幕大字清晰",
            hook_0_3s=tpl["hook"],
            demo_3_12s=tpl["demo"],
            proof_12_20s=tpl["proof"],
            cta_20_25s=tpl["cta"],
            test_variable=tpl["variable"],
            compliance_guard=COMPLIANCE_GUARD,
        )]
    chosen = [primary_hook]
    for h in ordered_hooks[1:]:
        if h in tpl_map and h not in chosen:
            chosen.append(h)
            break
    if len(chosen) < 2:
        for fallback in ("场景痛点", "材质工艺", "疑问钩子"):
            if fallback not in chosen:
                chosen.append(fallback)
                break
    gap = next((g for g in gap_angles if g not in chosen), None)
    if gap:
        chosen.append(gap)
    else:
        for fallback in ("疑问钩子", "场景痛点", "材质工艺", "节日礼赠"):
            if fallback not in chosen:
                chosen.append(fallback)
                break
    out = []
    roles = ("主力验证（对标长跑/高频代理信号）", "副线对比（差异化演示角度）", "空白切口（样本低占比/未打透角度）")
    for idx, angle in enumerate(chosen[:3], 1):
        tpl = tpl_map[angle]
        out.append(dict(
            index=idx,
            vertical=vertical,
            title=f"脚本 {idx}（{roles[idx - 1]}）：{angle}",
            angle=angle,
            reference_ref=_format_ref(winners, idx - 1),
            suggested_keywords=suggested_kws,
            format_hint="9:16 竖屏短视频（20–25 秒）+ 同步配 1 张主卖点静图作格式对照",
            hook_0_3s=tpl["hook"],
            demo_3_12s=tpl["demo"],
            proof_12_20s=tpl["proof"],
            cta_20_25s=tpl["cta"],
            test_variable=tpl["variable"],
            compliance_guard=COMPLIANCE_GUARD,
        ))
    return out


def build_ab_test_matrix(scripts, low_sample=False):
    """Create a disciplined single-variable A/B testing schedule aligned with script skeletons."""
    cap = 1 if low_sample else 3
    metrics = ("前 3 秒停留率 / Thumb-stop & CTR", "CTR → 加购/填表率", "完播率 & CPA / 有效转化成本")
    rows = []
    for idx, sc in enumerate(scripts[:cap], 1):
        rows.append(dict(
            round=f"测试组 {idx}",
            script_title=sc["title"],
            angle=sc["angle"],
            hypothesis=f"采用「{sc['angle']}」结构切入，测试是否比常规直白展示更易捕获目标买家注意。",
            variable=sc["test_variable"],
            control="同一着陆页、同一目标国家、同一受众与出价目标（单变量对照）",
            primary_metric=metrics[min(idx - 1, len(metrics) - 1)],
            stop_rule="未满最小观察花费或归因窗口不提前判死；超过止损线且无有效信号再停投。",
        ))
    return rows


def build_platform_playbooks(intel, country_strategy):
    by_plat = intel.get("by_platform") or {}
    present = []
    for p in ("facebook", "tiktok", "snapchat"):
        if by_plat.get(p):
            pb = dict(PLATFORM_PLAYBOOKS[p])
            pb["platform"] = p
            pb["sample_count"] = by_plat[p]
            present.append(pb)
    if not present:
        # Still offer a default Meta playbook as reference when platform key is custom/empty
        pb = dict(PLATFORM_PLAYBOOKS["facebook"])
        pb["platform"] = "facebook"
        pb["sample_count"] = 0
        present.append(pb)
    missing_notes = []
    for mp in (country_strategy.get("missing_platforms") or []):
        missing_notes.append(dict(
            platform=mp,
            note=f"本次样本未覆盖 {mp}（可能因公开接口受限或未补查，不代表该平台没有机会；如需评估建议另行补查）。",
        ))
    return dict(active=present, missing=missing_notes)


def build_country_strategy(result, intel, inference):
    cc = str(result.get("country") or "").upper()
    missing = list(result.get("missing") or [])
    by_plat = intel.get("by_platform") or {}
    reach_peers = sum(1 for r in (result.get("peers") or [])
                      if isinstance(r.get("eu_total_reach"), int) or isinstance(r.get("country_impressions"), int))
    related = [dict(country=c, note=note) for c, note in RELATED_MARKETS.get(cc, ())]
    if intel.get("low_sample"):
        density_note = "样本不足 3 条或不足 2 个独立发布者，暂不对竞争强度下结论；建议先在同一主市场补足样本。"
    elif intel["unique_publishers"] >= 5:
        density_note = f"主市场 {cc} 已确认 {intel['unique_publishers']} 个独立发布者、{intel['total_peers']} 条同行广告，属于可验证的活跃品类；首轮建议聚焦 {cc} 打磨素材。"
    else:
        density_note = f"主市场 {cc} 已确认 {intel['unique_publishers']} 个独立发布者、{intel['total_peers']} 条同行广告，建议先小预算验证再决定是否拓市场。"
    return dict(
        primary_market=cc,
        platform_distribution=by_plat,
        missing_platforms=missing,
        official_reach_sample_count=reach_peers,
        density_note=density_note,
        related_test_markets=related,
    )


def build_plan(result, relay_info=None, *, aov=None, margin=None, currency="USD", daily_budget=None, goal_type="purchase"):
    if (aov is None) != (margin is None):
        raise ValueError("Provide BOTH --aov and --margin together, or omit both for formula-only mode")
    intel = insights.analyze_peers(result, relay_info)
    inference = intel["proxy_inference"]
    budget_plan = (
        compute_unit_budget(aov, margin, currency=currency, daily_budget=daily_budget,
                            goal_type=goal_type, low_sample=intel["low_sample"])
        if aov is not None else None
    )
    scripts = build_video_scripts(result, intel, inference)
    ab_matrix = build_ab_test_matrix(scripts, low_sample=intel["low_sample"])
    country_strategy = build_country_strategy(result, intel, inference)
    platform_playbooks = build_platform_playbooks(intel, country_strategy)
    return dict(
        generated_at=date.today().isoformat(),
        country=result.get("country"),
        terms=result.get("terms") or [],
        vertical=intel.get("vertical"),
        vertical_label=intel.get("vertical_label"),
        funnel_type=inference["funnel_type"],
        intel=intel,
        proxy_inference=inference,
        country_strategy=country_strategy,
        platform_playbooks=platform_playbooks,
        video_scripts=scripts,
        ab_test_matrix=ab_matrix,
        budget_plan=budget_plan,
        compliance_note=insights.COMPLIANCE_NOTE,
    )


def render_markdown(plan_obj):
    intel = plan_obj["intel"]
    inf = plan_obj["proxy_inference"]
    cs = plan_obj["country_strategy"]
    bp = plan_obj["budget_plan"]
    pbs = plan_obj.get("platform_playbooks") or {}
    cc = str(plan_obj.get("country") or "")
    terms = " / ".join(str(t) for t in (plan_obj.get("terms") or []))
    funnel_cn = {
        "ecommerce_direct": "电商直购（CTA 偏 Shop Now / 立即购买）",
        "lead_gen": "留资/咨询（CTA 偏 Learn More / Contact Us）",
        "mixed_or_unknown": "混合或信号不足",
    }.get(inf["funnel_type"], "混合或信号不足")

    lines = [
        f"# 竞品效果反推与投流测试方案 · {n.md(cc)}",
        "",
        f"生成日：{plan_obj['generated_at']} · 关键词：{n.md(terms)} · 识别赛道：**{n.md(plan_obj.get('vertical_label') or '')}** · 已确认同行：{intel['total_peers']} 条（{intel['unique_publishers']} 个独立发布者）",
        "",
        f"> **重要声明**：{inf['inference_disclaimer']} {plan_obj['compliance_note']}",
        "",
        "## 一、去重透明度与变体聚簇",
        "",
        f"- {intel['dedupe_caveat']}",
    ]
    clusters = intel.get("variant_clusters") or []
    if clusters:
        for cl in clusters[:6]:
            kind_cn = "跨账号同文/近似" if cl["kind"] == "cross_account_clone" else "同品牌近似变体"
            pubs = "、".join(cl["publishers"][:4])
            idxs = ", ".join(f"R{i}" for i in cl["peer_indices"][:6])
            lines.append(f"- **{kind_cn}**（{cl['size']} 条：{idxs} · {n.md(pubs)} · Hook：{n.md(cl['representative_hook'])}）")
    else:
        lines.append("- 未检出跨账号同文或高度近似文本簇（仍建议人工复核视频/图片是否共用素材）。")

    if intel.get("top_keywords"):
        kws = "、".join(f"{item['word']}({item['count']})" for item in intel["top_keywords"][:12])
        lines.extend(["", f"- **高频卖点词**（按去重广告篇数统计，仅供参考语义方向）：{n.md(kws)}"])

    lines.extend([
        "",
        "## 二、基于公开代理信号的效果反推（非后台真实数据）",
        "",
        f"- **判断口径**：{funnel_cn}",
    ])
    if intel.get("low_sample_warning"):
        lines.append(f"- **低样本警示**：{intel['low_sample_warning']}")
    if inf.get("sustained_hooks"):
        sh = "、".join(f"{k} {v} 条" for k, v in inf["sustained_hooks"].items())
        lines.append(f"- **30天+ 持续存活广告的开篇 Hook**：{n.md(sh)}")
    if inf.get("gap_angles"):
        lines.append(f"- **低占比/空白切入角度（可作差异化首测）**：{n.md('、'.join(inf['gap_angles']))}")
    winners = inf.get("ranked_winners") or []
    if winners:
        lines.extend(["", "| 编号 | 广告主 | 平台 | Hook | 存活天数 | 代理分 | 信号依据 |", "|---:|---|---|---|---:|---:|---|"])
        for w in winners[:6]:
            days_txt = f"{w['days']}d" if w["days"] is not None else "-"
            sig_txt = "、".join(w["signals"]) if w["signals"] else "基础样本"
            lines.append(
                f"| R{w['num']} | {n.md(w['publisher'])} | {w['platform']} | {n.md(w['hook'])} | {days_txt} | {w['proxy_score']} | {n.md(sig_txt)} |"
            )

    lines.extend([
        "",
        "## 三、国家与平台投放打法建议",
        "",
        f"- **主验证市场**：{cs['primary_market']} — {cs['density_note']}",
        f"- **已覆盖平台分布**：" + ("、".join(f"{k}: {v} 条" for k, v in cs["platform_distribution"].items()) or "暂无"),
    ])
    if cs["missing_platforms"]:
        lines.append(f"- **当前缺口平台**：{', '.join(cs['missing_platforms'])}（样本缺失不代表无机会，如需评估须另行补查）")
    if cs["official_reach_sample_count"]:
        lines.append(f"- **官方曝光字段**：{cs['official_reach_sample_count']} 条含 EU/Snapchat 官方曝光值，可用于权重参考")
    if cs["related_test_markets"]:
        lines.append("- **后续拓市场备选**（须主市场跑通后小预算逐个验证，禁止直接照搬文案）：")
        for m in cs["related_test_markets"]:
            lines.append(f"  - **{m['country']}**：{m['note']}")
    if pbs.get("active"):
        lines.extend(["", "### 分平台执行要点"])
        for pb in pbs["active"]:
            lines.append(f"- **{pb['label']}**（{pb['sample_count']} 条样本）：{pb['creative_spec']} {pb['testing_tip']}")
        for mn in (pbs.get("missing") or []):
            lines.append(f"- **缺口说明（{mn['platform']}）**：{mn['note']}")

    lines.extend(["", "## 四、原创重构短视频分镜脚本骨架（借结构不抄原文）", ""])
    for sc in plan_obj["video_scripts"]:
        kw_txt = " / ".join(sc.get("suggested_keywords") or []) or "结合本方实拍卖点自拟"
        lines.extend([
            f"### {sc['title']}",
            f"- **参考证据**：{n.md(sc['reference_ref'])} · **建议格式**：{sc['format_hint']}",
            f"- **高频参考词（只借方向勿抄原句）**：{n.md(kw_txt)}",
            f"- **0–3s 视觉与钩子**：{sc['hook_0_3s']}",
            f"- **3–12s 核心演示**：{sc['demo_3_12s']}",
            f"- **12–20s 信任细节**：{sc['proof_12_20s']}",
            f"- **20–25s 行动引导**：{sc['cta_20_25s']}",
            f"- **本条测试变量**：{sc['test_variable']}",
            f"- **合规提示**：{sc['compliance_guard']}",
            "",
        ])

    ab_rows = plan_obj.get("ab_test_matrix") or []
    if ab_rows:
        lines.extend([
            "## 五、单变量 A/B 测试排期矩阵",
            "",
            "| 测试组 | 角度 | 核心变量 | 对照基准 | 主看指标 | 止损纪律 |",
            "|---|---|---|---|---|---|",
        ])
        for row in ab_rows:
            lines.append(
                f"| {row['round']} | {n.md(row['angle'])} | {n.md(row['variable'])} | {n.md(row['control'])} | {n.md(row['primary_metric'])} | {n.md(row['stop_rule'])} |"
            )
        lines.append("")

    lines.extend(["## 六、三档测试预算、止损与 5 段漏斗排查（推理建议，非保证）", ""])
    if bp:
        lines.extend([
            f"- **输入假设**：客单价 `{bp['aov']} {bp['currency']}` · 毛利率 `{bp['margin']}` · 目标类型 `{bp['goal_type']}`（{bp['basis']}）",
            f"- **单笔毛利 / 保本 CPA**：`{bp['breakeven_cpa']} {bp['currency']}`",
            f"- **健康目标 CPA 区间（保本 60%–75%）**：`{bp['target_cpa_low']} – {bp['target_cpa_high']} {bp['currency']}`",
            f"- **单条素材最小观察花费**：`{bp['per_creative_min_spend']} {bp['currency']}`（1.0× 保本 CPA）",
            f"- **单条素材止损线**：`{bp['per_creative_stop_loss']} {bp['currency']}`（1.5× 保本 CPA）",
            f"- **首轮测试规模**：`{bp['initial_test_creatives']}` 条素材 · 总测试预算参考 **`{bp['suggested_total_test_budget']} {bp['currency']}`** · 建议日预算 **`{bp['suggested_daily_budget']} {bp['currency']}`** × **`{bp['suggested_test_days']}` 天**",
            f"- **止损规则**：{bp['stop_rule']}",
            f"- **放量规则**：{bp['scale_rule']}",
            f"- **假设提醒**：{bp['disclaimer']}",
            "",
            "| 预算档位 | 素材数 | 单条上限 | 总预算参考 | 建议日预算 | 建议天数 | 适用场景 |",
            "|---|---:|---:|---:|---:|---:|---|",
        ])
        for t_key in ("conservative", "standard", "scale_ready"):
            t = bp["tiers"][t_key]
            lines.append(
                f"| {t['label_zh']} | {t['creatives']} | {t['per_creative_budget']} {t['currency']} | "
                f"{t['total_budget']} {t['currency']} | {t['daily_budget']} {t['currency']} | {t['days']}天 | {t['note']} |"
            )
        lines.extend([
            "",
            "### 5 段漏斗排查手册",
            "",
            "| 漏斗阶段 | 典型信号 | 可能原因 | 优先动作 |",
            "|---|---|---|---|",
        ])
        for fd in bp.get("funnel_diagnostics") or []:
            lines.append(f"| {fd['stage']} | {fd['signal']} | {fd['symptom']} | {fd['action']} |")
    else:
        lines.extend([
            "- 未提供客单价（`--aov`）与毛利率（`--margin`），**拒绝虚构具体金额**，仅提供计算口径：",
            "  - 保本 CPA = `客单价 × 毛利率`（或 `可承受获客成本 × 成熟合格线索成交率`）",
            "  - 健康目标 CPA = `保本 CPA × 60%–75%`",
            "  - 单条素材止损参考 = `保本 CPA × 1.5`",
            "- 三档预算参考口径：保守试水（`2 条 × 1.0×保本 CPA`）/ 标准验证（`3 条 × 1.5×保本 CPA`）/ 扩量预备（`5 条 × 1.5×保本 CPA`）。",
            "- 想直接算出具体美元/英镑/欧元三档预算与 5 段排查表，请运行：",
            "  ```sh",
            f"  python scripts/teardown.py plan-ad --lookup <本目录> --aov 45 --margin 0.55 --currency {'GBP' if cc=='GB' else 'EUR' if cc in ('DE','FR','ES','IT','NL') else 'USD'} --out <新方案目录>",
            "  ```",
        ])
    lines.append("")
    return "\n".join(lines)


def render_plan_html(plan_obj):
    """Self-contained offline HTML report for media-buying plans (zero external assets, strict escaping)."""
    intel = plan_obj["intel"]
    inf = plan_obj["proxy_inference"]
    cs = plan_obj["country_strategy"]
    bp = plan_obj["budget_plan"]
    pbs = plan_obj.get("platform_playbooks") or {}
    cc = html.escape(str(plan_obj.get("country") or ""))
    terms = html.escape(" / ".join(str(t) for t in (plan_obj.get("terms") or [])))
    v_label = html.escape(str(plan_obj.get("vertical_label") or ""))
    funnel_cn = {
        "ecommerce_direct": "电商直购",
        "lead_gen": "留资/咨询",
        "mixed_or_unknown": "混合/未知",
    }.get(inf["funnel_type"], "混合/未知")

    kw_html = ""
    if intel.get("top_keywords"):
        chips = "".join(
            f'<span class="chip">{html.escape(k["word"])} <em>({int(k["count"])})</em></span>'
            for k in intel["top_keywords"][:12]
        )
        kw_html = f'<div class="chips">{chips}</div>'

    winner_rows = "".join(
        "<tr>"
        f"<td>R{int(w['num'])}</td>"
        f"<td>{html.escape(w['publisher'])}</td>"
        f"<td>{html.escape(w['platform'])}</td>"
        f"<td>{html.escape(w['hook'])}</td>"
        f"<td>{str(w['days']) + 'd' if w['days'] is not None else '-'}</td>"
        f"<td><strong>{int(w['proxy_score'])}</strong></td>"
        f"<td>{html.escape('、'.join(w['signals']) or '基础样本')}</td>"
        "</tr>"
        for w in (inf.get("ranked_winners") or [])[:8]
    ) or '<tr><td colspan="7" class="muted">暂无样本</td></tr>'

    cluster_html = ""
    clusters = intel.get("variant_clusters") or []
    if clusters:
        items = []
        for cl in clusters[:6]:
            k_cn = "跨账号同文/近似" if cl["kind"] == "cross_account_clone" else "同品牌近似变体"
            pubs = html.escape("、".join(cl["publishers"][:4]))
            idxs = html.escape(", ".join(f"R{i}" for i in cl["peer_indices"][:6]))
            items.append(f'<li><strong>{k_cn}</strong>（{int(cl["size"])} 条：{idxs} · {pubs}）</li>')
        cluster_html = '<ul class="list">' + "".join(items) + "</ul>"
    else:
        cluster_html = '<p class="muted">未检出跨账号同文或高度近似文本簇（仍建议人工复核图片/视频画面）。</p>'

    if bp:
        tier_cards = []
        cls_map = {"conservative": "tier", "standard": "tier tier-main", "scale_ready": "tier"}
        for key in ("conservative", "standard", "scale_ready"):
            t = bp["tiers"][key]
            tier_cards.append(
                f'<div class="{cls_map[key]}">'
                f'<div class="tier-name">{html.escape(t["label_zh"])}</div>'
                f'<div class="tier-val">{html.escape(t["total_budget"])} {html.escape(t["currency"])}</div>'
                f'<div class="tier-meta">{int(t["creatives"])} 条素材 · 单条 {html.escape(t["per_creative_budget"])} {html.escape(t["currency"])}</div>'
                f'<div class="tier-meta">日预算 {html.escape(t["daily_budget"])} {html.escape(t["currency"])} × {int(t["days"])} 天</div>'
                f'<div class="tier-note">{html.escape(t["note"])}</div>'
                '</div>'
            )
        diag_rows = "".join(
            "<tr>"
            f"<td><strong>{html.escape(fd['stage'])}</strong></td>"
            f"<td>{html.escape(fd['signal'])}</td>"
            f"<td>{html.escape(fd['symptom'])}</td>"
            f"<td>{html.escape(fd['action'])}</td>"
            "</tr>"
            for fd in (bp.get("funnel_diagnostics") or [])
        )
        budget_html = (
            f'<div class="sub" style="margin-bottom:10px">输入假设：客单价 <strong>{html.escape(bp["aov"])} {html.escape(bp["currency"])}</strong>'
            f' · 毛利率 <strong>{html.escape(bp["margin"])}</strong> · 保本 CPA <strong>{html.escape(bp["breakeven_cpa"])} {html.escape(bp["currency"])}</strong>'
            f' · 健康目标 <strong>{html.escape(bp["target_cpa_low"])}–{html.escape(bp["target_cpa_high"])} {html.escape(bp["currency"])}</strong></div>'
            '<div class="tiers">' + "".join(tier_cards) + '</div>'
            f'<div class="notice">{html.escape(bp["stop_rule"])}<br>{html.escape(bp["scale_rule"])}<br>{html.escape(bp["disclaimer"])}</div>'
            '<h3 style="margin:18px 0 8px;font-size:15px">5 段漏斗排查手册</h3>'
            '<div class="table-wrap"><table><thead><tr><th>漏斗阶段</th><th>典型信号</th><th>可能原因</th><th>优先动作</th></tr></thead>'
            f'<tbody>{diag_rows}</tbody></table></div>'
        )
    else:
        cmd_cc = "GBP" if str(plan_obj.get("country") or "").upper() == "GB" else (
            "EUR" if str(plan_obj.get("country") or "").upper() in ("DE", "FR", "ES", "IT", "NL") else "USD"
        )
        budget_html = (
            '<div class="warn">未提供客单价（--aov）与毛利率（--margin），<strong>拒绝虚构具体金额</strong>，仅展示计算公式：</div>'
            '<ul class="list">'
            '<li>保本 CPA = 客单价 × 毛利率</li>'
            '<li>健康目标 CPA = 保本 CPA × 60%–75%</li>'
            '<li>保守试水档：2 条 × 1.0×保本 CPA / 标准验证档：3 条 × 1.5×保本 CPA / 扩量预备档：5 条 × 1.5×保本 CPA</li>'
            '</ul>'
            f'<pre class="cmd">python scripts/teardown.py plan-ad --lookup &lt;本目录&gt; --aov 45 --margin 0.55 --currency {cmd_cc} --out &lt;新方案目录&gt;</pre>'
        )

    ab_rows_html = "".join(
        "<tr>"
        f"<td><strong>{html.escape(r['round'])}</strong></td>"
        f"<td>{html.escape(r['angle'])}</td>"
        f"<td>{html.escape(r['variable'])}</td>"
        f"<td>{html.escape(r['control'])}</td>"
        f"<td>{html.escape(r['primary_metric'])}</td>"
        f"<td>{html.escape(r['stop_rule'])}</td>"
        "</tr>"
        for r in (plan_obj.get("ab_test_matrix") or [])
    )

    pb_cards = "".join(
        '<div class="pb-card">'
        f'<div class="pb-head"><strong>{html.escape(pb["label"])}</strong><span class="chip">{int(pb["sample_count"])} 条样本</span></div>'
        f'<p>{html.escape(pb["creative_spec"])}</p>'
        f'<p class="muted">{html.escape(pb["testing_tip"])}</p>'
        f'<p class="muted">{html.escape(pb["signal_note"])}</p>'
        '</div>'
        for pb in (pbs.get("active") or [])
    )
    missing_pb_html = "".join(
        f'<div class="warn" style="margin-top:8px">{html.escape(mn["note"])}</div>'
        for mn in (pbs.get("missing") or [])
    )

    script_cards = []
    md_bundle_lines = [f"# {plan_obj.get('country') or ''} 短视频分镜脚本骨架（{plan_obj.get('vertical_label') or ''}）", ""]
    for sc in (plan_obj.get("video_scripts") or []):
        kw_s = " / ".join(sc.get("suggested_keywords") or []) or "结合本方卖点自拟"
        script_cards.append(
            '<article class="script-card">'
            f'<div class="sc-head"><strong>{html.escape(sc["title"])}</strong><span class="chip">{html.escape(sc["reference_ref"])}</span></div>'
            f'<div class="sub" style="margin-bottom:8px">格式：{html.escape(sc["format_hint"])} · 高频参考词：{html.escape(kw_s)}</div>'
            '<dl class="beats">'
            f'<dt>0–3s 钩子</dt><dd>{html.escape(sc["hook_0_3s"])}</dd>'
            f'<dt>3–12s 演示</dt><dd>{html.escape(sc["demo_3_12s"])}</dd>'
            f'<dt>12–20s 信任</dt><dd>{html.escape(sc["proof_12_20s"])}</dd>'
            f'<dt>20–25s 引导</dt><dd>{html.escape(sc["cta_20_25s"])}</dd>'
            f'<dt>测试变量</dt><dd>{html.escape(sc["test_variable"])}</dd>'
            '</dl>'
            f'<div class="sc-guard">{html.escape(sc["compliance_guard"])}</div>'
            '</article>'
        )
        md_bundle_lines.extend([
            f"## {sc['title']}",
            f"- 参考证据：{sc['reference_ref']}",
            f"- 0–3s：{sc['hook_0_3s']}",
            f"- 3–12s：{sc['demo_3_12s']}",
            f"- 12–20s：{sc['proof_12_20s']}",
            f"- 20–25s：{sc['cta_20_25s']}",
            f"- 测试变量：{sc['test_variable']}",
            "",
        ])
    raw_md_escaped = html.escape("\n".join(md_bundle_lines))

    related_html = "".join(
        f'<li><strong>{html.escape(m["country"])}</strong>：{html.escape(m["note"])}</li>'
        for m in (cs.get("related_test_markets") or [])
    )
    low_warn = (
        f'<div class="warn">{html.escape(intel["low_sample_warning"])}</div>'
        if intel.get("low_sample_warning") else ""
    )

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>投流反推与测试方案 · {cc}</title>
<style>
:root{{--bg:#f4f6fb;--card:#fff;--ink:#17202e;--muted:#5e6c84;--line:#e2e8f0;--accent:#2563eb;--ok:#0f766e;--warn:#b45309}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--ink);font:14px/1.58 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}}
.wrap{{max-width:1100px;margin:0 auto;padding:24px 18px 60px}}
header{{display:flex;justify-content:space-between;align-items:flex-end;flex-wrap:wrap;gap:12px;margin-bottom:16px}}
h1{{margin:0;font-size:22px}}
h2{{margin:0 0 12px;font-size:16px}}
.sub{{color:var(--muted);font-size:13px}}
.badge-rule{{background:#eff6ff;color:#1d4ed8;border:1px solid #bfdbfe;padding:6px 10px;border-radius:8px;font-size:12px}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin-bottom:16px}}
.kpi{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px}}
.kpi .label{{color:var(--muted);font-size:12px}}
.kpi .num{{font-size:22px;font-weight:700;margin-top:4px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;margin-bottom:16px}}
.warn{{background:#fffbeb;border:1px solid #fcd34d;color:#92400e;padding:10px 12px;border-radius:8px;margin-bottom:12px;font-size:13px}}
.notice{{background:#fff7ed;border:1px solid #fdba74;color:#9a3412;padding:10px 12px;border-radius:8px;margin-top:12px;font-size:13px}}
.chips{{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}}
.chip{{display:inline-block;padding:2px 9px;border-radius:99px;font-size:12px;background:#f1f5f9;color:#334155;border:1px solid #e2e8f0}}
.chip em{{font-style:normal;opacity:.7}}
.table-wrap{{overflow-x:auto}}
table{{width:100%;border-collapse:collapse;font-size:13px}}
th,td{{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top}}
th{{color:var(--muted);font-weight:600}}
.tiers{{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:12px}}
.tier{{border:1px solid var(--line);border-radius:10px;padding:14px;background:#f8fafc}}
.tier-main{{border-color:#93c5fd;background:#eff6ff}}
.tier-name{{font-size:12px;color:var(--muted);font-weight:600}}
.tier-val{{font-size:24px;font-weight:700;margin:6px 0}}
.tier-meta{{font-size:12px;color:var(--ink)}}
.tier-note{{font-size:12px;color:var(--muted);margin-top:6px}}
.pbs{{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px}}
.pb-card{{border:1px solid var(--line);border-radius:10px;padding:12px;background:#fcfdff}}
.pb-head{{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px}}
.script-head{{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px}}
.btn{{padding:7px 12px;border:1px solid #bfdbfe;background:#eff6ff;color:var(--accent);border-radius:8px;cursor:pointer;font-weight:600;font-size:13px}}
.btn:hover{{background:#dbeafe}}
.script-card{{border:1px solid var(--line);border-radius:10px;padding:14px;margin-bottom:12px;background:#fcfdff}}
.sc-head{{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:4px}}
.beats{{display:grid;grid-template-columns:100px 1fr;gap:6px 12px;margin:8px 0}}
.beats dt{{color:var(--muted);font-weight:600;font-size:12px}}
.beats dd{{margin:0;font-size:13px}}
.sc-guard{{font-size:12px;color:#92400e;background:#fffbeb;border-radius:6px;padding:6px 8px;margin-top:8px}}
.list{{margin:6px 0 0;padding-left:18px}}
.cmd{{background:#0f172a;color:#e2e8f0;padding:10px 12px;border-radius:8px;overflow-x:auto;font-size:12px}}
.muted{{color:var(--muted);font-size:12px}}
footer{{color:var(--muted);font-size:12px;text-align:center;margin-top:24px}}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>竞品效果反推与投流测试方案 · {cc}</h1>
      <div class="sub">关键词：{terms} · 生成日：{html.escape(str(plan_obj.get("generated_at") or ""))} · 离线生成（零外部资源加载）</div>
    </div>
    <div class="badge-rule">{html.escape(plan_obj["compliance_note"])}</div>
  </header>
  {low_warn}
  <section class="kpis">
    <div class="kpi"><div class="label">识别赛道类型</div><div class="num">{v_label}</div></div>
    <div class="kpi"><div class="label">确认同行 / 独立发布者</div><div class="num">{intel["total_peers"]} / {intel["unique_publishers"]}</div></div>
    <div class="kpi"><div class="label">90 天+ 常青候选</div><div class="num">{intel["evergreen_90d_count"]}</div></div>
    <div class="kpi"><div class="label">转化漏斗判断</div><div class="num">{html.escape(funnel_cn)}</div></div>
  </section>
  <section class="card">
    <h2>一、去重透明度与高频卖点词</h2>
    <div class="sub">{html.escape(intel["dedupe_caveat"])}</div>
    {cluster_html}
    {kw_html}
  </section>
  <section class="card">
    <h2>二、公开代理信号领先样本（非后台真实 ROI）</h2>
    <div class="table-wrap"><table><thead><tr>
      <th>编号</th><th>广告主</th><th>平台</th><th>Hook</th><th>存活</th><th>代理分</th><th>信号依据</th>
    </tr></thead><tbody>{winner_rows}</tbody></table></div>
    <div class="notice">{html.escape(inf["inference_disclaimer"])}</div>
  </section>
  <section class="card">
    <h2>三、三档测试预算与 5 段漏斗排查</h2>
    {budget_html}
  </section>
  <section class="card">
    <h2>四、单变量 A/B 测试排期矩阵</h2>
    <div class="table-wrap"><table><thead><tr>
      <th>测试组</th><th>角度</th><th>核心变量</th><th>对照基准</th><th>主看指标</th><th>止损纪律</th>
    </tr></thead><tbody>{ab_rows_html}</tbody></table></div>
  </section>
  <section class="card">
    <h2>五、国家策略与分平台执行要点</h2>
    <p>{html.escape(cs["density_note"])}</p>
    {f'<ul class="list">{related_html}</ul>' if related_html else ''}
    <div class="pbs" style="margin-top:12px">{pb_cards}</div>
    {missing_pb_html}
  </section>
  <section class="card">
    <div class="script-head">
      <h2 style="margin:0">六、按赛道定制的原创分镜脚本骨架</h2>
      <button id="copy-scripts" type="button" class="btn">复制全部脚本为 Markdown</button>
    </div>
    {"".join(script_cards)}
    <textarea id="scripts-md" hidden>{raw_md_escaped}</textarea>
  </section>
  <footer>competitor-ad-teardown 离线投流反推方案 · 零遥测 · 零外部脚本 · {html.escape(plan_obj["compliance_note"])}</footer>
</div>
<script>
(function(){{
  var btn=document.getElementById('copy-scripts'),ta=document.getElementById('scripts-md');
  if(!btn||!ta)return;
  btn.addEventListener('click',function(){{
    var txt=ta.value;
    function done(){{btn.textContent='已复制 Markdown';setTimeout(function(){{btn.textContent='复制全部脚本为 Markdown';}},1600);}}
    if(navigator.clipboard&&navigator.clipboard.writeText){{
      navigator.clipboard.writeText(txt).then(done,fallback);
    }}else{{fallback();}}
    function fallback(){{
      var el=document.createElement('textarea');el.value=txt;document.body.appendChild(el);el.select();
      try{{document.execCommand('copy');}}catch(e){{}}document.body.removeChild(el);done();
    }}
  }});
}})();
</script>
</body>
</html>
"""


def generate(lookup_dir, out_dir, *, aov=None, margin=None, currency="USD", daily_budget=None, goal_type="purchase"):
    src = Path(lookup_dir)
    dest = Path(out_dir)
    if dest.exists():
        raise ValueError("Choose a fresh output directory for plan-ad")
    reviewed = handoff.reviewed(src)
    st_path = src / "status.json"
    relay_info = research.read(st_path).get("relay") if st_path.is_file() else None
    plan_obj = build_plan(reviewed, relay_info, aov=aov, margin=margin,
                          currency=currency, daily_budget=daily_budget, goal_type=goal_type)
    dest.mkdir(parents=True)
    n.write_json(dest / "media-plan.json", plan_obj)
    (dest / "media-plan.md").write_text(render_markdown(plan_obj), encoding="utf-8")
    (dest / "media-plan.html").write_text(render_plan_html(plan_obj), encoding="utf-8")
    return dict(
        status="ok",
        country=plan_obj["country"],
        vertical=plan_obj["vertical"],
        peers=plan_obj["intel"]["total_peers"],
        scripts=len(plan_obj["video_scripts"]),
        clusters=len(plan_obj["intel"]["variant_clusters"]),
        has_budget_calc=plan_obj["budget_plan"] is not None,
        out=str(dest),
    )
