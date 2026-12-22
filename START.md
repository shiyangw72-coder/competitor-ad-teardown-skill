# 同行广告反推 v3.7.2

## 装好后，直接说一句

> 帮我查巴西卖香水的同行在 Facebook 和 TikTok 上投过哪些广告，给我原文、翻译和出处。

换成任意产品、服务或品牌和市场即可。AI 会选当地关键词、核对详情、筛掉相邻产品，并标清哪些平台有结果。你不必提供广告编号。

**免费查询需要能联网执行 Python 的 AI，或能搜索并读取网页的 AI。** 脚本用 Python 3.9+ 标准库，无需浏览器、账号或 API 密钥。免费来源的覆盖随国家、行业和日期变化，两边都可能为零。本次美国 `wicker basket` 就没有合格样本。安装检查仅验证离线功能。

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
