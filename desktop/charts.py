# -*- coding: utf-8 -*-
"""扩展图表（v3.1）：三元图 / 热图 / 箱线图 / 瀑布图 / 峰棒图。

为什么自己画 SVG 而不引 matplotlib：打包用的是 --onefile 且排除 numpy/matplotlib，
引入任何一个都会让 exe 从 34 MB 涨到 200 MB 以上。参考零依赖 SVG 库（如 limn）的做法，
只输出矢量文本，既能投稿也能在 Illustrator/Inkscape 里改。

所有函数返回 SVG 字符串；尺寸、配色、字体沿用 svgkit 的期刊模板。
"""

import math
from contextlib import contextmanager
from contextvars import ContextVar

from svgkit import (OKABE_ITO, FONT_STACK, PRESETS, nice_ticks, _esc, _fmt)

# ---------------------------------------------------------------- 后端开关
# v4.1：默认走 matplotlib（成熟引擎）；不可用时自动退回本文件的纯 SVG 实现。
_BACKEND = "mpl"
_MPL = None
_NATIVE = ContextVar("desktop_native_svg", default=False)


@contextmanager
def native_svg():
    """Use the SVG subset supported by svgpreview for this request only."""
    token = _NATIVE.set(True)
    try:
        yield
    finally:
        _NATIVE.reset(token)


def backend(name=None):
    global _BACKEND
    if name is not None:
        if name not in ("mpl", "svg"):
            raise ValueError("后端只能是 mpl 或 svg")
        _BACKEND = name
    return _BACKEND


def _mpl():
    global _MPL
    if _NATIVE.get() or _BACKEND != "mpl":
        return None
    if _MPL is None:
        try:
            import mplcharts as _m
            _MPL = _m
        except Exception:      # noqa: BLE001
            _MPL = False
    return _MPL or None


__all__ = ["ternary_svg", "heatmap_svg", "box_svg", "waterfall_svg", "stem_svg",
           "VIRIDIS", "colormap"]

# 简化版 viridis（9 个停靠点，线性插值）。科研热图默认配色，色盲友好且转灰度仍单调。
VIRIDIS = [(68, 1, 84), (72, 40, 120), (62, 74, 137), (49, 104, 142),
           (38, 130, 142), (31, 158, 137), (53, 183, 121), (109, 205, 89),
           (180, 222, 44), (253, 231, 37)]


def colormap(t, stops=None):
    """t∈[0,1] → "#rrggbb"。超出范围会被夹住，不会报错（数据常有轻微越界）。"""
    stops = stops or VIRIDIS
    t = 0.0 if t < 0 else (1.0 if t > 1 else float(t))
    pos = t * (len(stops) - 1)
    i = min(len(stops) - 2, int(pos))
    f = pos - i
    a, b = stops[i], stops[i + 1]
    rgb = [int(round(a[k] + (b[k] - a[k]) * f)) for k in range(3)]
    return "#%02x%02x%02x" % tuple(rgb)


def _svg_head(w, h, font_size):
    """width/height 用 mm（决定物理尺寸），viewBox 用绘图坐标（= mm × 3.6）。

    这两个数必须一一对应：第一版 viewBox 写成了 w×0.36，而所有坐标都按 w×3.6 算，
    结果整张图被放大 10 倍、跑到画布外面。
    """
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%gmm" height="%gmm" '
            'viewBox="0 0 %g %g">' % (w, h, w * 3.6, h * 3.6))


def _text(x, y, s, size, anchor="middle", fill="#111", weight="normal"):
    return ('<text x="%.2f" y="%.2f" font-family="%s" font-size="%.2f" '
            'text-anchor="%s" fill="%s" font-weight="%s">%s</text>'
            % (x, y, FONT_STACK, size, anchor, fill, weight, _esc(s)))


# ---------------------------------------------------------------- 三元图
def ternary_svg(points, labels=("A", "B", "C"), title="",
                width_mm=90.0, height_mm=84.0, font_size=8.0,
                corners=None, grid_step=0.1, apex_colors=None, groups=None):
    """三元成分图（a+b+c=1）。

    points: [(a, b, c, 标签或 None), ...] 或 [(a,b,c), ...]；
    顶点按 左下=A、右下=B、上=C 布置（与岩石学里的 ACF/An–Ab–Or 图一致）。
    返回 SVG 文本。三点之和与 1 相差超过 1e-6 直接报错——成分数据最容易在这里出错。
    """
    if groups is not None:
        if len(groups) != len(points) or any(not isinstance(g, str) or not g.strip() for g in groups):
            raise ValueError("每个成分点必须对应一个分组。")
        names = list(dict.fromkeys(groups))
        if len(names) > len(OKABE_ITO):
            raise ValueError("三元图最多区分 8 组，请筛选组别后再绘制。")
    else:
        names = []
    W, H = width_mm * 3.6, height_mm * 3.6
    # 左右各留够顶点标签的宽度，否则右侧的 Ab 会被画到画布外
    pad_l, pad_r = 40.0, 34.0
    pad_t = 42.0 if title else 28.0
    def char_width(s):
        return sum(.65 if ord(c)<128 else 1.0 for c in s)
    if len(labels) != 3 or any(not isinstance(k,str) or not k.strip() or not k.isprintable() or
                               char_width(k) > 15 for k in labels):
        raise ValueError("请提供三个简短的组分名称（每项不超过 15 个汉字）。")
    if any(not name.isprintable() or char_width(name)>18 for name in names):
        raise ValueError("请缩短分组名称，单组最多 18 个汉字。")
    columns = max(1, min(len(names), 4, int((W-12) // (15+font_size*max(map(char_width,names),default=0)))))
    key_height = math.ceil(len(names)/columns)*(font_size*1.65)
    pad_b = 32.0 + key_height
    side = min(W - pad_l - pad_r, (H - pad_t - pad_b) / (math.sqrt(3) / 2.0))
    if side < 100:
        raise ValueError("三元图空间不足，请减少组别或缩短分组名称。")
    pad_l = (W-side)/2
    h = side * math.sqrt(3) / 2.0
    ax, ay = pad_l, pad_t + h              # A：左下
    bx, by = pad_l + side, pad_t + h       # B：右下
    cx, cy = pad_l + side / 2.0, pad_t     # C：上

    def to_xy(a, b, c):
        if any(not math.isfinite(v) or v < 0 for v in (a,b,c)):
            raise ValueError("三元组必须为非负有限数值。")
        s = a + b + c
        if abs(s - 1.0) > 1e-6:
            raise ValueError("三元组之和必须为 1（收到 %.6f）" % s)
        return (a * ax + b * bx + c * cx, a * ay + b * by + c * cy)

    out = [_svg_head(width_mm, height_mm, font_size)]
    out.append('<rect width="100%" height="100%" fill="#ffffff"/>')
    # 网格：三组等值线
    gl = []
    steps = int(round(1.0 / grid_step))
    for k in range(1, steps):
        t = k * grid_step
        gl.append(to_xy(1 - t, t, 0) + to_xy(1 - t, 0, t))     # a = 1-t
        gl.append(to_xy(0, 1 - t, t) + to_xy(t, 1 - t, 0))     # b = 1-t
        gl.append(to_xy(t, 0, 1 - t) + to_xy(0, t, 1 - t))     # c = 1-t
    # 每条网格线存的是 4 个数（两个端点），直接按四元组解包
    for seg in gl:
        x1, y1, x2, y2 = seg
        out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#dfe4ea" '
                   'stroke-width="0.5"/>' % (x1, y1, x2, y2))
    # 外框
    out.append('<polygon points="%.2f,%.2f %.2f,%.2f %.2f,%.2f" fill="none" '
               'stroke="#333" stroke-width="0.9"/>' % (ax, ay, bx, by, cx, cy))
    # Each side is labelled in the direction of its increasing component.
    # Labels sit outside the triangle, with the same convention in PDF and SVG.
    for k in range(1, 5):
        t = k / 5
        for pos, dx, dy, anchor in (
            (to_xy(t, 0, 1-t), -5, 2, "end"),
            (to_xy(1-t, t, 0), 0, 10, "middle"),
            (to_xy(0, 1-t, t), 5, 2, "start"),
        ):
            out.append(_text(pos[0]+dx, pos[1]+dy, f"{k*20}%", font_size*.84, anchor, fill="#454e5c"))
    for x, y, label in ((ax, ay+22, labels[0]), (bx, by+22, labels[1]), (cx, cy-9, labels[2])):
        fs = min(font_size*1.12, .84*side/char_width(label))
        safe_x = max(6+fs*char_width(label)/2, min(x,W-6-fs*char_width(label)/2))
        out.append(_text(safe_x, y, label, fs, weight="600"))
    if title:
        out.append(_text(W / 2, 14, title, min(font_size*1.15, (W-12)/max(1,char_width(title))),weight="600"))
    colors = apex_colors or OKABE_ITO

    def symbol(x, y, j):
        colour = colors[j % len(colors)]
        stroke = "#26344d" if colour in ("#F0E442", "#56B4E9", "#E69F00") else "#fff"
        attrs = 'fill="%s" stroke="%s" stroke-width="0.64"' % (colour, stroke)
        if not j:
            return '<circle cx="%.2f" cy="%.2f" r="3.2" %s/>' % (x, y, attrs)
        sides, angle = [(3,-90), (4,-45), (4,0), (3,90), (5,-90), (3,0), (3,180)][j-1]
        polygon = []
        for corner in range(sides):
            rad = math.radians(angle+360*corner/sides)
            polygon.append("%.2f,%.2f" % (x+4*math.cos(rad), y+4*math.sin(rad)))
        return '<polygon points="%s" %s/>' % (" ".join(polygon), attrs)

    for j, name in enumerate(names):
        row, col = divmod(j, columns)
        x = 13 + col * (W-12)/columns
        y = ay+30 + (row+.5)*font_size*1.65
        out.append(symbol(x,y,j))
        out.append(_text(x+7, y+font_size*.34, name, font_size, "start"))
    for idx, item in enumerate(points):
        if len(item) >= 3:
            a, b, c = item[0], item[1], item[2]
            lab = item[3] if len(item) > 3 else None
        else:
            raise ValueError("每个点至少要有 3 个分量")
        x, y = to_xy(float(a), float(b), float(c))
        # Colour must carry meaning: never imply a group based on row order.
        if groups is None and apex_colors:
            out.append('<circle cx="%.2f" cy="%.2f" r="3.2" fill="%s" stroke="#fff" '
                       'stroke-width="0.6"/>' % (x, y, colors[idx % len(colors)]))
        else:
            out.append(symbol(x, y, names.index(groups[idx]) if names else 0))
        if lab:
            out.append(_text(x + 5, y - 4, lab, font_size * 0.9, "start"))
    out.append("</svg>")
    return "\n".join(out)


# ---------------------------------------------------------------- 热图 / 等高线
def _bilinear_upsample(matrix, factor):
    """双线性放大矩阵，用来把块状热图画得顺眼（factor=2 表示每格变 2×2）。"""
    if factor <= 1:
        return matrix
    rows, cols = len(matrix), len(matrix[0])
    out = []
    for r in range((rows - 1) * factor + 1):
        fr = r / float(factor)
        r0 = min(rows - 1, int(fr))
        r1 = min(rows - 1, r0 + 1)
        tr = fr - r0
        row = []
        for c in range((cols - 1) * factor + 1):
            fc = c / float(factor)
            c0 = min(cols - 1, int(fc))
            c1 = min(cols - 1, c0 + 1)
            tc = fc - c0
            a = float(matrix[r0][c0]) * (1 - tc) + float(matrix[r0][c1]) * tc
            b = float(matrix[r1][c0]) * (1 - tc) + float(matrix[r1][c1]) * tc
            row.append(a * (1 - tr) + b * tr)
        out.append(row)
    return out


def heatmap_svg(matrix, x_range=None, y_range=None, title="",
                xlabel="", ylabel="", width_mm=110.0, height_mm=92.0,
                font_size=8.0, show_contours=False, levels=6, colorbar=True,
                smooth=2):
    _m = _mpl()
    if _m is not None:
        return _m.heatmap_svg(matrix, x_range=x_range, y_range=y_range,
                              title=title, xlabel=xlabel, ylabel=ylabel,
                              width_mm=width_mm, height_mm=height_mm,
                              font_size=font_size, colorbar=colorbar)
    """二维热图（拉曼面扫 / XRD 2D 都靠它）。

    matrix[r][c]：r 沿 y、c 沿 x。x_range / y_range 不给就按像素索引。
    show_contours=True 时叠加等值线——热图单纯看颜色分不清峰位，加线才能读数。
    """
    rows = len(matrix)
    cols = len(matrix[0]) if rows else 0
    if not rows or not cols:
        raise ValueError("热图矩阵为空")
    x_range = x_range or (0.0, float(cols - 1))
    y_range = y_range or (0.0, float(rows - 1))
    # 先双线性放大：原矩阵格子少时（面扫常见 13×21）直接画会是一块块色砖，
    # 放大后颜色过渡连续，观感接近商业绘图软件；values 仍按原始矩阵统计，颜色不被插值污染。
    _raw = [row[:] for row in matrix]
    if any(len(row) != cols for row in _raw):
        raise ValueError("热图各行的列数不一致。")
    masked = any(v is None for row in _raw for v in row)
    if masked and show_contours:
        raise ValueError("缺失数据的热图不支持等高线。")
    if not masked and smooth and int(smooth) > 1:
        matrix = _bilinear_upsample(_raw, int(smooth))
        rows, cols = len(matrix), len(matrix[0])
    vals = [float(v) for row in _raw for v in row if v is not None]
    if not vals:
        raise ValueError("热图缺少有效数据。")
    lo, hi = min(vals), max(vals)
    span = (hi - lo) or 1.0

    W, H = width_mm * 3.6, height_mm * 3.6
    pad_l, pad_r = 40.0, (52.0 if colorbar else 16.0)
    pad_t, pad_b = (26.0 if title else 14.0), 34.0
    pw, ph = W - pad_l - pad_r, H - pad_t - pad_b
    out = [_svg_head(width_mm, height_mm, font_size)]
    out.append('<rect width="100%" height="100%" fill="#ffffff"/>')
    if title:
        out.append(_text(W / 2.0, pad_t - 10, title, font_size * 1.15, weight="600"))

    cw, ch = pw / cols, ph / rows
    for r in range(rows):
        for c in range(cols):
            if matrix[r][c] is None:
                continue
            t = (float(matrix[r][c]) - lo) / span
            # 行序与数据相反：第 0 行画在最上方
            x = pad_l + c * cw
            y = pad_t + (rows - 1 - r) * ch
            out.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" '
                       'fill="%s"/>' % (x, y, cw + 0.3, ch + 0.3, colormap(t)))

    if show_contours and rows > 2 and cols > 2:
        for k in range(1, int(levels) + 1):
            thr = lo + span * k / (levels + 1.0)
            seg = _marching_segments(matrix, thr)
            for (c0, r0, c1, r1) in seg:
                x1 = pad_l + (c0 + 0.5) * cw
                y1 = pad_t + (rows - 1 - r0 - 0.5) * ch
                x2 = pad_l + (c1 + 0.5) * cw
                y2 = pad_t + (rows - 1 - r1 - 0.5) * ch
                out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" '
                           'stroke="#ffffff" stroke-width="0.5" opacity="0.75"/>'
                           % (x1, y1, x2, y2))

    out.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="none" '
               'stroke="#333" stroke-width="0.8"/>' % (pad_l, pad_t, pw, ph))
    for tick in nice_ticks(x_range[0], x_range[1], 5)[0]:
        if not (x_range[0] <= tick <= x_range[1]):
            continue
        fx = (tick - x_range[0]) / ((x_range[1] - x_range[0]) or 1.0)
        x = pad_l + fx * pw
        out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#333" '
                   'stroke-width="0.6"/>' % (x, pad_t + ph, x, pad_t + ph + 3))
        out.append(_text(x, pad_t + ph + 13, _fmt(tick), font_size * 0.95))
    for tick in nice_ticks(y_range[0], y_range[1], 4)[0]:
        if not (y_range[0] <= tick <= y_range[1]):
            continue
        fy = (tick - y_range[0]) / ((y_range[1] - y_range[0]) or 1.0)
        y = pad_t + ph - fy * ph
        out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#333" '
                   'stroke-width="0.6"/>' % (pad_l - 3, y, pad_l, y))
        out.append(_text(pad_l - 5, y + 3, _fmt(tick), font_size * 0.95, "end"))
    if xlabel:
        out.append(_text(pad_l + pw / 2.0, H - 8, xlabel, font_size))
    if ylabel:
        out.append('<text x="%.2f" y="%.2f" font-family="%s" font-size="%.2f" '
                   'text-anchor="middle" fill="#111" '
                   'transform="rotate(-90 %.2f %.2f)">%s</text>'
                   % (12.0, pad_t + ph / 2.0, FONT_STACK, font_size,
                      12.0, pad_t + ph / 2.0, _esc(ylabel)))

    if colorbar:
        bx0 = pad_l + pw + 14
        bh = ph
        for k in range(60):
            t = k / 59.0
            out.append('<rect x="%.2f" y="%.2f" width="10" height="%.2f" fill="%s"/>'
                       % (bx0, pad_t + bh - (k + 1) * bh / 60.0,
                          bh / 60.0 + 0.4, colormap(t)))
        out.append('<rect x="%.2f" y="%.2f" width="10" height="%.2f" fill="none" '
                   'stroke="#333" stroke-width="0.6"/>' % (bx0, pad_t, bh))
        for tick in nice_ticks(lo, hi, 4)[0]:
            if not (lo <= tick <= hi):
                continue
            fy = (tick - lo) / span
            y = pad_t + bh - fy * bh
            out.append(_text(bx0 + 13, y + 3, _fmt(tick), font_size * 0.9, "start"))
    out.append("</svg>")
    return "\n".join(out)


def _marching_segments(matrix, thr):
    """2×2 单元上用 marching squares 取等值线段（返回格点坐标对）。

    只求"有/无"两种跨越情形，够画参考线；不做拓扑追踪（那需要拼轮廓）。
    """
    rows = len(matrix)
    cols = len(matrix[0])
    segs = []
    for r in range(rows - 1):
        for c in range(cols - 1):
            v00 = float(matrix[r][c]) - thr
            v01 = float(matrix[r][c + 1]) - thr
            v10 = float(matrix[r + 1][c]) - thr
            v11 = float(matrix[r + 1][c + 1]) - thr
            code = (v00 > 0) * 8 + (v01 > 0) * 4 + (v11 > 0) * 2 + (v10 > 0) * 1
            if code in (0, 15):
                continue
            pts = []
            def inter(p, q, x0, y0, x1, y1):
                d = p - q
                t = 0.5 if abs(d) < 1e-12 else p / d
                return (x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
            if (code & 8) != (code & 4):
                pts.append(inter(v00, v01, c, r, c + 1, r))
            if (code & 4) != (code & 2):
                pts.append(inter(v01, v11, c + 1, r, c + 1, r + 1))
            if (code & 2) != (code & 1):
                pts.append(inter(v11, v10, c + 1, r + 1, c, r + 1))
            if (code & 1) != (code & 8):
                pts.append(inter(v10, v00, c, r + 1, c, r))
            if len(pts) >= 2:
                segs.append((pts[0][0], pts[0][1], pts[1][0], pts[1][1]))
                if len(pts) >= 4:
                    segs.append((pts[2][0], pts[2][1], pts[3][0], pts[3][1]))
    return segs


def _quartiles(vals):
    """四分位数（线性插值，与 numpy 默认的 linear 方法一致）。"""
    v = sorted(float(x) for x in vals)
    n = len(v)
    if n == 0:
        raise ValueError("没有数据")
    if n == 1:
        return v[0], v[0], v[0]

    def q(p_):
        pos = (n - 1) * p_
        lo = int(math.floor(pos))
        hi = min(n - 1, lo + 1)
        f = pos - lo
        return v[lo] + (v[hi] - v[lo]) * f

    return q(0.25), q(0.5), q(0.75)


def box_svg(groups, labels=None, title="", ylabel="", width_mm=110.0,
            height_mm=80.0, font_size=8.0, y_range=None, show_outliers=True,
            show_violin=False):
    _m = _mpl()
    if _m is not None:
        return _m.box_svg(groups, labels=labels, title=title, ylabel=ylabel,
                          width_mm=width_mm, height_mm=height_mm,
                          font_size=font_size, show_outliers=show_outliers,
                          show_violin=show_violin)
    """箱线图：每组画 Q1–Q3 箱体、中位线、1.5 IQR 须、离群点。

    须的端点按"1.5 IQR 内的最远数据点"取，而不是画到 1.5 IQR 的理论位置——
    后者会在没有数据的地方凭空画出一条线。
    """
    if not groups:
        raise ValueError("没有分组数据")
    labels = list(labels or ["G%d" % (i + 1) for i in range(len(groups))])
    data = [[float(v) for v in g] for g in groups]
    for g in data:
        if not g:
            raise ValueError("某一组没有数据")
    allv = [v for g in data for v in g]
    lo = min(allv) if y_range is None else float(y_range[0])
    hi = max(allv) if y_range is None else float(y_range[1])
    span = (hi - lo) or 1.0

    W, H = width_mm * 3.6, height_mm * 3.6
    pad_l, pad_r, pad_t, pad_b = 42.0, 14.0, (26.0 if title else 12.0), 32.0
    pw, ph = W - pad_l - pad_r, H - pad_t - pad_b
    out = [_svg_head(width_mm, height_mm, font_size)]
    out.append('<rect width="100%" height="100%" fill="#ffffff"/>')
    if title:
        out.append(_text(W / 2.0, pad_t - 10, title, font_size * 1.15, weight="600"))

    def y_of(v):
        return pad_t + ph - (v - lo) / span * ph

    for tick in nice_ticks(lo, hi, 5)[0]:
        if not (lo <= tick <= hi):
            continue
        y = y_of(tick)
        out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#e6ebf1" '
                   'stroke-width="0.6"/>' % (pad_l, y, pad_l + pw, y))
        out.append(_text(pad_l - 5, y + 3, _fmt(tick), font_size * 0.95, "end"))
    out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#333" '
               'stroke-width="0.9"/>' % (pad_l, pad_t, pad_l, pad_t + ph))

    n = len(data)
    slot = pw / n
    bw = min(slot * 0.55, 42.0)
    for i, g in enumerate(data):
        cx = pad_l + slot * (i + 0.5)
        q1, med, q3 = _quartiles(g)
        iqr = q3 - q1
        lowf, highf = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        inside = [v for v in g if lowf <= v <= highf]
        w_lo = min(inside) if inside else q1
        w_hi = max(inside) if inside else q3
        col = OKABE_ITO[i % len(OKABE_ITO)]
        out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" '
                   'stroke-width="0.9"/>' % (cx, y_of(q3), cx, y_of(w_hi), col))
        out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" '
                   'stroke-width="0.9"/>' % (cx, y_of(q1), cx, y_of(w_lo), col))
        out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" '
                   'stroke-width="0.9"/>' % (cx - bw * 0.25, y_of(w_hi),
                      cx + bw * 0.25, y_of(w_hi), col))
        out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" '
                   'stroke-width="0.9"/>' % (cx - bw * 0.25, y_of(w_lo),
                      cx + bw * 0.25, y_of(w_lo), col))
        out.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="%s" '
                   'fill-opacity="0.25" stroke="%s" stroke-width="0.9"/>'
                   % (cx - bw / 2, y_of(q3), bw, max(0.6, y_of(q1) - y_of(q3)),
                      col, col))
        out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" '
                   'stroke-width="1.6"/>' % (cx - bw / 2, y_of(med), cx + bw / 2,
                      y_of(med), col))
        if show_outliers:
            for v in g:
                if v < lowf or v > highf:
                    out.append('<circle cx="%.2f" cy="%.2f" r="1.8" fill="none" '
                               'stroke="%s" stroke-width="0.7"/>'
                               % (cx, y_of(v), col))
        out.append(_text(cx, pad_t + ph + 13, labels[i], font_size * 0.95))
    if ylabel:
        out.append('<text x="12.0" y="%.2f" font-family="%s" font-size="%.2f" '
                   'text-anchor="middle" fill="#111" '
                   'transform="rotate(-90 12.0 %.2f)">%s</text>'
                   % (pad_t + ph / 2.0, FONT_STACK, font_size, pad_t + ph / 2.0,
                      _esc(ylabel)))
    out.append("</svg>")
    return "\n".join(out)


def waterfall_svg(series, title="", xlabel="", ylabel="", offset=None,
                 width_mm=110.0, height_mm=90.0, font_size=8.0,
                 palette=None, x_range=None, fill=False):
    """瀑布图（多条谱按顺序错开堆叠）——做变温/变浓度序列最直观。

    series: [(标签, xs, ys), ...]；offset 缺省按"每条占 0.85 × 单条幅度"自动算，
    自动算出来的间距会保证相邻两条之间有留白但不过分疏远。
    """
    if not series:
        raise ValueError("没有数据")
    palette = palette or OKABE_ITO
    colors = [palette[i % len(palette)] for i in range(len(series))]

    all_x = [float(v) for _, xs, _ in series for v in xs]
    xlo = min(all_x) if x_range is None else float(x_range[0])
    xhi = max(all_x) if x_range is None else float(x_range[1])

    # 每条自身的幅度
    amps = []
    for _, _, ys in series:
        a = max(ys) - min(ys)
        amps.append(a if a > 0 else 1.0)
    step = offset
    if step is None:
        step = (sum(amps) / len(amps)) * 0.85
    base = []
    for i, (_, _, ys) in enumerate(series):
        shift = i * step - min(ys)
        base.append([v + shift for v in ys])

    ylo = min(min(b) for b in base)
    yhi = max(max(b) for b in base)
    span = (yhi - ylo) or 1.0

    W, H = width_mm * 3.6, height_mm * 3.6
    pad_l, pad_r, pad_t, pad_b = 44.0, 16.0, (26.0 if title else 12.0), 34.0
    pw, ph = W - pad_l - pad_r, H - pad_t - pad_b
    out = [_svg_head(width_mm, height_mm, font_size)]
    out.append('<rect width="100%" height="100%" fill="#ffffff"/>')
    if title:
        out.append(_text(W / 2.0, pad_t - 10, title, font_size * 1.15, weight="600"))

    def X(v):
        return pad_l + (v - xlo) / ((xhi - xlo) or 1.0) * pw

    def Y(v):
        return pad_t + ph - (v - ylo) / span * ph

    for k, (label, xs, ys) in enumerate(series):
        pts = " ".join("%.2f,%.2f" % (X(float(xs[i])), Y(base[k][i]))
                       for i in range(min(len(xs), len(base[k]))))
        if fill:
            poly = pts + " %.2f,%.2f %.2f,%.2f" % (X(float(xs[-1])), Y(ylo),
                                                   X(float(xs[0])), Y(ylo))
            out.append('<polygon points="%s" fill="%s" fill-opacity="0.18"/>'
                       % (poly, colors[k]))
        out.append('<polyline points="%s" fill="none" stroke="%s" '
                   'stroke-width="1.0"/>' % (pts, colors[k]))
        # 左侧标签贴在各自曲线基线附近，比图例更省地方
        out.append(_text(pad_l - 5, Y(base[k][0]) + 3, str(label),
                         font_size * 0.86, "end", colors[k]))

    for tick in nice_ticks(xlo, xhi, 5)[0]:
        if xlo <= tick <= xhi:
            x = X(tick)
            out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#333" '
                       'stroke-width="0.6"/>' % (x, pad_t + ph, x, pad_t + ph + 3))
            out.append(_text(x, pad_t + ph + 13, _fmt(tick), font_size * 0.95))
    out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#333" '
               'stroke-width="0.9"/>' % (pad_l, pad_t + ph, pad_l + pw, pad_t + ph))
    if xlabel:
        out.append(_text(pad_l + pw / 2.0, H - 8, xlabel, font_size))
    if ylabel:
        out.append('<text x="14.0" y="%.2f" font-family="%s" font-size="%.2f" '
                   'text-anchor="middle" fill="#111" '
                   'transform="rotate(-90 14.0 %.2f)">%s</text>'
                   % (pad_t + ph / 2.0, FONT_STACK, font_size, pad_t + ph / 2.0,
                      _esc(ylabel)))
    out.append("</svg>")
    return "\n".join(out)


def stem_svg(xs, ys, title="", xlabel="", ylabel="", width_mm=110.0,
            height_mm=70.0, font_size=8.0, color=None, x_range=None,
            y_range=None, baseline=0.0, labels=None):
    """棒状峰位图（XRD 峰表 / 峰强对比）：竖线 + 顶端圆点，不连线。

    与折线图的区别在于"每根独立"——XRD 峰列表本来就不是连续函数，
    用折线连起来会让人以为中间也有强度。
    """
    xs = [float(v) for v in xs]
    ys = [float(v) for v in ys]
    if not xs or len(xs) != len(ys):
        raise ValueError("x 与 y 必须等长且非空")
    color = color or OKABE_ITO[0]
    xlo = min(xs) if x_range is None else float(x_range[0])
    xhi = max(xs) if x_range is None else float(x_range[1])
    ylo = min(min(ys), baseline) if y_range is None else float(y_range[0])
    yhi = max(ys) if y_range is None else float(y_range[1])
    if yhi <= ylo:
        yhi = ylo + 1.0

    W, H = width_mm * 3.6, height_mm * 3.6
    pad_l, pad_r, pad_t, pad_b = 42.0, 16.0, (26.0 if title else 12.0), 34.0
    pw, ph = W - pad_l - pad_r, H - pad_t - pad_b
    out = [_svg_head(width_mm, height_mm, font_size)]
    out.append('<rect width="100%" height="100%" fill="#ffffff"/>')
    if title:
        out.append(_text(W / 2.0, pad_t - 10, title, font_size * 1.15, weight="600"))

    def X(v):
        return pad_l + (v - xlo) / ((xhi - xlo) or 1.0) * pw

    def Y(v):
        return pad_t + ph - (v - ylo) / ((yhi - ylo) or 1.0) * ph

    y0 = Y(baseline)
    out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#333" '
               'stroke-width="0.9"/>' % (pad_l, y0, pad_l + pw, y0))
    for i in range(len(xs)):
        out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" '
                   'stroke-width="0.9"/>' % (X(xs[i]), y0, X(xs[i]), Y(ys[i]), color))
        out.append('<circle cx="%.2f" cy="%.2f" r="2.2" fill="%s"/>'
                   % (X(xs[i]), Y(ys[i]), color))
        if labels and i < len(labels) and labels[i]:
            out.append(_text(X(xs[i]), Y(ys[i]) - 5, str(labels[i]),
                             font_size * 0.8))
    for tick in nice_ticks(xlo, xhi, 5)[0]:
        if xlo <= tick <= xhi:
            x = X(tick)
            out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#333" '
                       'stroke-width="0.6"/>' % (x, y0, x, y0 + 3))
            out.append(_text(x, pad_t + ph + 13, _fmt(tick), font_size * 0.95))
    for tick in nice_ticks(ylo, yhi, 4)[0]:
        if ylo <= tick <= yhi:
            out.append(_text(pad_l - 5, Y(tick) + 3, _fmt(tick), font_size * 0.95, "end"))
    if xlabel:
        out.append(_text(pad_l + pw / 2.0, H - 8, xlabel, font_size))
    if ylabel:
        out.append('<text x="13.0" y="%.2f" font-family="%s" font-size="%.2f" '
                   'text-anchor="middle" fill="#111" '
                   'transform="rotate(-90 13.0 %.2f)">%s</text>'
                   % (pad_t + ph / 2.0, FONT_STACK, font_size, pad_t + ph / 2.0,
                      _esc(ylabel)))
    out.append("</svg>")
    return "\n".join(out)


# ---------------------------------------------------------------- 散点 / 气泡 / 趋势线
def linear_fit(xs, ys):
    """最小二乘直线拟合，返回 {slope, intercept, r2}。

    r2 用 1 - SS_res/SS_tot；如果 y 全等（SS_tot=0）则 r2 记为 1.0——
    那是一条水平线，拟合完美，报 0 反而会让人以为拟合失败。
    """
    n = len(xs)
    if n != len(ys) or n < 2:
        raise ValueError("拟合至少需要 2 个点，且 x/y 等长")
    mx = sum(xs) / n
    my = sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((xs[i] - mx) * (ys[i] - my) for i in range(n))
    if abs(sxx) < 1e-15:
        return {"slope": 0.0, "intercept": my, "r2": 1.0}
    slope = sxy / sxx
    intercept = my - slope * mx
    ss_tot = sum((y - my) ** 2 for y in ys)
    ss_res = sum((ys[i] - (slope * xs[i] + intercept)) ** 2 for i in range(n))
    r2 = 1.0 if ss_tot < 1e-15 else 1.0 - ss_res / ss_tot
    return {"slope": slope, "intercept": intercept, "r2": r2}


def scatter_svg(points, title="", xlabel="", ylabel="", width_mm=100.0,
                height_mm=80.0, font_size=8.0, x_range=None, y_range=None,
                xerr=None, yerr=None, sizes=None, fit=True, color=None,
                label="", legend=True):
    _m = _mpl()
    if _m is not None:
        return _m.scatter_svg(points, title=title, xlabel=xlabel, ylabel=ylabel,
                              width_mm=width_mm, height_mm=height_mm,
                              font_size=font_size, xerr=xerr, yerr=yerr,
                              fit=fit, color=color, label=label)
    """散点图（可带误差棒 / 气泡大小 / 趋势线）。

    points: [(x, y), ...]；xerr / yerr 与 points 等长的误差序列；
    sizes 给了就画成气泡图（面积正比于数值）。
    """
    pts = [(float(a), float(b)) for a, b in points]
    if not pts:
        raise ValueError("没有数据点")
    if xerr is not None and len(xerr) != len(pts):
        raise ValueError("xerr 长度与点数不一致")
    if yerr is not None and len(yerr) != len(pts):
        raise ValueError("yerr 长度与点数不一致")
    col = color or OKABE_ITO[0]

    xs = [q[0] for q in pts]
    ys = [q[1] for q in pts]
    xlo = min(xs) if x_range is None else float(x_range[0])
    xhi = max(xs) if x_range is None else float(x_range[1])
    ylo = min(ys) if y_range is None else float(y_range[0])
    yhi = max(ys) if y_range is None else float(y_range[1])
    if xhi <= xlo:
        xhi = xlo + 1.0
    if yhi <= ylo:
        yhi = ylo + 1.0

    W, H = width_mm * 3.6, height_mm * 3.6
    pad_l, pad_r = 44.0, 16.0
    pad_t = 30.0 if title else 14.0
    pad_b = 36.0
    pw, ph = W - pad_l - pad_r, H - pad_t - pad_b

    def X(v):
        return pad_l + (v - xlo) / (xhi - xlo) * pw

    def Y(v):
        return pad_t + ph - (v - ylo) / (yhi - ylo) * ph

    out = [_svg_head(width_mm, height_mm, font_size)]
    out.append('<rect width="100%" height="100%" fill="#ffffff"/>')
    if title:
        out.append(_text(W / 2.0, 16.0, title, font_size * 1.15, weight="600"))

    for tick in nice_ticks(xlo, xhi, 5)[0]:
        if xlo <= tick <= xhi:
            out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#eef1f5" '
                       'stroke-width="0.6"/>' % (X(tick), pad_t, X(tick), pad_t + ph))
            out.append(_text(X(tick), pad_t + ph + 13, _fmt(tick), font_size * 0.95))
    for tick in nice_ticks(ylo, yhi, 5)[0]:
        if ylo <= tick <= yhi:
            out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#eef1f5" '
                       'stroke-width="0.6"/>' % (pad_l, Y(tick), pad_l + pw, Y(tick)))
            out.append(_text(pad_l - 5, Y(tick) + 3, _fmt(tick), font_size * 0.95, "end"))
    out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#333" '
               'stroke-width="0.9"/>' % (pad_l, pad_t + ph, pad_l + pw, pad_t + ph))
    out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#333" '
               'stroke-width="0.9"/>' % (pad_l, pad_t, pad_l, pad_t + ph))

    if fit and len(pts) >= 2:
        f = linear_fit(xs, ys)
        x1, x2 = xlo, xhi
        y1 = f["slope"] * x1 + f["intercept"]
        y2 = f["slope"] * x2 + f["intercept"]
        out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" '
                   'stroke-width="1.2" stroke-dasharray="6 3" opacity="0.85"/>'
                   % (X(x1), Y(y1), X(x2), Y(y2), OKABE_ITO[1]))
        out.append(_text(pad_l + 8, pad_t + 14,
                         "y = %.4g x %+.4g   R² = %.4f"
                         % (f["slope"], f["intercept"], f["r2"]),
                         font_size * 0.95, "start", OKABE_ITO[1]))

    r_base = 3.4
    for i, (x, y) in enumerate(pts):
        if yerr is not None:
            e = float(yerr[i])
            out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" '
                       'stroke-width="0.9"/>' % (X(x), Y(y - e), X(x), Y(y + e), col))
            for yy in (y - e, y + e):
                out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" '
                           'stroke-width="0.9"/>' % (X(x) - 3, Y(yy), X(x) + 3, Y(yy), col))
        if xerr is not None:
            e = float(xerr[i])
            out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" '
                       'stroke-width="0.9"/>' % (X(x - e), Y(y), X(x + e), Y(y), col))
        r = r_base if sizes is None else (r_base + 3.0 * float(sizes[i]))
        out.append('<circle cx="%.2f" cy="%.2f" r="%.2f" fill="%s" fill-opacity="0.75" '
                   'stroke="#ffffff" stroke-width="0.6"/>' % (X(x), Y(y), r, col))

    if label:
        out.append('<circle cx="%.2f" cy="%.2f" r="3.4" fill="%s"/>'
                   % (pad_l + pw - 60, pad_t + 14, col))
        out.append(_text(pad_l + pw - 52, pad_t + 17, label, font_size * 0.95, "start"))
    if xlabel:
        out.append(_text(pad_l + pw / 2.0, H - 8, xlabel, font_size))
    if ylabel:
        out.append('<text x="13.0" y="%.2f" font-family="%s" font-size="%.2f" '
                   'text-anchor="middle" fill="#111" '
                   'transform="rotate(-90 13.0 %.2f)">%s</text>'
                   % (pad_t + ph / 2.0, FONT_STACK, font_size, pad_t + ph / 2.0,
                      _esc(ylabel)))
    out.append("</svg>")
    return "\n".join(out)

# ---------------------------------------------------------------- 柱状（分组 / 堆叠）
def bar_svg(series, categories, title="", xlabel="", ylabel="", stacked=False,
            width_mm=110.0, height_mm=80.0, font_size=8.0, y_range=None,
            palette=None, value_labels=False, errors=None):
    _m = _mpl()
    if _m is not None:
        return _m.bar_svg(series, categories, title=title, xlabel=xlabel,
                          ylabel=ylabel, stacked=stacked, width_mm=width_mm,
                          height_mm=height_mm, font_size=font_size, errors=errors)
    """柱状图。series: [(图例名, 每类的值), ...]；stacked=True 时堆叠。

    分组柱默认；堆叠时每段的基线是前面各段之和——这点写错会出现"悬浮的柱子"。
    """
    cats = list(categories)
    data = [(str(name), [float(v) for v in vals]) for name, vals in series]
    if not data or not cats:
        raise ValueError("柱状图需要至少一组数据和一个分类")
    for name, vals in data:
        if len(vals) != len(cats):
            raise ValueError("系列「%s」有 %d 个值，分类有 %d 个"
                             % (name, len(vals), len(cats)))
    colors = palette or OKABE_ITO

    if stacked:
        tops = [sum(vals[i] for _n, vals in data) for i in range(len(cats))]
        allv = [0.0] + tops + [min(0.0, min(min(vals) for _n, vals in data))]
        ylo = min(0.0, min(allv)) if y_range is None else float(y_range[0])
        yhi = (max(tops) if max(tops) > 0 else 1.0) if y_range is None else float(y_range[1])
    else:
        flat = [v for _n, vals in data for v in vals]
        ylo = min(0.0, min(flat)) if y_range is None else float(y_range[0])
        yhi = (max(flat) if max(flat) > 0 else 1.0) if y_range is None else float(y_range[1])
    if yhi <= ylo:
        yhi = ylo + 1.0

    W, H = width_mm * 3.6, height_mm * 3.6
    pad_l, pad_r = 46.0, 18.0
    pad_t = 30.0 if title else 14.0
    pad_b = 46.0
    pw, ph = W - pad_l - pad_r, H - pad_t - pad_b

    def Y(v):
        return pad_t + ph - (v - ylo) / (yhi - ylo) * ph

    out = [_svg_head(width_mm, height_mm, font_size)]
    out.append('<rect width="100%" height="100%" fill="#ffffff"/>')
    if title:
        out.append(_text(W / 2.0, 16.0, title, font_size * 1.15, weight="600"))
    for tick in nice_ticks(ylo, yhi, 5)[0]:
        if ylo - 1e-9 <= tick <= yhi + 1e-9:
            out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#eef1f5" '
                       'stroke-width="0.6"/>' % (pad_l, Y(tick), pad_l + pw, Y(tick)))
            out.append(_text(pad_l - 5, Y(tick) + 3, _fmt(tick), font_size * 0.95, "end"))

    slot = pw / len(cats)
    n = len(data)
    for c, cat in enumerate(cats):
        x0 = pad_l + slot * c
        if stacked:
            base = 0.0
            bw = slot * 0.6
            for s, (name, vals) in enumerate(data):
                v = vals[c]
                y1 = Y(base)
                y2 = Y(base + v)
                out.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" '
                           'fill="%s" fill-opacity="0.85"/>'
                           % (x0 + (slot - bw) / 2, min(y1, y2), bw, abs(y1 - y2),
                              colors[s % len(colors)]))
                base += v
        else:
            bw = slot * 0.8 / n
            for s, (name, vals) in enumerate(data):
                v = vals[c]
                y1, y2 = Y(0.0), Y(v)
                out.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" '
                           'fill="%s" fill-opacity="0.85"/>'
                           % (x0 + slot * 0.1 + bw * s, min(y1, y2), bw * 0.92,
                              abs(y1 - y2), colors[s % len(colors)]))
                if value_labels:
                    out.append(_text(x0 + slot * 0.1 + bw * (s + 0.5), min(y1, y2) - 3,
                                     _fmt(v), font_size * 0.8))
        out.append(_text(x0 + slot / 2.0, pad_t + ph + 13, str(cat), font_size * 0.95))

    out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#333" '
               'stroke-width="0.9"/>' % (pad_l, Y(0.0), pad_l + pw, Y(0.0)))
    if xlabel:
        out.append(_text(pad_l + pw / 2.0, H - 22, xlabel, font_size))
    if ylabel:
        out.append('<text x="13.0" y="%.2f" font-family="%s" font-size="%.2f" '
                   'text-anchor="middle" fill="#111" '
                   'transform="rotate(-90 13.0 %.2f)">%s</text>'
                   % (pad_t + ph / 2.0, FONT_STACK, font_size, pad_t + ph / 2.0,
                      _esc(ylabel)))
    # 图例
    lx = pad_l
    ly = pad_t + ph + 26
    for s, (name, _vals) in enumerate(data):
        out.append('<rect x="%.2f" y="%.2f" width="8" height="8" fill="%s"/>'
                   % (lx, ly - 7, colors[s % len(colors)]))
        out.append(_text(lx + 11, ly, name, font_size * 0.92, "start"))
        lx += 14 + len(name) * font_size * 0.62
    out.append("</svg>")
    return "\n".join(out)


# ---------------------------------------------------------------- 分面小图
def facet_svg(panels, labels=None, cols=2, title="", width_mm=171.0,
              height_mm=None, gap_mm=3.0, label_size=10.0):
    """把多张 SVG 拼成"分面图"（A/B/C…标注），期刊里最常见的那种排版。

    panels: 子图 SVG 文本列表（一般来自 plot_svg / scatter_svg）。
    用嵌套 <svg> 排版：内层保留自己的 viewBox，位置由 x/y 指定，不需要重写坐标系。
    """
    import re as _re

    if not panels:
        raise ValueError("没有子图")
    n = len(panels)
    cols = max(1, int(cols))
    rows = int(math.ceil(n / float(cols)))
    gap = float(gap_mm) * 3.6

    # 每个子图的宽高从它自己的 width/height 属性里读（mm）
    dims = []
    for text in panels:
        m = _re.search(r'width="([\d.]+)mm"\s+height="([\d.]+)mm"', text)
        if m:
            dims.append((float(m.group(1)), float(m.group(2))))
        else:
            dims.append((width_mm / cols, 70.0))
    cell_w = max(d[0] for d in dims)
    cell_h = max(d[1] for d in dims)
    total_w = width_mm
    total_h = height_mm or (rows * cell_h + (rows - 1) * gap_mm + (8.0 if title else 2.0))

    out = [_svg_head(total_w, total_h, label_size)]
    out.append('<rect width="100%" height="100%" fill="#ffffff"/>')
    if title:
        out.append(_text(total_w * 3.6 / 2.0, 12.0, title, label_size * 1.15, weight="600"))

    top = 18.0 if title else 2.0
    for k, text in enumerate(panels):
        r = k // cols
        c = k % cols
        x = (c * (cell_w + gap_mm))
        y = top + r * (cell_h + gap_mm)
        inner = text.strip()
        if inner.startswith("<?xml"):
            inner = inner.split("?>", 1)[-1].strip();
        # 去掉外层 <svg ...> 与 </svg>，只保留内容
        m2 = _re.match(r"<svg[^>]*>(.*)</svg>$", inner, _re.S)
        body = m2.group(1) if m2 else inner
        vb = _re.search(r'viewBox="([^"]+)"', text)
        view = vb.group(1) if vb else "0 0 %g %g" % (cell_w * 3.6, cell_h * 3.6)
        out.append('<svg x="%.2f" y="%.2f" width="%.2f" height="%.2f" '
                   'viewBox="%s" overflow="hidden">%s</svg>'
                   % (x, y, cell_w, cell_h, view, body))
        if labels and k < len(labels) and labels[k]:
            out.append(_text(x + 2, y + 8, str(labels[k]), label_size * 1.2,
                             "start", "#111", "700"))
    out.append("</svg>")
    return "\n".join(out)


# ---------------------------------------------------------------- 镜像谱（IR 对照）
def mirror_svg(top, bottom, title="", xlabel="", ylabel_top="", ylabel_bottom="",
               width_mm=120.0, height_mm=90.0, font_size=8.0, reverse_x=True,
               colors=None):
    """镜像谱：上面一条、下面一条，共用一条 x 轴（红外对照图的标准画法）。

    top / bottom: (标签, xs, ys)。上下各自归一化到自己的最大值——
    两条谱的量纲常常不同（透过率 vs 吸光度），不各自归一化会有一条被压成直线。
    """
    panels = []
    for series, label, sign in ((top, ylabel_top, 1), (bottom, ylabel_bottom, -1)):
        if not series or not series[1]:
            raise ValueError("上下两条谱都要有数据")
        lab, xs, ys = series
        ymax = max(abs(v) for v in ys) or 1.0
        norm = [sign * float(v) / ymax for v in ys]
        panels.append((lab, [float(v) for v in xs], norm, label))

    W, H = width_mm * 3.6, height_mm * 3.6
    pad_l, pad_r = 52.0, 18.0
    pad_t = 30.0 if title else 14.0
    pad_b = 34.0
    pw, ph = W - pad_l - pad_r, H - pad_t - pad_b

    all_x = [v for _l, xs, _y, _n in panels for v in xs]
    xlo, xhi = min(all_x), max(all_x)
    if reverse_x:
        xlo, xhi = xhi, xlo

    def X(v):
        if xhi == xlo:
            return pad_l + pw / 2.0
        return pad_l + (v - xlo) / (xhi - xlo) * pw

    def Y(v):
        return pad_t + ph / 2.0 - float(v) * (ph / 2.0) * 0.92

    out = [_svg_head(width_mm, height_mm, font_size)]
    out.append('<rect width="100%" height="100%" fill="#ffffff"/>')
    if title:
        out.append(_text(W / 2.0, 16.0, title, font_size * 1.15, weight="600"))
    for tick in nice_ticks(min(xlo, xhi), max(xlo, xhi), 5)[0]:
        if min(xlo, xhi) <= tick <= max(xlo, xhi):
            out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#eef1f5" '
                       'stroke-width="0.6"/>' % (X(tick), pad_t, X(tick), pad_t + ph))
            out.append(_text(X(tick), pad_t + ph + 13, _fmt(tick), font_size * 0.95))
    out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#333" '
               'stroke-width="0.9"/>' % (pad_l, Y(0), pad_l + pw, Y(0)))
    col_defaults = colors or (OKABE_ITO[0], OKABE_ITO[1])
    for k, (lab, xs, norm, side_label) in enumerate(panels):
        pts = " ".join("%.2f,%.2f" % (X(xs[i]), Y(norm[i])) for i in range(len(xs)))
        out.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="1.2"/>'
                   % (pts, col_defaults[k % len(col_defaults)]))
        y_lab = pad_t + (14 if k == 0 else ph - 6)
        out.append(_text(pad_l + 6, y_lab, str(lab), font_size * 0.95, "start",
                         col_defaults[k % len(col_defaults)]))
        if side_label:
            out.append(_text(pad_l - 6, Y(0.75 if k == 0 else -0.75), str(side_label),
                             font_size * 0.9, "end", col_defaults[k % len(col_defaults)]))
    if xlabel:
        out.append(_text(pad_l + pw / 2.0, H - 8, xlabel, font_size))
    out.append("</svg>")
    return "\n".join(out)


# ---------------------------------------------------------------- 极坐标 / 玫瑰图
def polar_svg(angles_deg, radii, title="", width_mm=100.0, height_mm=100.0,
              font_size=8.0, mode="bar", color=None, label_every=30,
              grid_rings=4):
    _m = _mpl()
    if _m is not None:
        return _m.polar_svg(angles_deg, radii, title=title, width_mm=width_mm,
                            height_mm=height_mm, font_size=font_size,
                            mode=mode, color=color)
    """极坐标图：玫瑰图（柱）或角分布（折线）。

    角度按数学习惯从 3 点钟方向逆时针；如果需要方位角（从正北顺时针），
    传 angles_deg = 90 - 方位角 即可。
    """
    ang = [float(a) for a in angles_deg]
    rad = [float(r) for r in radii]
    if len(ang) != len(rad):
        raise ValueError("角度与半径长度不一致")
    if not ang:
        raise ValueError("没有数据")
    rmax = max(rad) or 1.0
    if min(rad) < 0:
        raise ValueError("半径不能为负")

    W, H = width_mm * 3.6, height_mm * 3.6
    pad = 30.0
    cx, cy = W / 2.0, H / 2.0 + (6.0 if title else 0.0)
    R = min(W, H) / 2.0 - pad
    col = color or OKABE_ITO[0]

    def to_xy(a_deg, r):
        t = math.radians(a_deg)
        return (cx + math.cos(t) * r / rmax * R, cy - math.sin(t) * r / rmax * R)

    out = [_svg_head(width_mm, height_mm, font_size)]
    out.append('<rect width="100%" height="100%" fill="#ffffff"/>')
    if title:
        out.append(_text(W / 2.0, 16.0, title, font_size * 1.15, weight="600"))
    for k in range(1, int(grid_rings) + 1):
        rr = R * k / float(grid_rings)
        out.append('<circle cx="%.2f" cy="%.2f" r="%.2f" fill="none" stroke="#e6ebf1" '
                   'stroke-width="0.6"/>' % (cx, cy, rr))
        out.append(_text(cx + 2, cy - rr - 2, _fmt(rmax * k / float(grid_rings)),
                         font_size * 0.8, "start"))
    step = max(1, int(label_every))
    for a in range(0, 360, step):
        x1, y1 = to_xy(a, 0.0)
        x2, y2 = to_xy(a, rmax)
        out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#f0f3f7" '
                   'stroke-width="0.5"/>' % (x1, y1, x2, y2))
        lx, ly = to_xy(a, rmax * 1.06)
        out.append(_text(lx, ly + 3, "%d°" % a, font_size * 0.85))

    if mode == "line":
        pts = " ".join("%.2f,%.2f" % to_xy(ang[i], rad[i]) for i in range(len(ang)))
        out.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="1.2"/>'
                   % (pts, col))
        for i in range(len(ang)):
            x, y = to_xy(ang[i], rad[i])
            out.append('<circle cx="%.2f" cy="%.2f" r="2.2" fill="%s"/>' % (x, y, col))
    else:
        n = len(ang)
        width_deg = 360.0 / n * 0.8 if n else 10.0
        for i in range(n):
            a0 = ang[i] - width_deg / 2.0
            a1 = ang[i] + width_deg / 2.0
            x0, y0 = to_xy(a0, 0.0)
            x1, y1 = to_xy(a0, rad[i])
            x2, y2 = to_xy(a1, rad[i])
            x3, y3 = to_xy(a1, 0.0)
            out.append('<path d="M%.2f,%.2f L%.2f,%.2f A%.2f,%.2f 0 0 0 %.2f,%.2f Z" '
                       'fill="%s" fill-opacity="0.75"/>'
                       % (x0, y0, x1, y1, R * rad[i] / rmax, R * rad[i] / rmax,
                          x2, y2, col))
    out.append("</svg>")
    return "\n".join(out)


# ---------------------------------------------------------------- 衍射四联图（Profex 版式）
def diffraction_svg(observed, calculated=None, difference=None,
                    bragg_positions=None, title="", xlabel="2θ (°)",
                    ylabel="Intensity", width_mm=150.0, height_mm=110.0,
                    font_size=8.0, x_range=None, show_rwp=None):
    """粉末衍射图的标准版式（观测点 + 计算曲线 + 差值线 + Bragg 刻线）。

    这个版式与 Profex / FullProf 的输出一致：上面用点画观测、实线画计算，
    中间一条差值曲线，下面一排短竖线标各相衍射位置。
    照着画有助于审稿人一眼看懂，也让"拟合得好不好"变成可直接读图的事实。
    """
    obs = [(float(a), float(b)) for a, b in observed]
    if not obs:
        raise ValueError("观测数据为空")
    xs = [p[0] for p in obs]
    ys = [p[1] for p in obs]
    xlo = min(xs) if x_range is None else float(x_range[0])
    xhi = max(xs) if x_range is None else float(x_range[1])
    if xhi <= xlo:
        xhi = xlo + 1.0

    has_calc = calculated is not None
    has_diff = difference is not None
    has_bragg = bool(bragg_positions)
    rows = 1 + int(has_diff) + int(has_bragg)

    W, H = width_mm * 3.6, height_mm * 3.6
    pad_l, pad_r = 48.0, 16.0
    pad_t = 30.0 if title else 14.0
    pad_b = 36.0
    pw = W - pad_l - pad_r
    main_h = (H - pad_t - pad_b) * (0.72 if rows > 1 else 1.0)
    diff_h = (H - pad_t - pad_b) * 0.18 if has_diff else 0.0
    bragg_h = (H - pad_t - pad_b) * 0.10 if has_bragg else 0.0

    ymax = max(ys) or 1.0
    ymin = min(min(ys), 0.0)

    def X(v):
        return pad_l + (v - xlo) / (xhi - xlo) * pw

    def Y(v):
        return pad_t + main_h - (v - ymin) / ((ymax - ymin) or 1.0) * main_h

    out = [_svg_head(width_mm, height_mm, font_size)]
    out.append('<rect width="100%" height="100%" fill="#ffffff"/>')
    if title:
        out.append(_text(W / 2.0, 16.0, title, font_size * 1.15, weight="600"))
    for tick in nice_ticks(xlo, xhi, 6)[0]:
        if xlo <= tick <= xhi:
            out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#f0f3f7" '
                       'stroke-width="0.5"/>' % (X(tick), pad_t, X(tick), pad_t + main_h))

    # 观测：细点（每个点一个 1.2px 的圆，比折线更像"计数"）
    step = max(1, len(obs) // 1500)
    for i in range(0, len(obs), step):
        out.append('<circle cx="%.2f" cy="%.2f" r="1.1" fill="%s"/>'
                   % (X(obs[i][0]), Y(obs[i][1]), OKABE_ITO[0]))
    if has_calc:
        pts = " ".join("%.2f,%.2f" % (X(float(c[0])), Y(float(c[1])))
                       for c in calculated if xlo <= float(c[0]) <= xhi)
        out.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="1.1"/>'
                   % (pts, OKABE_ITO[1]))

    if has_diff:
        dtop = pad_t + main_h + 6.0
        vals = [abs(float(v)) for _x, v in difference] or [1.0]
        dmax = max(vals) or 1.0
        mid = dtop + diff_h / 2.0
        out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#c9d3e0" '
                   'stroke-width="0.6"/>' % (pad_l, mid, pad_l + pw, mid))
        pts = " ".join("%.2f,%.2f" % (X(float(x)),
                                      mid - float(v) / dmax * (diff_h / 2.0))
                       for x, v in difference if xlo <= float(x) <= xhi)
        out.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="0.9"/>'
                   % (pts, OKABE_ITO[2]))

    if has_bragg:
        btop = pad_t + main_h + (diff_h + 8.0 if has_diff else 8.0)
        for pos in bragg_positions:
            p = float(pos)
            if xlo <= p <= xhi:
                out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" '
                           'stroke="#333" stroke-width="0.9"/>'
                           % (X(p), btop, X(p), btop + bragg_h * 0.8))

    base = pad_t + main_h + diff_h + bragg_h + 4.0
    out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#333" '
               'stroke-width="0.9"/>' % (pad_l, pad_t + main_h, pad_l + pw, pad_t + main_h))
    for tick in nice_ticks(xlo, xhi, 6)[0]:
        if xlo <= tick <= xhi:
            out.append(_text(X(tick), base + 12, _fmt(tick), font_size * 0.95))
    for tick in nice_ticks(ymin, ymax, 4)[0]:
        if ymin <= tick <= ymax:
            out.append(_text(pad_l - 5, Y(tick) + 3, _fmt(tick), font_size * 0.9, "end"))
    if xlabel:
        out.append(_text(pad_l + pw / 2.0, H - 8, xlabel, font_size))
    if ylabel:
        out.append('<text x="12.0" y="%.2f" font-family="%s" font-size="%.2f" '
                   'text-anchor="middle" fill="#111" '
                   'transform="rotate(-90 12.0 %.2f)">%s</text>'
                   % (pad_t + main_h / 2.0, FONT_STACK, font_size,
                      pad_t + main_h / 2.0, _esc(ylabel)))
    if show_rwp is not None:
        out.append(_text(pad_l + pw - 4, pad_t + 12, "Rwp = %.2f%%" % float(show_rwp),
                         font_size * 0.95, "end"))
    out.append("</svg>")
    return "\n".join(out)
