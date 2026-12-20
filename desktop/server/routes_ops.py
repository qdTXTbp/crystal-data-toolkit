# -*- coding: utf-8 -*-
"""/api/ops —— 多谱运算：平均 / 相减 / 拼接 / 相似度矩阵。

这些在原版 Tk 工具里是"分析工具"菜单下的独立对话框；这里做成统一的接口，
前端选中多条谱后调用即可。
"""
import base64
import math
import os
import tempfile

import jws2csv as J

from .core import STATE, _is_spectrum, series
from .curve_query import axis_key, clip, explicit_paths, figure_options, options, window


def _load(path, limits=None, strict=False):
    """返回 (xlabel, xs, ys) —— 只取第一条通道。"""
    xlabel, ser = series(path)
    if not ser:
        raise ValueError("空谱：%s" % os.path.basename(path))
    if strict and len(ser) != 1:
        raise ValueError("多通道文件须先指定单一通道。")
    _lab, xs, ys, _c = ser[0]
    xs, ys = clip(xs, ys, limits, 3)
    return xlabel, list(xs), list(ys)


def _shared_grid(paths, limits=None, strict=False):
    """Compare measured coordinates, never truncate two scans to a common row count."""
    loaded = [_load(p, limits, strict) for p in paths]
    label, xs, _ = loaded[0]
    aligned = []
    for axis, x, y in loaded:
        if len(x) != len(xs) or len(y) != len(xs) or not x:
            raise ValueError("采样点数不同，请先按物理坐标重采样。")
        if x[0] > x[-1] and xs[0] < xs[-1] or x[0] < x[-1] and xs[0] > xs[-1]:
            x, y = x[::-1], y[::-1]
        if any(not math.isclose(a, b, rel_tol=1e-10, abs_tol=1e-10) for a, b in zip(xs, x)):
            raise ValueError("采样坐标不一致，请先对齐光谱。")
        if axis_key(axis) != axis_key(label):
            raise ValueError("横轴声明不一致，请先核对单位和测量技术。")
        aligned.append((axis, x, y))
    return aligned


def _png(ser, title, xlabel, plot):
    with tempfile.TemporaryDirectory(prefix="crystal-ops-") as directory:
        out = os.path.join(directory, "preview.png")
        J.render_png(out, ser, title, xlabel or "X", "Intensity",
                     plot=plot, width=1600, height=1000)
        with open(out, "rb") as fh:
            return base64.b64encode(fh.read()).decode("ascii")


def _need(n, have, what):
    if have < n:
        raise ValueError("%s 至少需要 %d 条谱（现在 %d 条）" % (what, n, have))


def ops(q):
    op = str(q.get("op", ["average"])[0]).lower()
    selected = explicit_paths(q)
    strict = selected is not None
    paths = selected if strict else [p for p in STATE["files"] if _is_spectrum(p)]
    if not paths:
        raise ValueError("没有可用的光谱文件")
    if strict:
        _need(2, len(paths), "多谱运算")
    limits = window(q)
    plot = figure_options(options(q), limits)

    if op == "average":
        loaded = _shared_grid(paths, limits, strict)
        xs = loaded[0][1]
        n = len(xs)
        acc = [0.0] * n
        for _x, _xs, ly in loaded:
            for i in range(n):
                acc[i] += ly[i]
        ys = [v / len(loaded) for v in acc]
        ser = [("平均（%d 条）" % len(loaded), xs[:n], ys, J.overlay_color(0))]
        return {"op": op, "count": len(loaded), "points": n,
                "png_b64": _png(ser, "平均光谱（%d 条）" % len(loaded), loaded[0][0], plot)}

    if op == "subtract":
        _need(2, len(paths), "相减")
        if strict and len(paths) != 2:
            raise ValueError("相减需要 2 条光谱，请仅勾选两条。")
        (lab_a, xa, ya), (_, _, yb) = _shared_grid(paths[:2], limits, strict)
        n = len(ya)
        ys = [ya[i] - yb[i] for i in range(n)]
        ser = [("A−B", list(xa[:n]), ys, J.overlay_color(0))]
        return {"op": op, "points": n,
                "png_b64": _png(ser, "A − B", lab_a, plot)}

    if op == "concat":
        _need(2, len(paths), "拼接")
        import speclib
        pieces = [_load(p, limits, strict) for p in paths]
        label = pieces[0][0]
        if any(axis_key(axis) != axis_key(label) for axis, _, _ in pieces):
            raise ValueError("横轴或单位不一致，请先统一所选谱的坐标与单位。")
        xs, ys, info = speclib.stitch([(x, y) for _, x, y in pieces])
        # A line through an unmeasured gap suggests values that were never acquired.
        boundaries = [0] + [next(i for i, x in enumerate(xs) if x >= right)
                            for _, right in info["gaps"]] + [len(xs)]
        ser = [("拼接段 %d" % (i + 1), xs[a:b], ys[a:b], J.overlay_color(0))
               for i, (a, b) in enumerate(zip(boundaries, boundaries[1:])) if b > a]
        return {"op": op, "points": len(xs), "count": len(paths),
                "gaps": info["gaps"], "seams": info["seams"],
                "png_b64": _png(ser, "拼接（重叠区线性过渡）", label, plot)}

    if op == "similarity":
        _need(2, len(paths), "相似度分析")
        loaded = _shared_grid(paths, limits, strict)
        n = len(loaded[0][2])
        cols = [l[2] for l in loaded]
        m = len(cols)
        mat = [[0.0] * m for _ in range(m)]
        for i in range(m):
            for j in range(i, m):
                a, b = cols[i], cols[j]
                ma = sum(a) / n
                mb = sum(b) / n
                va = math.sqrt(sum((v - ma) ** 2 for v in a))
                vb = math.sqrt(sum((v - mb) ** 2 for v in b))
                if not va or not vb:
                    raise ValueError("当前区间内有恒定信号，无法计算相关系数。")
                r = sum(
                    (a[k] - ma) * (b[k] - mb) for k in range(n)) / (va * vb)
                mat[i][j] = mat[j][i] = round(r, 4)
        # 挑出最不像的一对，直接给结论
        worst = (math.inf, None, None)
        for i in range(m):
            for j in range(i + 1, m):
                if mat[i][j] < worst[0]:
                    worst = (mat[i][j], i, j)
        return {"op": op, "count": m,
                "names": [os.path.basename(p) for p in paths],
                "matrix": mat,
                "worst": {"r": worst[0],
                          "a": os.path.basename(paths[worst[1]]) if worst[1] is not None else None,
                          "b": os.path.basename(paths[worst[2]]) if worst[2] is not None else None}}

    raise ValueError("不认识的操作：%s" % op)


ROUTES = {
    ("GET", "/api/ops"): ops,
}
