# -*- coding: utf-8 -*-
"""/api/ops —— 多谱运算：平均 / 相减 / 拼接 / 相似度矩阵。

这些在原版 Tk 工具里是"分析工具"菜单下的独立对话框；这里做成统一的接口，
前端选中多条谱后调用即可。
"""
import io
import math
import os
import tempfile

import jws2csv as J

from .core import STATE, series

SPECTRUM_EXT = (".csv", ".jws", ".jrs", ".spc", ".jdx", ".dx", ".txt", ".dat", ".tsv", ".asc", ".xy", ".dpt")


def _load(path):
    """返回 (xlabel, xs, ys) —— 只取第一条通道。"""
    xlabel, ser = series(path)
    if not ser:
        raise ValueError("空谱：%s" % os.path.basename(path))
    _lab, xs, ys, _c = ser[0]
    return xlabel, list(xs), list(ys)


def _shared_grid(paths):
    """Compare measured coordinates, never truncate two scans to a common row count."""
    loaded = [_load(p) for p in paths]
    label, xs, _ = loaded[0]
    aligned = []
    for axis, x, y in loaded:
        if len(x) != len(xs) or len(y) != len(xs) or not x:
            raise ValueError("采样点数不同，请先按物理坐标重采样。")
        if x[0] > x[-1] and xs[0] < xs[-1] or x[0] < x[-1] and xs[0] > xs[-1]:
            x, y = x[::-1], y[::-1]
        if any(not math.isclose(a, b, rel_tol=1e-10, abs_tol=1e-10) for a, b in zip(xs, x)):
            raise ValueError("采样坐标不一致，请先对齐光谱。")
        if (axis or "").casefold().strip() != (label or "").casefold().strip():
            raise ValueError("横轴声明不一致，请先核对单位和测量技术。")
        aligned.append((axis, x, y))
    return aligned


def _png(ser, title, xlabel):
    out = os.path.join(tempfile.gettempdir(), "_ops.png")
    J.render_png(out, ser, title, xlabel or "x", "Intensity",
                 plot=dict(J._plot_opts(None)), width=1600, height=1000)
    with open(out, "rb") as fh:
        return fh.read()


def _need(n, have, what):
    if have < n:
        raise ValueError("%s 至少需要 %d 条谱（现在 %d 条）" % (what, n, have))


def ops(q):
    op = str(q.get("op", ["average"])[0]).lower()
    raw = q.get("paths", [""])[0]
    paths = [p for p in raw.split("|") if p]
    if not paths:
        paths = list(STATE["files"])
    paths = [p for p in paths if p.lower().endswith(SPECTRUM_EXT)]
    if not paths:
        raise ValueError("没有可用的光谱文件")

    if op == "average":
        loaded = _shared_grid(paths)
        xs = loaded[0][1]
        n = len(xs)
        acc = [0.0] * n
        for _x, _xs, ly in loaded:
            for i in range(n):
                acc[i] += ly[i]
        ys = [v / len(loaded) for v in acc]
        ser = [("平均（%d 条）" % len(loaded), xs[:n], ys, J.overlay_color(0))]
        return {"op": op, "count": len(loaded), "points": n,
                "png_b64": __import__("base64").b64encode(
                    _png(ser, "平均光谱（%d 条）" % len(loaded), loaded[0][0])
                ).decode("ascii")}

    if op == "subtract":
        _need(2, len(paths), "相减")
        (lab_a, xa, ya), (_, _, yb) = _shared_grid(paths[:2])
        n = len(ya)
        ys = [ya[i] - yb[i] for i in range(n)]
        ser = [("A−B", list(xa[:n]), ys, J.overlay_color(0))]
        return {"op": op, "points": n,
                "png_b64": __import__("base64").b64encode(
                    _png(ser, "A − B", lab_a)).decode("ascii")}

    if op == "concat":
        _need(2, len(paths), "拼接")
        xs, ys = [], []
        for p in paths:
            _x, lx, ly = _load(p)
            xs.extend(lx)
            ys.extend(ly)
        if xs and xs[-1] < xs[0]:
            pair = sorted(zip(xs, ys))
            xs = [p[0] for p in pair]
            ys = [p[1] for p in pair]
        ser = [("拼接（%d 段）" % len(paths), xs, ys, J.overlay_color(0))]
        return {"op": op, "points": len(xs),
                "png_b64": __import__("base64").b64encode(
                    _png(ser, "拼接", "x")).decode("ascii")}

    if op == "similarity":
        loaded = _shared_grid(paths)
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
                r = 0.0 if va * vb == 0 else sum(
                    (a[k] - ma) * (b[k] - mb) for k in range(n)) / (va * vb)
                mat[i][j] = mat[j][i] = round(r, 4)
        # 挑出最不像的一对，直接给结论
        worst = (1.0, None, None)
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
