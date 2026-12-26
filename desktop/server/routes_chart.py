# -*- coding: utf-8 -*-
"""/api/chart —— 图型切换（stem / scatter / bar / box / waterfall / mirror）。

图表本体在 charts.py（纯 SVG 生成，无 GUI 依赖），这里只做"数据 → 图形参数"的翻译。
"""
import base64
import math
import os
import tempfile

import charts

from .core import series, active_spectrum
from .curve_query import (axis_key, check_export, clipped, describe, explicit_paths,
                          export_scope, options, selected_peaks, window)


def _need(n, have, what):
    if have < n:
        raise ValueError("这条文件只有 %d 条曲线，%s 需要 %d 条" % (have, what, n))


def _spectra(q, kind, path, limits):
    paths = explicit_paths(q)
    if paths is None:
        axis, traces = series(path, strict=True, all_traces=True)
        multi = kind in ("waterfall", "mirror")
        return axis, clipped(traces if multi else traces[:1], limits, 3)
    if kind not in ("waterfall", "mirror"):
        raise ValueError("仅瀑布图与镜像图支持多文件，请核对图型。")
    _need(2, len(paths), "镜像图" if kind == "mirror" else "瀑布图")
    if kind == "mirror" and len(paths) != 2:
        raise ValueError("镜像图需要 2 条光谱，请仅勾选两条。")
    traces, axis = [], None
    for item in paths:
        label, data = series(item, strict=True, all_traces=True)
        if len(data) != 1:
            raise ValueError(f"{os.path.basename(item)} 包含多条曲线，请先指定单一通道。")
        if traces and axis_key(axis) != axis_key(label):
            raise ValueError("所选谱的横轴或单位不一致，请先统一坐标与单位。")
        axis = label
        _, xs, ys, color = data[0]
        traces.append((os.path.splitext(os.path.basename(item))[0], xs, ys, color))
    return axis, clipped(traces, limits, 3)


def _peaks(trace, style, limit=8):
    found = selected_peaks(trace, None, style)
    found.sort(key=lambda p: p.get("y", 0), reverse=True)
    return found[:limit]


def _ternary(q, path):
    """把一张三列（A,B,C）成分表画成三元相图。

    每行会被归一到和为 1；行内不是三个数字的跳过。
    少于 3 个有效点就报错——只画两三个点的三角图没有意义。
    """
    from pathlib import Path
    from core.curve_import import records

    title = str(q.get("title", [""])[0])
    labels = q.get("labels", [""])[0]
    if labels:
        labs = tuple(x.strip() for x in labels.split(","))
        if len(labs) != 3 or not all(labs):
            raise ValueError("请提供三个独立的组分标签。")
    else:
        labs = ("A", "B", "C")

    if not path.lower().endswith((".csv", ".txt", ".dat", ".tsv")):
        raise ValueError("三元图需要一张三列成分表（CSV/TXT），当前文件不是")
    import os as _os
    if not _os.path.isfile(path):
        raise ValueError("三元图需要一张三列成分表（CSV/TXT），这个文件不存在：%s"
                         % _os.path.basename(path))

    pts = []
    for line, row in records(Path(path).read_bytes(), detect_instrument=False):
        try:
            nums = [float(v) for v in row[:3]]
        except ValueError:
            if not pts:  # header
                continue
            raise ValueError(f"第 {line} 行成分不是有效数值。") from None
        total = sum(nums)
        if len(nums) != 3 or any(v < 0 for v in nums) or not math.isfinite(total) or total <= 0:
            raise ValueError(f"第 {line} 行需要三个非负成分，且总和大于零。")
        pts.append(tuple(v / total for v in nums))

    if len(pts) < 3:
        raise ValueError("有效成分行不足 3 行（每行需要前三个数是数字）")

    svg = charts.ternary_svg(pts, labels=labs, title=title or "三元相图")
    return svg, len(pts)


@charts.native_svg()
def chart(q):
    """把"数据 → 图形参数"翻译成 charts.* 的调用。

    三元图读的是三列成分表（path 指定），其它图型读当前光谱。
    """
    kind = str(q.get("type", ["stem"])[0])
    title = q.get("title", [""])[0]
    explicit = str(q.get("path", [""])[0])

    if "expected" in q and explicit and active_spectrum(q) != explicit:
        raise ValueError("当前曲线与请求的文件不一致，请重新选择。")
    path = explicit or active_spectrum(q)
    limits, style = window(q), options(q)
    metadata = q.get("fmt") == ["png"] and q.get("meta") == ["1"]
    scope = export_scope(q, chart=True) if metadata else None
    ternary_pts = None
    if kind == "ternary":
        if limits or "paths" in q:
            raise ValueError("三元图使用整张成分表，请清除区间和多文件选择。")
        svg, ternary_pts = _ternary(q, path)
        xlabel = ""
    else:
        xlabel, ser = _spectra(q, kind, path, limits)
        lab, xs, ys, _c = ser[0]
    if kind == "ternary":
        pass  # 上面已经算好 svg，直接跳到公共的 PNG 转换
    elif kind == "line":
        # 折线图 = 普通光谱曲线；界面用 /api/preview，但接口对齐后这里也要能给
        import svgkit
        svg, _info = svgkit.plot_svg(
            [(lab, xs, ys, "#1a5fb4")], title=title or lab,
            xlabel=xlabel or "", ylabel="Intensity", x_range=limits, full_resolution=True)
    elif kind == "stem":
        # 峰棒图的标准用法是"峰位列表"，不是连续谱——直接喂整条曲线会变成栅栏
        found = _peaks(ser[0], style, limit=40)
        if not found:
            raise ValueError("没找到峰，峰棒图没东西可画")
        svg = charts.stem_svg([p["x"] for p in found], [p["y"] for p in found],
                              title=title or "峰位", xlabel=xlabel or "",
                              ylabel="Intensity")
    elif kind == "scatter":
        pts = list(zip(xs, ys))
        svg = charts.scatter_svg(pts, title=title, xlabel=xlabel or "", ylabel="Intensity",
                                 fit=False, legend=False)
    elif kind == "bar":
        found = _peaks(ser[0], style)
        if not found:
            raise ValueError("没找到峰，柱状图没东西可画")
        cats = ["%.7g" % p["x"] for p in found]
        vals = [p["y"] for p in found]
        svg = charts.bar_svg([("强度", vals)], cats, title=title or "峰强",
                             xlabel=xlabel or "峰位", ylabel="强度")
    elif kind == "box":
        n = min(len(xs), max(2, min(8, int(q.get("bins", ["5"])[0]))))
        edges = [i * len(xs) // n for i in range(n + 1)]
        groups = [ys[a:b] for a, b in zip(edges, edges[1:])]
        labels = ["%.6g–%.6g" % (xs[a], xs[b - 1])
                  for a, b in zip(edges, edges[1:])]
        svg = charts.box_svg(groups, labels=labels, title=title or "分段分布",
                             ylabel="Intensity")
    elif kind == "waterfall":
        _need(2, len(ser), "瀑布图")
        svg = charts.waterfall_svg([(s[0], s[1], s[2]) for s in ser],
                                   title=title, xlabel=xlabel or "", ylabel="Intensity")
    elif kind == "mirror":
        _need(2, len(ser), "镜像图")
        if len(ser) != 2:
            raise ValueError("镜像图需要 2 条光谱，请仅勾选两条。")
        a, b = ser
        svg = charts.mirror_svg((a[0], a[1], a[2]), (b[0], b[1], b[2]),
                                title=title, xlabel=xlabel or "",
                                ylabel_top=a[0], ylabel_bottom=b[0])
    elif kind == "polar":
        # 极坐标：把 2θ 映射成角度、强度映射成半径，看取向/周期结构
        if min(ys) < 0:
            raise ValueError("极坐标半径不能为负，请选择强度非负的区间。")
        ang = [v % 360.0 for v in xs]
        svg = charts.polar_svg(ang, ys, mode="line", title=title or "极坐标",
                               width_mm=110.0, height_mm=110.0)
    elif kind == "diffraction":
        # 衍射图：实测谱当作 observed，峰位标记走 calculated=None
        # 形参是 (observed, calculated, difference, ...)，observed 要的是点列
        obs = list(zip(xs, ys))
        svg = charts.diffraction_svg(obs, title=title or "衍射图",
                                     xlabel=xlabel or "2θ (deg)")
    elif kind == "heatmap":
        # 二维热图：把一维谱折叠成 n 行，看强度随区间的变化
        n = max(2, min(64, int(q.get("bins", ["16"])[0])))
        if len(xs) < 4:
            raise ValueError("一维折叠热图至少需要 4 个数据点。")
        size = max(2, math.ceil(len(xs) / n))
        rows = [list(ys[i:i + size]) for i in range(0, len(xs), size)]
        rows[-1].extend([None] * (size - len(rows[-1])))
        svg = charts.heatmap_svg(rows, title=title or "强度热图（一维折叠）",
                                 xlabel="段内点序号", ylabel="区间序号", smooth=1)
    else:
        raise ValueError("不认识的图型：%s" % kind)

    if not isinstance(svg, str) or "<svg" not in svg:
        raise RuntimeError("charts 没有返回 SVG")

    # fmt=png：用项目自带的 SVG 光栅器转一张位图，给不方便渲染 SVG 的客户端（Flutter）用
    if q.get("fmt", ["svg"])[0] == "png":
        import svgpreview

        with tempfile.TemporaryDirectory(prefix="crystal-chart-") as directory:
            tmp = os.path.join(directory, "chart.png")
            svgpreview.render(svg, tmp, scale=2)
            with open(tmp, "rb") as fh:
                png = fh.read()
            if scope is None:
                return png
            check_export({**q, "confirmation": [scope["confirmation"]]}, chart=True)
            return {"png": base64.b64encode(png).decode("ascii"),
                    "chart_preview": scope["chart_preview"], **describe(xlabel, limits, style)}
    out = {"type": kind, "svg": svg, "window": list(limits) if limits else None}
    if ternary_pts is not None:
        out["points"] = ternary_pts
    return out




def chart_export(q):
    """把指定图型渲染后直接落盘（绘图工作台的"导出"按钮用）。

    复用 chart() 本身，保证"看到的"和"导出的"是同一套渲染；
    SVG 为矢量，PNG 与 PDF 共用相同的图形描述。
    """
    import time
    from .export_destination import export_target

    fmt = str(q.get("fmt", ["png"])[0]).lower()
    if fmt not in ("png", "svg", "pdf"):
        raise ValueError("只支持 png / svg / pdf")
    check_export(q, chart=True)
    out = chart(dict(q, fmt=["svg" if fmt == "pdf" else fmt], meta=["0"]))
    kind = out.get("type", "chart") if isinstance(out, dict) else str(q.get("type", ["chart"])[0])
    try:
        import jws2csv as _J
        root = _J.data_root(create=False)
    except Exception:      # noqa: BLE001
        root = os.getcwd()
    out_dir = os.path.join(root, "导出")
    name = "图_%s_%s.%s" % (kind, time.strftime("%Y%m%d-%H%M%S"), fmt)
    with export_target(out_dir, name) as (temporary, final):
        if fmt == "svg":
            temporary.write_text(out["svg"], encoding="utf-8", newline="")
        elif fmt == "pdf":
            import svgpreview
            from PIL import Image
            with tempfile.TemporaryDirectory(prefix="crystal-chart-") as directory:
                png = os.path.join(directory, "chart.png")
                svgpreview.render(out["svg"], png, scale=300 / (25.4 * 3.6))
                with Image.open(png) as image:
                    image.convert("RGB").save(temporary, "PDF", resolution=300.0)
        else:
            temporary.write_bytes(out)
        check_export(q, chart=True)
    return {"saved": str(final), "path": str(final), "fmt": fmt, "type": kind}


ROUTES = {
    ("GET", "/api/chart"): chart,
    ("GET", "/api/chart/export"): chart_export,
}
