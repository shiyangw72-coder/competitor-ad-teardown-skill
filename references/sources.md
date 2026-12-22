# 公开广告查询与接入

需要无浏览器查询时先执行[免密钥查询](public-lookup.md)。本页保留交互式官方详情、旧版导入和可选服务。

## Find

有产品、服务或品牌就开始。以下都由 AI 完成。用户只说一句话，不需要给广告链接、导出文件或填表。没有明确买家时先查同类商品或服务，区分零售与批发。用户只要某个平台时加 `--platform facebook` 或 `--platform tiktok`。用户只允许官方来源时跳过存档。只有离线材料时不发请求。

### 第一步　找广告

选一个具体市场，用当地语言生成核心词、同义词和购买场景。按实际业务选词，例如 B2B 工业泵要排除租赁、教程和配件，语言培训要区分招生、招聘和课程测评。不能仅凭“外贸”或“软件”认定同行。把下面示例的词、地区和输出路径换成本次任务的值。日期使用运行机器的当地观察日。

```sh
python scripts/teardown.py find --term coffee --country US --out lookup-start
```

没有详情输入时只生成准确的搜索入口，退出码 2。**立即由你打开 status.json 里的 routes，不要把操作转给用户。** 如宿主已有网页工具，可直接先搜索再汇总。对搜索结果不相关或不足的平台继续试准确别称、当地词或已知品牌，必要时翻页。不要把没有命中解释为市场没有广告。遇到访问限制就停止该受限操作，不重试冲击，不绕过登录或验证码。

- **Facebook**　用浏览器打开 facebook 入口。核对实际地区、搜索框、Active ads 和 Platform: Facebook，失效则在筛选器里手动选择。逐条从相关卡片打开 See ad details。记录卡片编号和对话框可见文字，保留换行，每条单独保存。不要把整页、个人账号、Cookie 或授权参数存入文件。链接只保留筛选参数。动态页面可能只有在浏览器中才有内容。
- **TikTok**　用宿主网页搜索执行 search 中的站内检索词，可加市场名。再检查 tiktok 入口的国家、词和日期。点 See analytics 后取真实的 Top Ads 详情编号。搜索索引和当前榜单时间范围可能不同，不能混称“最近 30 天”。只有公开详情的 Ad caption 才是正文。搜索摘要和站内空白占位不算。若指向国际驾照的广告碰巧搜到了咖啡，按无关排除。

### 第二步　核对和分流

浏览器可见证据放在外部工作目录的 browser.private.json 数组。下面是字段示意，不得用示意值交付。日期取实际观察日。`country_seen` 取界面上实际显示的英文国家名或两位代码。`id` 使用带引号的数字字符串。英文 Facebook 详情从 Ad Details 开始，包含状态、两处相同 Library ID、发布者、Sponsored、Open Dropdown 和正文。`title` 及 `cta` 可选，只能填同一详情文字里确有的整行。详情没有清晰正文、界面语言或结构不兼容时按下方人工核实方式，别改造页面文字去适配程序。

```json
[
  {
    "platform": "facebook",
    "observed_at": "YYYY-MM-DD",
    "country_seen": "US",
    "platform_label": "Platform: Facebook",
    "search_text": "coffee",
    "url": "实际筛选结果页地址",
    "id": "卡片编号",
    "text": "单条详情的可见文字，原样保留换行"
  }
]
```

一次合并多条。下面的历史编号仅供开发者复测，正式查询必须换成本次找出的编号。只查某一站可以省掉另一个输入。单批上限为四个词、二十四个浏览器记录、八个 TikTok 详情。保存本批材料，换目录追加下一批，同平台按编号去重，保留不同版本待核。

```sh
python scripts/teardown.py find --term coffee --country US --browser browser.private.json --tiktok 7342315962610253825 --out lookup-coffee
```

- Facebook 只取首段可核对文字。主动对照标题和按钮，确认没有把域名、视频时间、商品卡标题当正文。脚本校验筛选、日期和编号一致性，不能证明录入者真的访问了该页。地区只是检索范围，不能当精准定向。
- TikTok 按编号读取官方详情，核对可见品牌、正文与公开页面数据。地区仅在可见单一地区及页面代码相符时使用，折叠、冲突或多地区保留参考。网页读取失败但浏览器实际可见时，可传一个含 platform、observed_at、id、url、text 的 tiktok 对象，正文范围从 About this ad 到 Ad performance，不能映射到单一两位代码的地区只作参考。另一种方式是下文的 `capture --fields`。禁止从文件名或查询词反推国家。
- 只有在允许第三方公开查询时才能加 `--archive`。会把首个关键词传给 [Crush 公开广告存档](https://trycrush.ai/ad-library/search)，优先读取词与广告或品牌匹配的前三条详情。核对正文、发布者、Facebook 平台、编号和 Meta 回链。即使只有终端也能执行 `python scripts/teardown.py find --platform facebook --term CRM --country US --archive --out lookup-crm`。用户看的是第三方历史记录，必须明确标注未在原平台复核。只能用已获准的出口代理，见 SECURITY.md。
- 没有命令行或网页改版时，由宿主打开详情，逐条核对编号、发布者、原文与市场。只交付带原链接和观察日期的人工核对结果，标出未运行程序校验。没有浏览和搜索权限时如实说明缺口，不能改用内置历史案例交差。

### 第三步　直接回答

读 NEXT.md 和 status.json。返回 0 只表示各请求平台都至少有一条匹配关键词和地区范围的官方详情。2 表示还需要查，已取得的结果保留。1 表示执行错误。跳过的单条与原因见 checks。结果不保证完整。联网页面可能随时变化。

- `ads.json` 是候选。按商品或服务、买家和用途逐条复查，把相邻产品和噪声剔除。每个平台单独列广告主、编号、原文短摘、自然译意、官方详情入口、观察日。短摘保持逐字可查，最多 20 词、90 字符。限制单列。不要推断转化、预算或仍在投。
- `references.json` 只作参考，含第三方存档、未知或不同地区。若只有这一类，仍可给用户有用的文案参考和对应链接，说明范围，不能拿来补数量或排名。`--archive` 单独执行的预期退出码是 2。
- 需要文案拆解时，接着运行 `python scripts/teardown.py run --input lookup-coffee/ads.json --product coffee --task copy --out case`。筛选和译文由 AI 完成。正式验收沿用[工作流](workflow.md)。Scavio 与官方 API 是独立可选通道，不从公开查询自动切换。


## 公开详情直读

有 TikTok Top Ads 详情链接且允许联网时，运行下面的命令。无需保存 txt 或提供付费令牌。

```sh
python scripts/sources.py capture --live --url "https://ads.tiktok.com/business/creativecenter/topads/7360523332113055752/pc/en" --out live.json
```

只读取指定广告的公开 HTML。校验广告 ID，忽略追踪参数、隐藏内容和脚本。只有页面中的外链和落地页文字一致时才带出网址。返回的 `source_checked` 默认 false。逐项对照详情、编号和文案，核对通过后在工作副本标 true。未披露国家时仅供文案参考，不进入市场判断。登录墙和字段变化直接报错，按下文手工核对实际可见字段。需要可信出站代理时见 SECURITY.md。

若需要核对视频，可在分析后按[流程](workflow.md)执行 `--fetch --top-ads`。此选项单独解析同一详情中的公开播放器 JSON，不执行页面脚本。未选该项时不自动访问播放器。

## 免密钥入口

已配置且获授权的第三方连接见下文。走免费路线时使用宿主网页搜索、浏览器和公开广告库。按以下顺序自己执行。不要让用户为免费分析去注册服务。用户限定平台、只离线或禁止浏览时尊重范围。

1. 按行业和目标人群生成检索词。快速查文案用 2-4 个高相关词。全面调研可用 8-12 个词，覆盖品类、具体产品或服务、差异点及本地说法。每个词保留原文和用户语言释义。只给产品时从 3 个候选市场起步，必要时扩大至 6-10 个，先检查语言和交付条件。各国用语义匹配的核心词，保持相同取样窗口、排序和深度。冷门词查不到先尝试常见名、别名、品牌和当地语言。
2. 在支持脚本的环境可生成批量入口。`plan` 只写路线，不发送请求。逐个使用宿主的网页工具访问，检查界面筛选实际生效。页面不接受链接参数时手动设置。不要把参数里的国家或时间直接写成广告事实。
3. 从真实详情提取可见字段。记录平台、详情链接、广告 ID、发布者、主页 ID、原文短摘、按钮、素材、时间和该条显示的国家。逐条确认在投状态。没有广告详情就只交付“候选链接”，不要用搜索引擎标题补原文。
4. 若查询失败或结果被截断，保留访问状态。只对能打开的样本给结论。需要翻页时逐页去重，到已足够、数据用尽、访问受限或授权上限即停。未使用的预算不转用于新服务。

```sh
python scripts/sources.py plan --country MX --term "software de inventario" --term "control de almacén" --out plan.json
```

| 入口 | 怎么查 | 记录限制 |
|---|---|---|
| [Meta 广告库](https://www.facebook.com/ads/library/) | 选择市场、广告类别与状态，先搜词再按主页复核。Facebook 和 Instagram 仅按实际显示的平台标记。打开单条广告并核对资料库编号 | 同一广告有多个投放版位时不可当作不同商家。看不到详情时不要把搜索页当作广告永久链接 |
| [TikTok Top Ads](https://ads.tiktok.com/business/creativecenter/inspiration/topads/pc/en) | 选地区、关键词、行业。也可用 `site:ads.tiktok.com/business/creativecenter/topads/ "Ad caption" 加当地词` 检索，打开每个结果检查正文 | 授权展示的创意榜是参考样本，不能判定目前在投。地区折叠未展开就填未知。[平台说明](https://ads.tiktok.com/resources/help/article/top-ads?lang=en) |
| [Google Ads Transparency](https://adstransparency.google.com/) | 先明确真实商家名或域名，逐个查询，再选地区和日期。核对广告主及展示内容 | [按商家或网站查找](https://support.google.com/My-Ad-Center-Help/answer/12155361?hl=en)。展示日期不同于连续投放期 |
| 其他平台、用户提供的导出和截图 | 记录文件名、行号、图号或时间码。不同平台范围分列 | 官网和落地页可核对商品，无法替代广告库正文 |

无终端就手工保留同一字段。对于 TikTok 英文详情，优先按本文后面的“TikTok 优先读可见字段”处理。兼容方式可把实际可见的详情段落直接传给解析器。解析后与页面复读，只有确实匹配才使用。多地区显示不猜国家。

```sh
python scripts/sources.py capture --text visible.txt --url "https://ads.tiktok.com/business/creativecenter/topads/7360523332113055752/pc/en" --observed 2026-12-22 --out captured.json
```

## 可选 Meta 官方接口

仅当用户有权限并希望使用时，读取本地环境变量 `META_AD_LIBRARY_TOKEN`。密钥不要在对话、命令行、配置、调试或查询日志中出现。使用支持的官方版本，以下版本号仅为示例。先确认授权覆盖、字段和适用地区。[API 说明](https://developers.facebook.com/docs/graph-api/reference/ads_archive/) 指出可查类别与触达地区有关，不能据此假设全球普通商业广告都能查到。若不能覆盖，改用网页或用户提供的数据。

```sh
python scripts/sources.py meta --term "mobilier" --country FR --version v27.0 --pages 2 --out meta.json
```

只查询 ACTIVE，最多 10 页，每页请求上限 25 条。只使用官方固定主机、请求头授权和返回的分页游标，拒绝跳转。分页未完会标截断。错误返回非零退出码，不能当空查询计入报告。无须密钥的路径不会读取该变量。Scavio 为可选的第三方服务，使用前核对授权范围。

## 查询日志

每次保留观察日与时区、平台、国家、词语及翻译、筛选、分页、总量是否已知、取回数、去重数、噪声、拒收、成本、余额和证据位置。状态分 planned / ok / zero / truncated / blocked / failed。未知值填 null。语义相同的多次命中勿累加为市场总量。单独写入私有任务目录，查询失败要保留简短原因但不得保存完整凭据、请求头或登录页面。监测时重复使用相同关键词、筛选和取数方式。

## Scavio 与其他第三方数据源

### 路线选择

- 用户只给品牌或官网且未开通接口时，若允许联网并有浏览器，可访问 [Scavio 免费查询页](https://scavio.dev/tools/competitor-ads-lookup)。只输入公开品牌或域名。核对页面显示仍为免费且未要求开通，再执行查询。在 Meta 或 Google 切换后核实广告主、ID 和状态。免费页面可能只展示一部分，广告主匹配也可能混入其他主体。
- 如果使用 [关键词试查页](https://scavio.dev/meta-ads-api)，先检查剩余免费次数、输入词和界面状态。界面仍写 sample、captured example，或出现人机验证时，当前代码框是样例，不计入结果。不要绕过验证。只有看到本次请求已成功返回并核对内容后才可采用。国家、状态未显示就不能自行补齐。
- 设置了第三方数据服务并授权本次使用时，优先复用已跑通的连接。通过 `SCAVIO_API_KEY` 环境变量读取 Scavio 密钥。不要要求把密钥发到对话、代码或项目文件。仅凭环境变量存在不能推断有消费授权。无密钥时免费路径与本地分析都能独立执行。
- 用户有其他供应商时，先看官方文档，核计费方式、允许用途、字段、分页、错误码及密钥保管方式。可使用其已授权连接或另写适配器到项目扩展目录。不要把新供应商令牌发给本适配器，不改固定主机。
- 先用一词、一国、一页检查实际返回，核对页面名、广告 ID、起始日、状态、正文、CTA、落地页、图片和视频。记录每页来源、请求数量、已确认消耗、余额和截断状态。剩余额度未知时不自动翻页。
- 查询预算按所有市场、关键词、翻页、单广告详情合并计数。先确定任务总上限，再分配每次命令的页数。之前已有明确授权并在限额内时直接做，不重复请求。未确认收费上限就按免费路线执行。

### 三种请求

[搜索](https://scavio.dev/docs/meta-ads-search) · [按主页](https://scavio.dev/docs/meta-ads-advertiser) · [按广告 ID](https://scavio.dev/docs/meta-ads-ad) · [认证](https://scavio.dev/docs/quickstart)

以下命令默认预览，不联网、不写入。只有在确认已有权限与额度后才在命令末尾增加 `--execute`。运行路径和文件名由 AI 自己处理。

```sh
python scripts/scavio.py --query "cestas de almacenaje" --country ES --pages 1 --out first.json
python scripts/scavio.py --page-id 15087023444 --country US --status active --pages 2 --out brand.json
python scripts/scavio.py --ad-id 1046730950862281 --out detail.json
```

执行成功后运行 `python scripts/teardown.py analyze --input first.json --out analysis`，观察日与分析日不同时显式传 `--as-of`。详情不推断国家。查询与主页默认只取 active。查看历史用 `--status inactive`，混合样本用 `--status all`，关键词精确匹配可加 `--exact`。

脚本只向 `https://api.scavio.dev/api/v1/meta-ads/` 的三个官方端点发送请求。按页数设置请求上限，每次最多 30 页。当前官方文档按每页或单条详情 1 积分描述，实际以服务返回为准。额度与计价可能变化。`total_is_capped` 为真时不声称精确总数。`has_next_page` 与 `next_cursor` 控制翻页。累计费用只汇总已确认值。游标、密钥不进报告。

Meta 列表逐页保存。追加请求之前，输出文件保留一个 `partial` 检查点。正常结束才写出最终状态。重复页也要查 `pages` 里的 `credits_used` 和 `credits_remaining`。`count` 为服务返回行数，`new_ids` 为新增编号数量，`accepted` 为保留的不同记录数量。相同编号的文案或素材有变化时，先保留新记录，再判断是否继续。若没有新增编号却有新版本、同时仍有后续页，`no_new_ids` 表示已主动停查，不能宣称覆盖全部记录。

- 退出 0 表示请求完成、达到指定页数或保留新版本后主动停查，仍须看 truncated。预览退出 0 也不表示取得数据。
- 退出 1 表示缺授权、首请求失败或响应不可信，不能当作零结果。401 检查授权，429 停止追加，网络问题先保留原因，不悄悄重试付费请求。
- 退出 2 表示超出可确定的计费条件、额度用尽或后续分页失败。部分成功会保留已取得的页并标 partial，默认分析器拒绝将失败批次作为正常结果。仅核对已返回的个案，不得补零、排名或自动重查。计费未知或余额为零的告警优先于达到页数上限。
- 退出 130 表示用户中断。先检查已有文件及账单。已落盘的页可供核对，尚未收到确认的费用和结果均为未知。

### TikTok 优先读可见字段

先打开对应详情，核对 URL 内的广告 ID，直接读取当前页面里标识为广告正文的可见区域。无需让用户另存页面。宿主有终端时可将取得的字段通过标准输入发送给 `sources.py capture --fields -`，也可用 `--fields card.json`。没有终端时按同样字段直接交付。文本方式 `--text -` 读取有明确边界的可见内容，只作兼容备选。

```sh
python scripts/sources.py capture --fields - --url "https://ads.tiktok.com/business/creativecenter/topads/7360523332113055752/pc/en" --observed 2026-12-22 --out card-output.json
```

输入单个 JSON 对象。`id` 须与实际打开的详情一致。`detail_seen` 只有确实见到详情时填 true。`ad_caption` 是正文短摘。`caption_evidence` 为实际看到的文案字段内容，短摘必须为它的连续子串。`region`、`brand` 和 `industry` 只填页面明确披露的值。内容一致性检查不证明页面真实性，AI 仍须回看来源。改版时优先提取明确的字段，拿不准就不填。不要把广告标题、标签、台词或链接文字误认为正文。

### 第三方适配器最小交付规范

按国家、关键词及页号保存独立脱敏记录，保留上游 ID、观察时间、状态、排序、是否截断、总量是否封顶、请求成本和剩余量。统一输出为带 data 数组的 JSON 包装。原始字段不一致时扩展别名并添加离线测试。分别测试有效零结果、未授权、限额、部分分页、重复数据及信息缺失。确认可用后只复用已验证的配置。

### TikTok 第三方结构化查询（Scavio）

以下三条命令任选一条，在包含 `SKILL.md` 的目录执行。`--out` 必填。预览不联网、不生成文件。已获授权时在本机设置 `SCAVIO_API_KEY`，选一个尚不存在的输出文件，确认允许的总页数后才加 `--execute`。先试一页。

```sh
python scripts/tiktok.py --mode search --keyword "cestas organizadoras" --country MX --period 30 --order-by for_you --limit 20 --pages 1 --out search.json
python scripts/tiktok.py --mode top --industry label_22108000000 --country US --limit 20 --pages 1 --out top.json
python scripts/tiktok.py --mode detail --ad-id 7361015644840312839 --out detail.json
```

- 检索时用关键词或服务提供的行业键，`--period` 可选 7、30、180 天，默认 180。按需提供 `--objective`、`--ad-format` 或排序。热门列表不套用检索专属条件。两种列表均需国家，每页 1 至 50 条，一次最多 30 页。
- 详情仅传广告 ID，不填国家。请把示例 ID 换成实际命中项。对不上编号就停。查询地区与详情披露地区分别保存。多个地区的互动量只代表整条广告，不可复制为各国效果。
- 翻页前保存已确认结果。只有明确还有下一页、余额充足且本页报告消耗 1 积分时才继续。金额和计费以服务方账单为准。费用未知保留为空。无下一页正常停止。到页数上限仍有余页时 `truncated=true`，退出码 0 也须披露覆盖缺口。
- 缺密钥或首页请求失败时退出码为 1。后续页失败时保留 `partial`、失败页及已确认的费用。部分成功或因余额、计费问题提前停止时退出码为 2。检查 `pages`、`stop_reason` 与账单，禁止自动重跑。部分文件仅供复核，不作为完整样本输入。错误、样例和零命中分开。
- 只有标题时展示标题摘录，正文、日期、在投状态未披露就留空。CTR 与互动量只作参考。视频签名地址不公开。第三方采集和平台原页复核分别标记。不同平台不合并排名。

核对接口时可查看 [搜索](https://scavio.dev/docs/tiktok-ads-search)、[热门](https://scavio.dev/docs/tiktok-ads-top) 和 [详情](https://scavio.dev/docs/tiktok-ads-detail)。本版适配器以离线模拟响应做回归测试。

## 本机凭据

宿主可直接注入 SCAVIO_API_KEY。`python scripts/scavio.py --check-key` 仅检查本机是否可读。若已安装 keyring，且系统凭据库服务名为 scavio，可在预览、检查或授权执行命令后加 `--keyring-account 账户名`。不可读时停止，切勿将密钥写进命令行。
