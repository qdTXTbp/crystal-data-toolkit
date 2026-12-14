# -*- coding: utf-8 -*-
"""立体键（楔形/虚线）与衍射四联图。"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import charts as C      # noqa: E402
import mollib as M      # noqa: E402

ok = [0, 0]


def check(label, cond, extra=""):
    if cond:
        ok[0] += 1
        print("  [OK] %s %s" % (label, extra))
    else:
        ok[1] += 1
        print("  [FAIL] %s %s" % (label, extra))


print("=== 立体键 ===")
m = M.Molecule("chiral")
c = m.add_atom("C", 0.0, 0.0)
o = m.add_atom("O", 1.4, 0.0)
n = m.add_atom("N", -0.7, 1.2)
h = m.add_atom("H", -0.7, -1.2)
m.add_bond(c, o, 1, "wedge")
m.add_bond(c, n, 1, "dash")
m.add_bond(c, h, 1)
check("楔形键被记录", m.bonds[0].get("stereo") == "wedge")
check("虚线键被记录", m.bonds[1].get("stereo") == "dash")
check("普通键没有 stereo 字段", "stereo" not in m.bonds[2])

svg = M.molecule_svg(m)
_plain = M.molecule_svg(M.Molecule("x")) if False else None
import re as _re
check("楔形/虚线由 RDKit 渲染（有 bond-* 元素）",
      len(_re.findall(r"bond-[0-9]+", svg)) >= 3,
      len(_re.findall(r"bond-[0-9]+", svg)))
# 有立体键 与 无立体键 的 SVG 必须不同（RDKit 用楔形/虚线画）
_plain = M.Molecule("plain")
_a = _plain.add_atom("C", 0.0, 0.0)
_b2 = _plain.add_atom("O", 1.4, 0.0)
_plain.add_bond(_a, _b2, 1)
check("立体键与普通键渲染结果不同",
      M.molecule_svg(_plain) not in svg)

print("=== 立体键的 MOL 往返 ===")
blk = m.to_molblock()
back = M.Molecule.from_molblock(blk)
check("MOL 能读回（立体信息不丢结构）", len(back.atoms) == 4 and len(back.bonds) == 3)

print("=== 衍射四联图 ===")
random.seed(7)
xs = [10 + i * 0.02 for i in range(800)]


def peak(x, c0, w, a):
    return a * math.exp(-0.5 * ((x - c0) / w) ** 2)


obs, calc = [], []
for x in xs:
    v = 5 + 40 * peak(x, 15.0, 0.08, 1.0) + 20 * peak(x, 22.0, 0.09, 1.0)
    obs.append((x, v + random.gauss(0, 0.5)))
    calc.append((x, v))
diff = [(x, obs[i][1] - calc[i][1]) for i, (x, _v) in enumerate(calc)]

svg = C.diffraction_svg(obs, calc, diff, [15.0, 22.0], title="XRD", show_rwp=3.4)
check("是 SVG", svg.startswith("<svg"))
check("画了观测点", svg.count("<circle") > 100, svg.count("<circle"))
check("画了计算曲线", "<polyline" in svg)
check("画了差值线（两条 polyline）", svg.count("<polyline") >= 2, svg.count("<polyline"))
check("画了 Bragg 刻线", svg.count('stroke-width="0.9"') >= 2, svg.count('stroke-width="0.9"'))
check("标了 Rwp", "Rwp = 3.40%" in svg, "Rwp = 3.40%" in svg)
check("轴标签在", "2θ" in svg)

only_obs = C.diffraction_svg(obs[:50])
check("只给观测数据也能画", only_obs.startswith("<svg") and "<polyline" not in only_obs)

_bad = False
try:
    C.diffraction_svg([])
except ValueError:
    _bad = True
check("空数据报错", _bad)

print(chr(10) + "立体键/衍射图自测：通过 %d 项，失败 %d 项" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)
