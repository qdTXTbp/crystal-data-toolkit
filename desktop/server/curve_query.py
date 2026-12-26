"""Shared request semantics for desktop curves, figure previews and receipts."""
import hashlib
import json
import math
import os
import re

import jws2csv as J
from .core import STATE, _is_spectrum, active_spectrum, plot_from


def number(q, key, label, fallback=None):
    raw = q.get(key, [None])[0]
    if raw is None:
        return fallback
    try:
        value = float(raw)
    except (ValueError, TypeError):
        value = math.nan
    if not math.isfinite(value):
        raise ValueError(f"{label}必须是有限数值。")
    return value


def window(q):
    """A partial or reversed range is never equivalent to the full scan."""
    result = None
    for left, right in (("lo", "hi"), ("xmin", "xmax")):
        if left not in q and right not in q:
            continue
        lo, hi = number(q, left, "区间下限"), number(q, right, "区间上限")
        if lo is None or hi is None or hi <= lo:
            raise ValueError("请填写完整且递增的区间，或同时清空上下限。")
        if result and result != (lo, hi):
            raise ValueError("选区与出图区间不一致，请重新确认范围。")
        result = lo, hi
    return result


def options(q):
    style = plot_from(q)
    for key, alias, target, label, default in (
        ("thresh", "pthr", "peak_thresh_pct", "寻峰阈值（%）", 7.0),
        ("dist", "pdist", "peak_min_dist", "最小峰距", 12.0),
    ):
        values = [number(q, k, label) for k in (key, alias) if k in q]
        if len(values) == 2 and values[0] != values[1]:
            raise ValueError(f"{label}参数不一致，请重新确认。")
        value = values[0] if values else default
        if value <= 0 or (key == "thresh" and value > 100):
            raise ValueError(f"{label}须大于零，百分比不能超过 100%。")
        style[target] = value
    for key, target in (("ymin", "y_min"), ("ymax", "y_max")):
        if key in q:
            style[target] = number(q, key, "纵轴范围")
    if "y_min" in style and "y_max" in style and style["y_min"] >= style["y_max"]:
        raise ValueError("纵轴下限必须小于上限。")
    return style


def figure_options(style, limits, mode="spectrum"):
    plot = dict(J._plot_opts(None))
    if mode == "figure":
        plot.update(show_grid=False, show_title=False, legend_pos="right", show_y_ticks=True)
    plot.update(style)
    plot["x_min"], plot["x_max"] = limits or (None, None)
    return plot


def axis_unit(label):
    """Only expose units identified by the axis, never a Raman fallback."""
    axis = str(label or "").casefold().replace("−", "-").replace("⁻¹", "-1")
    if re.search(r"cm\s*(?:\^?\s*-\s*1)|1\s*/\s*cm|波数|wavenumber|raman\s*shift|拉曼位移", axis):
        return "cm⁻¹"
    if re.search(r"(?<![a-z])(?:µm|μm|um)(?![a-z])|微米", axis):
        return "μm"
    if re.search(r"(?<![a-z])nm(?![a-z])|纳米", axis):
        return "nm"
    if re.search(r"å|ångström|angstrom|埃", axis):
        return "Å"
    if re.search(r"°|(?<![a-z])deg(?:ree)?s?(?![a-z])|2\s*(?:θ|theta)", axis):
        return "°"
    return ""


def axis_key(label):
    """Recognize equivalent unit spellings without equating unrelated axes."""
    text = str(label or "").strip().casefold()
    unit = axis_unit(label)
    if unit == "cm⁻¹":
        return "raman" if "raman" in text or "拉曼" in text else "wavenumber"
    if unit == "°" and re.search(r"2\s*(?:θ|theta)", text):
        return "2theta"
    return unit or text


def describe(label, limits, style):
    return {"xlabel": label or "", "x_unit": axis_unit(label),
            "window": list(limits) if limits else None,
            "thresh": style["peak_thresh_pct"], "dist": style["peak_min_dist"]}


def clip(xs, ys, limits, minimum=1):
    if len(xs) != len(ys):
        raise ValueError("横坐标与强度的点数不一致。")
    if limits:
        lo, hi = limits
        selected = [(x, y) for x, y in zip(xs, ys) if lo <= x <= hi]
        xs, ys = [v[0] for v in selected], [v[1] for v in selected]
    if len(xs) < minimum:
        raise ValueError(f"当前区间只有 {len(xs)} 个点，至少需要 {minimum} 个，请扩大区间。")
    return xs, ys


def clipped(traces, limits, minimum=1):
    if not traces:
        raise ValueError("没有可用的曲线。")
    return [(name, *clip(xs, ys, limits, minimum), color)
            for name, xs, ys, color in traces]


def selected_peaks(trace, limits, style):
    _, xs, ys, _ = trace
    xs, ys = clip(xs, ys, limits, 3)
    return J.analyze_peaks(xs, ys, style)


def explicit_paths(q):
    """An explicit list is ordered, never augmented with unselected files."""
    if "expected" in q:
        active_spectrum(q)
    if "paths" not in q:
        return None
    paths = str(q["paths"][0]).split("|")
    if not paths or any(not p.strip() or not _is_spectrum(p) for p in paths):
        raise ValueError("多谱操作仅接受有效的光谱文件，请检查所选项。")
    if len({os.path.normcase(os.path.abspath(p)) for p in paths}) != len(paths):
        raise ValueError("所选光谱有重复文件，请重新选择。")
    return paths


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def curve_identity(q, path):
    """Bind a quick preview or calculation to the same read-only source."""
    if "source_sha256" not in q and q.get("verify") != ["1"]:
        return {}
    digest = _sha256(path)
    if "source_sha256" in q and q["source_sha256"] != [digest]:
        raise ValueError("光谱文件已更改，请重新选择原件并核对选区。")
    return {"source_sha256": digest}


def check_identity(path, identity):
    if identity and identity["source_sha256"] != _sha256(path):
        raise ValueError("读取时光谱文件已更改，请重新选择原件。")


def export_scope(q, *, chart=False):
    """Only hash the ordered inputs that the renderer will actually read."""
    if "expected" not in q:
        raise ValueError("请重新选择要导出的光谱。")
    current = active_spectrum(q)
    if q.get("path", [current]) != [current]:
        raise ValueError("当前光谱与请求不符，请重新选择。")
    if "paths" in q and (not chart or q.get("type") not in (["mirror"], ["waterfall"])):
        raise ValueError("仅镜像图和瀑布图支持勾选多条光谱。")
    paths = explicit_paths(q) or [current]
    sources = [{"name": os.path.basename(p), "sha256": _sha256(p)} for p in paths]
    if current in paths and "source_sha256" in q:
        if q["source_sha256"] != [sources[paths.index(current)]["sha256"]]:
            raise ValueError("光谱版本与预览不符，请重新选择原件。")
    args = {k: v for k, v in q.items() if k != "confirmation"}
    def fingerprint(parameters):
        encoded = json.dumps([chart, parameters, sources], sort_keys=True).encode()
        return hashlib.sha256(encoded).hexdigest()

    scope = {"sources": sources, "confirmation": fingerprint(args)}
    if chart:
        # A single rendered preview can be saved to different formats. The
        # confirmation itself is stricter and also covers the exact format.
        transport = {"fmt", "meta", "t", "chart_preview", "source_sha256"}
        stamp = fingerprint({k: v for k, v in args.items() if k not in transport})
        if "chart_preview" in q and q["chart_preview"] != [stamp]:
            raise ValueError("图表来源或参数与预览不符，请重新绘图。")
        scope["chart_preview"] = stamp
    return scope


def check_export(q, *, chart=False):
    # Older clients can still export. A confirmed request, however, must
    # match its preflight even after the native destination picker returns.
    if "confirmation" in q and q["confirmation"] != [export_scope(q, chart=chart)["confirmation"]]:
        raise ValueError("导出来源、区间或参数已更改，请重新预览并确认。")


def table_path(q):
    current = STATE.get("active")
    path = str(q.get("path", [""])[0] or current or "")
    if "expected" in q and (not path or path != q["expected"][0] or current != path):
        raise ValueError("当前文件已切换，请重新打开数据表。")
    return path
