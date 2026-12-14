# -*- coding: utf-8 -*-
"""没有 RDKit 时，SMILES 仍要能出结构（pysmiles 随 vendor/ 分发）。

用户实测报错两次："没有找到 RDKit" → "也没装 pysmiles"。
说明靠 pip 装是不可靠的，解析器必须随程序自带。
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cheminfo as C   # noqa: E402
import mollib as M     # noqa: E402

ok = [0, 0]


def check(label, cond, extra=""):
    if cond:
        ok[0] += 1
        print("  [OK] %s %s" % (label, extra))
    else:
        ok[1] += 1
        print("  [FAIL] %s %s" % (label, extra))


print("=== 引擎状态 ===")
info = C.engine_info()
check("engine_info 报告 pysmiles", "pysmiles" in info, info)
check("pysmiles 可用（vendor 已随包分发）",
      bool(getattr(C, "_HAVE_PYSMILES", False)), info.get("pysmiles"))

if not getattr(C, "_HAVE_PYSMILES", False):
    print(chr(10) + "兜底自测：%d 项通过，%d 项失败" % (ok[0], ok[1]))
    sys.exit(1)

print("=== 兜底解析 ===")
mol = C._from_smiles_pysmiles("CC(=O)Oc1ccccc1C(=O)O")
check("阿司匹林 13 个重原子", len(mol.atoms) == 13, len(mol.atoms))
check("分子式 C9O4", mol.formula() == "C9O4", mol.formula())

benz = C._from_smiles_pysmiles("c1ccccc1")
check("苯环 6 原子 6 键", len(benz.atoms) == 6 and len(benz.bonds) == 6,
      (len(benz.atoms), len(benz.bonds)))
check("单原子分子也能解析", len(C._from_smiles_pysmiles("O").atoms) == 1)

print("=== 强制走兜底（模拟没有 RDKit 的环境）===")
_orig = C._rdkit
try:
    C._rdkit = lambda: None
    forced = C.from_smiles("c1ccccc1")
    check("强制兜底也能出结构", len(forced.atoms) == 6, len(forced.atoms))
finally:
    C._rdkit = _orig

print("=== 兜底绘图 ===")
svg = M.molecule_svg(benz)
check("能画出 SVG", len(svg) > 1000, len(svg))
xs = {round(a["x"], 3) for a in benz.atoms}
ys = {round(a["y"], 3) for a in benz.atoms}
check("原子被摆开了（x 多种取值）", len(xs) > 2, len(xs))
check("原子被摆开了（y 多种取值）", len(ys) > 1, len(ys))

print(chr(10) + "兜底自测：%d 项通过，%d 项失败" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)
