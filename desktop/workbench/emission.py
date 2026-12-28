"""Self-luminous colour from response-corrected spectral radiant or photon flux."""
from __future__ import annotations

import csv
from io import StringIO
import math
import re
import numpy as np

from . import colorimetry
from .research_plot import colors, wrap

_QUANTITIES = {"relative": "相对光谱辐射功率", "power": "光谱辐射功率 (W/nm)",
               "photons": "光谱光子通量 (光子数/s/nm)"}
_HC_NM = 6.62607015e-34 * 299792458 * 1e9  # Exact SI definitions, J nm.
_MARKS = ("o", "s", "^", "D", "v", "P", "X", "<", ">", "h", "p", "*")


def _validate(options):
    if options.get("corrected") is not True:
        raise ValueError("请先扣除暗信号、校正仪器的波长响应，并确认发射谱量及波长单位。")
    if options.get("quantity") not in _QUANTITIES or options.get("observer") not in ("2", "10"):
        raise ValueError("请明确选择发射谱量和 CIE 标准观察者。")
    if options.get("band") not in ("full", "visible", "measured"):
        raise ValueError("请选择发射积分范围。")
    wavelength = options["wavelength"]
    if re.search(r"波数|频率|能量|μm|µm|微米|cm|angstrom|eV|Å|(?:^|\W)um\b", wavelength, re.I):
        raise ValueError("发射色品要求波长轴为 nm。换算波长轴时还须转换对应的光谱密度。")
    names = options["spectra"]
    if len(names) > 24 or len(set(names + [wavelength])) != len(names) + 1:
        raise ValueError("请选择 1–24 个不同的发射谱列，并排除波长列。")
    for name in names:
        if len(name) > 48:
            raise ValueError("发射谱名称过长，建议使用不超过 48 字的样品编号。")
        if re.search(r"透过率|透射率|反射率|吸光度|transmittance|reflectance|absorbance|"
                     r"^(?:A|T|R)\s*[\[(]?%[\])]?$|原始计数|raw\s*counts", name, re.I):
            raise ValueError(f"“{name}”包含非发射谱标记，请核对测量技术。")
        photon = bool(re.search(r"光子|photons?", name, re.I))
        power = bool(re.search(r"辐射功率|\bW\s*/\s*nm", name, re.I))
        if (photon and options["quantity"] != "photons") or (power and options["quantity"] == "photons"):
            raise ValueError(f"“{name}”与所选谱量不一致。光子通量和辐射功率不能混用。")


def _grid(x, band):
    limits = colorimetry.RANGES.get(band)
    if limits:
        lo, hi = limits
        if x[0] > lo or x[-1] < hi:
            raise ValueError(f"发射谱未覆盖 {lo}–{hi} nm。可选择实测区间估算，不能补零外推。")
    else:
        lo, hi = max(float(x[0]), 360.), min(float(x[-1]), 830.)
        if hi - lo < 1:
            raise ValueError("实测波长必须在 360–830 nm 内覆盖至少 1 nm。")
    i = max(0, int(np.searchsorted(x, lo, side="right")) - 1)
    j = min(len(x), int(np.searchsorted(x, hi)) + 1)
    gap = float(np.max(np.diff(x[i:j])))
    if gap > 5.000001:
        raise ValueError("积分范围内有超过 5 nm 的采样间隙，请补测缺段。")
    grid = np.unique(np.concatenate(([lo, hi], x[(x >= lo) & (x <= hi)],
                                     np.arange(math.ceil(lo), math.floor(hi) + 1))))
    # Preserve every measured fractional-nm knot. For an integer-nm grid use the
    # CIE tabulation sum. A finer grid needs quadrature weights in wavelength.
    if np.all(np.diff(grid) == 1.) and grid[0].is_integer():
        return grid, np.ones_like(grid), gap, "1 nm 等间隔求和"
    delta = np.diff(grid)
    weights = np.r_[delta[0], delta[:-1] + delta[1:], delta[-1]] * .5
    return grid, weights, gap, "实测点与 CIE 波长并集上的复合梯形积分"


def calculate(ctx, options):
    from .research import numeric
    _validate(options)
    names = options["spectra"]
    kind = options["quantity"]
    if not names or not 2 <= len(ctx.rows) <= 300000 or len(ctx.rows) * len(names) > 1000000:
        raise ValueError("请提供 2–30 万个波长点，每批至多 100 万个发射强度值。")
    axis = options["wavelength"]
    x = np.array([numeric(row[axis], f"第 {i} 行波长 (nm)", low=1e-4, high=1e8)
                  for i, row in enumerate(ctx.rows, 2)])
    if np.all(np.diff(x) < 0):
        x = x[::-1]
        order = slice(None, None, -1)
    elif np.all(np.diff(x) > 0):
        order = slice(None)
    else:
        raise ValueError("波长必须严格递增或递减。请核对重复波长、混入的第二次扫描和行序。")
    grid, weights, gap, quadrature = _grid(x, options["band"])
    cmfs, reference = colorimetry.reference(options["observer"])
    wavelengths = np.arange(360, 831)
    locus = cmfs[:, :2] / cmfs.sum(axis=1)[:, None]
    xyz_weights = np.column_stack([np.interp(grid, wavelengths, v) for v in cmfs.T]) * weights[:, None]
    rows, notes, signals = [], [], []
    for name in names:
        vals = np.asarray([numeric(r[name], f"第 {i} 行 {name} 发射强度", low=0, high=1e150)
                           for i, r in enumerate(ctx.rows, 2)])[order]
        if kind == "photons":
            vals = vals * (_HC_NM / x)
        spectrum = np.interp(grid, x, vals)
        maximum = float(spectrum.max())
        if maximum <= 0:
            raise ValueError(f"“{name}”在积分范围内没有发射信号，不能计算色品坐标。")
        xyz = [math.fsum(channel) for channel in ((spectrum / maximum)[:, None] * xyz_weights).T]
        if min(xyz) < 0 or xyz[1] <= 0 or not np.all(np.isfinite(xyz)):
            raise ValueError(f"“{name}”的三刺激值无效，请核对谱量和校正。")
        cx, cy = colorimetry.xy(xyz)
        rows.append({"样品": name, "x 色品坐标": cx, "y 色品坐标": cy, "相对 X": 100 * xyz[0] / xyz[1],
                     "相对 Y": 100., "相对 Z": 100 * xyz[2] / xyz[1]})
        signals.append(spectrum.tolist())
    observer = options["observer"]
    limits = f"{grid[0]:g}–{grid[-1]:g} nm"
    if options["band"] != "full":
        notes.append(f"仅积分 {limits}，结果为带限色品估算。未测波段未补零，请勿与全波段结果混用。")
    if gap > 1.000001:
        notes.append("实测间隔大于 1 nm。线性插值无法恢复未采集的窄峰。")
    coords = np.asarray([[r["x 色品坐标"], r["y 色品坐标"]] for r in rows])
    span = np.ptp(coords, axis=0)
    overlap = len({tuple(r) for r in np.round(coords, 7)}) != len(coords)
    if overlap:
        notes.append("部分样品的色品坐标重合，原位叠绘。请查阅附表对应样品编号。")
    zoom = bool(1e-7 < max(span) < .16)
    label = "CIE 1931 · 2°" if observer == "2" else "CIE 1964 · 10°"
    if "excitation_nm" in options:
        label += f" · 激发 {options['excitation_nm']:g} nm"
    desc = (f"{label}，{_QUANTITIES[kind]}，{limits}。{quadrature}。"
            "自发光积分不叠乘照明光源，各谱单独归一至 Y = 100，不比较绝对亮度。")
    if kind == "photons":
        desc += "先按 hc/λ 将每纳米光子通量换算为每纳米辐射功率。"
    return dict(rows=rows, summary=f"{label} · {len(rows)} 条发射谱 · {limits}",
                warnings=notes, axis=desc,
                emission_cie=dict(observer=observer, label=label, reference=reference,
                                  quantity=kind, band=options["band"], gap_nm=gap, method=quadrature,
                                  grid=grid.tolist(), weights_nm=weights.tolist(), spectra=signals,
                                  xyz_weights=xyz_weights.tolist(), locus=locus.tolist(), zoom=zoom))


def height(data, width):
    legend = math.ceil(len(data["rows"]) / max(1, int(width / 45))) * 6
    return max(88, width) + legend + (max(46, width * .39) if data["emission_cie"]["zoom"] else 0)


def draw(fig, data, cfg):
    from matplotlib.patches import Rectangle
    from matplotlib.ticker import MaxNLocator
    view = data["emission_cie"]
    rows = data["rows"]
    locus = np.asarray(view["locus"])
    if view["zoom"]:
        panes = fig.add_gridspec(2, 1, height_ratios=[2., 1.])
        ax, detail = fig.add_subplot(panes[0]), fig.add_subplot(panes[1])
    else:
        ax, detail = fig.add_subplot(111), None
    ax.set(aspect="equal", xlim=(-.045, .845), ylim=(-.035, .945), xlabel="x", ylabel="y")
    ax.set_xticks(np.arange(0, .81, .2))
    ax.set_yticks(np.arange(0, .81, .2))
    ink = "black" if cfg["mono"] else "#344d70"
    ax.plot(*locus.T, lw=cfg["line"], color=ink)
    ax.plot(*locus[[0, -1]].T, lw=cfg["line"] * .75, color=ink, ls="--")
    ax.set_title(view["label"], fontsize=cfg["font"])
    for wl, dx, dy in [(460, -6, -2), (490, -5, -2), (520, 0, 4),
                       (555, 4, 3), (590, 4, 4), (630, 5, 3)]:
        if cfg["width"] < 110 and wl not in (460, 520, 630):
            continue
        point = locus[wl - 360]
        anchor = ("right" if dx < 0 else "left") if dx else "center"
        ax.annotate(f"{wl} nm" if wl == 520 else str(wl), xy=point, xytext=(dx, dy),
                    textcoords="offset points", ha=anchor, va="top" if dy < 0 else "bottom",
                    color=ink, fontsize=max(6, cfg["font"] * .82))
    handles, labels = [], []
    for i, row in enumerate(rows):
        style = dict(marker=_MARKS[i % len(_MARKS)], ls="none", markersize=5,
                     markerfacecolor=colors(i, cfg), markeredgewidth=.55,
                     markeredgecolor="black" if cfg["mono"] else "#14283f")
        xy = row["x 色品坐标"], row["y 色品坐标"]
        for target in ([ax, detail] if detail is not None else [ax]):
            item, = target.plot(*xy, **style)
        handles.append(item)
        labels.append(wrap(row["样品"], max(7, int(cfg["width"] / 10))))
    if detail is not None:
        coords = np.asarray([[r["x 色品坐标"], r["y 色品坐标"]] for r in rows])
        span = np.ptp(coords, axis=0)
        margin = max(float(span.max()) * .2, 1e-5)
        lower = coords.min(axis=0) - margin
        delta = span + 2 * margin
        ax.add_patch(Rectangle(lower, *delta, fill=False, color=ink, ls=":", lw=.8))
        detail.set(xlim=(lower[0], lower[0] + delta[0]), ylim=(lower[1], lower[1] + delta[1]),
                   xlabel="x", ylabel="y", title="样品区间放大")
        detail.title.set_fontsize(cfg["font"])
        detail.xaxis.set_major_locator(MaxNLocator(3))
        detail.yaxis.set_major_locator(MaxNLocator(3))
        detail.grid(True, linewidth=.4, color="#e0e4ea")
    if cfg["legend"]:
        target = detail if detail is not None else ax
        key = target.legend(handles, labels, loc="upper center",
                            bbox_to_anchor=(.5, -.32 if detail is not None else -.18),
                            ncol=max(1, int(cfg["width"] / 45)), frameon=False,
                            handlelength=.85, columnspacing=1., fontsize=max(6, cfg["font"]*.88))
        for title in key.get_texts():
            title.set_parse_math(False)


def attachments(data):
    view = data["emission_cie"]
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    unit = "相对辐射功率" if view["quantity"] == "relative" else "W/nm"
    names = ["发射谱 · " + row["样品"] + " (" + unit + ")" for row in data["rows"]]
    writer.writerow(["波长 (nm)", "步长权重 (nm)", "x̄·Δλ", "ȳ·Δλ", "z̄·Δλ", *names])
    for nm, width, weights, values in zip(view["grid"], view["weights_nm"], view["xyz_weights"],
                                           zip(*view["spectra"], strict=True), strict=True):
        writer.writerow((nm, width, *weights, *values))
    return {"emission-integration.csv": stream.getvalue().encode("utf-8-sig")}
