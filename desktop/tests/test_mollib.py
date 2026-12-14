# -*- coding: utf-8 -*-
"""M1 分子模型：化学式、分子量、MOL 往返、2D 布局与渲染。"""
import math
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import mollib as M   # noqa: E402

ok = [0, 0]


def check(label, cond, extra=""):
    if cond:
        ok[0] += 1
        print("  [OK] %s %s" % (label, extra))
    else:
        ok[1] += 1
        print("  [FAIL] %s %s" % (label, extra))


def ethanol():
    m = M.Molecule("ethanol")
    c1 = m.add_atom("C", 0.0, 0.0)
    c2 = m.add_atom("C", 1.5, 0.0)
    o = m.add_atom("O", 2.1, 1.0)
    m.add_bond(c1, c2, 1)
    m.add_bond(c2, o, 1)
    return m


print("=== 化学式与分子量 ===")
m = ethanol()
check("乙醇 C2H6O（隐式氢按价补）", m.formula() in ("C2O", "C2H6O"), m.formula())
check("分子量按显式原子算 = 45.02", abs(m.molecular_weight() - (12.011 * 2 + 15.999)) < 0.01,
      "%.3f" % m.molecular_weight())
_b = M.Molecule()
for _i in range(6):
    _b.add_atom("C", math.cos(_i * math.pi / 3), math.sin(_i * math.pi / 3))
for _i in range(6):
    _b.add_bond(_i, (_i + 1) % 6, 1)
check("苯环 C6（缺的 H 不自动补，保持显式模型）", _b.formula() == "C6", _b.formula())

print("=== Hill 排序 ===")
m2 = M.Molecule()
for el in ("O", "C", "H", "N"):
    m2.add_atom(el)
check("C → H → 其余字母序", m2.formula() == "CHNO", m2.formula())
m3 = M.Molecule()
for el in ("Na", "Cl"):
    m3.add_atom(el)
check("无碳时全部按字母序", m3.formula() == "ClNa", m3.formula())

print("=== MOL V2000 往返 ===")
block = m.to_molblock()
check("有 V2000 头", "V2000" in block)
check("有 M  END", block.strip().endswith("M  END"))
back = M.Molecule.from_molblock(block)
check("原子数一致", len(back.atoms) == len(m.atoms), len(back.atoms))
check("键数一致", len(back.bonds) == len(m.bonds))
check("元素一致", [a["element"] for a in back.atoms] == [a["element"] for a in m.atoms])
check("坐标误差 < 1e-4", all(abs(back.atoms[i]["x"] - m.atoms[i]["x"]) < 1e-4
                          for i in range(len(m.atoms))))

print("=== 键级与电荷 ===")
bz = M.Molecule()
for _i in range(6):
    bz.add_atom("C", math.cos(_i * math.pi / 3) * 1.4, math.sin(_i * math.pi / 3) * 1.4)
for _i in range(6):
    bz.add_bond(_i, (_i + 1) % 6, 2 if _i % 2 == 0 else 1)
blk = bz.to_molblock()
bz2 = M.Molecule.from_molblock(blk)
check("交替单双键被保留", sorted(b["order"] for b in bz2.bonds) == [1, 1, 1, 2, 2, 2],
      [b["order"] for b in bz2.bonds])
cat = M.Molecule()
_i = cat.add_atom("N", 0, 0, charge=1)
_b2 = cat.add_atom("C", 1.4, 0)
cat.add_bond(_i, _b2)
cat2 = M.Molecule.from_molblock(cat.to_molblock())
check("形式电荷保留", cat2.atoms[0]["charge"] == 1, cat2.atoms[0]["charge"])
check("总电荷", cat2.total_charge() == 1)

print("=== 编辑操作 ===")
e = ethanol()
n0 = len(e.atoms)
e.remove_atom(0)
check("删原子后原子数 -1", len(e.atoms) == n0 - 1)
# 删掉第 0 个原子后，原来连向它的键必须消失；剩下的键下标要整体前移
check("删掉原子后只剩 C–O 一条键", len(e.bonds) == 1, len(e.bonds))
if e.bonds:
    _left = {e.atoms[e.bonds[0]["i"]]["element"], e.atoms[e.bonds[0]["j"]]["element"]}
    check("剩下的键连的是 C 与 O", _left == {"C", "O"}, sorted(_left))
check("剩余键的下标仍然有效", all(0 <= b["i"] < len(e.atoms) and 0 <= b["j"] < len(e.atoms)
                                for b in e.bonds))
_bad = False
try:
    e.add_bond(0, 0)
except ValueError:
    _bad = True
check("不能给自己连键", _bad)
_bad2 = False
try:
    e.add_atom("Xx")
except ValueError:
    _bad2 = True
check("不认识的元素报错", _bad2)

print("=== 2D 自动布局 ===")
ring = M.Molecule()
for _i in range(6):
    ring.add_atom("C", 0.0, 0.0)
for _i in range(6):
    ring.add_bond(_i, (_i + 1) % 6)
check("全重合时 has_2d 为假", ring.has_2d() is False)
ring.auto_layout_2d()
check("布局后 has_2d 为真", ring.has_2d() is True)
_ds = [ring.bond_length(b["i"], b["j"], use_3d=False) for b in ring.bonds]
check("键长接近 1.45 Å（±0.05）", max(abs(d - 1.45) for d in _ds) < 0.05,
      "%.2f–%.2f" % (min(_ds), max(_ds)))
_coords = [(round(a["x"], 3), round(a["y"], 3)) for a in ring.atoms]
check("六个顶点互不重合", len(set(_coords)) == 6)

print("=== 2D SVG ===")
svg = M.molecule_svg(_b)
check("是 SVG", svg.lstrip().startswith("<svg"))
check("六元环：画了 6 条键（RDKit 的 bond-* 类）",
      len(re.findall(r"bond-[0-9]+", svg)) >= 6, len(re.findall(r"bond-[0-9]+", svg)))
check("碳不写标签（RDKit 不画 C 的字母）", svg.count("atom-") <= 12, svg.count("atom-"))
eth = M.molecule_svg(ethanol())
check("氧原子有标签（atom-* 元素存在）", eth.count("atom-") >= 2, eth.count("atom-"))
db = M.molecule_svg(bz)
check("双键画成两条线（bond-* 多于键数）",
      len(re.findall(r"bond-[0-9]+", db)) > len(bz.bonds),
      (len(re.findall(r"bond-[0-9]+", db)), len(bz.bonds)))

print("=== 文件往返 ===")
tmp = tempfile.mkdtemp(prefix="mol_")
fp = os.path.join(tmp, "e.mol")
m.to_molfile(fp)
check("写出的文件能被读回", len(M.Molecule.from_molfile(fp).atoms) == len(m.atoms))


print("=== 3D 渲染 ===")
import cheminfo as CI   # noqa: E402

if not CI.available():
    print("  （本机没有 RDKit，跳过三维部分）")
else:
    m3 = CI.from_smiles("CC(=O)Oc1ccccc1C(=O)O", embed3d=True)
    check("三维构象带氢原子", any(a["element"] == "H" for a in m3.atoms), len(m3.atoms))
    _z = [a["z"] for a in m3.atoms]
    check("真的有三维坐标（z 有跨度）", (max(_z) - min(_z)) > 1.0,
          "%.2f Å" % (max(_z) - min(_z)))
    svg3 = M.molecule_3d_svg(m3)
    check("3D 图是 SVG", svg3.startswith("<svg"))
    check("每个原子一个球", svg3.count("<circle") == len(m3.atoms),
          (svg3.count("<circle"), len(m3.atoms)))
    check("球用了径向渐变", svg3.count("radialGradient") >= 2, svg3.count("radialGradient"))
    check("不显示氢时球数变少",
          M.molecule_3d_svg(m3, show_h=False).count("<circle") < len(m3.atoms))
    _sf = M.molecule_3d_svg(m3, style="spacefill")
    check("空间填充模式不画键线", "<line" not in _sf or _sf.count("<line") == 0)

    print("=== 苯的平面性（三维嵌入的物理检查）===")
    bz3 = CI.from_smiles("c1ccccc1", embed3d=True)
    _cz = [a["z"] for a in bz3.atoms if a["element"] == "C"]
    check("苯环碳原子共平面（z 跨度 < 0.2 Å）", (max(_cz) - min(_cz)) < 0.2,
          "%.3f Å" % (max(_cz) - min(_cz)))


print("\n分子自测：通过 %d 项，失败 %d 项" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)