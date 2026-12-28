"""Read and orthogonalise coreCIF anisotropic atomic displacement tensors.

The rows of structurelib.cell_matrix are the direct basis. U_cif is NOT
a Cartesian covariance when the cell is oblique. See IUCr coreCIF
_atom_site_aniso.U_11 and Grosse-Kunstleve & Adams (2002),
doi:10.1107/S0021889802008580.
"""
from __future__ import annotations

import math
import re
from decimal import Decimal

import numpy as np

import structurelib as sl

from . import crystal_warnings


_COMPONENTS = ("11", "22", "33", "12", "13", "23")
_HEAD = ("U¹¹ (Å²)", "U²² (Å²)", "U³³ (Å²)", "U¹² (Å²)", "U¹³ (Å²)", "U²³ (Å²)")
_NUMBER = re.compile(r"([+-]?(?:\d+(?:\.\d*)?|\.\d+))(?:\((\d+)\))?"
                     r"(?:[eE]([+-]?\d+)(?:\((\d+)\))?)?", re.ASCII)
_B_FACTOR = 8 * math.pi ** 2
_UNKNOWN = {"?", ".", ""}
_ANISO = "_atom_site_aniso_"
_LABEL = _ANISO + "label"


def _value(raw, label):
    """Return central value and standard uncertainty, with the CIF exponent applied."""
    if raw is None or raw in _UNKNOWN:
        return None, None
    match = _NUMBER.fullmatch(raw) if len(raw) <= 64 else None
    if not match or (match[2] is not None and match[4] is not None):
        raise ValueError(f"{label} 的数值「{raw[:30]}」无法识别，请检查小数点或括号。")
    exponent = int(match[3] or 0)
    su_digits = match[2] or match[4]
    if not -100 <= exponent <= 100:
        raise ValueError(f"{label} 的指数超出可读范围。")
    base = Decimal(match[1])
    number = float(base.scaleb(exponent))
    su = None
    if su_digits:
        su = float(Decimal(su_digits).scaleb(base.as_tuple().exponent + exponent))
    if abs(number) > 1e6 or (su is not None and su > 1e6):
        raise ValueError(f"{label} 的数值过大，请核对单位。")
    return number, su


def _display(raw, source, value, su, separate):
    if value is None:
        return raw or "—"
    if source == "U" and not separate:
        return raw
    if not su:
        return format(value, ".9g") + ("(0)" if su == 0 else "")
    # A separate SU column or conversion from B requires a new decimal scale.
    # Keep the exact source and the unrounded converted value in the metadata.
    places = 1 - math.floor(math.log10(su))
    if -1 <= places <= 12:
        decimals = max(0, places)
        return f"{value:.{decimals}f}({round(su * 10**decimals)})"
    return f"{value:.9g} ± {su:.4g}"


def _complete_loops(tokens):
    # The compatibility reader ignores the last incomplete row. For this
    # analysis, dropping a site would change a coordination or a probability plot.
    i = 0
    while i < len(tokens):
        if tokens[i].lower() != "loop_":
            i += 1
            continue
        i += 1
        start = i
        while i < len(tokens) and tokens[i].startswith("_"):
            i += 1
        tags = [v.lower() for v in tokens[start:i]]
        first = i
        while i < len(tokens):
            word = tokens[i].lower()
            if word in ("loop_", "stop_") or word.startswith(("_", "data_")):
                break
            i += 1
        if not any(tag.startswith(("_atom_site_", "_space_group_symop_", "_symmetry_equiv_"))
                   for tag in tags):
            continue
        if len(set(tags)) != len(tags):
            raise ValueError("CIF 原子或对称操作表中有重复列名，请先核对列。")
        if (i - first) % len(tags):
            raise ValueError("CIF 原子或对称操作表缺列，请核对每行数据或用 ? 标记缺失项。")


def structure(content):
    from .lattice import basis
    if not isinstance(content, (bytes, bytearray)) or not content or len(content) > 4 * 1024 * 1024:
        raise ValueError("请选择非空且不超过 4 MiB 的 CIF 结构文件。")
    if b"\0" in content:
        raise ValueError("该文件含二进制内容，请导入文本 CIF。")
    for encoding in ("utf-8-sig", "gb18030", "latin1"):
        try:
            text = content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    # DDLm tags use a dot where DDL1 uses an underscore. Normalize tag
    # spelling only. In particular, leave decimal points in values alone.
    text = re.sub(r"(?im)(?<!\S)(_atom_site_aniso|_atom_site|_cell|_space_group_symop|_space_group)\.",
                  r"\1_", text)
    tokens = sl._tokens(text)
    _complete_loops(tokens)
    blocks = sl._blocks(tokens)
    candidates = [block for block in blocks if
                  any(k == "_cell_length_a" for k, _ in block["items"]) and
                  any("_atom_site_fract_x" in tags for tags, _ in block["loops"])]
    if len(candidates) != 1:
        raise ValueError("请仅选择一个含完整晶胞和分数坐标的 CIF 数据块，避免位点错配。")
    block = candidates[0]
    try:
        st = sl.parse_cif(text)
    except (sl.StructureError, ArithmeticError, TypeError, ValueError) as exc:
        raise ValueError("CIF 晶胞、对称操作或分数坐标无法读取，请先检查结构预览。") from exc
    if len(st["sites"]) * len(st["ops"]) > 3000:
        raise ValueError("本次对称展开超过 3000 个位置，请先选择较小的晶胞。")
    _, matrix = basis(st["cell"])
    site_rows = {}
    for fields, rows in block["loops"]:
        if "_atom_site_fract_x" not in fields:
            continue
        for row in rows:
            d = dict(zip(fields, row))
            label = d.get("_atom_site_label", "")
            if label in _UNKNOWN or not label.isprintable() or len(label) > 96:
                raise ValueError("请给每个独立位点填写不超过 96 个字符的原子标签。")
            if label in site_rows:
                raise ValueError(f"位点标签「{label}」重复，无法唯一关联。请先更名。")
            site_rows[label] = d
    if list(site_rows) != [s["label"] for s in st["sites"]]:
        raise ValueError("CIF 中有位点缺少有效分数坐标，请先补全再分析。")
    return st, matrix, block, site_rows, crystal_warnings.messages(st)


def _records(block):
    """Use only the selected data block and explicit site labels."""
    rows = {}
    singles = [(k, v) for k, v in block["items"] if k.startswith(_ANISO)]
    groups = list(block["loops"])
    if singles:
        groups.append(([k for k, _ in singles], [[v for _, v in singles]]))
    for fields, records in groups:
        if not any(tag.startswith((_ANISO + "u_", _ANISO + "b_")) for tag in fields):
            continue
        if len(set(fields)) != len(fields) or _LABEL not in fields:
            raise ValueError("各向异性位移表需要唯一的列名和 _atom_site_aniso_label 标签列。")
        for values in records:
            fields_map = dict(zip(fields, values))
            label = fields_map[_LABEL]
            if label in _UNKNOWN or label in rows:
                raise ValueError("各向异性位移表的位点标签为空或重复，请逐行核对。")
            rows[label] = fields_map
    if not rows:
        raise ValueError("未找到各向异性位移参数。请导入含 Uᵢⱼ 或 Bᵢⱼ 六分量的 CIF。单一 Ueq 不能恢复椭球。")
    return rows


def _tensor_record(label, fields, transformation, warn):
    counts = {kind: sum(fields.get(_ANISO + kind + "_" + key, "") not in _UNKNOWN
                        for key in _COMPONENTS) for kind in ("u", "b")}
    source = "b" if counts["b"] > counts["u"] else "u"
    if not any(counts.values()) and any(k.startswith(_ANISO + "b_") for k in fields):
        source = "b"
    factor = _B_FACTOR if source == "b" else 1.
    values, sigmas, raw_values, raw_su, display = [], [], [], [], []
    for code in _COMPONENTS:
        key = _ANISO + source + "_" + code
        raw = fields.get(key)
        name = f"{label} 的 {source.upper()}{code}"
        value, uncertainty = _value(raw, name)
        separate = fields.get(key + "_su", fields.get(key + "_esd"))
        sigma, sigma_su = _value(separate, name + " 标准不确定度")
        if sigma is not None:
            if sigma < 0 or sigma_su is not None or value is None:
                raise ValueError(f"{name} 的标准不确定度无效，请核对 _su 列。")
            if uncertainty is not None and not math.isclose(sigma, uncertainty, rel_tol=1e-7):
                raise ValueError(f"{name} 的括号与独立列不确定度不一致，请核对原件。")
            uncertainty = sigma
        if value is not None:
            value /= factor
        if uncertainty is not None:
            uncertainty /= factor
        values.append(value)
        sigmas.append(uncertainty)
        raw_values.append(raw)
        raw_su.append(separate)
        display.append(_display(raw, source.upper(), value, uncertainty, sigma is not None))
    record = dict(label=label, source=source.upper(), raw=raw_values, raw_su=raw_su,
                  values=values, su=sigmas, u_cart=None, ueq=None, state="missing")
    if counts["b"] and counts["u"]:
        warn(f"{label} 同时列出 U 与 B，按分量更完整的一组读取，分量数相同优先 U。")
    if source == "b":
        warn("已按 U = B/(8π²) 转换 B 及其标准不确定度，原始值单独保留。")
    if any(v is None for v in values):
        warn(f"{label} 位移分量不全，保留缺失标记，不生成该位点的椭球。")
    else:
        a, b, c, d, e, f = values
        tensor = np.array([[a, d, e], [d, b, f], [e, f, c]])
        u = transformation @ tensor @ transformation.T
        u = (u + u.T) * .5
        eig = np.linalg.eigvalsh(u)
        record.update(u_cart=u.tolist(), ueq=float(np.trace(u) / 3.))
        if eig[0] <= max(1e-12, eig[2] * 1e-10):
            record["state"] = "non_positive"
            warn(f"{label} 的位移张量不是稳定的正定矩阵，不能绘制概率椭球。")
        else:
            record["state"] = "valid"
    return record, display


def _isotropic(fields):
    kind = fields.get("_atom_site_adp_type", fields.get("_atom_site_thermal_displace_type", "")).lower()
    if kind not in ("uiso", "biso"):
        return None
    raw = fields.get("_atom_site_" + kind[0] + "_iso_or_equiv")
    value, _ = _value(raw, "各向同性位移")
    if value and value > 0:
        return value / (_B_FACTOR if kind == "biso" else 1.)
    return None


def tensor_table(st, matrix, block, site_rows, warnings):
    """Read six components in crystal-axis convention, with Cartesian copies."""
    records = _records(block)
    orphaned = set(records).difference(site_rows)
    if orphaned:
        raise ValueError(f"位移标签「{min(orphaned)[:96]}」在分数坐标表中不存在，请先核对两表。")
    direct = matrix.T
    reciprocal_lengths = np.linalg.norm(np.linalg.inv(direct), axis=1)
    transform = direct @ np.diag(reciprocal_lengths)
    result, rows = [], []
    missing = isotropic = 0
    for site in st["sites"]:
        label = site["label"]
        if label in records:
            record, display = _tensor_record(label, records[label], transform, warnings.append)
        else:
            iso = _isotropic(site_rows[label])
            record = dict(label=label, source=None, state="isotropic" if iso else "missing",
                          values=[None] * 6, su=[None] * 6, raw=[None] * 6, raw_su=[None] * 6,
                          u_cart=None, ueq=None, u_iso=iso)
            missing += int(not iso)
            isotropic += int(bool(iso))
            display = ["—"] * 6
        rows.append({"位点": label, **dict(zip(_HEAD, display))})
        result.append(record)
    if missing:
        warnings.append(f"{missing} 个位点未给出各向异性参数。Ueq 不能代替六分量。")
    if isotropic:
        warnings.append(f"{isotropic} 个位点明确标为各向同性，六分量留空。")
    if any(u is not None and s is None for row in result
           for u, s in zip(row["values"], row["su"])):
        warnings.append("未给出标准不确定度的分量按原值列出，不补零。")
    return dict(components=list(_COMPONENTS), unit="Å²", basis="coreCIF Uij",
                cartesian_axes="x ∥ a, z ∥ a × b, y = z × x",
                reciprocal_lengths=reciprocal_lengths.tolist(), transform=transform.tolist(),
                block=block["name"], cell=list(st["cell"]), records=result), rows
