"""Adapters from project data to the existing calculation engine."""

import csv
from itertools import islice
from core import curve_import
import math
from pathlib import Path
from tempfile import TemporaryDirectory

import html3d
import jws2csv as legacy
import speclib
import structurelib
import xrdlib

KINDS = {
    "gem": "宝石观察", "uvvis": "UV–Vis–NIR", "raman": "拉曼", "ir": "红外", "xrd": "粉末 XRD",
    "structure": "晶体结构", "table": "数据表",
}
TEXT = curve_import.TEXT
SPECTRUM = {".jws", ".spc", ".jdx", ".dx"}
STRUCTURE = {".cif", ".cif2"}
AXIS = {"uvvis": "波长 (nm)", "raman": "拉曼位移 (cm⁻¹)", "ir": "波数 (cm⁻¹)", "xrd": "2θ (°)"}
MAX_POINTS = 150_000
MAX_CHANNELS = 32


def tabular(content, suffix):
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            lines = content.decode(encoding).splitlines()
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("文本编码无法识别，请另存为 UTF-8。")
    rows = [line for line in lines if line.strip() and not line.lstrip().startswith(("#", "//"))]
    if not rows:
        raise ValueError("文件中没有数据。")
    if any(char in rows[0] for char in ",;\t") or suffix == ".csv":
        try:
            dialect = csv.Sniffer().sniff("\n".join(rows[:20]), delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        return csv.reader(rows, dialect, strict=True)
    return (line.split() for line in rows)


def finite(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("数值必须有限。")
    return number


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
    if asset["suffix"] in TEXT:
        curve = curve or parse_curve(asset["content"], asset.get("mapping"))
        label, xs, channels = curve.values()
    else:
        label, series = with_file(asset, legacy.read_any_series)
        xs = list(series[0][1]) if series else []
        channels = [(name, list(ys)) for name, _, ys in series]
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
    if asset["kind"] == "uvvis" and xs[0] <= 0:
        raise ValueError("光谱波长应大于零。")
    if asset["kind"] == "xrd" and not 0 <= xs[0] < xs[-1] <= 180:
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


def inspect(asset):
    kind, suffix = asset["kind"], asset["suffix"]
    if kind == "gem" and suffix == ".json":
        import json
        return {"observation":json.loads(asset["content"])["fields"]}
    if kind == "structure" and suffix in STRUCTURE:
        st = read_structure(asset)
        return {"cell": st["cell"], "sites": len(st["sites"]), "space_group": st["sg_name"],
                "warnings": st["warnings"]}
    if kind == "table" and suffix in TEXT:
        return table_preview(asset)
    if kind in AXIS and suffix in TEXT | SPECTRUM:
        curve = parse_curve(asset["content"], asset.get("mapping")) if suffix in TEXT else None
        label, xs, series = read_series(asset, curve)
        return {"quality": curve.metadata() if curve else None,
                "mapping": asset.get("mapping"), "source_axis": label, "axis": AXIS[kind],
                "range": [xs[0], xs[-1]], "points": len(xs),
                "channels": [str(name) for name, _ in series]}
    raise ValueError(f"文件格式 {suffix or '（无扩展名）'} 与所选数据类型不匹配。")


def table_preview(asset):
    rows = list(islice(tabular(asset["content"], asset["suffix"]), 101))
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


def selected_series(asset, options):
    _, xs, series = read_series(asset)
    channel = whole(options, "channel", 0, 0, len(series) - 1)
    name, ys = series[channel]
    return xs, ys, name, channel


def preview(asset, options):
    if asset["kind"] == "table":
        return table_preview(asset)
    if asset["kind"] == "structure":
        st = read_structure(asset)
        model = structurelib.build_model(st, max_images=0)
        payload = html3d.from_crystal(model)
        return html3d.build_html(payload, title="晶体结构")
    xs, ys, name, _ = selected_series(asset, options)
    return {"axis": AXIS[asset["kind"]], "series": [display_series(xs, ys, name)]}


def spectrum_operation(asset, operation, options):
    xs, ys, name, channel = selected_series(asset, options)
    axis = AXIS[asset["kind"]]
    if operation == "absorption":
        from .gemology import absorbance
        unit = options.get("unit")
        values = absorbance(ys, unit)
        return {"channel":channel,"unit":unit}, {
            "axis":axis,"ylabel":"吸光度 A","summary":f"{name} · 吸光度 · {len(xs)} 点",
            "series":[display_series(xs,values,"吸光度")],
            "rows":[{"x":x,"input":v,"absorbance":a} for x,v,a in zip(xs,ys,values)]}
    if operation == "peaks":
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
            values = baseline_functions[baseline](ys)
            processed = [value - base for value, base in zip(ys, values)]
        plot = {"peak_min_dist": distance, "peak_thresh_pct": threshold}
        found = legacy.analyze_peaks(xs, processed, plot, processed=True)
        curves = [display_series(xs, ys, "原始")]
        if baseline != "none":
            curves.append(display_series(xs, processed, "扣背景后"))
        import bisect
        rows = []
        for index, peak in enumerate(sorted(found, key=lambda v: v["x"]), 1):
            pos = bisect.bisect_left(xs, peak["x"])
            pos = min(range(max(0, pos-1), min(len(xs), pos+1)), key=lambda i: abs(xs[i]-peak["x"]))
            rows.append(dict(peak_id=index, x=peak["x"], raw_y=ys[pos], y=processed[pos],
                             fwhm=peak.get("fwhm"), prominence=peak["prominence"]))
        return {"channel": channel, "baseline": baseline, "distance": distance, "threshold": threshold}, {
            "axis": axis, "series": curves, "rows": rows, "summary": f"检出 {len(rows)} 个峰"}
    if operation == "fit":
        lo = number(options, "lo", xs[0], xs[0], xs[-1])
        hi = number(options, "hi", xs[-1], xs[0], xs[-1])
        points = sum(lo <= x <= hi for x in xs)
        if hi <= lo or points < 10:
            raise ValueError("请选择至少含 10 个采样点的拟合区间。")
        if points > 5000:
            raise ValueError("请缩小拟合区间至最多 5,000 个采样点。")
        max_peaks = whole(options, "max_peaks", 4, 1, 8)
        distance = number(options, "distance", min(0.15 if asset["kind"] == "xrd" else 12.0, hi-lo), 0, hi-lo)
        threshold = number(options, "threshold", 7, 0, 100)
        shape = options.get("shape", "pseudo_voigt")
        background = options.get("background", "const")
        eta = {"gaussian": 0.0, "lorentzian": 1.0, "pseudo_voigt": None}
        if shape not in eta or background not in ("none", "const", "linear"):
            raise ValueError("不支持该峰型或背景模型。")
        result = legacy.fit_multi_peak(xs, ys, lo=lo, hi=hi, max_peaks=max_peaks,
                                       fix_eta=eta[shape], background=background,
                                       plot={"baseline": "none", "smooth_window": 1,
                                             "peak_min_dist": distance, "peak_thresh_pct": threshold})
        fit = result["result"]
        x, signal, model = result["xs"], result["y"], result["fit"]
        residual = [a-b for a, b in zip(signal, model)]
        warnings = []
        converged = fit["termination"] in ("step_tolerance", "stationary", "relative_cost")
        if not converged:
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
            warnings.append("峰间距小于平均半高宽，存在重叠")
        if shape == "pseudo_voigt" and any(min(pk["eta"], 1-pk["eta"]) < 1e-6 for pk in peaks):
            warnings.append("混合系数触及边界，建议复核固定峰型")
        curves = [display_series(x, signal, name), display_series(x, model, "拟合")]
        rows = []
        for index, (pk, component) in enumerate(ordered, 1):
            curves.append(display_series(x, component, f"分量 {index}"))
            row = dict(peak_id=index, **pk)
            if warnings:
                for key in row:
                    if key.endswith("_err"):
                        row[key] = None
            rows.append(row)
        params = dict(channel=channel, lo=lo, hi=hi, max_peaks=max_peaks, distance=distance,
                      threshold=threshold, shape=shape, background=background)
        return params, {
            "axis": axis, "series": curves, "rows": rows, "warnings": warnings,
            "residual": display_series(x, residual, "实测 − 拟合"),
            "background": {k:v for k,v in fit["background"].items() if not k.endswith("_err")},
            "metrics": {"R²": fit["r2"], "RMSE": math.sqrt(sum(v*v for v in residual)/len(x)),
                        "迭代次数": fit["iterations"], "自由度": fit["n"]-fit["p"],
                        "收敛": "是" if converged else "未确认"},
            "termination": fit["termination"],
            "summary": f"拟合 {len(rows)} 个峰 · R² = {fit['r2']:.4f}"}
    raise ValueError("此操作不适用于曲线。")


def crystal_table(asset, operation):
    st = read_structure(asset)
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
    return {}, {"rows": rows, "summary": summary, "warnings": st["warnings"]}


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
    model = structurelib.build_model(st, max_images=0, merge_disorder=False)
    occupied = {}
    for atom in model["atoms"]:
        key = tuple(round(atom[k], 6) for k in ("fx", "fy", "fz"))
        occupied[key] = occupied.get(key, 0) + atom["occ"]
        if occupied[key] > 1 + 1e-6:
            raise ValueError("同一位置占位率之和超过 1，请复核 CIF。")
    sim = structurelib.powder_pattern(model, wavelength=wavelength, two_theta=(lo, hi), fwhm=fwhm)
    axis = AXIS["xrd"]
    sx, sy = sim["two_theta"], sim["intensity"]
    if measured is None:
        refs = [{key: row[key] for key in ("two_theta", "d", "rel", "h", "k", "l")}
                for row in sim["reflections"]]
        return params, {"axis": axis, "series": [display_series(sx, sy, "模拟 · 相对强度")],
                        "rows": refs, "warnings": st["warnings"], "summary": f"计算到 {sim['count']} 条反射"}
    points = [(x, y) for x, y in zip(mx, my) if lo <= x <= hi]
    if len(points) < 30 or max(y for _, y in points) <= 0:
        raise ValueError("比对区间至少需要 30 个采样点，且最大强度必须为正数。")
    mx, my = map(list, zip(*points))
    top = max(my)
    my = [y * 100.0 / top for y in my]
    tolerance = number(options, "tolerance", 0.3, 0.01, 2)
    params.update(channel=channel, tolerance=tolerance, measured=measured["id"])
    sim_step = max(1, len(sx) // 1500)
    compact = dict(sim, two_theta=sx[::sim_step], intensity=sy[::sim_step])
    match = structurelib.match_powder(compact, {"two_theta": mx, "intensity": my}, tol=tolerance)
    aligned = [x * match["scale"] + match["shift"] for x in sx]
    curves = [display_series(mx, my, "实测 · 归一化"), display_series(sx, sy, "模拟 · 未校正"),
              display_series(aligned, sy, "模拟 · 对齐后")]
    metrics = {key: match[key] for key in ("r", "shift", "scale", "recall", "precision", "hit", "total", "mean_delta")}
    for row in match["matches"]:
        row["d"] = structurelib.d_spacing(st["cell"], (row["h"], row["k"], row["l"]))
        row["status"] = "命中" if row["obs"] is not None else "未匹配"
    return params, {"axis": axis, "series": curves, "rows": match["matches"], "warnings": st["warnings"],
                    "metrics": metrics, "summary": "峰位比对结果（候选物相参考）"}
