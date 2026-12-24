# v3.14.0 验收说明 · 2026 年 12 月 23 日

## v3.14.0 增强与教程补齐验收

运行环境：Windows，Python 3.12.10。在 v3.13.0 实测基础上新增：`--from-relay` 零重查续跑、多文件 `--browser-import`（支持 Meta / TikTok / Google / LinkedIn）、`prepare-browser` 链接与模板生成器、`scripts/insights.py` 自动竞品速览与零外部资源离线可视化看板 `peers-board.html`、`doctor` 四渠道体检面板、`test-api` 只读探测，以及完整新手配置教程 [references/setup-guide.md](references/setup-guide.md) 与效果样张 [examples/relay-report-example.md](examples/relay-report-example.md)。

### 2026-12-24 深度增强升级 + 四渠道逐项强化实测汇总（Phase 1–4）

- **离线全量回归（Windows / Python 3.12.10）**：`test_legacy` ALL PASS，`test_audit` 16/16，`unittest discover` **539 tests OK（skipped=7 openssl）**，`check_tiktok_v330` 22/22，`check_v333` 22/22（含新增多语言 Hook/赛道识别/高频词、课程防物理词串台、候选阶段 `NEXT.md` 跨号同文提醒、三档预算 + A/B 矩阵 + 离线 `media-plan.html` 安全与 `.kw-chip` 测试）。
- **后半段全链路升级实测（`plan-ad` v2，全本地 0 联网，自动产出 `media-plan.json` / `media-plan.md` / 零外链 `media-plan.html`）**：
  - `US wicker basket`（13 条复核同行，6 品牌，`--aov 58 --margin 0.55 --currency USD`）：识别赛道 **`physical_home`（家居收纳 / 工艺品）**，Hook 分布 `材质工艺 10 / 疑问钩子 2 / 直白卖点 1`，高频词 `amish(7) / woven(7) / large(4) / laundry(3) / hamper(3)`，对标 `R10 · Amish Baskets · 328d`，保本 CPA `31.90 USD`，三档预算（保守 `63.80 USD` / 标准 `143.55 USD` / 扩量预备 `239.25 USD`），`media-plan.html` 20,613 字节、0 外链。
  - `GB dress`（8 条复核同行，7 品牌，`--aov 48 --margin 0.60 --currency GBP`）：识别赛道 **`physical_apparel`（服饰鞋包 / 穿搭）**，Hook 分布 `直白卖点 6 / 材质工艺 2`，高频词 `midi(3) / bodycon(2) / brown(2) / long(2) / neck(2)`，对标 `R7 · Mew Mews Luxe · 556d`，标缺 `tiktok`，保本 CPA `28.80 GBP`，三档预算（保守 `57.60 GBP` / 标准 `129.60 GBP` / 扩量预备 `216.00 GBP`），`media-plan.html` 20,408 字节、0 外链。
  - `BR curso`（29 条复核同行，未传 `--aov`/`--margin`）：识别赛道 **`digital_course_saas`（数字课程 / SaaS / 培训）**，葡语 Hook 分类生效（`直白卖点 18 / 促销优惠 6 / 疑问钩子 3 / 场景痛点 2`），高频词 `cursos(13) / aprender(3) / gratuito(3) / senac(3)`，**0 处物理商品禁用词**（不含 `材质纹理`/`穿戴`/`柳编`/`面料`/`开箱`/`包装`），零虚构金额（仅公式与命令），`media-plan.html` 17,955 字节、0 外链。
- **真实联网实测（均零 Scavio 调用，零密钥）**：
  - **Phase 1（渠道 1 官方公开 API）**：`test-api --country DE --platform all`（Snapchat `ok` 10 条 5,094 ms，Meta/TikTok `skipped` 带中文提示）；`test-api --country US --platform all`（3 平台全数干净拦为 `unsupported_country`）；`DE` 4 品牌（Zalando/ASOS/SHEIN/Mango）Snapchat 免密钥 **`30 / 30` 达标**（12 次请求，3 发布者，自动跳过 Ch2–4）。
  - **Phase 2（渠道 2 免费公开 `lookup`）**：`BR curso` **`30 / 30` 达标**（FB 15 + TT 15，28 发布者，36/78 请求，自动跳过 Ch3–4，复核留 29 条并生成看板）；`GB dress` 1/30（`ad_repository:1`，`sprites.ai` 404）；`US wicker basket` 0/30（9 源全读无错，精准归因 `filtered_out:6` / `all_filtered_or_duplicate`）；`DE Zalando --platform all` **真实 Ch1→Ch2 交接 9/30**（Snapchat 7 + FB 1 + TT 1，3 平台全命中 `missing: []`）。
  - **Phase 3（渠道 3 宿主浏览器可见导入）**：英国女装 `GB dress` 正常浏览官方 Meta 广告库（约「超过 50,000 条结果」，提取 29 张可见卡），通过 `--from-relay` 零重查续跑（`checks: 0`）由 1 条升至 **11 条候选**（Ch3 `host_browser_meta:10`，中文日期 `开始投放` 自动解析，标题回退救回 7/7 真实女装），人工复核留 **8 条 / 7 品牌**（**5 条 `90d+` 长跑常青**），生成 `peers-board.html`（21,595 字节，零外链，含 Hook/时长筛选及 CSV/MD 导出）；TikTok 诚实标缺（`missing: ["tiktok"]`）。
  - **Phase 4（渠道 4 Scavio 付费增强，默认关，经用户授权实盘真跑）**：基于美国柳编篮 `--from-relay` 续跑（`--scavio-approved --scavio-max-credits 2`），13 秒内实耗 **2 / 2 积分**（账户剩余 **120**），新增 **16 条**去重候选（过滤/去重 26 条），总候选从 **11 → 27 / 30**；`diagnostic.json` 零检索词泄露，全部输出文件 **`SCAVIO_API_KEY` 零泄密**；人工复核保留 **13 条真实商业柳编篮广告 / 6 个独立发布者**（Ch3 `host_browser_meta: 8` + Ch4 `scavio_api: 5`，**13/13 含有效日期，其中 7 条 `90d+` 长跑常青**），生成 `peers-board.html`（27,734 字节，零外链）。离线模拟另全覆盖 429 部分保留立即停跑、余额耗尽与计费异常熔断、401 鉴权失败、`redaction_failed` 禁吞。
- **未测受控路径披露**：实盘带密钥的 `META_AD_LIBRARY_TOKEN` 与带审批凭据的 `TIKTOK_COMMERCIAL_TOKEN` 未在本轮联网调用，仅完成离线契约与错误/脱敏回归验证（**Snapchat 免密钥官方 API、免费 `lookup`、宿主浏览器可见导入、付费 Scavio 现均已完成真实联网实测**）。

## 历史记录：v3.13.0 默认四渠道接力试验（2026 年 12 月 23 日）

运行环境：Windows，Python 3.12.10。无广告 API 密钥、无 Scavio 调用。

### 美国柳编篮真实四渠道接力实测（2026-12-23）

命令：`lookup --country US --term "wicker basket" --term "willow basket" --platform facebook --goal 30 --browser-import us-wicker-browser.json`

| 顺序 | 渠道 | 状态 | 新增（去重） | 过滤/去重 | 累计 | 说明 |
|---:|---|---|---:|---:|---:|---|
| 1 | 官方公开 API | `skipped` | 0 | 0 | 0 | `meta_official_commercial_unsupported_country`（US 不开放商业广告 API） |
| 2 | 免费公开 `lookup` | `no_match` | 0 | 0 | 0 | 18 次公开来源请求全部读取成功（`bigspy.com` 5/5、`adsrepository.com` 9/9、`openadlibrary.com` 1/1、`sprites.ai` 1/1、`whatscales.io` 1/1、`mediaadslibrary.com` 1/1），无合格 US 柳编篮样本 |
| 3 | 宿主浏览器可见导入 | `ok` | **11** | 9 | **11** | 宿主正常浏览 Meta 广告资料库（`country=US&q=wicker basket`，界面显示约 440 条结果，提取 20 张可见卡片）后导入，去重/过滤 9 条 |
| 4 | Scavio（付费可选，默认关） | `awaiting_user_approval` | 0 | 0 | 11 | 差 19 条，预计消耗 **1 积分**（`1 积分/次`）；未自动调用，输出 `AWAITING_SCAVIO_APPROVAL` 等待用户确认 |

- **人工 `confirm-market` 复核**：11 条候选中剔除古董孤品（#3）、零食礼篮故事（#4）与拼图（#11），保留 **8 条**真实商业编织篮广告（3 个发布者名称：`Ourlittlepieceofidahome和Creator Finds IQ`、`Amish Baskets`、`The Basket Lady`），生成 `peers.json`、`peers.csv` 与含接力明细表的 `reference.md`。
- **说明**：第 3 渠道仅为正常浏览官方公开页面后导入可见卡片，零脚本批量抓取、零绕反爬。未在开源包内内置无头爬虫。

## 历史记录：v3.12.0 官方公开 API 优先试验（2026 年 12 月 23 日）

运行环境：Windows，Python 3.12.10。无浏览器、无登录、无广告 API 密钥、无 Scavio 调用。

### 免密钥官方 API 实测（2026 年 12 月 23 日）

| 案例 | 命令口径 | 请求次数 | 官方 API 命中（去重） | 复核保留 | 退出码 | 结果 / 边界 |
|---|---|---:|---:|---:|---:|---|
| 德国 Zalando（Snapchat 官方） | `--country DE --term Zalando --platform snapchat --official-only --goal 30` | 4 | 7（`official_api`，4 页共 40 条原始预览去重后） | 5（抽核 `confirm-market` 生成 `peers.json`/`peers.csv`） | 2 (`BELOW_GOAL`, `NEED_REVIEW`) | 免密钥真实连通 `adsapi.snapchat.com`，过滤 `impressions_map["de"] > 0`；同文案版本按 identity 去重 |
| 英国 Snapchat 区域拦截 | `--country GB --term dress --platform snapchat --official-only` | 0 | 0 | - | 2 (`GAP_PLATFORM`, `NOT_ATTEMPTED`) | 拦截并返回 `snapchat_official_commercial_unsupported_country`（实测初探 `GB` 返回 HTTP 400） |
| 美国 Snapchat 区域拦截 | `--country US --term "willow basket" --platform snapchat --official-only` | 0 | 0 | - | 2 (`GAP_PLATFORM`, `NOT_ATTEMPTED`) | 拦截并返回 `snapchat_official_commercial_unsupported_country`（实测初探 `US` 返回 HTTP 400） |
| 英国女装（无 Token 严格官方） | `--country GB --term dress --official-only --goal 40` | 0 | 0 | - | 2 (`GAP_PLATFORM`, `BELOW_GOAL`, `NOT_ATTEMPTED`) | 零第三方请求；返回 `meta_official_token_missing`、`tiktok_official_token_missing` |
| 美国柳编篮（无 Token 严格官方） | `--country US --term "willow basket" --official-only --goal 40` | 0 | 0 | - | 2 (`GAP_PLATFORM`, `BELOW_GOAL`, `NOT_ATTEMPTED`) | 零第三方请求；返回 `meta_official_commercial_unsupported_country`、`tiktok_official_commercial_unsupported_country` |

> 说明：未提供 `META_AD_LIBRARY_TOKEN` 或 `TIKTOK_COMMERCIAL_TOKEN` 时，Meta/TikTok 官方 API 通道仅通过 `tests/test_v3120.py` 离线契约回归验证，未做带密钥联网实测；Snapchat 免密钥实测初探时发现 `GB`/`US` 返回 HTTP 400、`DE` 返回 HTTP 200 且使用 `impressions_map`（希腊为 `el`）与 `paying_advertiser_name` 等 snake_case 字段，已据此完成适配与回归更新。

## 历史基线：v3.11.0 免费检索试验（Linux，2026 年 12 月 23 日）

当前文件沿用 3.11.0 版本号。原版结果见下节。这里列出开发期间在 Linux 上用 Python 发起的真实查询。未启用浏览器、登录或广告服务密钥，无 Scavio 调用。按北京时间记录日期。各批独立查找，未将第二轮或他国结果加进首轮。广告有明确的市场记录也可能在其他地区出现。

| 案例 | 目标 | Facebook 保留 | TikTok 保留 | 主要依据 |
|---|---:|---:|---:|---|
| 英国女装 | 40 | 4 | 1 | 三条第三方定向记录、一条展示记录和一条官方多地记录 |
| 美国柳编篮 | 40 | 0 | 0 | 公开检索无合格样本。单凭 wicker 或 woven 不足以证明柳条 |
| 巴西课程 | 45 | 20 | 12 | 45 条存档候选，排除词义不符、泛提及等 |
| 巴西房产服务 | 45 | 28 | 3 | 45 条存档候选，剔除金融产品和相邻服务等。某个详情返回 503，未计入 |
| 英国手游 | 60 | 32 | 8 | BigSpy 公开卡片 |
| 美国手游 | 100 | 32 | 1 | BigSpy 公开卡片 |

以上是复核保留数。公开卡片有地区标签，不能证明品牌单独定向该国。部分素材有不同语言版本。美国和英国的集合存在相同编号，不跨市场加总。补查英国女装时另给 9 个 TikTok 链接，核实 1 个目标市场详情，该项没有补进 5 条单轮成绩。未达到稳定的 30 条门槛。

### 复测方式

把对应 JSON 存到项目外的文件。国家用两位代码，命令从解压后的项目目录执行，每次使用新目录。默认只用 Python 标准库。小词可能为零，来源改版或网络问题会导致数字变化。提交链接的单独核验不作为自动发现成绩。

**英国女装**　`../brit.json`

```json
{"local": ["dress", "dresses", "womenswear", "women's clothing"], "aliases": ["blouse", "leggings", "skirt", "suit", "jeans", "women's", "dress", "trousers", "bodysuit", "shapewear"], "brands": ["Halara UK", "The Walk In Wardrobe Online", "Cider", "Blakely Clothing Co", "Fashion Nova", "Suertella", "Halara", "White Fox Boutique", "SHEIN Curve", "SHEIN"], "exclude": ["address", "dress shoes", "wedding dress cleaning", "dressing room", "dress code", "dressing table", "fancy dress", "children", "doll", "kids"], "topic": "womens-clothing", "context": ["fashion", "womenswear", "midi dresses"]}
```

```sh
python scripts/teardown.py lookup --country GB --term "women's clothing" --goal 40 --category fashion --recipe ../brit.json --out ../run-brit
```

**美国柳编篮**　`../us.json`

```json
{"local":["willow basket","wicker basket","willow baskets","wicker baskets"],"aliases":["woven basket","wicker","willow","laundry hamper"],"require":["willow","wicker","woven","handwoven"],"exclude":["basketball","basket battle","shopping cart","corn kernels","course and kit","sweater","weaving class"],"topic":"laundry hamper","context":["storage basket","woven basket"],"brands":["Amish Baskets","The Basket Lady"]}
```

```sh
python scripts/teardown.py lookup --country US --term "willow basket" --goal 40 --recipe ../us.json --out ../run-us
```

**巴西课程**　`../curso.json`

```json
{"local":["curso","cursos"],"aliases":["capacitação","aulas online"],"require":["curso","cursos","capacitação","aulas","curso online"],"exclude":["concurso público","curso de vida","percurso","no curso da"]}
```

```sh
python scripts/teardown.py lookup --country BR --term curso --goal 45 --catalog off --recipe ../curso.json --out ../run-curso
```

**巴西房产服务**　`../imovel.json`

```json
{"local":["imóvel","imóveis"],"aliases":["apartamento","apartamentos"],"require":["imóvel","imóveis","apartamento","apartamentos"],"exclude":["curso","corretores","tráfego pago","empréstimo","consultoria de marketing"]}
```

```sh
python scripts/teardown.py lookup --country BR --term imóvel --goal 45 --catalog off --recipe ../imovel.json --out ../run-imovel
```

**美国手游**　`../games.json`

```json
{"local":["game","games","gaming","mobile game","gameplay","play","gamer"],"aliases":["puzzle","merge","RPG","strategy","kingdom","match","battle","level","arcade","simulation"],"exclude":["gaming chair","video game console","gift card"]}
```

```sh
python scripts/teardown.py lookup --country US --term "mobile games" --goal 100 --catalog games --catalog-only --recipe ../games.json --out ../run-games
```

英国手游用相同配方，将美国手游命令的 `US` 换为 `GB`，目标改为 `60` 并更换输出目录。阅读 `NEXT.md` 与 `candidates.csv` 后，运行 `python scripts/teardown.py confirm-market --out ../run-brit --keep`，在末尾补实际保留编号。不要套用其他轮次的序号。复核结果保存在 `peers.json`。

离线运行 `python -B tests/run_tests.py`。新增 `tests/test_search_coverage.py` 验证地区名单、可见广告标题、发现页与原页一致性、重复记录、手动链接输入与请求上限。单元测试使用虚构样例，不能代替联网实测。

## 3.11.0 原版的英国女装与宿主搜索

2026 年 12 月 23 日（北京时间）。使用可联网的 Linux Python 环境，无浏览器、无平台登录、无广告 API 密钥，未使用 Scavio。以下按开发期间独立轮次记录。目标 40 条为 Facebook 和 TikTok 合计。只有产品、市场和来源均核对过的记录才计数。

| 实际操作 | 检查次数 | 英国 Facebook | 英国 TikTok | 解释 |
|---|---:|---:|---:|---|
| v3.10.1 对照 | 15 | 1 | 0 | women's clothing 和 womenswear 在 Ad Repository 均为零。dress 找到一条 Temu Europe。另有图库返回 404 |
| 扩展商品词和来源 | 39 | 1 | 0 | 另查 dresses、maxi dress、midi dress、women's fashion、blouse，补查服装分类。两平台各读五页 BigSpy。dress 与 dresses 指向同一编号 |
| 使用 --follow-up 补查 | 39 | 新增 0 | 新增 0 | 续查 leggings、skirt、women's jeans、cardigan、jumpsuit、bikini、bra、swimwear。两条 Sprites 单页进入独立创意区，其中一个额外图库请求返回 404 |

两次出现的 [Temu Europe 存档](https://www.adsrepository.com/ads/1e9eab91-2a3e-425d-83ed-850e807c4f88) 去重后只有一条。来源标签只能证明观察到的展示地。[JD Williams](https://www.sprites.ai/jd-williams-ads/ad/2518299515297608) 和 [Club L London](https://www.sprites.ai/club-l-london-ads/ad/1037734035481631) 的来源页、Meta 编号、回链、署名和正文可交叉核对。单独测试其中一条广告的 Facebook 官方链接时收到 HTTP 403，停止该站访问。两个镜像均缺国家依据。两次读取相同详情只计两条参考，不加到英国结果中。

在真实查询目录中，分别选择一条已复核英国样本和一条跨市场创意，完成单稿、素材建议、报告生成和文件复验。没有执行真实投放或声称实看视频。本轮没有复现豆包环境中的超时和 503。超时、网关重试、拒绝不重试、官方弹窗核对及冲突都另用虚构页面做了离线测试。

### 如何复查

1. 复现基线配方时将 local 设为 `["women's clothing", "womenswear"]`，aliases 设为 `["dress"]`。按英国当地品名继续拓展。按不同业务边界填写 require 和 exclude，检查邻品与男女款误匹配。
2. 运行 `python scripts/teardown.py lookup --country GB --term "women's clothing" --recipe ../uk.json --goal 40 --out ../uk`。读取 `diagnostic.json` 的 coverage、reason_codes 和 `NEXT.md`。按当次实际编号复核，不能照抄此前编号。
3. 补查新词使用新目录和 `--follow-up ../uk`。允许宿主搜索时，按[公开检索说明](references/public-lookup.md)提交本次实际找到的地址。禁止绕过访问限制。
4. 离线运行 `python -B tests/run_tests.py`。`tests/test_v3110.py` 单独覆盖来源失败、回流、单例简版、语境提醒和字段聚合。旧版验收记录保留如下。

## 3.10.1 文档修订

本次修订同步了中英文 README 和下方的实测记录。联网数据来自 v3.10.0 的各次独立查询，数量按 Facebook 和 TikTok 合计。v3.10.1 沿用原有查询逻辑。

## 3.10.0 批量查询与来源核验

2026 年 12 月 23 日（北京时间）。测试环境为可运行 Python 的 Linux，未启动浏览器，未登录平台，未配置广告密钥，未使用 Scavio 或付费额度。离线复测运行 `python -B tests/run_tests.py`。`test_v3100.py` 以本地构造样本复现 100 条记录，检查平台调度、广告编号、同一帖子、分页边界、伪造链接、卡片字段、访问受限、目录中断、CSV 和确认结果。离线容量测试不代表联网可以查满 100 条。

| 单次联网查询 | 检索到的候选 | 复核后 Facebook / TikTok | 口径 |
|---|---:|---:|---|
| 巴西课程培训 | 38 | 17 / 15 | 32 条单条存档详情，28 个广告主名称。覆盖语言、技术和其他课程，不能推断同一细分行业的共性 |
| 巴西房产服务 | 38 | 27 / 3 | 保留 30 条单条存档详情，29 个广告主名称。包括房产买卖、出租和估价服务 |
| 英国手游（目标 100 条） | 40 | 32 / 8 | 只保留 40 条带独立编号的 BigSpy 公开卡片，27 个广告主名称。包括同一产品的多语种版本 |
| 英国手游（目标 30 条） | 30 | 26 / 4 | 保留 30 条 BigSpy 公开卡片，19 个广告主名称。全部 30 个编号均在目标 100 条的结果中，两轮不能相加 |
| 巴西香水首轮 | 26 | 14 / 6 | 目标 40 条，保留 20 条，含香水分装 |
| 巴西香水复测 | 15 | 4 / 5 | 目标 42 条，中途检索页 HTTP 503，另有 42 个未核链接。两轮有重叠，不相加 |
| 美国柳编篮 | 0 | 0 / 0 | 目标 30 条，常规批量查询 28 次来源检查。另有地区未核的 Meta 创意三条。独立补查 BigSpy 电商两平台各五页，仍未取得合格样本 |

以上是真实开发期间不同轮次的记录。请求结果随平台、时段和网络变化。课程复核去掉 6 条含义不符、关联不清或与其他账号重复的记录，低于本次指定的 38 条。免费存档里标注的展示地不证明实际定向。英国手游的卡片编号指向公开采集站记录，不能当成平台广告编号。

### 怎样复测

使用新目录。第一条是巴西课程的最小示例。实际查询另外使用了 `--recipe`，以 `curso`、`cursos` 为当地词，`capacitação`、`aulas online` 为补充，排除了 `concurso público`、`curso de vida`、`percurso`、`no curso da`。巴西房产案例使用 `imóvel`、`imóveis`、`apartamento` 和 `apartamentos`。英国案例使用 `game`、`games`、`gaming`、`mobile game`、`gameplay`、`play`、`gamer` 等词并补充游戏类型。美国案例使用 `willow basket`、`wicker basket` 及复数、编织方式、收纳用途和品牌词。请按当次产品和语言筛选，不能照抄历史保留编号。

```sh
python scripts/teardown.py lookup --country BR --term curso --goal 38 --out ../br-courses
python scripts/teardown.py lookup --country US --term "willow basket" --goal 30 --out ../us-willow
python scripts/teardown.py lookup --country BR --term "imóveis" --goal 38 --out ../br-property
python scripts/teardown.py lookup --country GB --term game --goal 100 --catalog games --catalog-only --out ../gb-games
```

额外验证欧洲公开基准的德国品牌词，返回一条具备 Facebook 广告编号的品牌线索。已知 PiPiADS 美国运动品牌档案页可筛出两条不同文字的地区线索。两项均未计入合格广告。观察到另有部分公开关键词索引的链接已失效，没有集成这些失效路径。

下方为历史版本记录，旧版请求上限不适用于新批量模式。

## 3.9.0 扩展搜索与真实交付

2026 年 12 月 22 日，Linux、Python 3.12。实际通过公开 HTTPS 读取页面，未启动浏览器，未登录平台，未使用广告 API 密钥、付费接口或 Scavio 额度。来源可能变化，核验方法可复用，命中数字不能作为固定预期。

| 本轮对照 | Facebook 保留 | TikTok 保留 | 结果说明 |
|---|---:|---:|---|
| US · 柳编篮 | 0 | 0 | 首轮排除拼画、购物车等误命中。续查增加 handwoven basket、willow baskets、woven baskets、laundry hamper 及品牌，未发现可核地区的合格同行。最终排除规则复测达到 16 次检查上限，覆盖不完整。另取得两家品牌的三条 Meta 创意线索 |
| BR · 车险 | 1 | 1 | 首轮共享存档请求超时，已停止该站。后续独立复测每平台上限一条，Creditas Seguros 与 Loovi 通过产品核对 |
| BR · 香水 | 1 | 2 | 搜索和复核区分相邻品、赠样与分装。四条详情候选中保留三条，TikTok 两条属同一品牌 |
| MX · 职业培训 | 2 | 1 | 宽品类参考，包括安保、牙科器械和 Excel 课程。三者不视为同一细分市场 |
| AU · 咖啡 | 未请求 | 1 | 额外提供已有 TikTok Top Ads 官方详情链接并核验。并非从关键词自动找到 |

美国样本使用 Sprites 的公开页面。只作其他市场的文案参考，不能凭 wicker 或 woven 就判定原料是柳条。WhatScales 的品牌探测也可能返回 404，复测通过公开目录与已知 Javy Coffee 品牌页验证六条带 Meta 回链的创意。PiPiADS 返回过同词游戏，已排除。SocialPeta 公开列表可读取，本轮没有匹配目标的实证。没有把创意线索并入目标市场计数。

`--history` 写入墨西哥复核项，`--cache-days 0` 同日读取三条且未发请求。查询的新增命中数为零。旧版 Scavio 增强继续通过离线回归，未进行付费联网测试。

### 独立复测

每次使用新目录。运行 `python tests/run_tests.py` 复测离线场景，新增 `tests/test_v390.py` 覆盖跨平台调度、品牌单独命中、换词、隐蔽文本、分层、续查、历史范围、失效与篡改。按[免费扩展手册](references/expansion.md)准备按需替换的本地词和排除项。以下命令需要联网，仅供有权读取公开页面的环境执行，不要求浏览器、广告密钥或付费服务。

```sh
python scripts/teardown.py lookup --expand --term "柳编篮" --country US --out ../run-us
python scripts/teardown.py lookup --expand --term "车险" --country BR --limit 1 --out ../run-br
python scripts/teardown.py lookup --expand --term "香水" --country BR --out ../run-beauty
python scripts/teardown.py lookup --expand --term "职业培训" --country MX --out ../run-mx
```

实际筛选还用到 `--recipe`。美国最终复测的输入如下。巴西香水使用 `local` 的 perfume、`aliases` 的 perfumaria 和 `exclude` 的 Downy、amaciante、grátis、BRASILSEMCUSTOS。墨西哥使用 curso、capacitación 并排除 concurso。车险使用 seguro auto、seguro de carro 并排除 seguro saúde。产品复核由执行 AI 完成，保留编号以当轮结果为准。

```json
{"local":["willow basket","wicker basket"],"scenes":["wicker","basket"],"require":["willow","wicker","handwoven","woven","weave"],"exclude":["corn kernels","add to basket","basketball","course and kit","sweater","weaving class"],"topic":"laundry hamper","context":["storage basket","woven basket"],"brands":["Amish Baskets"]}
```

### 历史版本


## 3.8.0 多行业验收

2026 年 12 月 22 日在 Linux、Python 3.12 实际访问公开页面。无浏览器、无广告密钥、无付费接口。候选数按单条详情计，不等于独立公司数。原始数据和语音模型不随包分发。

| 市场和检索词 | Facebook / TikTok 详情候选 | 复核后与交付结果 |
|---|---|---|
| BR · seguro auto | 2 / 1 | 保留三条车险存档，两个署名，生成文案与投放测试方案 |
| BR · perfume | 2 / 2 | 排除洗护和赠样活动，各平台留一条，生成测试方案 |
| MX · curso | 2 / 1 | 三条职业培训存档，课程不同，只分析写法，生成测试方案 |
| AU · coffee | 未请求 / 1 | 通过 --links 提供已知 TikTok 官方详情 7360523332113055752。核对封面、十张帧、约 22 秒音频、商品分类页和网站署名后通过单例完整报告验收 |
| US · wicker basket | 0 / 0 | 两边可访问，未取得匹配详情。未生成同行报告 |

咖啡案例没有验证自动发现官方链接，也没有验证广告仍在投或网站主体之间的独立性。参考方案由 AI 依据本轮样本填写。四份报告的预算都采用明确标注的假设输入，未拉取实际账户数据。空复核表被拦截。用本地 GGML tiny 处理配乐和另一个中文语音片段，有时间戳，也有错词。转写只作草稿。

执行 `python tests/run_tests.py` 做离线回归。新增 test_v380.py 覆盖复核交接、来源隔离、缺样、错误等式、金额精度、累计限额、质量、归因、预算增幅、静态表单与音频边界。准备复测时先读[运行手册](references/plan.md)。网络结果随时间变化，不能把上表当作固定断言。

## 3.7.2 离线回归与发布检查

- CI 固定使用 Ubuntu 24.04，以保留 Python 3.9 的最低支持版本。Windows 和 macOS 沿用各自的 latest 镜像。每个平台都运行 Python 3.9、3.12 和 3.13，不因单个任务失败而取消其他任务。
- Windows 将同名环境变量的大小写写法视为一个变量。代理测试通过真实环境验证 HTTPS_PROXY 优先于 ALL_PROXY，在可区分大小写的独立映射中验证小写优先。
- Scavio 导出使用 UTF-8 和 LF。仅当公开导出的文件摘要与对应内容的 LF 或旧版 CRLF 表示完全匹配时，才允许交接临时素材地址。测试覆盖新导出、旧版 Windows 导出和内容不匹配。
- [GNU 官方文本](https://www.gnu.org/licenses/agpl-3.0.txt) 是 LICENSE 的唯一内容。离线测试核对原始字节的 SHA-256、首行标题、NOTICE.md 中英文声明和双语 README 的许可标识。请保留源码根目录的 .gitattributes，避免 Windows 检出时改变许可证换行。
- 在 Linux 上分别用 Python 3.9.25、3.12.16、3.13.5 运行完整离线入口，每次 371 项单元测试通过，另含旧版、审计和两组专项检查。Licensee 10.1.0 本地识别为 AGPL-3.0，匹配方式为 Exact。推送后仍需核对 GitHub 的实际结果。

## 正式包复测方法

在解压后的源码目录运行 `python tests/run_tests.py` 做离线检查。按 [快速上手](START.md) 在独立目录运行两次联网对照。也可用 `python tests/live_lookup.py --execute --term "seguro auto" --country BR --out ../isolated-br` 隔离运行。需要联网许可，不需要广告 API 密钥、浏览器或付费服务。

先看 diagnostic.json 的 build 是否为 3.9.0。分别查看每个平台的 checks，确认搜索、详情是否实际读取。初筛按次记录，不能当作去重样本。counts 中的 matches 是详情候选条数。最后看 NEXT.md，运行 confirm-market 并读 peers.json。对照词只用于检验程序，不要拿其他国家或产品的结果填补业务缺口。

## 带认证代理的复测反馈

使用者在另一个运行环境复测了 v3.7.0-netcheck2 候选包。该环境沿用代理认证后，巴西 `seguro auto` 的 Facebook 初筛 9 条、核对详情后 2 条，TikTok 初筛 2 条、核对详情后 1 条。美国 `wicker basket` 的两个检索页都已读取，均无匹配。以上是使用者提供的候选包结果。公开样本会变化，数字不作为自动验收的固定目标。正式包沿用这套代理传输逻辑。

# v3.7.0 免费查询实测记录

## 3.7.0-netcheck2 复测 · 2026 年 12 月 22 日

本次在 Linux、Python 3.12 的运行环境验证，未在 Muse 的环境或用户的 Windows 电脑上运行。联网使用宿主原有的 HTTP CONNECT 出口。未启动浏览器，未使用广告账号、广告密钥、演示数据或付费接口。

| 条件 | Facebook | TikTok | 结果 |
|---|---:|---:|---|
| BR / seguro auto | 2 | 1 | market_matches，复核后保留 3 条第三方存档，2 个品牌 |
| US / wicker basket | 0 | 0 | no_match，两个平台均读到搜索页，未匹配到合格记录 |

网络是否可用与具体关键词是否有记录分开判断。不能根据上次的 unsupported_proxy 确定 Muse 具体用哪种协议。请按 START.md 复测并看 diagnostic.json 的 build、network、codes 和 checks。仅提供展示地的存档无法证明定向。

tests/test_egress.py 使用本机成对套接字、临时证书和虚构的代理账号，验证 HTTP、HTTPS、SOCKS5、SOCKS5H 到单条 HTTPS 请求的传输、证书拒绝、凭据隔离和禁止回退。仅其中的本地 TLS 集成测试需要 openssl 命令。代理兼容测试没有使用外部代理服务，不代表已在 Muse 的实际网络中成功。下文是早先版本的历史记录。

## 3.7.0-netcheck 补充实测 · 2026 年 12 月 22 日

在同一个 Linux 环境里用 v3.7.0 原包和排查副本做对照。未使用浏览器、账号、广告密钥、付费服务或预填链接。环境已配置可信 HTTPS 出口。未进入 Muse 环境。

| 本轮实际执行 | Facebook | TikTok | 说明 |
|---|---:|---:|---|
| 原包默认查询，BR / seguro auto | 0 | 0 | 域名解析失败，共用存档停止，未再发起 TikTok 检索 |
| 原包显式使用已有出口，BR / seguro auto | 2 | 1 | 读到第三方广告详情 |
| 排查副本默认配置，BR / seguro auto | 2 | 1 | 自动沿用同一出口，按商品复核保留 3 条 |
| 排查副本默认配置，US / wicker basket | 0 | 0 | 两平台的存档搜索页均已读取，no_match |

本次复测未覆盖用户实际所在环境。数据和访问条件会变化。下文保留原版发布时的记录，历史测试项数与排查副本分开。源码包可执行 `python tests/live_lookup.py --execute --term "seguro auto" --country BR --out ../test-br`，测试命令需要能启动隔离的 Python 子进程。只排查查询可直接运行 START.md 的命令。

## 原版记录

2026 年 12 月 22 日。使用 Linux 和 Python 3.12.16。仅发送公开 HTTPS 请求。本轮未使用浏览器、登录会话、API 密钥或付费服务。

## 复核结果

四组查询两边都留下了相关广告，共 10 条平台记录。它们来自第三方收录的展示记录，国家指采集者看到广告的地点。不能当作广告主设置的投放定向，不能据此计算当前市场份额。Loovi 的两条是同一品牌。表内仅链接逐条复核保留的单条来源。

| 国家及行业 | 实际关键词 | Facebook | TikTok | 结果 |
|---|---|---|---|---|
| 巴西 · 香水 | `perfume` | [Agustin Fernandez](https://www.adsrepository.com/ads/0275d986-e4b5-4e6d-91b6-004e075c1513) | [Mawwal Arabia BR](https://www.adsrepository.com/ads/c0c60b4a-b5bd-4a4d-96fe-ca559fac57cd) | 双平台有样本 |
| 巴西 · 技术课程 | `curso` | [Printer Help](https://www.adsrepository.com/ads/b3b00f52-e5df-4c8a-a94b-5c2f8cfae892) | [Expert Cursos](https://www.adsrepository.com/ads/73fdc801-c421-43e1-9673-bce29b259c28) | 双平台有样本 |
| 巴西 · 保险宽词 | `seguro` | 0 条 | [Loovi](https://www.adsrepository.com/ads/b243b874-76b2-4c0b-89be-5916b47c5d0f)、[Suhai Seguradora](https://www.adsrepository.com/ads/5bfab2ca-dd00-47fd-88a6-2190fa23c875) | 缺样本 |
| 巴西 · 汽车保险 | `seguro auto` | [Creditas Seguros](https://www.adsrepository.com/ads/200c63a4-3645-47d3-822b-e45d4828098c)、[Loovi](https://www.adsrepository.com/ads/26836ccf-7bba-43d8-9670-d96e435df7c8) | [Loovi](https://www.adsrepository.com/ads/b243b874-76b2-4c0b-89be-5916b47c5d0f) | 双平台有样本 |
| 墨西哥 · 职业课程 | `curso` | [Cofes Cursos de proteccion y seguridad](https://www.adsrepository.com/ads/f419af98-1405-43aa-b931-f6cdf4574cfe)、[Happy Tooth](https://www.adsrepository.com/ads/e76af944-e4be-4d31-94b4-d2cc96b30b97) | [santander\_mexico](https://www.adsrepository.com/ads/3a70a988-7968-46cd-a1a3-f99c9a55bcb3) | 双平台有样本 |
| 美国 · 编织篮 | `wicker basket` | 0 条 | 0 条 | 缺样本 |
| 美国 · 游戏鼠标 | `mouse` | 0 条 | [Xen Vermax](https://www.adsrepository.com/ads/dc2805ae-53f9-49f1-826b-d4ae7aa7dd0f)、[Xen Bewitching](https://www.adsrepository.com/ads/aa988f92-2492-4fcc-a5f5-33d07d6841bc) | 缺样本 |
| 英国 · 精华液 | `serum` | [Beauty of Joseon : 조선미녀](https://mediaadslibrary.com/ad/beauty-of-joseon-1518247640134779) | 0 条 | 缺样本 |

以上是开发与安装复测中选定的八组证据。没有做随机抽样，不能计算全行业成功率。英国精华液一组额外提供了本次联网搜索发现的 TikTok 详情网址，该页面未返回可核对的官方广告。其余七组只传国家、关键词和新目录。没有预填广告编号或从包内演示数据回填。

正式打包前用 v3.7.0 新安装的副本重新发起两次无链接、无账号查询。巴西 `seguro auto` 仍取得 Facebook 2 条、TikTok 1 条，复核保留 3 条。美国 `wicker basket` 返回双零，检索和复核均按缺口退出。没有把负例算作广告命中。

## 为什么有些结果没算

- 香水复核排除了洗衣产品、赠品活动。课程按职业技能培训类别匹配，不能据此断言课程主题和买家完全相同。
- 巴西 `seguro` 同时用于表达“安全”和社会保险。宽词下 Facebook 两条均不合格，改用车险短语后找到了同类广告。原来的缺口仍保留。
- 美国 `wicker basket` 两个公开列表都未返回可核实的单条记录。扩大到一般收纳篮也不能证明是柳编。美国鼠标的 Facebook 记录虽然写了 Seen in United States，原页标注的是阿根廷市场域名。按保守原则排除，并在后续代码中增加区域域名冲突检查。
- 另测美国披萨，发现巴西雷亚尔价格；美国咖啡结果混入菲律宾品牌账号。增加货币和品牌地域冲突过滤后仍要求执行者复核实际市场。无直接地区证据时禁止从品牌、币种、语言、落地页猜测定向。
- 其他探路结果包括美国 `gaming` 和南非 `insurance`，均只拿到 TikTok 样本。巴西 `carro` 混有二手车、保险和行车相关产品，不能当作双平台二手车卖家。英国 `boot` 单平台核对了 [GRASSMEN](https://mediaadslibrary.com/ad/grassmen-1480454697518275) 的 Facebook 版位和第三方定向字段。
- TikTok 另通过宿主搜索发现并用无浏览器脚本复核了 [Neubrain 官方地区与广告文案](https://ads.tiktok.com/business/creativecenter/topads/7342315962610253825/pc/en)。官方搜索不属于纯 Python 自动发现路线。Meta 官方搜索页在本次环境返回 HTTP 403，未绕过限制。

## 复测办法

安装或解压后，使用新的输出目录。下面的联网验收清空子进程账户环境，把 HOME、USERPROFILE 和 PATH 指向空目录，拒绝子程序启动、浏览器库、凭据请求和付费适配器。保留受信任的 CA 证书。本次环境由运营方提供已有的可信出站网络，执行时加了 `--proxy`。允许直接出站的机器用默认命令。禁止为重试而更换身份或出口。

```sh
python tests/run_tests.py
python tests/live_lookup.py --execute --term perfume --country BR --out evidence-perfume
python tests/live_lookup.py --execute --term "seguro auto" --country BR --out evidence-auto
python tests/live_lookup.py --execute --term curso --country MX --out evidence-training
python tests/live_lookup.py --execute --term "wicker basket" --country US --out evidence-weaving
```

联网测试成功只代表有平台、广告主体、正文、国家和关键词证据。运行者还要阅读每份 NEXT.md，执行 `python scripts/teardown.py confirm-market --out 本轮目录 --keep` 加上复核过的本轮序号。没有合格记录时不加序号。程序将保留项和缺少的平台写入 peers.json。命令返回 2 表示缺样本。每次检索结果都可能变化。

本机离线回归通过 408 项，含 335 项 unittest、13 项基础检查、16 项审计和两组各 22 项兼容性检查。仅在 Linux 运行，不声称已完成其他操作系统的 CI。Scavio 增强保留，本次未发付费请求。旧版本验收记录沿用各自旧口径。

# v3.6.0 无浏览器查询验收

2026-12-22 · Linux · Python 3.12.16

## 实际查到的结果

从商品词发起，不传广告编号。两轮均运行了 `tests/live_lookup.py`。这些是公开存档样本。地区输入是用户检索意图，不能视为所有结果的投放市场。没有把存档计入目标地区官方广告统计。

| 查询词和地区 | Facebook | TikTok |
|---|---|---|
| coffee，马来西亚 | Crush 存档 [Blackout Coffee Co.](https://trycrush.ai/ad-library/ad/675848632125409) 和 [Joker Specialty Coffee](https://trycrush.ai/ad-library/ad/1332469701288728)。有 Facebook 版位、广告编号和 Meta 回链，地区未核 | 读取广告主索引后找到 [ZUS Coffee](https://www.pipiads.com/tiktok-ads-examples/ZUSCoffee-tiktok-ads-1771659768251425)。该条存档标 MY，日期 2023-07-27 至 2024-03-20 |
| shoes，加拿大 | [Campus Shoes 记录一](https://trycrush.ai/ad-library/ad/1653648972434290) 和[记录二](https://trycrush.ai/ad-library/ad/901913406171735)。两条编号，短摘相同，同一广告主，地区未核 | [Level Shoes](https://www.pipiads.com/tiktok-ads-examples/LevelShoes%D9%84%D9%8A%D9%81%D9%8A%D9%84%D8%B4%D9%88%D8%B2-tiktok-ads-1779526998145041) 的英阿双语署名与网址交叉核对，存档标 CA，日期 2023-10-17 至 2023-11-07 |

另用联网搜索工具检索 `site:ads.tiktok.com/business/creativecenter/topads/ "Ad caption" "coffee" "United States"`。把发现的官方详情网址交给联网脚本，未使用浏览器。程序实际读取了 [Neubrain 的 TikTok 官方页面](https://ads.tiktok.com/business/creativecenter/topads/7342315962610253825/pc/en)，核对美国地区、发布者、广告 ID 和正文。该轮 Facebook 仍为 Crush 公开存档。企业软件另查到 [Base CRM](https://trycrush.ai/ad-library/ad/4142403592677891) 和 [Zoho](https://trycrush.ai/ad-library/ad/1277071524314594) 的 Facebook 存档，不推断美国定向。

## 未通过的来源与修复

- Meta 官方广告库的直接网页请求返回 HTTP 403，TikTok 榜单的静态页面未提供广告卡片。上述 Facebook 结果未在 Meta 原站复核。官方来源限定下，缺失结果保持为空。
- 鞋类首次复测时，存档标题和双语署名有差异，转入 SocialPeta 列表。列表线索未作为单条广告验收。修正后用页面规范地址、署名和标题核对来源，再按 shoes 独立实跑通过。另一条没有清晰正文，仍排除。
- 隔离测试最初移除了运行环境必需的 CA 证书路径，TLS 校验失败。改为仅保留系统 CA 信任路径与获准的网络出口，保持证书校验开启。重新执行通过。
- Scavio 两种公开包适配器保留，测试了预览及离线处理，未调用真实付费接口。无浏览器查询没有读取广告密钥或借用登录会话。

## 怎么复测

以下命令在解压后的源码目录运行。必须选择新的输出目录。第三方开放程度和索引内容随时间变化，复测没有匹配样本时会报缺口。未授权联网时不要加 `--execute`。需要获准的出站代理时可追加 `--proxy`，详见 SECURITY.md。

```sh
python tests/run_tests.py
python tests/live_lookup.py --execute --term coffee --country MY --out lookup-coffee
python tests/live_lookup.py --execute --term shoes --country CA --out lookup-shoes
```

用 `--root` 指定安装后的技能目录可测试安装副本。用 `--links found.urls` 增加宿主搜索发现的单条地址。两项均可省略。测试程序清空子进程的凭据环境，将用户目录和 PATH 指向空目录，使用 Python 隔离模式，拒绝启动外部程序、浏览器组件、密钥库和付费适配器，同时拒绝发送含 Cookie、Authorization 等凭据的 HTTP 请求。验收检查各平台是否均有署名、来源、匹配词与短摘。单纯搜到关键词、仅有网页标题或列表卡片不会过关。行业相关性仍需 AI 核对。

离线自动回归包含 29 项历史检查、311 项 unittest 及两组各 22 项独立检查，共 384 项。新增 23 项检查覆盖自动换来源、跨市场、来源冲突、断网、限流、路径约束、名单校验和结果隔离。实网记录单算，不属于这 384 项。

---

# v3.5.0 免密钥查询验收

2026-12-22，在隔离目录取消设置 Scavio 和 Meta 的环境变量。运行时不需要密钥、广告账户或另装网页驱动。需要能搜索和使用交互浏览器的 AI 才能完成整条发现流程。联网页面会变，复测应换用当天实际命中的广告，不用旧编号顶替现场查询。

## 现场记录

试查问题为“帮我查美国卖咖啡的同行在 Facebook 和 TikTok 上打了什么广告”。地区是搜索范围。每条按实际商品二次判断。

| 来源 | 实际观察 | 处理 |
|---|---|---|
| Facebook 官方广告库 | 普通 HTTP 请求返回 403。宿主浏览器在美国筛选 Facebook 版位及在投状态，加载了 28 张卡片。逐条打开 [Starbucks](https://www.facebook.com/ads/library/?id=1492181746106216) 和 [Nespresso](https://www.facebook.com/ads/library/?id=2269144500533982) 详情 | 浏览器提供可见文字与筛选记录，程序核对编号、原文和发布者。咖啡机按相邻品处理。28 不是有效样本量 |
| TikTok 官方 Top Ads | 仪表盘同词返回的[驾照广告](https://ads.tiktok.com/business/creativecenter/topads/7709776215393320980/pc/en)不相关。用公开站内检索找到 [Neubrain](https://ads.tiktok.com/business/creativecenter/topads/7342315962610253825/pc/en)，程序联网读两个详情 | 前者因正文和广告主均不匹配排除。后者正文、品牌、编号、单一地区匹配。未认定仍在投或出现在默认时间窗口 |
| 公开存档 | 分别按 coffee、CRM 检索，打开并核对第三方存档的 Facebook 标识与 Meta 编号。包括 [Blackout Coffee](https://trycrush.ai/ad-library/ad/675848632125409)、[Base CRM](https://trycrush.ai/ad-library/ad/4142403592677891) 和 [Zoho](https://trycrush.ai/ad-library/ad/1277071524314594) | 独立存档未证实目标市场，保留参考。只查这一路应返回 2 |
| 家具 | TikTok [沙发床](https://ads.tiktok.com/business/creativecenter/topads/7720305448616247303/pc/en)折叠了地区。另两条没有可核验发布者 | 不纳入美国同行结果 |

官方检索得到三条有原文的候选，复核后采用两条。将 ads.json 交给 `run --task copy`，由 AI 完成业务归类、译意与风险分析，报告生成和复验通过。本次只验文案，没有据此判断销量、成效或实际投放定向。测试不含余额扣费。Scavio 的两种接口仅做预览与离线模拟。

## 复测

1. 在项目外选择全新目录。依照[公开查询](references/sources.md)让 AI 亲自操作页面，记录本次看到的有效卡片。确认结果页地区、搜索词、版位和详情编号相同。
2. 用 `find --country US --term coffee --browser browser.private.json --tiktok 当天发现的编号 --out lookup`（入口为 `python scripts/teardown.py`）。比较 status.json 的 counts、checks 和 references。把无关词、相邻商品及缺市场样本保留在各自范围。没有官方详情时不得报成功。
3. 用 `run --task copy` 补齐筛选与译文，检查报告里只出现真正符合目标的编号。若要复现公开存档检索，单独使用 `--archive`。不要将浏览器记录、用户工作区和原广告素材提交至仓库。
4. `python tests/run_tests.py` 离线回归包含 29 项旧版检查、288 项 unittest、两组各 22 项独立检查，共 361 项，无跳过。25 个新增用例覆盖双平台合并、噪声、日期、换区、异常链接、地区冲突、限流、重复编号和凭据隔离。测试使用虚构输入，现场结果另计。

---

# v3.4.3 验收记录

2026-12-22，在 Linux 隔离目录执行，Python 3.12.16，FFmpeg 与 FFprobe 7.1.6。没有操作投放账户、提交表单或使用付费查询。

## 真实材料

| 案例 | 执行结果 | 限制 |
|---|---|---|
| [咖啡试饮](https://ads.tiktok.com/business/creativecenter/topads/7360523332113055752/pc/en) | 从 URL 和文件两种入口跑通。查看 10 帧与封面，听前 8 秒，核对分类页文字与页脚。三稿、六项建议、证据和报告复验通过 | 页面署名只认单例，不视为注册主体调查或独立性证明 |
| [沙发](https://ads.tiktok.com/business/creativecenter/topads/7720305448616247303/pc/en) | 10 帧与封面，听前 8 秒，沙发分类页文字可读 | 未核对实际首屏布局与具体型号 |
| [旅行收纳](https://ads.tiktok.com/business/creativecenter/topads/7656970334503534599/pc/en) | 10 帧与封面，本机 tiny.en 模型生成 8 段带时间点的草稿，回听到 25.3 秒，发现品牌与结尾引导误识别 | 商品页 HTTP 404，保留失败，只验收素材范围 |
| [LinkedIn 公开存档](https://demandgap.com/linkedin-ads-examples) | 读取并查看 Foleon、Kaspr、Cognism 三张广告图，核对存档广告编号和文字。分别运行单图与关联广告主的素材报告 | 官方入口及抽查的详情返回 404，仅验证第三方公开存档路径，未验证官方在线检索 |
| 关联品牌 | 对照 [Cognism 的公司沿革](https://www.cognism.com/about-us) 和 [Kaspr 的企业介绍](https://www.kaspr.io/careers)，将广告 654076404 与 446905036 的主体依据写入输入。检查两条归入同一集团 | 由复核人读来源、填同一集团编号，程序检查并归并。不能自动判断全球所有企业的股权关系 |

[咖啡实跑报告](examples/coffee-live-report.md) 由正式命令生成。图片、音频、长文案、机器转写和工作目录不随源码发布。三条 TikTok 广告是历史个案，不能推断仍在投。

## 复跑方法

在确认有权访问和保存上述材料的环境运行。FFmpeg、FFprobe 需已安装。每批用新目录，按 NEXT.md 逐步填写并重跑原命令。`run` 不会代替复核人编写看图或听音结论。

```sh
python scripts/teardown.py run --url "https://ads.tiktok.com/business/creativecenter/topads/7360523332113055752/pc/en" --product "coffee taster packs" --fetch --out coffee
python scripts/teardown.py run --url "https://ads.tiktok.com/business/creativecenter/topads/7656970334503534599/pc/en" --task media --fetch --model /path/to/ggml-tiny.en.bin --language en --out travel
python tests/live_linkedin.py
python tests/live_linkedin.py --execute --out archived.json
python scripts/teardown.py run --input archived.json --task media --fetch --out archived-case
```

- 转写使用可选的 pywhispercpp 和可信本地 GGML 模型。模型自行准备，不随包下载。仅核实本次 GGML 路径。旧版 Whisper 命令行的 .pt 路径未在本轮实测。
- LinkedIn 存档检查默认只预览，获准后加 `--execute`。默认 Foleon 广告 ID 1071486674。可用 `--id 654076404` 和 `--id 446905036` 分别复跑其他两个样本，使用不同输出文件。存档只支持页面当时公开显示的条目，变动时停止。网络需要可信出站代理时，存档脚本用 `--proxy`，run 按厂商逐个授权 `--proxy-host`，见 SECURITY.md。
- Scavio 本机可用性检查运行 `python scripts/scavio.py --check-key`。若本机已通过 keyring 管理服务名 scavio 的授权项，可增加 `--keyring-account 账户名`。检查和预览不请求付费接口。本轮本机无可读密钥，适配器读取、失败保护、续页和扣费只做模拟回归，未证明真实联网和账单可用。

## 回归检查

`python tests/run_tests.py` 的 29 项历史检查、263 项 unittest 和两套各 22 项独立检查，共 336 项全部通过，无跳过。联网记录单独统计。用实际咖啡材料逐项去掉视频实看、回听、落地页、主体依据、素材测试建议，五次都只能生成缺项结果。另测了修改最终证据或报告后复验失败。校验器核对已填写的结构、时间范围、引用与文件一致性，不能证明执行者如实描述所见所闻。

以下为旧版本历史记录。

---
# v3.4.2 验收记录

2026-12-22，Linux、Python 3.12.16、FFmpeg 与 FFprobe 7.1.6。独立临时目录，未投放广告、下单、提交表单或调用付费接口。

## 真实广告复查

这是三个公开历史案例。每条均核对广告 ID、发布者、摘录和页面所列链接，按广告对应播放器取视频和封面。每段查看 10 帧，并回听开头 5 秒。页面只核可读取的文字，未验证屏幕布局和实际结账。

| 案例和官方详情 | 视频时长 | 实看与回听 | 落地页 |
|---|---:|---|---|
| [咖啡试饮](https://ads.tiktok.com/business/creativecenter/topads/7360523332113055752/pc/en) | 22.17 秒 | 采摘、豆子与举杯，前五秒有节奏配乐 | 试饮组合分类可读，不同商品的评分不同 |
| [沙发](https://ads.tiktok.com/business/creativecenter/topads/7720305448616247303/pc/en) | 18.06 秒 | 从持杯人物切到客厅全景，先是重音后有键盘声 | 沙发分类页可读，未确定具体型号 |
| [旅行收纳](https://ads.tiktok.com/business/creativecenter/topads/7656970334503534599/pc/en) | 25.33 秒 | 先压旅行箱，再演示收纳袋，英语口播提到行李费 | 商品页 HTTP 404，记为失败，没有作为成功证据 |

- 内容取自真实广告，未推断广告仍在投、市场份额或转化表现。三条的快速统计均为状态待核。每条的封面只记一次，不算独立图广告。
- [咖啡案例完整输出](examples/coffee-live-report.md) 经过 analyze、素材准备、实际复核、finalize、verify。包含原文短摘、译意、三版原创稿和六项投放建议。另两条只做素材报告，不做跨行业排名或共性推断。
- 缺失实看记录的反向检查只产出 partial.md 和 validation.json。真实收纳商品页访问失败使该批素材准备返回 2。其他已核素材保留，不能因此宣称所有页面均成功。

## 免费复跑

先预览将访问的公开详情。确认有权读取对应页面、视频及封面后再执行第二条。输出路径必须尚不存在。脚本会访问详情、对应的媒体 CDN 与品牌网站，需 FFmpeg、FFprobe。

```sh
python tests/live_media.py
python tests/live_media.py --execute --out coffee-check
```

打开 `coffee-check/review/captures.json`，核对状态、原视频、帧图、音轨和页面。复核表默认空白，实际查看后自行填写。复跑可能因地区、链接失效或页面改版失败。在仅可通过可信代理访问的环境中按 [网络说明](SECURITY.md) 逐个授权 `--proxy-host`。另可用 `python tests/live_smoke.py --execute` 仅核三条详情。网络检查与自动回归单独统计。

## 安装与回归

`python tests/run_tests.py` 共 317 项。29 项历史检查、244 项 unittest 和两套各 22 项独立检查。本轮无跳过。新增 14 项覆盖 README 安装命令、从已安装副本自检、预览、旧快照日期口径、播放器与广告匹配、过期详情和只取到封面的情况。

本地安装从解压目录运行。`python scripts/install.py --agent codex --check` 会从安装位置自检并在临时目录演示。另可使用 `npx --yes skills add . -a codex -g -y --copy`。远程仓库本轮查询返回 404，不能确认远程安装。未在 Windows 图形客户端实机验证。Scavio 翻页与用量控制只有模拟回归，未配置付费密钥。没有将这些项目归入实测通过。

---


# v3.4.1 验收记录

2026-12-22，Linux、Python 3.12.16、FFmpeg / FFprobe 7.1.6、Node 24.24.0。测试使用独立目录，不修改正式账户。

## 离线回归

`python tests/run_tests.py` 依次运行 29 项历史检查、230 项 unittest、两套各 22 项独立检查，共 303 项。3.4.0 已有 287 项，本次新增 16 项在 `tests/test_v341.py`。缺少可选工具时要核对跳过数。自动化 CI 的平台矩阵不代表所有客户端均做过实机测试。

- 旧表与快照复算、去重和时长分母。虚构样本 tests/market_rows.json 中哥伦比亚有 2 组日期可用，中位数 79 天，秘鲁有 2 组，中位数 39.5 天。两地均无已复核目标组。缺失观察日的旧表保留原文件天数，禁止推定在投。
- 提取多版、轮播与单一字段原文。行业词冲突、目录、抽检、隔离、关联主体、季节、统计与排名限制。旧稿只做提示，正式交付验证编号、译意、稿件、六项建议、原始文件和报告改动。
- 付费接口用模拟响应验证换页、计费异常、恢复、低增量、重复与中断保护。真实付费额度、线上续页、服务商费率及 Whisper 识别质量未经本轮验证。

## 公开网络验证

`python tests/live_smoke.py` 先预览。获准后加 `--execute`，只访问三条已经列在 [来源说明](NOTICE.md) 中的 TikTok Top Ads 公开详情。仅在受控环境依赖可信出站代理时再加 `--proxy`。网络检查独立执行，不计入 303 项。来源变化时返回非零并提示复查。

| 公开广告 ID | 本次详情字段核对 | 关联页面实测 |
|---|---|---|
| 7360523332113055752 | 咖啡，ID、品牌及历史短摘一致 | 试饮商品分类页可读 |
| 7720305448616247303 | 家具，ID、品牌及历史短摘一致 | 沙发分类页可读，具体型号仍需核实 |
| 7656970334503534599 | 旅行收纳，ID、品牌及历史短摘一致 | 对应商品地址返回 HTTP 404，记录为不可用 |

移除追踪参数后通过素材工具访问上述三页。静态页面可读取不等于首屏、按钮和成交已核。三条文案另走文案验收，不涉及跨行业共性、当前投放状态或投放效果。

媒体另以 [W3C PNG](https://www.w3.org/Icons/w3c_home.png) 和 [MDN 公开 MP4](https://interactive-examples.mdn.mozilla.net/media/cc0-videos/flower.mp4) 验证下载、格式检测和抽帧。测试视频约 5 秒，提取 10 帧。未下载上述三条广告的视频，未把测试素材记入广告证据。包内不含响应全文、客户文件、临时采集数据或密钥。

## 复现发布

```sh
python scripts/build_release.py --out source.zip
python scripts/build_release.py --runtime --out install.zip
```

两个命令都会运行完整离线套件，核对文件白名单、示例、ZIP 校验、安装、doctor、demo 和版权说明。安装包排除开发文件。升级复核要检查旧版备份、自定义文件与版本元数据，另从源码包重新打包并对比字节。旧版变更与历史测试范围见 [更新记录](CHANGELOG.md)。
