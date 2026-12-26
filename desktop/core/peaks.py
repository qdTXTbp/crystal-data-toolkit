# -*- coding: utf-8 -*-
"""峰检测：平滑、半高宽、find_peaks。纯标准库。"""
from bisect import bisect_left
import math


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

def _flank_minima(values, indices, candidates):
    """Minima to the nearest strictly higher value in scan order.

    Fold the entire interval of every popped peak into this one. Equal
    maxima remain traversable, as in the two-sided prominence definition.
    Each sample enters the stack once, even for periodic spectra.
    """
    stack = []
    floors = {}
    for i in indices:
        high = low = values[i]
        while stack and stack[-1][0] <= high:
            low = min(low, stack.pop()[1])
        stack.append((high, low))
        if i in candidates:
            floors[i] = low
    return floors


def _separated(xs, scored, distance):
    """Highest prominence first, enforcing separation in real axis units."""
    # A three-sample minimum applies independently of the requested physical
    # separation. Index the candidates rather than assuming a uniform grid.
    ordered = sorted((xs[i], i) for i, _, _ in scored)
    excluded = set()
    kept = []
    for i, prom, base in scored:
        if i in excluded:
            continue
        kept.append((i, prom, base))
        excluded.update(range(i - 2, i + 3))
        if distance:
            pos = bisect_left(ordered, (xs[i], i))
            for step in (-1, 1):
                k = pos + step
                while 0 <= k < len(ordered) and abs(ordered[k][0] - xs[i]) < distance:
                    excluded.add(ordered[k][1])
                    k += step
    return sorted(kept)


def find_peaks(xs, ys, min_distance=20.0, window=9, thresh_pct=3.0):
    n = len(ys)
    if n < window + 2:
        return []
    sm = _moving_average(ys, window)
    if any(not math.isfinite(v) for v in sm):
        raise ValueError("平滑结果超出数值范围，请核对强度和单位。")
    resid = sorted(abs(ys[i] - sm[i]) for i in range(n))
    noise = resid[n // 2] * 1.4826
    span = max(sm) - min(sm)
    thresh = max(noise * 3.0, span * float(thresh_pct) / 100.0)
    if thresh <= 0:
        return []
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
    if not cand:
        return []
    candidates = set(cand)
    left = _flank_minima(sm, range(n), candidates)
    right = _flank_minima(sm, reversed(range(n)), candidates)
    scored = []
    for i in cand:
        base = max(left[i], right[i])
        prom = sm[i] - base
        if prom >= thresh:
            scored.append((i, prom, base))
    scored.sort(key=lambda t: -t[1])
    kept = _separated(xs, scored, abs(float(min_distance)))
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
