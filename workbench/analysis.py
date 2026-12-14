"""Adapters from project data to the existing calculation engine."""

import csv
from itertools import chain, islice
import math
from pathlib import Path
from tempfile import TemporaryDirectory

import html3d
import jws2csv as legacy
import speclib
import structurelib
import xrdlib

KINDS = {
    "raman": "拉曼", "ir": "红外", "xrd": "粉末 XRD",
    "structure": "晶体结构", "table": "数据表",
}
TEXT = {".csv", ".txt", ".dat", ".asc", ".xy", ".tsv"}
SPECTRUM = {".jws", ".spc", ".jdx", ".dx"}
STRUCTURE = {".cif", ".cif2"}
AXIS = {"raman": "拉曼位移 (cm⁻¹)", "ir": "波数 (cm⁻¹)", "xrd": "2θ (°)"}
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


def numeric_table(content, suffix):
    rows = iter(tabular(content, suffix))
    first = next(rows)
    header = None
    try:
        float(first[0])
    except ValueError:
        header = first
        first = next(rows, [])
    length = len(first)
    if not 2 <= length <= MAX_CHANNELS + 1:
        raise ValueError("曲线数据需要一列横坐标和 1–32 列强度。")
    columns = [[] for _ in first]
    for row_number, row in enumerate(chain((first,), rows), 2 if header else 1):
        if len(row) != length:
            raise ValueError(f"第 {row_number} 条记录列数不一致。")
        try:
            points = [finite(value) for value in row]
        except ValueError as exc:
            raise ValueError(f"第 {row_number} 条记录有无效数值或空单元格。") from exc
        for col, value in zip(columns, points):
            col.append(value)
        if len(columns[0]) > MAX_POINTS:
            raise ValueError(f"每个通道最多 {MAX_POINTS:,} 个采样点。")
    names = [f"通道 {i}" for i in range(1, length)]
    if header:
        for index, name in enumerate(header[1:length]):
            names[index] = name.strip() or names[index]
    return (header[0] if header else ""), columns[0], list(zip(names, columns[1:]))


def with_file(asset, parser):
    with TemporaryDirectory() as directory:
        path = Path(directory) / ("input" + asset["suffix"])
        path.write_bytes(asset["content"])
        return parser(str(path))


def read_series(asset):
    if asset["suffix"] in TEXT:
        label, xs, channels = numeric_table(asset["content"], asset["suffix"])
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
        xs.reverse()
        for _, ys in channels:
            ys.reverse()
    if any(right <= left for left, right in zip(xs, xs[1:])):
        raise ValueError("横坐标必须严格递增或递减，且不能重复。若是索引或峰表，请按数据表导入。")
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
    if kind == "structure" and suffix in STRUCTURE:
        st = read_structure(asset)
        return {"cell": st["cell"], "sites": len(st["sites"]), "space_group": st["sg_name"],
                "warnings": st["warnings"]}
    if kind == "table" and suffix in TEXT:
        return table_preview(asset)
    if kind in AXIS and suffix in TEXT | SPECTRUM:
        label, xs, series = read_series(asset)
        return {"source_axis": label, "axis": AXIS[kind],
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
        rows = [{key: peak[key] for key in ("x", "y", "fwhm", "prominence")} for peak in found]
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
        distance = min(0.15 if asset["kind"] == "xrd" else 12.0, hi - lo)
        result = legacy.fit_multi_peak(xs, ys, lo=lo, hi=hi, max_peaks=max_peaks,
                                       plot={"baseline": "none", "smooth_window": 1,
                                             "peak_min_dist": distance, "peak_thresh_pct": 7})
        fit = result["result"]
        curves = [display_series(result["xs"], result["y"], name),
                  display_series(result["xs"], result["fit"], "拟合")]
        return {"channel": channel, "lo": lo, "hi": hi, "max_peaks": max_peaks,
                "distance": distance, "threshold": 7}, {
            "axis": axis, "series": curves, "rows": fit["peaks"],
            "summary": f"拟合 {len(fit['peaks'])} 个峰 · R² = {fit['r2']:.4f}"}
    raise ValueError("此操作不适用于曲线。")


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
    model = structurelib.build_model(read_structure(asset), max_images=0)
    sim = structurelib.powder_pattern(model, wavelength=wavelength, two_theta=(lo, hi), fwhm=fwhm)
    axis = AXIS["xrd"]
    sx, sy = sim["two_theta"], sim["intensity"]
    if measured is None:
        refs = [{key: row[key] for key in ("two_theta", "rel", "h", "k", "l")}
                for row in sim["reflections"]]
        return params, {"axis": axis, "series": [display_series(sx, sy, "模拟 · 相对强度")],
                        "rows": refs, "summary": f"计算到 {sim['count']} 条反射"}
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
    return params, {"axis": axis, "series": curves, "rows": match.get("matches", []),
                    "metrics": metrics, "summary": "峰位比对结果（候选物相参考）"}
