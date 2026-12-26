# -*- coding: utf-8 -*-
"""/api/export —— 导出当前曲线为 png / svg / pdf / csv。

save=1、峰表与 XLSX 返回保存位置；未指定目标时保留原默认目录。
PNG 预览直接返回字节。
"""
import csv as _csv
import io
from pathlib import Path
import os
import tempfile
import time
from types import SimpleNamespace

import jws2csv as J

from .core import series, active_spectrum
from .export_destination import export_target
from .curve_query import (check_export, clipped, describe, export_scope, figure_options,
                          options, selected_peaks, window)


def _save(filename, data):
    with export_target(Path(J.data_root(create=False)) / "导出", filename) as (temporary, final):
        temporary.write_bytes(data)
    return str(final)


def _stamp():
    return time.strftime("%Y%m%d-%H%M%S")


def _curve_data(path, fmt, limits, style):
    if fmt == "peaks":
        xlabel, traces = series(path)
        return xlabel, clipped(traces[:1], limits, 3)
    if fmt not in ("png", "svg", "pdf", "csv", "xlsx"):
        raise ValueError("不支持的格式：%s" % fmt)
    xlabel, traces = series(path, style.get("palette"), strict=True, all_traces=True)
    traces = clipped(traces, limits, 1 if fmt in ("csv", "xlsx") else 2)
    if fmt in ("csv", "xlsx"):
        xs = traces[0][1]
        if any(row[1] != xs or len(row[2]) != len(xs) for row in traces):
            if fmt == "xlsx":
                raise ValueError("Excel 图表要求各通道使用相同的横坐标。")
            raise ValueError("共享横轴的 CSV 需要相同网格。请分别导出，或在样品库导出完整 SPC 序列。")
    return xlabel, traces


def curve_summary(q):
    """Read only. No export plan, destination picker or file is created."""
    chart = "type" in q
    scope = export_scope(q, chart=chart)
    path, fmt = active_spectrum(q), str(q.get("fmt", ["png"])[0]).lower()
    limits, style = window(q), options(q)
    if chart:
        from .routes_chart import _spectra, _ternary
        if fmt not in ("png", "svg", "pdf"):
            raise ValueError("只支持 png / svg / pdf")
        kind = q["type"][0]
        if kind == "ternary":
            if limits:
                raise ValueError("三元图使用整张成分表，请清除区间。")
            _, n = _ternary(q, path)
            check_export({**q, "confirmation": [scope["confirmation"]]}, chart=True)
            return {**scope, **describe("", None, style), "counts": [n]}
        xlabel, traces = _spectra(q, kind, path, limits)
    else:
        xlabel, traces = _curve_data(path, fmt, limits, style)
    check_export({**q, "confirmation": [scope["confirmation"]]}, chart=chart)
    return {**scope, **describe(xlabel, limits, style),
            "counts": [len(xs) for _, xs, _, _ in traces]}


def export(q):
    path = active_spectrum(q)
    if q.get("type", ["line"])[0] != "line" and q.get("fmt", ["png"])[0] in {"png", "svg", "pdf"}:
        from .routes_chart import chart, chart_export
        params = {**q, "expected": [path]}
        if q.get("save", ["0"])[0] in ("1", "true", "yes"):
            return chart_export(params)
        if q.get("fmt", ["png"])[0] != "png":
            raise ValueError("SVG 或 PDF 需要使用 save=1 导出。")
        return chart({**params, "fmt": ["png"]})
    with tempfile.TemporaryDirectory(prefix="crystal-export-") as directory:
        return _export(q, path, directory)


def _export(q, path, directory):
    fmt = str(q.get("fmt", ["png"])[0]).lower()
    limits, style = window(q), options(q)
    check_export(q)
    xlabel, ser = _curve_data(path, fmt, limits, style)
    receipt = {**describe(xlabel, limits, style), "points": len(ser[0][1])}
    if fmt == "peaks":
        peaks = selected_peaks(ser[0], None, style)
        top = max([p.get("y", 0) for p in peaks] or [1]) or 1
        tmp = os.path.join(directory, "_export_peaks.csv")
        with io.open(tmp, "w", encoding="utf-8-sig", newline="") as fh:
            w = _csv.writer(fh)
            w.writerow(["#", "x", "y", "baseline", "prominence", "fwhm", "rel"])
            for i, p in enumerate(peaks, 1):
                w.writerow([i, round(p.get("x", 0), 3), round(p.get("y", 0), 3),
                            round(p.get("base", 0), 3), round(p.get("prominence", 0), 3),
                            round(p.get("fwhm", 0), 3),
                            round(p.get("y", 0) / top, 4)])
        with open(tmp, "rb") as fh:
            data = fh.read()
        base = os.path.splitext(os.path.basename(path))[0]
        check_export(q)
        out = _save("%s_峰表_%s.csv" % (base, _stamp()), data)
        return {"path": out, "bytes": len(data), "peaks": len(peaks), "fmt": "peaks",
                **receipt}
    base = os.path.splitext(os.path.basename(path))[0]
    if fmt == "xlsx":
        xs = ser[0][1]
        spectrum = SimpleNamespace(x_values=lambda: xs, channel_number=len(ser),
                                   y_data=[row[2] for row in ser])
        name = "%s_%s.xlsx" % (base, _stamp())
        tmp = Path(directory) / "curve.xlsx"
        J._write_xlsx(str(tmp), spectrum, [xlabel or "x", *(row[0] for row in ser)], True)
        check_export(q)
        out = _save(name, tmp.read_bytes())
        return {"path": out, "bytes": os.path.getsize(out), "fmt": fmt, **receipt}
    plot = figure_options(style, limits, q.get("mode", ["spectrum"])[0])
    title = plot.get("title_text") or base
    xlabel = plot.get("x_label") or xlabel or "X"
    ylabel = plot.get("y_label") or "Intensity"
    tmp = os.path.join(directory, "_export." + fmt)
    if fmt in ("png", "pdf"):
        pw, ph = 1800, 1200
        pre = plot.get("preset")
        if pre:
            import svgkit as _sk
            cfg = _sk.PRESETS.get(str(pre))
            if cfg:
                # 按 300 dpi 把 mm 换成像素，上限 4000 防内存爆
                pw = min(4000, int(round(cfg["width_mm"] / 25.4 * 300)))
                ph = min(4000, int(round(cfg["height_mm"] / 25.4 * 300)))
        png = tmp if fmt == "png" else os.path.join(directory, "figure.png")
        J.render_png(png, ser, title, xlabel, ylabel, plot=plot, width=pw, height=ph)
        if fmt == "pdf":
            from PIL import Image
            with Image.open(png) as image:
                image.convert("RGB").save(tmp, "PDF", resolution=300.0)
    elif fmt == "svg":
        import svgkit
        curves = [(label, xs, J._process_signal(ys, plot, xs), color)
                  for label, xs, ys, color in ser]
        marks = []
        if plot.get("annotate_peaks"):
            for _, xs, ys, _ in curves:
                marks.extend(J.analyze_peaks(xs, ys, plot, processed=True))
        yrange = None
        if "y_min" in style or "y_max" in style:
            yrange = (style.get("y_min", min(min(s[2]) for s in curves)),
                      style.get("y_max", max(max(s[2]) for s in curves)))
            if yrange[1] <= yrange[0]:
                raise ValueError("纵轴范围与当前强度不相交，请重新填写。")
        svg, _info = svgkit.plot_svg(
            curves, title=title if plot["show_title"] else "", xlabel=xlabel, ylabel=ylabel,
            preset=plot.get("preset"), palette=plot.get("palette"), x_range=limits,
            y_range=yrange, grid=plot["show_grid"], show_y_ticks=plot["show_y_ticks"],
            tick_dir="in" if plot["tick_in"] else "out", minor_ticks=plot["minor_ticks"],
            frame_box=plot["frame_box"], peak_marks=marks, full_resolution=True)
        with io.open(tmp, "w", encoding="utf-8") as fh:
            fh.write(svg)
    else:  # csv
        with io.open(tmp, "w", encoding="utf-8-sig", newline="") as fh:
            w = _csv.writer(fh)
            w.writerow([xlabel or "x"] + [lab for lab, _x, _y, _c in ser])
            n = max(len(s[1]) for s in ser)
            for i in range(n):
                row = [ser[0][1][i] if i < len(ser[0][1]) else ""]
                for _lab, xs, ys, _c in ser:
                    row.append(ys[i] if i < len(ys) else "")
                w.writerow(row)

    with open(tmp, "rb") as fh:
        data = fh.read()

    if q.get("save", ["0"])[0] in ("1", "true", "yes"):
        name = "%s_%s.%s" % (base, _stamp(), fmt)
        check_export(q)
        out = _save(name, data)
        return {"path": out, "bytes": len(data), "fmt": fmt, **receipt}

    if fmt != "png":
        raise ValueError("%s 格式请用 save=1 导出（原始响应只支持 png）" % fmt)
    return data


ROUTES = {
    ("GET", "/api/export"): export,
    ("GET", "/api/curve/summary"): curve_summary,
}
