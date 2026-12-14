# -*- coding: utf-8 -*-
"""化学引擎接入层：装了 RDKit 就验证解析能力，没装则验证"优雅降级"。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cheminfo          # noqa: E402
import mollib as M       # noqa: E402

ok = [0, 0]


def check(label, cond, extra=""):
    if cond:
        ok[0] += 1
        print("  [OK] %s %s" % (label, extra))
    else:
        ok[1] += 1
        print("  [FAIL] %s %s" % (label, extra))


info = cheminfo.engine_info()
print("=== 引擎探测 ===")
print("  rdkit=%s %s  pubchempy=%s" % (info["rdkit"], info["rdkit_version"],
                                    info["pubchempy"]))
check("engine_info 结构完整", set(info) >= {"rdkit", "rdkit_version", "pubchempy"})
check("available() 与 engine_info 一致",
      cheminfo.available() == info["rdkit"])

if not info["rdkit"]:
    print("=== 无 RDKit：应给出带安装提示的错误，而不是 ImportError ===")
    _err = None
    try:
        cheminfo.from_smiles("CCO")
    except cheminfo.StructureEngineError as exc:
        _err = str(exc)
    check("from_smiles 抛 StructureEngineError", _err is not None)
    check("错误里带了安装提示", _err and "pip install" in _err, _err)
    print("\n化学引擎自测：通过 %d 项，失败 %d 项（无 RDKit）" % (ok[0], ok[1]))
    sys.exit(1 if ok[1] else 0)

print("=== SMILES → 结构 ===")
eth = cheminfo.from_smiles("CCO", name="乙醇")
print("  乙醇：%d 原子 %d 键  化学式 %s" % (len(eth.atoms), len(eth.bonds), eth.formula()))
check("乙醇 3 个重原子", len(eth.atoms) == 3, len(eth.atoms))
check("乙醇 2 条键", len(eth.bonds) == 2, len(eth.bonds))
check("化学式 C2O（显式重原子）", eth.formula() == "C2O", eth.formula())
check("有二维坐标", eth.has_2d() is True)

bz = cheminfo.from_smiles("c1ccccc1", name="苯")
check("苯环 6 原子 6 键", len(bz.atoms) == 6 and len(bz.bonds) == 6,
      (len(bz.atoms), len(bz.bonds)))
_orders = sorted(b["order"] for b in bz.bonds)
check("芳香环被凯库勒化成单双键交替", _orders.count(2) == 3, _orders)

asp = cheminfo.from_smiles("CC(=O)Oc1ccccc1C(=O)O", name="阿司匹林")
print("  阿司匹林：%d 原子 %d 键  MW %.2f" % (len(asp.atoms), len(asp.bonds),
                                            asp.molecular_weight()))
check("阿司匹林 13 重原子", len(asp.atoms) == 13, len(asp.atoms))
check("阿司匹林化学式 C9O4", asp.formula() == "C9O4", asp.formula())

print("=== SVG 渲染 ===")
svg = M.molecule_svg(asp)
check("阿司匹林能画成 SVG", svg.startswith("<svg"))
check("画出了原子（RDKit atom-* 元素）", svg.count("atom-") >= 4, svg.count("atom-"))

print("=== 往返：Molecule → SMILES ===")
smi = cheminfo.smiles_of(bz)
check("苯能转回 SMILES", isinstance(smi, str) and len(smi) > 0, smi[:30])

print("=== 坏输入 ===")
_bad = False
try:
    cheminfo.from_smiles("这不是SMILES")
except cheminfo.StructureEngineError:
    _bad = True
check("非法 SMILES 报错", _bad)
_bad2 = False
try:
    cheminfo.from_smiles("   ")
except cheminfo.StructureEngineError:
    _bad2 = True
check("空 SMILES 报错", _bad2)

print("\n化学引擎自测：通过 %d 项，失败 %d 项" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)