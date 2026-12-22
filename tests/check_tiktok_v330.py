#!/usr/bin/env python3
"""TikTok 离线验收，供已信任的解压源码使用。Python 3.9+，不需要真实密钥。

python check_tiktok_v330.py "/解压路径/competitor-ad-teardown"
也可在含 SKILL.md 的目录执行 python /路径/check_tiktok_v330.py。
默认测试期望以本次审查的修复目标为准。非零退出表示仍有待改项。
只在临时目录写模拟数据。脚本会导入被测项目，勿用于不可信的程序。
"""
import argparse
import contextlib
from datetime import date
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
from urllib.error import HTTPError

sys.dont_write_bytecode = True
KEY = "offline-synthetic-token-for-adapter-tests"
IDENT = "1234567890123456789"
IND = "label_22108000000"


def ad(ident=IDENT):
    return dict(ad_id=ident, title="A compact basket", brand="Sample Brand",
                industry_key=IND, objective="conversion", ctr=0.42, likes=23, comments=4, shares=2,
                countries=["MX"], landing_page="https://example.org/catalog",
                highlight_text="Example highlight",
                video=dict(id="sample-001", duration=10.2, cover="https://example.org/cover.jpg",
                           url="https://example.org/clip.mp4"))


def page(number=1, more=False, remaining=8, items=None):
    items = [ad()] if items is None else items
    return dict(data=dict(ads=items, pagination=dict(page=number, has_more=more,
                size=20, total_count=40 if more else len(items))),
                credits_used=1, credits_remaining=remaining)


def read(p):
    return json.loads(p.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, nargs="?", default=Path.cwd())
    root = parser.parse_args().project.resolve()
    if not all((root/"scripts"/s).is_file() for s in ("tiktok.py","teardown.py","normalize_ads.py")):
        parser.error("请指定解压后含 SKILL.md 与 scripts 的项目目录")
    sys.path.insert(0,str(root/"scripts"))
    import tiktok as tt
    import teardown as app

    with tempfile.TemporaryDirectory() as tmp, \
            patch.dict(os.environ, {"SCAVIO_API_KEY": KEY, "META_AD_LIBRARY_TOKEN": ""}), \
            patch("socket.socket.connect", side_effect=AssertionError("仅限离线测试")), \
            patch("socket.getaddrinfo", side_effect=AssertionError("仅限离线测试")):
        out = Path(tmp)
        checks = []
        def check(code, name, value, detail):
            checks.append(bool(value))
            print(("通过" if value else "待改"),code,name,"｜",detail)

        def cli(args, replies, label, execute=True):
            path = out/(label+".json")
            argv = ["tiktok.py",*args,"--out",str(path)] + (["--execute"] if execute else [])
            std = io.StringIO()
            calls = []
            def fake_open(req, **kwargs):
                calls.append(json.loads(req.data))
                if len(calls)>len(replies):
                    raise AssertionError("请求次数超过本测试准备的页数")
                reply = replies[len(calls)-1]
                if isinstance(reply, int):
                    raise HTTPError(req.full_url,reply,"synthetic",{},None)
                return io.BytesIO(json.dumps(reply).encode())
            with patch.object(sys,"argv",argv), patch.object(tt,"build_opener") as opener, \
                    contextlib.redirect_stdout(std),contextlib.redirect_stderr(std):
                opener.return_value.open.side_effect = fake_open
                try:
                    rc = tt.main()
                except SystemExit as exc:
                    rc = exc.code
            return rc, read(path) if path.exists() else None, calls

        def analyze(data, name):
            path = out/(name+".json")
            result = out/name
            path.write_text(json.dumps(data,ensure_ascii=False), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                app.analyze([path],result,date.fromisoformat(data["observed_at"]))
            return read(result/"snapshot.json"),read(result/"copy-bank.json"),result

        search = ["--mode","search","--keyword","basket","--country","MX"]
        detail = ["--mode","detail","--ad-id",IDENT]
        rc,r,calls = cli(search,[],"preview",False)
        check("C1","默认预览不发请求、不写文件",rc==0 and not calls and r is None,len(calls))
        rc,r,calls = cli(search,[page(items=[])],"zero")
        check("C2","有效零条正常返回",rc==0 and r is not None and r["data"]==[],rc)
        rc,original,calls = cli(search,[page(more=True)],"first")
        row = original["data"][0]
        check("C3","不捏造正文、日期或在投状态",
              not row.get("body") and all(row.get(k) is None for k in ("start_date","end_date","is_active")),
              str((row.get("body"),row.get("is_active"))))
        check("C4","不把请求密钥写进结果",KEY not in json.dumps(original),"仅使用模拟凭据")

        for code, name, first in [
            ("P1","最后一页有广告时也应停止",page(more=False)),
            ("P2","剩余积分为零时应停止",page(more=True,remaining=0)),
            ("P3","计费信息缺失时不再翻页",dict(page(more=True),credits_used=None,credits_remaining=None))]:
            rc,r,calls = cli(search+["--pages","3"],[first,page(2,items=[]),page(3,items=[])],code)
            check(code,name,len(calls)==1,"实际请求 %d 次，期望 1 次"%len(calls))
        check("P4","仍有下一页但只取一页时标记截断",
              original.get("truncated") is True,"truncated="+str(original.get("truncated")))
        rc,r,calls = cli(search+["--pages","3"],[page(more=True),page(2,True),page(3,True)],"repeat")
        check("P5","重复页停止且不重复追加",len(calls)<=2 and (r is None or len(r.get("data",[]))==1),
              "请求 %d 次，保存 %d 行"%(len(calls),len((r or {}).get("data",[]))))
        rc,r,calls = cli(search+["--pages","2"],[page(more=True),429],"partial")
        check("P6","第二页限流后保留首页并标明不完整",
              rc!=0 and r is not None and len(r.get("data",[]))==1 and
              (r.get("status")=="partial" or r.get("truncated") is True),
              "退出码 %s，存在输出 %s"%(rc,r is not None))
        for code,label,reply in [
            ("E1","上游错误不能当成有效零条",dict(page(items=[]),success=False,error="synthetic_error")),
            ("E2","样例不能当成查询结果",dict(page(),status="sample"))]:
            rc,r,calls = cli(search,[reply],code)
            check(code,label,rc!=0,"退出码 %s"%rc)
        rc,r,calls = cli(detail,[dict(data=ad("9876543210123456789"),credits_used=1,credits_remaining=10)],"wrong")
        check("D1","详情返回的 ID 必须与请求一致",rc!=0 and not (r or {}).get("data"),
              "退出码 %s，返回 ID %s"%(rc,(r or {"data":[{}]})["data"][0].get("id") if r and r.get("data") else "-"))
        rc,r,calls = cli(detail+["--country","US"],[dict(data=ad(),credits_used=1,credits_remaining=10)],"wrongcountry")
        check("D2","详情只列 MX 时不应被参数改成 US",rc!=0 or r["data"][0].get("country")!="US",
              "写入国家 %s"%(r["data"][0].get("country") if r else "-"))
        rc,r,calls = cli(detail,[dict(data=ad(),credits_used=1,credits_remaining=10)],"detail")
        snap,bank,result = analyze(r,"analysis")
        obs=snap["observations"][0]
        missing = [k for k in ("objective","ctr","likes","comments","shares","countries") if obs.get(k)!=ad()[k]]
        check("A1","观察记录保留详情指标及国家列表",not missing,"未原样保留 "+str(missing))
        check("A2","文案库标识 Scavio 第三方来源",
              "Scavio" in bank[0]["label"] or "第三方" in bank[0]["source_status"],
              str((bank[0]["label"],bank[0]["source_status"])))
        md=(result/"copy-bank.md").read_text(encoding="utf-8")
        check("A3","仅有标题时明确标注摘自标题或没有正文",
              bank[0].get("excerpt_field")=="title" or any(t in md for t in ("标题短摘","摘自标题","正文未提供","未见正文","仅标题","标题摘录")),
              str((bank[0].get("excerpt"),bank[0].get("title"))))
        # This detail explicitly reports one market, matching the search market.
        # The search and detail are two observations of the very same ad.
        joined = out/"joined"
        with contextlib.redirect_stdout(io.StringIO()):
            app.analyze([out/"first.json",out/"detail.json"],joined,date.fromisoformat(r["observed_at"]))
        combined=read(joined/"copy-bank.json")
        check("D3","同一市场同一 ID 的搜索与详情仅生成一张参考卡",
              len(combined)==1 and combined[0]["country"]=="MX",
              "卡片数 %d，地区 %s"%(len(combined),[v["country"] for v in combined]))
        rc,top,calls=cli(["--mode","top","--industry",IND,"--country","MX"],
                         [page()],"top-only")
        check("T1","热门查询使用行业键并保留广告 ID",
              rc==0 and calls[0].get("industry")==IND and top["data"][0].get("id")==IDENT,
              "退出码 %s"%rc)
        top_row=top["data"][0]
        check("T2","热门查询保留供应商返回的亮点说明",
              ad()["highlight_text"] in top_row.values(),"highlight_text="+str(top_row.get("highlight_text")))
        samples=[]
        for i,industry in enumerate((IND,"label_20109000000")):
            rc,r,calls=cli(search+["--industry",industry],[page()],"filter"+str(i))
            samples.append(analyze(r,"scope"+str(i))[0])
        compared=app.compare(*samples)
        check("A4","只改行业筛选也能识别查询范围变化",compared.get("scope_changed") is True,
              "scope_status="+str(compared.get("scope_status")))
        check("A5","新查询结果缺少投放日期时不计入在投",
              snap["markets"][0]["qualified"]==0,snap["markets"][0]["qualified"])
        print("总计 %d 项，通过 %d 项，待改 %d 项"%(len(checks),sum(checks),len(checks)-sum(checks)))
        return 0 if all(checks) else 1


if __name__=="__main__":
    sys.exit(main())
