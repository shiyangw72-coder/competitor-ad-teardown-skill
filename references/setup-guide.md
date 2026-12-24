# 四渠道接力配置与使用教程（新手保姆版）

> **一句话原则**：普通用户 **零配置就能直接跑**；想要英国/欧盟一次拉几十上百条，就配免费的 Meta 官方 Token；美国等没有官方商业 API 的市场，走 **第 3 渠道浏览器可见导入**；前 3 步凑不够时，程序才停下来问你要不要开第 4 步 Scavio。

## 0. 先跑一次体检，看清自己现在通了哪几条渠道

```sh
python scripts/teardown.py doctor
```

体检输出末尾会显示 **4-Channel Relay Readiness**（不会打印任何密钥明文）：
- `Channel 1 (Official API)`：Meta / TikTok 环境变量是否就绪 + Snapchat（EU-27 + TR 免密钥已就绪）
- `Channel 2 (Free Lookup)`：默认就绪
- `Channel 3 (Host Browser Import)`：默认就绪
- `Channel 4 (Scavio Paid Opt-In)`：默认关闭（1 积分/次）

---

## 渠道 1：官方公开 API（有 Token 时最稳、最快）

| 平台 | 费用 | 要不要后台申请 | 能查哪些国家商业广告 | 环境变量名 |
|---|---|---|---|---|
| **Meta（FB/IG）** | 免费 | 要（个人开发者 + 身份核验） | **EU-27 + 英国 (`GB`)** 近 1 年全量商业广告（**不含美国/巴西**） | `META_AD_LIBRARY_TOKEN` |
| **TikTok** | 免费 | 要（人工审批，偏研究/合规） | **EEA + 英国 (`GB`)**（以接口实际返回为准，**不含美国**） | `TIKTOK_COMMERCIAL_TOKEN`（或 `TIKTOK_CLIENT_KEY` + `TIKTOK_CLIENT_SECRET`） |
| **Snapchat** | 免费 | **不用申请、免密钥** | **EU-27 + 土耳其 (`TR`)**（英美自动拦截） | 无需配置 |

### Meta 官方免费 Token 申请步骤（英国/欧盟卖家强烈推荐）

1. 打开 `https://developers.facebook.com/` 注册 Meta 开发者账号。
2. 在「身份和地点确认（Identity Confirmation）」里完成个人证件核验（通常 1–2 个工作日，与投政治广告的身份核验同一入口）。
3. 创建一个 App → 生成用户 Access Token（或长期 Token）。
4. **把 Token 放进本机环境变量（千万别写进代码、JSON 或发到网上）**：
   - **Windows PowerShell**（当前窗口生效）：
     ```powershell
     $env:META_AD_LIBRARY_TOKEN = "你的Token"
     ```
   - **macOS / Linux**：
     ```sh
     export META_AD_LIBRARY_TOKEN="你的Token"
     ```
5. 一键只读连通自检（不发任何付费请求、不碰第三方网站）：
   ```sh
   python scripts/teardown.py test-api --country GB --platform meta
   ```
   全平台一次性自检：`python scripts/teardown.py test-api --country DE --platform all`。
6. 验证正式查量：
   ```sh
   python scripts/teardown.py lookup --official-only --country GB --platform facebook --term dress --goal 40 --out ../run-gb
   ```

> 可选：如需指定 Graph API 版本，可设置 `META_AD_LIBRARY_VERSION`（默认 `v22.0`）。

### Snapchat 官方免密钥 API（欧盟区开箱即用）

```sh
python scripts/teardown.py lookup --official-only --country DE --platform snapchat --term Zalando --goal 30 --out ../run-snap-de
```

---

## 渠道 2：免费公开 `lookup`（零配置兜底）

无需任何密钥。默认在渠道 1 没凑满时自动接力：

```sh
python scripts/teardown.py lookup --country BR --term perfume --goal 40 --out ../run-br
```

做小众细分品类时，建议加 `--recipe my-recipe.json` 指定当地核心词、同义词、排除词和已知品牌（每项最多 10 个短语）：

```json
{
  "local": ["wicker basket", "willow basket"],
  "aliases": ["woven basket", "laundry hamper"],
  "brands": ["Amish Baskets", "The Basket Lady"],
  "exclude": ["basketball", "shopping cart", "romance", "puzzle"]
}
```

---

## 渠道 3：宿主浏览器可见导入（美国商业品类主力，零脚本批量爬）

支持 **Meta 广告资料库、TikTok Top Ads、Google Ads Transparency Center、LinkedIn Ad Library** 四个官方公开网页，**支持多文件合并导入**（`--browser-import` 可重复传最多 8 个文件，合计上限 100 条）。

### 路径 A：如果你用的是带浏览器的 AI 助手（推荐，近似一键）

1. 先跑一遍接力：前 2 步没凑满时，报告 `NEXT.md` 和 `status.json` 的 `host_browser_routes` 会直接列出要打开的官方网址。
2. AI 用浏览器正常打开该官方网址，读取屏幕上可见的广告卡片并导出为 JSON（结构参考 `examples/browser-import-example.json`）。
3. **秒级续跑（不重复请求渠道 1 和渠道 2）**：
   ```sh
   python scripts/teardown.py lookup --from-relay ../run-us-1 --country US --term "wicker basket" --platform facebook --goal 30 --browser-import ../cards.json --out ../run-us-2
   ```

### 路径 B：手工用自己的浏览器看

1. 生成直达链接和预填好日期/国家的 JSON 模板：
   ```sh
   python scripts/teardown.py prepare-browser --country US --term "wicker basket" --platform facebook --platform google --out ../browser-kit
   ```
2. 打开 `../browser-kit/routes.md` 里的官方链接，把看到的广告卡片填进 `browser-import.template.json`（改名为 `cards.json`）。
3. 运行带 `--browser-import cards.json` 的 `lookup` 命令即可自动校验、去重、合并。

> **合规红线**：仅允许正常浏览官方公开页面后导入可见内容；严禁脚本批量抓取、绕过登录/验证码或探测非公开接口。

---

## 渠道 4：Scavio 付费兜底（默认锁死关闭，先报积分、同意才查）

当渠道 1–3 合并去重后**仍未凑满 `goal`** 时，程序会**自动停下**，不会发任何付费请求、也不会扣费，并在 `NEXT.md` 里写清：
- 当前去重条数 / 目标条数 / 还差几条
- 预计消耗积分（**`1 积分/次`**，约 20 条/页）
- 环境变量 `SCAVIO_API_KEY` 是否已检测到

**只有你明确同意后**，再配置密钥并带上审批参数续跑（加 `--from-relay` 直接复用前 3 步结果，省时间又省重复请求）：

```powershell
# Windows PowerShell
$env:SCAVIO_API_KEY = "你的Scavio密钥"
python scripts/teardown.py lookup --from-relay ../run-us-2 --country US --term "wicker basket" --platform facebook --goal 30 --scavio-approved --scavio-max-credits 1 --out ../run-us-3
```

> 安全保护：如果只传 `--scavio-max-credits` 而没传 `--scavio-approved`，程序会直接报错拒绝运行。

---

## 可选附加：许可开放数据集（`--open-dataset`）

如有本地合法开放数据集（JSON 或 JSONL），仅允许以下白名单许可证：`CC-BY-4.0`、`CC-BY-SA-4.0`、`CC0-1.0`、`MIT`、`Apache-2.0`、`ODC-BY-1.0`。

```sh
python scripts/teardown.py lookup --country US --term "willow basket" --open-dataset ../open.jsonl --out ../run-open
```

数据会隔离写入 `leads.json`，标为 `historical_open_data`，**不会**冒充近期在投或混入官方计数。

---

## 审阅与交付（生成可视化看板）

每次查完打开 `NEXT.md` 或 `candidates.csv`，确认哪些是真同行后执行：

```sh
python scripts/teardown.py confirm-market --out ../run-us-2 --keep 1 2 5 6 7 8 9 10
```

会立刻在同一目录生成 4 份交付物：
- `peers.json` / `peers.csv`：审核保留的结构化明细
- `reference.md`：含**四渠道接力表 + 竞品智能速览**（品牌集中度、长跑常青分桶、Hook 结构分布、CTA 分布）
- `peers-board.html`：**双击即可离线打开的交互可视化看板**（零外部资源加载，可按平台/渠道/关键词筛选）

---

## 常见问题（FAQ）

| 问题 | 原因与处理 |
|---|---|
| 为什么我跑美国品类时，渠道 1 官方 API 显示 0？ | Meta / TikTok / Snapchat 官方商业库 API 均不开放美国商业广告（美国只开放政治/社会议题广告），这是平台政策硬边界。直接走渠道 3 浏览器可见导入即可。 |
| 为什么命令退出码是 `2`？是不是报错了？ | 不是崩溃。退出码 `2` 表示存在 `GAP_PLATFORM` / `BELOW_GOAL` / `NEED_REVIEW` / `AWAITING_SCAVIO_APPROVAL` 等正常业务提示，先看 `diagnostic.json` 的 `reason_codes` 和 `NEXT.md`。 |
| 能不能一次导入好几页/好几个词的浏览器卡片？ | 可以！重复传 `--browser-import file1.json --browser-import file2.json`（最多 8 个文件，合计 100 条），程序会自动去重。 |
| 为什么报 `redaction_failed`？ | 响应或输出意外包含了你环境变量里的 Token/Key，程序主动熔断防泄密。请检查密钥配置，切勿把密钥粘贴进关键词或卡片文件。 |
| 文案和投放建议能直接照抄投放吗？ | 不能。**文案只借结构不抄原文，投放建议只是建议不是效果保证。** |
