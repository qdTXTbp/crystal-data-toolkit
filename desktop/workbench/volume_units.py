"""Reject conflicting coordinate, channel and validity labels before grid allocation."""
from __future__ import annotations

import re
from unicodedata import normalize


def _key(name):
    return normalize("NFKC", name).lower().replace("μ", "u").replace("−", "-")


def _token(s, pattern):
    return re.search(r"(?<![a-z])(?:" + pattern + r")(?![a-z])", s)


def _units(s):
    aliases = {"um": r"um|micromet(?:er|re)s?|microns?|微米",
               "mm": r"mm|millimet(?:er|re)s?|毫米",
               "nm": r"nm|nanomet(?:er|re)s?|纳米",
               "other": r"cm|m|pm|km|å|angstroms?|埃|(?<![微毫厘纳])米|厘米|像素|px|pixels?|ev|[kmgt]?hz|°|角度"}
    return {unit for unit, pattern in aliases.items() if _token(s, pattern)}


def _inverse(s):
    return re.search(r"1\s*/|\^?\s*-\s*1\b|倒易|倒埃|r\.?\s*l\.?\s*u\.?|波数|频率|能量|raman|wavenumber", s)


def axes(names, spectral, unit):
    for axis, label in zip("xyz" if spectral else "hkl", names, strict=True):
        s = _key(label)
        explicit = re.match(r"(?:δ\s*)?([xyz]|[hkl])(?=$|[^a-z])", s)
        if explicit and explicit[1] in ("xyz" if spectral else "hkl") and explicit[1] != axis:
            raise ValueError(f"“{label}”与所选 {axis} 轴不一致，请核对各方向。")
        units = _units(s)
        if spectral:
            if (units and units != {unit}) or _inverse(s):
                raise ValueError(f"“{label}”与空间单位不一致。请先统一三个方向的单位。")
        elif units or re.search(r"1\s*/|\^?\s*-\s*1\b|2\s*-?\s*(?:θ|theta)|倒埃|波数", s):
            raise ValueError("倒易体输入要求 h、k、l 为倒易晶格单位 r.l.u.，请先转换坐标。")


def wavelength(name):
    s = _key(name)
    if (_units(s) - {"nm"}) or _inverse(s):
        raise ValueError("光谱体要求波长轴为 nm。")


def intensity(name, unit):
    s = _key(name)
    if _token(s, r"cps|counts?\s*rate|counts?\s*(?:/|per)\s*s(?:ec(?:ond)?s?)?|s\s*\^?\s*-\s*1|计数率|计数/秒|次/秒"):
        actual = "cps"
    elif _token(s, r"a\.?\s*u\.?|arb\.?(?:\s*units?)?|relative|相对强度|任意单位"):
        actual = "relative"
    elif _token(s, r"counts?|计数"):
        actual = "counts"
    elif _units(s) or _token(s, r"absorbance|transmittance|吸光度|透过率|反射率|[numk]?w|[numk]?j|%"):
        actual = "other"
    else:
        return
    if actual != unit:
        raise ValueError(f"“{name}”与所选强度单位不一致，请核对计数、计数率或相对强度。")


def mask(headers, chosen):
    if chosen and chosen not in headers:
        raise ValueError("找不到指定的掩码列。")
    for name in headers:
        key = re.sub(r"[\s_-]", "", _key(name))
        if re.fullmatch(r"(?:mask(?:ed|flag)?|excluded?|badpixel|掩码列?|掩膜列?|(?:是否)?(?:屏蔽|排除))(?:\(.*\)|\[.*\])?", key):
            if name != chosen:
                raise ValueError(f"检测到“{name}”，请指定掩码列，并确认 1 表示排除、0 表示保留。")
        if re.fullmatch(r"valid(?:ity|flag)?|isvalid|有效标志|是否有效", key):
            raise ValueError(f"“{name}”可能是有效标志，请先转换成 1 表示排除、0 表示保留的掩码列。")
