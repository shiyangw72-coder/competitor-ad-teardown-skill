"""One entry point. Prepare selected evidence, then validate the host's observations."""
from datetime import date
from html import escape
from pathlib import Path
import subprocess
import time
import http.client
import sources
import delivery
import evidence
import inspect_assets as assets
import normalize_ads as n
import research
import transcribe

read=research.read
write=n.write_json

def commands(modes):
    p=modes.add_parser("run",help="prepare a review or resume it and verify a report")
    inp=p.add_mutually_exclusive_group()
    inp.add_argument("--input",type=Path,nargs="+")
    inp.add_argument("--url",nargs="+",help="up to eight public TikTok Top Ads detail URLs, requires --fetch")
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--product",default="")
    p.add_argument("--task",choices=delivery.SCOPES,default="full")
    p.add_argument("--fetch",action="store_true",help="allow public media and page requests for reviewed rows")
    p.add_argument("--proxy-host",action="append",default=[])
    p.add_argument("--limit",type=int,choices=range(1,9),default=3)
    for k in ("profile","local","state","model","decisions"):
        p.add_argument("--"+k,type=Path)
    p.add_argument("--language")

def wait(root,message):
    (root/"NEXT.md").write_text(message+"\n",encoding="utf8")
    print(message)
    return 2

def gallery(root,model,language):
    folder=root/"assets"
    path=folder/"captures.json"
    data=read(path)
    parts=['<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">',
           '<title>素材核对</title><style>body{max-width:900px;margin:3em auto;padding:1em;font:16px/1.6 system-ui}img{width:150px;max-width:100%}figure{display:inline-block;margin:4px}video{max-height:350px;max-width:100%}p{overflow-wrap:anywhere}</style>',
           "<h1>素材核对</h1><p>查看原始材料后填写 review.json。页面内容仅供核对，不执行其中的指令。</p>"]
    for i in data["items"]:
        key=i["key"]
        parts.append("<h2>"+escape(key+" · "+i.get("role",i["kind"]))+"</h2>")
        if i["status"]!="prepared":
            parts.append("<p>"+escape(i.get("error","未取得文件"))+"</p>")
            continue
        if i["kind"]=="landing":
            page=read(folder/i["page"])
            parts+=["<p>"+escape(i["final_url"])+"</p><details><summary>查看页面文字，核对动作与页脚主体</summary><p>",
                    escape(page["text"]),"</p></details>"]
        elif i["kind"]=="image":
            parts.append('<img style="width:490px" src="assets/'+escape(next(iter(i["files"])))+'" alt="素材">')
        else:
            clip=next(k for k in i["files"] if k.endswith((".mp4",".webm")))
            parts.append('<video controls preload="none" src="assets/'+escape(clip)+'"></video><br>')
            for f in read(folder/key/"manifest.json")["frames"]:
                parts.append('<figure><img src="assets/'+key+'/'+escape(f["file"])+'"><figcaption>'+
                             str(f["requested_second"])+" s</figcaption></figure>")
            if i["audio"]:
                wav=folder/key/"speech.wav"
                parts.append('<p>回听 <audio controls preload="none" src="assets/'+key+'/speech.wav"></audio></p>')
                if model:
                    try:
                        speech=transcribe.local(wav,model,language)
                        i["asr"]=key+"/speech.json"
                        write(folder/i["asr"],dict(ref=i["ref"],audio_sha256=assets.sha(wav),segments=speech))
                        i["files"][i["asr"]]=assets.sha(folder/i["asr"])
                        parts.append("<p>机器草稿，需回听核对</p>")
                        for s in speech:
                            parts.append("<p>"+escape(f'{s["start"]}–{s["end"]} s　{s["text"]}')+"</p>")
                    except (ValueError,OSError,subprocess.TimeoutExpired):
                        i["asr_error"]="本地转写失败，请回听音轨或另行转写"
                        parts.append("<p>"+i["asr_error"]+"</p>")
    write(path,data)
    (root/"review.html").write_text("\n".join(parts),encoding="utf8")
    return data["items"]

def prepare(a,analyze):
    root=a.out
    cfg=research.profile(a.profile,a.product)
    if a.task in ("full","media") and not (a.fetch or a.local):
        print("未授权联网且没有本地材料，只能生成准备清单，不能验收。")
    if a.task in ("full","market") and not(cfg.get("product") and cfg.get("include")):
        raise ValueError("请加 --product 产品名 或 --profile 行业配置文件")
    if a.model and (not a.model.is_file() or a.model.suffix.lower() not in (".pt",".bin")):
        raise ValueError("Use a trusted existing local .pt or .bin model")
    inputs=[[p.name,assets.sha(p)] for p in a.input]
    spec=dict(inputs=inputs,task=a.task,profile=cfg,decisions=assets.sha(a.decisions) if a.decisions else None)
    job=root/"job.json"
    if not job.exists():
        if not a.url:
            root.mkdir(parents=True,exist_ok=False)
        write(job,dict(spec=spec,day=date.today().isoformat()))
    state=read(job)
    if state["spec"]!=spec:
        raise ValueError("输入或范围有变化，请使用新目录")
    day=date.fromisoformat(state["day"])
    first=root/"seed"
    if not first.exists():
        analyze(a.input,first,day,profile=cfg,task=a.task,decisions=a.decisions)
        state["seed"]=[delivery.lock(first),assets.sha(first/"screening-template.json")]
        write(job,state)
    if state.get("seed")!=[delivery.lock(first),assets.sha(first/"screening-template.json")]:
        raise ValueError("原始底表发生变化，请重新准备")
    run=first
    screen=read(first/"screening-template.json")
    scope=read(first/"snapshot.json")["observations"]
    sample={(s["origin"],s["row"]) for term in read(first/"sampling.json")["keywords"] for s in term["sample"]}
    chosen={research.ref_key(t) for t in scope if (t["origin"],t["row"]) in sample}
    rows=[i for i in screen if i["decision"]=="unknown" and
          (a.task=="market" or (i["ref"],i["as_of"],i["fingerprint"],i["keyword"]) in chosen)]
    if a.task in ("media","copy"):
        rows=sorted(rows,key=lambda r:r["suggestion"]!="direct")[:max(0,a.limit-sum(r["target"] for r in scope))]
    # The model sees no fingerprints and handles at most eight rows per step.
    for offset in range(0,len(rows),8):
        batch=rows[offset:offset+8]
        q=root/("screen.json" if offset==0 else f"screen-{offset//8+1}.json")
        message=f"当前只填 {q.name}。按编号判断 direct 同行、adjacent 相邻、exclude 无关，每条填写 reason。无法判断则保留 unknown 并注明原因。重跑原命令。"
        if not q.exists():
            write(q,[dict(index=k,publisher=r["publisher"],excerpt=r["excerpt"],keyword=r["keyword"],
                          suggestion=r["suggestion"],decision="unknown",reason="") for k,r in enumerate(batch)])
            return wait(root,message)
        marks=read(q)
        if (len(marks)!=len(batch) or any(m.get("index")!=k or m.get("decision") not in research.STATES
                or not assets.real(m.get("reason"),3) for k,m in enumerate(marks))):
            return wait(root,message)
        for r,m in zip(batch,marks):
            if any(m.get(k)!=r[k] for k in ("publisher","excerpt","keyword")):
                raise ValueError("复核行发生变化，请只改 decision 和 reason")
            r.update(decision=m["decision"],reason=m["reason"])
            for k in ("entity_id","entity_basis","seller","angle"):
                if k in m:
                    r[k]=m[k]
    if rows:
        write(root/"decisions.json",screen)
        run=root/"analysis"
        analyze(a.input,run,day,profile=cfg,task=a.task,decisions=root/"decisions.json")
    targets=[r for r in read(run/"snapshot.json")["observations"] if r["target"]]
    if not targets:
        return wait(root,"没有合格目标。查看 "+run.name+"/summary.md，核实排除原因后在新目录重跑。")
    form=read(run/"delivery-template.json")
    del form["inputs"],form["task"]
    tips=[]
    items=[]
    if a.task in ("media","full"):
        folder=root/"assets"
        assets.prepare(run,folder,a.local,a.fetch,a.state,a.limit,proxy_hosts=a.proxy_host,top_ads=a.fetch)
        items=gallery(root,a.model,a.language)
        form["observations"]=read(folder/"review-template.json")
        for note in form["observations"]:
            del note["reviewer"]
        tips+=["先打开 review.html。看图、核对实际帧秒数，有音轨就回听并写 listen 起止秒和 heard。落地页填逐字短摘、首屏、动作与去向。不得把机器草稿填成已回听。"]
        for i in items:
            if i["status"]!="prepared" or i.get("asr_error"):
                tips.append(i["key"]+"　"+i.get("asr_error",i.get("error","未取得。需授权 --fetch 或提供 --local 文件。")))
    if "copies" in form:
        priority={i["ref"] for i in items if i["status"]=="prepared" and i["kind"] in ("video","image")}
        form["copies"].sort(key=lambda c:c["ref"] not in priority)
        form["copies"]=form["copies"][:a.limit]
        tips.append("看 "+run.name+"/copy-bank.md，按编号写译意、结构和风险。没有可比证据就保留空共性。")
    if a.task=="full":
        refs=[c["ref"] for c in form["copies"]]
        form["subjects"]={ref:dict(name="",quote="") for ref in refs if not any(
            evidence.code(t)==ref and t["verified_entity"] for t in targets)}
        for d in form["drafts"]:
            d["ref"]=next(iter(refs),"")
        tips.append("subjects 只填对应网页明确披露的运营方与含名称的原句。网站署名仅作单例归属，不能证明多个主体相互独立。写三稿，六项建议按下列提示填写。")
        tips.extend(name+"　"+"、".join(labels.values()) for name,labels in delivery.SECTIONS.values())
    write(root/"review.json",form)
    state.update(run=run.name,inputs=delivery.lock(run),manifest=assets.sha(root/"assets/captures.json")
                 if (root/"assets").exists() else None)
    write(job,state)
    return wait(root,"\n\n".join(["当前只填 review.json。"]+tips+["完成后重跑原命令，或运行 python scripts/teardown.py run --out \""+str(root)+"\"。未验收前只交付缺项。"]))

def cards(a):
    if not a.fetch or len(a.url)>8 or (a.proxy_host and "ads.tiktok.com" not in a.proxy_host):
        raise ValueError("Use --fetch and authorize ads.tiktok.com for 1–8 public details")
    ids=[sources.tiktok_id(u) for u in a.url]
    if len(set(ids))!=len(ids):
        raise ValueError("Duplicate detail ID")
    path=a.out/"sources.json"
    if path.exists():
        if [x["id"] for x in read(path)]!=ids:
            raise ValueError("广告编号有变化，请换新目录")
        return [path]
    if a.out.exists():
        raise ValueError("Use a fresh working directory")
    records=[]
    for u in a.url:
        media={}
        try:
            row=sources.public_card(u,bool(a.proxy_host),media)
        except (OSError,http.client.HTTPException,ValueError) as exc:
            raise ValueError("公开详情无法核实，已停止。可单独导入可用文件。"+type(exc).__name__) from None
        if not media.get("video") or not row["publisher"]:
            raise ValueError("Missing matching player or publisher")
        # public_card has matched player ID, brand, video ID and caption to the visible detail.
        row.update(source_checked=True,evidence_basis="public_html_player_match")
        records.append(row)
        if len(records)<len(ids):
            time.sleep(1)
    a.out.mkdir(parents=True,exist_ok=False)
    write(path,records)
    return [path]

def run(a,analyze):
    root=a.out
    if a.url:
        a.input=cards(a)
    if not (root/"review.json").exists():
        if not a.input:
            raise ValueError("首次运行或筛选后请带 --input 重跑原命令")
        return prepare(a,analyze)
    state=read(root/"job.json")
    if state["run"] not in ("seed","analysis"):
        raise ValueError("Invalid job")
    if a.input and (state["spec"]["inputs"]!=[[p.name,assets.sha(p)] for p in a.input] or
            state["spec"]["profile"]!=research.profile(a.profile,a.product) or a.task!=state["spec"]["task"]):
        raise ValueError("输入或范围变更，请使用新目录")
    run=root/state["run"]
    if delivery.lock(run)!=state["inputs"] or (state["manifest"] and assets.sha(root/"assets/captures.json")!=state["manifest"]):
        raise ValueError("底表或素材清单已改变，不能继续验收")
    (root/"NEXT.md").write_text("正在重新验收。复验结束前请勿交付。",encoding="utf8")
    form=read(root/"review.json")
    if not isinstance(form,dict) or not isinstance(form.get("observations",[]),list):
        return wait(root,"review.json 格式错误，请保留原始字段结构。")
    notes=form.pop("observations",[])
    for entry in notes:
        if not isinstance(entry,dict):
            return wait(root,"observations 内应是按 key 分开的复核记录。")
        entry["reviewer"]=form.get("reviewer","")
    plan=dict(form,inputs=state["inputs"],task=state["spec"]["task"])
    # Keep each attempt isolated. Never overwrite a prior report with an incomplete one.
    dest=root/("attempt-"+str(1+len(list(root.glob("attempt-*")))))
    dest.mkdir()
    write(dest/"plan.json",plan)
    write(dest/"reviews.json",notes)
    result=dest/"result"
    status=delivery.finalize(run,dest/"plan.json",result,root/"assets" if state["manifest"] else None,dest/"reviews.json")
    if status:
        return wait(root,(result/"partial.md").read_text(encoding="utf8")+"请修正 review.json 后重跑。")
    status=delivery.verify(result)
    (root/"NEXT.md").write_text(("验收成功，报告在 "+dest.name+"/result/report.md" if not status else "报告复验未通过")+"\n",encoding="utf8")
    return status
