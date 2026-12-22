#!/usr/bin/env python3
"""从命令行传入可信的项目解压目录。用合成数据复查 v3.3.3，不访问外部接口。"""
import contextlib
from datetime import date
import io
import json
from pathlib import Path
import sys
import tempfile

sys.dont_write_bytecode = True
if len(sys.argv)!=2 or not (Path(sys.argv[1])/"scripts"/"teardown.py").is_file():
    raise SystemExit('用法  python check_v333.py "/path/to/competitor-ad-teardown"')
sys.path.insert(0,str(Path(sys.argv[1]).resolve()/"scripts"))
import teardown as app
import scavio
import tiktok as tt
import normalize_ads as n

before = date(2026,12,21)
today = date(2026,12,22)
fake = "offline-placeholder-key"
cases = []
def test(ident, question):
    def save(f):
        cases.append((ident,question,f))
        return f
    return save

def read(p):
    return json.loads(p.read_text(encoding="utf-8"))

def run(root, name, raw, day=today, note=None):
    p,out = root/(name+".json"),root/name
    n.write_json(p,raw)
    notes = []
    if note is not None:
        notes=[root/(name+"-review.json")]
        n.write_json(notes[0],note)
    with contextlib.redirect_stdout(io.StringIO()):
        code = app.analyze([p],out,day,notes=notes)
    if code:
        raise ValueError("分析退出码 "+str(code))
    return out

def snapshot(root,name,batch,day=today):
    return read(run(root,name,batch,day)/"snapshot.json")

def meta(**kw):
    return dict({"id":"1234567","platform":"meta","country":"MX","publisher":"Test Ltd",
                 "keyword":"cestas","body":"Example copy","is_active":True},**kw)

def ttrow(**kw):
    return dict({"ad_id":"77777777","brand":"Test Ltd","title":"Example title"},**kw)

def changed(old,new):
    return [k for event in app.compare(old,new)["events"] for k in event["events"]]

@test("D1","缺观察日不能只靠处理日期确认停投")
def undated(root):
    a=snapshot(root,"a",[meta(observed_at=before.isoformat())],before)
    b=snapshot(root,"b",[meta(is_active=False)])
    events=changed(a,b)
    return "confirmed_inactive" not in events, "第二条 observed_at 为空，事件 "+str(events)

@test("D2","前后都有明确观察日时能正常确认停投")
def dated(root):
    a=snapshot(root,"a",[meta(observed_at=before.isoformat())],before)
    b=snapshot(root,"b",[meta(is_active=False,observed_at=today.isoformat())])
    events=changed(a,b)
    return "confirmed_inactive" in events,str(events)

@test("D3","热门查询从有结果变为零条，筛选范围不变")
def same_top(root):
    def top(ads):
        def page(*args):
            return dict(data=dict(ads=ads,pagination=dict(page=1,has_more=False,total_count=len(ads))),
                        credits_used=1,credits_remaining=50)
        data=tt.collect("top",None,"label_22108000000","MX",1,fake,get=page,delay=0)
        data["observed_at"]=today.isoformat()
        return data
    a=snapshot(root,"a",top([ttrow()]))
    b=snapshot(root,"b",top([]))
    diff=app.compare(a,b)
    return diff["scope_status"]=="same", "scope_status="+diff["scope_status"]+"，行级条件 "+str(diff["scope_before"]["rows"])+" → "+str(diff["scope_after"]["rows"])

@test("D4","同一检索词的两份空文件换了行业，应报告范围变更")
def different_top(root):
    def env(k):
        return dict(country="MX",platform="tiktok",keyword="basket",filters={"industry":k},data=[])
    flag=app.compare(snapshot(root,"a",env("label_100")),snapshot(root,"b",env("label_200")))["scope_status"]
    return flag=="changed",flag

@test("M1","Meta 第二页只改变广告顺序时，停止后续请求")
def meta_cycle(root):
    calls=[]
    def get(mode,params,key):
        calls.append(dict(params))
        i=len(calls)
        ads=[dict(ad_archive_id=str(x),body="test") for x in ([901,902] if i%2 else [902,901])]
        return dict(credits_used=1,credits_remaining=10-i,
                    data=dict(ads=ads,count=2,has_next_page=True,next_cursor="page"+str(i)))
    result=scavio.collect("search","cestas","MX","active",4,fake,get=get,delay=0)
    return len(calls)<=2,"模拟请求 %d 次，保存 %d 行，不同 ID %d 个，停止原因 %s"%(len(calls),len(result["data"]),len({a["ad_archive_id"] for a in result["data"]}),result.get("stop_reason"))

@test("M2","Meta 同一广告的搜索和未披露国家的详情不能当成两条独立广告")
def meta_details(root):
    row={"ad_archive_id":"123456789","page_name":"Test Ltd","body":"Example","is_active":True}
    def get(mode,*args):
        return dict(credits_used=1,credits_remaining=10,data=row if mode=="ad" else dict(ads=[row],has_next_page=False))
    joined=[]
    for mode,q,cc in [("search","basket","MX"),("ad",row["ad_archive_id"],None)]:
        joined.extend(scavio.collect(mode,q,cc,"active",1,fake,get=get,delay=0)["data"])
    for r in joined:
        r["observed_at"]=today.isoformat()
    out=run(root,"a",joined)
    cards=read(out/"copy-bank.json")
    markets=read(out/"snapshot.json")["markets"]
    return len(cards)==1 and sum(m["ad_records"] for m in markets)==1, "参考卡市场 "+str([r["country"] for r in cards])+"，统计 "+str([(r["country"],r["ad_records"]) for r in markets])

@test("M3","TikTok 对已披露的同市场同编号只出一张参考卡")
def tt_details(root):
    rows=[tt.map_row(ttrow(),"MX","demo"),tt.map_row(ttrow(countries=["MX"]),None,None,"detail")]
    cards=read(run(root,"a",rows)/"copy-bank.json")
    return len(cards)==1 and cards[0]["country"]=="MX", str([r["country"] for r in cards])

@test("C1","只有轮播卡片有文字时，文案库能提供可定位的短摘")
def carousel(root):
    rows=[meta(body="",media_type="carousel",cards=[dict(title="First card"),dict(body="Second card")])]
    out=run(root,"a",rows)
    cards=read(out/"copy-bank.json")
    src=read(out/"snapshot.json")["observations"]
    return bool(cards) and cards[0]["excerpt"] in ("First card","Second card"),"已保存 %d 张轮播卡片，参考文案 %d 条"%(len(src[0]["cards"]),len(cards))

@test("C2","第二条标题可被逐字选作摘录，展示的标题应与摘录匹配或标明版本")
def version_excerpt(root):
    row=meta(title=["V1 price","V2 price"],review={"excerpt":"V2 price"})
    c=read(run(root,"a",[row])/"copy-bank.json")[0]
    return c["title"]==c["excerpt"] or c.get("excerpt_version") is not None, "摘录 %s，title 字段 %s"%(c["excerpt"],c["title"])

@test("C3","同一广告的列表有品牌，详情缺品牌时保留可追溯的已知发布者")
def publisher(root):
    rows=[tt.map_row(ttrow(),"MX","demo"),tt.map_row(ttrow(brand="",countries=["MX"]),None,None,"detail")]
    out=run(root,"a",rows)
    c=read(out/"copy-bank.json")[0]
    vals=[r["publisher"] for r in read(out/"snapshot.json")["observations"]]
    return c["publisher"]=="Test Ltd", "原始发布者 %s，文案库 %r"%(vals,c["publisher"])

@test("E1","人工转写与服务转写冲突时不能把旧文字贴上新来源")
def speech(root):
    r=tt.map_row(ttrow(),"MX","demo")
    d=tt.map_row(ttrow(countries=["MX"],transcript="PROVIDER TEXT"),None,None,"detail")
    rows=[r,d]
    note=read(run(root,"raw",rows)/"evidence-template.json")[0]
    note.update(transcript=[dict(start=0,end=2,text="REVIEWED TEXT")],transcript_source="REVIEWED SOURCE")
    try:
        c=read(run(root,"checked",rows,note=note)/"evidence.json")[0]
    except ValueError as e:
        return ("conflict" in str(e).lower() or "duplicate" in str(e).lower()),str(e)
    value=str(c.get("transcript"))
    source=c.get("transcript_source")
    return not ("PROVIDER TEXT" in value and "REVIEWED TEXT" not in value and source=="REVIEWED SOURCE"), "文字 %s，来源 %s"%(value,source)

@test("E2","无广告编号的记录只加点评时，原证据编号仍能对应")
def noid(root):
    a=meta(id="",observed_at=today.isoformat())
    b=dict(a,review={"excerpt":"Example","translation":"示例"})
    def ref(name,row):
        return read(run(root,name,[row])/"evidence-template.json")[0]["ref"]
    left,right=ref("a",a),ref("b",b)
    return left==right, left+" → "+right

@test("Q1","只有失败查询日志且数据为空时，不能作为成功的零结果")
def failed_log(root):
    payload=dict(data=[],query_log=[dict(country="MX",platform="meta",keyword="test",status="failed",status_code=429)])
    try:
        out=run(root,"a",payload)
    except ValueError as e:
        return True,"已拒收 "+str(e)
    report=(out/"summary.md").read_text(encoding="utf-8")
    return "失败" in report or "429" in report,"正常返回，摘要 "+report.splitlines()[4]

@test("Q2","顶层失败不能作为零结果")
def failed_top(root):
    try:
        run(root,"a",dict(data=[],status="failed",status_code=429))
    except ValueError as e:
        return True,"已拒收 "+str(e)
    return False,"未拒收"

# v3.3.3 的新增场景，均使用本地合成数据。没有真实费用。
import os
from unittest.mock import patch

def make_page(values,number,more=True,used=1,remaining=9):
    ads=[dict(ad_archive_id=str(k),body=text,page_id="987",page_name="Acme") for k,text in values]
    return dict(credits_used=used,credits_remaining=remaining,
                data=dict(ads=ads,count=len(ads),has_next_page=more,next_cursor="cursor-"+str(number)))

def run_meta(root, pages, limit=5):
    """执行真实 CLI 入口，替换传输层，所有外发请求都被禁用。"""
    path=root/"result.json"
    calls=[]
    def get(mode,body,key):
        calls.append(dict(body))
        item=pages[len(calls)-1]
        if isinstance(item,BaseException):
            raise item
        return item
    original=scavio.collect
    def offline(*args,**kwargs):
        kwargs.update(get=get,delay=0)
        return original(*args,**kwargs)
    argv=["scavio.py","--query","basket","--country","MX","--pages",str(limit),
          "--out",str(path),"--execute"]
    out=io.StringIO()
    with patch.object(scavio,"collect",offline),patch.object(scavio,"build_opener",side_effect=AssertionError("offline only")),patch.object(sys,"argv",argv),patch.dict(os.environ,{"SCAVIO_API_KEY":fake}),contextlib.redirect_stdout(out),contextlib.redirect_stderr(out):
        try:
            rc=scavio.main()
        except KeyboardInterrupt:
            rc=130
    return rc,len(calls),read(path) if path.is_file() else {},out.getvalue().strip()

@test("P1","换序返回且同一编号出现了不同文案，应保留变化并停止无效翻页")
def variant(root):
    first=make_page([(101,"A"),(102,"B")],1)
    last=make_page([(102,"B2"),(101,"A")],2,False,remaining=8)
    rc,times,data,log=run_meta(root,[first,last])
    bodies=[r.get("body") for r in data.get("data",[])]
    return times==2 and '"B2"' in json.dumps(data,ensure_ascii=False),f"保留 {bodies}，状态 {data.get('status')}，退出码 {rc}"

@test("P2","重复末页报告的确认费用能按页与总额对账")
def bill(root):
    first=make_page([(101,"A"),(102,"B")],1)
    repeat=make_page([(102,"B"),(101,"A")],2,False,remaining=8)
    rc,times,data,log=run_meta(root,[first,repeat])
    rows=data.get("pages",[])
    if data.get("failed_page_usage"):
        rows=rows+[data["failed_page_usage"]]
    value=sum(i.get("credits_used") or 0 for i in rows)
    return value==data.get("cost")==2,f"查询 {times} 次，总消耗 {data.get('cost')}，逐页合计 {value}，明细 {len(rows)} 条"

@test("P3","仍有下一页时，达到页数上限不能掩盖本页计费未知")
def price(root):
    a=make_page([(101,"A")],1,used=None)
    rc,times,data,log=run_meta(root,[a],limit=1)
    return times==1 and data.get("cost") is None and rc==2 and data.get("stop_reason")=="verify_billing",log+"，退出码 "+str(rc)

@test("P4","仍有下一页时，页数上限与余额用完同时出现需提示余额问题")
def balance(root):
    a=make_page([(101,"A")],1,remaining=0)
    rc,times,data,log=run_meta(root,[a],limit=1)
    return times==1 and rc==2 and data.get("stop_reason")=="credits_exhausted",log+"，退出码 "+str(rc)

@test("P5","部分重叠页面应保留新增编号，分析时只计三个独立广告")
def overlap(root):
    first=make_page([(101,"A"),(102,"B")],1)
    last=make_page([(102,"B"),(103,"C")],2,False,remaining=8)
    rc,times,data,log=run_meta(root,[first,last])
    s=snapshot(root,"overlap",data)
    total=sum(x["ad_records"] for x in s["markets"])
    return times==2 and rc==0 and total==3,log+"，分析后独立广告 "+str(total)

@test("P6","第 2 页明确返回 429 时保留第 1 页结果并停止")
def limit_error(root):
    rc,times,data,log=run_meta(root,[make_page([(101,"A")],1),scavio.SourceFailure("HTTP_429")])
    return rc==2 and times==2 and data.get("status")=="partial" and len(data.get("data",[]))==1,log+"，退出码 "+str(rc)

@test("P7","翻页过程中用户中断，已经确认的第 1 页可供复核")
def interrupt(root):
    rc,times,data,log=run_meta(root,[make_page([(101,"A")],1),KeyboardInterrupt()])
    return times==2 and data.get("status")=="partial" and len(data.get("data",[]))==1, f"第 2 次请求时模拟中断，输出已保存 {bool(data)}，广告记录 {len(data.get('data',[]))}"

@test("P8","三页循环到旧的 ID 集合应及时停止，即使跟紧邻上一页不同")
def cycle(root):
    pages=[make_page([(101,"A"),(102,"B")],1),make_page([(103,"C"),(104,"D")],2,remaining=8),
           make_page([(104,"D"),(101,"A")],3,remaining=7),make_page([(105,"E")],4,False,remaining=6)]
    rc,times,data,log=run_meta(root,pages)
    return times==3 and data.get("stop_reason")=="repeated_page" and len(data.get("data",[]))==4,f"模拟请求 {times} 次，停止原因 {data.get('stop_reason')}"


if __name__=="__main__":
    counts={"通过":0,"待改":0,"执行异常":0}
    print("测试对象",app.VERSION)
    for ident, question, test_one in cases:
        with tempfile.TemporaryDirectory() as td:
            try:
                ok,detail=test_one(Path(td))
                label="通过" if ok else "待改"
            except Exception as e:
                label,detail="执行异常",type(e).__name__+" "+str(e)
            print(label,ident,question,"｜",detail)
            counts[label]+=1
    print("总计",len(cases),counts)
    raise SystemExit(2 if counts["执行异常"] else int(bool(counts["待改"])))
