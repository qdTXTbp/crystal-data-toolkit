# -*- coding: utf-8 -*-
"""/api/report —— 生成自包含的 HTML 分析报告（图片内嵌 base64，单文件可转发）。"""
import base64
from html import escape
import os
import tempfile
import time

import jws2csv as J

from .core import series, active_spectrum
from .export_destination import export_target
from .curve_query import clipped, describe, figure_options, options, selected_peaks, window


def _stamp():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def report(q):
    path = active_spectrum(q)
    limits, style = window(q), options(q)
    plot = figure_options(style, limits, q.get("mode", ["spectrum"])[0])
    xlabel, traces = series(path, style.get("palette"), strict=True, all_traces=True)
    ser = clipped(traces, limits, 3)
    found = selected_peaks(ser[0], None, style)
    receipt = describe(xlabel, limits, style)
    base = os.path.splitext(os.path.basename(path))[0]

    # 图：用与预览同一套渲染，保证"报告里的图就是屏幕上看到的图"
    with tempfile.TemporaryDirectory(prefix="crystal-report-") as directory:
        png = os.path.join(directory, "_report.png")
        J.render_png(png, ser, plot.get("title_text") or base,
                     plot.get("x_label") or xlabel or "X", plot.get("y_label") or "Intensity",
                     plot=plot, width=1600, height=1000)
        with open(png, "rb") as fh:
            img64 = base64.b64encode(fh.read()).decode("ascii")

    # 峰表
    top = max([p.get("y", 0) for p in found] or [1]) or 1
    rows = []
    for i, p in enumerate(found, 1):
        rows.append(
            "<tr><td>%d</td><td>%.8g</td><td>%.8g</td><td>%.8g</td><td>%.8g</td>"
            "<td>%.8g</td><td>%.4g</td></tr>"
            % (i, p.get("x", 0), p.get("y", 0), p.get("base", 0),
               p.get("prominence", 0), p.get("fwhm", 0), p.get("y", 0) / top))

    scope = f"{limits[0]:.12g} – {limits[1]:.12g}" if limits else "全谱"
    title = base + " · 分析报告"
    html = """<!DOCTYPE html>
<html lang="zh"><head><meta charset="utf-8"><title>%(title)s</title>
<style>
body{font-family:"Microsoft YaHei UI","Segoe UI",sans-serif;max-width:900px;margin:32px auto;
     color:#17212e;line-height:1.7;padding:0 16px}
h1{font-size:22px;border-bottom:2px solid #1a5fb4;padding-bottom:8px}
h2{font-size:15px;margin-top:26px;color:#1a5fb4}
.meta{color:#5b6979;font-size:12px}
img{max-width:100%%;border:1px solid #d5dce6;border-radius:4px}
table{border-collapse:collapse;width:100%%;font-size:12.5px;margin-top:8px}
th,td{border-bottom:1px solid #e3e8f0;padding:5px 8px;text-align:right}
th{background:#f7f9fc;color:#5b6979;font-weight:600}
th:first-child,td:first-child{text-align:left}
code{background:#f7f9fc;padding:1px 5px;border-radius:3px;font-size:12px}
footer{margin-top:28px;color:#8a97a6;font-size:11.5px;border-top:1px solid #e3e8f0;padding-top:10px}
</style></head><body>
<h1>%(title)s</h1>
<p class="meta">生成时间 %(when)s ・ 工具版本 %(ver)s ・ 模板 %(style)s</p>

<h2>光谱</h2>
<img src="data:image/png;base64,%(img)s" alt="spectrum">

<h2>峰表（%(n)d 个）</h2>
<table><tr><th>#</th><th>峰位</th><th>峰高</th><th>基线</th><th>净峰高</th>
<th>半高全宽</th><th>相对强度</th></tr>%(rows)s</table>

<h2>方法与复现</h2>
<p>源文件：<code>%(src)s</code><br>
横轴：%(axis)s，范围 <code>%(scope)s</code> %(unit)s<br>
峰表来自首通道 <code>%(label)s</code>，区间内 %(count)d 个点。<br>
找峰参数：最小间距 <code>%(dist).12g</code> %(unit)s，阈值 <code>%(threshold).12g%%</code><br>
预处理：平滑窗口 %(smooth)d，基线 %(baseline)s，归一化 %(normalize)s。<br>
渲染：PNG 1600×1000</p>

<footer>本报告由晶体数据处理工具自动生成，图片已内嵌，单文件可转发。</footer>
</body></html>""" % {
        "title": escape(title), "when": _stamp(), "ver": escape(str(J._MANUAL_VERSION)),
        "style": escape(str(q.get("style", ["journal"])[0])), "img": img64, "n": len(found),
        "rows": "".join(rows), "src": escape(os.path.basename(path)),
        "axis": escape(xlabel or "未标注"), "scope": scope,
        "unit": receipt["x_unit"] or "（单位未标注）",
        "label": escape(str(ser[0][0])), "count": len(ser[0][1]),
        "dist": receipt["dist"], "threshold": receipt["thresh"],
        "smooth": plot["smooth_window"], "baseline": escape(str(plot["baseline"])),
        "normalize": escape(str(plot["normalize"])),
    }

    name = "%s_报告_%s.html" % (base, time.strftime("%Y%m%d-%H%M%S"))
    out_dir = os.path.join(J.data_root(create=False), "分析结果")
    with export_target(out_dir, name) as (temporary, final):
        temporary.write_text(html, encoding="utf-8", newline="\n")
    return {"path": str(final), "bytes": len(html.encode("utf-8")), "peaks": len(found), **receipt}


ROUTES = {
    ("GET", "/api/report"): report,
}
