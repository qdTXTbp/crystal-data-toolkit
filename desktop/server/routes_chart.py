# -*- coding: utf-8 -*-
"""/api/chart —— 图型切换（stem / scatter / bar / box / waterfall / mirror）。

图表本体在 charts.py（纯 SVG 生成，无 GUI 依赖），这里只做"数据 → 图形参数"的翻译。
"""
import os
import tempfile

import charts

from .core import STATE, series, active_spectrum


def _need(n, have, what):
    if have < n:
        raise ValueError("这条文件只有 %d 条曲线，%s 需要 %d 条" % (have, what, n))


def _peaks(xs, ys, limit=8):
    import jws2csv as J
    found = J.find_peaks(xs, ys, 20.0, thresh_pct=5)
    found.sort(key=lambda p: p.get("y", 0), reverse=True)
    return found[:limit]


def _ternary(q, path):
    """把一张三列（A,B,C）成分表画成三元相图。

    每行会被归一到和为 1；行内不是三个数字的跳过。
    少于 3 个有效点就报错——只画两三个点的三角图没有意义。
    """
    import csv as _csv

    title = str(q.get("title", [""])[0])
    labels = q.get("labels", [""])[0]
    if labels:
        labs = tuple(x.strip() for x in labels.split(","))[:3]
    else:
        labs = ("A", "B", "C")

    if not path.lower().endswith((".csv", ".txt", ".dat", ".tsv")):
        raise ValueError("三元图需要一张三列成分表（CSV/TXT），当前文件不是")
    import os as _os
    if not _os.path.isfile(path):
        raise ValueError("三元图需要一张三列成分表（CSV/TXT），这个文件不存在：%s"
                         % _os.path.basename(path))

    pts = []
    with open(path, "r", encoding="utf-8-sig", errors="replace", newline="") as fh:
        for row in _csv.reader(fh):
            nums = []
            for cell in row[:3]:
                try:
                    nums.append(float(str(cell).strip()))
                except Exception:      # noqa: BLE001
                    break
            if len(nums) != 3:
                continue
            total = sum(nums)
            if total <= 0:
                continue
            pts.append(tuple(v / total for v in nums))

    if len(pts) < 3:
        raise ValueError("有效成分行不足 3 行（每行需要前三个数是数字）")

    svg = charts.ternary_svg(pts, labels=labs, title=title or "三元相图")
    return svg, len(pts)


def chart(q):
    """把"数据 → 图形参数"翻译成 charts.* 的调用。

    三元图读的是三列成分表（path 指定），其它图型读当前光谱。
    """
    kind = str(q.get("type", ["stem"])[0])
    title = q.get("title", [""])[0]
    explicit = str(q.get("path", [""])[0])

    ternary_pts = None
    if kind == "ternary":
        svg, ternary_pts = _ternary(q, explicit or active_spectrum())
        xlabel = ""
    else:
        path = explicit or active_spectrum()
        xlabel, ser = series(path)
        if not ser:
            raise ValueError("empty spectrum")
        lab, xs, ys, _c = ser[0]
        # 坐标轴范围（绘图工作台的属性面板会传）：
        # 只保留落在区间内的点，导出图就跟着变
        try:
            lo = float(str(q.get("xmin", [""])[0]))
            hi = float(str(q.get("xmax", [""])[0]))
        except Exception:      # noqa: BLE001
            lo = hi = None
        if lo is not None and hi is not None and hi > lo:
            keep = [(x, y) for x, y in zip(xs, ys) if lo <= x <= hi]
            if len(keep) < 3:
                raise ValueError("这个区间里点太少（%d 个），换个范围" % len(keep))
            xs = [k[0] for k in keep]
            ys = [k[1] for k in keep]
    if kind == "ternary":
        pass  # 上面已经算好 svg，直接跳到公共的 PNG 转换
    elif kind == "line":
        # 折线图 = 普通光谱曲线；界面用 /api/preview，但接口对齐后这里也要能给
        import svgkit
        svg, _info = svgkit.plot_svg(
            [(lab, xs, ys, "#1a5fb4")], title=title or lab,
            xlabel=xlabel or "", ylabel="Intensity")
    elif kind == "stem":
        # 峰棒图的标准用法是"峰位列表"，不是连续谱——直接喂整条曲线会变成栅栏
        found = _peaks(xs, ys, limit=40)
        if not found:
            raise ValueError("没找到峰，峰棒图没东西可画")
        svg = charts.stem_svg([p["x"] for p in found], [p["y"] for p in found],
                              title=title or "峰位", xlabel=xlabel or "",
                              ylabel="Intensity")
    elif kind == "scatter":
        step = max(1, len(xs) // 1500)
        pts = list(zip(xs[::step], ys[::step]))
        svg = charts.scatter_svg(pts, title=title, xlabel=xlabel or "", ylabel="Intensity",
                                 fit=False, legend=False)
    elif kind == "bar":
        found = _peaks(xs, ys)
        if not found:
            raise ValueError("没找到峰，柱状图没东西可画")
        cats = ["%.0f" % p["x"] for p in found]
        vals = [round(p.get("y", 0), 1) for p in found]
        svg = charts.bar_svg([("强度", vals)], cats, title=title or "峰强",
                             xlabel="峰位", ylabel="强度")
    elif kind == "box":
        n = max(2, min(8, int(q.get("bins", ["5"])[0])))
        size = max(1, len(xs) // n)
        groups = [ys[i * size:(i + 1) * size] for i in range(n)]
        labels = ["%.0f–%.0f" % (xs[i * size], xs[min(len(xs) - 1, (i + 1) * size - 1)])
                  for i in range(n)]
        svg = charts.box_svg(groups, labels=labels, title=title or "分段分布",
                             ylabel="Intensity")
    elif kind == "waterfall":
        _need(2, len(ser), "瀑布图")
        svg = charts.waterfall_svg([(s[0], s[1], s[2]) for s in ser],
                                   title=title, xlabel=xlabel or "", ylabel="Intensity")
    elif kind == "mirror":
        _need(2, len(ser), "镜像图")
        a, b = ser[0], ser[1]
        svg = charts.mirror_svg((a[0], a[1], a[2]), (b[0], b[1], b[2]),
                                title=title, xlabel=xlabel or "",
                                ylabel_top=a[0], ylabel_bottom=b[0])
    elif kind == "polar":
        # 极坐标：把 2θ 映射成角度、强度映射成半径，看取向/周期结构
        import math
        rmax = max(ys) or 1.0
        step = max(1, len(xs) // 360)
        ang = [(v % 360.0) for v in xs[::step]]
        rad = [(v / rmax) for v in ys[::step]]
        svg = charts.polar_svg(ang, rad, title=title or "极坐标",
                               width_mm=110.0, height_mm=110.0)
    elif kind == "diffraction":
        # 衍射图：实测谱当作 observed，峰位标记走 calculated=None
        # 形参是 (observed, calculated, difference, ...)，observed 要的是点列
        step = max(1, len(xs) // 2000)
        obs = [(float(a), float(b)) for a, b in zip(xs[::step], ys[::step])]
        svg = charts.diffraction_svg(obs, title=title or "衍射图",
                                     xlabel=xlabel or "2θ (deg)")
    elif kind == "heatmap":
        # 二维热图：把一维谱折叠成 n 行，看强度随区间的变化
        n = max(2, min(64, int(q.get("bins", ["16"])[0])))
        size = max(2, len(xs) // n)
        rows = []
        for i in range(n):
            chunk = ys[i * size:(i + 1) * size]
            if len(chunk) < 2:
                continue
            rows.append([round(float(v), 3) for v in chunk])
        if not rows:
            raise ValueError("点数太少，铺不成热图")
        svg = charts.heatmap_svg(rows, title=title or "强度热图", ylabel="区间")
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
                return fh.read()
    out = {"type": kind, "svg": svg}
    if ternary_pts is not None:
        out["points"] = ternary_pts
    return out




def chart_export(q):
    """把指定图型渲染后直接落盘（绘图工作台的"导出"按钮用）。

    复用 chart() 本身，保证"看到的"和"导出的"是同一套渲染；
    fmt=svg 存文本，fmt=png 走光栅化。
    """
    import time
    from .export_destination import export_target

    fmt = str(q.get("fmt", ["png"])[0]).lower()
    if fmt not in ("png", "svg"):
        raise ValueError("只支持 png / svg")

    # 分开取：fmt=svg 拿 dict（含 svg 文本），fmt=png 拿原始字节
    out = chart(dict(q, fmt=[fmt]))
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
        else:
            temporary.write_bytes(out)
    return {"saved": str(final), "fmt": fmt, "type": kind}


ROUTES = {
    ("GET", "/api/chart"): chart,
    ("GET", "/api/chart/export"): chart_export,
}
