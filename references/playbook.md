# 数据处理手册

命令从解压后的项目目录或安装目录运行。输入输出使用独立任务目录。以下相对路径仅演示用法，用户的原始文件保持只读。Windows 可用 `py -3`，macOS/Linux 常用 `python3`。脚本仅依赖 Python 3.9+ 标准库。

```sh
python scripts/teardown.py doctor
python scripts/teardown.py demo --out demo-run
python scripts/teardown.py analyze --input ads.json second.csv --country FR --platform meta --as-of 2026-12-22 --out run-01
python scripts/teardown.py diff --old run-01/snapshot.json --new run-02/snapshot.json --out changes.json
```

`doctor` 检查本地能力，不探测用户登录状态。`demo` 只使用随包历史短摘。`--country`、`--platform`、`--keyword` 是输入缺字段时的默认值，混合文件要逐条填写。截止日默认当前机器日期，查询跨时区时显式传入。除演示外，不自动加载案例。每次输出目录必须是新目录。

## 输入契约

支持 UTF-8 JSON 数组、最多 5 层 data/ads/results/items/rows 包装、逐行 JSON、带表头 CSV。广告 ID 以字符串保存。CSV 不适合多文案数组或注释，复杂内容优先使用 JSON。支持 page_name、ad_archive_id、ad_creative_bodies、ad_delivery_start_time、snapshot 等常见字段，详见 normalize_ads.py。新增供应商先把对方的原始字段映射到下表，保留原始文件及其行号，禁止把接口报错展开为空数组。

| 字段 | 用途 |
|---|---|
| platform, country, id | 平台名、小写如 meta，市场优先 ISO 双字母如 MX，真实广告 ID 缺失时留空 |
| publisher, page_id, entity_id | 发布名称、主页标识、经人工核实的独立主体标识。疑似相同标为待核，不臆造企业身份 |
| body, title, cta | 原文或数组。保留所有版本，勿自行拼对标题和正文。字幕和转写另列 |
| media_type, images, videos, cards, link_url | video/image/carousel/catalog 等，图片视频可为多个链接或本地文件标签 |
| start_date, end_date, observed_at, is_active | 日期按 YYYY-MM-DD。观察日取实际核对日期。状态 true、false 或 null。时间戳按 UTC 日期，文本按原记录日期 |
| source_type, source_url, source_checked | detail、api、scavio_api、scavio_web、top_ads、export、historical、organic、search_result 等。只有核对详情或正式返回才标 true |
| keyword, languages, relevant, seller, segment, angle | 关键词、广告语言、是否相关、卖家类型、子品类、角度。先核对再填。auto_relevant 为独立初判，relevant 为二次复核。未知用 null |
| review | 可选对象，含 excerpt、translation、structure、weakness、change、draft。摘录必须逐字匹配某一个正文或标题，最多 20 词且 90 字符，优先只摘必要片段 |
| reference_only | 示例或历史演示设 true，禁止纳入在投榜或正式趋势对照 |

上游返回若标识为 sample、preview、planned 或 captured example，不算真实查询结果，分析器会拒绝。可用 `{"data":[...],"query_log":[...],"truncated":true}` 附带已成功获取但截断的查询日志。处理网页时由 AI 根据看见的详情构建上述记录，保留证据位置。不得让用户自行填表。先核验原始文案，再补充 review 后重新分析到新目录。未给 review 时脚本只准备短摘，翻译、行业判断、创作和完整报告由宿主 AI 执行。原始数据不接收模型自拟的“同行示例”。

## 如何处理在投状态与结束日期冲突

| 输入 | 处理 |
|---|---|
| 来源为 `scavio_api`、`scavio_web`，或明确带 `provider=scavio` 的导出，状态为在投，且能核实观察日 | 结束日早 1–2 个日历日可保留。早 3 天及以上标日期冲突 |
| Meta 官方接口、其他服务、普通文件、来源冲突、观察日缺失，或有明确的 `ad_delivery_stop_time` | 不放宽。显示在投但结束日期早于判断日时标记异常 |
| 结束日早于开始日、日期格式错误、未来观察日、同日状态冲突 | 保留原有异常处理，不得用两天规则解除 |
| 无结束日、结束日与观察日相同或结束日尚未来临 | 按正常规则检查其他字段，无需使用容差 |

日期按来源记录的日历日比较。例，12 月 22 日看到标为在投的 Scavio 记录，结束日为 12 月 20 日，可保留并标注相差两天。若 12 月 23 日仍是同一结束日，就放入待核项。此变化不证明已停投。没有观察日不能把手工指定的分析日当成已核实的查看时间。

JSON 包装可在文件级标出 `provider`、`source_type` 和 `observed_at`，单条记录有自己的字段时优先保留。不得仅凭平台为 Meta、文件名或广告链接推断供应商。CSV 需要逐行记录来源及观察日。

每条记录的 `scavio_grace_days` 保存实际放宽天数。汇总的 `grace_groups` 只计入选代表使用容差的在投文案组。`grace_crossing_90` 单列按结束日计算未满 90 天、按观察日计算已满 90 天的组。不要把观察跨度解释为连续投放。

## 输出与检查

- `summary.md` 给基础统计，`copy-bank.html` 可离线搜索、筛选和打印，`copy-bank.md` 和 `copy-bank.json` 给逐条短摘，每个 ID 选一个代表版本，原文数组在快照中。`observations.csv` 供人工筛选，每次命中一行。明细文件不直接对外分享。
- `snapshot.json` 含来源文件摘要、查询元数据、拒收原因、逐条观察、文案组代表、分市场汇总。可回查标记只核对链接形式、观察日期和采集者声明，不能替代打开页面。新来源需要人工核对并按需扩展 `matches`。
- `analyze` 返回 0 为处理完成，2 表示含被拒收行，需检查快照，1 为输入或执行错误。空输入必须与错误分开。兼容旧命令 `python scripts/normalize_ads.py --input ads.json --out base.md --json-out groups.json --csv-out rows.csv`，CSV 现在保留每次命中，JSON 的 variants 保留组内广告与 hits。
- 对同平台、同国家和同 ID 的多次命中取最近观察并保留明细；同日状态矛盾就写未知。无 ID 只用完整记录的稳定摘要去完全重复。再按页面、媒体类型、全部正文、全部标题与按卡片排列的文案聚合。文字忽略大小写和连续空白，保留版本顺序，不推断标题与正文一一配对。不同文案组不等于独立同行，广告 ID 数也不能证明做了多少次 A/B 测试。
- 时长计起始日与该记录观察日之差，不能证明持续花费。无观察日时使用指定截止日并注明假设。明确的观察日早于截止日时不计入当日在投，复算历史批次请把 --as-of 指定为原观察日。已停无结束日、状态未知、异常日期、目录、明显不相关记录不得参与当前时长比较。目录含模板和动态类型，人工核对误分类。
- 数据表仅做基础过滤。先区分目标卖家类型、语言、主体、市场，再做正式比较。按 `sampling.json` 的稳定抽样复核每个关键词最多 20 条唯一记录，少于 20 条全看，注明方式与前后噪声率。噪声过半单列。长投默认 90 天作为观察口径，报告分子、有效分母、日期覆盖率。未知独立主体不补齐。

## 按广告核对落地页和口播

分析输出的 `evidence.md` 用于阅读，`evidence.json` 保留结构化记录。即使没有文字也检查证据表。复制 `evidence-template.json`，保留 `ref`、`platform`、`country`、`id`、`as_of`。将实查记录交给 `analyze --notes` 并使用新的输出目录。原始输入、观察日期和筛选条件应与第一次一致。[操作示例](landing-transcript-linkedin.md)

## v3.4.0 的记录规则

- 增加 `--task`、`--profile` 与 `--decisions`。逐条复核后才使用 `verified_markets`。`summary.md` 和 `evidence.md` 仅供查证。按 [验收流程](workflow.md) 生成最终报告。

- `observed_at` 填实际采集或复核日。支持文件级日期和行级日期，行级优先。`--as-of` 是分析截止日，无法补证缺失的采集日。
- 输入没有广告 ID 时，优先保留来源系统给出的稳定 `local_id`。缺少该字段时按素材和原始内容生成临时编号。修改译文、点评或复核备注不应改变该编号。没有平台 ID 的记录不能据此追踪真实停投。
- 同一平台、编号和日期的 Meta 搜索与未披露国家的详情一起出现时，未知国家的详情保存在 `supplemental_details`，不另建一个市场。已知市场分开保留。快照的 `unique_ad_ids` 按平台和广告编号去重，不含无编号记录。
- `query_log` 中的失败记录单独核对。全部失败会拒绝分析。混合日志用 `query_id`、`request_id` 或一致的关键词及地区归属记录。无法确认的行进入拒收表，禁止将不完整范围用于排名。
- 轮播卡片保留在 `cards` 数组中。`review` 可指定原文位置，卡片和版本编号均从 1 开始。例如，`{"excerpt":"Wholesale","excerpt_field":"title","excerpt_card":2,"excerpt_version":2}` 表示第二张卡的第二版标题。字段值可选 `body` 或 `title`。选定位置与原文不符会报错。未指定时按可用原文定位，并在 `excerpt_matches` 列出同文候选。
- 同一编号当天出现多个文案记录时，参考卡保留一个编号，`copy_versions` 指向各记录的文件及行号。不同来源报告的发布者冲突时应核实，未知品牌不能覆盖唯一已知品牌。
