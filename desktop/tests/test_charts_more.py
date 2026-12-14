# -*- coding: utf-8 -*-
"""M6 图表补全：散点/趋势线、分组与堆叠柱、分面小图。"""
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import charts as C
C.backend("svg")   # 本文件断言的是纯 SVG 实现；matplotlib 由 test_mplcharts.py 覆盖   # noqa: E402
from svgkit import plot_svg   # noqa: E402

ok = [0, 0]


def check(label, cond, extra=""):
    if cond:
        ok[0] += 1
        print("  [OK] %s %s" % (label, extra))
    else:
        ok[1] += 1
        print("  [FAIL] %s %s" % (label, extra))


print("=== 线性拟合（数要对）===")
xs = [1.0, 2.0, 3.0, 4.0, 5.0]
ys = [3.0, 5.0, 7.0, 9.0, 11.0]        # y = 2x + 1，完美直线
f = C.linear_fit(xs, ys)
check("斜率 = 2", abs(f["slope"] - 2.0) < 1e-12, f["slope"])
check("截距 = 1", abs(f["intercept"] - 1.0) < 1e-12, f["intercept"])
check("R² = 1", abs(f["r2"] - 1.0) < 1e-12, f["r2"])

import random
random.seed(11)
xn = [i * 0.5 for i in range(20)]
yn = [2.5 * v + 0.5 + random.gauss(0, 0.3) for v in xn]
fn = C.linear_fit(xn, yn)
check("带噪数据斜率接近 2.5（±0.15）", abs(fn["slope"] - 2.5) < 0.15, "%.3f" % fn["slope"])
check("带噪数据 R² > 0.98", fn["r2"] > 0.98, "%.4f" % fn["r2"])

_h = C.linear_fit([1, 2, 3], [5, 5, 5])
check("水平线 R² 记 1.0", abs(_h["r2"] - 1.0) < 1e-12)
check("水平线斜率为 0", abs(_h["slope"]) < 1e-12)
_bad = False
try:
    C.linear_fit([1], [2])
except ValueError:
    _bad = True
check("点太少报错", _bad)

print("=== 散点图 ===")
svg = C.scatter_svg([(1, 2), (2, 4.1), (3, 5.9), (4, 8.2)], title="标定",
                     xlabel="浓度", ylabel="强度")
check("是 SVG", svg.startswith("<svg"))
check("四个点", svg.count('fill-opacity="0.75"') == 4, svg.count('fill-opacity="0.75"'))
check("画了趋势线", "stroke-dasharray" in svg)
check("标了 R²", "R²" in svg)
check("轴标签都在", "浓度" in svg and "强度" in svg)

svg2 = C.scatter_svg([(1, 2), (2, 4)], yerr=[0.2, 0.3], xerr=[0.1, 0.1], fit=False)
check("误差棒画出来了", svg2.count("<line") > 6, svg2.count("<line"))
check("关掉拟合就没有虚线", "stroke-dasharray" not in svg2)
svg3 = C.scatter_svg([(1, 2), (2, 4)], sizes=[0.2, 1.0], fit=False)
_radii = [float(v) for v in re.findall(r'r="([\d.]+)" fill="#0072B2"', svg3)]
check("气泡大小随数值变化", len(_radii) >= 2 and _radii[1] > _radii[0], _radii[:2])
_bad2 = False
try:
    C.scatter_svg([(1, 2)], yerr=[0.1, 0.2])
except ValueError:
    _bad2 = True
check("误差长度不匹配报错", _bad2)

print("=== 分组柱 ===")
g = C.bar_svg([("A", [3, 5]), ("B", [4, 2])], ["X", "Y"], ylabel="强度")
check("四根柱子", g.count("<rect") >= 4, g.count("<rect"))
check("有图例", ">A<" in g and ">B<" in g)
check("分类标签都在", ">X<" in g and ">Y<" in g)

print("=== 堆叠柱（段要累加，不能重叠）===")
s = C.bar_svg([("A", [3, 5]), ("B", [4, 2])], ["X", "Y"], stacked=True)
# 图例方块也是 <rect>（宽 8），统计柱子时要排掉；用 [0-9.] 避免转义问题
rects = []
for _tag in re.findall(r'<rect[^>]*>', s):
    _w = re.search(r'width="([0-9.]+)"', _tag)
    _h = re.search(r'height="([0-9.]+)"', _tag)
    if _w and _h and float(_w.group(1)) > 8.0:
        rects.append(float(_h.group(1)))
check("堆叠也是 4 段", len(rects) == 4, len(rects))
_h = [v for v in rects]
check("各段高度都为正", all(v > 0 for v in _h), [round(v, 1) for v in _h])
_sum_first = sum(v for v in _h[:2])
check("第一类的两段加起来高于单段", _sum_first > max(_h[:2]) * 1.5, round(_sum_first, 1))
_bad3 = False
try:
    C.bar_svg([("A", [1, 2, 3])], ["X", "Y"])
except ValueError:
    _bad3 = True
check("数值个数与分类不符报错", _bad3)

print("=== 分面小图 ===")
# plot_svg 返回 (svg, info)：分面要的是 SVG 文本本身
p1 = plot_svg([("a", [400, 450, 500], [1, 3, 2], "#0072B2")], width_mm=80, height_mm=60)[0]
p2 = plot_svg([("b", [400, 450, 500], [2, 1, 4], "#D55E00")], width_mm=80, height_mm=60)[0]
fac = C.facet_svg([p1, p2, p1, p2], labels=["A", "B", "C", "D"], cols=2,
                   title="四联图")
check("外层是 SVG", fac.startswith("<svg"))
check("四个嵌套子图", fac.count("<svg x=") == 4, fac.count("<svg x="))
check("A/B/C/D 标注都在", all(t in fac for t in (">A<", ">B<", ">C<", ">D<")))
check("嵌套子图保留了 viewBox", fac.count("viewBox=") >= 4)
_bad4 = False
try:
    C.facet_svg([])
except ValueError:
    _bad4 = True
check("没有子图时报错", _bad4)

print("\n图表补全自测：通过 %d 项，失败 %d 项" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)
