# -*- coding: utf-8 -*-
"""坐标轴样式自测（P1）：朝内刻度 / 次刻度 / 闭合框 / 误差棒 / 小提琴。

这几项目前都是"参数加了但没人验证"的高危区：换了绘制后端，
开关可能静默失效。这里既查参数透传，也查 SVG 里真的多了元素。
"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import charts                              # noqa: E402
import server.core as C                    # noqa: E402
import svgkit                              # noqa: E402

ok = [0, 0]


def check(name, cond):
    if cond:
        ok[0] += 1
        print("  ok   " + name)
    else:
        ok[1] += 1
        print("  FAIL " + name)


XS = [0.0, 1.0, 2.0, 3.0]
SER = [("a", XS, [1.0, 2.0, 1.5, 2.5], "#0072B2")]

print("=== 参数透传 ===")
p = C.plot_from({"tickin": ["1"], "minor": ["1"], "frame": ["1"]})
check("tickin -> tick_in", p.get("tick_in") is True)
check("minor -> minor_ticks", p.get("minor_ticks") is True)
check("frame -> frame_box", p.get("frame_box") is True)
p0 = C.plot_from({})
check("默认不开启", not p0.get("tick_in") and not p0.get("minor_ticks"))

print("=== SVG：闭合框 ===")
plain, _ = svgkit.plot_svg(SER, xlabel="x", ylabel="y")
framed, _ = svgkit.plot_svg(SER, xlabel="x", ylabel="y", frame_box=True)
check("闭合框多出线条", framed.count("<line") > plain.count("<line"))

print("=== SVG：次刻度 ===")
minor, _ = svgkit.plot_svg(SER, xlabel="x", ylabel="y", minor_ticks=True)
check("次刻度是短灰线", minor.count('stroke="#666"') > 0)
check("关闭时没有次刻度", plain.count('stroke="#666"') == 0)

print("=== SVG：刻度朝内 ===")
inside, _ = svgkit.plot_svg(SER, xlabel="x", ylabel="y", tick_dir="in")
check("朝内/朝外坐标不同", inside != plain)
check("朝内仍有刻度", inside.count("<line") == plain.count("<line"))

print("=== 柱状图误差棒 ===")
cats = ["a", "b", "c"]
vals = [12.0, 18.0, 9.0]
b0 = charts.bar_svg([("x", vals)], cats)
b1 = charts.bar_svg([("x", vals)], cats, errors=[[1.2, 0.9, 1.5]])
check("误差棒增加元素", b1.count("<path") > b0.count("<path"))
check("误差棒改变长度", len(b1) > len(b0))

print("=== 小提琴 ===")
random.seed(11)
groups = [[random.gauss(10, 1.0) for _ in range(40)] for _ in range(3)]
v0 = charts.box_svg(groups, labels=["A", "B", "C"])
v1 = charts.box_svg(groups, labels=["A", "B", "C"], show_violin=True)
check("小提琴多出轮廓路径", v1.count("<path") > v0.count("<path"))
check("小提琴没有报错", "<svg" in v1)

print("\n坐标轴样式自测：通过 %d 项，失败 %d 项" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)
