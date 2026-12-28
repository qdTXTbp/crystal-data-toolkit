"""Orthographic, depth-tested projections of selected symmetry components."""
from __future__ import annotations

import math
import numpy as np
from PIL import Image

from .poly_raster import render
from .tilt_symmetry import LABELS


_R = math.sqrt(.5)
# Rows: right, up, towards the viewer, in parent Cartesian axes.
_VIEWS = {
    "diag": ((_R, _R, 0), (0, 0, 1), (_R, -_R, 0)),
    "cross": ((_R, -_R, 0), (0, 0, 1), (-_R, -_R, 0)),
    "axial": ((1, 0, 0), (0, 0, 1), (0, -1, 0)),
    "top": ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
}
_DIRECTIONS = {"diag": "[1 −1 0]", "cross": "[−1 −1 0]", "axial": "[0 −1 0]"}


def _tall(n, width):
    return n > 1 and width >= 110


def height(data, width):
    n = len(data["panels"])
    if _tall(n, width):
        return 1.93*width/n + 20
    return max(52, .57*width+12)*n


def _paint(ax, data, panel, scene, size, cfg):
    frame = np.array(_VIEWS[scene["axis"]])
    shells = {o["i"]: o for o in data["octahedra"]}
    arrows = panel["key"] == "m1p"
    vectors = (np.array(data["modes"]["x2p"]["vectors"]) if arrows else
               np.array(data["modes"][panel["key"]]["vectors"]) * panel["multiplier"])
    # Use one physical scale per view type so all simulated amplitudes
    # within a row can be compared directly.
    a, _, c = data["registration"]["parent_cell"][:3]
    w = 3.52*a if scene["axis"] != "diag" and scene["axis"] != "cross" else 2.8*a
    h = 3.52*a if scene["axis"] == "top" else .427*c
    span = np.array([w, h])
    # Extremely elongated but still valid cells must not be cropped.
    center_xyz = []
    projected = []
    for site in scene["points"]:
        i = site["center"]
        o = shells[i]
        loc = np.array(site["position"])
        points = (loc + o["vertices"] + vectors[o["indices"]]) @ frame.T
        center = (loc + vectors[i]) @ frame.T
        projected.extend(points)
        center_xyz.append((center, points, o))
    span = np.maximum(span, (np.abs(projected).max(axis=0)[:2]+.24)*2)
    resolution = size*cfg["dpi"]/25.4
    density = resolution / span.max()
    pixels = np.ceil(span*density).astype(int)
    pale = cfg["mono"]
    image = Image.new("RGBA" if cfg.get("transparent") else "RGB", tuple(pixels),
                      (255, 255, 255, 0) if cfg.get("transparent") else (255, 255, 255))
    balls, faces, lines = [], [], []

    def project(v):
        return v * (density, -density, density) + (*(.5*pixels), 0.)
    for center, pts, o in center_xyz:
        central = not o["level"]
        if pale:
            fill = (65,)*3 if central else (164,)*3
            edge, ion, ligand = (25,)*3, (42,)*3, (114,)*3
        else:
            fill = (20, 105, 200) if central else (40, 171, 166)
            edge = (16, 59, 115) if central else (12, 90, 89)
            ion, ligand = (23, 56, 102), (216, 64, 39)
        balls.append((project(center), .215*density, ion))
        balls.extend((project(p), .126*density, ligand) for p in pts)
        pxy = np.asarray([project(p) for p in pts])
        edges = set()
        for face in o["faces"]:
            faces.append((pxy[face], fill, 104))
            for x, y in zip(face, face[1:]+face[:1]):
                edges.add(tuple(sorted((x, y))))
        for x, y in sorted(edges):
            lines.append(((pxy[x], pxy[y]), edge, 202, cfg["line"] * .42 * cfg["dpi"]/72))
    for g in scene["arrows"]:
        normal = frame @ np.array(g["position"])
        balls.append((project(normal), density*.29, (54,)*3 if pale else (202, 137, 30)))
    render(image, balls, faces, lines)
    w, h = .5*pixels/density
    ax.imshow(image, extent=(-w, w, -h, h), origin="upper", interpolation="lanczos")
    for g in scene["arrows"]:
        x, y, _ = frame @ np.array(g["position"])
        u, v, _ = frame @ np.array(g["vector"]) * panel["gain"]
        # A vector glyph is an annotation. Its base is the projected parent
        # site; its tip includes both the stated display gain and mode scale.
        ax.annotate("", (x+u, y+v), (x, y),
                    arrowprops=dict(arrowstyle="-|>", lw=.9*cfg["line"], mutation_scale=min(8., size*.14),
                                    shrinkA=0, shrinkB=0, color="black" if pale else "#912159"))
    ax.set_axis_off()


def draw(fig, data, cfg):
    count = len(data["panels"])
    tall = _tall(count, cfg["width"])
    grid = fig.add_gridspec(2, count, height_ratios=[1.18, 1.]) if tall else fig.add_gridspec(count, 2)
    size = cfg["width"]/(count if tall else 2)
    fs = min(cfg["font"], size*.185)
    for k, panel in enumerate(data["panels"]):
        is_m = panel["key"] == "m1p"
        side, top = (fig.add_subplot(grid[i, k] if tall else grid[k, i]) for i in range(2))
        for ax, view in ((side, "side"), (top, "top")):
            _paint(ax, data, panel, panel[view], size, cfg)
        sig = LABELS[panel["key"]]
        sim = "模拟 " if panel["multiplier"] != 1 else ""
        amp = sim + f"Aₛ = {panel['plotted_As']:.3f} Å"
        block = "0" if panel["side"]["block"] == 0 else "½"
        direction = _DIRECTIONS[panel["side"]["axis"]]
        plane = {"outer":"上外层", "inner":"中层", "triple":"三层"}[panel["top"]["cut"]]
        label = f"({chr(65+k)})  {sig}   {amp}"
        if is_m:
            sense = {"in": "向内", "out": "向外", "mixed": "混合"}[panel["orientation"]]
            subtitle = f"{panel['arrow_element']} {sense} ×{panel['gain']:g}  {direction}"
            plane += "  X₂⁺"
        else:
            subtitle = f"三层  {direction}"
        side.set_title(label+"\n"+subtitle, fontsize=fs, pad=2., parse_math=False)
        top.set_title(f"{plane}  [001]  ·  z₀ = {block}", fontsize=fs, pad=2., parse_math=False)
