# Competitor Ad Teardown

**v3.7.1** · [简体中文](README.md) · [AGPL-3.0](LICENSE)

## Ask once after installation

> Find Facebook and TikTok ads for perfume in Brazil, with original excerpts, translations and source links.

Use any product, service or brand. With networked Python 3.9+ the standard-library search needs no browser, account or API key. A host with public search and page-reading tools can also check details manually. Coverage varies. A test for car insurance in Brazil found two Facebook ads and one TikTok ad in public archives. A US search for wicker baskets found no matching ads on either platform. Installation checks are offline. Scavio stays opt-in and needs separate authorization and credentials.

## One-command installation

Unzip either archive, enter the directory containing `SKILL.md` and run one command with Python 3.9 or newer.

```sh
python3 scripts/install.py --agent codex --check
```

Look for `Installation verified`. The check runs diagnostics and a temporary offline demo from the installed copy. Start a new session with the example above. On Windows use `py -3`. Replace `codex` with `claude` or `opencode` for other hosts.

Alternatively, install the local folder for Codex with the skills CLI. The CLI itself may need network access.

```sh
npx --yes skills add . -a codex -g -y --copy
```

To install from GitHub, first check that you can access the repository and it contains the desired release. Use a local command above if you get a 404 or authentication error.

```sh
npx skills add shiyangw72-coder/competitor-ad-teardown-skill
```

For a network check, run `python scripts/teardown.py lookup --term "seguro auto" --country BR --out ../probe-br` with a new output directory. Repeat with your own term and country. Read diagnostic.json even on exit 2. Default market lookup uses the trusted HTTPS_PROXY or, if absent, ALL_PROXY. It supports HTTP and HTTPS CONNECT with optional Basic proxy authentication, SOCKS5 and SOCKS5H. NO_PROXY is respected. Do not share proxy settings. No browser or API key required. Country seen in an archive does not establish targeting. Samples change over time. In diagnostic.json, no_match means the available pages were read without qualifying matches. Unavailable means the check failed. List hits, detail-checked candidates and retained peers are reported separately.

Ask your host to find competitor ads for a product, buyer and market. For instance, “I sell storage baskets to Mexican retailers. Find real Spanish ad excerpts with links, explain them in English and propose three original drafts. Use free sources only.”

## Browser-free public lookup

```sh
python3 scripts/teardown.py lookup --term perfume --country BR --out lookup-01
```

Open NEXT.md. The host reads the source excerpts and runs `confirm-market --out lookup-01 --keep` followed by the selected numbers. No numbers means none qualify. Retrieval returns 0 for country-and-keyword candidates on each platform. Review returns 0 only when each requested platform has a retained peer. Gaps return 2. Keep each run in a fresh directory.

Ad Repository records the observer's country. Media Ads Library may list actual targeting for Facebook. Use `--platform facebook --target-only` for the latter. TikTok Top Ads checks the displayed region with optional host-discovered URLs via `--links found.urls`. An observation does not prove targeting or active status. Use `--references-only` for legacy inspiration sources or `--official-only` to exclude archives.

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

[LICENSE](LICENSE) governs this release. The previous license name in the opening paragraph of [NOTICE.md](NOTICE.md) does not apply to this release. Third-party ad excerpts, trademarks and media remain subject to their respective rights.
