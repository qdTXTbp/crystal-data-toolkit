# -*- coding: utf-8 -*-
"""峰检测：平滑、半高宽、find_peaks。纯标准库。"""
def _moving_average(values, window):
    n = len(values)
    if window < 3 or n < window:
        return list(values)
    half = window // 2
    prefix = [0.0]
    for v in values:
        prefix.append(prefix[-1] + v)
    out = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        out.append((prefix[hi] - prefix[lo]) / (hi - lo))
    return out

def _peak_fwhm(xs, ys, idx, base):
    peak = ys[idx]
    if peak <= base:
        return 0.0
    half = base + (peak - base) / 2.0
    n = len(ys)
    li = idx
    while li > 0 and ys[li] > half:
        li -= 1
    ri = idx
    while ri < n - 1 and ys[ri] > half:
        ri += 1
    if len(xs) > 1:
        return abs(xs[ri] - xs[li])
    return float(ri - li)

def find_peaks(xs, ys, min_distance=20.0, window=9, thresh_pct=3.0):
    n = len(ys)
    if n < window + 2:
        return []
    sm = _moving_average(ys, window)
    resid = sorted(abs(ys[i] - sm[i]) for i in range(n))
    noise = resid[n // 2] * 1.4826
    span = max(sm) - min(sm)
    thresh = max(noise * 3.0, span * float(thresh_pct) / 100.0)
    if thresh <= 0:
        return []
    step = abs(xs[1] - xs[0]) if len(xs) > 1 else 1.0
    if not step:
        step = 1.0
    min_pts = max(3, int(round(abs(min_distance) / step)))
    cand = []
    for i in range(1, n - 1):
        if sm[i] >= sm[i - 1] and sm[i] > sm[i + 1]:
            # A narrow peak can produce a flat moving-average top. Use the
            # strongest measured sample on that top, resolving ties centrally.
            left = i
            while left > 0 and sm[left - 1] == sm[i]:
                left -= 1
            if left == 0:
                continue
            if left == i:
                cand.append(i)
            else:
                middle = (left + i) / 2
                cand.append(max(range(left, i+1), key=lambda k: (ys[k], -abs(k-middle))))
    scored = []
    for i in cand:
        left_min = sm[i]
        j = i - 1
        while j >= 0 and sm[j] <= sm[i]:
            if sm[j] < left_min:
                left_min = sm[j]
            j -= 1
        right_min = sm[i]
        j = i + 1
        while j < n and sm[j] <= sm[i]:
            if sm[j] < right_min:
                right_min = sm[j]
            j += 1
        base = max(left_min, right_min)
        prom = sm[i] - base
        if prom >= thresh:
            scored.append((i, prom, base))
    scored.sort(key=lambda t: -t[1])
    kept = []
    for i, prom, base in scored:
        if all(abs(i - k) >= min_pts for k, _p, _b in kept):
            kept.append((i, prom, base))
    kept.sort()
    peaks = []
    for i, prom, base in kept:
        peaks.append({
            "index": i,
            "x": xs[i],
            "y": ys[i],
            "base": base,
            "prominence": prom,
            "fwhm": _peak_fwhm(xs, ys, i, base),
        })
    return peaks
