"""Adapters from project data to the existing calculation engine."""

import csv
from itertools import islice
from core import curve_import, jasco
from . import instruments, gsas_std, opus, opus_series, jws_metadata, spc, jcamp, crystal_warnings
import math
import re
import struct
from pathlib import Path
from tempfile import TemporaryDirectory

import html3d
import jws2csv as legacy
import speclib
import structurelib
import xrdlib

KINDS = {
    "gem": "宝石观察", "uvvis": "UV–Vis–NIR", "raman": "拉曼", "ir": "红外", "xrd": "粉末 XRD",
    "structure": "晶体结构", "table": "数据表", "gsas_cif": "GSAS-II 精修交换 CIF",
}
TEXT = curve_import.TEXT
BINARY = jasco.SUFFIXES | {".spc", ".jdx", ".dx"}
SPECTRUM = BINARY | {".xlsx"}
PARSERS = (("text","分隔文本",TEXT,instruments.text),
           ("spectra","仪器光谱",BINARY,instruments.spectrum),
           ("opus","Bruker OPUS · 逐文件选谱（含 1–6 位数字后缀）",opus.SUFFIXES,opus.read),
           ("gsas_std","粉末 XRD · 单 BANK GSAS CONST STD",gsas_std.SUFFIXES,gsas_std.read),
           ("excel","单工作表 · 数值曲线",{".xlsx"},instruments.workbook))
STRUCTURE = {".cif", ".cif2"}
AXIS = {"uvvis": "波长 (nm)", "raman": "拉曼位移 (cm⁻¹)", "ir": "波数 (cm⁻¹)", "xrd": "2θ (°)"}
MAX_POINTS = 150_000
MAX_CHANNELS = 32


def tabular(content, suffix):
    # Avoid materializing millions of rows just to read a header or preview.
    # Validate the whole file before choosing the encoding, including a possible
    # GB18030 character after the first non-ASCII segment.
    import io
    import codecs
    from itertools import chain
    for encoding in ("utf-8-sig", "gb18030"):
        decoder = codecs.getincrementaldecoder(encoding)()
        try:
            for start in range(0, len(content), 65536):
                decoder.decode(content[start:start+65536])
            decoder.decode(b"", final=True)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("文本编码无法识别，请另存为 UTF-8。")
    def lines():
        with io.TextIOWrapper(io.BytesIO(content), encoding=encoding, newline="") as stream:
            for line in stream:
                if line.strip() and not line.lstrip().startswith(("#", "//")):
                    yield line.rstrip("\r\n")
    remainder = lines()
    head = list(islice(remainder, 20))
    if not head:
        raise ValueError("文件中没有数据。")
    rows = chain(head, remainder)
    if any(char in head[0] for char in ",;\t") or suffix == ".csv":
        try:
            dialect = csv.Sniffer().sniff("\n".join(head), delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        return csv.reader(rows, dialect, strict=True)
    return (line.split() for line in rows)


def finite(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("数值必须有限。")
    return number


def validate_axis(kind,title,column):
    label = title.casefold()
    angle = any(word in label for word in ("2θ", "2theta", "2-theta", "2 theta", "°"))
    wave = any(word in label for word in ("cm-1", "cm⁻¹", "cm^-1", "拉曼", "raman", "波数"))
    wave = wave or bool(re.search(r"(?<!\d)1\s*/\s*cm\b|\bwavenumbers?\b", label))
    wavelength = "nm" in label or bool(re.search(r"\bnanomet(?:er|re)s?\b|纳米", label))
    if ((wavelength and kind != "uvvis") or (kind in ("xrd","uvvis") and wave) or (kind != "xrd" and angle)
            or (kind == "ir" and ("raman" in label or "拉曼" in label))):
        raise curve_import.CurveError("unit", 1, column,
                                      "表头与所选物理量冲突，请检查数据类型和单位。")


def validate_instrument(info, kind):
    datatype = re.sub(r"[\s_-]", "", info["data_type"].upper())
    for expected, prefixes in (("raman", ("RAMAN",)), ("ir", ("INFRARED", "IRSPECTRUM", "FTIR", "FT/IR")),
                               ("uvvis", ("UV", "VISIBLESPECTRUM", "ULTRAVIOLET")),
                               ("xrd", ("XRD", "XRAYDIFFRACTION"))):
        if datatype.startswith(prefixes) and expected != kind:
            raise ValueError("原件声明的测量技术与所选类型不符。")
    if any(tag in datatype for tag in ("INTERFEROGRAM", "NMR", "MASSSPECTRUM", "CHROMATOGRAM")):
        raise ValueError("此数据类型不能直接用作所选光谱。")
    unit = info["axis"]
    validate_axis(kind, unit, 1)
    key = re.sub(r"[\s_]", "", unit.casefold())
    accepted = {
        "xrd": {"deg", "degrees", "degree", "°", "2theta", "2θ", "2-theta", "2theta(deg)", "2θ(°)", "2theta(degrees)"},
        "uvvis": {"nm", "nanometer", "nanometers", "nanometre", "nanometres", "纳米"},
        "ir": {"1/cm", "cm-1", "cm^-1", "cm⁻¹", "wavenumber", "wavenumbers", "波数"},
    }
    accepted["raman"] = accepted["ir"] | {"ramanshift", "ramanshift(cm-1)", "ramanshift(cm⁻¹)", "拉曼位移"}
    if key and key not in accepted[kind]:
        raise ValueError(f"无法按 {AXIS[kind]} 解释该横轴，请先转换坐标与单位。")


def parse_curve(content, mapping=None):
    return curve_import.parse(content, mapping=mapping, max_points=MAX_POINTS,
                              max_channels=MAX_CHANNELS)


def numeric_table(content, suffix):
    return parse_curve(content).values()


def with_file(asset, parser):
    with TemporaryDirectory() as directory:
        path = Path(directory) / ("input" + asset["suffix"])
        path.write_bytes(asset["content"])
        return parser(str(path))


def read_series(asset, curve=None):
    read = instruments.reader(asset["suffix"])
    return normalize_series(asset["kind"], *read(asset,curve))


def instrument_axis(asset):
    """Recover a JCAMP axis even if an older project stored a generic label."""
    if "content" in asset.keys() and opus.is_opus(asset["suffix"]):
        return opus.selected(asset)["axis"]
    if "content" in asset.keys() and asset["suffix"].lower() in (".dx", ".jdx"):
        return jcamp.fields(asset).get("XUNITS", "")
    return ""


def text_signal(meta, channel):
    """Resolve a selected channel back to its physical column before reading its unit."""
    info = meta.get("instrument_text")
    if not info:
        return ""
    selected = meta["quality"]["channels"]
    if not 0 <= channel < len(selected):
        return ""
    col = selected[channel]["column"]
    if not 2 <= col <= len(info["signals"])+1:
        raise ValueError("仪器文本信号与原始列不匹配。")
    return info["signals"][col-2]


def instrument_signal(asset, channel):
    """Explicit instrument signal for a zero-based channel, never inferred from values."""
    if type(channel) is not int or channel < 0 or "content" not in asset.keys():
        return ""
    suffix = asset["suffix"].lower()
    content = asset["content"] or b""
    if suffix in TEXT and "metadata" in asset.keys() and asset["metadata"]:
        import json
        return text_signal(json.loads(asset["metadata"]), channel)
    if opus.is_opus(suffix):
        block = opus.selected(asset)
        count = len(block["series"]["selected"]) if "series" in block else 1
        return block["unit"] if channel < count else ""
    if suffix in jasco.SUFFIXES and (suffix == ".jrs" or content.startswith(jasco.MODERN_MAGIC)):
        if channel:
            return ""
        return jasco.modern_header(content, kind=asset["kind"])["signals"][0]["signal"]
    if suffix == ".jws" and channel < 3:
        # DataInfo carries up to three channel type codes. Do not decode a
        # second copy of the Y-Data stream just to recover a multichannel label.
        try:
            cf = legacy.CompoundFile(content)
            entry = next((e for e in cf.children(cf.root)
                          if e.obj_type == 2 and e.name == "DataInfo"), None)
            if entry is None:
                return ""
            info = cf.read_stream(entry)
            if len(info) < 56 + 4 * channel or channel >= struct.unpack_from("<I", info, 12)[0]:
                return ""
            code = struct.unpack_from("<I", info, 52 + 4 * channel)[0]
            return jasco.signal(struct.unpack_from("<I", info, 48)[0], code)
        except (legacy.JwsError, struct.error, IndexError, OverflowError):
            return ""
    if suffix == ".spc" and len(content) >= 544 and content[1] == 0x4B:
        mapping = asset["mapping"] if "mapping" in asset.keys() else None
        indices = mapping.get("spc_indices") if isinstance(mapping, dict) else [0]
        if isinstance(indices, list) and channel < len(indices):
            return spc.signal(content)
    if channel == 0 and suffix in (".dx", ".jdx"):
        return jcamp.fields(asset).get("YUNITS", "")
    return ""


def normalize_series(kind,label,xs,channels):
    if not 3 <= len(xs) <= MAX_POINTS or not 1 <= len(channels) <= MAX_CHANNELS:
        raise ValueError("曲线需有 3–150,000 个采样点及 1–32 个强度通道。")
    if any(len(ys) != len(xs) for _, ys in channels):
        raise ValueError("横坐标与强度通道长度不一致。")
    if not all(math.isfinite(x) for x in xs) or any(
        not all(math.isfinite(y) for y in ys) for _, ys in channels
    ):
        raise ValueError("曲线含非有限数值。")
    if xs[0] > xs[-1]:
        xs = xs[::-1]
        channels = [(name, ys[::-1]) for name, ys in channels]
    if any(right <= left for left, right in zip(xs, xs[1:])):
        raise ValueError("横坐标必须严格递增或递减，且不能重复。若是索引或峰表，请按数据表导入。")
    if kind == "uvvis" and xs[0] <= 0:
        raise ValueError("光谱波长应大于零。")
    if kind == "xrd" and not 0 <= xs[0] < xs[-1] <= 180:
        raise ValueError("粉末 XRD 请导入第一列为 2θ（度）、范围在 0–180° 内的曲线。")
    return label, xs, channels


def read_structure(asset):
    if len(asset["content"]) > 4 * 1024 * 1024:
        raise ValueError("当前结构引擎支持最多 4 MiB 的 CIF 文件。")
    structure = with_file(asset, structurelib.parse_structure)
    if not structure.get("sites"):
        raise ValueError("CIF 没有可读的原子位点。")
    if len(structure["sites"]) * max(1, len(structure.get("ops", []))) > 3000:
        raise ValueError("晶胞对称展开规模过大，请导入较小的晶胞。")
    return structure


def effective_mapping(meta):
    """Compare parsed column identities independently of how the user selected them."""
    quality = meta.get("quality")
    if not quality:
        return meta.get("mapping")
    return dict(header=quality["header"], x_column=quality["x_column"],
                y_columns=[channel["column"] for channel in quality["channels"]],
                **{key:quality[key] for key in ("error_columns","note_columns") if quality.get(key)},
                missing_policy=quality.get("missing_policy", "reject"))


def inspect(asset):
    kind, suffix = asset["kind"], asset["suffix"]
    if kind == "gem" and suffix == ".json":
        import json
        observation = json.loads(asset["content"])
        return {"observation":observation["fields"], "has_photo":bool(observation.get("photo"))}
    if kind == "gsas_cif":
        if suffix != ".cif":
            raise ValueError("请导入 GSAS-II 导出的精修交换 .cif。")
        from .gsas_pdcif import preview as blocks
        return blocks(asset["content"])
    if kind == "table" and suffix == ".xlsx":
        from . import excel_tables
        return excel_tables.inspect(asset)
    if kind == "structure" and suffix in STRUCTURE:
        st = read_structure(asset)
        formula = str(st.get("formula_sum") or "").strip()
        return {"cell": st["cell"], "sites": len(st["sites"]), "space_group": st["sg_name"],
                **({"formula_sum": formula} if formula not in ("", ".", "?") else {}),
                **crystal_warnings.fields(st)}
    if kind == "table" and suffix in TEXT:
        out = table_preview(asset)
        if (asset.get("mapping") or {}).get("table") is not None:
            out["mapping"] = asset["mapping"]
        return out
    if suffix in jcamp.SUFFIXES:
        block, (axis, xs, series) = jcamp.inspect_selection(asset)
        return dict(quality=None, mapping=asset.get("mapping"), source_axis=axis, axis=AXIS[kind],
                    range=[min(xs[0], xs[-1]), max(xs[0], xs[-1])], points=len(xs),
                    channels=[key for key, _ in series], jcamp=block, warnings=block["warnings"])
    if suffix == ".spc":
        spc.check_kind(asset["content"], kind)
        reader = spc.Reader(asset["content"])
        series, selected = reader.series(asset.get("mapping"))
        label, xs, channels = normalize_series(kind, *series)
        details = reader.preview()
        del details["traces"]
        mapping = {"spc_indices": [t["index"] for t in selected]} if reader.count > 1 else None
        return dict(quality=None, mapping=mapping, source_axis=label, axis=AXIS[kind],
                    range=[xs[0], xs[-1]], points=len(xs), channels=[s[0] for s in channels],
                    spc=dict(details, selected=selected))
    if opus.is_opus(suffix):
        block, arrays = opus.inspect_selection(asset)
        if history := opus.file_history(asset["content"]):
            block.update(history=history, warnings=opus.opus_history.warnings(history))
        label, xs, series = normalize_series(kind, *arrays)
        return dict(quality=None, mapping=asset["mapping"], source_axis=label, axis=AXIS[kind],
                    range=[xs[0], xs[-1]], points=len(xs), channels=[name for name, _ in series],
                    opus=block)
    if kind in AXIS and (suffix in TEXT | SPECTRUM or (kind == "xrd" and suffix in gsas_std.SUFFIXES)):
        if suffix in TEXT:
            from .large_spectrum import read
            large = read(asset["content"], kind, asset.get("mapping"))
            if large:
                return large.metadata(asset.get("mapping"))
        extra = {}
        if suffix in jasco.SUFFIXES:
            extra["jws"] = jws_metadata.inspect(asset["content"], kind, MAX_CHANNELS, MAX_POINTS, suffix)
        curve = parse_curve(asset["content"], asset.get("mapping")) if suffix in TEXT else None
        label, xs, series = read_series(asset, curve)
        label = instrument_axis(asset) or label
        if curve and curve.instrument_text:
            label = curve.instrument_text["axis"]
            extra.update(instrument_text=curve.instrument_text, warnings=curve.instrument_text["warnings"])
        if suffix==".xlsx":
            validate_axis(kind,label,1)
        return {**extra, "quality": curve.metadata() if curve else None,
                "mapping": asset.get("mapping"), "source_axis": label, "axis": AXIS[kind],
                "range": [xs[0], xs[-1]], "points": len(xs),
                "channels": [str(name) for name, _ in series]}
    raise ValueError(f"文件格式 {suffix or '（无扩展名）'} 与所选数据类型不匹配。")


def table_rows(asset):
    if asset.get("kind") == "table" and (asset.get("mapping") or {}).get("table") is not None:
        return (row for _, row in curve_import.records(asset["content"]))
    if asset.get("suffix") == ".xlsx" and asset.get("kind") == "table":
        from .excel_tables import extract
        return iter(extract(asset)[0])
    return tabular(asset["content"], asset["suffix"])


def table_preview(asset):
    if asset.get("suffix") == ".xlsx":
        from .excel_tables import inspect as inspect_sheet
        details = inspect_sheet(asset)
        return {k: details[k] for k in ("rows", "truncated")}
    rows = list(islice(table_rows(asset), 101))
    return {"rows": [row[:64] for row in rows[:100]], "truncated": len(rows) > 100 or
            any(len(row) > 64 for row in rows)}


def display_series(xs, ys, label):
    if len(xs) <= 3000:
        return {"label": label, "x": xs, "y": ys}
    width = math.ceil(len(xs) / 1499)
    indices = [0, len(xs) - 1]
    for start in range(0, len(xs), width):
        chunk = range(start, min(start + width, len(xs)))
        indices.extend((min(chunk, key=ys.__getitem__), max(chunk, key=ys.__getitem__)))
    indices = sorted(set(indices))
    return {"label": label, "x": [xs[i] for i in indices], "y": [ys[i] for i in indices]}


def result_series(xs, ys, label):
    """Keep lightweight display coordinates and the exact grid for result exports."""
    curve = display_series(xs, ys, label)
    if len(curve["x"]) != len(xs):
        curve["native"] = {"x": xs, "y": ys}
        curve["native_points"] = len(xs)
    return curve


def number(options, key, default, lo, hi):
    value = finite(options.get(key, default))
    if not lo <= value <= hi:
        raise ValueError(f"{key} 的有效范围为 {lo}–{hi}。")
    return value


def whole(options, key, default, lo, hi):
    value = number(options, key, default, lo, hi)
    if value != int(value):
        raise ValueError(f"{key} 必须是整数。")
    return int(value)


def selected_series(asset, options, curve=None):
    _, xs, series = read_series(asset, curve)
    channel = whole(options, "channel", 0, 0, len(series) - 1)
    name, ys = series[channel]
    return xs, ys, name, channel


def preview(asset, options):
    if asset["kind"] == "gsas_cif":
        info = inspect(asset)
        return dict(rows=[["数据块", "物相数", "λ (Å)"]] +
                    [[b["block"], str(b["phases"]), str(b.get("wavelength") or "—")] for b in info["blocks"]],
                    truncated=False)
    if asset["kind"] == "table":
        return table_preview(asset)
    if asset["kind"] == "structure":
        st = read_structure(asset)
        model = structurelib.build_model(st, max_images=0)
        payload = html3d.from_crystal(model)
        return html3d.build_html(payload, title="晶体结构")
    xs, ys, name, _ = selected_series(asset, options)
    return {"axis": AXIS[asset["kind"]], "series": [display_series(xs, ys, name)]}


def peak_result(asset, options, curve, xs, ys, channel, axis):
    default_distance = 0.15 if asset["kind"] == "xrd" else 12.0
    distance = number(options, "distance", min(default_distance, xs[-1] - xs[0]), 0, xs[-1] - xs[0])
    threshold = number(options, "threshold", 7, 0, 100)
    baseline = options.get("baseline", "none")
    baseline_functions = {"linear": legacy._baseline_linear, "asls": speclib.asls_baseline,
                          "snip": xrdlib.snip_background}
    if baseline != "none" and baseline not in baseline_functions:
        raise ValueError("基线方法不可用。")
    processed = ys
    if baseline != "none":
        if baseline == "asls" and len(ys) < 5:
            raise ValueError("AsLS 基线至少需要 5 个采样点。")
        if baseline == "snip" and len(ys) < 8:
            raise ValueError("SNIP 基线至少需要 8 个采样点。")
        values = baseline_functions[baseline](ys)
        processed = [value - base for value, base in zip(ys, values)]
    plot = {"peak_min_dist": distance, "peak_thresh_pct": threshold}
    found = legacy.analyze_peaks(xs, processed, plot, processed=True)
    curves = [result_series(xs, ys, "原始")]
    if baseline != "none":
        curves.append(result_series(xs, processed, "扣背景后"))
    import bisect
    scale = max(map(abs, processed), default=0)
    rows, unresolved = [], []
    for index, peak in enumerate(sorted(found, key=lambda v: v["x"]), 1):
        pos = bisect.bisect_left(xs, peak["x"])
        pos = min(range(max(0, pos-1), min(len(xs), pos+1)), key=lambda i: abs(xs[i]-peak["x"]))
        half = (processed[pos] + peak["base"]) / 2
        if 0 < pos < len(xs)-1 and max(processed[pos-1], processed[pos+1]) <= half < processed[pos]:
            unresolved.append(index)
        rows.append(dict(peak_id=index, x=peak["x"], raw_y=ys[pos], y=processed[pos],
                         fwhm=peak.get("fwhm"), prominence=peak["prominence"],
                         normalized_y=processed[pos] / scale if scale else None))
        if curve and curve.auxiliary:
            source = len(xs)-1-pos if curve.xs[0] > curve.xs[-1] else pos
            error = curve.error_columns.get(str(curve.ys[channel]+1))
            if error:
                rows[-1]["raw_y_error"] = curve.auxiliary[error][source]
            for col in curve.note_columns:
                rows[-1][f"备注列{col}"] = curve.auxiliary[col][source]
    warning = {}
    if unresolved:
        ids = "、".join(map(str, unresolved[:12]))
        warning["warnings"] = [f"共 {len(unresolved)} 个峰仅有单点高于半高线（峰号 {ids}）。"
                               "可能是尖峰或采样不足，请核对原谱，勿直接使用峰宽或鉴定物相。"]
    return {"channel": channel, "baseline": baseline, "distance": distance, "threshold": threshold}, {
        "axis": axis, "series": curves, "rows": rows, **warning,
        "normalization": {"divisor": scale, "method": "全谱处理强度的最大绝对值"},
        "summary": f"检出 {len(rows)} 个峰 · 归一化按全谱处理强度的最大绝对值计算"}


BASELINES = {"none":"原始谱", "linear":"线性基线", "asls":"AsLS", "snip":"SNIP"}


def baseline_comparison(asset, options, curve, xs, ys, channel, axis):
    from . import spectral_views
    rows, series, warnings, counts = [], [], [], {}
    params = {}
    if min(ys) < 0 and len(ys) >= 8:
        warnings.append("SNIP 估计背景时按零处理负值，扣除时仍使用原始强度。")
    for key, label in BASELINES.items():
        if key == "snip" and len(xs) < 8:
            warnings.append("采样点不足 8 个，已跳过 SNIP。")
            continue
        if key == "asls" and len(xs) < 5:
            warnings.append("采样点不足 5 个，已跳过 AsLS。")
            continue
        settings, data = peak_result(asset, dict(options, baseline=key), curve, xs, ys, channel, axis)
        params = {k:v for k,v in settings.items() if k != "baseline"}
        line = data["series"][-1]
        line.update(label=label, sample=label, number=len(series)+1, style=spectral_views.symbol(len(series)))
        series.append(line)
        counts[key] = len(data["rows"])
        warnings.extend(f"{label} · {message}" for message in data.get("warnings", []))
        for peak in data["rows"]:
            rows.append({"基线":label, **peak})
    summary = " · ".join(f"{BASELINES[k]} {n} 峰" for k,n in counts.items())
    return params, dict(axis=axis, series=series, rows=rows, baseline_counts=counts,
                        warnings=warnings, facets=False, comparison=True,
                        ylabel="强度", spectral_view=spectral_views.layout(series, {}),
                        summary=summary+"。峰号按方法独立编号，归一化以各自全谱最大绝对强度为分母。")


def fit_window(xs, options):
    """Shared closed interval for the interactive seed editor and the solver."""
    from bisect import bisect_left, bisect_right
    lo = number(options, "lo", xs[0], xs[0], xs[-1])
    hi = number(options, "hi", xs[-1], xs[0], xs[-1])
    start, stop = bisect_left(xs, lo), bisect_right(xs, hi)
    if hi <= lo or stop - start < 10:
        raise ValueError("请选择至少含 10 个采样点的拟合区间。")
    if stop - start > 5000:
        raise ValueError("请缩小拟合区间至最多 5,000 个采样点。")
    return lo, hi, start, stop


def spectrum_operation(asset, operation, options, prepared=None, *, db=None):
    curve = None
    if prepared is None and operation in ("peaks", "baselines") and asset["suffix"] in TEXT:
        curve = parse_curve(asset["content"], asset.get("mapping"))
    xs, ys, name, channel = prepared if prepared is not None else selected_series(asset, options, curve)
    axis = AXIS[asset["kind"]]
    if operation == "absorption":
        from .gemology import absorbance
        unit = options.get("unit")
        from .optical_units import check_measurement
        check_measurement(asset, channel, name, unit, db)
        values = absorbance(ys, unit)
        return {"channel":channel,"unit":unit}, {
            "axis":axis,"ylabel":"吸光度 A","summary":f"{name} · 吸光度 · {len(xs)} 点",
            "series":[display_series(xs,values,"吸光度")],
            "rows":[{"x":x,"input":v,"absorbance":a} for x,v,a in zip(xs,ys,values)]}
    if operation == "peaks":
        return peak_result(asset, options, curve, xs, ys, channel, axis)
    if operation == "baselines":
        return baseline_comparison(asset, options, curve, xs, ys, channel, axis)
    if operation == "fit":
        lo, hi, _, _ = fit_window(xs, options)
        max_peaks = whole(options, "max_peaks", 4, 1, 8)
        distance = number(options, "distance", min(0.15 if asset["kind"] == "xrd" else 12.0, hi-lo), 0, hi-lo)
        threshold = number(options, "threshold", 7, 0, 100)
        shape = options.get("shape", "pseudo_voigt")
        background = options.get("background", "const")
        eta = {"gaussian": 0.0, "lorentzian": 1.0, "pseudo_voigt": None}
        from .fit_profiles import SHAPES
        from . import bounded_fit
        if shape not in SHAPES or background not in ("none", "const", "linear", "exponential"):
            raise ValueError("不支持该峰型或背景模型。")
        from . import fit_diagnostics
        constraints=fit_diagnostics.constraints(options,lo,hi,max_peaks,shape)
        advanced=background=="exponential" or bounded_fit.needed(shape,constraints)
        if advanced:
            result=bounded_fit.solve(xs,ys,lo,hi,distance,threshold,max_peaks,shape,background,constraints)
        else:
            result = legacy.fit_multi_peak(xs, ys, lo=lo, hi=hi, max_peaks=max_peaks,**constraints,
                                       fix_eta=eta[shape], background=background,
                                       plot={"baseline": "none", "smooth_window": 1,
                                             "peak_min_dist": distance, "peak_thresh_pct": threshold})
        fit = result["result"]
        x, signal, model = result["xs"], result["y"], result["fit"]
        residual = [a-b for a, b in zip(signal, model)]
        warnings = []
        if result.get("residual_risk"):
            warnings.append(result["residual_risk"])
        termination = fit_diagnostics.termination_metrics(fit["termination"])
        if termination["收敛"] != "是":
            warnings.append("达到迭代上限" if fit["termination"] == "iteration_limit" else "迭代停滞，未确认收敛")
        if not fit["covariance_valid"]:
            warnings.append("协方差不可用或自由度不足")
        top = max(signal)
        if any(a == b == c == top for a,b,c in zip(signal, signal[1:], signal[2:])):
            warnings.append("连续平顶，疑似饱和")
        ordered = sorted(zip(fit["peaks"], result["components"]), key=lambda item: item[0]["center"])
        peaks = [pk for pk,_ in ordered]
        if any(pk["height"] <= 0 or not lo <= pk["center"] <= hi or pk["fwhm"] > hi-lo for pk in peaks):
            warnings.append("峰参数超出可解释范围，请调整区间")
        if any(b["center"] - a["center"] < (a["fwhm"] + b["fwhm"]) / 2 for a,b in zip(peaks, peaks[1:])):
            warnings.append("峰间距小于平均半高全宽，存在重叠")
        if fit.get("boundary"):
            labels={"center":"峰位","height":"峰高","fwhm":"半高全宽","asymmetry":"不对称系数",
                    "eta":"混合系数","lorentz_fraction":"洛伦兹宽度占比"}
            for hit in fit["boundary"]:
                if hit["seed"] is None:
                    label="起始强度" if hit["parameter"]=="amplitude" else "衰减率"
                    warnings.append(f"指数背景{label}触及边界，请核对采样密度或改用常数或无背景。")
                else:
                    warnings.append(f"初始峰 {hit['seed']} 的{labels[hit['parameter']]}触及边界，请复核约束。")
        if not advanced and shape == "pseudo_voigt" and any(min(pk["eta"], 1-pk["eta"]) < 1e-6 for pk in peaks):
            warnings.append("混合系数触及边界，建议复核固定峰型")
        diagnostics,criteria=fit_diagnostics.describe(fit,residual,constraints,warnings,x_mean=math.fsum(x)/len(x))
        if background=="exponential":
            bg=fit["background"]
            diagnostics["background_note"]=(
                f"实验性指数背景 A exp[−k(x−x₀)]，x₀ = {bg['origin']:.9g}（区间内最小采样坐标），"
                f"A = {bg['amplitude']:.9g}，k = {bg['decay']:.9g}（横轴单位的倒数）。"
                "背景沿横轴递增方向衰减，无常数项。")
            if "residual_seed" in result:
                seed=diagnostics["residual_seed"]=result["residual_seed"]
                diagnostics["background_note"]+=(
                    f" 自动初选 {seed['initial_count']} 峰，依据残差在 {seed['center']:.8g} 增补一个候选峰，"
                    f"原谱重拟合后 BIC 降低 {seed['bic_gain']:.6g}。请核对新增峰的实验依据。")
        if diagnostics.get("risk"):
            warnings.append(diagnostics["risk"])
        def full(values,label):
            return dict(x=x,y=values,label=label)
        curves = [full(signal, name),full(model, "拟合")]
        rows = []
        for index, (pk, component) in enumerate(ordered, 1):
            curves.append(full(component, f"分量 {index}"))
            row = dict(peak_id=index, **pk)
            if warnings:
                for key in row:
                    if key.endswith("_err"):
                        row[key] = None
            rows.append(row)
        if not warnings:
            note=fit_diagnostics.tail_overlap(peaks,shape)
            if note:
                diagnostics["overlap_note"]=note
                warnings.append(note)
        params = dict(channel=channel, lo=lo, hi=hi, max_peaks=max_peaks, distance=distance,**constraints,
                      threshold=threshold, shape=shape, background=background)
        return params, {
            "axis": axis, "series": curves, "rows": rows, "warnings": warnings,
            "residual": full(residual, "实测 − 拟合"),
            "background": {k:v for k,v in fit["background"].items() if not k.endswith("_err")},
            "fit_diagnostics":diagnostics,
            **({"boundary":fit["boundary"],"solver":"bounded_lm"} if advanced else {}),
            "metrics": {**criteria,"R²": fit["r2"], "RMSE": math.sqrt(sum(v*v for v in residual)/len(x)),
                        "迭代次数": fit["iterations"], "自由度": fit["n"]-fit["p"],
                        **termination},
            "termination": fit["termination"],
            "summary": f"拟合 {len(rows)} 个峰 · R² = {fit['r2']:.4f}"}
    raise ValueError("此操作不适用于曲线。")


def crystal_table(asset, operation, structure=None):
    st = structure if structure is not None else read_structure(asset)
    volume = structurelib.cell_volume(st["cell"])
    if operation == "cell":
        row = dict(zip(("a_Å", "b_Å", "c_Å", "α_deg", "β_deg", "γ_deg"), st["cell_raw"]))
        row.update({"V_Å³": volume, "space_group": st["sg_name"] or "?", "IT_number": st["it_number"]})
        rows = [row]
        summary = f"晶胞体积 {volume:.5f} Å³ · {st['sg_name'] or '空间群未知'}"
    else:
        rows = []
        for i, site in enumerate(st["sites"], 1):
            x, y, z, occ = site["source_values"]
            rows.append(dict(site_id=i, label=site["label"], element=site["element"],
                             x=x, y=y, z=z, occupancy=occ if occ is not None else "1 (默认)"))
        summary = f"{len(rows)} 个独立位点 · ? 未知 · . 不适用"
    return {}, {"rows": rows, "summary": summary, **crystal_warnings.fields(st)}


def powder_model(st, wavelength, hi):
    return structurelib.powder_model(st, wavelength, hi)


def diffraction(asset, options, measured=None):
    lo, hi = 5, 90
    if measured:
        mx, my, _, channel = selected_series(measured, options)
        lo, hi = max(1, mx[0]), min(175, mx[-1])
    lo = number(options, "lo", lo, 1, 175)
    hi = number(options, "hi", hi, 1, 175)
    if hi - lo < 2:
        raise ValueError("衍射计算至少需要 2° 的角度区间。")
    wavelength = number(options, "wavelength", 1.5406, 0.5, 3)
    fwhm = number(options, "fwhm", 0.12, 0.02, 5)
    params = {"lo": lo, "hi": hi, "wavelength": wavelength, "fwhm": fwhm}
    st = read_structure(asset)
    model = powder_model(st, wavelength, hi)
    sim = structurelib.powder_pattern(model, wavelength=wavelength, two_theta=(lo, hi), fwhm=fwhm)
    axis = AXIS["xrd"]
    sx, sy = sim["two_theta"], sim["intensity"]
    if measured is None:
        refs = [{key: row[key] for key in ("two_theta", "d", "rel", "h", "k", "l")}
                for row in sim["reflections"]]
        return params, {"axis": axis, "series": [result_series(sx, sy, "模拟 · 相对强度")],
                        "rows": refs, **crystal_warnings.fields(st), "summary": f"计算到 {sim['count']} 条反射"}
    points = [(x, y) for x, y in zip(mx, my) if lo <= x <= hi]
    if len(points) < 30 or max(y for _, y in points) <= 0:
        raise ValueError("比对区间至少需要 30 个采样点，且最大强度必须为正数。")
    mx, my = map(list, zip(*points))
    top = max(my)
    my = [y * 100.0 / top for y in my]
    tolerance = number(options, "tolerance", 0.3, 0.01, 2)
    params.update(channel=channel, tolerance=tolerance, measured=measured["id"])
    # Keep every simulated point for alignment. Display envelopes are built below.
    match = structurelib.match_powder(sim, {"two_theta": mx, "intensity": my}, tol=tolerance)
    params.update(simulated_points=len(sx), alignment_points=match["points"])
    aligned = [x * match["scale"] + match["shift"] for x in sx]
    params.update(alignment_shift=match["shift"], alignment_scale=match["scale"])
    curves = [result_series(mx, my, "实测 · 归一化"), result_series(sx, sy, "模拟 · 未校正"),
              result_series(aligned, sy, "模拟 · 对齐后")]
    metrics = {key: match[key] for key in ("r", "shift", "scale", "recall", "precision", "hit", "total", "mean_delta")}
    for row in match["matches"]:
        row["d"] = structurelib.d_spacing(st["cell"], (row["h"], row["k"], row["l"]))
        row["status"] = "命中" if row["obs"] is not None else "未匹配"
    return params, {"axis": axis, "series": curves, "rows": match["matches"], **crystal_warnings.fields(st),
                    "metrics": metrics, "summary": "峰位比对结果（候选物相参考）"}


def _interp_sorted(xs, ys, x):
    """Linear interpolation on a strictly increasing table; no extrapolation."""
    import bisect
    if x < xs[0] or x > xs[-1]:
        return None
    right = bisect.bisect_left(xs, x)
    if right < len(xs) and xs[right] == x:
        return ys[right]
    left = right - 1
    if left < 0 or right >= len(xs):
        return None
    span = xs[right] - xs[left]
    return ys[left] + (ys[right] - ys[left]) * (x - xs[left]) / span


def diffraction_difference(asset, options, measured, previous):
    """Difference on an explicitly chosen grid, scale and background policy.

    This is a display aid derived from a saved compare result. It deliberately
    reports no fit statistics or quantitative labels and never replaces the
    parent comparison.
    """
    grid = options.get("grid")
    if grid not in ("measured", "uniform"):
        raise ValueError("请明确选择差值网格：实测采样网格或均匀网格。")
    scale_mode = options.get("scale_mode")
    if scale_mode not in ("none", "least_squares", "manual"):
        raise ValueError("请明确选择强度比例：不缩放、最小二乘或手动比例。")
    background = options.get("background")
    if background not in ("none", "linear_endpoints"):
        raise ValueError("请明确选择背景策略：不扣背景或两端点线性背景。")

    before = previous.get("params") or {}
    metrics = (previous.get("data") or {}).get("metrics") or {}
    if "shift" not in metrics or "scale" not in metrics:
        raise ValueError("父 XRD 比对结果缺少对齐参数，无法生成差值图。")
    align_shift = finite(metrics["shift"])
    align_scale = finite(metrics["scale"])
    lo = number(before, "lo", 5, 1, 175)
    hi = number(before, "hi", 90, 1, 175)
    if hi - lo < 2:
        raise ValueError("衍射差值至少需要 2° 的角度区间。")
    wavelength = number(before, "wavelength", 1.5406, 0.5, 3)
    fwhm = number(before, "fwhm", 0.12, 0.02, 5)
    mx, my, _, channel = selected_series(measured, before)
    points = [(x, y) for x, y in zip(mx, my) if lo <= x <= hi]
    if len(points) < 30 or max(y for _, y in points) <= 0:
        raise ValueError("比对区间至少需要 30 个采样点，且最大强度必须为正数。")
    mx, my = map(list, zip(*points))
    top = max(my)
    my = [y * 100.0 / top for y in my]

    st = read_structure(asset)
    model = powder_model(st, wavelength, hi)
    sim = structurelib.powder_pattern(model, wavelength=wavelength, two_theta=(lo, hi), fwhm=fwhm)
    sx, sy = sim["two_theta"], sim["intensity"]
    aligned_sx = [x * align_scale + align_shift for x in sx]

    step = None
    if grid == "measured":
        candidate_x = list(mx)
        grid_text = "实测采样网格"
    else:
        if options.get("grid_step") is None:
            raise ValueError("请明确填写均匀网格间距。")
        step = number(options, "grid_step", 0, 0.005, 5)
        count = int(math.floor((hi - lo) / step + 1e-9)) + 1
        if count > 20000:
            raise ValueError("均匀网格超过 20,000 点，请增大网格间距。")
        candidate_x = [lo + i * step for i in range(count)]
        grid_text = f"均匀网格 {step:g}°"

    if grid == "measured":
        measured_i = my
        raw_i = [_interp_sorted(aligned_sx, sy, x) for x in candidate_x]
    else:
        measured_i = [_interp_sorted(mx, my, x) for x in candidate_x]
        raw_i = [_interp_sorted(aligned_sx, sy, x) for x in candidate_x]
    kept = [(x, a, b) for x, a, b in zip(candidate_x, measured_i, raw_i)
            if a is not None and b is not None]
    if len(kept) < 30:
        raise ValueError("对齐后的模拟与实测重合点少于 30 个，请核对峰位对齐或改用实测采样网格。")
    eval_x, m_values, s_values = map(list, zip(*kept))

    if background == "linear_endpoints":
        span = eval_x[-1] - eval_x[0]
        if span <= 0:
            raise ValueError("差值网格范围无效。")

        def dechord(values):
            first, last = values[0], values[-1]
            return [v - (first + (last - first) * (x - eval_x[0]) / span)
                    for x, v in zip(eval_x, values)]

        m_values = dechord(m_values)
        s_values = dechord(s_values)
        background_text = "两端点分别线性扣背景"
    else:
        background_text = "不扣背景"

    if scale_mode == "manual":
        if options.get("intensity_scale") is None:
            raise ValueError("请明确填写手动强度比例。")
        intensity_scale = number(options, "intensity_scale", 0, 1e-6, 1e6)
    elif scale_mode == "none":
        intensity_scale = 1.0
    else:
        denominator = sum(value * value for value in s_values)
        if denominator <= 1e-15:
            raise ValueError("模拟曲线在处理后近似为零，无法估计强度比例。")
        numerator = sum(a * b for a, b in zip(m_values, s_values))
        intensity_scale = numerator / denominator
        if not math.isfinite(intensity_scale) or intensity_scale <= 0:
            raise ValueError("最小二乘强度比例不是正数，请检查比对或改用手动比例。")
    scaled = [value * intensity_scale for value in s_values]
    difference = [a - b for a, b in zip(m_values, scaled)]

    scale_text = ("不缩放 1:1" if scale_mode == "none" else
                  (f"手动比例 {intensity_scale:.4g}" if scale_mode == "manual" else
                   f"最小二乘比例 {intensity_scale:.4g}"))
    bg_suffix = " · 扣端点线性背景" if background == "linear_endpoints" else ""
    # Independent extrema sampling destroys the common grid needed for subtraction.
    curves = [{"x": eval_x, "y": m_values, "label": "实测 · 归一化" + bg_suffix},
              {"x": eval_x, "y": scaled, "label": "模拟 · 对齐缩放" + bg_suffix}]
    residual = {"x": eval_x, "y": difference, "label": "差值 · 实测 − 模拟"}
    residual["axis_label"] = "差值"
    warnings = list(st["warnings"])
    warnings.append("差值仅供目视比较，不是精修结果，不能用于物相定量分析。")
    if background == "linear_endpoints":
        warnings.append("背景按所选区间首末两点分别线性估计；端点落在峰上时会改变差值。")
    params = {
        "channel": channel, "lo": lo, "hi": hi, "wavelength": wavelength, "fwhm": fwhm,
        "measured": measured["id"], "tolerance": before.get("tolerance"),
        "grid": grid, "grid_step": step, "scale_mode": scale_mode,
        "intensity_scale": intensity_scale, "background": background,
        "alignment_shift": align_shift, "alignment_scale": align_scale,
    }
    info = {
        "grid": grid, "grid_step": step, "scale_mode": scale_mode,
        "intensity_scale": intensity_scale, "background": background,
        "points": len(eval_x), "lo": eval_x[0], "hi": eval_x[-1],
        "alignment_shift": align_shift, "alignment_scale": align_scale,
        "source_result": previous.get("id"),
        "note": "差值仅供目视比较，不是精修结果，不能用于物相定量分析。",
    }
    summary = (f"XRD 差值图：{grid_text} · {scale_text} · {background_text} · "
               f"{len(eval_x)} 点。差值仅供目视比较，不是精修结果，不能用于物相定量分析。")
    normalization = {"method": "区间内实测与模拟各自峰顶归一至 100，随后对齐、插值、按选项扣背景和缩放模拟强度",
                     "measured_max": top}
    return params, {"axis": AXIS["xrd"], "ylabel": "归一化强度", "series": curves,
                    "normalization": normalization,
                    "residual": residual, "rows": list((previous.get("data") or {}).get("rows", [])),
                    "warnings": warnings, "difference": info, "summary": summary}
