"""Deterministic teardown intelligence and zero-dependency offline visual board.

Strictly Python stdlib only. Never fabricates metrics, dates, spend, or industry generalizations.
All HTML output escapes untrusted ad text and loads zero external scripts, styles, fonts, or images.
"""
from collections import Counter
from datetime import date
import html
import json
import re

import normalize_ads as n

HOOK_RULES = (
    ("疑问钩子", re.compile(r"^\s*(?:looking for|tired of|still thinking|want to|need a|did you|ready to|have you|why |how |what |¿|quer |você |sabia|quieres|möchtest|suchst|vous voulez|cherchez|想不想|还在|为什么|是不是)", re.I)),
    ("促销优惠", re.compile(r"\b(?:free shipping|off\b|discount|sale|deal|save\b|limited|gift card|promo|offer|buy now|grátis|gratuito|gratuit|desconto|cupom|descuento|oferta|kostenlos|rabatt|sparen|livraison gratuite|réduction|bônus|bonus|限时|包邮|折扣|优惠)\b", re.I)),
    ("材质工艺", re.compile(r"\b(?:handcrafted|handmade|handwoven|artisan|woven|solid|organic|natural|linen|cotton|leather|willow|wicker|amish|craft|silk|wool|cashmere|velvet|satin|denim|knit|tailored|breathable|flattering|artesanal|feito à mão|hecho a mano|handgemacht|baumwolle|leinen|seide|coton|lin|soie|qualidade|qualität|手工|天然|柳编|纯棉|真皮|真丝|羊毛|修身|面料)\b", re.I)),
    ("节日礼赠", re.compile(r"\b(?:christmas|holiday|gift|wedding|birthday|keepsake|mother'?s day|valentine|anniversary|present|natal|navidad|weihnachten|noël|presente|regalo|geschenk|cadeau|圣诞|礼物|送礼|节日)\b", re.I)),
    ("场景痛点", re.compile(r"\b(?:messy|clutter|organized?|storage|tidy|laundry|space|counter|kitchen|bathroom|bedroom|problem|stop |finally|fix|wedding guest|office|workwear|date night|occasion|wardrobe|everyday|summer|autumn|winter|organizar|espaço|casa|sem sair de casa|aprenda|do zero|passo a passo|alltag|zuhause|quotidien|maison|收纳|整洁|杂乱|痛点|通勤|约会|场合|穿搭)\b", re.I)),
)

VERTICAL_LABELS = {
    "digital_course_saas": "数字课程 / SaaS / 培训",
    "physical_apparel": "服饰鞋包 / 穿搭",
    "physical_home": "家居收纳 / 工艺品",
    "b2b_industrial": "B2B / 工业设备 / 批发",
    "general_ecommerce": "通用电商实物",
}

VERTICAL_RULES = (
    ("digital_course_saas", re.compile(
        r"\b(?:courses?|curso|cursos|aulas?|mentoria|treinamento|aprenda|formação|do zero|passo a passo|"
        r"sem sair de casa|webinar|e-?books?|saas|software|plataforma|platform|assinatura|subscription|"
        r"certificado|certificate|masterclass|bootcamp|workshop|online class|online-?kurs|kurs|lernen|formation)\b|"
        r"课程|培训|训练营|网课|教程|在线学|软件|系统|工具",
        re.I,
    )),
    ("physical_apparel", re.compile(
        r"\b(?:dress(?:es)?|skirts?|blouses?|shirts?|coats?|jackets?|trousers|pants|jeans|knitwear|"
        r"cardigans?|sweaters?|apparel|clothing|fashion|workwear|wardrobe|outfits?|kleid(?:er)?|damenmode|"
        r"robes?|vestidos?|ropa|moda|midi|maxi)\b|"
        r"女装|男装|连衣裙|穿搭|服饰|衣服|外套|裙装|鞋包",
        re.I,
    )),
    ("physical_home", re.compile(
        r"\b(?:wicker|baskets?|rattan|willow|hampers?|organizers?|storage|trays?|homeware|decor|"
        r"furniture|laundry|placemats?|weidenkorb|korb|körbe|panier|cesta|cesto|vime|mimbre|rattan)\b|"
        r"柳编|藤编|草编|收纳|篮子|筐|家居|摆件|托盘|花盆",
        re.I,
    )),
    ("b2b_industrial", re.compile(
        r"\b(?:moq|oem|odm|wholesale|suppliers?|manufacturers?|factory|bulk|distributors?|b2b|rfq|"
        r"industrial|machinery|equipment|pallets?|containers?|grosshandel|grossiste|mayorista|atacado)\b|"
        r"批发|工厂|厂家|代工|定制|设备|机械|工业|外贸|询盘",
        re.I,
    )),
)

URL_RE = re.compile(r"https?://\S+|www\.\S+|\b[a-z0-9-]+\.(?:com|co|uk|de|fr|es|br|io|net|org|shop|store)\b(?:/\S*)?", re.I)
KW_TOKEN_RE = re.compile(r"[a-zà-öø-ÿ]{3,}|[\u3400-\u9fff]{2,}", re.I)

STOPWORDS = frozenset({
    # English
    "the", "and", "for", "with", "that", "this", "from", "your", "you", "our", "are", "was", "were",
    "have", "has", "had", "not", "but", "all", "can", "will", "just", "get", "now", "more", "out",
    "one", "two", "new", "make", "made", "like", "time", "very", "when", "what", "who", "how", "why",
    "into", "over", "also", "been", "their", "them", "they", "she", "her", "his", "its", "about",
    "only", "than", "then", "any", "each", "some", "such", "own", "every", "here", "there", "where",
    "off", "use", "using", "look", "looking", "see", "way", "day", "days", "today", "shop", "learn",
    "click", "buy", "link", "bio", "find", "need", "want", "try", "know", "best", "good", "great",
    # Portuguese
    "para", "com", "uma", "uns", "umas", "por", "mais", "dos", "das", "nos", "nas", "que", "seu",
    "sua", "seus", "suas", "não", "nao", "isso", "esse", "essa", "este", "esta", "como", "sem",
    "até", "ate", "muito", "pode", "você", "voce", "seu", "pela", "pelo", "pelos", "pelas", "sobre",
    "entre", "tudo", "todos", "todas", "agora", "aqui", "saiba", "clique", "quer", "está", "esta",
    "são", "sao", "ser", "ter", "fazer", "ainda", "onde", "mesmo", "também", "tambem", "apenas",
    "seus", "nós", "nosso", "nossa", "dia", "dias", "vem", "ver", "meu", "minha",
    # Spanish
    "los", "las", "del", "una", "uno", "unos", "unas", "con", "por", "para", "más", "mas", "sin",
    "sobre", "entre", "todo", "todos", "todas", "esta", "este", "esto", "ese", "esa", "tus", "sus",
    "nuestro", "nuestra", "como", "pero", "muy", "aquí", "aqui", "ahora", "qué", "que", "cómo",
    "ver", "haz", "clic", "descubre", "novedades", "solo", "sólo", "tienes", "puede", "puedes",
    # German
    "der", "die", "das", "und", "für", "fur", "mit", "von", "auf", "ein", "eine", "einen", "einem",
    "einer", "ist", "sind", "war", "nicht", "auch", "wie", "bei", "aus", "dem", "den", "des", "sich",
    "über", "uber", "nach", "mehr", "noch", "nur", "schon", "jetzt", "hier", "unser", "unsere",
    "dein", "deine", "ihr", "ihre", "oder", "aber", "wenn", "werden", "kann", "können", "alle",
    "zum", "zur", "vom", "bis", "sehr", "alles", "dich", "dir",
    # French
    "les", "des", "une", "pour", "avec", "dans", "sur", "par", "plus", "pas", "vous", "votre",
    "vos", "nous", "notre", "nos", "tout", "tous", "toute", "toutes", "est", "sont", "mais", "comme",
    "sans", "chez", "aux", "qui", "que", "quoi", "ces", "cette", "cet", "son", "ses", "leur",
    "leurs", "très", "tres", "aussi", "être", "etre", "avoir", "faire", "ici", "maintenant",
    "découvrez", "decouvrez", "cliquez", "voir", "lien",
    # Common ad / platform noise
    "facebook", "instagram", "tiktok", "snapchat", "sponsored", "video", "image", "photo",
    "read", "visit", "page", "free", "offer", "get", "start", "started", "available",
})


def detect_vertical(terms, peers):
    """Classify niche vertical deterministically from search terms and confirmed peer copy."""
    scores = Counter()
    term_text = " ".join(str(t or "") for t in (terms or []))
    for code, pat in VERTICAL_RULES:
        hits = pat.findall(term_text)
        if hits:
            scores[code] += 3 * len(hits)
    for r in (peers or []):
        blob = " ".join(str(r.get(k) or "") for k in ("title", "body"))
        for code, pat in VERTICAL_RULES:
            if pat.search(blob):
                scores[code] += 1
    if not scores:
        return "general_ecommerce", VERTICAL_LABELS["general_ecommerce"]
    best_code = max(
        scores.keys(),
        key=lambda c: (scores[c], -list(VERTICAL_LABELS.keys()).index(c)),
    )
    return best_code, VERTICAL_LABELS[best_code]


def extract_top_keywords(peers, exclude_terms=(), limit=12):
    """Extract high-signal selling-point words across confirmed peers (document frequency)."""
    excluded = set()
    for t in (exclude_terms or ()):
        s = str(t or "").strip().casefold()
        if s:
            excluded.add(s)
            for w in KW_TOKEN_RE.findall(s):
                excluded.add(w)
                if w.endswith("s") and len(w) > 4:
                    excluded.add(w[:-1])
    doc_freq = Counter()
    raw_freq = Counter()
    for r in (peers or []):
        blob = " ".join(str(r.get(k) or "") for k in ("title", "body"))
        cleaned = URL_RE.sub(" ", blob).casefold()
        toks = [w for w in KW_TOKEN_RE.findall(cleaned)
                if len(w) >= 3 and w not in STOPWORDS and w not in excluded and not w.isdigit()]
        if not toks:
            continue
        raw_freq.update(toks)
        for w in set(toks):
            doc_freq[w] += 1
    ranked = sorted(doc_freq.items(), key=lambda kv: (-kv[1], -raw_freq[kv[0]], kv[0]))
    return [{"word": w, "count": c} for w, c in ranked[:limit]]

COMPLIANCE_NOTE = "文案仅借结构、严禁抄袭原文；所有投放建议均为参考建议，不构成效果保证。"


def _norm_pub(name):
    return " ".join(str(name or "").casefold().split())


def _days_between(start_str, obs_str):
    try:
        s = date.fromisoformat(str(start_str)[:10])
        o = date.fromisoformat(str(obs_str)[:10]) if obs_str else date.today()
    except (TypeError, ValueError):
        return None
    if s > o:
        return None
    return (o - s).days


CORE_ANGLES = ("材质工艺", "场景痛点", "疑问钩子", "促销优惠", "节日礼赠")
ECOM_CTA_RE = re.compile(r"\b(?:shop|buy|order|get offer|get yours|purchase)\b|去逛逛|立即购买|购买|下单", re.I)
LEAD_CTA_RE = re.compile(r"\b(?:learn more|contact|sign up|apply|download|book|subscribe|quote)\b|联系|咨询|了解|报名|预约", re.I)
TOKEN_WORD_RE = re.compile(r"[a-z0-9]{2,}", re.I)
CJK_SEQ_RE = re.compile(r"[\u3400-\u9fff]{2,}")


def _clean_text_for_sim(text):
    s = re.sub(r"[^\w\s\u3400-\u9fff]+", " ", str(text or "").casefold())
    return " ".join(s.split())


def _text_tokens(clean_text):
    toks = set(TOKEN_WORD_RE.findall(clean_text))
    for seq in CJK_SEQ_RE.findall(clean_text):
        if len(seq) == 2:
            toks.add(seq)
        else:
            for i in range(len(seq) - 1):
                toks.add(seq[i:i + 2])
    return toks


def cluster_variants(peers):
    """Detect near-identical / cross-account cloned creative text clusters without deleting rows."""
    n_peers = len(peers)
    if n_peers < 2:
        return []
    norms = []
    tokens = []
    for r in peers:
        raw = " ".join(str(r.get(k) or "") for k in ("body", "title")).strip()
        c = _clean_text_for_sim(raw)
        norms.append(c)
        tokens.append(_text_tokens(c))
    parent = list(range(n_peers))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for i in range(n_peers):
        for j in range(i + 1, n_peers):
            if len(norms[i]) >= 20 and norms[i] == norms[j]:
                union(i, j)
                continue
            ti, tj = tokens[i], tokens[j]
            if len(ti) >= 4 and len(tj) >= 4:
                inter = len(ti & tj)
                if inter and (inter / len(ti | tj)) >= 0.72:
                    union(i, j)

    groups = {}
    for idx in range(n_peers):
        groups.setdefault(find(idx), []).append(idx)

    clusters = []
    for idxs in groups.values():
        if len(idxs) < 2:
            continue
        pub_keys = {_norm_pub(peers[i].get("publisher")) for i in idxs if peers[i].get("publisher")}
        pub_names = list(dict.fromkeys(str(peers[i].get("publisher") or "").strip() for i in idxs if peers[i].get("publisher")))
        kind = "cross_account_clone" if len(pub_keys) >= 2 else "same_brand_variant"
        rep_idx = idxs[0]
        rep_text = " ".join(str(peers[rep_idx].get(k) or "") for k in ("body", "title")).strip()
        days_list = [_days_between(peers[i].get("start_date"), peers[i].get("observed_at")) for i in idxs]
        days_valid = [d for d in days_list if d is not None]
        clusters.append(dict(
            kind=kind,
            size=len(idxs),
            publishers=pub_names,
            peer_indices=[i + 1 for i in idxs],
            representative_hook=_classify_hook(rep_text),
            max_days=max(days_valid) if days_valid else None,
            sample_excerpt=n.excerpt(rep_text),
        ))
    clusters.sort(key=lambda c: (-c["size"], c["kind"], c["peer_indices"][0]))
    return clusters


def infer_ad_signals(result, intel=None, relay_info=None):
    """Score confirmed peers using transparent public proxy signals (never fabricating ROI/spend)."""
    peers = list(result.get("peers") or [])
    pub_counts = Counter(_norm_pub(r.get("publisher")) for r in peers if r.get("publisher"))
    clusters = cluster_variants(peers)
    cross_clones = sum(1 for c in clusters if c["kind"] == "cross_account_clone")
    same_vars = sum(1 for c in clusters if c["kind"] == "same_brand_variant")

    scored = []
    sustained_hooks = Counter()
    all_hooks = Counter()
    ecom_ctas = 0
    lead_ctas = 0
    for idx, r in enumerate(peers, 1):
        text = " ".join(str(r.get(k) or "") for k in ("body", "title")).strip()
        hook = _classify_hook(text)
        all_hooks[hook] += 1
        days = _days_between(r.get("start_date"), r.get("observed_at"))
        score = 0
        signals = []
        if days is not None:
            if days >= 90:
                score += 3
                signals.append(f"90d+长跑({days}d)")
                sustained_hooks[hook] += 1
            elif days >= 30:
                score += 2
                signals.append(f"30-89d持续({days}d)")
                sustained_hooks[hook] += 1
            elif days >= 7:
                score += 1
                signals.append(f"7-29d测试({days}d)")
        p_cnt = pub_counts.get(_norm_pub(r.get("publisher")), 0)
        if p_cnt >= 3:
            score += 2
            signals.append(f"同品牌堆量({p_cnt}条)")
        elif p_cnt == 2:
            score += 1
            signals.append("同品牌多版(2条)")
        reach = r.get("eu_total_reach")
        if not (isinstance(reach, int) and not isinstance(reach, bool) and reach > 0):
            reach = r.get("country_impressions")
        if isinstance(reach, int) and not isinstance(reach, bool) and reach > 0:
            if reach >= 50000:
                score += 3
            elif reach >= 10000:
                score += 2
            elif reach >= 1000:
                score += 1
            signals.append(f"官方曝光({reach})")
        if r.get("is_active") is True:
            score += 1
            signals.append("当前在投")
        cta = str(r.get("cta") or "").strip()
        if cta:
            if ECOM_CTA_RE.search(cta):
                ecom_ctas += 1
            elif LEAD_CTA_RE.search(cta):
                lead_ctas += 1
        scored.append(dict(
            num=idx,
            id=str(r.get("archive_id") or r.get("id") or ""),
            publisher=str(r.get("publisher") or ""),
            platform=str(r.get("platform") or ""),
            provider=str(r.get("provider") or ""),
            hook=hook,
            cta=cta,
            days=days,
            proxy_score=score,
            signals=signals,
            excerpt=n.excerpt(text),
            url=n.clean_url(str(r.get("source_url") or "")),
        ))

    scored.sort(key=lambda x: (-x["proxy_score"], -(x["days"] if x["days"] is not None else -1), x["num"]))
    total = len(peers)
    gap_angles = [a for a in CORE_ANGLES if all_hooks.get(a, 0) == 0]
    if not gap_angles and total >= 3:
        gap_angles = [a for a in CORE_ANGLES if all_hooks.get(a, 0) <= max(1, total // 10)]
    if ecom_ctas > lead_ctas and ecom_ctas > 0:
        funnel_type = "ecommerce_direct"
    elif lead_ctas > ecom_ctas and lead_ctas > 0:
        funnel_type = "lead_gen"
    else:
        funnel_type = "mixed_or_unknown"

    dedupe_caveat = (
        "去重采用三层硬规则（同ID / 同URL / 同号同文精确指纹），不能保证 100% 语义或视频画面去重；"
        f"已额外扫描出 {cross_clones} 组跨号同文簇、{same_vars} 组同品牌近似变体簇供人工复核。"
    )
    return dict(
        ranked_winners=scored[:8],
        sustained_hooks=dict(sustained_hooks.most_common()),
        gap_angles=gap_angles,
        funnel_type=funnel_type,
        variant_clusters=clusters,
        cross_account_clone_count=cross_clones,
        same_brand_variant_count=same_vars,
        dedupe_caveat=dedupe_caveat,
        inference_disclaimer="以上均为基于公开代理信号（存活时长、变体堆量、官方曝光与 CTA）的推理判断，无法替代后台真实转化与利润数据，不构成效果保证。",
    )


def _classify_hook(text):
    sample = str(text or "").strip()
    if not sample:
        return "未分类"
    opening = sample[:140]
    for label, pat in HOOK_RULES:
        if pat.search(opening):
            return label
    return "直白卖点"


def analyze_peers(result, relay_info=None):
    """Compute strictly factual, deterministic summary metrics from confirmed peers."""
    peers = list(result.get("peers") or [])
    total = len(peers)
    pubs = Counter(_norm_pub(r.get("publisher")) for r in peers if r.get("publisher"))
    display_names = {}
    for r in peers:
        key = _norm_pub(r.get("publisher"))
        if key and key not in display_names:
            display_names[key] = str(r.get("publisher")).strip()
    unique_pubs = len(pubs)
    top_pub_name, top_pub_count = ("", 0)
    if pubs:
        top_key, top_pub_count = pubs.most_common(1)[0]
        top_pub_name = display_names.get(top_key, top_key)
    top_share = round(top_pub_count / total * 100, 1) if total else 0.0

    low_sample = total < 3 or unique_pubs < 2
    low_sample_warning = ""
    if total == 0:
        low_sample_warning = "无确认同行样本，禁止归纳行业共性。"
    elif unique_pubs < 2:
        low_sample_warning = f"仅 {unique_pubs} 个发布者名称（单例/单品牌），禁止归纳行业共性。"
    elif total < 3:
        low_sample_warning = f"样本仅 {total} 条，不足 3 条，禁止归纳行业共性。"

    providers = Counter(str(r.get("provider") or "unknown") for r in peers)
    basis_counts = Counter(str(r.get("country_basis") or "unknown") for r in peers)
    platforms = Counter(str(r.get("platform") or "unknown") for r in peers)
    hooks = Counter()
    ctas = Counter()
    longevity = Counter({"<7d": 0, "7-29d": 0, "30-89d": 0, "90d+": 0, "无可用日期": 0})
    evergreen_ids = []

    for r in peers:
        text = " ".join(str(r.get(k) or "") for k in ("body", "title")).strip()
        hooks[_classify_hook(text)] += 1
        cta = str(r.get("cta") or "").strip()
        if cta:
            ctas[cta[:40]] += 1
        days = _days_between(r.get("start_date"), r.get("observed_at"))
        if days is None:
            longevity["无可用日期"] += 1
        elif days < 7:
            longevity["<7d"] += 1
        elif days < 30:
            longevity["7-29d"] += 1
        elif days < 90:
            longevity["30-89d"] += 1
        else:
            longevity["90d+"] += 1
            aid = str(r.get("archive_id") or r.get("id") or "")
            if aid:
                evergreen_ids.append(aid)

    vertical, vertical_label = detect_vertical(result.get("terms") or [], peers)
    top_keywords = extract_top_keywords(peers, exclude_terms=result.get("terms") or [], limit=12)
    inference = infer_ad_signals(result, relay_info=relay_info)
    return dict(
        total_peers=total,
        unique_publishers=unique_pubs,
        top_publisher=top_pub_name,
        top_publisher_count=top_pub_count,
        top_publisher_share_pct=top_share,
        low_sample=low_sample,
        low_sample_warning=low_sample_warning,
        vertical=vertical,
        vertical_label=vertical_label,
        top_keywords=top_keywords,
        by_platform=dict(platforms),
        by_provider=dict(providers),
        by_country_basis=dict(basis_counts),
        longevity_buckets=dict(longevity),
        evergreen_90d_count=longevity["90d+"],
        evergreen_ids=evergreen_ids[:12],
        hook_distribution=dict(hooks.most_common()),
        cta_distribution=dict(ctas.most_common(10)),
        variant_clusters=inference["variant_clusters"],
        cross_account_clone_count=inference["cross_account_clone_count"],
        same_brand_variant_count=inference["same_brand_variant_count"],
        dedupe_caveat=inference["dedupe_caveat"],
        proxy_inference=inference,
        relay_goal=(relay_info or {}).get("goal") or result.get("goal"),
        relay_total_unique=(relay_info or {}).get("total_unique"),
        compliance_note=COMPLIANCE_NOTE,
    )


def render_markdown_summary(intel):
    """Compact Markdown summary appended to reference.md."""
    lines = [
        "## 竞品情报速览（程序基于已确认样本自动统计）",
        "",
        f"- **确认样本**：{intel['total_peers']} 条 · **独立发布者名称**：{intel['unique_publishers']} 个"
        + (f" · **头部占比**：{n.md(intel['top_publisher'])}（{intel['top_publisher_count']} 条 / {intel['top_publisher_share_pct']}%）"
           if intel.get("top_publisher") else ""),
    ]
    if intel.get("low_sample_warning"):
        lines.append(f"- **样本警示**：{intel['low_sample_warning']}")
    if intel.get("by_provider"):
        prov = "、".join(f"{k} {v}" for k, v in intel["by_provider"].items())
        lines.append(f"- **渠道来源分布**：{n.md(prov)}")
    lb = intel.get("longevity_buckets") or {}
    if lb:
        parts = [f"{k}: {v}" for k, v in lb.items() if v]
        lines.append("- **可核验上线时长分桶**（仅基于含有效 `start_date` 记录，不虚构）：" + " / ".join(parts))
        if intel.get("evergreen_90d_count"):
            lines.append(f"  - 90 天+ 长跑常青候选：{intel['evergreen_90d_count']} 条（不代表已证实盈利，需结合素材与着陆页人工判断）")
    if intel.get("vertical_label"):
        lines.append(f"- **识别赛道类型**：{n.md(intel['vertical_label'])}（`{intel.get('vertical', '')}`）")
    if intel.get("top_keywords"):
        kws = "、".join(f"{item['word']}({item['count']})" for item in intel["top_keywords"][:10])
        lines.append(f"- **高频卖点词**（按去重广告篇数统计）：{n.md(kws)}")
    if intel.get("hook_distribution"):
        hk = "、".join(f"{k} {v}" for k, v in intel["hook_distribution"].items())
        lines.append(f"- **开篇结构（Hook）分布**：{n.md(hk)}")
    if intel.get("cta_distribution"):
        ct = "、".join(f"{k} {v}" for k, v in intel["cta_distribution"].items())
        lines.append(f"- **CTA 按钮分布**：{n.md(ct)}")
    if intel.get("dedupe_caveat"):
        lines.append(f"- **去重边界说明**：{intel['dedupe_caveat']}")
    inf = intel.get("proxy_inference") or {}
    if not intel.get("low_sample") and inf.get("ranked_winners"):
        top_w = inf["ranked_winners"][0]
        sig_s = "、".join(top_w["signals"]) if top_w["signals"] else "基础样本"
        lines.append(f"- **代理信号领先样本**（非真实 ROI）：R{top_w['num']} {n.md(top_w['publisher'])}（代理分 {top_w['proxy_score']}：{n.md(sig_s)}）")
    if not intel.get("low_sample") and inf.get("gap_angles"):
        lines.append(f"- **样本空白切入角度**：{n.md('、'.join(inf['gap_angles']))}")
    lines.extend(["", f"> {intel['compliance_note']}", ""])
    return lines


def _bar_rows(mapping, total, color):
    if not mapping:
        return '<p class="muted">暂无数据</p>'
    denom = max(1, total)
    out = []
    for label, count in mapping.items():
        if not count:
            continue
        pct = min(100, round(count / denom * 100, 1))
        out.append(
            '<div class="bar-row">'
            f'<span class="bar-label">{html.escape(str(label))}</span>'
            '<div class="bar-track">'
            f'<div class="bar-fill" style="width:{pct}%;background:{color}"></div>'
            '</div>'
            f'<span class="bar-val">{count} ({pct}%)</span>'
            '</div>'
        )
    return "".join(out) or '<p class="muted">暂无数据</p>'


def _safe_href(url):
    text = str(url or "").strip()
    if text.startswith("https://") or text.startswith("http://"):
        return html.escape(n.clean_url(text) or "", quote=True)
    return ""


def render_board_html(result, intel, relay_info=None):
    """Self-contained offline HTML visual board (zero external assets, strict escaping)."""
    cc = html.escape(str(result.get("country") or ""))
    terms = html.escape(" / ".join(str(t) for t in (result.get("terms") or [])))
    total = intel["total_peers"]
    goal = intel.get("relay_goal") or total or 1
    progress_pct = min(100, round(total / max(1, goal) * 100, 1))

    relay_rows_html = ""
    if relay_info and relay_info.get("channels"):
        status_cls = {
            "ok": "pill-ok",
            "partial": "pill-warn",
            "skipped": "pill-skip",
            "no_match": "pill-skip",
            "awaiting_user_approval": "pill-warn",
            "unavailable": "pill-err",
        }
        parts = []
        for ch in relay_info["channels"]:
            cls = status_cls.get(ch.get("status"), "pill-skip")
            parts.append(
                "<tr>"
                f"<td>{int(ch.get('step', 0))}</td>"
                f"<td>{html.escape(str(ch.get('label', '')))}</td>"
                f'<td><span class="pill {cls}">{html.escape(str(ch.get("status", "")))}</span></td>'
                f"<td>{int(ch.get('added', 0))}</td>"
                f"<td>{int(ch.get('total_after', 0))}</td>"
                f"<td>{html.escape(str(ch.get('reason', '')))}</td>"
                "</tr>"
            )
        relay_rows_html = (
            '<section class="card">'
            '<h2>四渠道接力明细</h2>'
            '<div class="table-wrap"><table><thead><tr>'
            '<th>顺序</th><th>渠道</th><th>状态</th><th>新增(去重)</th><th>累计</th><th>原因码</th>'
            '</tr></thead><tbody>' + "".join(parts) + '</tbody></table></div>'
            + (
                f'<div class="notice">{html.escape(str(relay_info["scavio_prompt"]))}</div>'
                if relay_info.get("scavio_prompt") else ""
            )
            + '</section>'
        )

    cards_data = []
    for idx, r in enumerate(result.get("peers") or [], 1):
        days = _days_between(r.get("start_date"), r.get("observed_at"))
        text_all = " ".join(str(r.get(k) or "") for k in ("body", "title")).strip()
        cards_data.append(dict(
            num=idx,
            id=str(r.get("archive_id") or r.get("id") or ""),
            platform=str(r.get("platform") or ""),
            provider=str(r.get("provider") or ""),
            basis=str(r.get("country_basis") or ""),
            publisher=str(r.get("publisher") or ""),
            body=str(r.get("body") or ""),
            title=str(r.get("title") or ""),
            cta=str(r.get("cta") or ""),
            hook=_classify_hook(text_all),
            start_date=str(r.get("start_date") or ""),
            days=days,
            url=n.clean_url(str(r.get("source_url") or "")),
        ))

    cards_html = []
    for c in cards_data:
        href = _safe_href(c["url"])
        link_el = (f'<a href="{href}" target="_blank" rel="noopener noreferrer">查看原链接 ↗</a>' if href else "")
        days_val = c["days"]
        bucket = ("无可用日期" if days_val is None
                  else "<7d" if days_val < 7
                  else "7-29d" if days_val < 30
                  else "30-89d" if days_val < 90
                  else "90d+")
        days_badge = (f'<span class="tag tag-ever">{days_val}d 长跑</span>'
                      if days_val is not None and days_val >= 90
                      else (f'<span class="tag">{days_val}d</span>' if days_val is not None else ""))
        cta_badge = f'<span class="tag">{html.escape(c["cta"])}</span>' if c["cta"] else ""
        title_line = f'<div class="ad-title">{html.escape(c["title"])}</div>' if c["title"] else ""
        cards_html.append(
            f'<article class="ad-card" data-platform="{html.escape(c["platform"], quote=True)}" '
            f'data-provider="{html.escape(c["provider"], quote=True)}" '
            f'data-hook="{html.escape(c["hook"], quote=True)}" '
            f'data-bucket="{html.escape(bucket, quote=True)}" '
            f'data-num="{c["num"]}" '
            f'data-id="{html.escape(c["id"], quote=True)}" '
            f'data-pub="{html.escape(c["publisher"], quote=True)}" '
            f'data-body="{html.escape(c["body"], quote=True)}" '
            f'data-start="{html.escape(c["start_date"], quote=True)}" '
            f'data-url="{html.escape(c["url"], quote=True)}" '
            f'data-search="{html.escape((c["publisher"] + " " + c["body"] + " " + c["title"] + " " + c["hook"]).casefold(), quote=True)}">'
            '<div class="ad-head">'
            f'<span class="ad-idx">#{c["num"]}</span>'
            f'<strong class="ad-pub">{html.escape(c["publisher"])}</strong>'
            f'<span class="tag">{html.escape(c["platform"])}</span>'
            f'<span class="tag">{html.escape(c["provider"])}</span>'
            f'<span class="tag tag-hook">{html.escape(c["hook"])}</span>'
            f'{days_badge}{cta_badge}'
            '</div>'
            f'{title_line}'
            f'<p class="ad-body">{html.escape(c["body"])}</p>'
            '<div class="ad-foot">'
            f'<span>ID: {html.escape(c["id"])}</span>'
            f'<span>证据: {html.escape(c["basis"])}</span>'
            + (f'<span>起始: {html.escape(c["start_date"])}</span>' if c["start_date"] else "")
            + f'{link_el}</div></article>'
        )

    platform_opts = "".join(
        f'<option value="{html.escape(p, quote=True)}">{html.escape(p)} ({cnt})</option>'
        for p, cnt in intel["by_platform"].items()
    )
    provider_opts = "".join(
        f'<option value="{html.escape(p, quote=True)}">{html.escape(p)} ({cnt})</option>'
        for p, cnt in intel["by_provider"].items()
    )
    hook_opts = "".join(
        f'<option value="{html.escape(h, quote=True)}">{html.escape(h)} ({cnt})</option>'
        for h, cnt in intel["hook_distribution"].items() if cnt
    )
    longevity_opts = "".join(
        f'<option value="{html.escape(b, quote=True)}">{html.escape(b)} ({cnt})</option>'
        for b, cnt in intel["longevity_buckets"].items() if cnt
    )
    inf = intel.get("proxy_inference") or {}
    proxy_html = ""
    if inf.get("ranked_winners"):
        w_rows = "".join(
            "<tr>"
            f"<td>R{int(w['num'])}</td>"
            f"<td>{html.escape(w['publisher'])}</td>"
            f"<td>{html.escape(w['hook'])}</td>"
            f"<td>{str(w['days']) + 'd' if w['days'] is not None else '-'}</td>"
            f"<td><strong>{int(w['proxy_score'])}</strong></td>"
            f"<td>{html.escape('、'.join(w['signals']) or '基础样本')}</td>"
            "</tr>"
            for w in inf["ranked_winners"][:6]
        )
        cluster_items = ""
        if intel.get("variant_clusters"):
            c_li = []
            for cl in intel["variant_clusters"][:6]:
                k_cn = "跨号同文/近似" if cl["kind"] == "cross_account_clone" else "同品牌近似变体"
                pubs = html.escape("、".join(cl["publishers"][:4]))
                idxs = html.escape(", ".join(f"R{i}" for i in cl["peer_indices"][:6]))
                c_li.append(f'<li><strong>{k_cn}</strong>（{cl["size"]} 条：{idxs} · {pubs}）</li>')
            cluster_items = '<ul class="muted" style="margin:8px 0 0;padding-left:18px">' + "".join(c_li) + "</ul>"
        proxy_html = (
            '<section class="card">'
            '<h2>效果代理信号反推 &amp; 去重变体簇</h2>'
            f'<div class="sub" style="margin-bottom:10px">{html.escape(intel.get("dedupe_caveat", ""))}</div>'
            '<div class="table-wrap"><table><thead><tr>'
            '<th>编号</th><th>广告主</th><th>Hook</th><th>存活</th><th>代理分</th><th>公开信号依据</th>'
            '</tr></thead><tbody>' + w_rows + '</tbody></table></div>'
            + cluster_items
            + f'<div class="notice">{html.escape(inf.get("inference_disclaimer", ""))}</div>'
            + '</section>'
        )
    top_kws = intel.get("top_keywords") or []
    kw_chips_html = ""
    if top_kws:
        chips = "".join(
            f'<button type="button" class="kw-chip" data-kw="{html.escape(k["word"], quote=True)}">'
            f'{html.escape(k["word"])} <span>({int(k["count"])})</span></button>'
            for k in top_kws
        )
        kw_chips_html = (
            '<div class="kw-bar">'
            '<span class="kw-label">高频卖点词（点击一键筛选）：</span>'
            f'{chips}'
            '</div>'
        )
    warn_banner = (
        f'<div class="warn">{html.escape(intel["low_sample_warning"])}</div>'
        if intel.get("low_sample_warning") else ""
    )

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>同行广告反推看板 · {cc}</title>
<style>
:root{{--bg:#f6f7fb;--card:#fff;--ink:#17202e;--muted:#5e6c84;--line:#e2e8f0;--accent:#2563eb;--ok:#0f766e;--warn:#b45309;--err:#b91c1c}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--ink);font:14px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}}
.wrap{{max-width:1100px;margin:0 auto;padding:24px 18px 60px}}
header{{display:flex;justify-content:space-between;align-items:flex-end;flex-wrap:wrap;gap:12px;margin-bottom:18px}}
h1{{margin:0;font-size:22px}}
h2{{margin:0 0 12px;font-size:16px}}
.sub{{color:var(--muted);font-size:13px}}
.badge-rule{{background:#eff6ff;color:#1d4ed8;border:1px solid #bfdbfe;padding:6px 10px;border-radius:8px;font-size:12px}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin-bottom:16px}}
.kpi{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px}}
.kpi .label{{color:var(--muted);font-size:12px}}
.kpi .num{{font-size:26px;font-weight:700;margin-top:4px}}
.prog{{height:8px;background:#e5e7eb;border-radius:99px;overflow:hidden;margin-top:8px}}
.prog>div{{height:100%;background:var(--accent)}}
.grid2{{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:14px;margin-bottom:16px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;margin-bottom:16px}}
.warn{{background:#fffbeb;border:1px solid #fcd34d;color:#92400e;padding:10px 12px;border-radius:8px;margin-bottom:14px;font-size:13px}}
.notice{{background:#fff7ed;border:1px solid #fdba74;color:#9a3412;padding:10px 12px;border-radius:8px;margin-top:12px;font-size:13px}}
.table-wrap{{overflow-x:auto}}
table{{width:100%;border-collapse:collapse;font-size:13px}}
th,td{{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line)}}
th{{color:var(--muted);font-weight:600}}
.pill{{display:inline-block;padding:2px 8px;border-radius:99px;font-size:11px;font-weight:600}}
.pill-ok{{background:#ccfbf1;color:var(--ok)}}
.pill-skip{{background:#f1f5f9;color:#475569}}
.pill-warn{{background:#fef3c7;color:var(--warn)}}
.pill-err{{background:#fee2e2;color:var(--err)}}
.bar-row{{display:grid;grid-template-columns:110px 1fr 84px;gap:10px;align-items:center;margin:7px 0;font-size:12px}}
.bar-track{{height:10px;background:#f1f5f9;border-radius:99px;overflow:hidden}}
.bar-fill{{height:100%;border-radius:99px}}
.bar-val{{text-align:right;color:var(--muted)}}
.filters{{display:flex;flex-wrap:wrap;gap:10px;margin-bottom:14px}}
.filters input,.filters select,.filters button{{padding:8px 10px;border:1px solid var(--line);border-radius:8px;font-size:13px;background:#fff}}
.filters button{{cursor:pointer;color:var(--accent);border-color:#bfdbfe;background:#eff6ff;font-weight:600}}
.filters button:hover{{background:#dbeafe}}
.filters input{{flex:1;min-width:200px}}
.kw-bar{{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin-bottom:12px}}
.kw-label{{font-size:12px;color:var(--muted);margin-right:2px}}
.kw-chip{{border:1px solid var(--line);background:#f8fafc;color:var(--ink);border-radius:99px;padding:3px 10px;font-size:12px;cursor:pointer}}
.kw-chip:hover{{border-color:#93c5fd;background:#eff6ff}}
.kw-chip.active{{background:var(--accent);color:#fff;border-color:var(--accent)}}
.kw-chip span{{opacity:.72}}
.ad-card{{border:1px solid var(--line);border-radius:10px;padding:12px 14px;margin-bottom:10px;background:#fcfdff}}
.ad-head{{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin-bottom:6px}}
.ad-idx{{color:var(--muted);font-size:12px}}
.ad-title{{font-weight:600;margin-bottom:4px;font-size:13px}}
.ad-body{{margin:4px 0 8px;white-space:pre-wrap;word-break:break-word}}
.ad-foot{{display:flex;flex-wrap:wrap;gap:12px;font-size:12px;color:var(--muted);align-items:center}}
.ad-foot a{{margin-left:auto;color:var(--accent);text-decoration:none;font-weight:600}}
.tag{{display:inline-block;padding:1px 7px;border-radius:6px;font-size:11px;background:#f1f5f9;color:#334155}}
.tag-hook{{background:#ede9fe;color:#5b21b6}}
.tag-ever{{background:#dcfce7;color:#166534}}
.muted{{color:var(--muted);font-size:13px}}
footer{{color:var(--muted);font-size:12px;text-align:center;margin-top:24px}}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>同行广告反推看板 · {cc}</h1>
      <div class="sub">关键词：{terms} · 离线本地生成（零外部资源加载）</div>
    </div>
    <div class="badge-rule">{html.escape(intel["compliance_note"])}</div>
  </header>
  {warn_banner}
  <section class="kpis">
    <div class="kpi"><div class="label">已确认同行广告</div><div class="num">{total}</div><div class="prog"><div style="width:{progress_pct}%"></div></div><div class="sub">相对目标 {goal} ({progress_pct}%)</div></div>
    <div class="kpi"><div class="label">独立发布者名称</div><div class="num">{intel["unique_publishers"]}</div><div class="sub">头部：{html.escape(intel["top_publisher"] or "-")}（{intel["top_publisher_share_pct"]}%）</div></div>
    <div class="kpi"><div class="label">90 天+ 长跑常青候选</div><div class="num">{intel["evergreen_90d_count"]}</div><div class="sub">仅统计含有效起始日记录</div></div>
    <div class="kpi"><div class="label">数据渠道数</div><div class="num">{len(intel["by_provider"])}</div><div class="sub">{html.escape(" / ".join(intel["by_provider"].keys()) or "-")}</div></div>
  </section>
  {relay_rows_html}
  <div class="grid2">
    <section class="card"><h2>开篇结构（Hook）分布</h2>{_bar_rows(intel["hook_distribution"], total, "#6366f1")}</section>
    <section class="card"><h2>可核验上线时长分桶</h2>{_bar_rows(intel["longevity_buckets"], total, "#0d9488")}</section>
  </div>
  {proxy_html}
  <section class="card">
    <h2>已确认广告明细（<span id="shown">{total}</span> / {total}）</h2>
    <div class="filters">
      <input id="q" type="search" placeholder="搜索广告主、文案、标题或 Hook 类型…">
      <select id="pf"><option value="">全部平台</option>{platform_opts}</select>
      <select id="pv"><option value="">全部渠道来源</option>{provider_opts}</select>
      <select id="hk"><option value="">全部开篇 Hook</option>{hook_opts}</select>
      <select id="lb"><option value="">全部上线时长</option>{longevity_opts}</select>
      <button id="copy-md" type="button">复制筛选为 Markdown</button>
      <button id="export-csv" type="button">导出筛选为 CSV</button>
    </div>
    {kw_chips_html}
    <div id="list">{"".join(cards_html) or '<p class="muted">暂无确认样本</p>'}</div>
  </section>
  <footer>competitor-ad-teardown 离线可视化看板 · 无遥测 · 无外部脚本加载 · {html.escape(intel["compliance_note"])}</footer>
</div>
<script>
(function(){{
  var q=document.getElementById('q'),pf=document.getElementById('pf'),pv=document.getElementById('pv'),hk=document.getElementById('hk'),lb=document.getElementById('lb');
  var cards=[].slice.call(document.querySelectorAll('.ad-card'));
  var shown=document.getElementById('shown');
  function visible(){{
    return cards.filter(function(el){{return el.style.display!=='none';}});
  }}
  function apply(){{
    var kw=(q.value||'').toLowerCase().trim(),fp=pf.value,fv=pv.value,fh=hk.value,fl=lb.value,n=0;
    cards.forEach(function(el){{
      var ok=(!fp||el.dataset.platform===fp)&&(!fv||el.dataset.provider===fv)&&(!fh||el.dataset.hook===fh)&&(!fl||el.dataset.bucket===fl)&&(!kw||el.dataset.search.indexOf(kw)!==-1);
      el.style.display=ok?'':'none';
      if(ok)n++;
    }});
    shown.textContent=String(n);
  }}
  function safeCell(v){{
    var s=String(v==null?'':v);
    if(/^[=+\\-@\\t\\r]/.test(s))s="'"+s;
    return '"'+s.replace(/"/g,'""')+'"';
  }}
  var kwChips=[].slice.call(document.querySelectorAll('.kw-chip'));
  function syncChips(){{
    var cur=(q.value||'').toLowerCase().trim();
    kwChips.forEach(function(btn){{
      btn.classList.toggle('active',!!cur&&cur===String(btn.dataset.kw||'').toLowerCase());
    }});
  }}
  kwChips.forEach(function(btn){{
    btn.addEventListener('click',function(){{
      var word=String(btn.dataset.kw||'');
      if((q.value||'').toLowerCase().trim()===word.toLowerCase()){{q.value='';}}
      else{{q.value=word;}}
      syncChips();apply();
    }});
  }});
  q.addEventListener('input',function(){{syncChips();apply();}});pf.addEventListener('change',apply);pv.addEventListener('change',apply);hk.addEventListener('change',apply);lb.addEventListener('change',apply);
  document.getElementById('copy-md').addEventListener('click',function(){{
    var btn=this,lines=visible().map(function(el){{
      return '- #'+el.dataset.num+' **'+el.dataset.pub+'** ('+el.dataset.platform+' / '+el.dataset.provider+' / '+el.dataset.hook+(el.dataset.start?' / '+el.dataset.start:'')+')\\n  '+el.dataset.body.replace(/\\r?\\n/g,' ')+(el.dataset.url?'\\n  '+el.dataset.url:'');
    }});
    var text=lines.join('\\n')||'（当前无匹配样本）';
    function done(){{btn.textContent='已复制 '+lines.length+' 条';setTimeout(function(){{btn.textContent='复制筛选为 Markdown';}},1600);}}
    if(navigator.clipboard&&navigator.clipboard.writeText){{
      navigator.clipboard.writeText(text).then(done,function(){{fallback();}});
    }}else{{fallback();}}
    function fallback(){{
      var ta=document.createElement('textarea');ta.value=text;document.body.appendChild(ta);ta.select();
      try{{document.execCommand('copy');}}catch(e){{}}document.body.removeChild(ta);done();
    }}
  }});
  document.getElementById('export-csv').addEventListener('click',function(){{
    var head=['number','id','platform','provider','hook','longevity_bucket','start_date','publisher','body','url'];
    var rows=[head.map(safeCell).join(',')];
    visible().forEach(function(el){{
      rows.push([el.dataset.num,el.dataset.id,el.dataset.platform,el.dataset.provider,el.dataset.hook,el.dataset.bucket,el.dataset.start,el.dataset.pub,el.dataset.body,el.dataset.url].map(safeCell).join(','));
    }});
    var blob=new Blob(['\\uFEFF'+rows.join('\\r\\n')],{{type:'text/csv;charset=utf-8'}});
    var a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='peers-filtered.csv';
    document.body.appendChild(a);a.click();document.body.removeChild(a);setTimeout(function(){{URL.revokeObjectURL(a.href);}},1000);
  }});
}})();
</script>
</body>
</html>
"""
