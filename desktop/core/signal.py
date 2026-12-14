# -*- coding: utf-8 -*-
"""信号处理：去尖峰、平滑、基线、寻峰与峰簇分析。

纯计算 + numpy/math，不 import tkinter。绘图要用的 _process_signal 也在这里，
所以 core.render 以后可以直接复用它。
"""
import math

try:
    import irlib
except Exception:      # noqa: BLE001
    irlib = None

from .i18n import T, _sp
from .peaks import _moving_average, _peak_fwhm, find_peaks
from .plotopts import _plot_opts

def _axis_ticks(xmin, xmax, step, start=None):
    try:
        step = float(step)
    except (TypeError, ValueError):
        step = 200.0
    if not step > 0:
        step = 200.0
    if start is None:
        first = math.ceil(xmin / step) * step
    else:
        first = float(start)
        if first < xmin - 1e-9:
            first += math.ceil((xmin - first) / step) * step
    count = int(math.floor((xmax - first) / step + 1e-9)) + 1
    if count <= 0:
        return [xmin]
    count = min(count, 400)
    return [first + i * step for i in range(count)]

def _solve(a, b):
    size = len(b)
    for col in range(size):
        piv = max(range(col, size), key=lambda r: abs(a[r][col]))
        if abs(a[piv][col]) < 1e-12:
            return None
        if piv != col:
            a[col], a[piv] = a[piv], a[col]
            b[col], b[piv] = b[piv], b[col]
        for r in range(size):
            if r != col and a[r][col]:
                factor = a[r][col] / a[col][col]
                for c in range(col, size):
                    a[r][c] -= factor * a[col][c]
                b[r] -= factor * b[col]
    return [b[i] / a[i][i] for i in range(size)]

def _baseline_poly(values, degree=2):
    n = len(values)
    size = degree + 1
    if n <= size:
        return [0.0] * n
    a = [[0.0] * size for _ in range(size)]
    b = [0.0] * size
    for i in range(n):
        pows = [1.0]
        for _k in range(2 * degree):
            pows.append(pows[-1] * i)
        for j in range(size):
            b[j] += values[i] * pows[j]
            for k in range(size):
                a[j][k] += pows[j + k]
    coef = _solve(a, b)
    if coef is None:
        return [0.0] * n
    out = []
    for i in range(n):
        v = 0.0
        for k, c in enumerate(coef):
            v += c * (i ** k)
        out.append(v)
    return out

def _baseline_linear(values):
    n = len(values)
    if n < 4:
        return [0.0] * n
    k = max(2, n // 20)
    left = sum(values[:k]) / k
    right = sum(values[-k:]) / k
    step = (right - left) / (n - 1)
    return [left + step * i for i in range(n)]

def _rolling_min(values, window):
    n = len(values)
    window = max(3, int(window))
    if window % 2 == 0:
        window += 1
    if window >= n:
        window = n if n % 2 else n - 1
    half = window // 2
    block = window
    pre = [0.0] * n
    suf = [0.0] * n
    for start in range(0, n, block):
        end = min(n, start + block)
        cur = values[start]
        for i in range(start, end):
            if values[i] < cur:
                cur = values[i]
            pre[i] = cur
        cur = values[end - 1]
        for i in range(end - 1, start - 1, -1):
            if values[i] < cur:
                cur = values[i]
            suf[i] = cur
    out = [0.0] * n
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n - 1, i + half)
        if lo // block == hi // block:
            out[i] = min(values[lo:hi + 1])
        else:
            out[i] = suf[lo] if suf[lo] < pre[hi] else pre[hi]
    return out

def _rolling_max(values, window):
    return [-v for v in _rolling_min([-v for v in values], window)]

def _median_filter(values, window):
    n = len(values)
    window = max(3, int(window))
    if window % 2 == 0:
        window += 1
    half = window // 2
    if n < window:
        return list(values)
    out = [0.0] * n
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        seg = sorted(values[lo:hi])
        out[i] = seg[len(seg) // 2]
    return out

def remove_spikes(values, window=5, thresh=8.0, max_width=3, min_rel=0.15):
    """剔除尖峰（宇宙射线 / 坏点）。

    判定用两个条件同时约束，避免误伤真实拉曼峰：
      1) 与中值滤波的偏差超过 thresh × 噪声尺度（噪声用一阶差分稳健估计）；
      2) 该偏差还要达到邻域动态范围的一定比例（尖峰是突跳，窄峰峰顶的偏差
         相对整段信号的起伏很小）；
      3) 连续命中宽度不超过 max_width（真实峰即便很窄，偏离也是连续多点的）。
    命中的点用两侧邻点线性插值补回。
    """
    n = len(values)
    window = max(3, int(window))
    if window % 2 == 0:
        window += 1
    if n < window + 2:
        return list(values), []
    diffs = sorted(abs(values[i + 1] - values[i]) for i in range(n - 1))
    sigma = diffs[len(diffs) // 2] * 1.4826 / math.sqrt(2.0)
    span_all = abs(max(values) - min(values))
    sigma = max(sigma, span_all * 1e-9, 1e-12)
    limit = sigma * float(thresh)

    med = _median_filter(values, window)
    resid = [values[i] - med[i] for i in range(n)]
    wide = max(window * 4, 21)
    half = wide // 2
    cand = []
    for i in range(n):
        if abs(resid[i]) <= limit:
            continue
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        local = max(values[lo:hi]) - min(values[lo:hi])
        if local > 0 and abs(resid[i]) < float(min_rel) * local:
            continue
        cand.append(i)
    if not cand:
        return list(values), []

    runs = []
    start = prev = cand[0]
    for i in cand[1:]:
        if i == prev + 1:
            prev = i
            continue
        runs.append((start, prev))
        start = prev = i
    runs.append((start, prev))

    accepted = [(a, b) for a, b in runs if b - a + 1 <= max(1, int(max_width))]
    if not accepted:
        return list(values), []
    out = list(values)
    for a, b in accepted:
        if a == 0 or b >= n - 1:
            for i in range(a, b + 1):
                out[i] = med[i]
            continue
        y0 = values[a - 1]
        y1 = values[b + 1]
        span = float(b - a + 2)
        for k, i in enumerate(range(a, b + 1), 1):
            out[i] = y0 + (y1 - y0) * (k / span)
    hits = [i for a, b in accepted for i in range(a, b + 1)]
    return out, hits

def _poly_fit(values, degree, weights=None):
    """加权多项式拟合（横坐标归一化到 [-1,1]，避免高阶病态）。"""
    n = len(values)
    degree = max(0, min(int(degree), 12))
    size = degree + 1
    if n <= size + 1:
        return [0.0] * n
    t = [(2.0 * i / (n - 1)) - 1.0 for i in range(n)]
    a = [[0.0] * size for _ in range(size)]
    b = [0.0] * size
    for i in range(n):
        w = 1.0 if weights is None else float(weights[i])
        if w <= 0.0:
            continue
        pows = [1.0]
        for _k in range(2 * degree):
            pows.append(pows[-1] * t[i])
        for j in range(size):
            b[j] += w * values[i] * pows[j]
            for k in range(size):
                a[j][k] += w * pows[j + k]
    coef = _solve(a, b)
    if coef is None:
        return [0.0] * n
    out = [0.0] * n
    for i in range(n):
        ti = t[i]
        acc = 0.0
        for k in range(size - 1, -1, -1):
            acc = acc * ti + coef[k]
        out[i] = acc
    return out

def _baseline_iter_poly(values, degree=5, iters=20):
    """迭代多项式基线：反复拟合并剔除基线以上的点，最终得到贴着谷底的基线。"""
    n = len(values)
    if n < 12:
        return _baseline_poly(values, 2)
    degree = max(1, min(int(degree), 12))
    weights = [1.0] * n
    base = _poly_fit(values, degree, weights)
    prev = None
    for _ in range(max(1, min(int(iters), 200))):
        base = _poly_fit(values, degree, weights)
        kept = 0
        for i in range(n):
            if values[i] <= base[i]:
                weights[i] = 1.0
                kept += 1
            else:
                weights[i] = 0.0
        if kept < degree + 2:
            for i in range(n):
                weights[i] = 1.0
        if prev is not None and all(abs(base[i] - prev[i]) <= 1e-9 for i in range(n)):
            break
        prev = base
    return base

def _baseline_rolling_ball(values, radius_pts):
    """滚动球基线：形态学开运算（先滑动最小值再滑动最大值）近似球体下切。"""
    r = max(3, int(radius_pts))
    if r % 2 == 0:
        r += 1
    opened = _rolling_max(_rolling_min(values, r), r)
    return _moving_average(opened, max(3, r // 2 * 2 + 1))

def _savgol(values, window, order=2, deriv=0, step=1.0):
    n = len(values)
    window = int(window)
    if window % 2 == 0:
        window += 1
    order = max(0, min(int(order), 6))
    if window < order + 2:
        window = order + 2 + (1 - (order + 2) % 2)
    if window <= 2 or n < window:
        return list(values)
    half = window // 2
    size = order + 1
    a = [[0.0] * size for _ in range(size)]
    for i in range(-half, half + 1):
        pows = [1.0]
        for _k in range(2 * order):
            pows.append(pows[-1] * i)
        for j in range(size):
            for k in range(size):
                a[j][k] += pows[j + k]
    b = [0.0] * size
    if deriv <= order:
        fact = 1.0
        for k in range(1, deriv + 1):
            fact *= k
        b[deriv] = fact
    sol = _solve(a, b)
    if sol is None:
        return list(values)
    coef = [0.0] * window
    for i in range(-half, half + 1):
        t = float(i)
        acc = 0.0
        for k in range(size):
            acc += sol[k] * (t ** k)
        coef[i + half] = acc
    left = [values[0] + (values[0] - values[k]) * (half - j) / k
            for j, k in enumerate(range(1, half + 1))]
    right = [values[-1] + (values[-1] - values[-1 - k]) * (j + 1) / k
             for j, k in enumerate(range(1, half + 1))]
    ext = left + list(values) + right
    scale = (step ** deriv) if step else 1.0
    out = [0.0] * n
    for i in range(n):
        acc = 0.0
        for k in range(window):
            acc += coef[k] * ext[i + k]
        out[i] = acc / scale if scale else acc
    return out

def _process_signal(ys, plot=None, xs=None):
    p = _plot_opts(plot)
    out = list(ys)
    step = None
    if xs and len(xs) > 1:
        step = abs(xs[1] - xs[0]) or None

    if p.get("despike"):
        out = remove_spikes(out, p["despike_window"], p["despike_thresh"])[0]

    mode = str(p.get("baseline") or "none").lower()
    if mode == "none":
        mode = ""
    if mode == "linear":
        out = [v - b for v, b in zip(out, _baseline_linear(out))]
    elif mode == "poly2":
        out = [v - b for v, b in zip(out, _baseline_poly(out, 2))]
    elif mode == "iterpoly":
        out = [v - b for v, b in zip(
            out, _baseline_iter_poly(out, p["baseline_degree"], p["baseline_iters"]))]
    elif mode == "rolling" and step:
        win = max(3, int(round(abs(float(p["baseline_window"])) / step)))
        base = _moving_average(_rolling_min(out, win), win if win % 2 else win + 1)
        out = [v - b for v, b in zip(out, base)]
    elif mode == "rolling_ball" and step:
        win = max(3, int(round(abs(float(p["baseline_window"])) / step)))
        out = [v - b for v, b in zip(out, _baseline_rolling_ball(out, win))]
    elif mode == "snip":
        # SNIP：XRD 经典削峰背景（适合"峰很多、背景缓慢"的谱）
        try:
            import xrdlib as _xd
            out = [v - b for v, b in zip(out, _xd.snip_background(out))]
        except Exception:      # noqa: BLE001
            pass
    elif mode == "asls":
        # 非对称最小二乘：保峰基线（拉曼/荧光的常用首选）
        try:
            import speclib as _sp
            lam = float(p.get("baseline_asls_lam") or 1e6)
            asym = float(p.get("baseline_asls_p") or 0.01)
            out = [v - b for v, b in zip(out, _sp.asls_baseline(out, lam=lam, p=asym))]
        except Exception:      # noqa: BLE001 - 模块缺失时退回不动
            pass

    # 红外物理换算（B11）：ATR 按穿透深度拉平；K–M 把漫反射转成吸收函数。
    # 放在平滑之前：先做物理换算，再做数值平滑，顺序反了会把校正系数也一起磨平。
    ir_mode = str(p.get("ir_correct") or "none").lower()
    if ir_mode in ("atr", "km") and irlib is not None:
        try:
            if ir_mode == "atr" and xs:
                out, _ref = irlib.atr_correct(xs, out)
            elif ir_mode == "km":
                out = irlib.kubelka_munk(out)
        except Exception:      # noqa: BLE001
            pass

    w = int(p["smooth_window"] or 1)
    deriv = int(p["derivative"] or 0)
    if deriv:
        out = _savgol(out, max(w, 11), order=2, deriv=deriv, step=step or 1.0)
    elif w >= 3:
        if p["smooth_mode"] == "sg":
            out = _savgol(out, w, order=2)
        else:
            out = _moving_average(out, w)

    norm = p["normalize"]
    if norm == "max":
        m = max(out) if out else 0.0
        if m:
            out = [v / m for v in out]
    elif norm == "minmax":
        lo = min(out) if out else 0.0
        hi = max(out) if out else 1.0
        if hi > lo:
            out = [(v - lo) / (hi - lo) for v in out]
    return out

def _nearest_index(xs, x):
    n = len(xs)
    if n == 0:
        return 0
    if n > 2:
        step = xs[1] - xs[0]
        if step:
            guess = int(round((x - xs[0]) / step))
            if 0 <= guess < n:
                return guess
    return min(range(n), key=lambda i: abs(xs[i] - x))

def _peak_at(xs, ys, idx):
    n = len(ys)
    if n == 0:
        return {"index": 0, "x": 0.0, "y": 0.0, "base": 0.0,
                "prominence": 0.0, "fwhm": 0.0}
    idx = max(0, min(n - 1, idx))
    v = ys[idx]
    left_min = v
    j = idx - 1
    while j >= 0 and ys[j] <= v:
        if ys[j] < left_min:
            left_min = ys[j]
        j -= 1
    right_min = v
    j = idx + 1
    while j < n and ys[j] <= v:
        if ys[j] < right_min:
            right_min = ys[j]
        j += 1
    base = max(left_min, right_min)
    return {"index": idx, "x": xs[idx] if idx < len(xs) else float(idx),
            "y": v, "base": base, "prominence": v - base,
            "fwhm": _peak_fwhm(xs, ys, idx, base)}

def analyze_peaks(xs, ys, plot=None, processed=False):
    p = _plot_opts(plot)
    sig = ys if processed else _process_signal(ys, p, xs)
    peaks = find_peaks(xs, sig, p["peak_min_dist"], thresh_pct=p["peak_thresh_pct"])
    for pk in peaks:
        pk["manual"] = False
    # 用户删掉的自动峰：按峰位抹掉。容差取“最小峰间距”的一半，与手动峰
    # 合并的判据一致 —— 该间距下自动峰之间至少隔这么远，只可能命中一个。
    hidden = p.get("hidden_peaks") or []
    if hidden:
        tol = max(1.0, abs(float(p["peak_min_dist"])) / 2.0)
        peaks = [pk for pk in peaks
                 if not any(abs(pk["x"] - float(hv)) <= tol for hv in hidden)]
    manual = p.get("manual_peaks") or []
    if manual:
        dup = max(1.0, abs(float(p["peak_min_dist"])) / 2.0)
        step = abs(xs[1] - xs[0]) if len(xs) > 1 else 0.0
        w = max(1, int(round(dup / step))) if step else 0
        for mv in manual:
            idx = _nearest_index(xs, float(mv))
            if w:
                lo = max(0, idx - w)
                hi = min(len(sig), idx + w + 1)
                if hi > lo:
                    idx = max(range(lo, hi), key=lambda i: sig[i])
            px = xs[idx] if idx < len(xs) else float(idx)
            if any(abs(px - pk["x"]) <= dup for pk in peaks):
                continue
            pk = _peak_at(xs, sig, idx)
            if pk["prominence"] <= 0 and step:
                w2 = max(3, int(round(dup / step)))
                lo2 = max(0, idx - w2)
                hi2 = min(len(sig), idx + w2 + 1)
                if hi2 > lo2:
                    base2 = min(sig[lo2:hi2])
                    pk["base"] = base2
                    pk["prominence"] = sig[idx] - base2
                    pk["fwhm"] = _peak_fwhm(xs, sig, idx, base2)
            pk["manual"] = True
            peaks.append(pk)
        peaks.sort(key=lambda pk: pk["x"])
    strongest = max((pk["prominence"] for pk in peaks), default=0.0)
    for pk in peaks:
        pk["rel"] = (100.0 * pk["prominence"] / strongest) if strongest > 0 else 0.0
    return peaks

def _merge_tol(p):
    """峰位合并容差：peak_merge_tol 未设时沿用“最小峰间距”。"""
    tol = p.get("peak_merge_tol")
    if tol is None:
        tol = abs(float(p["peak_min_dist"]))
    return max(1e-9, abs(float(tol)))

def peak_clusters(series, plot=None):
    """把多条谱的峰位并到一起，邻近的归为同一个峰。

    返回按波数升序排列的列表，每项：
        {"x": 簇内平均波数, "xs": [各成员峰位], "n": 成员数,
         "curves": 参与的数据集序号集合, "manual": 是否全是手动峰}

    判据：与簇内已有序号的**均值**相差不超过容差就并入，否则另起一簇。
    用均值而不是“与上一个成员比较”，是为了避免链式漂移把一整段峰串成一簇。
    容差取 peak_merge_tol，未设时沿用“最小峰间距”。
    """
    p = _plot_opts(plot)
    tol = _merge_tol(p)

    found = []
    for k, item in enumerate(series):
        xs, ys = item[1], item[2]
        if not xs or not ys:
            continue
        for pk in analyze_peaks(xs, ys, p, processed=True):
            found.append((pk["x"], k, bool(pk.get("manual"))))
    found.sort(key=lambda t: t[0])

    clusters = []
    for x, k, manual in found:
        if clusters and abs(x - clusters[-1]["x"]) <= tol:
            c = clusters[-1]
            c["xs"].append(x)
            c["x"] = sum(c["xs"]) / len(c["xs"])
            c["n"] = len(c["xs"])
            c["curves"].add(k)
            c["manual"] = c["manual"] and manual
        else:
            clusters.append({"x": x, "xs": [x], "n": 1, "curves": {k},
                             "manual": manual})
    return clusters
