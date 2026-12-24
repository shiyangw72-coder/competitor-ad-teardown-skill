# 从一句话到可核对的交付

这一页给执行任务的 AI。用户只说产品、市场和目标即可。下列文件由你生成、填写和核对。每轮新建工作目录，保留原件。不要让用户手填表格。

## 先判断用户是否只要统计

只想看旧表、命中、去重和时长时，直接运行 `python scripts/teardown.py quick --input ads.csv --out stats`。无需配置和正式交付。输出仅含 summary.md 和 stats.json，支持带有 observations 的历史 snapshot.json。原表快看只描述已记录的数据，来源自报天数单列。分析截止日无法代替观察日。用户要核实同行、判断市场或完整反推时再进入下面流程。

## 没有数据时

先按[公开查询](public-lookup.md)执行。存档和列表不进入正式统计。用户只要找广告，核对完逐条回复即可。要报告，用 `run --lookup 查询目录` 交接已选同行。只有存档时可做文案和投放参考方案，不能通过完整实看验收。详见[投放方案](plan.md)。筛选、复核和续跑由 AI 完成。

## 正式报告用 run

```sh
python scripts/teardown.py run --input ads.json --product "coffee taster packs" --fetch --out case
python scripts/teardown.py run --url "https://ads.tiktok.com/business/creativecenter/topads/7360523332113055752/pc/en" --product "coffee taster packs" --fetch --out coffee
```

1. 选一行。文件可多个，公开 TikTok 详情一次 1 至 8 个。获准才加 `--fetch`。直读时核对广告编号、发布者、正文和播放器，只确认字段匹配。重复命令复用已读详情。离线用 `--local local.json`，配置与旧决策可用 `--profile`、`--decisions`。下文详述 `--state`。转写见[音频与页面](landing-transcript-linkedin.md)。
2. 只填 NEXT 指定的小表，每批最多 8 条。保留定位信息，填 decision 和 reason，再运行原命令。full 每词抽检最多 20 条，market 保留全部，单项任务默认先挑 3 个候选。`--limit` 取 1 至 8。可额外填 entity_id、entity_basis、seller、angle。已核记录可跳过此步。
3. 看 review.html 或 assets 原文件，按下方第 5、6 节的字段要求填 review.json。已准备的视频须逐条看帧，有音轨须回听。完整报告须核对已取到的页面，至少一条文案同时关联素材与承接页。单例可在 subjects 填署名 name 和包含名称的原句 quote，逐字匹配对应页面的版权行或运营声明。不能据此计入独立主体。
4. 再跑原命令或 `python scripts/teardown.py run --out case`。代码 2 按 NEXT 提示继续，代码 1 检查输入。重抓或换底表另建目录。最新正式报告在 NEXT 指向的 result，evidence.json 留作私下复核。下文另列手工分步命令。

## 1　先确定任务和比较范围

| 用户要什么 | analyze 时指定 | 最终需要什么 |
|---|---|---|
| 免费查询后做投放方案 | `--lookup 目录 --task strategy` | 单例默认一稿和一项素材建议。多例或 `--full-plan` 填六项。仅按已复核样本分析，禁止排名 |
| 找同行原文 | `--task copy` | 至少一条复核同行，带观察日、定位、译意、结构与风险 |
| 只拆素材 | `--task media` | 原文件与实看记录，有图片或视频时分别举证 |
| 判断市场样本够不够比较 | `--task market` | 分市场统计、可比性复核、每市场至少 20 组、主体与季节检查。通过也不等于值得进入 |
| 完整反推 | `--task full`，默认 | 文案、实看、承接、3 至 5 稿、六项建议。可以只做样本分析，市场不足不得排名 |

用户要纯原创、额外数量或自有素材建议时，按实际需求提供补充，标明哪些内容没有同行验证。不要为了得到通过状态私自缩小范围。对没有网页的应用、会话、电话或表单，用经授权可见的应用首屏、会话入口或表单页面的存档作为承接证据。只看到按钮且看不到承接时保留缺口。不要拨号、下单、提交或发送消息。

## 2　每次生成本行业的判断标准

先写清谁买什么，在哪个市场用什么语言，怎么成交。基于三层词、同义词与当地说法生成本轮 `profile.json`。示例见 [配置样例](../examples/profile.json)，切换行业要整体重写。只给 `--product` 时按字面初筛，仍需复核。

| 键 | 怎么填 |
|---|---|
| report_language | 完整报告标签支持 zh、en、es，存档参考方案仅支持 zh，默认 zh。译文、观察和建议由执行者按用户语言填写。其他语种另附用户语言说明，保留验收原文件。 |
| product、include | 目标细分和实际可在广告里看到的本地词组。单复数、缩写分别列，拉丁文字按完整词组匹配 |
| adjacent、exclude | 相邻业务与明确无关词。优先看商品、服务、买家和目的页，绝不按查询词本身判相关 |
| seasonal | 节日、当地旺季、短时促销标记。未命中也可能受季节影响。缺此配置禁止通过市场比较 |
| aliases | 主页名称到品牌组名称的映射，仅合并疑似关联。不要用共用平台当主体 |
| facts | 业务方已核凭据简述到允许使用的准确原短语，例如 `{"产品表 A 第四行":"MOQ 500 pieces"}`。没有凭据留空。不得从同行广告抄到自家事实 |
| goal_groups、goal_brands | 可选的首轮候选组与品牌组目标，默认 30 和 5。达到只提示停下复核，独立性另验 |

例如面向经销商查汽车整车，维修和零配件是相邻业务。改查维修服务，它们的角色就变了。查财务软件，试用、演示预约和付费订阅分开。查培训学校，课程、招生代理和教师招聘分开。查急修服务，区分服务半径、预约和电话接通。查美妆时护肤词可以是目标，查服装时才可能是干扰项。医疗、金融等敏感行业须人工复查资质、广告政策和本地表述，无法确认的功效与收益删掉。

## 3　先用已有数据，再按授权续页

已有导出直接进入下一节。先读 [数据源手册](sources.md)。示范只预览。只有用户本次已明确授权扣费、页数与来源，才给对应命令追加 `--execute`。不同词分别记账，额度合并检查，禁止擅自增加。

```sh
python scripts/scavio.py --query "industrial pumps" --country MX --pages 1 --profile profile.json --state pump.private.json --out p1.json
python scripts/scavio.py --query "industrial pumps" --country MX --pages 3 --profile profile.json --state pump.private.json --resume --out p3.json
python scripts/tiktok.py --keyword "industrial pumps" --country MX --pages 1 --profile profile.json --state video.private.json --out t1.json
```

`--pages 3` 是累计最多三页。第一条取一页后，第二条最多再取两页，分析只导入最新合并文件。TikTok 也支持同样的 `--resume`。用不同文件名保存每次输出。切勿把续查文件或临时地址提交到仓库。结算完成、取完获准素材后，按本地留存要求清理私人文件。

- 每页记录新增文案组、品牌净变化、已核主体净变化、目录、无关与不明条数，以及服务商返回的费用。分组使用候选信号。没有主体证据就报告零个已核，别把品牌数当成公司数。
- 目录过半先收窄词，非目录噪声过半换词，连续两页没有新增候选组停查。相关且不足时才在已授权额度内继续。达到数量目标先复核，覆盖有截断就不排名。
- 只有正常停在 `page_limit` 或 `review_candidates`、同一天、同配置同条件且有后续位置才能续。中断锁、重复位置、计费异常、过期均禁止自动重试。先核对已有导出与服务账单。重新开查可能重复计费。重新试词也占用预算。

## 4　复核并重算

```sh
python scripts/teardown.py analyze --input ads.json --profile profile.json --task full --as-of 2026-12-22 --out initial
python scripts/teardown.py analyze --input ads.json --profile profile.json --task full --as-of 2026-12-22 --decisions decisions.json --out checked
```

用本轮真实截止日替代示范日期。单条须有 `observed_at`，旧记录不补成今天。原始导出至少提供 `id` 或稳定的本地记录、`publisher`、`platform`、`country`、`body` 或 `title`、`keyword` 和观察日。能取得时保留广告直链、图片、视频、链接、起投日和状态。文件级可提供 `pages`、`truncated`、`coverage_checked` 和失败记录，未知时留空。多市场分开组装。严禁自行填“已覆盖”。

1. 复制 `initial/screening-template.json` 为 `decisions.json`。保留定位字段。读原文及各版本，对照 `sampling.json` 非目录抽检表，每词最多 20 个不同广告编号。`direct` 直接同行、`adjacent` 相邻、`exclude` 无关、`unknown` 待核，逐条给至少三字符的具体 `reason`。自动建议不可整列照抄。无依据留待核。已有 `relevant` 只能用已复核标签。
2. 核对 `seller` 卖家类型和 `angle` 广告角度。检查主页编号、域名、母品牌及别名。只有登记资料、官网主体说明等可定位材料能支撑 `entity_id` 和 `entity_basis`。同一集团共用编号，依据包含可定位的具体网页地址或带编号的登记、备案等记录。复核人须确认来源实际支持归属。同域名或相似名称只是疑似关联，冲突先剔除出共性。宁可少报。
3. 执行第二条命令，另有口播与页面补充时可加 `--notes`。检查 `snapshot.json` 的 `families[].screen_result` 和 `verified_markets`，按目录、状态或日期不足、待核、非目标、隔离词、已核在投对账。`markets` 为旧版兼容统计，不能用于结论。某词噪声过半隔离，同广告在干净词有复核证据时保留一次。季节标记分开报中位数，回到非旺季同口径样本再验证。不可用在投观察跨度推断素材寿命。
4. 检索覆盖、抽检、集中度、独立性、语言、卖家及预算不一致时只给验证动作。市场模式会拦下数量或覆盖不足、超过半数来自单一主体、季节性等问题。无数据时不要虚构覆盖。分析目录均为内部底表。

## 5　准备和查看素材

```sh
python scripts/inspect_assets.py --run checked --out selection --limit 3
python scripts/inspect_assets.py --run checked --out captures --local local.json --limit 3
```

第一条只选样。按每类上限优先覆盖不同品牌和细分，再补同组广告。指定 `--refs E编号 E编号` 可定向核对。第二条用于已保存文件。选样后按真实编号为每条关联本地文件，路径相对映射所在目录，禁止越出目录。只填实际有的项。

```json
{"E1234567890":{"image":"media/ad.png","video":"media/demo.mp4","landing":"media/visit.html","url":"https://example.org/product","visited_at":"2026-12-22T12:35:00+08:00"}}
```

**已核对的 TikTok Top Ads 视频**。在原始工作副本逐项确认 `source_checked: true` 和 `relevant: true` 后重新执行 analyze。只对有权读取的公开样本运行以下命令，目录名按实际替换。

```sh
python scripts/inspect_assets.py --run run --out review --fetch --top-ads
```

本地材料优先。缺少直链时重读详情，核对广告编号、发布者、正文和播放器视频编号，读取该视频和封面。每类默认最多三项，可通过 `--limit 1` 缩小范围。核对 `captures.json`，再打开帧图、音轨和页面文字逐项填写 `review-template.json`。视频封面与独立图广告分开计。只看页面文字时说明未核屏幕布局。失效、限流或字段变化不补猜，准备失败的项没有复核条目。网络限制见 SECURITY.md。

页面可用浏览器保存的 UTF-8 HTML 或可见文字，必须记录实际带时区访问时间。跳转后网址不同还要写 `redirect_note`。如获准读取公开资源，可将第二条的 `--local local.json` 替换为 `--fetch`，或组合两者补充缺项。用对应的 `--state pump.private.json` 恢复尚有效的临时链接。只访问允许读取的公开 HTTPS，检查目标再执行。页面解析不会执行脚本，动态页和登录墙记未核，必要时用宿主浏览器复查并另存。只对获准的自有或有权核验的素材执行下载。

查看 `captures.json`，复制 `review-template.json` 为 `reviews.json`，保留 key。打开实际文件后填 `reviewer`、`observation`。未查看留空。逐条核对广告、素材版本和页面是否匹配。

- 图片记录可见构图、原字、焦点及证据局限。仅有视频封面不能推断视频内容。
- 视频本机需 FFmpeg 和 FFprobe。打开实际帧，`frame_times` 至少填两个清单内不同时间点，注明各帧看到的内容。回听后才填 `listen` 的起止秒与 `heard`，导出的音轨最多取前 180 秒。机器转写和画面字幕另记。未回听不得描述口播。
- 页面打开首屏实际核对，`quote` 逐字取自已保存页面，`first_screen` 记录首屏，`action` 记录实际按钮，`destination` 记录按钮指向的地址或表单。静态提取无法证明首屏位置。检查币种、语言、表单字段和履约承诺是否接得住，别提交表单。

## 6　验收并交付

复制 `checked/delivery-template.json` 为 `filled.json`。保留 task 和 inputs，填写复核人、限制与下一步。选择代表性 copies 并删除不用的条目，按原始编号补 translation、structure、risk。原文与报告同语种时可显式填 `"same_language":true` 并省略译意。自动截取优先整句，需要校正时在输入副本的 `review.excerpt` 选择同一字段内的连续短摘并重新分析。只用核实的原文件名、记录序号或广告编号与观察日。JSON 的记录序号从 1 开始，和物理行号不同。每个稿子的 ref 必须出现在入选文案中。逐项填测试假设和 [六项投放建议](field-guide.md)，缺业务数据保留有意义的公式和计算前提。成本上限需要有依据的金额或公式，例如 `可承受单笔获客成本 × 历史合格线索成交率`。禁止填占位词，禁止根据演员外貌推断后台定向，禁止把观察天数当换新周期。

共性允许空数组。最多三项，例如 `{"finding":"两家均先展示配置再引导预约","refs":["E编号甲","E编号乙"]}`。核对同地区、平台、日期、卖家、细分、角度，至少两家已核主体。检查语义，不可仅靠相同标签。素材和承接只描述列有实看记录的广告。

```sh
python scripts/teardown.py finalize --run checked --plan filled.json --captures captures --reviews reviews.json --out delivery
python scripts/teardown.py verify --package delivery
python scripts/teardown.py audit --input old-report.md --out risks.json
```

仅文案和市场任务可省略素材参数。`finalize` 通过时只有程序生成的 `report.md` 可标注该范围通过。缺证时退出码 2，交 `partial.md` 和 `validation.json`，另附可核底表，不把缺证的草稿冒充完整版。修复后用新目录重跑。参数或读写错误返回 1。`verify` 核对本地报告及证据与清单的一致性，无法防止同时改写所有文件。`audit` 只提醒旧稿风险，固定返回 2，永不签发通过结果。

如果宿主不能执行脚本，写明“未执行自动验收”。脚本无法确认事实本身、广告效果、访问者身份、口播含义或复核人是否真看过。最终还要人工或由有相应能力的 AI 对照原始证据复核。
