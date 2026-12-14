# -*- coding: utf-8 -*-
"""出图：PIL 光栅化、图例排布、render_png。

纯计算模块，不 import tkinter。GUI 预览、CLI 导出、Web 后端都调同一个函数，
所以屏幕上看到的和导出的 PNG 是同一份代码画出来的。
"""
import math
import os

try:
    from PIL import Image, ImageDraw, ImageFont
    _HAVE_PIL = True
except Exception:      # noqa: BLE001
    Image = ImageDraw = ImageFont = None
    _HAVE_PIL = False

from .i18n import T, _sp
from .peaks import find_peaks, _peak_fwhm
from .plotopts import _plot_opts
from .signal import (_process_signal, _axis_ticks, analyze_peaks, peak_clusters,
                     _nearest_index, _peak_at, _merge_tol)

def _png_font(size):
    fonts_dir = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    for name in ("msyh.ttc", "msyh.ttf", "simhei.ttf", "simsun.ttc", "arial.ttf"):
        try:
            return ImageFont.truetype(os.path.join(fonts_dir, name), size)
        except Exception:
            continue
    try:
        return ImageFont.load_default()
    except Exception:
        return None

def _png_text(draw, font, xy, text, anchor, fill=(70, 70, 70)):
    try:
        draw.text(xy, text, font=font, fill=fill, anchor=anchor)
    except Exception:
        draw.text(xy, text, font=font, fill=fill)

def _png_measure(draw, font):
    """拿一个“量文字宽度”的小函数（量不到就按汉语/拉丁混排估个大概）。

    中英混排时按 1 个字符 9 px 估是够用的：估宽了最多让图例条带宽一点，
    估窄了才会压到谱线，所以宁可估宽。
    """
    def measure(text):
        try:
            return float(draw.textlength(text, font=font))
        except Exception:
            return 9.0 * len(text)
    return measure

def _png_dashed_v(draw, x, y_from, y_to, color, dash=7, gap=5, width=1):
    """在 x 处画一条 y_from → y_to 的竖直虚线，用来把峰位波长引到横坐标轴上。"""
    lo, hi = (y_from, y_to) if y_from <= y_to else (y_to, y_from)
    y = lo
    while y < hi:
        ye = min(y + dash, hi)
        draw.line([(x, y), (x, ye)], fill=color, width=width)
        y = ye + gap

LEGEND_ROW_H = 28          # 每行高度

LEGEND_SWATCH = 32         # 色块（短线）长度

LEGEND_TEXT_GAP = 10       # 色块与文字间距

LEGEND_PAD = 10            # 图例块内边距

LEGEND_COL_GAP = 24        # 两列之间的间距

LEGEND_GUTTER_GAP = 16     # 绘图区与图例留白之间的间距

LEGEND_LABEL_MAX = 30      # 标签最多显示几个字

LEGEND_LABEL_MIN = 10      # 空间不够时最多截到几个字

LEGEND_MAX_COLUMNS = 4     # 最多分几列

LEGEND_GUTTER_SHARE = 1.0 / 3.0   # 右侧条带最多占整幅宽的 1/3

LEGEND_STRIP_SHARE = 0.34         # 上/下条带最多占绘图区高的 34%

LEGEND_XY_DEFAULT = (0.62, 0.05)

LEGEND_BOTTOM_LABELS = 106

LEGEND_MB_BASE = 120       # 渲染器原本的下边距，算 bottom 要加多少时用

def legend_label(label, limit=LEGEND_LABEL_MAX):
    """图例标签：去换行、去过长空白，再截断。"""
    text = " ".join(str(label or "").split())
    if len(text) > limit:
        text = text[:limit - 1] + "…"
    return text or "(未命名)"

def legend_entries(series, measure, max_text_width=None, chars=LEGEND_LABEL_MAX):
    """图例条目 [(文字, 颜色, 文字宽度)]。

    几条谱就给几条图例（不再限 12 条）；chars 控制标签最多几个字，
    max_text_width 再按像素宽继续截，保证图例不把绘图区挤得太窄。
    """
    rows = []
    for item in series:
        label, color = item[0], item[3]
        text = legend_label(label, chars)
        if max_text_width:
            while len(text) > LEGEND_LABEL_MIN and measure(text) > max_text_width:
                text = text[:-2] + "…"
        rows.append((text, color, measure(text)))
    return rows

def legend_cell_width(entries):
    """一格图例（色块 + 文字 + 内边距）有多宽。"""
    if not entries:
        return 0
    widest = max(w for _t, _c, w in entries)
    return LEGEND_SWATCH + LEGEND_TEXT_GAP + widest + LEGEND_PAD * 2

def legend_reserve(entries, pos, plot_w, plot_h):
    """top / bottom 位置要从绘图区**外面**占掉多少空间。

    返回 (右侧, 上方, 下方, avail)。avail 是排图例时真正可用的 (宽, 高)，
    要原样交给 legend_place——否则两处各算一遍行数会对不上（图例跑到画布外）。
    right 的预留由 legend_fit 自己算（要兼顾标签截断与分列）。
    """
    if not entries or pos not in ("top", "bottom"):
        return 0, 0, 0, (0, 0)
    cell = legend_cell_width(entries)
    cols = max(1, min(LEGEND_MAX_COLUMNS,
                      int((plot_w + LEGEND_COL_GAP) // (cell + LEGEND_COL_GAP)) or 1))
    rows = -(-len(entries) // cols)
    # 条带最多占绘图区高的一部分，剩下的条目交给“还有 N 条”那行
    rows = min(rows, max(1, int(plot_h * LEGEND_STRIP_SHARE // LEGEND_ROW_H)))
    box_h = rows * LEGEND_ROW_H + 2 * LEGEND_PAD
    if pos == "top":
        # 图例排在标题之下、绘图区之上，整条往上撑
        return 0, box_h + LEGEND_GUTTER_GAP, 0, (plot_w, rows * LEGEND_ROW_H)
    # 图例排在横坐标标题之下：先把标题那一段让出来，再放图例
    add = max(0, LEGEND_BOTTOM_LABELS + box_h + LEGEND_GUTTER_GAP - LEGEND_MB_BASE)
    return 0, 0, add, (plot_w, rows * LEGEND_ROW_H)

def legend_place(entries, pos, ml, mt, pw, ph, xy=None, avail=None):
    """把图例条目排到具体坐标上。

    返回 (rows, hidden, box)：
      rows   [(文字, 颜色, 色块起点 x, 行中线 y)]
      hidden 没排下的条数
      box    图例外框 (x0, y0, x1, y1)；inside 模式画白底、也用它判定拖动
      box 为 None 表示不画。
    """
    if not entries or pos == "none":
        return [], len(entries), None
    cell = legend_cell_width(entries)
    n = len(entries)
    avail_w, avail_h = avail if avail else (0, 0)

    def pack(box_w, box_h, order):
        cols = max(1, min(LEGEND_MAX_COLUMNS,
                          int((box_w + LEGEND_COL_GAP) // (cell + LEGEND_COL_GAP)) or 1))
        rows_max = max(1, int(box_h // LEGEND_ROW_H))
        if order == "col":
            rows = min(rows_max, n)
            cols = min(cols, -(-n // rows))
            used = min(n, rows * cols)
            slots = [(i % rows, i // rows) for i in range(used)]
        else:
            cols = min(cols, n)
            rows = min(rows_max, -(-n // cols))
            used = min(n, rows * cols)
            slots = [(i // cols, i % cols) for i in range(used)]
        return slots, n - len(slots)

    if pos == "right":
        slots, hidden = pack(avail_w or pw, avail_h or ph, "col")
        x0 = ml + pw + LEGEND_GUTTER_GAP
        y0 = mt
    elif pos in ("top", "bottom"):
        slots, hidden = pack(avail_w or pw, avail_h or ph, "row")
        rows_n = (max(r for r, _c in slots) + 1) if slots else 1
        box_h = rows_n * LEGEND_ROW_H + 2 * LEGEND_PAD
        x0 = ml
        y0 = (mt - LEGEND_GUTTER_GAP - box_h if pos == "top"
              else mt + ph + LEGEND_BOTTOM_LABELS)   # bottom 排在横坐标标题下面
    else:                                   # inside：图内自由位置
        slots, hidden = pack(pw - 2 * LEGEND_PAD, ph - 2 * LEGEND_PAD, "col")
        fx, fy = (xy or LEGEND_XY_DEFAULT)[:2]
        cols = (max(c for _r, c in slots) + 1) if slots else 1
        rows_n = (max(r for r, _c in slots) + 1) if slots else 1
        bw = cols * cell + (cols - 1) * LEGEND_COL_GAP + 2 * LEGEND_PAD
        bh = rows_n * LEGEND_ROW_H + 2 * LEGEND_PAD
        x0 = min(max(ml + 4, ml + float(fx) * pw), max(ml + 4, ml + pw - bw - 4))
        y0 = min(max(mt + 4, mt + float(fy) * ph), max(mt + 4, mt + ph - bh - 4))

    rows_out = []
    for idx, (r, c) in enumerate(slots):
        text, color, _w = entries[idx]
        cx = x0 + LEGEND_PAD + c * (cell + LEGEND_COL_GAP)
        cy = y0 + LEGEND_PAD + r * LEGEND_ROW_H + LEGEND_ROW_H // 2
        rows_out.append((text, color, cx, cy))
    if not rows_out:
        return [], n, None
    cols = max(c for _r, c in slots) + 1
    rows_n = max(r for r, _c in slots) + 1
    box = (x0, y0,
           x0 + cols * cell + (cols - 1) * LEGEND_COL_GAP + 2 * LEGEND_PAD,
           y0 + rows_n * LEGEND_ROW_H + 2 * LEGEND_PAD)
    return rows_out, hidden, box

def legend_fit(series, measure, pos, width, plot_w, plot_h):
    """给渲染器用的“一步到位”接口：算条目、算要预留的空间、算排版可用空间。

    返回 (entries, reserve=(右,上,下), avail)，渲染器把尺寸定下来之后
    再拿 avail 调 legend_place。

    right 位置会尽量让**所有**谱线都有图例：先按最长标签试，条带超过整幅宽的
    1/3 就把标签一点点截短、必要时再加一列，直到都能放下（实在不行才省略条目）。
    """
    if len(series) < 2 or pos == "none":
        return [], (0, 0, 0), (0, 0)
    if pos != "right":
        entries = legend_entries(series, measure)
        right, top, bottom, avail = legend_reserve(entries, pos, plot_w, plot_h)
        return entries, (right, top, bottom), avail

    n = len(series)
    cap = max(LEGEND_SWATCH + LEGEND_TEXT_GAP + 2 * LEGEND_PAD + LEGEND_LABEL_MIN * 9,
              int(width * LEGEND_GUTTER_SHARE))
    rows_fit = max(1, int(plot_h // LEGEND_ROW_H))
    best = None
    for chars in range(LEGEND_LABEL_MAX, LEGEND_LABEL_MIN - 1, -1):
        entries = legend_entries(series, measure, chars=chars)
        cell = legend_cell_width(entries)
        cols = min(LEGEND_MAX_COLUMNS, -(-n // rows_fit))
        while cols > 1 and (cols * cell + (cols - 1) * LEGEND_COL_GAP
                            + LEGEND_GUTTER_GAP > cap):
            cols -= 1
        best = (entries, cols, cell)
        if cols * rows_fit >= n:       # 所有条目都排得下
            break
    entries, cols, cell = best
    box = cols * cell + (cols - 1) * LEGEND_COL_GAP
    return entries, (box + LEGEND_GUTTER_GAP, 0, 0), (box, plot_h)

def draw_legend(d, font, pos, rows, hidden, box, text_fill=(40, 40, 40)):
    """画图例。inside 模式加一层白底卡片和淡边框，免得压在谱线上读不清。"""
    if not rows or not box:
        return
    inside = pos == "inside"
    if inside:
        d.rectangle(list(box), fill=(255, 255, 255), outline=(216, 216, 216))
    for text, color, cx, cy in rows:
        d.line([(cx, cy), (cx + LEGEND_SWATCH, cy)], fill=color, width=4)
        _png_text(d, font, (cx + LEGEND_SWATCH + LEGEND_TEXT_GAP,
                            cy - 9), text, "la", fill=text_fill)
    if hidden > 0:
        tail = T("…还有 %d 条没列（把图例位置改到右侧留白，或把图放大）") % hidden
        _png_text(d, font, (box[0] + LEGEND_PAD, box[3] - LEGEND_ROW_H + 4), tail, "la",
                  fill=(150, 60, 60))

def render_png(path, series, title, xlabel, ylabel, plot=None, width=None, height=None,
               return_geometry=False, band=None):
    if not _HAVE_PIL:
        raise JwsError(T("导出 PNG 需要 Pillow 组件（pip install pillow）"))
    series = [s for s in series if s[1] and s[2]]
    if not series:
        raise JwsError(T("没有可绘制的数据"))
    p = _plot_opts(plot)
    width = int(width or p["fig_width"] or 1600)
    height = int(height or p["fig_height"] or 900)
    series = [(lab, xs, _process_signal(ys, p, xs), col) for lab, xs, ys, col in series]
    # 堆叠排布：每条按偏移量纵向错开，而不是压在同一基线上（stacked spectra 画法）。
    # 归一化到最大值 = 1 后再错开，各条互不压线，谱型仍可横向比较。
    if p["stacked"]:
        step = max(0.0, float(p["stack_offset"] or 0.0))
        if step:
            series = [(lab, xs, [v + k * step for v in ys], col)
                      for k, (lab, xs, ys, col) in enumerate(series)]
    img = Image.new("RGB", (width, height), (255, 255, 255))
    d = ImageDraw.Draw(img)
    f_title = _png_font(32)
    f_lab = _png_font(24)
    f_tick = _png_font(18)

    ml = 140 if p["show_y_ticks"] else 105
    mt_base, mb_base = 90, 120
    mt, mb = mt_base, mb_base
    base_pw = width - ml - 60
    base_ph = height - mt - mb

    # 图例先算好，再从绘图区**外面**留出空间；画在外面，谱线再密也压不到。
    legend_pos = p["legend_pos"] if len(series) > 1 else "none"
    entries, (l_right, l_top, l_bottom), l_avail = legend_fit(
        series, _png_measure(d, f_tick), legend_pos, width, base_pw, base_ph)

    mr = max(60, l_right)
    mt += l_top
    mb += l_bottom
    pw = width - ml - mr
    ph = height - mt - mb

    plot_xmin = min(min(s[1]) for s in series)
    plot_xmax = max(max(s[1]) for s in series)
    plot_ymin = min(min(s[2]) for s in series)
    plot_ymax = max(max(s[2]) for s in series)
    if p["x_min"] is not None:
        plot_xmin = float(p["x_min"])
    if p["x_max"] is not None:
        plot_xmax = float(p["x_max"])
    auto_y = p["y_min"] is None and p["y_max"] is None
    if p["y_min"] is not None:
        plot_ymin = float(p["y_min"])
    if p["y_max"] is not None:
        plot_ymax = float(p["y_max"])
    if plot_xmax <= plot_xmin:
        plot_xmax = plot_xmin + 1.0
    if plot_ymax <= plot_ymin:
        plot_ymax = plot_ymin + 1.0
    if auto_y:
        pad = (plot_ymax - plot_ymin) * 0.06
        plot_ymin -= pad
        plot_ymax += pad

    def sx(x):
        return ml + (x - plot_xmin) / (plot_xmax - plot_xmin) * pw

    def sy(y):
        return mt + ph - (y - plot_ymin) / (plot_ymax - plot_ymin) * ph

    def inside(a, b):
        return plot_xmin <= a <= plot_xmax and plot_ymin <= b <= plot_ymax

    ticks = _axis_ticks(plot_xmin, plot_xmax, p["x_step"], p["x_start"])

    if p["show_grid"]:
        for i in range(1, 5):
            gy = mt + ph * i / 5
            d.line([(ml, gy), (ml + pw, gy)], fill=(238, 238, 238))
        for xv in ticks:
            gx = sx(xv)
            d.line([(gx, mt), (gx, mt + ph)], fill=(238, 238, 238))

    tick_in = bool(p.get("tick_in"))
    minor_on = bool(p.get("minor_ticks"))
    frame_on = bool(p.get("frame_box"))

    if minor_on and len(ticks) >= 2:
        step_x = ticks[1] - ticks[0]
        for xv in ticks[:-1]:
            for k in range(1, 5):
                gx = sx(xv + step_x * k / 5.0)
                y2 = mt + ph - 3 if tick_in else mt + ph + 3
                d.line([(gx, mt + ph), (gx, y2)], fill=(150, 150, 150))

    for xv in ticks:
        gx = sx(xv)
        ty = mt + ph - 6 if tick_in else mt + ph + 6
        d.line([(gx, mt + ph), (gx, ty)], fill=(120, 120, 120))
        _png_text(d, f_tick, (gx, mt + ph + 12), "%.6g" % xv, "ma")

    if p["show_y_ticks"]:
        if minor_on:
            for i in range(25):
                gy = mt + ph - ph * i / 25.0
                if i % 5 == 0:
                    continue
                tx = ml + 3 if tick_in else ml - 3
                d.line([(ml, gy), (tx, gy)], fill=(150, 150, 150))
        for i in range(6):
            gy = mt + ph - ph * i / 5
            yv = plot_ymin + (plot_ymax - plot_ymin) * i / 5
            tx = ml + 6 if tick_in else ml - 6
            d.line([(ml, gy), (tx, gy)], fill=(120, 120, 120))
            _png_text(d, f_tick, (ml - 12, gy), "%.6g" % yv, "rm")

    d.line([(ml, mt), (ml, mt + ph)], fill=(90, 90, 90), width=2)
    d.line([(ml, mt + ph), (ml + pw, mt + ph)], fill=(90, 90, 90), width=2)
    if frame_on:
        d.line([(ml, mt), (ml + pw, mt)], fill=(90, 90, 90), width=2)
        d.line([(ml + pw, mt), (ml + pw, mt + ph)], fill=(90, 90, 90), width=2)

    # 置信带：拟合曲线的 ±1σ，画在谱线之下（RGBA 叠加，避免挡住曲线）
    if band:
        _bx, _blo, _bhi = band
        _pts = [(sx(xb), sy(vb)) for xb, vb in zip(_bx, _bhi)
                if plot_xmin <= xb <= plot_xmax and plot_ymin <= vb <= plot_ymax]
        _pts += [(sx(xb), sy(vb)) for xb, vb in zip(reversed(list(_bx)), reversed(list(_blo)))
                 if plot_xmin <= xb <= plot_xmax and plot_ymin <= vb <= plot_ymax]
        if len(_pts) >= 3:
            _ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
            ImageDraw.Draw(_ov).polygon(_pts, fill=(150, 192, 235, 110))
            img.paste(_ov, (0, 0), _ov)

    for label, xs, ys, color in series:
        dx, dy = _decimate(xs, ys, int(pw))
        seg = []
        for a, b in zip(dx, dy):
            if not inside(a, b):
                if len(seg) >= 2:
                    d.line(seg, fill=color, width=2, joint="curve")
                seg = []
                continue
            seg.append((sx(a), sy(b)))
        if len(seg) >= 2:
            d.line(seg, fill=color, width=2, joint="curve")

    if p["annotate_peaks"]:
        # 跨谱合并：同一个峰在每条谱上都标一遍会糊成一片，合并后只画一条虚线、
        # 只标一个平均波数；此时各条谱自己只保留峰位标记（圆点 / 方块）。
        merged = bool(p["merge_peak_labels"]) and len(series) > 1
        marks = []
        tol = 0.0
        if merged:
            tol = _merge_tol(p)
            raw = p.get("peak_marks")
            if raw is None:
                marks = [{"x": c["x"], "manual": c["manual"]}
                         for c in peak_clusters(series, p)]
            else:
                marks = [{"x": float(m["x"]), "manual": bool(m.get("manual"))}
                         for m in raw]
        for _label, xs, ys, _color in series:
            for k, pk in enumerate(analyze_peaks(xs, ys, p, processed=True)):
                if not inside(pk["x"], pk["y"]):
                    continue
                # 这一簇被用户删掉了，连峰位标记也一起收走，免得留下没有虚线的孤点
                if merged and not any(abs(pk["x"] - m["x"]) <= tol for m in marks):
                    continue
                gx = sx(pk["x"])
                gy = sy(pk["y"])
                mark_color = (20, 80, 170) if pk.get("manual") else (170, 30, 30)
                # 峰位波长虚线：从峰顶一直引到横坐标轴（自动峰和手动峰一视同仁）
                if p["peak_dash_line"] and not merged:
                    _png_dashed_v(d, gx, gy, mt + ph, mark_color)
                if pk.get("manual"):
                    d.rectangle([gx - 4, gy - 4, gx + 4, gy + 4], fill=(30, 110, 200))
                else:
                    d.ellipse([gx - 3, gy - 3, gx + 3, gy + 3], fill=(200, 40, 40))
                text = ("%g  %.0f%%" % (round(pk["x"], 1), pk["rel"])
                        if p["peak_label_rel"] else "%g" % round(pk["x"], 1))
                ly = gy - (12, 32, 52)[k % 3]
                if p["peak_labels"] and not merged:
                    _png_text(d, f_tick, (gx, ly), text, "mb", fill=mark_color)

        if merged:
            for j, mk in enumerate(marks):
                gx = sx(mk["x"])
                if gx < ml - 2 or gx > ml + pw + 2:
                    continue
                mark_color = (20, 80, 170) if mk["manual"] else (170, 30, 30)
                # 标签压在图上缘，靠错位台阶让靠近的峰标签不叠字
                ty = mt + 6 + (j % 3) * 22
                if p["peak_dash_line"]:
                    _png_dashed_v(d, gx, ty + 24, mt + ph, mark_color)
                if p["peak_labels"]:
                    _png_text(d, f_tick, (gx, ty), "%g" % round(mk["x"], 1),
                              "mt", fill=mark_color)

    legend_rows, legend_hidden, legend_box = legend_place(
        entries, legend_pos, ml, mt, pw, ph, xy=p["legend_xy"], avail=l_avail)
    if legend_rows or legend_hidden:
        # 画在绘图区外面（right / top / bottom）；inside 时是用户自己拖的位置，带白底
        draw_legend(d, f_tick, legend_pos, legend_rows, legend_hidden, legend_box)

    if title and p["show_title"]:
        # top 位置时图例占了标题下面那一带，标题留在最上面不跟图例叠
        title_y = mt_base - 55 if (legend_pos == "top" and legend_rows) else mt - 55
        _png_text(d, f_title, (ml + pw / 2, title_y), title, "ma", fill=(30, 30, 30))
    if xlabel:
        _png_text(d, f_lab, (ml + pw / 2, mt + ph + 70), xlabel, "ma", fill=(40, 40, 40))
    if ylabel:
        tmp = Image.new("RGBA", (500, 44), (255, 255, 255, 0))
        _png_text(ImageDraw.Draw(tmp), f_lab, (250, 22), ylabel, "mm", fill=(40, 40, 40))
        tmp = tmp.rotate(90, expand=True)
        img.paste(tmp, (12, int(mt + ph / 2 - tmp.height / 2)), tmp)

    img.save(path, "PNG")
    if return_geometry:
        # 把绘图区的实际位置回报给调用方：交互式预览靠它把鼠标坐标换算成波数，
        # 也靠 legend_box / legend_pos 判断“点的是不是图例”，好让用户拖着放。
        return {"xmin": plot_xmin, "xmax": plot_xmax, "ml": ml, "pw": pw,
                "mt": mt, "ph": ph, "width": width, "height": height,
                "legend_pos": legend_pos, "legend_box": legend_box,
                "legend_rows": len(legend_rows)}
    return None

def _decimate(xs, ys, width):
    n = len(ys)
    if width <= 2 or n <= width * 2:
        return xs, ys
    out_x = []
    out_y = []
    for c in range(width):
        i0 = int(c * n / width)
        i1 = int((c + 1) * n / width)
        if i1 <= i0:
            i1 = i0 + 1
        seg = ys[i0:i1]
        mn = min(seg)
        mx = max(seg)
        imn = i0 + seg.index(mn)
        imx = i0 + seg.index(mx)
        if imn <= imx:
            out_x.append(xs[imn])
            out_y.append(mn)
            out_x.append(xs[imx])
            out_y.append(mx)
        else:
            out_x.append(xs[imx])
            out_y.append(mx)
            out_x.append(xs[imn])
            out_y.append(mn)
    return out_x, out_y
