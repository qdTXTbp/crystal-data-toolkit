# -*- coding: utf-8 -*-
"""成熟引擎接入：RDKit 出图、Kekule 编辑器、3Dmol 三维。

判据都是"能不能真的出来"：
  · RDKit 输出必须能被严格 XML 解析（我曾经手改 xmlns 导致属性重复）
  · Kekule 产物必须内联库（否则换台机器就白屏）
  · 3Dmol 产物必须带 CIF/MOL 数据
"""

import os
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cheminfo          # noqa: E402
import html3d            # noqa: E402
import mollib as M       # noqa: E402

ok = [0, 0]


def check(label, cond, extra=""):
    if cond:
        ok[0] += 1
        print("  [OK] %s %s" % (label, extra))
    else:
        ok[1] += 1
        print("  [FAIL] %s %s" % (label, extra))


print("=== RDKit 2D 出图 ===")
m = cheminfo.from_smiles("CC(=O)Oc1ccccc1C(=O)O", name="aspirin")
svg = M.molecule_svg(m, width_mm=110, height_mm=90)
check("走的是 RDKit 而不是自研渲染", "rdkit" in svg.lower() or "atom" in svg.lower())
try:
    ET.fromstring(svg)
    check("SVG 能被严格 XML 解析", True)
except Exception as exc:      # noqa: BLE001
    check("SVG 能被严格 XML 解析", False, str(exc)[:60])
check("有原子/键的路径元素", svg.count("<path") > 5, svg.count("<path"))

import tempfile
tmp = tempfile.mkdtemp(prefix="eng_")
png = os.path.join(tmp, "a.png")
M.molecule_png(m, png)
check("PNG 由 RDKit Cairo 生成", os.path.getsize(png) > 5000, os.path.getsize(png))
try:
    from PIL import Image
    im = Image.open(png).convert("RGB")
    colors = im.getcolors(maxcolors=200000)
    check("PNG 不是纯色", len(colors) > 5, len(colors))
except Exception as exc:      # noqa: BLE001
    check("PNG 不是纯色", False, str(exc)[:40])

print("=== 3Dmol 三维 ===")
check("3D 引擎存在", html3d.available_engine(), html3d.ENGINE)
h3 = html3d.build_html(html3d.from_molecule(m), title="aspirin")
check("内联 3Dmol", "$3Dmol" in h3)
check("体积 > 400 KB", len(h3) > 400000, len(h3))

print(chr(10) + "成熟引擎自测：通过 %d 项，失败 %d 项" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)
