# Competitor Ad Teardown

**v3.10.1** · [简体中文](README.md) · [AGPL-3.0](LICENSE)

## Ask once after installation

> Find Facebook and TikTok ads for perfume in Brazil, with original excerpts, translations and source links.

Search any product, service or brand. Free search needs internet access and Python 3.9+ or an AI that can search and read public pages. No browser, login or API key is required for Python. Scavio is optional and requires separate authorization and credentials.

**[Free search results](TESTING.md) (23 December 2026)**  After reviewing Facebook and TikTok results, we kept **32** individual archived ads for training courses in Brazil and **30** for Brazilian real estate services. For UK mobile games, a target of 100 yielded only **40** public ad cards with distinct IDs. US willow baskets had **0** qualifying ads on both platforms.

Coverage varies by country, industry and date. We cannot guarantee 30 qualifying ads per search in every industry.

## One-command installation

Unzip the archive and run this command from the folder containing `SKILL.md`.

```sh
python3 scripts/install.py --agent codex --check
```

`Installation verified` confirms that diagnostics and the offline demo passed. Open a new session and try the example above. On Windows use `py -3`. For other hosts replace `codex` with `claude` or `opencode`.

To install the local folder with the skills CLI, which may need internet access, run

```sh
npx --yes skills add . -a codex -g -y --copy
```

For GitHub installation, check that the release is available to you. If you get a 404 or an access error, install locally.

```sh
npx skills add shiyangw72-coder/competitor-ad-teardown-skill
```

For a network check, run `python scripts/teardown.py lookup --term curso --country BR --out ../probe-br` with a new output directory. Repeat with your own term and country. Read diagnostic.json even on exit 2. Default market lookup uses the trusted HTTPS_PROXY or, if absent, ALL_PROXY. It supports HTTP and HTTPS CONNECT with optional Basic proxy authentication, SOCKS5 and SOCKS5H. NO_PROXY is respected. Do not share proxy settings. No browser or API key required. Country seen in an archive does not establish targeting. Samples change over time. In diagnostic.json, no_match means the available pages were read without qualifying matches. Unavailable means the check failed. List hits, detail-checked candidates and retained peers are reported separately.

Ask your host to find competitor ads for a product, buyer and market. For instance, “I sell storage baskets to Mexican retailers. Find real Spanish ad excerpts with links, explain them in English and propose three original drafts. Use free sources only.”

## Ask for a larger sample

> Find 40 course ads across Facebook and TikTok in Brazil. Use public sources, remove duplicates and link each record.

```sh
python scripts/teardown.py lookup --country BR --term curso --goal 40 --out ../course-review
```

The goal is 30–100 candidates **in total**, across the requested platforms. The host supplies local keywords and screens the product and buyer. This can take several minutes. The actual count may be lower or zero. For fast discovery omit `--goal`. The optional Scavio integration stays off by default.

The volume workflow follows scoped public next-page links and checks individual archive pages. It also filters BigSpy public creative cards locally by country, platform and keyword. Page plus creative ID identifies a card. The country label is not proof of targeting. A small European benchmark and country-labelled PiPiADS advertiser records yield separate leads only. Other-market ideas, history and pending links never count. Open `candidates.csv` and then `peers.csv` after review. With `--goal`, both stages also require the target count for exit 0. A partial result uses exit 2 and retains the valid subset.

## What the host delivers

Ask for three original test ads and a six-part plan covering conversion goals, audience, creative, spending limits, scaling and review. After `confirm-market`, use `python3 scripts/teardown.py run --lookup lookup-01 --task strategy --out plan-01`. Have the AI review the material, fill in `review.json`, then run `python3 scripts/teardown.py run --out plan-01`. Only selected records are used. A missing platform stays visible. Public archives can support a reference plan with Chinese headings, never a verified live-market ranking.

For a full review, use a fresh directory and `--task full --fetch` with verified public details and permission for the linked media. FFmpeg and FFprobe are required for video. The host reviews the actual frames, audio, landing text and attribution. Local timestamped ASR is optional. A machine transcript alone cannot pass listening checks. The scripts handle retrieval, calculations and validation. The host writes and reviews the content.

Use `budget --metrics metrics.json` or pass `--metrics` during initial report preparation. The [input example](references/plan.md) uses hypothetical business data. Convert close rates to fractions. The step is a percent of the current daily budget. Without business inputs, give formulas and conditions only. No ad account is operated.

## Browser-free public lookup

```sh
python3 scripts/teardown.py lookup --expand --term perfume --country BR --out lookup-01
```

Open NEXT.md. The host reads the source excerpts and runs `confirm-market --out lookup-01 --keep` followed by the selected numbers. No numbers means none qualify. Retrieval returns 0 for country-and-keyword candidates on each platform. Review returns 0 only when each requested platform has a retained peer. Gaps return 2. Keep each run in a fresh directory.

Ad Repository records the observer's country. Media Ads Library may list actual targeting for Facebook. Use `--platform facebook --target-only` for the latter. TikTok Top Ads checks the displayed region with optional host-discovered URLs via `--links found.urls`. An observation does not prove targeting or active status. Use `--references-only` for legacy inspiration sources or `--official-only` to exclude archives.

## Extended free research

The host prepares local keywords, aliases, buying situations, exclusions and brand hints for any industry. Built-in translations cover a small seed vocabulary. Use an optional JSON `--recipe` for a new market. After checking fit with `confirm-market`, pass `--follow-up previous-folder` to try more terms or unreviewed results. Quick mode has 16 checks per run. With `--goal N` the cap is the smaller of 180 and 2 × N + 18. Stop after at most three linked rounds. Respect access restrictions and stopped hosts.

The extra sources include Sprites and WhatScales Meta cards, plus PiPiADS and SocialPeta for TikTok inspiration. `ideas.md` stays outside the market counts. For a separate creative plan select actual I numbers with `run --lookup lookup-01 --ideas 1 --task strategy --out ideas-01`. This does not verify the country or the specific Meta placement. Use `--history` on confirmation and later lookups for an optional local index. `--cache-days 0` prefers same-day reviewed history if all requested platforms are represented. A cache hit is never fresh evidence. See the [expanded search guide](references/expansion.md).

## Guided report

Run `python3 scripts/teardown.py run --input ads.json --product "coffee" --fetch --out case` only with permission to access the linked public media. Follow case/NEXT.md. Review up to eight candidates per screen, repeat the same command, inspect the local review.html and fill review.json. Re-run the command to generate and check report.md and evidence.json. A partial report is never a pass. Only local data is used without `--fetch`. Keep the case folder private.

## Custom installation

Import the install ZIP into a skill-aware host or unpack it and select the folder containing SKILL.md. The source ZIP adds tests, build tools and the [historical examples](examples/copy-bank.html). Both install identical capabilities.

For a custom parent folder, use the following command.

```sh
python3 scripts/install.py --target "/path/to/skills" --check
```

Preview upgrades with `--dry-run --force`, then remove `--dry-run` to update. The installer retains extra files and prints the previous version's backup path. Keep private data outside the project.

## Quick statistics

```sh
python3 scripts/teardown.py quick --input ads.csv --out stats
```

Use a fresh destination. Accepts CSV, JSON, JSONL or historical snapshots with observations. Reads the original sample without requiring a profile, translations or review. Only summary.md and stats.json are created. File-reported durations remain separate. No rankings or verified claims.

## Evidence review

Use `analyze --task copy|media|market|full` and follow the [workflow](references/workflow.md). Set report_language to en, es or zh in the profile. The host supplies translations and reviews. `finalize` generates a scoped report or exits 2 with missing items. `verify` checks the saved report. A chat-only host must disclose if automatic checks did not run.

For public TikTok Top Ads details use `python3 scripts/sources.py capture --live --url URL --out ad.json`. Inspect the result before marking the source checked. Network access and source availability vary. Optional paid connectors require authorization and local credentials. Frame extraction requires FFmpeg and FFprobe. Media preparation does not certify viewing or listening.

Run `python3 tests/run_tests.py` offline. Preview the public check with `python3 tests/live_smoke.py` and add `--execute` only for approved requests. See [testing](TESTING.md), [privacy](SECURITY.md) and [third-party notices](NOTICE.md).

## Real media check

See the [historical coffee report](examples/coffee-live-report.md). Preview with `python3 tests/live_media.py`. With permission to access the public example, run `python3 tests/live_media.py --execute --out coffee-check`. FFmpeg and FFprobe are needed. The script checks actual media and the landing page. It leaves the review blank for inspection. On your own checked Top Ads sample, use `python3 scripts/inspect_assets.py --run run --out review --fetch --top-ads`.

## License

Copyright (C) 2026 shiyangw72-coder

The [original project](https://github.com/shiyangw72-coder/competitor-ad-teardown-skill) licenses its original code and documentation under [AGPL-3.0](LICENSE), version 3 only. When distributing a modified version, retain the copyright and license notices, prominently mark your changes and their dates, license the entire covered work under AGPL-3.0, and provide the corresponding source as required by the license.

If your modified version supports remote network interaction, section 13 requires you to prominently offer all users interacting with it remotely a way to obtain the corresponding source over the network at no charge.

Third-party ad excerpts, trademarks and media remain the property of their respective owners. See [NOTICE.md](NOTICE.md) for attribution and sources.
