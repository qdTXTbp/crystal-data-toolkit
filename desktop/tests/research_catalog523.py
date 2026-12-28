"""Build offline cross-references from the independently approved 5.2.2 index.

Run python -B tests/research_catalog523.py --write to regenerate. This program
never writes a PASS. Verification is separate and needs a candidate transcript.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
from html import escape
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DOCS = ROOT / "docs"
FIXTURES = ROOT / "tests" / "fixtures523"
from workbench import research, practice_files


def read(file):
    return json.loads(file.read_text("utf-8-sig"))


def commands(version="5.2.3"):
    text = (DOCS / f"命令目录-v{version}.md").read_text("utf-8")
    top, local = {}, {}
    area, section, parent = "", "", ""
    for line in text.splitlines():
        if line.startswith("## "):
            area, section = line[3:].partition(" · ")[0], ""
        if line.startswith("### "):
            section = line[4:].partition(" · ")[0]
        if m := re.match(r'<a id="steps-([^"]+)">', line):
            parent = m[1]
        if line.startswith('| <a id="cmd-'):
            m = re.match(r'\| <a id="cmd-([^"]+)"></a>\*\*(.+?)\*\*', line)
            if not m or m[1] in top:
                raise ValueError(f"Invalid command {line[:60]}")
            top[m[1]] = dict(label=m[2], path=" › ".join(x for x in (area,section,m[2]) if x))
        elif parent and line.startswith("| ") and (m := re.search(r"<br>\x60([^\x60]+)\x60",line)):
            if parent not in top or m[1] in local:
                raise ValueError(f"Invalid editor step {line[:70]}")
            local[m[1]] = dict(parent=parent, label=line[2:].split(" · ")[0].partition("<br>")[0],
                               path=top[parent]["path"]+" › "+line[2:].split(" · ")[0].partition("<br>")[0])
    return top, local


def registry():
    previous, child = commands("5.2.2")
    current, steps = commands()
    if (len(previous), len(child)) != (196,212):
        raise ValueError("5.2.2 baseline mismatch")
    if previous.keys()-current.keys() or child.keys()-steps.keys():
        raise ValueError("Missing baseline commands")
    if (current.keys()-previous.keys()) != set(research.METHODS) | {"components","gsas_refine","mcp","reference.explore"}:
        raise ValueError("Unaccounted new commands")
    return current, steps


def index():
    current, _ = registry()
    baseline = read(DOCS/"论文图表对照-v5.2.2.json")
    levels = Counter(p["level"] for p in baseline)
    if levels != {"direct":19,"compose":69,"external":64,"gap":25} or len({p["url"] for p in baseline}) != 53:
        raise ValueError("Baseline papers changed")
    source = read(FIXTURES/"paper_cases.json")
    checks = {p["id"]:p for p in read(FIXTURES/"interaction_checks.json")}
    operations = {}
    for key, method in research.METHODS.items():
        for i in method.papers:
            if i in operations:
                raise ValueError("Repeated paper number")
            operations[i] = key
    if set(checks) != set(operations) or set(map(int,source["research"])) != set(operations):
        raise ValueError("Unexpected method coverage")
    if set(map(int,source["external"])) != {i for i,p in enumerate(baseline,1) if p["level"]=="external"}:
        raise ValueError("External review incomplete")
    categories = {"record":"核对实验或精修记录","layout":"补充排版","engine":"核对专业算法"}
    records = []
    for i,p in enumerate(baseline,1):
        if not p["url"].startswith(("https://", "http://")):
            raise ValueError("Invalid publication URL")
        row = {"id": i, **{k:p[k] for k in ("title","year","journal","url","number","family","need")}}
        row["baseline"] = {k:p[k] for k in ("level","route","limit","evidence")}
        row["route"],row["limit"] = p["route"],p["limit"]
        if p["level"]=="gap":
            feature = operations[i]
            case = source["research"][str(i)]
            example = "科研制图/" + case["sample"]
            test = "tests/"+case["test"]+".py"
            notes = case["notes"]+"-5.2.3.md"
            if example not in practice_files.FILES or not (ROOT/test).is_file():
                raise ValueError(f"Missing fixture or control for {i}")
            payload = (DOCS/"示例工程"/example).read_bytes()
            row.update(group="新增必验", operation=feature, route=current[feature]["path"],
                       sample="示例工程/"+example, sample_sha256=hashlib.sha256(payload).hexdigest(),
                       steps=case["steps"], limit=case["check"], notes=notes, test=test,
                       edge=checks[i]["action"], expected=checks[i]["expect"],
                       receipt="需核对候选程序、独立结果、导出与回读")
        elif p["level"]=="external":
            case = source["external"][str(i)]
            row["external"] = case["kind"]
            row["group"] = categories[case["kind"]]
            row["need_extra"] = case["needs"]
            if feature:=case.get("feature"):
                candidates = [a for a,c in current.items() if c["label"]==feature]
                if len(candidates)!=1:
                    raise ValueError(f"{i} unknown tool {feature}")
                row.update(operation=candidates[0],route=current[candidates[0]]["path"])
            if case.get("how"):
                row["limit"]=case["how"]
        else:
            row["group"] = "已有入口" if p["level"]=="direct" else "组合操作"
        records.append(row)
    return records


def checklist(rows):
    lines = ["# Crystal 5.2.3 科研制图验收路径","",
        "编号沿用 5.2.2 的 53 篇文献与 177 项图表需求。下表为本版 25 项必验任务的操作说明。"
        "一项功能可产生多种图表，各图分别核对。实际结论以对应候选版的证据记录为准。","",
        "1. 从空白教学库开始，在「语言与可选组件」安装「合成练习文件与参考结构」。打开学习资料目录，进入「合成练习-v50-6/示例工程/科研制图」。"
        "先建样品，用“导入数据”载入表或结构。显微底图使用“导入显微照片”。",
        "2. 从样品树选中原件。按表中路径操作，也可以按 Ctrl+K 搜索命令。表格可经“制图与制表”进入科研图表。",
        "3. 先预览图与表，检查单位、测量条件和提示。归档后打开“出版排版”，指定宽度和分辨率，确认预览。先取消保存并确认目录未写入，再重新选择位置并导出。",
        "4. 用保存的文件复查图件、源表、方法、单位和版本。回到样品树重新打开归档结果。"
        "操作记录须分别注明实际入口、原件摘要、图表证据、独立对照、异常提示及复测结论。","",
        "[查阅全部 177 项](论文图表对照-v5.2.3.html) · [命令目录](命令目录-v5.2.3.md)",""]
    for row in rows:
        if row["group"]!="新增必验":
            continue
        lines.extend([f"## {row['id']}　{row['family']}", "",
            f"[{row['number']} · {row['title']}]({row['url']})","","**"+row["route"]+"**","",
            f"- [练习输入]({row['sample']})。{row['steps']}",
            "- "+row["limit"],
            "- 异常或边界练习。"+row["edge"].rstrip("。")+"。"+row["expected"].rstrip("。")+"。",
            f"- [方法说明]({row['notes']}) · [对照程序](../{row['test']})",""])
    return "\n".join(lines)


def html(rows):
    parts = ['''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>论文图表对照 · Crystal 5.2.3</title>
<style>
*{box-sizing:border-box}body{font:16px/1.65 "Source Han Sans SC","Microsoft YaHei",sans-serif;color:#172f50;background:#f3f7fb;margin:0}
main{max-width:960px;margin:auto;padding:26px 15px}small{color:#465b74}a{color:#1155b0}
header{background:#fff;border:1px solid #d4e1ef;border-radius:12px 12px 0 0;padding:22px}
h1,h2,p{margin:.3em 0}h1{line-height:1.25}h2{font-size:1.17rem}
form{position:sticky;top:0;background:#e6f0fc;display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding:12px}
input,select{font:inherit;padding:.42em .7em;border:1px solid #86a0c0;border-radius:6px;color:inherit;background:white;max-width:100%}
input{flex:1;min-width:170px}article{padding:18px 22px;background:#fff;border:1px solid #dbe5f5;margin:12px 0;border-radius:8px;scroll-margin-top:160px;overflow-wrap:anywhere}
b{color:#1758ab}mark{background:#e8f1ff;color:#194889;border-radius:5px;padding:3px 6px;font-size:.82rem}
summary{cursor:pointer;color:#1459ac}article:target{outline:2px solid #1867c1}a:focus,input:focus,select:focus{outline:3px solid #4072da}
@media print{form{display:none}article{break-inside:avoid}body{background:white}}
</style><main><header><small>CRYSTAL　/　5.2.3</small><h1>论文图表对照</h1>
<p>53 篇文献，177 项图表。按图号、实验条件或方法查找工作台入口。</p>
<p>分类反映所需操作，验收结论另见候选版记录。练习数据用于验证方法，不代表已复现论文样品。</p>
<a href="科研制图验收-v5.2.3.md">25 项实操练习</a></header>
<form onsubmit="return false"><input type="search" aria-label="搜索" placeholder="例：位移椭球、K₀、珍珠或 74">
<select aria-label="按操作类型筛选"><option value="">全部操作</option>''']
    for group,count in Counter(r["group"] for r in rows).items():
        parts.append(f'<option value="{escape(group)}">{escape(group)} · {count}</option>')
    parts.append('</select><output aria-live="polite">177 项</output></form>')
    for item in rows:
        i = item["id"]
        p={k:escape(v) for k,v in item.items() if isinstance(v,str)}
        parts.extend([f'<article id="p{i}" data-group="{p["group"]}">',
            f'<mark>{p["group"]}</mark> <small>{p["number"]} · {escape(str(item["year"]))}</small>',
            f'<h2>{i}　{p["family"]}</h2>',
            f'<small><a rel="noreferrer" href="{p["url"]}">{p["title"]}</a> · {p["journal"]}</small>',
            f'<p>{p["need"]}</p><p><b>操作　</b>{p["route"]}</p>'])
        if p.get("steps"):
            parts.append(f'<p><a href="{p["sample"]}">练习文件</a>　{p["steps"]}</p>')
        if p.get("need_extra"):
            parts.append(f'<p><b>复核　</b>{p["need_extra"]}</p>')
        parts.append(f'<p><b>注意　</b>{p["limit"]}</p>')
        if p.get("edge"):
            parts.append(f'<details><summary>边界练习</summary><p>{p["edge"]}</p><p>{p["expected"]}</p></details>')
        parts.append('</article>')
    parts.append('''<script>
const q=document.querySelector('input'),group=document.querySelector('select'), count=document.querySelector('output');
const rows=[...document.querySelectorAll('article')].map(el=>[el,el.textContent.toLowerCase()]);
function filter(){
 let total=0,term=q.value.trim().toLowerCase();
 for(const [el,s] of rows){
  const match=/^[0-9]+$/.test(term)?el.id==='p'+term:s.includes(term);
  el.hidden=!match||!!group.value&&group.value!==el.dataset.group;
  if(!el.hidden)total++;
 }
 count.value=total+' 项';
}
q.oninput=filter;group.onchange=filter;filter();
</script></main></html>''')
    return "\n".join(parts)+"\n"


def documents():
    rows=index()
    return {"论文图表对照-v5.2.3.json":json.dumps(rows,ensure_ascii=False,indent=2)+"\n",
            "科研制图验收-v5.2.3.md":checklist(rows),
            "论文图表对照-v5.2.3.html":html(rows)}


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--write",action="store_true")
    args=parser.parse_args()
    for name,body in documents().items():
        file=DOCS/name
        if args.write:
            file.write_text(body,encoding="utf8",newline="\n")
        if file.read_text("utf8")!=body:
            raise ValueError(f"Outdated {name}")
        print(name,len(body))
