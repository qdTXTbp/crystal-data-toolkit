"""Pair independent raw signals on the sample grid. Never use display envelopes."""
from hashlib import sha256
import json
import math
import re

import numpy as np

from . import analysis, gem_windows, large_spectrum, optical_units
from .store import input_record, pack

OP = "beam_correction"
_NAMES = {"sample": "样品", "reference": "参考", "dark": "暗信号"}
_UNITS = {"fraction": "透过率比例 T", "absorbance": "吸光度 A", "subtract": "强度差"}
_NON_RAW = re.compile(
    r"absorbance|transmittance|transmission|reflec|fluorescen|interferogram|kubelka|emission|"
    r"(?<![a-z])(?:abs|od|cd|t|r|percent|fraction|ht voltage|log)(?![a-z])|%|"
    r"吸光|光密度|透射率|透过率|反射率|发射强度|荧光|干涉图|圆二色|归一化|normalized")


def digest(obj):
    return sha256(pack(obj).encode("utf-8")).hexdigest()


def _options(kind, raw):
    if (not isinstance(raw, dict) or raw.get("confirmed") is not True
            or set(raw) - {"mode", "channel", "reference", "dark", "align", "lo", "hi", "confirmed"}):
        raise ValueError("请核对横轴单位、原始信号、参考与采集条件后继续。")
    mode, align = raw.get("mode"), raw.get("align")
    if (kind not in ("ir", "uvvis", "raman") or align not in ("exact", "linear")
            or (kind == "raman" and (mode != "subtract" or "dark" in raw))
            or (kind != "raman" and mode not in ("fraction", "absorbance"))):
        raise ValueError("红外和紫外使用透射校正，拉曼使用参考相减。")
    params = dict(mode=mode, align=align, channel=raw.get("channel"), confirmed=True)
    for key in ("reference", "dark"):
        if key == "dark" and key not in raw:
            continue
        spec = raw.get(key)
        if (not isinstance(spec, dict) or set(spec) != {"asset", "channel"}
                or not isinstance(spec["asset"], str) or not spec["asset"]):
            raise ValueError(f"请选择{_NAMES[key]}原件和通道。")
        params[key] = dict(asset=spec["asset"], channel=spec["channel"])
    if "lo" in raw or "hi" in raw:
        lo, hi = raw.get("lo"), raw.get("hi")
        if not all(type(x) in (int, float) and -1e100 < x < 1e100 for x in (lo, hi)) or lo >= hi:
            raise ValueError("请同时填写有限、递增的实测范围。")
        params.update(lo=float(lo), hi=float(hi))
    return params


def checked_jasco_beam(asset, metadata, channel, role):
    """Only the V-730 R2 sample/reference codes have verified roles here."""
    if (asset["kind"] != "uvvis" or asset["suffix"] not in analysis.jasco.SUFFIXES
            or not asset["content"].startswith(analysis.jasco.MODERN_MAGIC)):
        return None
    header = metadata.get("jws")
    current = analysis.jasco.modern_header(asset["content"], kind="uvvis")
    if not header or any(header.get(k) != current[k] for k in ("instrument", "version", "container", "signals")):
        raise ValueError("JASCO 光束来源与归档文件头不一致，请重新核对原件。")
    if (header["instrument"] != "V-730" or header["version"] != "R2.0.0"
            or header["container"] not in ("SPECMAN", "SPECIRM")):
        return None
    if channel != 0:
        raise ValueError("请核对 V-730 原始单光束通道。")
    code = header["signals"][channel]["code"]
    expected = {9: "reference", 10: "sample"}.get(code)
    if not expected:
        return None
    if expected != role:
        raise ValueError(f"V-730 代码 {code} 为{_NAMES[expected]}光束，不能用作{_NAMES[role]}。"
                         "请从代码 10 的样品光束开始，选择代码 9 的参考光束。")
    return dict(instrument=header["instrument"], container=header["container"],
                version=header["version"], code=code, role=expected)


def _signal(asset, meta, role, channel, label):
    block = meta.get("opus")
    if block:
        source = (block["tag"] >> 2) & 3
        if asset["kind"] == "raman":
            valid = block["unit"] == "RAMAN"
        else:
            valid = block["unit"] == "SINGLE BEAM" and (role, source) in (("sample", 1), ("reference", 2))
        if not valid:
            raise ValueError("请按 OPUS 的样品和参考单通道角色选谱。不能再次校正已换算的谱块。")
    if meta.get("instrument_text") and _NON_RAW.search(optical_units.normalize(meta["instrument_text"]["data_type"])):
        raise ValueError("XYDATA 声明的数据类型不适合原始强度校正。")
    if meta.get("jcamp") and _NON_RAW.search(optical_units.normalize(meta["jcamp"]["data_type"])):
        raise ValueError("JCAMP-DX 数据类型已换算，请选择未经换算的原始强度块。")
    declared = meta.get("conditions", {}).get("intensity_unit")
    instrument = analysis.instrument_signal(asset, channel)
    units = set()
    for raw in (label, declared, instrument):
        signal = optical_units.normalize(raw)
        if not signal:
            continue
        if _NON_RAW.search(signal) or signal == "a":
            raise ValueError(f"{_NAMES[role]}通道已换算或信号类型不适用，请选择原始强度。")
        if re.search(r"(?<![a-z])cps(?![a-z])|counts?\s*/\s*s|计数率", signal):
            units.add("cps")
        elif re.search(r"(?<![a-z])counts?(?![a-z])|计数", signal):
            units.add("counts")
        elif re.search(r"(?<![a-z])(?:a\.?u\.?|arb\.?)(?![a-z])|任意单位|相对强度", signal):
            units.add("a.u.")
        elif re.search(r"(?<![a-z])(?:mv|millivolts?)(?![a-z])|毫伏", signal):
            units.add("mV")
        elif re.search(r"(?<![a-z])(?:v|volts?)(?![a-z])|伏特", signal):
            units.add("V")
    if len(units) > 1:
        raise ValueError("同一通道的原始信号单位声明相互冲突。")
    return next(iter(units), "")


def _channel(asset, meta, channel, cache):
    if type(channel) is not int or not 0 <= channel < len(meta["channels"]):
        raise ValueError("请选择有效的原始强度通道。")
    if meta.get("derivation"):
        raise ValueError("校正输入必须为原谱，请勿将派生谱再次作为原始信号。")
    if asset["id"] not in cache:
        gem_windows.check_axis(asset)
        if asset["suffix"] == ".spc":
            from .instrument_inbox import _check_spc
            _check_spc(asset["content"], asset["kind"])
        axis = optical_units.normalize(meta.get("source_axis"))
        if re.search(r"(?<![a-z])(?:sec|second|seconds|time|temperature|minutes|mass|m/z|ppm|degrees)(?![a-z])"
                     r"|时间|温度|角度|质荷比", axis):
            raise ValueError("横轴不是波长、波数或拉曼位移。")
        if meta.get("large"):
            cache[asset["id"]] = large_spectrum.archived(asset)
        else:
            cache[asset["id"]] = analysis.read_series(asset)
    loaded = cache[asset["id"]]
    if meta.get("large"):
        x, y, label = loaded.select(channel)
    else:
        _, x, signals = loaded
        label, y = signals[channel]
    return np.asarray(x, dtype=float), np.asarray(y, dtype=float), label


def _inputs(db, anchor, params, warnings):
    kind = anchor["kind"]
    assets = {anchor["id"]: anchor}
    profiles, conditions, identities, cache = {}, {}, set(), {}
    readings, sources, proofs = {}, [], {}
    known_units = set()
    for role in _NAMES:
        if role == "dark" and role not in params:
            continue
        spec = dict(asset=anchor["id"], channel=params["channel"]) if role == "sample" else params[role]
        key, channel = spec["asset"], spec["channel"]
        if key not in assets:
            assets[key] = db.asset(anchor["project"], key)
        asset = assets[key]
        if asset["kind"] != kind:
            raise ValueError("样品、参考和暗信号必须属于同一项目和光谱技术。")
        if key not in proofs:
            proofs[key] = input_record(asset)
        meta = json.loads(asset["metadata"])
        x, y, label = _channel(asset, meta, channel, cache)
        quality = meta.get("quality")
        column = quality["channels"][channel]["column"] if quality else channel + 1
        if "spc" in meta:
            column = meta["spc"]["selected"][channel]["index"] + 1
        opus = meta.get("opus", {})
        if "series" in opus:
            column = opus["series"]["selected"][channel]["index"] + 1
        jcamp = meta.get("jcamp", {})
        block = jcamp["id"] if jcamp.get("count", 0) > 1 else opus.get("id", "")
        settings = opus.get("settings", {}).get(role, {}) if kind != "raman" else {}
        for field in ("RES", "APF", "ZFF"):
            value = settings.get(field)
            if value is not None and conditions.setdefault(field, value) != value:
                raise ValueError(f"OPUS 单通道的 {field} 不一致，请核对采集与变换条件。")
        identity = (asset["sha256"], block, column)
        if identity in identities:
            raise ValueError("同一原件的同一实测通道不能兼作样品、参考或暗信号。")
        identities.add(identity)
        beam = checked_jasco_beam(asset, meta, channel, role)
        unit = _signal(asset, meta, role, channel, label)
        if unit:
            known_units.add(unit)
        profile = meta.get("instrument_source", {}).get("profile")
        if profile:
            for k in ("id", "model", "vendor", "software", "firmware"):
                if profiles.setdefault(k, profile[k]) != profile[k]:
                    raise ValueError("输入谱的仪器档案或软件、固件不一致。")
        for k in ("instrument", "integration_s", "laser_nm", "power_mw", "polarization"):
            v = meta.get("conditions", {}).get(k)
            if v is not None and conditions.setdefault(k, v) != v:
                raise ValueError("仪器、积分时间、激光条件或偏振设置不同，请核对输入原件。")
        readings[role] = (x, y, quality, channel)
        sources.append(dict(asset=key, role=role, name=asset["name"], channel=channel, label=label,
                            sha256=asset["sha256"], block=block, column=column, signal_unit=unit,
                            axis=meta.get("source_axis", ""), settings=settings,
                            **({"jasco_beam": beam} if beam else {}),
                            **({"block_format": "JCAMP-DX"} if jcamp else {})))
    if kind != "raman" and any(s["block"] and not s.get("block_format") for s in sources):
        if any(not {"RES", "APF", "ZFF"}.issubset(s["settings"]) for s in sources[:2]):
            warnings.append("OPUS 单通道的分辨率、切趾或补零设置不全，请与方法记录核对。")
    if len(known_units) > 1:
        raise ValueError("各通道的信号单位不同，不能直接相减或相除。")
    if any(not s["signal_unit"] for s in sources):
        warnings.append("部分原始强度单位未明确识别，计算依据本次人工量纲确认。")
    if any(not p["conditions"].get("instrument") or not p["conditions"].get("integration_s")
           for p in proofs.values()):
        warnings.append("仪器或积分时间信息不全，请核对增益、积分时间和背景采集条件。")
    return readings, sources, list(proofs.values())


def _aligned(readings, params):
    sx = readings["sample"][0]
    lo, hi = params.get("lo", sx[0]), params.get("hi", sx[-1])
    if lo < sx[0] or hi > sx[-1]:
        raise ValueError("范围超出样品原谱，请核对实测边界。")
    x = sx[sx.searchsorted(lo):sx.searchsorted(hi, side="right")]
    if not 3 <= len(x) <= analysis.MAX_POINTS:
        raise ValueError("请将校正区间限定为 3–150,000 个样品实测点。")
    values = {}
    interpolated = np.zeros(len(x), dtype=bool)
    for role, (grid, raw, quality, channel) in readings.items():
        if grid[0] > x[0] or grid[-1] < x[-1]:
            raise ValueError(f"{_NAMES[role]}未覆盖样品网格，请缩小区间，不能外推。")
        left = grid.searchsorted(x[0], side="right") - 1
        right = grid.searchsorted(x[-1])
        if gem_windows.affected(quality, channel, grid[left], grid[right]):
            raise ValueError(f"{_NAMES[role]}输入含掩蔽或补值点，请更换实测数据或调整区间。")
        gx, gy = grid[left:right+1], raw[left:right+1]
        if not np.all(np.isfinite(gy)) or np.max(np.abs(gy)) > 1e100:
            raise ValueError("原始强度异常，无法安全计算。")
        if np.array_equal(gx, x):
            values[role] = gy
        elif params["align"] == "exact":
            raise ValueError("实测网格不一致。请核对横轴后明确选择线性插值，或另选参考谱。")
        else:
            interpolated |= gx[np.searchsorted(gx, x)] != x
            values[role] = np.interp(x, gx, gy)
    if any(not np.isfinite(v).all() for v in values.values()):
        raise ValueError("参考对齐产生无效强度，请核对横轴与数据量级。")
    return x, values, interpolated


def _correct(y, mode):
    sample, reference = y["sample"], y["reference"]
    if mode == "subtract":
        return (sample - reference).tolist(), [""] * len(sample)
    dark = y.get("dark", 0.0)
    numerator, denominator = sample - dark, reference - dark
    reasons = np.full(len(sample), "", dtype=object)
    reasons[numerator > denominator] = "透过率大于 1"
    reasons[numerator <= 0] = "样品扣暗后非正"
    reasons[denominator <= 0] = "参考扣暗后非正"
    out = np.full(len(sample), np.nan)
    with np.errstate(all="ignore"):
        np.divide(numerator, denominator, out=out, where=reasons == "")
        reasons[(reasons == "") & ~(out > 0)] = "透过率低于数值范围"
        if mode == "absorbance":
            out = -np.log10(out)
    return [float(v) if reason == "" else None for v, reason in zip(out, reasons)], reasons.tolist()


def calculate(db, anchor, options):
    params = _options(anchor["kind"], options)
    warnings = ["实验性校正，仅使用归档通道。请确认输入未经过重复背景扣除。"]
    readings, sources, inputs = _inputs(db, anchor, params, warnings)
    x, y, changed = _aligned(readings, params)
    mode = params["mode"]
    values, reasons = _correct(y, mode)
    valid = [v for v in values if v is not None]
    invalid = len(x) - len(valid)
    if invalid:
        warnings.append(f"{invalid} 点不满足透射条件，保留诊断，不补值、不截断，不能生成派生谱。")
    if "dark" not in y and mode != "subtract":
        warnings.append("未提供暗信号，本次以零作为暗背景。")
    if params["align"] == "linear":
        warnings.append("参考或暗信号按样品网格对齐。插值不会增加仪器实际分辨率。")
    unit = _UNITS[mode]
    if mode == "subtract" and sources[0]["signal_unit"]:
        unit = sources[0]["signal_unit"]
    points = dict(x=x.tolist(), sample=y["sample"].tolist(), reference=y["reference"].tolist(),
                  dark=y["dark"].tolist() if "dark" in y else None, value=values, reason=reasons,
                  interpolated=changed.tolist())
    examples = {0, len(x)//2, len(x)-1}
    for i, reason in enumerate(reasons):
        if len(examples) >= 12:
            break
        if reason:
            examples.add(i)
    sample_rows = [{k: arr[i] if arr is not None else None for k, arr in points.items()} for i in sorted(examples)]
    info = dict(kind=anchor["kind"], axis=analysis.AXIS[anchor["kind"]], mode=mode, unit=unit,
                align=params["align"], lo=float(x[0]), hi=float(x[-1]), sources=sources,
                can_derive=not invalid, examples=sample_rows, parameters_sha256=digest(params))
    stats = dict(points=len(x), invalid=invalid, interpolated=int(changed.sum()),
                 min=min(valid, default=None), max=max(valid, default=None))
    summary = f"{_UNITS[mode]} · {len(x)} 点 · 有效 {len(valid)} 点 · 插值 {stats['interpolated']} 点"
    data = dict(summary=summary, axis=info["axis"], axes={"xReverse": anchor["kind"] == "ir"},
                warnings=warnings, rows=[stats], beam_correction=info, beam_points=points)
    return params, data, inputs
