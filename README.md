# 同行广告反推 · Competitor Ad Teardown

**v3.7.1**　[English](README.en.md) · [AGPL-3.0](LICENSE) · [快速上手](START.md)

## 装好后，直接说一句

> 帮我查巴西卖香水的同行在 Facebook 和 TikTok 上投过哪些广告，给我原文、翻译和出处。

换成任意产品、服务或品牌和市场即可。AI 会选当地关键词、核对详情、筛掉相邻产品，并标清哪些平台有结果。你不必提供广告编号。

**免费查询需要能联网执行 Python 的 AI，或能搜索并读取网页的 AI。** 脚本用 Python 3.9+ 标准库，无需浏览器、账号或 API 密钥。免费来源的覆盖随国家、行业和日期变化，两边都可能为零。巴西 `seguro auto` 实测得到 Facebook 2 条、TikTok 1 条第三方存档。美国 `wicker basket` 两边都成功读到检索页，但都没有匹配到合格样本。安装检查仅验证离线功能。

结果会分开写明采集者看到广告的国家、存档记录的定向国家、TikTok 官方页面地区。仅有展示记录无法证明广告主主动定向该国，也无法证明广告仍在投。需要更多数据时可以导入已有文件。Scavio 增强需另行授权和配置密钥，默认关闭。

手机上，有导入入口就按客户端要求导入 ZIP 或其中的目录。没有入口，可将包内 MOBILE.txt 复制到支持联网的 AI 对话，再说需求。对话版仅在当前会话使用。

## 一键安装

把源码包或安装包解压，进入能看到 `SKILL.md` 的文件夹。用 Codex 的话，复制这一行。需要 Python 3.9 或更高版本。

```sh
python scripts/install.py --agent codex --check
```

看到 `Installation verified` 就表示安装、自检和离线演示都通过了。重新打开 AI 会话，用上面那句话开始在线查询。Windows 找不到 python 就换成 `py -3`，macOS / Linux 可用 `python3`。Claude Code 或 OpenCode 用户把 `codex` 换成 `claude` 或 `opencode`。

**习惯用 npx 的用户**可以改用下面这行，从当前解压目录安装到当前用户的 Codex。首次运行可能需要联网下载安装工具。两种方式选一种即可。

```sh
npx --yes skills add . -a codex -g -y --copy
```

**从 GitHub 一键安装**需要仓库对你可见，且已发布目标版本。若提示 404 或无权访问，请用上面的本地命令。安装后检查版本。

```sh
npx skills add shiyangw72-coder/competitor-ad-teardown-skill
```

还想要改写时，把要求放到同一句里。

> 我做家居收纳，帮我找墨西哥同行广告。先给西语原文、中文意思和能打开的出处，再给三版改写。只用免费来源。

有旧数据就说“先帮我统计这份旧表”。会立即给出去重、目录、状态和时长。不必填复核表。要完整反推，再加一句“看图片和视频，打开广告点进去的页面，给我三版改写和六项投放建议”。

## 无浏览器查询

面向开发者的独立复测，每次使用新目录。只输入国家和检索词即可，默认查双平台。脚本按次限量访问，不用预先准备广告链接。

```sh
python scripts/teardown.py lookup --term perfume --country BR --out lookup-01
```

打开 `lookup-01/NEXT.md`，先按产品、用途和买家判断。AI 用 `confirm-market --out lookup-01 --keep` 加上本轮保留的编号，生成 `peers.json`。没找到就不加编号。只有本次所查平台各有合格同行，复核才返回 0。获取和复核是两个独立步骤，缺项都返回 2。

- Ad Repository 支持双平台国家、关键词检索，逐条确认 Seen in。Media Ads Library 补充 Facebook 的公开定向信息，主要覆盖部分欧洲市场。可用 `--platform facebook --target-only --category shoes` 只找能验证定向的鞋类广告。
- 宿主能联网搜索时可把本次找到的 TikTok Top Ads 详情交给 `--links found.urls`。仅官方可用 `--official-only`。没有官方详情时留空。
- 找灵感可以另外用 `--references-only`。这条历史参考模式保留 Crush、PiPiADS、SocialPeta，不用于国家验收。

只使用宿主已有的可信网络设置。支持带认证的 HTTP、HTTPS、SOCKS5 和 SOCKS5H 代理。用户无需填写代理地址或申请广告 API 密钥。

结果为 0 时，请让 AI 看 `diagnostic.json`。看到 `no_match` 表示此次可读的样本里没有匹配项。看到 `unavailable` 表示查询没能完成，无法推断当地是否有广告。检索页初筛数、核对过详情的候选数和最终保留的同行数分开报告。

详见[免费查询步骤](references/public-lookup.md)和[联网实测记录](TESTING.md)。

## 有文件或需要正式报告

> 用同行广告反推分析这份广告文件。允许访问公开素材和落地页，禁止付费。你负责筛选、看图、听口播、核对关联公司。给我三版改写和六项投放建议，缺证据就列出来。

**执行者只需要一个入口**。在独立工作目录保存结果。先确认有权访问本批次的媒体和页面。下面两条选一条。第一条用自己的文件，第二条用公开的历史咖啡广告。

```sh
python scripts/teardown.py run --input ads.json --product "你的产品" --fetch --out case
python scripts/teardown.py run --url "https://ads.tiktok.com/business/creativecenter/topads/7360523332113055752/pc/en" --product "coffee taster packs" --fetch --out coffee
```

读输出中的 NEXT.md。若提示筛选，只改当前小表并重复原命令。准备完成后，AI 打开 review.html，实看并填写 review.json，再运行原命令。缺项时只给清单，全部通过后自动生成报告并校验证据。常规操作无需通读源码。详见[步骤](references/workflow.md)。

## 选一个包

- **安装包**给日常用户，含全部运行脚本、操作手册、历史短摘、安装器、许可证和来源说明。导入支持 Skill 的客户端，或解压选择含 SKILL.md 的目录。
- **源码包**给维护者，另含自动测试、联网检查、构建程序、版本记录和可离线浏览的 [历史文案库](examples/copy-bank.html)。安装后功能相同，两包不用重复安装。

也可以直接把安装包交给支持脚本的 AI，说“安装到当前用户的技能目录，检查版本并运行离线演示，不开通付费服务”。纯聊天客户端必须有对应的技能读取和执行能力。

## 自定义位置和升级

```sh
python scripts/install.py --target "/path/to/skills" --check
```

`--target` 指向上一级 skills 文件夹。用 `--list` 查看位置。升级先加 `--dry-run --force` 预览，确认目标后去掉 `--dry-run`。会检查本地修改，保留额外文件，在 skills 同级的 `.competitor-ad-teardown-backups` 留备份。需要回退时先移走新版，再把备份恢复为原目录名。卸载只移走该技能目录。个人数据请另存。

## 直接看旧数据

```sh
python scripts/teardown.py quick --input ads.csv --out stats
python scripts/teardown.py quick --input previous/snapshot.json --out old-stats
```

每次使用新目录。支持 JSON、JSONL、CSV 和保留 observations 的旧快照。只输出 summary.md 与 stats.json。多个同口径输入可在 `--input` 后顺序列出。时长按当时有观察日的非目录在投组统计。旧表只有 days_running 时单列自报时长，不填今天、不推断停投。只剩 Markdown 时用 audit 提示风险，无法还原逐条样本。

需要详细文案库、证据和历史比较时继续用 analyze。首页同时列出原表统计与已复核目标统计。快速结果不计入正式共性和排名。正式验收失败只能输出 partial.md。完整步骤见 [交付流程](references/workflow.md) 和 [报告示例](examples/example-report.md)。

## 联网与证据

- 免费查询可用公开广告详情或用户文件。[来源手册](references/sources.md) 包括 TikTok 公开链接、Meta、LinkedIn、Google 与可选 Scavio 服务。付费适配器默认预览，需要用户授权和本机密钥。无授权不消费。
- 支持按行业配置本地词表、抽检和主体核实。真实摘录、译意、判断和原创稿分开。公开广告无法证明花费、后台定向或效果。
- 读图、视频和页面取决于可访问性与宿主能力。视频抽帧需 FFmpeg 和 FFprobe，本机转写另需可信模型。未实看、未回听、页面失效都要明示。纯聊天环境应注明未执行自动验收。

[咖啡广告实跑报告](examples/coffee-live-report.md) 含真实短摘、抽帧时间、回听记录、落地页文字、三版原创稿与六项建议。历史样本不能证明今天仍在投。完成来源和相关性核对后，可用 `python scripts/inspect_assets.py --run run --out review --fetch --top-ads` 准备公开详情中的视频和封面。详见[素材步骤](references/workflow.md)。

## 开发与验证

```sh
python scripts/teardown.py doctor
python scripts/teardown.py demo --out demo-run
python tests/run_tests.py
python tests/live_smoke.py
python tests/live_media.py
```

演示与自动回归均离线。最后两条默认只预览。允许访问这条公开广告并保存素材时，运行 `python tests/live_media.py --execute --out coffee-check`。本机需有 FFmpeg 和 FFprobe，输出目录须为新目录。见 [测试结果与构建](TESTING.md)、[更新记录](CHANGELOG.md)、[贡献指南](CONTRIBUTING.md)、[数据安全](SECURITY.md) 和 [来源及权利](NOTICE.md)。项目不代表广告平台，不发布广告、付款或联系客户。

## 许可证

Copyright (C) 2026 shiyangw72-coder

[原项目](https://github.com/shiyangw72-coder/competitor-ad-teardown-skill) 的原创代码和文档采用 [AGPL-3.0](LICENSE)，仅适用第 3 版。二次开发后分发修改版时，必须保留版权声明和许可声明，醒目标明改动和修改日期，并将受许可约束的作品整体同样以 AGPL-3.0 开源，按许可要求提供相应源代码。

如果修改版支持网络远程交互，须按第 13 条向所有远程交互用户醒目提供通过网络免费获取相应源代码的途径。

本版的许可条款以 [LICENSE](LICENSE) 为准。[NOTICE.md](NOTICE.md) 首段的旧许可名称不适用于本版。第三方广告摘录、商标和媒体素材的权利仍归各自权利人。
