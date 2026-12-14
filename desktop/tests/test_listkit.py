# -*- coding: utf-8 -*-
"""M9 列表类输出：编号、图注清单、BibTeX、数据自检。"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import listkit as L   # noqa: E402

ok = [0, 0]


def check(label, cond, extra=""):
    if cond:
        ok[0] += 1
        print("  [OK] %s %s" % (label, extra))
    else:
        ok[1] += 1
        print("  [FAIL] %s %s" % (label, extra))


print("=== 自动编号 ===")
tex = L.numbered(["第一", "第二"], style="latex")
check("LaTeX 有 enumerate", "\\begin{enumerate}" in tex and "\\item 第一" in tex)
md = L.numbered(["第一", "第二", "第三"], style="markdown")
check("Markdown 三行编号", md.splitlines()[0] == "1. 第一" and md.splitlines()[2] == "3. 第三")
plain = L.numbered(["a", "b"], style="plain")
check("纯文本编号", plain == "1. a\n2. b", plain)
check("空列表返回空串", L.numbered([], style="latex") == "")

print("=== 图注登记 ===")
reg = L.FigureRegistry(prefix="图")
a = reg.add("raman", "样品 A 的拉曼光谱")
b = reg.add("xrd", "样品 A 的 XRD 图谱")
check("按加入顺序编号", a["number"] == 1 and b["number"] == 2)
check("按 key 取编号", reg.number_of("xrd") == 2)
check("正文引用 latex", reg.ref("raman") == "图~1", reg.ref("raman"))
check("正文引用 plain", reg.ref("xrd", style="txt") == "图2")

_dup = False
try:
    reg.add("raman", "重复 key")
except ValueError:
    _dup = True
check("重复 key 报错", _dup)
_miss = False
try:
    reg.number_of("nope")
except KeyError:
    _miss = True
check("引用未登记 key 报错", _miss)

lst = reg.to_list()
check("清单两行", len(lst.splitlines()) == 2, lst)
check("清单带编号与图注", "图1" in lst and "拉曼" in lst)
labels = reg.to_latex_labels()
check("生成 label", "\\label{fig:raman}" in labels)

print("=== BibTeX ===")
entries = [
    {"type": "article", "key": "zhang2020", "author": "Zhang, San",
     "title": "Raman study", "journal": "J. Raman Spectrosc.", "year": 2020},
    {"type": "inproceedings", "key": "li2021", "author": "Li, Si",
     "title": "A talk", "booktitle": "Proc. X", "year": 2021},
]
bib = L.bibtex(entries)
check("两条条目", bib.count("@") == 2, bib.count("@"))
check("类型与 key 正确", "@article{zhang2020," in bib)
check("字段被包在 {}", "journal = {J. Raman Spectrosc.}" in bib)
_skip_bib = L.bibtex([{"type": "article", "key": "k", "title": "t", "journal": ""}])
check("空字段被跳过", "journal" not in _skip_bib, _skip_bib.replace(chr(10), " "))
_skip_bib = L.bibtex([{"type": "article", "key": "k", "title": "t", "journal": ""}])
check("空字段被跳过", "journal" not in _skip_bib, _skip_bib.replace(chr(10), " "))

_bad = False
try:
    L.bibtex([{"type": "article"}])
except ValueError:
    _bad = True
check("缺 key 报错", _bad)

print("=== 数据自检 ===")
xs = [float(i) for i in range(50)]
ys = [math.sin(i / 5.0) for i in range(50)]
rep = L.data_check(xs, ys)
check("干净数据通过", rep.ok(), rep.summary())
check("没有错误项", not [i for i in rep.issues if i["level"] == "error"])

bad = list(ys); bad[10] = float("nan")
rep2 = L.data_check(xs, bad)
check("NaN 被判为错误", not rep2.ok())
check("指出是 y 的问题", any("NaN" in i["kind"] for i in rep2.issues))

spike = list(ys); spike[20] += 50
rep3 = L.data_check(xs, spike)
check("尖刺被提示", any("尖刺" in i["kind"] for i in rep3.issues),
      [i["kind"] for i in rep3.issues])

flat = [5.0] * 50
rep4 = L.data_check(xs, flat)
check("全平被判饱和", any("饱和" in i["kind"] for i in rep4.issues),
      [i["kind"] for i in rep4.issues])

dup = [0.0, 1.0, 1.0, 2.0, 3.0]
rep5 = L.data_check(dup, [1, 2, 3, 4, 5])
check("重复 x 被提示", any("重复" in i["kind"] for i in rep5.issues))

rep6 = L.data_check([], [])
check("空数据报错", not rep6.ok())
rep7 = L.data_check([1, 2, 3], [1, 2])
check("长度不一致报错", not rep7.ok())
check("to_text 带 summary", rep7.to_text().startswith("数据自检"))

print("\n列表/自检自测：通过 %d 项，失败 %d 项" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)
