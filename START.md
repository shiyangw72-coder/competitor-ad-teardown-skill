# 同行广告反推 v3.14.0

**四渠道接力与可视化看板试验版（v3.14.0-preview），尚未发布。** 请用本地压缩包试用。GitHub 命令只能安装仓库中的版本。完整教程见 [references/setup-guide.md](references/setup-guide.md)。

## 装好后，直接说一句

> 帮我查巴西卖香水的同行在 Facebook 和 TikTok 上投过哪些广告，给我原文、翻译、出处、三版葡语改写和六项投放建议。

换成任意产品、服务或品牌和市场即可。AI 会选当地关键词、核对详情、筛掉相邻产品，并标清哪些平台有结果。你不必提供广告编号。

**免费查询需要能联网执行 Python 的 AI，或能搜索并读取网页的 AI。** 脚本用 Python 3.9+ 标准库，无需浏览器、账号或 API 密钥。免费来源的覆盖随国家、行业和日期变化，两边都可能为零。本次美国 `wicker basket` 就没有合格样本。安装检查仅验证离线功能。英国女装试查的 40 条目标只保留 5 条，其中 1 条 TikTok 官方广告覆盖多地且包含英国。

结果会分开写明采集者看到广告的国家、存档记录的定向国家、TikTok 官方页面地区。仅有展示记录无法证明广告主主动定向该国，也无法证明广告仍在投。需要更多数据时可以导入已有文件。Scavio 增强需另行授权和配置密钥，默认关闭。

手机上，有导入入口就按客户端要求导入 ZIP 或其中的目录。没有入口，可将包内 MOBILE.txt 复制到支持联网的 AI 对话，再说需求。对话版仅在当前会话使用。

## 一键安装

支持直接导入的客户端可选含 SKILL.md 的目录。或解压后在这个目录选一条命令。需 Python 3.9+，Windows 可用 py -3，macOS / Linux 可用 python3。将 codex 换成 claude 或 opencode 可切换客户端。

```sh
python scripts/install.py --agent codex --check
npx --yes skills add . -a codex -g -y --copy
```

第一条会自检并跑离线演示。升级时先加 `--dry-run --force` 预览，确认后去掉 `--dry-run`。第二条可能需联网下载工具。

GitHub 仓库可访问且版本相符时可从远程安装，若返回 404 请用本地命令。

```sh
npx skills add shiyangw72-coder/competitor-ad-teardown-skill
```

## 想一次看几十条广告

## v3.14.0 新增能力

- **`--from-relay <上轮目录>`**：秒级续跑，校验完整性后跳过渠道 1/2 重复联网请求，直接合并渠道 3 或获批的渠道 4。
- **多文件、四平台浏览器导入**：`--browser-import` 可重复传最多 8 个 JSON 文件，支持 **Meta / TikTok / Google / LinkedIn**；新增 `prepare-browser` 一键生成官方链接与预填 JSON 模板。
- **竞品智能速览 + 离线交互看板**：`confirm-market` 自动在 `reference.md` 追加品牌集中度、90天+常青分桶、Hook/CTA 分布，并生成双击即开的 **`peers-board.html`**（零外部资源加载）。
- **`doctor` 四渠道体检面板**：一眼看清各渠道与环境变量就绪状态（不泄露任何密钥）。

## v3.13.0 默认四渠道接力顺序

1. **官方公开 API**（有 Token 时优先；EU-27 + TR 的 Snapchat 免密钥）。
2. **免费公开 `lookup`**（凑不满才继续；`--official-only` 下跳过）。
3. **宿主浏览器可见导入**（`--browser-import cards.json`，正常浏览官方 Meta/TikTok 广告库网页后导入，禁止脚本批量抓取）。
4. **Scavio（付费可选，默认关）**：前三渠道凑不够 `goal` 时停下来报清预计积分（`1 积分/次`）并等用户明确同意（`--scavio-approved --scavio-max-credits N`）才执行。

逐渠道去重合并、凑满 `goal` 即停；`NEXT.md`、`status.json`、`diagnostic.json`、`reference.md` 均逐渠道写清各抓几条及为 0 的原因。

- **Meta 官方 Ad Library API**（EU/GB 近 1 年商业广告，免费）：用户自备 `META_AD_LIBRARY_TOKEN`，包内零密钥；US/BR 如实披露边界。
- **Snapchat 官方 Ads Library API**（EU-27 + TR 免密钥，单列 `--platform snapchat`）。
- **TikTok Commercial Content API**（EEA/GB 审批凭据）+ **许可开放数据**（`--open-dataset` 白名单）。
- 文案只借结构不抄原文；投放建议是建议不是保证。

> 用免费来源，查巴西课程培训在 Facebook 和 TikTok 的广告，目标 40 条。去重并筛掉不卖课程的广告，给我明细和可打开的出处。

把市场、行业和数量换成自己的即可。`--goal 30` 到 `--goal 100` 设定的是**本次所有平台合计的候选目标**。独立编号的广告卡片和单条详情分列。多语言版本可以来自同一广告主，最终复核数可能低于目标，常见行业也可能为零。英国女装首轮目标 40 条，实际只找到一条 Facebook 存档，TikTok 缺样。联网核对几十条通常需要几分钟。只想快速看样例，可以直接说“先快速查几条”。

在电脑上可直接用 `python scripts/teardown.py lookup --country BR --term curso --goal 40 --out ../course-review`。阅读 `NEXT.md`，按原编号核对 `candidates.csv`，执行 `confirm-market` 后看 `peers.csv`。详见[扩展查询](references/expansion.md)。

## 最后会拿到什么

- 只有一条可用广告时，默认提供出处、译意、一版原创稿和一项素材测试建议。多条样本或明确要求三稿六项时，按常规方案给目标、受众、素材、预算与止损、放量、复盘建议。单条也要多稿可在首次 `run --lookup` 时加 `--task strategy --full-plan`。
- 要求完整实看时，需拿到可核实的素材与承接页面，并允许读取。实看、回听和核页记录不齐，完整报告就无法通过。网页抓取只能看到部分静态信息。
- 预算复算可选。不给经营数据就只给公式和条件。有真实数据可算成本线和试增上限。程序不操作广告账户。

脚本负责查询、整理、计算和验收。译意、创作、判断与实看由运行它的 AI 或复核人完成。仅把 ZIP 传到不支持执行的聊天框，无法自动跑脚本。参见[从查询到投放方案](references/plan.md)。

## 免费样本不够时

直接说“帮我按当地说法、用途和品牌继续找。只用免费来源，跨市场参考和之前的记录分开放。” AI 使用 `lookup --expand`，为具体行业准备关键词和排除规则，读完正文再决定是否保留。需要查新数据时不要启用历史优先。详见[扩展步骤](references/expansion.md)。

美国篮子实测在跨市场页面找到了编织篮文案。没有取得可确认美国与柳条材质的同行广告。只有可核实记录才能交付，不保证任何词都能查到。

## 查到 0 条时

请告诉 AI “读一下这次的 diagnostic.json，说明两个平台有没有读到检索页、各有多少条核对过详情的候选。不要发代理地址或凭据。”

`no_match` 表示本次公开样本没有匹配项，换用准确的当地同义词可能有帮助。`unavailable` 表示查询失败，不能据此推断市场需求。出现限流或访问拒绝时停止该来源。默认沿用宿主已经批准的网络设置，不用手填代理。

需要复测时，在解压目录内分别执行，每次换新目录。下面是两组独立查询，免费来源会随时间变化。

```sh
python scripts/teardown.py lookup --term "seguro auto" --country BR --out ../probe-br
python scripts/teardown.py lookup --term "wicker basket" --country US --out ../probe-us
```

## 已有文件时

> 用同行广告反推分析这份广告文件。允许访问公开素材和落地页，禁止付费。你负责筛选、看图、听口播、核对关联公司。给我三版改写和六项投放建议，缺证据就列出来。

**有旧数据，直接说**

> 快速统计这份旧表。告诉我有多少组、多少目录、多少标记在投、时长中位数和满 90 天的比例，先别做完整报告。

**想找同行，直接说**

> 我做什么产品、卖给谁、想查哪个国家。只用免费来源，给我同行广告原文、翻译和出处。

视频抽帧需要 FFmpeg 和 FFprobe。付费查询另行授权。详见[执行步骤](references/workflow.md)和[权利说明](NOTICE.md)。

快速统计命令为 `python scripts/teardown.py quick --input ads.csv --out stats`.
