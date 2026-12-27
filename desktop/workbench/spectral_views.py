"""Shared-scale spectral comparisons. Keep display choices with the saved result."""
import math
from pathlib import PureWindowsPath

COLORS = ("#0072B2", "#D55E00", "#008568", "#A84983", "#855600", "#504890", "#333333", "#427681")
DASHES = ([], [6, 3], [1, 2], [6, 2, 1, 2], [3, 2], [8, 2, 2, 2, 2, 2], [10, 3], [3, 2, 1, 2])
MARKERS = "os^DvP<X"


def symbol(index):
    # Rotate the marker every eight curves so all 32 allowed combinations are distinct.
    return dict(color=COLORS[index % 8], dash=DASHES[index % 8],
                marker=MARKERS[(index + index // 8) % 8])


def limits(curves, key, margin):
    lo = min(min(c[key]) for c in curves)
    hi = max(max(c[key]) for c in curves)
    pad = (hi-lo or abs(hi) or 1) * margin
    return [lo-pad, hi+pad]


def layout(curves, options):
    palette = options.get("palette", "accessible")
    if palette not in ("accessible", "mono"):
        raise ValueError("请选择色觉友好或黑白线型。")
    panels = {}
    for i, curve in enumerate(curves):
        key = curve["group_id"] if options.get("facets") else ""
        panels.setdefault(key, []).append(i)
    if len(panels) > 8:
        raise ValueError("最多支持 8 个分组，请减少分组或取消分面。")
    return dict(palette=palette, xlim=limits(curves, "x", .025), ylim=limits(curves, "y", .08),
                panels=list(panels.values()))


def stack(data, spec, normalized):
    """Keep data.series unchanged. Its numbers refer to the original item list."""
    if not isinstance(spec, dict) or spec.keys() - {"step", "order"}:
        raise ValueError("堆叠设置仅接受偏移步长和曲线顺序。")
    step = spec.get("step")
    if type(step) not in (int, float) or not 0 < abs(step) < 1e100:
        raise ValueError("等距堆叠需要非零、有限且绝对值小于 10¹⁰⁰ 的纵向步长。")
    numbers = list(range(1, len(data["rows"])+1))
    order = spec.get("order", numbers)
    if (not isinstance(order, list) or len(order) != len(numbers)
            or any(type(i) is not int for i in order) or sorted(order) != numbers):
        raise ValueError("曲线顺序须包含全部记录，每个编号仅一次。")
    unit = "无量纲" if normalized else data["ylabel"]
    if not normalized and unit.strip().casefold() in {
            "", "未知", "未注明", "未记录", "unknown", "n/a", "na", "?", "-", "—"}:
        raise ValueError("按原始强度堆叠需明确同一纵轴单位，或改用独立归一化。")

    view = data["spectral_view"]
    curves = data["series"]
    rank = {number: i for i, number in enumerate(order)}
    panels = view["panels"]
    if all(len(indices) < 2 for indices in panels):
        raise ValueError("至少一个面板需要两条未排除的曲线。请取消分面或调整分组。")
    # Excluded records keep their table numbers but never occupy an offset.
    offsets, ranges = [], []
    for panel, indices in enumerate(panels, 1):
        indices.sort(key=lambda i: rank[curves[i]["number"]])
        for pos, i in enumerate(indices):
            curve = curves[i]
            delta = pos * float(step) if pos else 0.
            lo, hi = min(curve["y"]), max(curve["y"])
            low, high = lo + delta, hi + delta
            if (not math.isfinite(low) or not math.isfinite(high)
                    or lo != hi and low == high or delta and (low, high) == (lo, hi)):
                raise ValueError("偏移与信号量级相差过大，请调整步长或独立归一化。")
            offsets.append(dict(panel=panel, number=curve["number"], position=pos+1,
                                offset=delta, unit=unit))
            ranges.append({"y": (low, high)})
    view["ylim"] = limits(ranges, "y", .08)
    if not all(math.isfinite(v) for v in view["ylim"]) or view["ylim"][0] >= view["ylim"][1]:
        raise ValueError("堆叠后纵轴范围无效，请调整步长或独立归一化。")
    view["stack"] = dict(step=float(step), unit=unit, normalized=normalized)
    data["display_offsets"] = offsets
    data["summary"] += f" · 等距堆叠 ΔY 步长 {step:+g} {unit}（仅显示）"
    return dict(step=float(step), order=order)


def stack_note(data):
    view = data["spectral_view"]
    spec = view["stack"]
    scale = "各条原谱先除以自身最大绝对强度" if spec["normalized"] else "按原始强度绘图"
    rows = []
    for entry in data["display_offsets"]:
        value = f"{entry['offset']:+.12g}"
        rows.append(f"面板 {entry['panel']} 曲线 {entry['number']} ΔY={value}")
    return (f"等距堆叠 · {scale}，再按以下顺序逐条纵向偏移（{spec['unit']}）。"
            "每个面板从零开始，跳过已排除的记录。原件、峰顶强度与分组统计未经平移。\n"
            + "，".join(rows))


def compact(text, limit):
    if len(text) <= limit:
        return text
    return text[:limit-5] + "…" + text[-4:]


def _stack_sources(data):
    """Distinguish repeated measurements of one sample without exposing paths."""
    if len({curve["sample"] for curve in data["series"]}) != 1:
        return {}
    names = {}
    for row in data.get("rows", []):
        source = row.get("来源")
        number = row.get("曲线号")
        if number is not None and isinstance(source, str):
            stem = " ".join(PureWindowsPath(source).stem.split())
            if stem:
                names[number] = compact(stem, 10 if stem.isascii() else 6)
    return names if len(set(names.values())) > 1 else {}



def columns(cfg):
    return max(1, min(4, int((cfg["width"] - 20)*2.83 / (cfg["font"]*18))))


def height(view, cfg):
    panels = view["panels"]
    legend_rows = sum(math.ceil(len(p)/columns(cfg)) for p in panels) if cfg["legend"] else 0
    return (max(55, cfg["width"]*.52) if len(panels)==1 else 39*len(panels)) + 15 + legend_rows*cfg["font"]*.63


def draw(fig, data, cfg):
    view = data["spectral_view"]
    panels = view["panels"]
    offsets = {entry["number"]: entry["offset"] for entry in data.get("display_offsets", [])}
    sources = _stack_sources(data) if offsets else {}
    axes = fig.subplots(len(panels), 1, sharex=True, sharey=True, squeeze=False)[:, 0]
    for ax, indices in zip(axes, panels):
        for index in indices:
            curve = data["series"][index]
            style = curve["style"]
            color = "#222222" if cfg["mono"] else style["color"]
            step = max(1, len(curve["x"]) // 9)
            polarization = curve.get("polarization")
            label = f'{curve["number"]} · {compact(curve["sample"], 10)}'
            if polarization:
                label += " · " + compact(polarization, 6)
            ys = curve["y"]
            if offsets:
                delta = offsets[curve["number"]]
                ys = [v + delta for v in ys]
                name = sources.get(curve["number"]) or compact(curve["sample"], 6)
                label = f'{curve["number"]} · {name} ΔY{delta:+.5g}'
            line, = ax.plot(curve["x"], ys, color=color, lw=cfg["line"],
                            marker=style["marker"], markersize=4, markeredgewidth=.85,
                            markerfacecolor="white", markevery=(index*step//8 % step, step),
                            label=label)
            if style["dash"]:
                line.set_dashes(style["dash"])
        if data["facets"]:
            group = data["series"][indices[0]]["group"]
            ax.set_title(compact(group, 18), loc="left", fontsize=cfg["font"])
        if cfg["legend"]:
            ax.legend(loc="lower center", bbox_to_anchor=(.5, 1.0), frameon=False,
                      fontsize=max(6, cfg["font"]-1), ncol=columns(cfg), columnspacing=.9,
                      handlelength=3, borderaxespad=1.65 if data["facets"] else .25)
        ax.tick_params(direction="in", top=True, right=True)
    axes[-1].set_xlim(*view["xlim"][::-1] if cfg["reverse"] else view["xlim"])
    axes[-1].set_ylim(*view["ylim"])
    axes[-1].set_xlabel(data["axis"])
    ylabel = data["ylabel"]
    if offsets:
        ylabel += f' · 堆叠步长 {view["stack"]["step"]:+.5g}'
    fig.supylabel(ylabel, fontsize=cfg["font"])
