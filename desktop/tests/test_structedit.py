# -*- coding: utf-8 -*-
"""M3 晶体结构编辑：增删原子、改元素、重建键、超胞、导出 CIF。"""
import glob
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import structedit as SE   # noqa: E402
import structurelib as SL  # noqa: E402

ok = [0, 0]


def check(label, cond, extra=""):
    if cond:
        ok[0] += 1
        print("  [OK] %s %s" % (label, extra))
    else:
        ok[1] += 1
        print("  [FAIL] %s %s" % (label, extra))


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
files = sorted(glob.glob(os.path.join(ROOT, "工具数据", "晶体结构", "*.cif")))
if not files:
    print("  （没有 CIF，跳过）")
    print("\n晶体编辑自测：通过 0 项，失败 0 项（跳过）")
    sys.exit(0)

base = SL.build_model(SL.parse_cif(
    open(files[0], encoding="utf-8", errors="replace").read()))
n0 = len(base["atoms"])
print("初始：%d 原子 %d 键" % (n0, len(base["bonds"])))

print("=== 加原子 ===")
m1 = SE.add_atom(base, "Si", (0.25, 0.25, 0.25))
check("原子数 +1", len(m1["atoms"]) == n0 + 1, len(m1["atoms"]))
check("原模型未被改动", len(base["atoms"]) == n0)
check("新原子坐标正确", abs(m1["atoms"][-1]["fx"] - 0.25) < 1e-9)
check("直角坐标由晶胞矩阵算出",
      all(abs(m1["atoms"][-1]["cart"][k] - SE.frac_to_cart(m1, (0.25, 0.25, 0.25))[k]) < 1e-9
          for k in range(3)))
check("化学计量被重算（含新元素）", "Si" in (m1["chemistry"] or {}))

print("=== 删原子（下标重排）===")
m2 = SE.delete_atom(base, 0)
check("原子数 -1", len(m2["atoms"]) == n0 - 1)
check("键下标都在范围内",
      all(0 <= b["i"] < len(m2["atoms"]) and 0 <= b["j"] < len(m2["atoms"])
          for b in m2["bonds"]))
check("不再有自环", all(b["i"] != b["j"] for b in m2["bonds"]))
_bad = False
try:
    SE.delete_atom(base, 999999)
except IndexError:
    _bad = True
check("越界删除报错", _bad)

print("=== 移动与改元素 ===")
m3 = SE.move_atom(base, 0, (0.1, 0.2, 0.3))
check("坐标已更新", abs(m3["atoms"][0]["fx"] - 0.1) < 1e-9)
check("直角坐标同步", abs(m3["atoms"][0]["cart"][0]
                      - SE.frac_to_cart(m3, (0.1, 0.2, 0.3))[0]) < 1e-9)
check("移走重建了键", isinstance(m3["bonds"], list))
m4 = SE.set_element(base, 0, "Al")
check("元素改成 Al", m4["atoms"][0]["element"] == "Al")
check("半径跟着变", abs(m4["atoms"][0]["r"] - SL.element_radius("Al")) < 1e-9)
_bad2 = False
try:
    SE.set_element(base, 0, "Xx")
except ValueError:
    _bad2 = True
check("非法元素报错", _bad2)

print("=== 键的重建 ===")
bonds, stats = SE.recompute_bonds(base)
check("重建后原子数不变", stats["atoms"] == n0)
check("键数在合理范围", 0 < len(bonds) < n0 * 8, len(bonds))
check("键长都为正", all(b["d"] > 0 for b in bonds))
check("没有重复键", len({(b["i"], b["j"]) for b in bonds}) == len(bonds))

print("=== 超胞 ===")
sc = SE.supercell(base, (2, 1, 1))
check("2×1×1 原子翻倍", len(sc["atoms"]) == n0 * 2, len(sc["atoms"]))

print("=== CIF 导出与回读 ===")
cif = SE.to_cif(base, name="edited_test")
check("带 P1 对称性", "P 1" in cif and "_symmetry_Int_Tables_number      1" in cif)
check("有晶胞参数", "_cell_length_a" in cif)
check("原子行数 = 原子数", cif.count("\n  ") >= n0, cif.count("\n  "))
tmp = tempfile.mkdtemp(prefix="cif_")
path = os.path.join(tmp, "edited.cif")
open(path, "w", encoding="utf-8", newline="").write(cif)
back = SL.build_model(SL.parse_cif(open(path, encoding="utf-8").read()))
print("  回读：%d 原子（原 %d）" % (len(back["atoms"]), n0))
check("回读原子数一致", len(back["atoms"]) == n0, len(back["atoms"]))
check("回读晶胞长度一致",
      all(abs(back["cell"][k] - base["cell"][k]) < 1e-3 for k in range(3)))
check("回读元素组成一致",
      sorted(a["element"] for a in back["atoms"]) ==
      sorted(a["element"] for a in base["atoms"]))

print("=== 摘要把数字对上 ===")
s = SE.summary(base)
check("summary 原子数正确", s["atoms"] == n0)
check("summary 化学计量非空", bool(s["formula"]), s["formula"][:40])
check("summary 体积为正", s["volume"] > 0, "%.2f" % s["volume"])

print("\n晶体编辑自测：通过 %d 项，失败 %d 项" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)