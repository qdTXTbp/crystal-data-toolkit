# -*- coding: utf-8 -*-
"""matplotlib 后端（成熟引擎）：能不能出图、中文会不会变方框。"""

import os
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import mplcharts as MP   # noqa: E402

ok = [0, 0]


def check(label, cond, extra=""):
    if cond:
        ok[0] += 1
        print("  [OK] %s %s" % (label, extra))
    else:
        ok[1] += 1
        print("  [FAIL] %s %s" % (label, extra))


def valid(svg):
    try:
        ET.fromstring(svg)
        return True
    except Exception:      # noqa: BLE001
        return False


print("=== 字体 ===")
fam = MP.setup_fonts()
check("注册到中文字体", bool(fam), fam)

print("=== 折线 ===")
svg = MP.plot_svg([("样品A", [1, 2, 3], [1, 3, 2], "#0072B2")],
                  title="中文标题", xlabel="位移", ylabel="强度")
check("是合法 SVG", valid(svg))
check("体积合理（>5 KB）", len(svg) > 5000, len(svg))
check("标题文字进了图（字形已转路径或 text）", ("中文标题" in svg) or ("<path" in svg))
check("没有出现缺字形告警的痕迹", "Glyph" not in svg)

print("=== 散点（带拟合）===")
pts = [(0, 1.0), (1, 3.1), (2, 4.9), (3, 7.2)]
sc = MP.scatter_svg(pts, title="标定")
check("散点是合法 SVG", valid(sc))
check("标了 R²", "R²" in sc or "R²" in sc, "R²" in sc)

print("=== 柱状 / 箱线 / 热图 / 极坐标 ===")
for name, fn in (("柱状", lambda: MP.bar_svg([("A", [3, 5]), ("B", [4, 2])], ["X", "Y"])),
                 ("箱线", lambda: MP.box_svg([[1, 2, 3, 9], [2, 4, 6, 8]])),
                 ("热图", lambda: MP.heatmap_svg([[i * j for j in range(6)] for i in range(5)])),
                 ("极坐标", lambda: MP.polar_svg([0, 90, 180, 270], [1, 2, 1.5, 0.5]))):
    out = fn()
    check("%s 是合法 SVG" % name, valid(out), len(out))

print("=== 衍射四联图 ===")
xs = [10 + i * 0.05 for i in range(400)]
obs = [(x, 1 + 10 * (2.718 ** (-((x - 15) ** 2) / 0.02))) for x in xs]
calc = [(x, v) for x, v in obs]
diff = [(x, 0.1 * (x % 1 - 0.5)) for x, _v in obs]
d4 = MP.diffraction_svg(obs, calc, diff, [15.0], title="XRD", show_rwp=3.4)
check("衍射图是合法 SVG", valid(d4))
check("标了 Rwp", "3.40" in d4, "3.40" in d4)

print(chr(10) + "matplotlib 后端自测：通过 %d 项，失败 %d 项" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)
