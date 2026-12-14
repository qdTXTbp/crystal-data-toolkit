# -*- coding: utf-8 -*-
"""晶体结构编辑（v4.0 M3）：增删原子、改元素、移动、重建键、超胞、导出 CIF。

与分子编辑器同样的分工：所有编辑逻辑都在这里，界面只负责把点击翻译成调用。
编辑后的结构一律按 P1 写 CIF——用户改过的原子位置已不满足原空间群，
继续写 R-3m 之类会让别人打开时"看到的结构不是自己改的那个"。
"""

import copy
import math

import structurelib as SL

__all__ = ["add_atom", "delete_atom", "move_atom", "set_element",
           "recompute_bonds", "supercell", "to_cif", "summary", "frac_to_cart"]


def _wrap(v):
    """分数坐标折回 [0, 1)。"""
    v = float(v) % 1.0
    return 0.0 if abs(v - 1.0) < 1e-12 else v


def frac_to_cart(model, frac):
    """分数坐标 → 直角坐标（用模型的晶胞矩阵）。"""
    m = model["cell_matrix"]
    fx, fy, fz = frac
    return (fx * m[0][0] + fy * m[1][0] + fz * m[2][0],
            fx * m[0][1] + fy * m[1][1] + fz * m[2][1],
            fx * m[0][2] + fy * m[1][2] + fz * m[2][2])


def _refresh(model):
    """重算化学计量与体积，免得界面上显示的还是旧数字。"""
    chem = {}
    for a in model["atoms"]:
        chem[a["element"]] = chem.get(a["element"], 0) + 1
    model["chemistry"] = chem
    try:
        va, vb, vc = model["cell_matrix"]
        vol = abs(va[0] * (vb[1] * vc[2] - vb[2] * vc[1])
                  - va[1] * (vb[0] * vc[2] - vb[2] * vc[0])
                  + va[2] * (vb[0] * vc[1] - vb[1] * vc[0]))
        model["volume"] = vol
    except Exception:      # noqa: BLE001
        pass
    return model



def _known(element):
    # 结构引擎没公开半径表，只能通过 element_radius 的默认值反推：
    # 没收录的元素一律返回 1.40。
    sym = str(element)
    return SL.element_radius(sym) != 1.40 or sym in ('Ac', 'Th', 'Pa', 'U')

def recompute_bonds(model, scale=None):
    """按距离重建键表（同一对原子取最近镜像）。返回 (bonds, stats)。"""
    atoms = model["atoms"]
    m = model["cell_matrix"]
    factor = float(scale) if scale else 1.12
    best = {}
    for i in range(len(atoms)):
        ai = atoms[i]
        for j in range(len(atoms)):
            if i == j:
                continue
            aj = atoms[j]
            bd, bsh = None, (0, 0, 0)
            for sx in (-1, 0, 1):
                for sy in (-1, 0, 1):
                    for sz in (-1, 0, 1):
                        dx = (aj["cart"][0] + sx * m[0][0] + sy * m[1][0] + sz * m[2][0]
                              - ai["cart"][0])
                        dy = (aj["cart"][1] + sx * m[0][1] + sy * m[1][1] + sz * m[2][1]
                              - ai["cart"][1])
                        dz = (aj["cart"][2] + sx * m[0][2] + sy * m[1][2] + sz * m[2][2]
                              - ai["cart"][2])
                        d = math.sqrt(dx * dx + dy * dy + dz * dz)
                        if bd is None or d < bd:
                            bd, bsh = d, (sx, sy, sz)
            if bd is None:
                continue
            rsum = ai.get("r", 1.0) + aj.get("r", 1.0)
            # 判据与结构引擎一致：d <= (r_i + r_j) * 1.12。
            # 之前多乘了 0.62，阈值被压到 1.44 Å，Mg–O 的 2.12 Å 一根都连不上（重建出 0 条键）。
            if bd <= rsum * factor:
                key = (min(i, j), max(i, j))
                prev = best.get(key)
                if prev is None or bd < prev["d"]:
                    best[key] = {"i": key[0], "j": key[1], "d": bd,
                                 "shift": bsh, "image": bsh != (0, 0, 0)}
    bonds = sorted(best.values(), key=lambda b: (b["i"], b["j"]))
    return bonds, {"atoms": len(atoms), "bonds": len(bonds)}


def add_atom(model, element, frac):
    """按分数坐标加一个原子，返回新的 model（不改原对象）。"""
    element = str(element)
    if not _known(element):
        raise ValueError("不认识的元素：%s" % element)
    out = copy.deepcopy(model)
    fx, fy, fz = (_wrap(v) for v in frac)
    out["atoms"].append({
        "label": element, "element": element,
        "fx": fx, "fy": fy, "fz": fz, "occ": 1.0, "u": None, "moment": None,
        "alts": [], "cart": frac_to_cart(out, (fx, fy, fz)),
        "r": SL.element_radius(element)})
    out["bonds"], _ = recompute_bonds(out)
    return _refresh(out)


def delete_atom(model, index):
    """删原子，并把所有键的下标重排（下标重排是最容易出错的地方）。"""
    index = int(index)
    if not (0 <= index < len(model["atoms"])):
        raise IndexError("原子下标越界：%s" % index)
    out = copy.deepcopy(model)
    del out["atoms"][index]
    bonds = []
    for b in out["bonds"]:
        if b["i"] == index or b["j"] == index:
            continue
        nb = dict(b)
        nb["i"] = b["i"] - 1 if b["i"] > index else b["i"]
        nb["j"] = b["j"] - 1 if b["j"] > index else b["j"]
        bonds.append(nb)
    out["bonds"] = bonds
    return _refresh(out)


def move_atom(model, index, frac):
    """把原子移到新的分数坐标，并按新的几何重建键。"""
    index = int(index)
    if not (0 <= index < len(model["atoms"])):
        raise IndexError("原子下标越界：%s" % index)
    out = copy.deepcopy(model)
    fx, fy, fz = (_wrap(v) for v in frac)
    a = out["atoms"][index]
    a["fx"], a["fy"], a["fz"] = fx, fy, fz
    a["cart"] = frac_to_cart(out, (fx, fy, fz))
    out["bonds"], _ = recompute_bonds(out)
    return _refresh(out)


def set_element(model, index, element):
    element = str(element)
    if not _known(element):
        raise ValueError("不认识的元素：%s" % element)
    out = copy.deepcopy(model)
    a = out["atoms"][int(index)]
    a["element"] = element
    a["label"] = element
    a["r"] = SL.element_radius(element)
    out["bonds"], _ = recompute_bonds(out)
    return _refresh(out)


def supercell(model, rep=(2, 1, 1)):
    """超胞：复用结构引擎里的复制逻辑，保证与查看器一致。"""
    return _refresh(SL.replicate_model(model, rep))


def to_cif(model, name=None):
    """写成 CIF（P1）。编辑过的结构不能再声称原空间群。"""
    cell = model["cell"]
    a, b, c = float(cell[0]), float(cell[1]), float(cell[2])
    al = float(cell[3]) if len(cell) > 3 else 90.0
    be = float(cell[4]) if len(cell) > 4 else 90.0
    ga = float(cell[5]) if len(cell) > 5 else 90.0
    safe = (name or model.get("name") or "edited").replace(" ", "_")
    lines = [
        "data_" + safe,
        "_audit_creation_method   'Crystal Data Toolkit 4.0 (edited, P1)'",
        "_cell_length_a    %.5f" % a,
        "_cell_length_b    %.5f" % b,
        "_cell_length_c    %.5f" % c,
        "_cell_angle_alpha %.4f" % al,
        "_cell_angle_beta  %.4f" % be,
        "_cell_angle_gamma %.4f" % ga,
        "_symmetry_space_group_name_H-M   'P 1'",
        "_symmetry_Int_Tables_number      1",
        "",
        "loop_",
        "_symmetry_equiv_pos_as_xyz",
        "  'x, y, z'",
        "",
        "loop_",
        "_atom_site_label",
        "_atom_site_type_symbol",
        "_atom_site_fract_x",
        "_atom_site_fract_y",
        "_atom_site_fract_z",
        "_atom_site_occupancy",
    ]
    counts = {}
    for atom in model["atoms"]:
        el = atom["element"]
        counts[el] = counts.get(el, 0) + 1
        lines.append("  %-6s %-3s %.6f %.6f %.6f %.3f"
                     % ("%s%d" % (el, counts[el]), el,
                        atom["fx"], atom["fy"], atom["fz"], atom.get("occ", 1.0)))
    return "\n".join(lines) + "\n"


def summary(model):
    chem = model.get("chemistry") or {}
    return {"atoms": len(model["atoms"]), "bonds": len(model.get("bonds") or []),
            "formula": " ".join("%s%.2f" % (k, v) for k, v in sorted(chem.items())),
            "volume": float(model.get("volume") or 0.0),
            "cell": tuple(round(float(v), 4) for v in model["cell"][:3])}
