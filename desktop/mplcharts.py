# -*- coding: utf-8 -*-
"""科学绘图（matplotlib 后端，v4.1 重构）。

按你的决定改成用成熟引擎：matplotlib 负责排版与字体，
所有函数**仍然返回 SVG 文本**，与原来 charts.py 的调用方完全兼容。

为什么用 SVG 而不是 PNG：论文要矢量图；matplotlib 的 SVG 后端是纯文本，
既能直接给期刊，也能再进 Illustrator 改字。

中文字体：matplotlib 默认字体没有汉字，会画成一排方框。
这里显式注册系统里的雅黑/黑体/宋体，并按平台候选列表回退。
"""

import io
import os
import warnings

import matplotlib

matplotlib.use("Agg")           # 无界面后端，打包后也能用
import matplotlib.pyplot as plt
from matplotlib import font_manager

__all__ = ["available", "setup_fonts", "plot_svg", "scatter_svg", "bar_svg",
           "box_svg", "heatmap_svg", "diffraction_svg", "polar_svg",
           "save_figure"]

_CJK_CANDIDATES = ("Microsoft YaHei", "SimHei", "SimSun", "Noto Sans CJK SC",
                   "Source Han Sans SC", "PingFang SC", "WenQuanYi Zen Hei")
_FONT_READY = False


def available():
    return True


def setup_fonts():
    """注册中文字体并设为默认。返回实际用的字体名（找不到就返回 None）。"""
    global _FONT_READY
    if _FONT_READY:
        return plt.rcParams.get("font.family")
    try:
        from workbench.sc_fonts import plot_families
        plt.rcParams["font.family"] = plot_families()
        plt.rcParams["axes.unicode_minus"] = True
        _FONT_READY = True
        return plt.rcParams["font.family"]
    except (ImportError, OSError):
        pass
    try:
        for path in ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/msyh.ttf",
                     "C:/Windows/Fonts/simhei.ttf", "C:/Windows/Fonts/simsun.ttc"):
            if os.path.isfile(path):
                font_manager.fontManager.addfont(path)
        names = {f.name for f in font_manager.fontManager.ttflist}
        picked = [n for n in _CJK_CANDIDATES if n in names]
        if picked:
            plt.rcParams["font.family"] = picked[0]
            plt.rcParams["font.sans-serif"] = picked + plt.rcParams.get(
                "font.sans-serif", [])
        plt.rcParams["axes.unicode_minus"] = False     # 负号别画成方块
    except Exception:      # noqa: BLE001
        pass
    _FONT_READY = True
    return plt.rcParams.get("font.family")


def _flush(fig, tight=True):
    """把 figure 变成 SVG 文本并释放资源。"""
    buf = io.StringIO()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")     # 缺字形之类不该打断出图
        fig.savefig(buf, format="svg", bbox_inches="tight" if tight else None)
    plt.close(fig)
    text = buf.getvalue()
    return text


def _fig(width_mm, height_mm, font_size):
    setup_fonts()
    dpi = 200
    return plt.subplots(figsize=(width_mm / 25.4, height_mm / 25.4), dpi=dpi)


def plot_svg(series, title="", xlabel="", ylabel="", width_mm=171.0, height_mm=120.0,
             font_size=9.0, y2_series=None, y2_label="", log_x=False, log_y=False,
             x_range=None, y_range=None, show_legend=True, grid=True):
    fig, ax = _fig(width_mm, height_mm, font_size)
    for item in series:
        label, xs, ys = item[0], item[1], item[2]
        color = item[3] if len(item) > 3 else None
        ax.plot(xs, ys, label=str(label), color=color, linewidth=1.0)
    if log_x:
        ax.set_xscale("log")
    if log_y:
        ax.set_yscale("log")
    if x_range:
        ax.set_xlim(*x_range)
    if y_range:
        ax.set_ylim(*y_range)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    if title:
        ax.set_title(title)
    ax.grid(grid, linestyle=":", linewidth=0.5, alpha=0.6)
    if show_legend and len(series) > 1:
        ax.legend(frameon=False, fontsize=font_size * 0.9)
    return _flush(fig)


def scatter_svg(points, title="", xlabel="", ylabel="", width_mm=100.0,
                height_mm=80.0, font_size=8.0, xerr=None, yerr=None,
                fit=True, color=None, label=""):
    fig, ax = _fig(width_mm, height_mm, font_size)
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    ax.errorbar(xs, ys, yerr=yerr, xerr=xerr, fmt="o", markersize=4,
                color=color or "#0072B2", ecolor="#0072B2", elinewidth=0.8,
                capsize=2, label=label or None)
    if fit and len(points) >= 2:
        import charts
        f = charts.linear_fit(xs, ys)
        x0, x1 = min(xs), max(xs)
        ax.plot([x0, x1], [f["slope"] * x0 + f["intercept"],
                           f["slope"] * x1 + f["intercept"]],
                "--", color="#D55E00", linewidth=1.0,
                label="y = %.4g x %+.4g  R² = %.4f" % (f["slope"], f["intercept"], f["r2"]))
        ax.legend(frameon=False, fontsize=font_size * 0.85, loc="best")
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    if title:
        ax.set_title(title)
    ax.grid(True, linestyle=":", linewidth=0.5, alpha=0.6)
    return _flush(fig)


def bar_svg(series, categories, title="", xlabel="", ylabel="", stacked=False,
            width_mm=110.0, height_mm=80.0, font_size=8.0, errors=None):
    """柱状图。errors 与 series 同形：[[每类的误差], ...] 或单个列表（单系列）。"""
    fig, ax = _fig(width_mm, height_mm, font_size)
    n = len(categories)
    width = 0.8 / max(1, len(series))
    xs = list(range(n))
    bottom = [0.0] * n
    if errors is not None and series and not isinstance(errors[0], (list, tuple)):
        errors = [list(errors)]
    for k, (name, vals) in enumerate(series):
        pos = xs if stacked else [x + width * (k - len(series) / 2.0 + 0.5) for x in xs]
        if stacked:
            ax.bar(pos, vals, width, bottom=bottom, label=str(name))
            bottom = [bottom[i] + vals[i] for i in range(n)]
        else:
            ax.bar(pos, vals, width, label=str(name))
        if errors and k < len(errors) and errors[k]:
            err = list(errors[k])
            if len(err) == n:
                ax.errorbar(pos, vals, yerr=err, fmt="none", ecolor="#333333",
                            elinewidth=0.8, capsize=2.0, capthick=0.8)
    ax.set_xticks(xs)
    ax.set_xticklabels([str(c) for c in categories])
    ax.set_ylabel(ylabel)
    if xlabel:
        ax.set_xlabel(xlabel)
    if title:
        ax.set_title(title)
    ax.legend(frameon=False, fontsize=font_size * 0.9)
    ax.grid(True, axis="y", linestyle=":", linewidth=0.5, alpha=0.6)
    return _flush(fig)


def box_svg(groups, labels=None, title="", ylabel="", width_mm=110.0,
            height_mm=80.0, font_size=8.0, show_outliers=True, show_violin=False):
    fig, ax = _fig(width_mm, height_mm, font_size)
    if show_violin and groups:
        # 先铺一层半透明核密度轮廓，箱体画在上面
        try:
            parts = ax.violinplot(groups, positions=range(1, len(groups) + 1),
                                  showextrema=False, widths=0.85)
            for body in parts.get("bodies", []):
                body.set_facecolor("#7f8c99")
                body.set_edgecolor("none")
                body.set_alpha(0.30)
        except Exception:      # noqa: BLE001  数据太少时退回纯箱线
            pass
    # matplotlib 3.9+ 把 labels 改名为 tick_labels，这里两者都兼容
    box_w = 0.18 if show_violin else 0.55
    kw = {"showfliers": show_outliers, "widths": box_w,
          "medianprops": dict(linewidth=1.6)}
    if labels:
        try:
            ax.boxplot(groups, tick_labels=labels, **kw,
                       positions=range(1, len(groups) + 1))
        except TypeError:
            ax.boxplot(groups, labels=labels, **kw,
                       positions=range(1, len(groups) + 1))
    else:
        ax.boxplot(groups, positions=range(1, len(groups) + 1), **kw)
    ax.set_ylabel(ylabel)
    if title:
        ax.set_title(title)
    ax.grid(True, axis="y", linestyle=":", linewidth=0.5, alpha=0.6)
    return _flush(fig)


def heatmap_svg(matrix, x_range=None, y_range=None, title="", xlabel="",
                ylabel="", width_mm=110.0, height_mm=92.0, font_size=8.0,
                colorbar=True):
    fig, ax = _fig(width_mm, height_mm, font_size)
    data = [list(map(float, row)) for row in matrix]
    im = ax.imshow(data, aspect="auto", origin="lower", cmap="viridis",
                   extent=(x_range[0], x_range[1], y_range[0], y_range[1])
                   if x_range and y_range else None)
    if colorbar:
        cb = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.03)
        cb.ax.tick_params(labelsize=font_size * 0.9)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    if title:
        ax.set_title(title)
    return _flush(fig)


def diffraction_svg(observed, calculated=None, difference=None,
                    bragg_positions=None, title="", xlabel="2θ (°)",
                    ylabel="Intensity", width_mm=150.0, height_mm=110.0,
                    font_size=8.0, show_rwp=None):
    """衍射四联图（观测/计算/差值/Bragg 刻线），Profex 版式。"""
    fig, axes = plt.subplots(2, 1, figsize=(width_mm / 25.4, height_mm / 25.4),
                             dpi=200, sharex=True,
                             gridspec_kw={"height_ratios": [3, 1], "hspace": 0.06})
    ax0, ax1 = axes
    xs = [p[0] for p in observed]
    ys = [p[1] for p in observed]
    ax0.plot(xs, ys, ".", markersize=1.6, color="#0072B2", label="观测")
    if calculated:
        ax0.plot([p[0] for p in calculated], [p[1] for p in calculated],
                 "-", linewidth=1.0, color="#D55E00", label="计算")
    if bragg_positions:
        ymin = min(ys) - 0.08 * (max(ys) - min(ys) + 1e-9)
        for pos in bragg_positions:
            ax0.axvline(float(pos), ymin=0.0, ymax=0.06, color="#333", linewidth=0.9)
    if show_rwp is not None:
        ax0.text(0.99, 0.94, "Rwp = %.2f%%" % float(show_rwp),
                 transform=ax0.transAxes, ha="right", fontsize=font_size * 0.95)
    ax0.set_ylabel(ylabel)
    if title:
        ax0.set_title(title)
    if difference:
        ax1.plot([p[0] for p in difference], [p[1] for p in difference],
                 "-", linewidth=0.7, color="#009E73")
        ax1.axhline(0, color="#c9d3e0", linewidth=0.6)
        ax1.set_ylabel("Δ")
    ax1.set_xlabel(xlabel)
    for ax in axes:
        ax.grid(True, linestyle=":", linewidth=0.5, alpha=0.5)
    return _flush(fig)


def polar_svg(angles_deg, radii, title="", width_mm=100.0, height_mm=100.0,
              font_size=8.0, mode="bar", color=None):
    import math
    fig = plt.figure(figsize=(width_mm / 25.4, height_mm / 25.4), dpi=200)
    ax = fig.add_subplot(111, projection="polar")
    setup_fonts()
    theta = [math.radians(float(a)) for a in angles_deg]
    if mode == "line":
        ax.plot(theta, radii, "-o", markersize=3, linewidth=1.0,
                color=color or "#0072B2")
    else:
        width = (2 * math.pi / max(1, len(theta))) * 0.8
        ax.bar(theta, radii, width=width, color=color or "#0072B2", alpha=0.75)
    if title:
        ax.set_title(title)
    return _flush(fig)


def save_figure(svg_text, path):
    """把 SVG 文本落盘（统一换行）。"""
    with open(path, "w", encoding="utf-8", newline=chr(10)) as fh:
        fh.write(svg_text)
    return path
