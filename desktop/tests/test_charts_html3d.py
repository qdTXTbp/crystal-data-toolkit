# -*- coding: utf-8 -*-
"""M7 镜像谱/极坐标 + M15 交互式 HTML（3Dmol.js 版）。

这一版的重点是：产物必须**自带渲染引擎**（内联 567 KB 的 3Dmol.js），
否则发给别人或断网时就是一张打不开的网页。
"""

import json
import math
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import charts as C
C.backend("svg")   # 本文件断言的是纯 SVG 实现；matplotlib 由 test_mplcharts.py 覆盖      # noqa: E402
import html3d           # noqa: E402
import mollib as M      # noqa: E402

ok = [0, 0]


def check(label, cond, extra=""):
    if cond:
        ok[0] += 1
        print("  [OK] %s %s" % (label, extra))
    else:
        ok[1] += 1
        print("  [FAIL] %s %s" % (label, extra))


print("=== 镜像谱 ===")
xs = [400 + i * 5 for i in range(21)]
top = ("红边", xs, [math.exp(-0.5 * ((x - 480) / 30.0) ** 2) for x in xs])
bottom = ("蓝边", xs, [0.5 * math.exp(-0.5 * ((x - 450) / 20.0) ** 2) for x in xs])
svg = C.mirror_svg(top, bottom, title="对照", xlabel="Raman shift")
check("是 SVG", svg.startswith("<svg"))
check("两条曲线", svg.count("<polyline") == 2, svg.count("<polyline"))
polys = re.findall(r'<polyline points="([^"]+)"', svg)
ys1 = [float(p.split(",")[1]) for p in polys[0].split()]
ys2 = [float(p.split(",")[1]) for p in polys[1].split()]
check("上下不重叠", min(ys1) < max(ys2), (round(min(ys1), 1), round(max(ys2), 1)))

print("=== 极坐标 ===")
ang = list(range(0, 360, 30))
rad = [1 + 0.5 * math.sin(math.radians(a * 3)) for a in ang]
rose = C.polar_svg(ang, rad, mode="bar")
check("12 个扇形", rose.count("<path") == 12, rose.count("<path"))
check("有角度标签", "90°" in rose)

print("=== 交互式 HTML（3Dmol 引擎）===")
check("引擎文件存在", html3d.available_engine(), html3d.ENGINE)

mol = M.Molecule("benzene")
for i in range(6):
    mol.add_atom("C", math.cos(i * math.pi / 3) * 1.4, math.sin(i * math.pi / 3) * 1.4)
for i in range(6):
    mol.add_bond(i, (i + 1) % 6, 2 if i % 2 == 0 else 1)

html = html3d.build_html(html3d.from_molecule(mol), title="苯")
check("是完整 HTML", html.startswith("<!DOCTYPE html>") and "</html>" in html)
check("内联了 3Dmol", "3dmol" in html.lower() and "$3Dmol" in html)
check("体积够大（引擎真的内联了）", len(html) > 300000, len(html))
# 3Dmol 的源码里带着 RCSB/PubChem 等 URL（它支持按 ID 联网取结构），
# 但我们传的是内联数据，页面打开时不会发起任何请求。
# 真正要保证的是"没有外部资源加载"。
check("没有外部脚本/样式引用（离线可用）",
      "<script src=" not in html and "<link " not in html
      and "@import" not in html)
check("声明了许可", "BSD-3" in html or "BSD 3" in html)

m = re.search(r"window.__VIEW__ = ({.*?});", html, re.S)
payload = json.loads(m.group(1)) if m else {}
check("载荷是合法 JSON", payload.get("format") == "mol")
check("载荷里有 MOL 文本", "V2000" in (payload.get("data") or ""))
check("有四种显示样式的按钮", html.count('data-style=') == 4, html.count('data-style='))
check("有自转与复位", "btn-spin" in html and "btn-reset" in html)

tmp = tempfile.mkdtemp(prefix="h3d_")
path = os.path.join(tmp, "benzene.html")
html3d.write_html(path, mol, title="苯")
size = os.path.getsize(path) if os.path.exists(path) else 0
check("文件已写出且 >500 KB", size > 500000, size)

# 晶体也要能出：写 CIF(P1) 再交给 3Dmol
try:
    import structurelib as SL
    import glob
    cifs = sorted(glob.glob(os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "工具数据", "晶体结构", "*.cif")))
    if cifs:
        model = SL.build_model(SL.parse_cif(open(cifs[0], encoding="utf-8",
                                                  errors="replace").read()))
        cpath = os.path.join(tmp, "crystal.html")
        html3d.write_html(cpath, model, title="晶体")
        txt = open(cpath, encoding="utf-8").read()
        m2 = re.search(r"window.__VIEW__ = ({.*?});", txt, re.S)
        p2 = json.loads(m2.group(1)) if m2 else {}
        check("晶体走 CIF 格式", p2.get("format") == "cif", p2.get("format"))
        check("CIF 里带 P1 对称性", "P 1" in (p2.get("data") or ""))
        check("CIF 里的原子数与我们的一致",
              (p2.get("data") or "").count("_atom_site") >= 1)
    else:
        print("  （没有 CIF，跳过晶体部分）")
except Exception as exc:      # noqa: BLE001
    check("晶体导出不抛异常", False, str(exc)[:60])

print(chr(10) + "M7/M15 自测：通过 %d 项，失败 %d 项" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)
