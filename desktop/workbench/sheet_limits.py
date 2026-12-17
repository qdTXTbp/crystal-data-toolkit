"""Physical display limits for sheet plots. The data and error arrays stay full size."""
import math


def parse(limits, axes):
    if not isinstance(limits, dict) or limits.keys() - {"x", "y", "y2"}:
        raise ValueError("出图范围仅支持 X、Y 和右 Y。")
    for name, pair in limits.items():
        if (not isinstance(pair, list) or len(pair) != 2 or
                any(type(n) not in (int, float) or not -1e300 <= n <= 1e300 for n in pair)
                or pair[0] >= pair[1] or axes.get(name + "Log") and pair[0] <= 0):
            raise ValueError(f"{name} 出图范围需填写递增的两个有限数，对数轴须为正。")
    return limits


def padded(lo, hi, log):
    if log:
        lo, hi = math.log10(lo), math.log10(hi)
    margin = max(1., abs(hi)*.05) if hi == lo else (hi-lo)*.05
    lo, hi = lo-margin, hi+margin
    if log:
        try:
            lo, hi = 10.**lo, 10.**hi
        except OverflowError as exc:
            raise ValueError("对数轴范围过大，请调整单位。") from exc
    return [lo, hi]


def resolve(data, limits):
    axes = data["axes"]
    cut = next((m for m in data.get("marks", []) if m["kind"] == "break"), None)
    if "y2" in limits and not data.get("ylabel_right"):
        raise ValueError("请清除右 Y 出图范围，或设置右 Y 列。")
    if cut and "x" in limits and not limits["x"][0] < cut["x"] < cut["end"] < limits["x"][1]:
        raise ValueError("固定范围须保留断轴两侧，请调整范围或移除断轴。")

    def hidden(x):
        return cut is not None and cut["x"] < x < cut["end"]

    xlo, xhi = limits.get("x", (-math.inf, math.inf))
    spans = {}
    left = right = False
    for c in data["series"]:
        side = "y2" if c.get("side") == "right" else "y"
        ylo, yhi = limits.get(side, (-math.inf, math.inf))
        errors = c.get("errors")
        visible = False
        xs = spans.setdefault("x", [math.inf, -math.inf])
        ys = spans.setdefault(side, [math.inf, -math.inf])
        for i, (x, y) in enumerate(zip(c["x"], c["y"])):
            if x is None or y is None or hidden(x):
                continue
            u = (errors[i] or 0) if errors else 0
            low, high = y-u, y+u
            if not math.isfinite(low) or not math.isfinite(high):
                raise ValueError("误差棒超出有限范围，请调整单位。")
            xs[0], xs[1] = min(xs[0], x), max(xs[1], x)
            ys[0], ys[1] = min(ys[0], low), max(ys[1], high)
            if xlo <= x <= xhi and ylo <= y <= yhi:
                visible = True
                if cut:
                    left |= x <= cut["x"]
                    right |= x >= cut["end"]
        if not visible:
            raise ValueError(f"{c['label']} 在出图范围内没有实测点，请扩大范围。")
    if cut and not (left and right):
        raise ValueError("断轴两侧均需保留实测点。")
    frame = {}
    for key, (lo, hi) in spans.items():
        log = axes.get(key + "Log", False)
        if key in limits:
            lo, hi = limits[key]
        elif key != "x":
            lo, hi = padded(lo, hi, log)
        if (not math.isfinite(hi-lo) or not lo < hi or
                log and (lo <= 0 or math.log10(lo) >= math.log10(hi))):
            raise ValueError(f"{key} 坐标范围无法表示，请调整单位。")
        ticks = data.get("ticks", {}).get(key)
        if ticks and not any(lo <= n <= hi and not (key == "x" and hidden(n)) for n in ticks):
            raise ValueError(f"{key} 轴范围内没有可见的自定义刻度。")
        frame[key] = [lo, hi]
    for mark in data.get("marks", []):
        if mark["kind"] == "break":
            continue
        side = "y2" if mark.get("side") == "right" else "y"
        if (not xlo <= mark["x"] <= mark.get("end", mark["x"]) <= xhi or
                mark["kind"] in ("text", "arrow") and not frame[side][0] <= mark["y"] <= frame[side][1]):
            raise ValueError("出图范围会隐藏标注，请扩大范围或先调整标注。")
    return frame
