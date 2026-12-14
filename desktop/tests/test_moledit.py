# -*- coding: utf-8 -*-
"""M4 分子编辑器逻辑：加原子/成键/删除/撤销/环模板，全部无界面可测。"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import moledit   # noqa: E402
import mollib as M   # noqa: E402

ok = [0, 0]


def check(label, cond, extra=""):
    if cond:
        ok[0] += 1
        print("  [OK] %s %s" % (label, extra))
    else:
        ok[1] += 1
        print("  [FAIL] %s %s" % (label, extra))


print("=== 加原子 ===")
e = moledit.Editor()
a = e.add_atom(0.0, 0.0, "C")
b = e.add_atom(1.45, 0.0, "C")
c = e.add_atom(2.9, 0.0, "O")
check("三个原子", len(e.mol.atoms) == 3)
check("相邻 <1.8 Å 自动连键", len(e.mol.bonds) == 2, len(e.mol.bonds))
check("化学式 C2O", e.mol.formula() == "C2O", e.mol.formula())
check("stats 一致", e.stats()["atoms"] == 3 and e.stats()["bonds"] == 2)

print("=== 吸附（点不准也不会画出重叠原子）===")
n0 = len(e.mol.atoms)
same = e.add_atom(0.1, 0.1, "N")
check("靠近已有原子时返回它的下标", same == 0, same)
check("没有新增原子", len(e.mol.atoms) == n0)

print("=== 撤销 / 重做 ===")
e2 = moledit.Editor()
e2.add_atom(0, 0); e2.add_atom(1.45, 0)
n_before = len(e2.mol.atoms)
e2.add_atom(5, 5, "N")
check("加了一个原子", len(e2.mol.atoms) == n_before + 1)
check("可以撤销", e2.can_undo())
e2.undo()
check("撤销后回到 2 个原子", len(e2.mol.atoms) == n_before, len(e2.mol.atoms))
check("可以重做", e2.can_redo())
e2.redo()
check("重做后又是 3 个", len(e2.mol.atoms) == n_before + 1)
e2.undo(); e2.undo(); e2.undo()
check("撤到底后 can_undo 为假", e2.can_undo() is False)
check("撤到底不会崩", len(e2.mol.atoms) >= 0)

print("=== 删原子与下标重排 ===")
e3 = moledit.Editor()
ids = [e3.add_atom(i * 1.45, 0) for i in range(4)]
_n = len(e3.mol.bonds)
e3.delete_atom(1)
check("删掉中间原子", len(e3.mol.atoms) == 3)
check("相关键被移除", len(e3.mol.bonds) < _n, (len(e3.mol.bonds), _n))
check("剩余键下标合法", all(0 <= bd["i"] < 3 and 0 <= bd["j"] < 3
                       for bd in e3.mol.bonds))
check("删除可撤销", e3.undo() and len(e3.mol.atoms) == 4)

print("=== 成键流程 ===")
e4 = moledit.Editor()
x = e4.add_atom(0, 0); y = e4.add_atom(3.0, 0)   # 距离 3 Å，不会自动连
check("相距 3 Å 不自动成键", len(e4.mol.bonds) == 0, len(e4.mol.bonds))
e4.bond_first(x)
check("pending 已记录", e4.pending == x)
e4.bond_to(y, 2)
check("成双键", len(e4.mol.bonds) == 1 and e4.mol.bonds[0]["order"] == 2)
check("成键后 pending 清空", e4.pending is None)
e4.bond_first(x); e4.bond_first(x)
check("再点同一个原子会取消 pending", e4.pending is None)

print("=== 改元素 / 改键级 ===")
e5 = moledit.Editor()
i1 = e5.add_atom(0, 0, "C")
e5.set_element(i1, "O")
check("元素改成 O", e5.mol.atoms[0]["element"] == "O")
_bad = False
try:
    e5.set_element(0, "Xx")
except ValueError:
    _bad = True
check("非法元素报错", _bad)
i2 = e5.add_atom(1.45, 0, "C")
e5.set_bond_order(0, 1, 3)
check("键级改成三键", e5.mol.bonds[0]["order"] == 3)
e5.delete_bond(0, 1)
check("删键成功", len(e5.mol.bonds) == 0)

print("=== 环模板 ===")
for name, (n, aromatic) in moledit.RING_TEMPLATES.items():
    r = moledit.Editor()
    r.add_ring(name)
    _ds = [r.mol.bond_length(bd["i"], bd["j"], use_3d=False) for bd in r.mol.bonds]
    check("%s：%d 元环 %d 键" % (name, n, n),
          len(r.mol.atoms) == n and len(r.mol.bonds) == n,
          (len(r.mol.atoms), len(r.mol.bonds)))
    check("%s：键长都是 1.45 Å" % name, max(abs(d - 1.45) for d in _ds) < 1e-6)
    if aromatic:
        orders = sorted(bd["order"] for bd in r.mol.bonds)
        check("%s：凯库勒式（单双交替）" % name, orders.count(2) == n // 2, orders)

print("=== 整理与清空 ===")
e6 = moledit.Editor()
for i in range(5):
    e6.add_atom(i * 1.45, 0)      # 先摆成一条链（加原子有吸附，不能全点在原点）
for a in e6.mol.atoms:            # 再人为把它们全叠到原点，模拟"没有布局"
    a["x"] = 0.0
    a["y"] = 0.0
check("重叠时 has_2d 为假", e6.mol.has_2d() is False)
e6.clean()
check("整理后有二维布局", e6.mol.has_2d() is True)
e6.clear()
check("清空后没有原子", len(e6.mol.atoms) == 0)
check("清空可撤销", e6.undo() and len(e6.mol.atoms) == 5)

print("=== 输出 ===")
e7 = moledit.Editor()
e7.add_ring("苯环")
svg = e7.to_svg()
check("能出 SVG", svg.startswith("<svg"))
blk = e7.to_molblock()
check("能出 MOL 块", "V2000" in blk and blk.strip().endswith("M  END"))
back = M.Molecule.from_molblock(blk)
check("MOL 能读回", len(back.atoms) == 6 and len(back.bonds) == 6)

print("\n分子编辑器自测：通过 %d 项，失败 %d 项" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)