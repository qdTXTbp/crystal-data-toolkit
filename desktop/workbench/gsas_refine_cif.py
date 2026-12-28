"""Build a non-executable one-phase CIF from validated crystallographic fields.

A submitted file is never handed to a general-purpose importer verbatim. Labels,
filenames, comments, dictionaries, external resource references and nonstructural
fields are not sent to the engine. Keep the unmodified input in the sample store.
"""
import math
import re

import numpy as np
import structurelib

from . import gsas_pdcif
from .store import input_record

_CELL = ("length_a", "length_b", "length_c", "angle_alpha", "angle_beta", "angle_gamma")
_COMPONENTS = ("11", "22", "33", "12", "13", "23")
_SYMOPS = {"_space_group_symop_operation_xyz", "_symmetry_equiv_pos_as_xyz"}


def _numeric(row, tag):
    return gsas_pdcif._number(row.get(tag), tag)[0]


def _displacements(loops):
    by_label = {}
    for tags, rows in loops:
        if "_atom_site_aniso_label" not in tags:
            continue
        kinds = [k for k in ("u", "b") if all("_atom_site_aniso_" + k + "_" + c in tags
                                               for c in _COMPONENTS)]
        if len(kinds) != 1:
            raise ValueError("各向异性位移表需提供一套完整的 U 或 B 六分量。")
        for raw in rows:
            row = dict(zip(tags, raw, strict=True))
            label = row["_atom_site_aniso_label"]
            if label in by_label:
                raise ValueError("各向异性位移表的位点标签重复。")
            vector = [_numeric(row, "_atom_site_aniso_" + kinds[0] + "_" + c)
                      / (1 if kinds[0] == "u" else 8 * math.pi**2) for c in _COMPONENTS]
            a, b, c, d, e, f = vector
            if np.linalg.eigvalsh([[a,d,e],[d,b,f],[e,f,c]])[0] <= 0:
                raise ValueError("各向异性位移张量非正定，请检查 CIF。")
            by_label[label] = vector
    return by_label


def _isotropic(row, has_aniso):
    if has_aniso:
        return None
    if any(row.get(t, "").lower() in ("uani", "bani") for t in
           ("_atom_site_adp_type", "_atom_site_thermal_displace_type")):
        raise ValueError("标为各向异性的位点缺少匹配的位移张量。")
    fields = [t for t in ("_atom_site_u_iso_or_equiv", "_atom_site_b_iso_or_equiv")
              if row.get(t) not in (None, ".", "?")]
    if not fields:
        return None
    values = [_numeric(row, t) / (8 * math.pi**2 if "_b_iso" in t else 1) for t in fields]
    if min(values) < 0 or not math.isclose(values[0], values[-1], rel_tol=.01, abs_tol=.0001):
        raise ValueError("位点的 U、B 位移参数为负或不一致。")
    return values[0]


def _symmetry(structure, block):
    symbol = structure["sg_name"].replace("−", "-")
    number = structure["it_number"]
    if not symbol and not number:
        raise ValueError("CIF 未声明空间群符号或编号，不能假设为 P 1。")
    if symbol and not re.fullmatch(r"[a-zA-Z0-9_ /:-]{1,50}", symbol):
        raise ValueError("空间群需为普通 Hermann–Mauguin 符号。")
    if number is not None and not 1 <= number <= 230:
        raise ValueError("空间群编号须在 1–230。")
    for key in ("_symmetry_int_tables_number", "_space_group_it_number"):
        if key in block["items"] and _numeric(block["items"], key) != number:
            raise ValueError("空间群编号不是一致的整数。")
    lines = []
    if symbol:
        lines.append(f"_space_group_name_H-M_alt '{symbol}'")
    if number:
        lines.append(f"_symmetry_Int_Tables_number {number}")
    has_ops = _SYMOPS.intersection(block["items"]) or any(
        _SYMOPS.intersection(tags) for tags, _ in block["loops"])
    if has_ops and structure["warnings"]:
        raise ValueError("CIF 所列对称操作或位点存在异常，请核对。")
    return lines, (structure["ops"] if has_ops else [])


def prepare(asset, project, alias, wavelength, high):
    """Return canonical CIF bytes, a numeric cross-check record, and caveats."""
    if (asset["kind"] != "structure" or asset["suffix"] not in (".cif", ".cif2")
            or asset["project"] != project):
        raise ValueError("每个物相须为当前样品中的结构 CIF。")
    input_record(asset)
    if len(asset["content"]) > 4 * 1024 * 1024:
        raise ValueError("单个结构 CIF 上限为 4 MiB。")
    blocks = gsas_pdcif._blocks(asset["content"])
    if len(blocks) != 1:
        raise ValueError("每个物相文件只接受一个结构数据块，请先拆分 CIF。")
    block = blocks[0]
    tags = set(block["items"]).union(*(t for t, _ in block["loops"]))
    if any(t.startswith(("_space_group_magn", "_space_group_ssg", "_atom_site_moment",
                         "_cell_modulation", "_atom_site_displace_fourier")) for t in tags):
        raise ValueError("目前仅支持常规非磁、非调制结构。")
    try:
        structure = structurelib.parse_cif(asset["content"].decode("utf-8-sig"))
    except (structurelib.StructureError, OverflowError, ArithmeticError, ValueError):
        raise ValueError("无法读取 CIF 的晶胞和位点。") from None
    cell, sites = structure["cell"], structure["sites"]
    if (structure["diffraction_issues"] or not 1 <= len(sites) <= 500
            or len(sites) * len(structure["ops"]) > 3000):
        raise ValueError("CIF 的位点、占位或无序组异常，或对称展开规模过大。")
    # Upper bound on the reciprocal search box before a native calculation.
    qmax = 2 * math.sin(math.radians(high / 2)) / wavelength
    if (min(cell[:3]) < .5 or max(cell[:3]) > 500 or structurelib.cell_volume(cell) < 1
            or math.prod(2 * math.ceil(a * qmax) + 1 for a in cell[:3]) > 2_000_000):
        raise ValueError("晶胞或反射搜索范围异常，请核实波长与晶胞参数。")
    sg_lines, ops = _symmetry(structure, block)
    lines = [f"data_{alias}", *[f"_cell_{k} {v:.16g}" for k, v in zip(_CELL, cell, strict=True)],
             *sg_lines, "loop_", "_atom_site_label", "_atom_site_type_symbol",
             "_atom_site_fract_x", "_atom_site_fract_y", "_atom_site_fract_z",
             "_atom_site_occupancy", "_atom_site_U_iso_or_equiv"]
    aniso = _displacements(block["loops"])
    atom_rows = [dict(zip(t, row, strict=True)) for t, rows in block["loops"]
                 if "_atom_site_fract_x" in t for row in rows]
    seen = set()
    tensors = []
    missing_occ = missing_u = 0
    for i, (site, row) in enumerate(zip(sites, atom_rows, strict=True), 1):
        label = row.get("_atom_site_label")
        el = row.get("_atom_site_type_symbol", "")
        if not label or label in ("?", ".") or label in seen:
            raise ValueError("每个 CIF 位点须有唯一标签。")
        seen.add(label)
        if (site.get("unconfirmed_element") or site["element"] == "X"
                or not re.fullmatch(r"[A-Za-z]{1,2}(?:\d[+-]|[+-]\d)?", el)):
            raise ValueError("CIF 须明确提供每个位点的元素符号。")
        coords = [_numeric(row, "_atom_site_fract_" + key) for key in "xyz"]
        if max(map(abs, coords)) > 1000:
            raise ValueError("CIF 分数坐标超出常规范围。")
        missing_occ += int("_atom_site_occupancy" not in row)
        u = _isotropic(row, label in aniso)
        if label in aniso:
            tensors.append((i, aniso.pop(label)))
        elif u is None:
            missing_u += 1
        values = [*coords, site["occ"], .01 if u is None else u]
        lines.append(f"A{i} {el} " + " ".join(f"{v:.16g}" for v in values))
    if not any(s["occ"] > 0 for s in sites):
        raise ValueError("物相中没有正占位的原子。")
    if aniso:
        raise ValueError("各向异性位移表含无法匹配的位点标签。")
    if tensors:
        lines.extend(["loop_", "_atom_site_aniso_label",
                      *["_atom_site_aniso_U_"+c for c in _COMPONENTS]])
        lines.extend(f"A{i} " + " ".join(f"{v:.16g}" for v in values) for i, values in tensors)
    warnings = []
    if missing_u:
        warnings.append(f"{alias} 有 {missing_u} 个位点缺位移参数，采用 GSAS-II 初值 Uiso = 0.01 Å²。")
    if missing_occ:
        warnings.append(f"{alias} 有 {missing_occ} 个位点未提供占位率，按 1 计算。")
    if structure["sg_name"] and not structure["it_number"] and not ops:
        warnings.append(f"{alias} 仅提供空间群符号，按 GSAS-II 标准设置解析。")
    checks = dict(alias=alias, number=structure["it_number"], sites=len(sites), ops=ops,
                  anisotropic=[i for i, _ in tensors])
    return ("\n".join(lines)+"\n").encode("ascii"), checks, warnings
