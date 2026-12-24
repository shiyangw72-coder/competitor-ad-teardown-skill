# 效果展示样张 · 四渠道接力与竞品拆解报告（脱敏示例）

> 本文件展示安装运行后 `confirm-market` 与 `run --task strategy` 的典型交付结构（以下为虚构占位样例，不含任何用户业务数据）。真实运行结果见 [TESTING.md](../TESTING.md)。

## 1. 四渠道接力明细（`NEXT.md` / `reference.md`）

目标 30 条 · 最终去重合计 **11** 条 · 尚未达标（已在渠道 4 停下询问用户，未自动扣费）。

| 顺序 | 渠道 | 状态 | 新增（去重） | 累计 | 原因 / 说明 |
|---:|---|---|---:|---:|---|
| 1 | 官方公开 API | `skipped` | 0 | 0 | Meta 官方 API 不开放该国商业广告（仅 EU/GB） |
| 2 | 免费公开 lookup | `no_match` | 0 | 0 | 已访问 18 次，未匹配到合格去重样本 |
| 3 | 宿主浏览器可见导入 | `ok` | **11** | **11** | 已取得去重广告（20 张可见卡片去重/过滤 9 条） |
| 4 | Scavio（可选付费增强，默认关） | `awaiting_user_approval` | 0 | 11 | 差 19 条，预计消耗 **1 积分**（`1 积分/次`）；等待用户明确同意 |

## 2. 竞品情报速览（`reference.md` & 离线交互看板 `peers-board.html`）

- **确认样本**：8 条 · **独立发布者名称**：3 个 · **头部占比**：Example Craft A（6 条 / 75.0%）
- **渠道来源分布**：`host_browser_meta` 8
- **可核验上线时长分桶**（仅基于含有效 `start_date` 记录）：`30-89d`: 3 / `90d+`: 5
  - 90 天+ 长跑常青候选：5 条（不代表已证实盈利，需结合落地页与素材判断）
- **开篇结构（Hook）分布**：材质工艺 4、疑问钩子 2、场景痛点 1、节日礼赠 1
- **CTA 按钮分布**：`Shop Now` 7、`Learn More` 1

## 3. 原创文案改写框架与投放测试建议（`strategy.md` 节选）

> **文案只借结构不抄原文；以下预算/受众/素材均为参考建议，不构成效果保证。**

| 方向 | 借鉴结构（非原文） | 原创英文稿骨架（占位） | 建议测试变量 |
|---|---|---|---|
| 场景痛点型 | 杂乱痛点 → 材质反差 → 空间升级 → CTA | `Tired of clutter piling up by the door? A handwoven storage basket keeps daily essentials out of sight.` | 首帧前后对比 vs 纯产品静物 |
| 材质工艺型 | 工艺来源 → 耐用承诺 → 居家场景 → CTA | `Woven for everyday use with sturdy handles and natural texture—built to organize any room.` | 手工编织特写 vs 承重演示 |
| 疑问礼赠型 | 季节需求疑问 → 多用途说明 → CTA | `Looking for a thoughtful housewarming gift? Pair a timeless woven basket with cozy home staples.` | 单篮展示 vs 礼赠开箱 |

- **预算与止损建议**：无成熟经营数据时仅提供成本公式与止损条件，不编造阈值金额或承诺 ROI；拿到实际转化数据后传 `--metrics` 复算。
