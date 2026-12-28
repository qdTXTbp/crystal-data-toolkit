"""Depth-correct projections, orthogonal sections and interactively indexed previews."""
from __future__ import annotations

import math
import numpy as np

from . import volume_analysis as methods
from . import volume_rays as rays
from . import volume_surface as surface
from .volume_grid import check_cancel, edges


def height(data, width):
    rows = 2 if width >= 138 else 3
    return rows*max(56., width/(6//rows)+9.)+(10. if "scattering" in data else 0.)


def _axes(fig, cfg):
    if cfg["width"] >= 138:
        grid = fig.add_gridspec(2, 3)
        return ([fig.add_subplot(grid[0, i]) for i in range(3)],
                [fig.add_subplot(grid[1, i]) for i in range(3)])
    grid = fig.add_gridspec(3, 2)
    return ([fig.add_subplot(grid[i, 0]) for i in range(3)],
            [fig.add_subplot(grid[i, 1]) for i in range(3)])


def _camera_icon(ax, camera, names, mono, font):
    # The arrow triad and the image use the same right and up vectors.
    center = np.array([.13, .135])
    used = []
    for i, name in enumerate(names):
        vector = camera[:2, i]
        if np.linalg.norm(vector) < .12:
            continue
        color = "#272727" if mono else ("#ad173f", "#04664b", "#164cb7")[i]
        delta = .096*vector
        pos = center + .118*vector
        if any(np.linalg.norm(pos-x) < .065 for x in used):
            pos += .06*np.array([-vector[1], vector[0]])
        used.append(pos)
        ax.annotate("", xy=center+delta, xytext=center, xycoords="axes fraction",
                    arrowprops=dict(arrowstyle="-|>", mutation_scale=5., shrinkA=0, shrinkB=0,
                                    lw=.67, color=color))
        ax.text(*pos, name, color=color, transform=ax.transAxes, fontsize=max(6., font*.77),
                ha="center", va="center", bbox=dict(facecolor="white", edgecolor="none", pad=.1))


def _capture(fig, data, axes, planes):
    if not data.get("_interactive_preview"):
        return
    view = data["volume"]
    current = methods.coordinates(axes, view["pick"])

    def annotate(event):
        width, height = event.canvas.get_width_height()
        panels = []
        for ax, (a, b, c) in zip(planes, methods.PLANES, strict=True):
            box = ax.get_window_extent(event.renderer)
            bounds = [box.x0/width, 1.-box.y1/height, box.x1/width, 1.-box.y0/height]
            panels.append(dict(bounds=list(map(float, bounds)), horizontal="xyz"[a], vertical="xyz"[b],
                               fixed="xyz"[c], xValues=axes[a].tolist(), yValues=axes[b].tolist(),
                               xLimits=list(map(float, ax.get_xlim())), yLimits=list(map(float, ax.get_ylim()))))
        data["interaction"] = dict(kind="voxel", current=dict(zip("xyz", current, strict=True)),
                                   labels=dict(zip("xyz", view["axis_names"], strict=True)),
                                   unit=view["position_unit"], panels=panels)

    fig.canvas.mpl_connect("draw_event", annotate)


def _section(ax, axes, dims, values, view, spectral, cfg, font, label):
    from matplotlib.ticker import FixedLocator, FormatStrFormatter, MaxNLocator
    check_cancel()
    a, b, c = dims
    labels = view["axis_names"].replace("l", "ℓ")
    pos = methods.coordinates(axes, view["pick"])
    field = np.take(np.ma.getdata(values), view["pick"][c], axis=c).swapaxes(0, 1)
    scale = {} if spectral else dict(vmin=float(values.min()), vmax=float(values.max()),
                                     cmap="Greys" if cfg["mono"] else "viridis")
    if spectral and cfg["mono"]:
        field = field @ [.2126, .7152, .0722]
        scale = dict(cmap="Greys", vmin=0., vmax=1.)
    if np.ma.isMaskedArray(values):
        masked = values.mask[..., 0] if spectral else values.mask
        holes = np.take(masked, view["pick"][c], axis=c).T
        if field.ndim == 3:
            field[holes] = .84
        else:
            from matplotlib import colormaps
            scale["cmap"] = colormaps[scale["cmap"]].with_extremes(bad="#d6d6d6")
            field = np.ma.array(field, mask=holes)
    x, y = edges(axes[a]), edges(axes[b])
    heat = ax.pcolormesh(x, y, field, shading="flat", rasterized=True, **scale)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlim(x[0], x[-1])
    ax.set_ylim(y[0], y[-1])
    for color, lw in (("#171717", 1.9), ("white", .95)):
        ax.plot(pos[a], pos[b], marker="+", markersize=font+1., markeredgewidth=lw, color=color)
    title = f"({label})  {labels[c]} = {pos[c]:.6g}"
    dx, dy = x[-1]-x[0], y[-1]-y[0]
    short = a if 4*dx < dy else b if 4*dy < dx else None
    if short is not None:
        # A true-to-scale strip can be thinner than a single tick label.
        # Retain its selected coordinate and show the measured range separately.
        lo, hi = axes[short][[0, -1]]
        low, high = f"{lo:.4g}", f"{hi:.4g}"
        interval = f"[{low}, {high}]"
        if low == high or len(interval) > 18:
            interval = f"Δ = {hi-lo:.4g}"
        title += f"\n{labels[short]} {interval}"
    ax.set_title(title, fontsize=font, pad=4)
    ax.set_xlabel(f"{labels[a]} ({view['position_unit']})", fontsize=font, labelpad=1.)
    ax.set_ylabel(f"{labels[b]} ({view['position_unit']})", fontsize=font, labelpad=1.)
    ax.tick_params(labelsize=max(6., font-.6), pad=1.5)
    for axis, index in ((ax.xaxis, a), (ax.yaxis, b)):
        if index == short:
            axis.set_major_locator(FixedLocator([pos[index]]))
            axis.set_major_formatter(FormatStrFormatter("%.5g"))
        else:
            axis.set_major_locator(MaxNLocator(3, min_n_ticks=2))
        axis.get_offset_text().set_fontsize(max(6., font-.6))
    return heat


def _scattering(fig, panels, sections, data, cfg, font, pixels):
    from matplotlib.ticker import MaxNLocator
    axes, values = methods.arrays(data)
    desc, view = data["scattering"], data["volume"]
    if cfg["legend"]:
        fig.suptitle(f"{desc['label']}   I = {desc['level']:.6g} {view['signal_unit']}", fontsize=font)
    vertices, faces = surface.mesh(axes, values, desc["level"])
    origin = np.asarray(desc["reference"])
    lower, upper = np.minimum(vertices.min(axis=0), origin), np.maximum(vertices.max(axis=0), origin)
    center = (lower+upper)*.5
    radius = .53*np.linalg.norm(upper-lower)
    if radius <= 0.:
        raise ValueError("等值面尺寸无效。")
    for label, ax, angles in zip("abc", panels, desc["angles"], strict=True):
        camera = rays.basis(*angles)
        modes = {}
        image = surface.surface_image(vertices, faces, center, radius, camera, pixels, cfg["mono"], modes=modes)
        ax.imshow(image, extent=(0., 1., 0., 1.), origin="lower", interpolation="antialiased")
        x, y = .5 + (camera[:2] @ (origin-center))/(2.*radius)
        for ink, lw in (("white", 2.3), ("#222222", 1.1)):
            ax.plot(x, y, "+", color=ink, ms=font+1., mew=lw)
        ax.set_axis_off()
        if label == "a":
            title = f"{angles[0]:.3g}° / {angles[1]:.3g}°"
        else:
            axis = np.argmax(abs(camera[2]))
            title = "沿 " + ("−" if camera[2, axis] < 0. else "") + "hkℓ"[axis] + " 轴"
        if modes.get("edges"):
            title += " · 边线"
        ax.set_title(f"({label})  {title}", fontsize=font, pad=3.)
        _camera_icon(ax, camera, "hkℓ", cfg["mono"], font)
    for label, ax, dims in zip("def", sections, methods.PLANES, strict=True):
        heat = _section(ax, axes, dims, values, view, False, cfg, font, label)
    colorbar = fig.colorbar(heat, ax=sections, orientation="horizontal", fraction=.069, pad=.09,
                            shrink=.92, aspect=30, ticks=MaxNLocator(3))
    colorbar.set_label(f"I ({view['signal_unit']})", fontsize=font, labelpad=1.)
    colorbar.ax.tick_params(labelsize=font-.6, pad=1.)
    _capture(fig, data, axes, sections)


def _spectrum(ax, data, cfg, font):
    from matplotlib.ticker import MaxNLocator
    info = data["pl_volume"]
    x = info["wavelengths"]
    ax.plot(x, info["raw"], color="black" if cfg["mono"] else "#21366d", lw=cfg["line"], label="实测")
    if info["mode"] == "reference":
        ax.plot(x, info["fit"], "--", lw=cfg["line"], color=".45" if cfg["mono"] else "#c24821", label="拟合")
        if cfg["legend"]:
            ax.legend(frameon=False, fontsize=max(6., font-.7), handlelength=1.1)
    else:
        colors = (".22", ".54", ".78") if cfg["mono"] else ("#df2222", "#18a938", "#0e64de")
        for color, (lo, hi) in zip(colors, info["bands"], strict=True):
            ax.axvspan(lo, hi, color=color, lw=0., alpha=.22)
    ax.set_title("(c)  选点原谱", fontsize=font, pad=4.)
    ax.set_xlabel("波长 (nm)", fontsize=font, labelpad=1.)
    ax.set_ylabel(data["volume"]["signal_unit"], fontsize=font, labelpad=1.)
    ax.set_xlim(x[0], x[-1])
    ax.tick_params(labelsize=font-.6, pad=1.)
    ax.xaxis.set_major_locator(MaxNLocator(3))
    ax.yaxis.set_major_locator(MaxNLocator(4))


def _spectral(fig, panels, sections, data, cfg, font, pixels):
    axes, channels = methods.arrays(data)
    info, view = data["pl_volume"], data["volume"]
    if cfg["legend"]:
        if info["mode"] == "bands":
            title = "   ".join(f"{k} {lo:g}–{hi:g}" for k, (lo, hi) in zip("RGB", info["bands"])) + " nm"
        else:
            title = f"R / G / B 参考谱分解 · RMSE {info['selected_rmse']:.4g}"
        fig.suptitle(title, fontsize=font)
    colors = np.clip(channels / info["scale"], 0., 1.)
    point = methods.coordinates(axes, view["pick"])
    camera = rays.basis(*view["view"])
    # Bound screen sampling only. Every ray traverses all intersected voxels.
    pixels = min(pixels, max(120, int(math.sqrt(36_000_000/sum(channels.shape[:3])))), 720)
    images = rays.volume_images(axes, np.ma.filled(colors, 0.), camera, info["density"], np.array(point),
                                np.asarray(info["cut_normal"]), pixels)
    for title, ax, image in zip(("(a)  全体积", "(b)  斜剖面"), panels[:2], images, strict=True):
        peak = (image @ [.2126, .7152, .0722]).max() if cfg["mono"] else image.max()
        if peak <= 2./255:
            title += " · 低对比度"
        if cfg["mono"]:
            grey = 1. - image @ [.2126, .7152, .0722]
            image = np.repeat(grey[:, :, None], 3, axis=-1)
        ax.imshow(image, origin="lower", interpolation="antialiased")
        ax.set_axis_off()
        ax.set_title(title, fontsize=font, pad=4.)
        _camera_icon(ax, camera, "XYZ", cfg["mono"], font)
    _spectrum(panels[2], data, cfg, font)
    for label, ax, dims in zip("def", sections, methods.PLANES, strict=True):
        _section(ax, axes, dims, colors, view, True, cfg, font, label)
    _capture(fig, data, axes, sections)


def draw(fig, data, cfg):
    check_cancel()
    panels, sections = _axes(fig, cfg)
    font = min(cfg["font"], 7. if cfg["width"] < 105. else 9.)
    dpi = 150 if data.get("_interactive_preview") else cfg["dpi"]
    columns = 3 if cfg["width"] >= 138 else 2
    pixels = min(1152, max(200, int(.83*cfg["width"]*dpi/(columns*25.4))))
    plot = _scattering if "scattering" in data else _spectral
    plot(fig, panels, sections, data, cfg, font, pixels)
    check_cancel()
