# Changelog

## 3.14.0 (preview) · 2026-12-23

**未发布试验版**（仅本地打包，未推 GitHub、未打 tag、未发 release）。定位：在 v3.13.0 四渠道接力基础上做 4 项实用能力升级，并补齐面向开源用户的保姆级配置教程、模板、效果样张与旗舰版中英文 README。

逐文件改动清单：

- `scripts/insights.py`（新增）：纯标准库竞品情报速览与零外部资源离线可视化看板生成器（独立发布者集中度、单例/低样本禁归纳警示、可核验上线时长分桶 `90d+` 长跑常青候选、开篇 Hook 结构分布、CTA 分布、严格 HTML 转义与前端筛选交互 `peers-board.html`）。
- `references/setup-guide.md`（新增）：四渠道从零配置与使用保姆级教程（Meta/TikTok 官方 Token 申请与多系统环境变量、Snapchat 免密钥直连、`--recipe` 配方、浏览器可见导入两条路径、Scavio 审批闭环、`--open-dataset` 白名单与 FAQ）。
- `examples/browser-import-example.json`（新增）：零真实业务数据的 `--browser-import` 标准模板（演示 Meta / Google / LinkedIn 结构）。
- `examples/relay-report-example.md`（新增）：完整脱敏效果展示样张（四渠道接力表 + 竞品速览 + 原创改写骨架与建议非保证声明）。
- `scripts/relay.py`：新增 `load_prior_relay()`（`--from-relay` 强校验 `audit_digest`/`scope_digest` 零重查续跑）、`prepare_browser_kit()`（`prepare-browser` 生成链接与预填模板）、`_parse_google_card()` 与 `_parse_linkedin_card()`；`load_browser_import()` 升级支持多文件（≤8 个、合计 ≤100 条）与四平台可见卡片校验。
- `scripts/lookup.py`：`--browser-import` 改为 `action="append"` 多文件模式；新增 `--from-relay`；`--platform` 新增 `google`、`linkedin`。
- `scripts/market.py`：`LABEL` 新增 `google`/`linkedin`；`market.run()` 接入 `--from-relay` 复用渠道 1/2 结果；`confirm()` 确认后自动生成 `peers-board.html`。
- `scripts/handoff.py`：`official()` 新增验收 `host_browser_google`、`host_browser_linkedin`；`brief()` 更新中文标签；`write_brief()` 在 `reference.md` 追加竞品情报速览。
- `scripts/teardown.py`：`doctor()` 新增 4 渠道接力就绪度仪表盘（零密钥回显）；新增 `prepare-browser` 子命令。
- `scripts/resources.py`：`VERSION` 升至 `"3.14.0"`，将 `scripts/insights.py`、`references/setup-guide.md` 加入 `FILES` 清单。
- `scripts/build_release.py`：将 `tests/test_v3140.py`、`examples/browser-import-example.json`、`examples/relay-report-example.md` 加入源码包 `EXTRA` 清单。
- `tests/test_v3140.py`（新增）：离线回归测试，覆盖 `--from-relay` 零重查与篡改拦截、多文件 `--browser-import` 与 Google/LinkedIn 导入、`prepare-browser`、`insights` 统计/警示/XSS 转义/零外部资源、`peers-board.html` 生成、`doctor` 就绪面板零泄密及新增教程/示例完整性。
- `README.md`、`README.en.md`、`SKILL.md`、`START.md`、`MOBILE.txt`、`SECURITY.md`、`TESTING.md`、`references/public-lookup.md`、`skill.yaml`：全面升级为面向开源用户的能力全景 + 四渠道流程图 + 实测对比 + 效果展示入口，同步版本号 `3.14.0`。

### 渠道 1 专项强化（Phase 1）

- `scripts/official_apis.py`：
  - **关键修复**：从 Meta `ads_archive` 请求 `fields` 中移除 `ad_snapshot_url`（避免 Meta 内嵌 `access_token` 触发 `redaction_failed` 熔断）；
  - Meta 启用 `search_type=KEYWORD_UNORDERED` 与 `limit=50`，EU-27 国家新增读取 `eu_total_reach`；支持正文无关键词但 `title` 命中时合并 `title — body` 避免漏抓；
  - 新增 `_classify_error()` 与 `ERROR_HINTS`，精准识别并中文诊断 Meta（Token 过期 `190` / 需身份核验 `10/200` / 限流 `4/17/613` / 版本失效 `2635`）、TikTok（Token 无效 / 限流 / 地区不支持如 `GB`）、Snapchat（地区不支持 / 限流）；
  - Snapchat 免密钥通道在 `--goal` 模式下放宽至每品牌最多 8 页，兼容希腊 `el`/`gr` 键，提取 `country_impressions`、`creative_type`、`ad_name`；
  - TikTok Commercial 通道提取 `country_reach` 并在 `tiktok_region_unsupported` 时干净停跑；
  - 新增只读自检函数 `probe_official_apis()`（每平台最多 1 次最小请求，强制脱敏）及动态 `User-Agent`。
- `scripts/teardown.py`：新增 `test-api` 子命令（`--country` / `--platform meta|tiktok|snapchat|all` / `--proxy`）。
- `scripts/lookup.py`：遇到官方 API 结构化致命错误码立即停止该主机并保留精确错误码（不再被泛化为 `ValueError`）。
- `scripts/relay.py`、`references/setup-guide.md`、`tests/test_v3140.py`：补齐中文错误提示、`test-api` 教程与 Phase 1 专项离线回归测试。

### 渠道 2 专项强化（Phase 2）

- `scripts/volume.py`：
  - **关键修复**：修复渠道 1 返回 `0 < k < goal` 条结果时，渠道 2 `volume.run()` 因 `progress["fingerprints"]` 已含渠道 1 指纹而将渠道 1 记录误判为重复丢弃的问题；改为分离 `carried`（`country_basis == "official_api"`）直接保留并登记到 `seen`/`used`，`fresh_initial` 仅占剩余预算；
  - `distinct_links()` 新增 `goal <= 0` 早退保护。
- `scripts/discover.py`：`hit()` 英文词尾复数匹配从单词级放宽至多词短语（保持严格词边界 `(?<!\w)...(?!\w)`），修复 `wicker basket`、`linen dress`、`women's dress` 等无法命中复数形式 `baskets`/`dresses` 的漏召回问题。
- `scripts/expansion.py`：`LOCAL` 新增德语 `DE` 全品类本地词映射（并关联 `AT`/`CH` → `DE`）；新增 `women's clothing` 种子词及其多语言本地词（BR `moda feminina`、MX `ropa de mujer`、FR `mode femme`、DE `Damenmode`），不侵入独立 `dress` 检索行为。
- `scripts/market.py`：渠道 2 `free_lookup` 接入 TikTok `top_ads` 跨渠道去重，补充子来源分布（`sources`，仅计 `provider -> int` 不含检索词）、请求数（`requests`）、去重丢弃数（`duplicates_dropped`）与过滤数（`filtered_out`）；精细区分 0 条原因（`free_lookup_platform_unsupported`、`rate_limited`、`source_unavailable`、`source_incomplete`、`request_limit`、`all_filtered_or_duplicate`、`no_match`），并正确排除重试已恢复的临时失败。
- `scripts/relay.py`：新增上述 4 条中文原因说明，`render_markdown()` 在渠道行中附带子来源分布汇总（经 `n.md()` 转义）。
- `tests/test_v3140.py`：新增 3 项 Phase 2 离线回归测试（渠道 1→2 交接保留与子来源统计、渠道 2 精准 0 条归因与重试恢复、多词复数与德语/女装种子词）。

### 渠道 3 专项强化（Phase 3）

- `scripts/relay.py`：
  - `_validate_start_date()` 升级为纯标准库多格式日期解析，兼容 `YYYY-MM-DD`、`YYYY/MM/DD`、`YYYY年M月D日`（含中文 UI 尾缀 `开始投放`）、美式 `Sep 24, 2026`、英/欧式 `24 Sep 2026` / `24 September 2026` 及前缀 `Started running on `，严格校验日历合法性与不得晚于今天；
  - `_parse_fb_card()` 兼容 `m.facebook.com/ads/library`，并新增标题回退匹配（当正文为泛文案、关键词仅出现在可见商品标题 `title` 中时合并 `title — body`，真实英国女装页中成功救回 7/7 条真实女装商业广告）；
  - 新增 `_optional_card_extras()`，为 TikTok / Google / LinkedIn 可见卡片统一支持 `start_date`、`title`、`cta`；
  - `prepare_browser_kit()` 在 `routes.md` 补充 `--from-relay` 秒级续跑命令示例。
- `scripts/market.py`：渠道 3 `host_browser` 补充 `sources` 子来源统计（仅记录 `provider -> int`，不含检索词/URL，保持 `diagnostic.json` 零泄露）。
- `scripts/insights.py`：扩展服饰/通用电商 `HOOK_RULES`（真丝/羊毛/修身/通勤/约会等）；`peers-board.html` 离线看板新增开篇 Hook 与上线时长分桶（`90d+` 一键筛选）下拉筛选，以及 100% 离线「复制筛选为 Markdown」和带公式注入防护（`safeCell`）的「导出筛选为 CSV」按钮，保持零外部资源与严格 HTML 转义。
- `tests/test_v3140.py`：新增 3 项 Phase 3 离线回归测试（多格式日期含中文 UI + 移动域名 + 标题回退 + Google/LinkedIn 扩展字段、渠道 3 子来源统计与 `prepare-browser` 续跑提示、看板筛选/导出/XSS/零外链）。

### 渠道 4 专项强化与最终交付（Phase 4）

- `scripts/relay.py`：
  - 新增 `_parse_scavio_date()`（安全解析 Unix 秒/毫秒时间戳或 ISO 日期并限制 `2004..今天`）；
  - 强化 `run_scavio_stage()`：严格区分 `scavio_auth_failed`（401/403）、`scavio_rate_limited`（429）、`scavio_credits_exhausted`（余额为 0）、`scavio_verify_billing`（计费字段缺失/异常）；命中任意部分失败或计费异常时先保留已取广告再立即停止后续关键词请求；`redaction_failed` 异常直接上抛严禁吞掉；
  - 提取并保留 Scavio 广告的 `start_date`、`title`、`cta`（含标题回退匹配）；记录 `sources`、`credits_used`、`max_credits_approved`、`credits_remaining`、`stop_reason` 并在返回前再次执行 `_assert_redacted()`；
  - 未授权提示语在包含 `tiktok` 时补充“仅覆盖 Facebook，不补齐 TikTok”（保持零检索词，不污染 `diagnostic.json`）；
  - `render_markdown()` 在渠道 4 行展示实耗/获批积分及剩余积分。
- `scripts/insights.py`：看板接力状态样式 `status_cls` 新增 `"partial": "pill-warn"`。
- `tests/test_v3140.py`：新增 4 项 Phase 4 离线回归测试（429 部分保留立即停跑、余额耗尽与计费异常熔断、401 鉴权错误与 `redaction_failed` 禁吞、日期/标题回退提取与平台边界提示）。
- `README.md`、`README.en.md`、`TESTING.md`：更新四渠道 Phase 1–4 实测结果表、`test-api` 与 `peers-board.html` 筛选导出能力说明，并如实披露未做带密钥联网实测的 Meta/TikTok 用户凭据路径；完成用户授权的 Scavio 实盘接力验证（`US wicker basket`，2/2 积分，新增 16 条去重候选 / 复核留 13 条，零密钥泄露）。
- `SKILL.md`、`references/public-lookup.md`：新增「AI 执行决策树」明确 4 渠道路由与切换条件（特别明确 EU-27 + TR 未限平台时主动加 `--platform all` 走免密钥 Snapchat 并填 `brands`、`--from-relay` 续跑第 3 渠道、第 4 渠道报价获批门槛），并顺手修正 `references/public-lookup.md` 末尾残留旧版本号 `3.11.0` → `3.14.0`。

### 全链路后半段升级（去重变体聚簇 + 代理信号反推 + 视频脚本 + `plan-ad` 投流方案）

- `scripts/insights.py`：新增纯标准库 `cluster_variants()`（识别 `cross_account_clone` 跨号同文/近似簇与 `same_brand_variant` 同品牌变体簇，并显式披露三层硬去重不能保证 100% 语义/视频去重）与 `infer_ad_signals()`（综合长跑天数、同品牌堆量、官方曝光与在投状态计算透明代理分，识别 30d+ 持续 Hook、样本空白切入角度与漏斗类型）；同步接入 `analyze_peers()`、`render_markdown_summary()` 和 `peers-board.html` 离线看板。
- `scripts/media_plan.py`（新增）：输出 `media-plan.md` / `media-plan.json`——包含去重边界与变体簇、代理信号反推表、国家与相邻试水市场建议、3 套差异化短视频分镜脚本骨架（低样本 `<3` 或 `<2` 发布者自动降为 1 套单例骨架）、以及基于 `--aov` + `--margin`（`Decimal` 向下取整）的保本 CPA/目标区间/单条止损/首轮预算测试计划；缺参数时拒绝虚构金额并给公式与命令。
- `scripts/teardown.py`：新增 `plan-ad` 子命令（`--lookup`/`--out`/`--aov`/`--margin`/`--currency`/`--daily-budget`/`--goal-type`）。
- `scripts/market.py`：`confirm()` 确认后自动生成 `media-plan.md`。
- `scripts/delivery.py`：`drafts` 新增可选 `video_script` 分镜校验（同样走禁抄袭与未确认数字/承诺硬拦截）。
- `scripts/resources.py`：将 `scripts/media_plan.py` 加入 `FILES` 清单。
- `tests/test_v3140.py`：新增 4 项离线回归测试（去重变体聚簇与边界披露、代理信号反推与低样本单例保护、`plan-ad` 预算计算与零虚构模式、`video_script` 防抄袭与硬拦截）。
- `SKILL.md`、`README.md`、`README.en.md`、`TESTING.md`：同步 `plan-ad` 能力、全链路 AI 决策步骤与 535 项测试结果。

### 深度增强升级（多语言 Hook + 赛道定制脚本 + 高频卖点词 + 三档预算 + 离线 `media-plan.html`）

- `scripts/insights.py`：
  - 扩展 `HOOK_RULES` 支持葡语/西语/德语/法语开篇钩子、优惠、材质、礼赠与场景词（如 `quer `/`você `/`sabia`、`grátis`/`desconto`/`bônus`、`artesanal`/`handgemacht`、`natal`/`presente`、`aprenda`/`do zero`/`passo a passo`/`sem sair de casa`）；
  - 新增 `detect_vertical(terms, peers)` 识别 5 类赛道（`digital_course_saas`、`physical_apparel`、`physical_home`、`b2b_industrial`、`general_ecommerce`）与 `extract_top_keywords()`（过滤 EN/PT/ES/DE/FR 停用词、URL、纯数字与 `<3` 字符词，按去重广告篇数统计）；
  - 将 `vertical`、`vertical_label`、`top_keywords` 接入 `analyze_peers()` 与 `render_markdown_summary()`；
  - `peers-board.html` 离线看板新增可点击 `.kw-chip`「高频卖点词（点击一键筛选）」筛选条，与搜索框 `#q` 双向联动（零外部资源、严格 HTML 转义）。
- `scripts/market.py`：`report()` 在候选 `len(rows) >= 2` 且检出近似/跨号同文簇时，于 `confirm-market` 指示前自动插入「复核提醒：疑似跨号同文与近似变体簇」（最多 6 组，附 `#编号` 与非 100% 去重边界说明）；无簇时不输出以保持兼容。
- `scripts/media_plan.py`：
  - 将单一物理商品模板升级为 5 赛道定制 `VERTICAL_SCRIPTS`（数字课程/SaaS、服饰穿搭、家居收纳/工艺品、B2B 工业、通用电商），课程/SaaS 模板零物理商品词（不含 `材质纹理`/`穿戴` 等）；每条脚本自动注入真实对标参考 `R# · 广告主 · Xd` 与高频参考词 `suggested_keywords`，低样本仍严格限制为 **1** 条；
  - `compute_unit_budget()` 保留全部既有字段，新增 `tiers` 三档预算（保守 `2×1.0×` / 标准 `3×1.5×` / 扩量预备 `5×1.5×`，全 `Decimal` 向下取整）与 `funnel_diagnostics` 5 段漏斗排查手册；
  - 新增单变量 `ab_test_matrix`（低样本限 1 组）、分平台 `platform_playbooks`（含缺口平台提醒）以及纯标准库零外链离线报告 **`media-plan.html`**（严格 HTML 转义、三档预算卡片、A/B 矩阵、赛道定制分镜卡片与一键「复制全部脚本为 Markdown」按钮），`generate()` 自动同步输出 `media-plan.json`、`media-plan.md` 与 `media-plan.html`。
- `tests/test_v3140.py`：新增 4 项离线回归测试（多语言 Hook + 赛道识别 + 高频词过滤、赛道定制分镜防混入物理词、候选阶段 `NEXT.md` 跨号同文提醒、三档预算 + A/B 矩阵 + `media-plan.html` XSS/零外链 + `.kw-chip`）。
- `README.md`、`README.en.md`、`TESTING.md`：更新 539 项测试结果、深度增强能力与 3 组真实数据集 `plan-ad` v2 实测结果。

## 3.13.0 (preview) · 2026-12-23

**未发布试验版**（仅本地打包，未推 GitHub、未打 tag、未发 release）。定位：将默认查询升级为 **4 渠道接力**（1 官方公开 API → 2 免费 `lookup` → 3 宿主浏览器可见导入 → 4 Scavio 付费可选增强默认关），跨渠道合并去重、凑满 `goal` 即停、逐渠道报告抓到几条与为 0 的原因。零内置密钥、零用户业务信息。

逐文件改动清单：

- `scripts/relay.py`（新增）：四渠道接力编排与校验模块。含跨渠道去重合并 `merge_rows()`、第 3 渠道 `--browser-import` 校验加载器（兼容 Meta `Ad Details` 弹窗与官方页可见搜索卡片 JSON、TikTok Top Ads 可见卡片，零自动抓取）、第 4 渠道 Scavio 审批闸门与受限执行器（未显式批准时停下并提示预计积分 `1 积分/次`，获批后严格按上限停跑并做 Token 脱敏检查）、以及 `render_markdown()` 逐渠道明细表与待确认提示渲染。
- `scripts/lookup.py`：新增 `--browser-import`、`--scavio-approved`、`--scavio-max-credits` 参数与边界校验（未设 `--scavio-approved` 传 `--scavio-max-credits` 直接报错拒绝）。
- `scripts/market.py`：`TYPES` 新增 `scavio_api`；`market.run()` 按 1→2→3→4 严格接力并记录每渠道 `added`/`duplicates_dropped`/`total_after`/`reason`，达标即跳过后续渠道并标记 `stopped_at`；未达标且 Scavio 待确认时在 `reason_codes` 追加 `AWAITING_SCAVIO_APPROVAL`；将 `relay` 写入 `status.json`、`diagnostic.json`、`NEXT.md`（保持 `audit_digest()` 向后兼容）。
- `scripts/handoff.py`：`official()` 新增验收 `host_browser_meta`、`host_browser_tiktok`、`scavio_api`（均返回 `False`，作为非原生官方 API 的可见/付费参考）；`brief()` 更新来源中文标签；`write_brief()` 在存在同目录 `status.json` 时附带接力明细表。
- `scripts/resources.py`：`VERSION` 升至 `"3.13.0"`，将 `scripts/relay.py` 加入 `FILES` 清单。
- `scripts/build_release.py`：将 `tests/test_v3130.py` 加入源码包 `EXTRA` 清单。
- `tests/test_v3130.py`（新增）：离线回归测试，覆盖渠道 1 凑满早停、渠道 1→2→3 跨渠道去重凑满早停、前三渠道不足停下报预计积分不自动调 Scavio、获批后 Scavio 受上限执行并脱敏、每渠道 0 条原因准确性、`--browser-import` 校验与过滤、以及 `--scavio-max-credits` 无审批拒绝。
- `skill.yaml`、`SKILL.md`、`START.md`、`MOBILE.txt`、`README.md`、`README.en.md`、`SECURITY.md`、`references/public-lookup.md`、`TESTING.md`：同步版本号 `3.13.0` 与四渠道接力说明及真实美国品类浏览器导入实测记录。

## 3.12.0 (preview) · 2026-12-23

**未发布试验版**（仅本地打包，未推 GitHub、未打 tag、未发 release）。定位：优先走平台官方公开广告库 API 与许可开放数据，透明披露 US/BR 等无官方免费商业 API 的市场边界。零密钥、零用户业务信息；Scavio 保持默认关闭（1 积分/次，用前必报）。

逐文件改动清单：

- `scripts/official_apis.py`（新增）：纯标准库官方公开 API 与许可开放数据适配层。含 Meta 官方 Ad Library API（EU/GB 近 1 年商业广告，用户自备免费 `META_AD_LIBRARY_TOKEN`，`US/BR` 拒绝误作商业库）、Snapchat 官方 Ads Library REST API（免密钥，单列 `snapchat` 平台不混计数）、TikTok Commercial Content API（EEA/GB 审批凭据，支持 Token 或 Client Credentials 交换）、白名单许可开放数据集加载器（仅允许 `CC-BY-4.0`/`CC-BY-SA-4.0`/`CC0-1.0`/`MIT`/`Apache-2.0`/`ODC-BY-1.0`）以及分地区 API 覆盖说明生成器。全程拒绝重定向、严格脱敏凭据并在发现泄漏时抛出 `redaction_failed`。
- `scripts/egress.py`：在 `HOSTS` 白名单新增 `graph.facebook.com`、`adsapi.snapchat.com`、`open.tiktokapis.com`。
- `scripts/lookup.py`：`--platform` 新增 `snapchat` 与 `all`（默认 `both` 保持不变）；新增 `--official-apis`（`auto`/`on`/`off`，默认 `auto`）与 `--open-dataset`；放开 `--official-only` 与 `--goal 30..100` 组合（仅在 `--official-apis off` 时拒绝）。
- `scripts/market.py`：`LABEL` 新增 `snapchat`；`TYPES` 新增 `official_api`；`market.run()` 优先调用 `official_apis.collect()`（严格官方模式下跳过所有第三方 HTML 站点）；支持加载 `--open-dataset` 到 `leads.json`（不计入官方候选数）；`counts[p]` 将 `official_api` 计入 `official`；在 `status.json`、`diagnostic.json`、`NEXT.md` 输出 `official_coverage` 区域边界与合规路径提示；保持 `audit_digest()` 向后兼容。
- `scripts/volume.py`：保留 `market.run()` 预加载的 `a.other_leads`（避免覆盖 `--open-dataset` 线索）。
- `scripts/handoff.py`：`official()` 新增验收 `meta_official_api`、`tiktok_commercial_api`、`snapchat_official_api` 官方 API 记录。
- `scripts/discover.py`：`find` 新增 `--google` 与 `--linkedin` 宿主可见官方卡片 JSON 导入校验（Google Ads Transparency / LinkedIn Ad Library，不自动抓取网页）。
- `scripts/resources.py`：`VERSION` 升至 `"3.12.0"`，将 `scripts/official_apis.py` 加入 `FILES` 清单。
- `scripts/build_release.py`：将 `tests/test_v3120.py` 加入源码包 `EXTRA` 清单。
- `tests/test_v3120.py`（新增）：9 项离线回归测试，覆盖 Meta 官方 API 分页/去重/版位过滤/脱敏、Meta US 商业库硬边界拦截、Snapchat 免密钥平台隔离、TikTok Commercial API EEA 与 US 拦截、`--official-only --goal 40` 零第三方请求、许可开放数据集白名单与隔离、`find --google/--linkedin` 校验及运行时文件敏感密钥扫描。
- `tests/test_v3100.py`：将 `--goal 30 --official-only` 拒绝断言更新为 `--goal 30 --official-only --official-apis off`，匹配 v3.12.0 新增的严格官方 `--goal` 支持。
- `skill.yaml`、`SKILL.md`、`START.md`、`MOBILE.txt`、`README.md`、`README.en.md`、`SECURITY.md`：同步版本号 `3.12.0` 与官方 API 优先、区域边界、零密钥、Scavio 默认关闭、文案借结构不抄原文、投放建议非保证等说明。
- `references/public-lookup.md`、`TESTING.md`：补充 v3.12.0 官方 API 用法说明与实测记录。

## 3.11.0 · 2026-12-23

### 未发布试验 · 2026-12-23

- 批量查询扩大 Facebook 公开品牌和单条广告补查范围，核实标题、版位、回链、英国地区写法及重复记录。
- 增加 SocialTap 和 OpenAdLibrary 发现入口，按证据分级。扩大 TikTok 官方链接输入，核实官方地区名单，复核后输出分平台保留数。未新增可免密钥调用的完整商业广告搜索库。
- 元数据仍为 3.11.0。英国女装及美国柳编篮未通过预定样本量要求，暂不发布新版本。

### 原版记录

- 接收宿主找到的 Facebook 广告库、Sprites 详情或合集。检查编号、回链和字段。地区未核的创意与市场证据分开，支持受限的当地可见弹窗核对。
- 批量检索不足时扩展公开目录和补查来源。仅对临时列表故障做有限退避重试，按站汇报读取情况，保留原退出码并增加 reason_codes。
- 配方、复核表和投放建议一次列出多个问题。补充库存询问、稀缺性与语境复核规则。单条样本默认一稿和一个素材测试，明确要求多稿可加 --full-plan。完整报告验收条件不变。

## 3.10.1 · 2026-12-23

- 同步中英文 README 和验收说明，补齐巴西课程培训、房产服务、英国手游及美国柳编篮的实测结果。区分单条存档和公开卡片，说明查询目标与实际保留数量的差异及免费覆盖限制。查询逻辑保持不变。

## 3.10.0 · 2026-12-23

- 新增 `lookup --goal 30..100`，按整次查询设目标，双平台交替读取公开分页。先汇集链接、再核详情，按来源编号、帖子和文案去重。进度与缺口分开记录，缺量、缺平台、复核后不足都不报告达标。保留快速模式及需另行授权的 Scavio。
- 支持按国家和关键词筛选 BigSpy 双平台公开卡片。新增欧洲公开基准中的 Facebook 广告主线索，仅作查证入口。不同来源的地区依据、广告数量与可见广告主数分别报告。
- 补充批量模式回归、网络中断与来源校验、两种安装包及跨版本升级检查。

## 3.9.0 · 2026-12-22

- 新增免费扩展搜索。支持宿主生成任意行业的多语言检索配方、场景补查、噪声排除及品牌反查。修复已有一条候选就跳过后续词的情况，增加复核后续查与共享请求上限检查。
- 增加 Sprites、WhatScales 公开 Meta 创意来源，在扩展流程中接入 PiPiADS、SocialPeta 的公开 TikTok 参考。支持单独选择跨市场创意生成文案测试方案，不作为目标国家样本。
- 增加可选本地历史索引、同日复用、离线读取和来源分层。保留原有 Scavio 授权增强、预算复算、实看与验收入口。更新中英文说明、安装清单和离线测试。

## 3.8.0 · 2026-12-22

- 免费查询复核后可生成文案参考与六项投放测试方案。官方详情可转入完整实看验收，存档不会进入在投统计。
- 新增预算复算、累计支出上限、归因、质量、疲劳和放量条件校验。缺数据只写公式，不操作账户。
- 增加本地媒体索引、静态网页动作候选、可选本地语音模型配置及首次复核前的离线补转写。新增多行业验收记录与回归测试。

## 3.7.2 · 2026-12-22

- CI 与 Windows 兼容性修复。Ubuntu 固定为 24.04，保留 Python 3.9、3.12、3.13 三个版本，更新 checkout 和 setup-python。分别测试代理变量的回退规则和大小写优先级。Scavio 导出统一使用 LF，素材复核兼容旧版 Windows 的 CRLF，并继续拒绝内容不符的文件。
- 许可证修复。LICENSE 仅保留 GNU 官方 AGPL-3.0 全文。中英文版权、原项目、修改与源代码提供要求移入 NOTICE.md，统一两份 README 的许可说明。新增许可全文和项目声明回归检查。

## 3.7.1 · 2026-12-22

- 免费市场查询自动沿用宿主批准的网络配置，支持 HTTP、HTTPS 和 SOCKS5 系列代理及已有的代理认证。遇拒绝或限流停止该站，不切换出口。
- diagnostic.json 报告脱敏网络类型、各平台检查步骤、联网状态和核对详情后的候选条数。未发请求、访问失败、成功读取但未匹配分开说明。
- 快速上手、手机说明和安装文档明确公开样本的覆盖限制。区分广告存档的展示地、广告定向和平台官方地区。
- 保留 v3.7.0 快照的日期判定规则和旧表快速统计。Scavio 仍需明确授权，默认关闭。

## 3.7.0 · 2026-12-22

- 免费 lookup 可用联网 Python 直接查询 Facebook 和 TikTok 的公开存档，先用平台、国家和关键词筛选，再回读单条详情。无需浏览器、API 密钥或预置广告 ID。
- 展示采集地、第三方记录的定向国家、官方精选广告地区分开标注。阻止明显货币、广告主地区后缀和区域域名冲突。confirm-market 由执行者按商品和买家复核，缺一个平台就报告缺口。
- 保留官方 TikTok 单条页核验、Scavio 增强及旧表分析。原 v3.6 的广泛文案参考移至 --references-only。旧版退出码不能作为地区验收。版本升级保留 v3.6 快照策略。
- 公开样本有限。新增隔离实测、失败案例、证据链接和离线回归。没有对外发布、广告投放或自动消费操作。

## 3.6.0 · 2026-12-22

- AI 按当前可用工具选择检索方式。新增 `lookup` 无浏览器入口，直接按关键词查公开存档，也可接收宿主搜索找到的广告详情。旧版 `find`、正式报告和离线命令保留。
- 支持 Facebook 存档和品牌补查、TikTok 官方详情和历史广告主索引、两个平台的动态样本列表。明确区分官方详情、参考和线索，限制请求次数，遇限停止该站。
- 新增干净环境联网复测程序与手机对话文本。保留 Scavio 增强与原有授权边界。

## 3.5.0 · 2026-12-22

- 默认按用户的一句话查 Facebook 和 TikTok。由 AI 处理搜索、详情、判断与翻译，公开模式不读服务密钥。Scavio 增强仍需明确授权。
- 新增 `find`。绑定 Facebook 网页筛选与详情编号，批量读取 TikTok 公开正文并核对同页编号、品牌和文案。按词匹配的结果仍需核对产品和买家。
- 可选公开 Facebook 存档搜索。地区不明、异地与存档结果隔离。任一请求平台未取得合格详情时提示继续，不能用历史示例补齐。
- 兼容已有文件分析、正式报告与差分。见 TESTING.md 的实测边界。

## 3.4.3 · 2026-12-22

- 增加 run、分批筛选、集中素材预览和缺项续填。正式交付写入复核后的证据并自动复验。
- 有音轨的视频须提供回听记录。完整报告要求同一编号的文案、素材、页面和可定位的主体依据。单例网站署名不计独立主体。
- 支持可选本地 GGML 转写、系统凭据读取及 LinkedIn 历史存档样本检查。公开包里没有模型、广告视频或用户数据。

## 3.4.2 · 2026-12-22

- 恢复中英文 README 与快速上手的一键安装命令，区分解压安装和远程仓库。新增安装后自检与离线演示 `--check`。
- 可选读取已核 Top Ads 的公开视频和封面，保留来源校验，单列视频封面。
- 新增真实咖啡广告报告与联网复跑脚本。实看三条广告，失效页面按失败计。详见 TESTING.md。

## 3.4.1 · 2026-12-22

- 增加 quick 直接读旧表与快照，常规首页同时提供描述统计，保留独立的正式验收与排名条件。
- 分开发行安装包和源码包。缩短启动指令，按任务读现有详细手册。
- 直接获取公开 TikTok 详情，增加显式联网验证、受控代理适配和 16 项离线检查。详情、落地页和测试媒体的真实结果见 TESTING.md。

## 3.4.0 · 2026-12-22

- 按交付目标验收。文案、素材、市场和完整反推各有检查。缺项返回部分结果，旧 Markdown 只做风险提示。
- 新增多语言行业配置、样本逐条复核、噪声隔离重算、主体关联核查及季节分组。保留旧版导入与历史比较。
- 按品牌与细分选样，授权后获取公开素材、提取本地视频帧和页面文字，实看与回听另记。
- Meta 与 TikTok 的 Scavio 通道支持可选私有续查文件、逐页增量和累计预算。异常或中断不自动重试。

## 3.3.4 · 2026-12-22

- Meta 翻页前保存已确认结果。重复页保留费用明细，相同编号的新文案和素材保留各自位置。计费异常优先提示。中断后不自动重试。
- 修复采集日期缺失导致的停投误判、查询日志失败被当作零条、热门列表零结果导致的范围误判。区分未知市场的补充详情与独立广告。
- 支持轮播摘录及版本定位，保留有出处的品牌、稳定的本地记录标识和成对的转写来源。
- 修正测试入口，接入上版独立脚本和本版新增回归。225 项离线检查通过，包含旧版 181 项、本次纳入的独立检查 22 项和新增 22 项。

## 3.3.3 · 2026-12-22

- 修 Meta 翻页重复判断：重复页换序返回时按 ID 集合识别，新页无新广告即停，不再继续消耗查询额度。新增换序重复页回归测试。

## 3.3.2 · 2026-12-22

- 恢复 README 一键安装说明（npx skills add，仓库发布后可用）。TikTok 真实查询复验：分页字段与真实返回一致，摘要正确披露发布者缺失与无投放日期。

## 3.3.1 · 2026-12-22

- TikTok 在确认翻页条件和计费信息后才继续。保留已取得的结果，识别错误、样例和重复页。详情核验编号，分开记录查询与披露地区，减少重复计数。
- 比较行业、模式、地区和检索筛选条件。保存互动数字、亮点和视频时长。标题、正文、字幕和口播分开，标明第三方来源。
- 新增 LinkedIn 查询计划与详情链接核对、落地页记录、带时间戳的转写导入和可选本机识别。自检和安装共用文件清单。
- 更新中英文说明和 43 项离线检查。沿用 4 条附来源的历史公开广告短摘，未增加未核实的广告样例。

## 3.3.0 · 2026-12-22

- 新增 TikTok 第三方结构化查询适配器 scripts/tiktok.py（关键词/热门/单条详情，默认预览、每页 1 积分），经真实查询验证字段形状。TikTok 返回无投放日期、无正文、在投状态未知，映射如实保留，不编造；CTR 与点赞只作互动信号。

## 3.2.0 · 2026-12-22

- 新增落地页漏斗拆解：广告与落地页按证据编号绑定，记录报价方式、承接动作、表单字段与信任背书，未访不推测。
- 新增视频口播转写三档可选路线（服务字段/本机 whisper/只拆画面并标注），转写与正文分栏。
- 新增 LinkedIn 广告库 B2B 补查口径，与 Meta 样本分开统计不合并排名。
- SKILL.md 增加新手最短路径与失败处理表。README 首屏写明差异化与一键安装方式。

## 3.1.2 · 2026-12-22

- 将 v3.1.1 的两天日期容差限定到来源明确、有观察日且标为在投的 Scavio 记录。其他来源、明确停投时间和异常日期继续严格核对。保留行级与文件级来源。
- 在文案库、明细及汇总里标出日期偏差，单列因此跨过 90 天的文案组。两天为项目经验值。
- 比较新旧快照时按当前规则复核在投日期，单独列出待核项。遇到旧规则时提示用原始文件重算汇总，不覆盖旧文件。
- 加入 25 项专项测试，覆盖日期边界、不同来源、历史对比、CSV 和命令行。更新中英文说明与测试记录。

## 3.1.1 · 2026-12-22

- 修 Scavio 在投广告统计全灭：第三方返回的在投广告结束日为最后投放日、常比查询日早一天，分析器此前判为日期异常并剔除全部在投记录。现容忍 2 天内偏差，超过仍判异常。真实查询实测验证（30 条在投记录恢复统计）。

## 3.1.0 · 2026-12-22

- 恢复第三方广告库路径，增加 Scavio 关键词、主页、单条详情适配器和免费查品牌流程。付费接口默认只预览，保留限额、翻页、截断及计费记录。
- 补全三层当地词、卖家分类、抽检、投放六项和判断算例。新增 sampling.json 供复核。中英文首页提供一条可直接复制的请求。
- TikTok 优先从已核对的广告详情读取字段，允许直接输入。文本方式兼容多语言，遇到歧义停止。
- 文案组按全部版本与轮播文字计算。同 ID 多次命中仍只计一条广告。旧版分组要从原始文件重算。
- 历史差分对照文件查询、查询日志、筛选和默认参数。缺查询依据时标未知。安装、升级和构建都检查第三方来源说明。版本号同步到入口元数据、清单和运行脚本。

## 3.0.0 · 2026-12-22

- 增加可追溯文案库、来源编号、核对摘录、翻译和原创区分，附真实历史短摘与本地浏览页。
- 区分宿主联网查询、离线导入与可选 Meta API。新增查询路线、公开文本解析、CSV / JSONL、分页记录和历史差分。
- 修正状态、时长、重复记录、目录排名、可复现标识、精确中位数和多版本保留。隔离坏行并拒绝错误响应。
- 重新编排多行业选市场、创意、测量与交付说明。补充安装更新、回滚、回归测试与跨平台 CI。
- 旧版迁移时，旧 normalize 命令仍可用。CSV 现在是逐命中明细。抽帧改为本地视频和全新目录，附清单与部分失败状态。保留旧版备份，新旧快照不可直接混用。


## 2.0.2
- 外部审核三问题修复：目录广告识别放宽（catalog_ad/dpa_ad/dynamic_ad 等子串匹配）；结束早于开始的异常日期不再虚构天数（days=None+标记）；去重指纹含媒体桶，同文案 catalog 与 video 不再误合并。回归测试已加。

- 修 `normalize_ads.py` 空样本输出：查不到广告时明确标注「样本为空、不能下结论」，不再输出「头部发布者占比 0%」等无意义底数；自测新增空样本两项断言。

## 2.0.1
- 审核修正：SKILL.md 章节按流水线重排（全流程置顶）；CHANGELOG 顺序与版本号统一；README/报告模板/skill.yaml 同步市场扫描、投放建议、文案优化。

## 2.0.0
- 全流程定版：三种入口（产品+国家/只有产品/已有文案）同一条流水线 查→拆→对→优→发；文案优化规则（借结构不抄原文、标注来源、2-3版三件套、数字只写能兑现的、给测试方法）。

## 1.9.0
- 市场扫描模式：产品→候选国家对照、热门子类别拆分、结合使用者实际给优先市场建议；建议非肯定、固定免责句。

## 1.8.0
- 投放建议模块：目标承接/受众地区/素材组合/预算判定线/放量防疲劳/复盘节奏，建议须回溯样本证据，不承诺效果。

## 1.7.0
- English README, CONTRIBUTING, automated self-tests (tests/run_tests.py)。
- 交付规格：固定一页纸反馈格式、报告文件、合规说明。

## 1.6.1
- 「查完反馈什么」交付规格定版。

## 1.6.0
- 样本清洗：目录/动态模板广告剔除天数统计、广告语言构成、卖家类型分堆、噪声人工抽检、声音转写兜底。

## 1.5.0
- 新增 LICENSE、CHANGELOG、.gitignore 与虚构示例报告 `examples/example-report.md`。
- 报告模板补齐噪声率、查询成本、证据分级、角度评分、失败样本、季节时点。
- 修 `normalize_ads.py`：停投天数按结束日期算、无文案无标题不误合并、CTA 对象形状、偶数中位数、未来日期不为负。
- 修 `install.py` 防误删源文件；`extract_frames.py` 无 ffmpeg 明确报错。

## 1.4.0
- 进阶模块：多平台对照、评论区挖掘、拍摄分镜表、证据分级（A/B/C）、失败样本。CSV 导出。

## 1.3.0
- 样本质量与复查：分页截断、噪声率、同主体多页面、季节时点、落地页实访、声音维度、角度评分、定期复查差分。

## 1.2.0
- 「没有广告库接口时，AI 自己接」一节。

## 1.1.0
- 附带脚本：install / normalize_ads / extract_frames；示例数据。

## 1.0.0
- 首版：三层关键词查公开广告库、素材反推、文案拆解、落到使用者情况、报告结构与交付前自检。
