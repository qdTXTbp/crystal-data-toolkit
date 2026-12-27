"""Build the standalone, printable desktop guide from the in-app text."""
from html import escape
from pathlib import Path
from .handbook import CHAPTERS
from .sc_fonts import guide_css
from .lessons import LABS


# The same grouped headings are used by the published silicon example.
SITE_EXAMPLE = """<table class="sites-sample">
<caption>教学晶胞.cif　/　独立位点摘录</caption>
<thead><tr><th scope="col" rowspan="2">位点号</th><th scope="col" rowspan="2">标签</th><th scope="col" rowspan="2">元素</th><th scope="colgroup" colspan="3">分数坐标</th><th scope="col" rowspan="2">占位率</th></tr>
<tr><th scope="col">x</th><th scope="col">y</th><th scope="col">z</th></tr></thead>
<tbody><tr><td>1</td><td>Si1</td><td>Si</td><td>0.000</td><td>0.000</td><td>0.000</td><td>1 (默认)</td></tr>
<tr><td>5</td><td>Si5</td><td>Si</td><td>0.250</td><td>0.250</td><td>0.250</td><td>1 (默认)</td></tr></tbody>
</table>"""


def markdown(course=False):
    title="合成数据实操课程" if course else "专业使用说明书"
    out=[f"# 晶体数据处理工具 · {title}","",
         "Windows 桌面工作台 · v5.2.2｜教学数据仅用于演练，实验性功能须独立复核。",""]
    if course:
        out.extend(["从欢迎页或 Ctrl+K 进入「学习中心」。选课后先读目标，再进入实操。步骤中的「主工作台」用于课外复做，选做内容不影响通过条件。返回课程完成知识挑战。每节时长为建议安排。练习只需合成数据，无须上传文件。",""])
        for i,v in enumerate(LABS,1):
            out.extend([f"## {i:02d}　{v['title']}","",f"{v['track']} · 约 {v['minutes']} 分钟","",v["mission"],""])
            out.extend(f"{j}. {s}" for j,s in enumerate(v["steps"],1))
            out.extend(["",f"**通过条件**　{v['goal']}","",f"**练习题**　{v['question']}",""])
            out.extend(f"- {letter}　{text}" for letter,text in zip("ABC",v["answers"]))
            out.extend(["","参考手册章节　"+next(c["title"] for c in CHAPTERS if c["key"]==v["chapter"]),""])
        out.extend(["## 答案与解析",""])
        out.extend(f"{i}. **{'ABC'[v['correct']]}**　{v['why']}" for i,v in enumerate(LABS,1))
    else:
        out.extend(f"{i}. {v['title']}" for i,v in enumerate(CHAPTERS,1))
        for i,v in enumerate(CHAPTERS,1):
            out.extend(["",f"## {i:02d}　{v['title']}","",f"**入口**　{v['entry']}"])
            for topic in v["topics"]:
                text=topic["text"].replace("sqrt(C1**2+C2**2)", "`sqrt(C1**2+C2**2)`")
                out.extend(["","### "+topic["title"],"",text])
                if topic["title"]=="核对两级表头":
                    out.extend(["",SITE_EXAMPLE])
    return "\n".join(out)+"\n"


# Print-only continuations begin at topic boundaries. The web manual stays
# searchable as one article per chapter and the catalogue uses the same plan.
CONTINUATIONS = {
    "start": ("按研究方向选路线", "选择学习路线与复核结果"),
    "projects": ("跨文件核对大谱图", "核对原谱与追溯图件"),
    "xrd": ("GSAS-II 交换", "GSAS-II 交换与精修结果"),
    "section": ("晶胞视角", "晶胞投影与位点表出版"),
    "extensions": ("安装与启用", "扩展安装、运行与迁移"),
    "quantitation": ("从公开方法重建", "外标与 PLS1 的重建和复用"),
    "sheets": ("建立计算列", "公式、网格图与三线表"),
    "plots": ("隐藏区间与缺测", "缺测、跨表对照与多图排版"),
    "workflows": ("批量处理吸收谱", "批量处理、执行与追溯"),
}


def page_plan():
    pages = []
    for i, chapter in enumerate(CHAPTERS, 1):
        marker = CONTINUATIONS.get(chapter["key"])
        topics = chapter["topics"]
        cut = next(j for j, t in enumerate(topics) if t["title"] == marker[0]) if marker else len(topics)
        pages.append(("手册"+chapter["key"], i, chapter["title"], topics[:cut]))
        if marker:
            pages.append(("续页"+chapter["key"], i, marker[1], topics[cut:]))
    for i, lab in enumerate(LABS, 1):
        pages.append(("实操"+lab["key"], i, lab["title"], []))
    return pages


def html():
    icon = (Path(__file__).resolve().parents[1]/"assets"/"icon_64.b64").read_text("ascii").strip()
    numbers = {row[0]: n for n, row in enumerate(page_plan(), 2)}
    menu=[]
    contents=[]
    body=[]
    for kind,items in (("手册",CHAPTERS),("实操",LABS)):
        menu.append(f"<strong>{kind}</strong>")
        contents.append(f'<div><h3>{kind}　/　{len(items):02d}</h3>')
        for i,v in enumerate(items,1):
            key=kind+v["key"]
            title=escape(v["title"])
            menu.append(f'<a href="#{key}">{i:02d}　{title}</a>')
            page=numbers[key]
            extra = CONTINUATIONS.get(v["key"]) if kind=="手册" else None
            contents.append(f'<a href="#{key}"><span>{i:02d}　{title}</span><b>{page}</b></a>')
            if kind=="手册":
                related = [(f'实操 {n:02d}', '实操'+lab["key"], numbers["实操"+lab["key"]])
                           for n,lab in enumerate(LABS,1) if lab["chapter"]==v["key"]]
            else:
                n = next(n for n,ch in enumerate(CHAPTERS,1) if ch["key"]==v["chapter"])
                related = [(f'手册 {n:02d}', '手册'+v["chapter"], numbers["手册"+v["chapter"]])]
            if extra:
                related.insert(0, ("下页", "续页"+v["key"], page+1))
            shortcuts = ''.join(f'<a href="#{dest}">{label} · 第 {target} 页</a>'
                                for label,dest,target in related)
            body.append(f'<article id="{key}"><div class="running"><small>{kind}　/　{i:02d}</small>'
                        f'<div class="print">{shortcuts}<a href="#directory">目录</a></div></div><h2>{title}</h2>')
            if kind=="手册":
                body.append('<aside>'+escape(v["entry"])+'</aside>')
                for topic in v["topics"]:
                    if extra and topic["title"]==extra[0]:
                        body.append(f'<div class="print continuation" id="续页{v["key"]}">'
                                    f'<div class="running"><small>手册　/　{i:02d}　续</small>'
                                    f'<div><a href="#{key}">上页 · 第 {page} 页</a>'
                                    '<a href="#directory">目录</a></div></div>'
                                    f'<h2>{extra[1]}</h2><aside>{title}　/　{escape(v["entry"])}</aside></div>')
                    body.append("<h3>"+escape(topic["title"])+"</h3><p>"+escape(topic["text"])+"</p>")
                    if topic["title"]=="核对两级表头":
                        body.append('<div class="table-wrap">'+SITE_EXAMPLE+'</div>')
                for lab in LABS:
                    if lab["chapter"]==v["key"]:
                        body.append(f'<a class="jump" href="#实操{lab["key"]}">去练习　{escape(lab["title"])} →</a>')
            else:
                body.append(f'<aside>{v["track"]} · 约 {v["minutes"]} 分钟　{escape(v["mission"])}</aside><ol>')
                for step in v["steps"]:
                    body.append("<li>"+escape(step)+"</li>")
                body.append('</ol><b>通过条件</b><p>'+escape(v["goal"])+'</p><h3>'+escape(v["question"])+'</h3>')
                for j,ans in enumerate(v["answers"]):
                    body.append(f'<button class="answer" data-right="{int(j==v["correct"])}">{"ABC"[j]}　{escape(ans)}</button>')
                body.append(f'<p class="why" aria-live="polite"><span></span>答案 {"ABC"[v["correct"]]}　{escape(v["why"])}</p>')
                body.append(f'<a class="jump" href="#手册{v["chapter"]}">查阅相关手册 →</a>')
                related=next(c["title"] for c in CHAPTERS if c["key"]==v["chapter"])
                body.append(f'<div class="notes"><h3>练习记录　/　{escape(related)}</h3>'
                            '<p>样品与版本号</p><p>关键参数与单位</p><p>读数与核对结果</p><p>可疑现象和下一步</p></div>')
            body.append("</article>")
        contents.append("</div>")
    return (HEAD+"".join(menu)+MID.replace("{{icon}}", escape(icon))+'<section class="contents">'+"".join(contents)+'</section></header>'+"".join(body)+TAIL).encode("utf-8")


HEAD="""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>晶体数据处理工具 · 使用说明书与实操课程</title>
<style>
""" + guide_css() + """
*{box-sizing:border-box}body{margin:0;background:#f0f5fc;color:#132748;font:16px/1.85 "Crystal Sans SC","Source Han Sans SC","Noto Sans SC","Microsoft YaHei",sans-serif}
main{max-width:900px;margin-left:max(292px,calc(50vw - 295px));padding:34px 3vw}
nav{position:fixed;top:0;bottom:0;width:282px;background:#102e60;color:white;overflow:auto;padding:18px}
nav strong,nav a{display:block;padding:5px 8px}nav strong{margin-top:16px;color:#b6d8ff;font-size:15px}
nav a{font-size:14px;color:#f0f6ff;text-decoration:none;border-radius:6px}nav a:hover,nav a:focus{background:#21529d}
input,button{font:inherit;padding:8px 12px;border:1px solid #99b4da;background:white;border-radius:8px}
input{width:100%}button{cursor:pointer}button:hover{background:#e5efff}
article,header{padding:clamp(18px,3vw,44px);background:white;border:1px solid #d9e3f1;border-radius:16px;margin-bottom:22px}
header{background:#123e82;color:white}
.brand{width:64px;height:64px;float:right;margin:0 0 10px 12px;background:white;border-radius:14px}
.running{display:flex;align-items:center;justify-content:space-between}
.running a{font-size:9pt;color:#21529d;text-decoration:none;margin-left:6mm}
header small{color:#d7eaff}
h1,h2,h3{line-height:1.45;margin:8px 0 14px}h3{margin-top:23px;font-size:18px}p{margin:8px 0}
small,b,.jump{color:#1758d1;font-weight:700}.jump{display:block;margin-top:16px}
aside,.why{padding:12px 16px;background:#e5efff;border-left:3px solid #1758d1;border-radius:5px}
.answer{text-align:left;width:100%;margin:4px 0}.why{display:none}.why.show{display:block}.yes{background:#c8deff}.no{background:#ffdfd7}
.table-wrap{overflow-x:auto}.sites-sample{width:100%;white-space:nowrap;text-align:center;font-variant-numeric:tabular-nums;border-collapse:collapse;border-block:1.5pt solid #132748;margin:7px 0;break-inside:avoid}
.sites-sample caption{text-align:left;font-size:.93em;margin-bottom:5px;color:#21529d}.sites-sample thead{border-bottom:.75pt solid #132748}
.sites-sample th,.sites-sample td{padding:2px 7px;line-height:1.45}.sites-sample th[colspan]{border-bottom:.5pt solid #536884}
@media(max-width:750px){nav{position:relative;width:auto;max-height:38vh}main{margin:0;padding:14px}}
.notes,.contents,.print{display:none}
@page{size:A4;margin:18mm 19mm 19mm;@bottom-left{content:"晶体数据处理工具　/　使用说明书与实操课程";font:9pt "Crystal Serif SC","Source Han Serif SC","SimSun",serif;color:#536884}@bottom-right{content:counter(page)"   /   "counter(pages);font:10pt Arial;color:#1758d1}}
@media print{
*{-webkit-print-color-adjust:exact;print-color-adjust:exact}
nav,header button,.jump,.why span,.screen{display:none}.print{display:inline}.continuation{display:block;break-before:page}
small{letter-spacing:1px}.brand{width:15mm;height:15mm;margin:3mm 1mm 0 4mm}header small{color:#1758d1}
.contents{display:grid;grid-template-columns:1fr 1fr;gap:20px;border-top:2px solid #1758d1;margin-top:24px}
.contents a{display:flex;justify-content:space-between;color:#132748;text-decoration:none;font-size:9.5pt;line-height:1.33;border-bottom:1px solid #d9e3f1}.contents a b{font:10pt/1.33 Arial;color:#21529d}
.contents h3{color:#1758d1}
article h2{font-size:21pt;border-bottom:2px solid #21529d;padding-bottom:12px}
h3{font-size:13pt;margin:16px 0 4px}
.table-wrap{overflow:visible}
:is(#手册start,#手册import,#手册sheets,#手册section,#手册mapping,#手册fitting,#手册gems,#手册reports,#手册protection,#手册extensions,#手册care,#手册groups,#手册plots,#手册spectra,#手册microscopy,#手册publication) h3{margin:8px 0 3px}
:is(#手册start,#手册import,#手册sheets,#手册section,#手册mapping,#手册fitting,#手册gems,#手册reports,#手册protection,#手册extensions,#手册care,#手册groups,#手册plots,#手册spectra,#手册microscopy,#手册publication) p{line-height:1.52;margin:4px 0}
aside,.why{margin:14px 0;font-size:10.5pt}
.notes{display:block}.notes p{font-size:10pt;color:#425878;line-height:3.4;border-bottom:1px solid #aec8ef}
.answer.yes,.answer.no{background:white}main{margin:0;padding:0;max-width:none}article,header{border:none;padding:0;break-before:page;margin:0}header{break-before:auto;color:#132748;background:white;border-radius:0;border-top:6px solid #1758d1;padding-top:24px}header h1{font-size:26pt;margin-top:20px}header p:first-of-type{font-size:15pt;font-weight:700;color:#1758d1}article[hidden],.why{display:block!important}h2,h3{break-after:avoid}p,li{break-inside:avoid}body{background:white;font-family:"Crystal Serif SC","Source Han Serif SC","Noto Serif SC","SimSun",serif;font-size:10.5pt;line-height:1.72}.answer{padding:0;border:none}}
</style><nav><input type="search" placeholder="搜索章节、参数或练习" aria-label="全文检索"><div id="count" aria-live="polite"></div>"""
MID="""</nav><main><header id="directory"><img class="brand" width="64" height="64" alt="" src="data:image/png;base64,{{icon}}"><small>桌面工作台　/　v5.2.2</small><h1>晶体数据处理工具</h1>
<p>专业使用说明书与实操课程</p><p>在「学习中心」按步骤操作，再核对目标、记录读数。<span class="screen">离线网页可搜索、打印和练习答题，不写入应用进度。</span><span class="print">点击目录或页眉的蓝色链接跳转。选做步骤可在主工作台复习。</span>实验性功能须独立复核。</p>
<button onclick="window.print()">打印全部 / 保存 PDF</button>"""
TAIL="""</main><script>
const input=document.querySelector('input'),articles=[...document.querySelectorAll('article')],links=[...document.querySelectorAll('nav a')];
function filter(){let n=0;const q=input.value.trim().toLowerCase();articles.forEach((a,i)=>{const hit=a.textContent.toLowerCase().includes(q);a.hidden=links[i].hidden=!hit;links[i].style.display=hit?'block':'none';if(hit)n++});document.querySelector('#count').textContent=q?'找到 '+n+' 节':'';}
input.addEventListener('input',filter);
document.querySelectorAll('.jump,.contents a').forEach(a=>a.onclick=()=>{input.value='';filter()});
document.querySelectorAll('.answer').forEach(b=>b.onclick=()=>{const a=b.closest('article'),ok=b.dataset.right==='1',w=a.querySelector('.why');a.querySelectorAll('.answer').forEach(x=>x.classList.remove('yes','no'));b.classList.add(ok?'yes':'no');w.firstElementChild.textContent=ok?'答对了。':'再想一想。';w.classList.add('show')});
</script></html>"""
