# Competitor Ad Teardown

**v3.14.0** · [简体中文](README.md) · [AGPL-3.0](LICENSE) · [Setup Guide](references/setup-guide.md) · [Sample Report](examples/relay-report-example.md)

**v3.14.0: 4-channel relay + visual teardown board.**

## Ask once after installation

> Find active US wicker basket ads on Facebook, show the 4-channel relay breakdown, original excerpts, insights, and rewrite ideas.

## One-command installation

Unzip the archive and run from the folder containing `SKILL.md` (Python 3.9+; use `py -3` on Windows, `python3` on macOS/Linux; replace `codex` with `claude` or `opencode` if needed):

```sh
python scripts/install.py --agent codex --check
npx --yes skills add . -a codex -g -y --copy
```

`Installation verified` confirms install, `doctor`, and the offline demo passed. When published and accessible on GitHub, you can also install remotely (if you get a 404, use the local commands above):

```sh
npx skills add shiyangw72-coder/competitor-ad-teardown-skill
```

---

## What It Can Do

- **Default 4-channel relay (`lookup --goal 30..100`)**: runs `1 Official API → 2 Free lookup → 3 Host browser visible import → 4 Scavio (paid opt-in, OFF by default)`, deduplicating across channels and stopping immediately once `goal` is reached.
- **Zero-requery relay resume (`--from-relay <dir>`)**: validates `audit_digest` / `scope_digest` and skips re-running Channels 1–2 when adding Channel 3 browser imports or approved Channel 4 Scavio results.
- **Multi-file, multi-platform browser import (`--browser-import`, repeatable up to 8 files)**: validates visible cards from **Meta Ad Library, TikTok Top Ads, Google Ads Transparency, and LinkedIn Ad Library** (zero headless scraping). Use `prepare-browser` to generate official URLs and a pre-filled JSON template.
- **Auto teardown intelligence + offline visual board (`peers-board.html`)**: `confirm-market` generates `reference.md` with publisher concentration, niche vertical detection, multilingual (EN/PT/ES/DE/FR) hook classification, top selling-point keywords, verifiable longevity buckets (`90d+` evergreen candidates), plus a self-contained zero-external-asset HTML dashboard with clickable keyword chips, Hook/Longevity filters, and offline CSV/Markdown export (formula-injection safe).
- **Proxy-signal inference, vertical-tailored scripts & media plan (`plan-ad`)**: warns on cross-account clones & near-duplicate variants at both candidate (`NEXT.md`) and reviewed stages (explicitly disclosing non-100% dedupe limits), scores confirmed peers by observable proxy signals, outputs 3 vertical-tailored short-video storyboard skeletons (`digital_course_saas`, `physical_apparel`, `physical_home`, `b2b_industrial`, `general_ecommerce`; capped at `1` when low-sample), a single-variable A/B test matrix, platform playbooks, 3-tier unit-economics budgets + 5-stage funnel diagnostics when `--aov` and `--margin` are supplied (zero fabricated numbers otherwise), and a zero-external-asset offline **`media-plan.html`** report.
- **4-channel readiness & API probe (`doctor` / `test-api`)**: shows which channels and env vars are configured without ever printing secret values, and runs read-only connectivity checks for Channel 1 official APIs.
- **Zero-dependency Python stdlib** + **zero bundled keys/user data**.

```mermaid
flowchart LR
    A["1. Official API<br/>Meta EU/GB · TikTok EEA/GB<br/>Snapchat EU-27+TR keyless"] -->|short of goal| B["2. Free lookup<br/>expanded public search"]
    B -->|short of goal| C["3. Host browser import<br/>Meta / TikTok / Google / LinkedIn<br/>--browser-import + --from-relay"]
    C -->|short of goal| D["4. Scavio (paid, OFF)<br/>stop & quote 1 credit/call<br/>runs only with approval"]
    A -->|goal met| E["Merge, dedupe & stop<br/>per-channel report & board"]
    B -->|goal met| E
    C -->|goal met| E
    D --> E
```

---

## Real Verified Results & Sample Output

| Market / Niche | Earlier Single-Channel | v3.14 4-Channel Verified Result | Notes |
|---|---:|---:|---|
| **DE fashion 4 brands (`DE`, Snapchat)** | - | **30 / 30 goal met** (3 advertisers, 12 calls) | Ch1 keyless Snapchat official API; auto-skipped Ch2–4 |
| **DE Zalando (`DE`, `all`)** | - | **9 / 30** (all 3 platforms hit) | Live Ch1→Ch2 handoff: Snapchat 7 + FB 1 + TT 1 (`missing: []`) |
| **BR courses (`BR`)** | - | **30 / 30 goal met** (29 confirmed) | Ch2 FB 15 + TT 15 (28 advertisers, 36/78 calls); auto-skipped Ch3–4 |
| **UK women's dress (`GB`, `dress`)** | 1 → 5 | **11 candidates / 8 confirmed** (7 brands) | Ch2=1 + Ch3 Meta browser import +10 (title-fallback saved 7/7 real dresses; **5 `90d+` evergreen**); TikTok honestly marked missing |
| **US wicker baskets (`US`)** | **0** | **27 candidates / 13 confirmed** (6 brands) | Ch1=0, Ch2=0 (`filtered_out:6`), Ch3 Meta browser import +11, Ch4 Scavio (user-approved **2/2 credits**) **+16**; **7 `90d+` evergreen**, zero key leak |
| **BR property (`BR`) / UK & US games** | - | **31 confirmed / 40 & 33** | Ch2 baseline archive details & ID-bearing public cards |

Full sample output: [examples/relay-report-example.md](examples/relay-report-example.md) · Browser import template: [examples/browser-import-example.json](examples/browser-import-example.json) · Full setup tutorial: [references/setup-guide.md](references/setup-guide.md)

## Quick Commands

```sh
python scripts/teardown.py doctor
python scripts/teardown.py prepare-browser --country US --term "wicker basket" --platform facebook --platform google --out ../kit
python scripts/teardown.py lookup --country US --term "wicker basket" --platform facebook --goal 30 --out ../run-us-1
python scripts/teardown.py lookup --from-relay ../run-us-1 --country US --term "wicker basket" --platform facebook --goal 30 --browser-import ../cards.json --out ../run-us-2
python scripts/teardown.py confirm-market --out ../run-us-2 --keep 1 2 5 6 7 8 9 10
```

## Compliance & Red Lines

- Official public APIs, allowlisted open datasets (`--open-dataset`), and normal host-browser visible imports only. No headless scraping, no anti-bot bypass, no undocumented endpoint probing.
- Zero bundled keys or user business data; runtime tokens are redacted on sight (`redaction_failed`).
- Scavio is optional and OFF by default (1 credit/call; prompts before running; rejects `--scavio-max-credits` without `--scavio-approved`).
- Copywriting borrows structure only (never copy verbatim); ad recommendations are suggestions, not guarantees. AGPL-3.0.
