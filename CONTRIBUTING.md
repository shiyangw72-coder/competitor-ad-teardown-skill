# Contributing · 参与开发

1. Describe the use case, supported public sources, input shape and observed failure. Use fictional fixtures unless a minimal public excerpt is explicitly attributed and cleared for the project.
2. Keep the workflow portable across industries and AI hosts. Core Python must be standard-library only on 3.9+. Optional tools must degrade gracefully. Never require credentials for the demo.
3. Keep raw source files private. Test new adapters with offline responses including empty results, errors, pagination, duplicate observations, mixed regions and missing dates. Never log secrets, follow undocumented endpoints, or bypass provider controls.
4. Run `python tests/run_tests.py`. To add an installable runtime file, update `scripts/install.py` and `scripts/build_release.py`. Confirm scripts and reference links still work in an isolated installation.
5. Update the relevant Chinese and English entry points, change log, version and test evidence before a release. The full release ZIP includes the source, tests, examples, installation helper and license. Do not publish user material or local outputs.

## 提交前的判断

- 错误响应和有效零结果能否区分？样本不足时是否停止排名？
- 来源能否回查？原文、翻译、推断和原创稿是否分开？
- 新行业的样本是否被误当成其他行业的独立证据？
- 文件更新会不会漏掉本地扩展，失败后能否恢复？
- 在全新目录运行 `python scripts/build_release.py --out release.zip`。构建时会先跑测试，再检查归档和安装演示。不要把输出包提交到项目。
