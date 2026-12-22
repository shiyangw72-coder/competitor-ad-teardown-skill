"""Self-contained, printable copy reference. Zero remote resources."""
from html import escape
from urllib.parse import urlsplit

HEAD = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>同行文案参考 · Ad copy library</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f7f8f5;color:#142924;font:16px/1.65 system-ui,sans-serif}
main{max-width:1080px;margin:auto;padding:clamp(20px,5vw,68px)}
header{border-top:5px solid #125948;padding:20px 0}
h1{font-size:clamp(24px,4vw,38px);margin:0;letter-spacing:-.04em}
header p,small,aside{font-size:14px;color:#526760}header p{max-width:65ch;margin:8px 0}
form{display:flex;gap:12px;align-items:center;margin-bottom:18px;flex-wrap:wrap}
input,select{color:inherit;background:white;border:1px solid #91aaa0;padding:11px;font:inherit;border-radius:4px;max-width:100%}
input{flex:1;min-width:170px}input:focus,select:focus{outline:3px solid #82cabc}
article{display:grid;grid-template-columns:25% 1fr;gap:25px;border-top:1px solid #acbfb9;padding:26px 0;break-inside:avoid;overflow-wrap:anywhere}
[hidden]{display:none!important}article h2{font-size:18px;color:#153c35;margin:0 0 7px}
a{color:#006658;text-underline-offset:4px}aside div{margin:4px 0}
q{font:clamp(21px,3.1vw,29px)/1.32 Georgia,serif;letter-spacing:-.025em}
dl{margin:15px 0 0;display:grid;grid-template-columns:118px 1fr;gap:7px}
dt{font-weight:600;color:#226b5c;font-size:14px}dd{margin:0}
small{display:block;margin-top:10px}output{font-variant-numeric:tabular-nums}
@media(max-width:640px){article{grid-template-columns:1fr;gap:15px}aside div{display:inline;margin-right:8px}dl{grid-template-columns:1fr;gap:1px}dd{margin-bottom:8px}}
@media print{form{display:none}body{background:white}main{padding:0}a:after{content:' ' attr(href)}}
</style><main><header><h1>同行文案参考</h1>
<p>Ad copy library · 原文短摘与原创稿分开记录。“可回查”只表示采集者已核对且来源格式匹配。历史示例与榜单样本不能证明当前在投或业绩。</p></header>"""

SCRIPT = """<script>
const q=document.querySelector('input'), s=document.querySelector('select'),
rows=Array.from(document.querySelectorAll('article')), total=document.querySelector('output');
document.querySelector('form').addEventListener('submit',e=>e.preventDefault());
function filter(){
  const words=q.value.trim().toLowerCase().split(/ +/);
  let shown=0;
  for(const row of rows){
    const match=words.every(w=>row.textContent.toLowerCase().includes(w));
    row.hidden=!(match && (!s.value || row.dataset.kind===s.value));
    if(!row.hidden) shown++;
  }
  total.textContent=shown+' / '+rows.length;
  document.getElementById('empty').hidden=shown!==0;
}
q.addEventListener('input',filter);
s.addEventListener('change',filter);
filter();
</script></main></html>"""


def e(x):
    return escape(str(x or "未见"), quote=True)


def render(records):
    extra = sorted({r["source_status"] for r in records} - {"可回查","待核来源"})
    options = "".join("<option>"+e(status)+"</option>" for status in extra)
    parts = [HEAD, '<form role="search"><input type="search" aria-label="搜索" placeholder="搜索品牌、关键词或文案 / Search">'
             '<select aria-label="来源状态"><option value="">全部来源</option><option>可回查</option>'
             '<option>待核来源</option>'+options+'</select><output aria-live="polite"></output></form>']
    for row in records:
        link = row["url"]
        dest = f'{e(row["origin"])} · {row["row"]}'
        if urlsplit(link).scheme in ("http","https"):
            dest = f'<a href="{e(link)}" rel="noopener noreferrer" target="_blank">查看来源 ↗</a>'
        title = "" if row.get("excerpt_field")=="title" else "标题 "+e(row["title"])+"　"
        parts.append(f'''<article data-kind="{e(row["source_status"])}"><aside>
<h2>{e(row["publisher"] or "发布者未知")}</h2>
<div>{e(row["platform"])} · {e(row["country"] if row["country"] != "??" else "地区未知")}</div>
<div>{e(row["label"])} · {e(row["source_status"])} · {e(row["status"])}</div>
<div>观察日 {e(row["observed"])}</div><div>ID {e(row["id"])}</div><div>{dest}</div></aside>
<div><small>{e(row.get("excerpt_label","原文短摘"))}</small><br><q dir="auto">{e(row["excerpt"])}</q>
<small>{e(row["ref"])}　{title}按钮 {e(row["cta"])}</small><dl>''')
        for key, name in (("translation","中文意思"),("structure","可借的写法"),("weakness","限制"),
                          ("change","改动与理由"),("draft","原创草稿")):
            if row["review"].get(key):
                parts.append(f'<dt>{name}</dt><dd dir="auto">{e(row["review"][key])}</dd>')
        for label,value in row.get("display_fields",[]):
            parts.append(f'<dt>{e(label)}</dt><dd dir="auto">{e(value)}</dd>')
        parts.append("</dl></div></article>")
    parts.append('<p id="empty"' + (' hidden' if records else '') + '>暂无匹配文案。No matching excerpts.</p>')
    return "".join(parts) + SCRIPT
