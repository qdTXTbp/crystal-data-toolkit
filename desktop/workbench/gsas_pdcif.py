"""Read selected GSAS-II powder CIF results, never a project or executable.

G2export_CIF.py writes WgtFrac into _pd_phase_mass_% and identifies phases by
_pd_block_id. A human must confirm the scale and the matching refinement run.
"""
import math
import re

import structurelib

from .gsas_reflections import MAX_PHASES, safe_name

_MASS = "_pd_phase_mass_%"
_ID = "_pd_phase_id"
_LINK = "_pd_phase_block_id"
_WAVE = "_diffrn_radiation_wavelength"
_CELL = ("length_a", "length_b", "length_c", "angle_alpha", "angle_beta", "angle_gamma")
_COORDS = ("fract_x", "fract_y", "fract_z", "occupancy")
# GSAS-II ValEsd may write 1.235(3)e4; also accept 1.235e4(3).
_NUMBER = re.compile(r"([+-]?(?:\d+(?:\.\d*)?|\.\d+))(?:\((\d+)\))?"
                     r"(?:[eE]([+-]?\d{1,3})(?:\((\d+)\))?)?", re.ASCII)


def _number(raw, field):
    """Return the stated value and standard uncertainty, preserving absence."""
    match = _NUMBER.fullmatch(raw) if raw and len(raw) <= 64 else None
    if not match:
        raise ValueError(f"pdCIF 的 {field} 缺失或不是有效数字。")
    base, before, exponent, after = match.groups()
    if before and after:
        raise ValueError(f"pdCIF 的 {field} 重复声明标准不确定度。")
    digits = before or after
    power = int(exponent or 0)
    value = float(f"{base}e{power}")
    places = len(base.partition(".")[2])
    sigma = float(f"{digits}e{power - places}") if digits else None
    if not abs(value) <= 1e30 or abs(value) < 1e-100 and any(c in "123456789" for c in base):
        raise ValueError(f"pdCIF 的 {field} 超出数值范围。")
    if digits and (sigma > 1e30 or sigma < 1e-100 and int(digits)):
        raise ValueError(f"pdCIF 的 {field} 标准不确定度超出范围。")
    return value, sigma


def _text(raw, field, limit=120):
    if not raw or raw in (".", "?") or len(raw) > limit or raw.strip() != raw or not raw.isprintable():
        raise ValueError(f"pdCIF 的 {field} 缺失、过长或含非法字符。")
    return raw


def _blocks(content):
    if not 0 < len(content) <= 8 * 1024 * 1024:
        raise ValueError("pdCIF 必须非空且不超过 8 MiB。")
    try:
        text = content.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError:
        raise ValueError("请使用 UTF-8 编码的 GSAS-II 粉末 CIF。") from None
    tokens = structurelib._tokens(text)
    if (not tokens or not tokens[0].lower().startswith("data_") or len(tokens) > 900_000
            or "\0" in text or sum(t.lower().startswith("data_") for t in tokens) > 128):
        raise ValueError("需以 data_ 开始，最多 128 个数据块、90 万个字段值。")
    blocks = structurelib._blocks(tokens)
    # The general structure viewer permits a trailing incomplete loop row.
    # A quantitative exchange cannot silently discard it.
    consumed = 0
    names = set()
    for b in blocks:
        name = _text(b["name"], "data_ 块名", 256)
        if name.casefold() in names:
            raise ValueError("pdCIF 数据块名重复。")
        names.add(name.casefold())
        consumed += 1 + 2 * len(b["items"])
        tags = [tag for tag, _ in b["items"]]
        for keys, rows in b["loops"]:
            if not keys or not rows or len(keys) > 256:
                raise ValueError("pdCIF 循环表为空或列数超过 256。")
            tags.extend(keys)
            consumed += 1 + len(keys) * (len(rows) + 1)
        relevant = [t for t in tags if t.startswith(("_pd_phase_", "_atom_site_", "_cell_",
                                                     "_space_group_name_", "_symmetry_space_group_name_"))
                    or t in ("_pd_block_id", _WAVE)]
        if len(set(relevant)) != len(relevant):
            raise ValueError("pdCIF 同一数据块内的物相、晶胞、位点或波长字段重复。")
        b["items"] = dict(b["items"])
    if consumed != len(tokens):
        raise ValueError("pdCIF 循环表列数不完整或含无法定位的字段。")
    return blocks


def _wavelength(b):
    if any(_WAVE in tags for tags, _ in b["loops"]):
        raise ValueError("pdCIF 仅支持单一恒波长，不能含波长列表。")
    if _WAVE not in b["items"]:
        return None
    value, _ = _number(b["items"][_WAVE], "波长")
    if value <= 0:
        raise ValueError("pdCIF 波长须为正值。")
    return value


def _catalog(content):
    blocks = _blocks(content)
    lookup = {}
    for b in blocks:
        if "_pd_block_id" in b["items"]:
            key = _text(b["items"]["_pd_block_id"], "_pd_block_id", 512)
            if key in lookup:
                raise ValueError("pdCIF 的 _pd_block_id 重复，无法唯一关联物相。")
            lookup[key] = b
    choices = {}
    for b in blocks:
        if _MASS in b["items"] or _ID in b["items"]:
            raise ValueError("pdCIF 相号和质量分数必须同时位于物相循环表中。")
        for tags, rows in b["loops"]:
            if _MASS not in tags and _ID not in tags:
                continue
            if not {_ID, _LINK, _MASS}.issubset(tags) or len(rows) > MAX_PHASES:
                raise ValueError(f"pdCIF 物相表须含相号、关联块 ID 和质量分数，最多 {MAX_PHASES} 相。")
            refs = []
            seen_ids, seen_links = set(), set()
            for row in rows:
                phase_id = _text(row[tags.index(_ID)], "相号")
                link = row[tags.index(_LINK)]
                if phase_id in seen_ids or link in seen_links:
                    raise ValueError("pdCIF 物相表中的相号或关联块 ID 重复。")
                if link not in lookup or lookup[link] is b:
                    raise ValueError("pdCIF 物相表指向缺失的相块或自身。")
                seen_ids.add(phase_id)
                seen_links.add(link)
                refs.append((safe_name(phase_id), lookup[link], row[tags.index(_MASS)]))
            wave = _wavelength(b)
            if wave is None:
                raise ValueError("定量复核要求 pdCIF 的粉末数据块明确单波长。")
            choices[b["name"]] = (wave, refs)
    if not choices:
        singles = [b for b in blocks if "_pd_phase_name" in b["items"]]
        if len(singles) != 1 or any(_LINK in tags for b in blocks for tags, _ in b["loops"]):
            raise ValueError("请使用含完整质量分数表的 pdCIF，或有明确相名的单相结构。")
        phase = singles[0]
        if not any("_atom_site_label" in tags for tags, _ in phase["loops"]):
            raise ValueError("单相结构须含原子位点。")
        # GSAS-II can write one phase in an overall block and each of its
        # powder histograms in a separate block with its own wavelength.
        waves = [b for b in blocks if _WAVE in b["items"] or any(_WAVE in t for t, _ in b["loops"])]
        for b in waves or [phase]:
            choices[b["name"]] = (_wavelength(b), [(None, phase, None)])
    return choices


def preview(content):
    return {"blocks": [dict(block=name, phases=len(refs), wavelength=wave,
                            quantitative=refs[0][2] is not None)
                       for name, (wave, refs) in _catalog(content).items()]}


def _cell(items, phase):
    group = items.get("_space_group_name_h-m_alt", items.get("_symmetry_space_group_name_h-m"))
    phase["空间群"] = safe_name(_text(group, "空间群"))
    values = []
    for tag, key in zip(_CELL, ("a (Å)", "b (Å)", "c (Å)", "α (°)", "β (°)", "γ (°)"), strict=True):
        value, sd = _number(items.get("_cell_" + tag), key)
        values.append(value)
        phase[key] = value
        phase[key + " 标准不确定度"] = sd
    lengths, angles = values[:3], values[3:]
    if (min(lengths) <= 0 or min(angles) <= 0 or max(angles) >= 180
            or 2 * max(angles) >= sum(angles) or sum(angles) >= 360):
        raise ValueError("pdCIF 晶胞边长或角度无法组成有效晶胞。")


def _sites(b, identity, sites):
    loops = [(keys, rows) for keys, rows in b["loops"] if "_atom_site_label" in keys]
    required = {"_atom_site_" + tag for tag in ("label", "type_symbol", *_COORDS)}
    if len(loops) != 1 or not required.issubset(loops[0][0]):
        raise ValueError("pdCIF 每相须含位点标签、元素、分数坐标和占位，且位于同一循环表。")
    tags, rows = loops[0]
    if len(sites) + len(rows) > 3000:
        raise ValueError("每次最多复核 3,000 个原子位点。")
    labels = set()
    for row in rows:
        fields = dict(zip(tags, row, strict=True))
        label = safe_name(_text(fields["_atom_site_label"], "位点"))
        if label in labels:
            raise ValueError("pdCIF 相内位点标签重复。")
        labels.add(label)
        element = safe_name(_text(fields["_atom_site_type_symbol"], "元素", 24))
        site = {**identity, "位点": label, "元素": element}
        for tag, key in zip(_COORDS, ("x", "y", "z", "占位"), strict=True):
            value, sd = _number(fields["_atom_site_" + tag], key)
            site[key] = value
            site[key + " 标准不确定度"] = sd
        if not 0 <= site["占位"] <= 1:
            raise ValueError("pdCIF 原子占位须在 0–1 内，不能自动截断。")
        mult = fields.get("_atom_site_site_symmetry_multiplicity", fields.get("_atom_site_symmetry_multiplicity"))
        if mult is not None and not re.fullmatch(r"[1-9][0-9]{0,5}", mult):
            raise ValueError("pdCIF 位点多重性须为正整数。")
        site["多重性"] = int(mult) if mult else None
        sites.append(site)


def read(content, block, unit, wavelength):
    choices = _catalog(content)
    if not isinstance(block, str) or block not in choices:
        raise ValueError("请重新选择 pdCIF 的精修数据块。")
    wave, refs = choices[block]
    if (type(wavelength) not in (int, float) or not 0 < wavelength < 1e30
            or wave is not None and abs(wavelength - wave) > 5.0000001e-5):
        raise ValueError("pdCIF 波长与当前粉末谱不符，允许偏差 0.00005 Å。")
    quantitative = refs[0][2] is not None
    if quantitative and unit not in ("fraction", "percent"):
        raise ValueError("请核对外部报告并明确选择 0–1 分数或 0–100 百分数。")
    if not quantitative and unit != "none":
        raise ValueError("单相结构无质量分数表，请选择仅复核结构。")
    factor = 100 if unit == "fraction" else 1
    phases, sites, names = [], [], set()
    for phase_id, b, mass in refs:
        items = b["items"]
        name = safe_name(_text(items.get("_pd_phase_name"), "相名"))
        if name in names:
            raise ValueError("pdCIF 中同一谱关联了重名物相。")
        names.add(name)
        if b["name"] != block:
            phase_wave = _wavelength(b)
            if phase_wave is not None and abs(phase_wave - wavelength) > 5.0000001e-5:
                raise ValueError("pdCIF 物相块的波长与当前粉末谱不符。")
        identity = {"相号": phase_id, "相名": name}
        value = sd = None
        if quantitative:
            value, sd = _number(mass, "质量分数")
            value *= factor
            if sd is not None:
                sd *= factor
            if not 0 <= value <= 100:
                raise ValueError("pdCIF 质量分数须在 0–100% 内，请核对所选单位。")
        phase = {**identity, "质量分数 (%)": value, "标准不确定度 (%)": sd,
                 "相数据块": safe_name(b["name"])}
        _cell(items, phase)
        _sites(b, identity, sites)
        phases.append(phase)
    warnings = ["实验性外部结果。须核对同轮精修、仪器条件、模型和收敛性。括号标准不确定度缺失时留空。"
                "位点沿用外部坐标系，未作对称展开或同位点占位总和校验。"]
    if quantitative:
        total = math.fsum(p["质量分数 (%)"] for p in phases)
        if abs(total - 100) > 0.100000001:
            raise ValueError("pdCIF 质量分数合计与 100% 相差超过 0.1 个百分点，请核对单位和缺相。")
        warnings.append(f"外部质量分数合计 {total:.8g}%，未重新归一化。仅代表模型所含相，"
                        "须独立核查内标、非晶组分、择优取向和吸收效应。相号沿用 pdCIF，可能与反射表编号不同。")
    else:
        warnings.append("未报告质量分数，仅复核单相结构。")
    if wave is None:
        warnings.append("单相结构未声明波长，无法独立核对辐射条件。")
    return dict(phases=phases, sites=sites, warnings=warnings)
