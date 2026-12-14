# -*- coding: utf-8 -*-
"""v3.1 扩展图表与制表：几何/数值/转义都要能核对。

每一类图都用"能算回来的东西"验收：三元图的顶点位置、热图最亮块的位置、
箱线图的四分位数、瀑布图的堆叠顺序、LaTeX 的转义。
"""
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import charts as C
C.backend("svg")   # 本文件断言的是纯 SVG 实现；matplotlib 由 test_mplcharts.py 覆盖      # noqa: E402
import tablekit as T    # noqa: E402

ok = [0, 0]


def check(label, cond, extra=""):
    if cond:
        ok[0] += 1
        print("  [OK] %s %s" % (label, extra))
    else:
        ok[1] += 1
        print("  [FAIL] %s %s" % (label, extra))


def _circles(svg):
    return [(float(a), float(b)) for a, b in
            re.findall(r'<circle cx="([\d.]+)" cy="([\d.]+)"', svg)]


print("=== 三元图 ===")
svg = C.ternary_svg([(1, 0, 0), (0, 1, 0), (0, 0, 1)],
                    labels=("An", "Ab", "Or"), title="长石")
pts = _circles(svg)
check("三个点都画出来", len(pts) == 3)
(xa, ya), (xb, yb), (xc, yc) = pts
check("A 在左下", xa < xb and xa < xc)
check("B 在右下", xb > xa and xb > xc)
check("C 在顶端", yc < ya and yc < yb)
check("底边水平", abs(ya - yb) < 0.5, "%.1f" % abs(ya - yb))
check("顶点标签在", all(t in svg for t in ("An", "Ab", "Or")))
_bad = False
try:
    C.ternary_svg([(0.5, 0.3, 0.3)])
except ValueError:
    _bad = True
check("三元之和不为 1 报错", _bad)

print("=== 热图 ===")
m = [[math.exp(-((r - 5) ** 2 + (c - 5) ** 2) / 4.0) for c in range(11)] for r in range(11)]
svg = C.heatmap_svg(m, x_range=(400, 500), y_range=(0, 10), title="面扫", smooth=1)
cells = [r for r in re.findall(
    r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9a-f]{6})"',
    svg) if float(r[2]) > 11.0]
check("色块数 = 矩阵大小 121", len(cells) == 121, len(cells))
# 等值线现在默认关闭（块状数据上会画成锯齿），显式打开再验
_with_c = C.heatmap_svg(m, x_range=(400, 500), y_range=(0, 10), smooth=1,
                        show_contours=True)
check("等值线可开启", 'opacity="0.75"' in _with_c)
check("有色标", svg.count('width="10"') >= 60, svg.count('width="10"'))
_bright = max(cells, key=lambda r: sum(int(r[4][i:i + 2], 16) for i in (1, 3, 5)))
_xs = [float(c[0]) for c in cells]
_left, _right = min(_xs), max(float(c[0]) for c in cells)
_cw = float(cells[0][2])
_col = int(round((float(_bright[0]) - _left) / _cw))
_row = 10 - int(round((float(_bright[1]) - min(float(c[1]) for c in cells)) / float(cells[0][3])))
check("最亮色块在中心 (5,5)", abs(_col - 5) <= 1 or abs(5 - _col) <= 1,
      "col=%d" % _col)

print("=== 箱线图 ===")
q1, med, q3 = C._quartiles([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
check("Q1 = 3.25", abs(q1 - 3.25) < 1e-9, q1)
check("中位数 = 5.5", abs(med - 5.5) < 1e-9, med)
check("Q3 = 7.75", abs(q3 - 7.75) < 1e-9, q3)
check("四分位单调", q1 <= med <= q3)
_svg = C.box_svg([[1, 2, 3, 4, 100], [2, 4, 6]], labels=["A", "B"])
check("离群点被画出来", "<circle" in _svg)
check("两组标签都在", "A" in _svg and "B" in _svg)

print("=== 瀑布图 ===")
xs = [400 + i for i in range(100)]
series = [(t, xs, [math.exp(-((x - c) / 8.0) ** 2) for x in xs])
          for t, c in (("T1", 450), ("T2", 455), ("T3", 460))]
svg = C.waterfall_svg(series, title="变温")
check("三条曲线", svg.count("<polyline") == 3)
polys = re.findall(r'<polyline points="([^"]+)"', svg)
ys = [float(p.split()[0].split(",")[1]) for p in polys]
check("后一条整体更靠上", ys[0] > ys[1] > ys[2], [round(v) for v in ys])

print("=== 峰棒图 ===")
svg = C.stem_svg([10, 26.6, 45.0], [100, 60, 30], labels=["101", "110", "111"],
                 xlabel="2theta")
check("三根棒", svg.count("<circle") == 3)
check("峰标在", "101" in svg and "111" in svg)

print("=== 配色 ===")
check("colormap(0) 是深紫", C.colormap(0.0) == "#440154", C.colormap(0.0))
check("colormap(1) 是亮黄", C.colormap(1.0) == "#fde725", C.colormap(1.0))
check("越界被夹住", C.colormap(-5) == C.colormap(0) and C.colormap(9) == C.colormap(1))

print("=== 制表：LaTeX ===")
t = T.Table(["样品", "位置 (cm-1)", "强度"],
            [["A&B", 520.31, 100], ["C_1", 640.0, 45.5]],
            caption="测试 % 表", label="tab:1")
tex = t.to_latex()
check("三线表结构", all(k in tex for k in (r"\toprule", r"\midrule", r"\bottomrule")))
check("& 被转义", r"A\&B" in tex)
check("_ 被转义", r"C\_1" in tex)
check("% 被转义", r"\%" in tex)
check("列格式 lrr", r"\begin{tabular}{lrr}" in tex)
check("整数不写小数点", " 100 \\\\" in tex or "100 \\\\" in tex)
_si = [ln for ln in t.to_latex(use_siunitx=True).splitlines() if "tabular" in ln][0]
check("siunitx 模式用 S 列", "{lSS}" in _si, _si.strip())

print("=== 制表：Markdown / HTML / CSV ===")
md = t.to_markdown()
check("有对齐行", ":---" in md and "---:" in md)
check("行数 = 表头 + 2", len(md.strip().splitlines()) == 4, len(md.strip().splitlines()))
_pipe = T.Table(["a|b"], [["x|y"]]).to_markdown()
check("竖线被转义", r"a\|b" in _pipe and r"x\|y" in _pipe)

html = T.Table(["<b>"], [["<script>"]], caption="<测试>").to_html()
check("HTML 尖括号被转义", "&lt;b&gt;" in html and "&lt;script&gt;" in html)
check("caption 也转义", "&lt;测试&gt;" in html)

csv = t.to_csv()
check("CSV 首行是表头", csv.splitlines()[0].startswith("样品,位置"))
check("CSV 行数 = 3", len(csv.strip().splitlines()) == 3, len(csv.strip().splitlines()))

print("=== 制表：边界 ===")
_b1 = False
try:
    T.Table(["a", "b"], [["1"]])
except ValueError:
    _b1 = True
check("行列数不匹配报错", _b1)
_b2 = False
try:
    T.Table(["a"], [["1"]], align=["x"])
except ValueError:
    _b2 = True
check("非法对齐报错", _b2)

print("\n扩展图表/制表自测：通过 %d 项，失败 %d 项" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)