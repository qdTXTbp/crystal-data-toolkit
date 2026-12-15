"""Shared-scale spectral comparisons. Keep display choices with the saved result."""
import math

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


def compact(text, limit):
    if len(text) <= limit:
        return text
    return text[:limit-5] + "…" + text[-4:]


def columns(cfg):
    return max(1, min(4, int((cfg["width"] - 20)*2.83 / (cfg["font"]*18))))


def height(view, cfg):
    panels = view["panels"]
    legend_rows = sum(math.ceil(len(p)/columns(cfg)) for p in panels) if cfg["legend"] else 0
    return (max(55, cfg["width"]*.52) if len(panels)==1 else 39*len(panels)) + 15 + legend_rows*cfg["font"]*.63


def draw(fig, data, cfg):
    view = data["spectral_view"]
    panels = view["panels"]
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
            line, = ax.plot(curve["x"], curve["y"], color=color, lw=cfg["line"],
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
    fig.supylabel(data["ylabel"], fontsize=cfg["font"])
