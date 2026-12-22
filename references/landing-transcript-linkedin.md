# 落地页、视频转写与 LinkedIn 广告库

## 落地页漏斗拆解（广告之后那一跳）

用户关心"人家怎么接单"时，对代表性广告逐条打开落地页，与广告证据编号绑定记录。没打开就写未访，不从广告文案推测页面内容。

每页记录：最终 URL 与跳转链、页面语言、首屏承诺是否与广告钩子一致（不一致是常见浪费点，单独标注）、报价方式（公开价/价格带/询价/表单后报价）、承接动作（WhatsApp/表单/电话/站内购买/预约）与表单字段数、信任背书（工厂或公司信息、认证、评价、案例，区分可核实与自述）、起订量与交付承诺、页面与广告的语言和币种是否一致。

汇总只归纳至少两个独立主体共有的承接模式。不得把页面写得好等同于转化好；公开页面看不到转化率、客单价和成交。给用户的承接建议必须落到其能兑现的动作：回复时效、报价前要问清的字段、首句模板。

## 视频口播转写（可选路线）

抽帧只能看画面，口播是广告的另一半。按可用性选一档并在报告中标明档位：

1. 宿主自带转写或第三方数据服务提供 transcript 字段：直接使用，注明来源，转写文本与广告正文分栏，不得冒充正文。
2. 本机有 whisper 类工具：下载视频到任务目录本地转写，保留时间戳，抽查开头 3 秒与结尾引导句是否转对；专有名词和价格数字必须回听或标存疑。
3. 没有转写能力时直接回听。音轨无法核对则标未听，不能通过素材或完整验收。

转写用于提炼钩子句式、证明段落和结尾引导结构。引用口播原话同样只用短摘并标注时间点。

## LinkedIn 广告库（B2B 场景）

面向批发商、经销商或企业采购时可补查 [LinkedIn 广告库](https://www.linkedin.com/ad-library/home)。用以下命令生成计划，再由有浏览能力的宿主打开 `linkedin`，按 `linkedin_filters` 里的关键字、地区和广告主实际检索。计划不代表查到广告。

```sh
python scripts/sources.py plan --term "storage baskets wholesale" --country US --out plan.json
```

记录广告主、素材、正文、按钮与来源。核对 `https://www.linkedin.com/ad-library/detail/数字编号` 与广告 ID 一致后再判断原文。仅通过链接格式检查不等于看过原页。遇到登录限制如实记录。各平台单独统计，样本不足只列个案。

## 把实际查到的资料放回同一条广告

以下操作由能运行脚本的 AI 或开发者完成。`ads.json` 是本次的原始广告文件，两个输出目录都要用新名字。

```sh
python scripts/teardown.py analyze --input ads.json --out first
```

1. 将 `first/evidence-template.json` 另存为 `reviewed.json`。保留目标条目的编号、平台、地区、广告 ID 和观察日。保留你要补充的条目即可。
2. 宿主实际打开了落地页才把 `landing_review.visited` 设为 `true` 并填写 `final_url`。按所见填写 `promise`、`quote_method`、`action`、`field_count` 等。未读到的值留空，字段数 0 表示核对后确实没有。字幕单列 `subtitles`。
3. 如有合法取得的转写，用下列命令把 `E156f4b8121` 换成模板内对应的真实编号。`whisper.json` 可用时间戳数组或包含 `segments` 的对象，例如 `{"segments":[{"start":0.5,"end":2,"text":"示例台词"}]}`。秒数须非负且结束晚于开始。
4. 同一编号的同一字段只填一次。用相同输入和观察日重新分析。没有口播文件时从最后一条命令中删掉 `speech.json`。查看 `second/evidence.md` 和 `second/copy-bank.html`，另在 `second/evidence.json` 核对原始位置和来源。

```sh
python scripts/transcribe.py --template first/evidence-template.json --ref E156f4b8121 --segments whisper.json --out speech.json
python scripts/teardown.py analyze --input ads.json --notes reviewed.json speech.json --out second
```

若没有现成转写且已安装 FFmpeg、FFprobe、Whisper，可改用本机识别。把模型参数换成已在本机、来源可信的文件，语种按实际设置。以下两条替代上面的转写命令，完成后再运行第二次分析。音轨最多导出前 180 秒，超出部分须标明未覆盖。导入成功并不代表人工听过。

```sh
python scripts/extract_frames.py --video ad.mp4 --out-dir frames --audio
python scripts/transcribe.py --template first/evidence-template.json --ref E156f4b8121 --audio frames/speech.wav --model "/trusted/local/model.pt" --language es --out speech.json
```

## 同一广告有多份转写时

补充转写的 `transcript` 和 `transcript_source` 写在同一条笔记里。只填新来源却没有新文字会被拒绝，只有新文字则显示来源未注明。补充转写优先展示，原始转写留在快照的 `observations` 中，补充资料另存于 `reviewed_evidence`。内容不同时显示差异提示，不能把机器生成或仅导入的内容说成已经回听。落地页与字幕也按证据编号和观察日归属。

## run 可选本机转写

传入 `--model` 和可信本地模型路径。`.pt` 需 Whisper 命令，`.bin` 需 pywhispercpp 和 GGML 模型。可加 `--language en`。不自动下载模型。草稿只保存在私有目录，核对品牌、金额、首尾与音乐误识别，另填实际回听区间。

## 公开存档

仅源码包含 `tests/live_linkedin.py`，复跑步骤见源码包 TESTING.md。第三方存档不能标成官方已核、推断在投或参与市场结论。
