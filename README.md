# 同行广告反推 · Competitor Ad Teardown

**v3.14.0**　[English](README.en.md) · [AGPL-3.0](LICENSE) · [四渠道配置教程](references/setup-guide.md) · [效果样张](examples/relay-report-example.md)

**v3.14.0 正式版：四渠道接力增强。**

## 装好后，直接说一句

> 帮我查美国卖柳编篮的同行在 Facebook 上投过哪些广告，给我四渠道明细、原文短摘、译意、竞品速览和原创改写建议。

## 一键安装

把源码包或安装包解压，进入能看到 `SKILL.md` 的文件夹，运行下面任意一条（需 Python 3.9+；Windows 可把 `python` 换成 `py -3`，macOS / Linux 可用 `python3`；`codex` 可换成 `claude` 或 `opencode`）：

```sh
python scripts/install.py --agent codex --check
npx --yes skills add . -a codex -g -y --copy
```

看到 `Installation verified` 即安装、自检和离线演示全部通过。若已发布到 GitHub 且仓库对你可见，也可远程一键安装（若返回 404 请用上面的本地命令）：

```sh
npx skills add shiyangw72-coder/competitor-ad-teardown-skill
```

---

## 核心能力（你能用它做什么）

| 能力 | 解决什么痛点 | 怎么用 |
|---|---|---|
| **1. 默认四渠道智能接力** | 单渠道查不到就 0 条（尤其小众出海品） | `lookup --goal 30..100` 自动按 1→2→3→4 接力、跨渠道去重、凑满即停 |
| **2. 秒级零重查续跑** | 接力到第 3/4 步还要把前两步重跑一遍 | `--from-relay <上轮目录>` 校验完整性后直接复用前两步结果，< 0.1 秒合并 |
| **3. 四平台官方页可见导入** | 美国等地区不开放官方商业广告 API | `--browser-import` 支持 **Meta / TikTok / Google / LinkedIn** 多文件（≤8 个）导入；`prepare-browser` 一键生成直达链接与 JSON 模板 |
| **4. 自动竞品速览 + 离线交互看板** | 拿到几十条 CSV 还要手动翻半天 | `confirm-market` 自动输出 `reference.md` 速览（含多语言 Hook、自动识别赛道与高频卖点词）+ 双击即开的 **`peers-board.html`**（90天+常青分桶、可点击高频卖点词筛选条、Hook/时长筛选及离线 CSV/Markdown 导出） |
| **5. 体检仪表盘 & 连通自检** | 不知道自己配通了哪几条渠道 | `doctor` 一眼看清 4 条渠道就绪状态（绝不回显密钥）；`test-api` 只读探测渠道 1 官方 API 连通与报错中文提示 |
| **6. 效果反推 + 赛道分镜 + 投流方案** | 光看文案不知道拍啥、花多少钱测试 | `confirm-market` 自动附带 `media-plan.md`；`plan-ad --aov --margin` 输出 `media-plan.md` 与零外链交互报告 **`media-plan.html`**（跨号同文聚簇提醒、5 赛道定制分镜骨架、单变量 A/B 测试矩阵、分平台打法、三档测试预算与 5 段漏斗排查手册） |

---

## 四渠道接力怎么跑

```mermaid
flowchart LR
    A["1. 官方公开 API<br/>Meta EU/GB · TikTok EEA/GB<br/>Snapchat EU-27+TR 免密钥"] -->|未凑满| B["2. 免费公开 lookup<br/>多词扩展与去重"]
    B -->|未凑满| C["3. 宿主浏览器可见导入<br/>Meta / TikTok / Google / LinkedIn<br/>--browser-import 多文件 + --from-relay"]
    C -->|未凑满| D["4. Scavio 付费兜底（默认关）<br/>停下报清预计积分 1 积分/次<br/>用户同意才执行"]
    A -->|凑满 goal| E["合并去重 · 提前停止<br/>逐渠道报告数量与 0 条原因"]
    B -->|凑满 goal| E
    C -->|凑满 goal| E
    D --> E
```

---

## 效果展示（真实跑出来的数字 & 交付物）

### 真实实测对比（按市场与品类独立记录）

| 市场与品类 | 旧版单渠道 | v3.14 四渠道逐项强化实测 | 数据依据说明 |
|---|---:|---:|---|
| **德国时尚 4 品牌 (`DE`, Snapchat)** | - | **30 / 30 达标**（3 发布者，12 次请求） | 渠道 1 Snapchat 免密钥官方 REST API，自动跳过 Ch2–4 |
| **德国 Zalando (`DE`, `all`)** | - | **9 / 30**（**3 平台全命中**） | 真实 Ch1→Ch2 交接：Snapchat 7 + FB `ad_repository` 1 + TT `bigspy` 1（`missing: []`） |
| **巴西课程培训 (`BR`)** | - | **30 / 30 达标**（复核保留 29 条） | 渠道 2 FB 15 + TT 15（28 发布者，36/78 请求），自动跳过 Ch3–4 |
| **英国女装 (`GB`, `dress`)** | 1 条 → 5 条 | **11 条候选 / 8 条商业保留**（7 品牌） | Ch2=1 + Ch3 Meta 可见导入 +10（含标题回退救回 7/7 真实女装，**5 条 `90d+` 长跑常青**）；TikTok 诚实标缺 |
| **美国柳编篮 (`US`)** | **0 条** | **27 条候选 / 13 条商业保留**（6 品牌） | Ch1=0、Ch2=0（精准归因 `filtered_out:6`）、Ch3 浏览器导入 +11、Ch4 Scavio（用户授权 **2/2 积分**）**+16**；**7 条 `90d+` 长跑常青**，零密钥泄露 |
| **巴西房产服务 (`BR`)** | - | **31 条复核保留**（FB 28 / TT 3） | 渠道 2 历史基线存档详情 |
| **英国 / 美国手游** | - | **40 条 / 33 条** | 渠道 2 带独立编号公开卡片（不跨市场加总） |

### 最终你会拿到什么

- `NEXT.md`：候选列表 + **四渠道接力明细表**（每步新增几条、哪步为 0 为什么、待确认积分提示）
- `peers.csv` / `peers.json`：人工 `confirm-market` 复核后的干净同行明细
- `reference.md`：逐条来源与短摘 + **竞品情报速览**（独立发布者集中度、90天+ 长跑常青候选、开篇 Hook 结构、CTA 分布）
- `peers-board.html`：**离线交互可视化看板**（零外部加载、双击打开、按平台/渠道/关键词实时筛选）
- `strategy.md`（可选 `run --task strategy`）：原创改写框架与投放测试建议

👉 查看完整脱敏效果样张：[examples/relay-report-example.md](examples/relay-report-example.md)

---

## 四个渠道怎么配、怎么用（速查）

完整保姆级图文步骤（含 Meta 开发者后台申请、Windows/macOS/Linux 环境变量、JSON 模板、FAQ）见 **[references/setup-guide.md](references/setup-guide.md)**。

1. **渠道 1 · 官方公开 API**（可选免费配置）：
   - EU/GB 卖家配 `META_AD_LIBRARY_TOKEN`（免费，需开发者身份核验 1–2 天）；
   - EEA/GB 研究者配 `TIKTOK_COMMERCIAL_TOKEN`；
   - EU-27 + TR 的 Snapchat **免密钥直接用**。
2. **渠道 2 · 免费公开 `lookup`**：零配置默认执行，配合 `--recipe` 写清当地核心词、同义词和排除词。
3. **渠道 3 · 宿主浏览器可见导入**：运行 `python scripts/teardown.py prepare-browser --country US --term "wicker basket" --out ../kit` 生成直达链接与模板，或由带浏览器的 AI 正常查看官网后导出 JSON（示例：[examples/browser-import-example.json](examples/browser-import-example.json)），再用 `--from-relay` 秒级合并。
4. **渠道 4 · Scavio 付费兜底（默认锁死关闭）**：前三渠道不足时自动停下报清预计积分（`1 积分/次`）；用户同意后才设置 `SCAVIO_API_KEY` 并显式加 `--scavio-approved --scavio-max-credits N`。

```sh
# 体检：看清 4 条渠道就绪状态（不泄密）
python scripts/teardown.py doctor

# 四渠道接力查美国柳编篮（绝不自动调用 Scavio）
python scripts/teardown.py lookup --country US --term "wicker basket" --platform facebook --goal 30 --out ../run-us-1

# 用 --from-relay 秒级导入浏览器可见卡片（不重复跑渠道 1/2）
python scripts/teardown.py lookup --from-relay ../run-us-1 --country US --term "wicker basket" --platform facebook --goal 30 --browser-import ../cards.json --out ../run-us-2

# 复核并生成 peers.csv + reference.md + peers-board.html 可视化看板
python scripts/teardown.py confirm-market --out ../run-us-2 --keep 1 2 5 6 7 8 9 10
```

---

## 合规与安全红线

- **零脚本批量爬虫、零绕反爬、零探测非公开接口**；渠道 3 仅校验正常浏览官方公开页面导出的可见卡片 JSON。
- **零密钥、零用户业务数据**；所有 Token/Key 仅从运行时环境变量读取并强制脱敏（命中即熔断报 `redaction_failed`）。
- **Scavio 默认关闭**（1 积分/次，用前必报，无 `--scavio-approved` 传积分上限直接报错拒绝）。
- **文案只借结构不抄原文；投放建议是建议不是效果保证。**
- 开源协议：**AGPL-3.0**（[LICENSE](LICENSE)）。更多详情见 [SECURITY.md](SECURITY.md) · [TESTING.md](TESTING.md) · [CHANGELOG.md](CHANGELOG.md)。
