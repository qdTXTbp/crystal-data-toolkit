"""Orthographic ADP drawing with a common depth buffer for all primitives."""
from __future__ import annotations

from itertools import product
import math

import numpy as np
from PIL import Image

import structurelib as sl
from . import poly_raster
from .crystal_adp import FACTORS


_COLORS = {
    "Mg": (28, 147, 120), "Si": (38, 101, 190), "Hf": (27, 148, 76),
    "Na": (242, 191, 45), "O": (205, 54, 56), "C": (71, 85, 104),
}
_AXES = ((200, 42, 67), (4, 124, 95), (25, 83, 185))


def _color(element, mono):
    rgb = _COLORS.get(element) or sl.element_color(element)
    if mono:
        level = int(.28*rgb[0] + .59*rgb[1] + .13*rgb[2])
        return (level,) * 3
    return rgb


class _Ellipsoid:
    """A ray through each pixel intersects x' inv(C) x = 1 in screen coordinates.

    Use the Schur complement rather than a projected circle or sorting objects
    by their centers. This remains valid when the long axis tilts toward us.
    """
    def __init__(self, screen_axes, radii, pen):
        matrix = screen_axes * radii
        c = matrix @ matrix.T
        self.precision = np.linalg.inv(c)
        self.footprint = np.linalg.inv(c[:2, :2])
        self.slope = c[2, :2] @ self.footprint
        self.zradius = 1. / math.sqrt(self.precision[2, 2])
        self.pen = pen
        # Axes inside a repeated-eigenvalue eigenspace are not determined
        # physically. Do not draw arbitrary dividing bands in those planes.
        self.guides = [axis for i, axis in enumerate(screen_axes.T)
                       if min(radii) > 4 * pen and
                       all(abs(r - radii[i]) > 1e-6 * max(radii)
                           for j, r in enumerate(radii) if i != j)]

    def paint(self, xx, yy, depth, rgb, pos, color):
        x, y, z = pos
        u, v = xx - x, yy - y
        m = self.footprint
        margin = 1 - (m[0, 0]*u*u + 2*m[0, 1]*u*v + m[1, 1]*v*v)
        dz = (self.slope[0]*u + self.slope[1]*v +
              self.zradius * np.sqrt(np.maximum(margin, 0)))
        surface = z + dz
        hit = (margin >= 0) & (surface > depth)
        if not np.any(hit):
            return
        depth[hit] = surface[hit]
        iy, ix = hit.nonzero()
        offsets = np.stack((u[0, ix], v[iy, 0], dz[hit]))
        normal = self.precision @ offsets
        normal /= np.linalg.norm(normal, axis=0)
        nx, ny, nz = normal
        diffuse = np.clip(-.43*nx - .54*ny + .72*nz, 0, 1)
        gloss = np.clip(-.24*nx - .29*ny + .926*nz, 0, 1) ** 32
        brightness = (.42 + .62 * diffuse) * (.78 + .22*nz)
        shaded = color * (brightness * (1 - .46*gloss))[:, None] + 150*gloss[:, None]
        if self.guides:
            ratio = np.maximum(nz, .12)
            for axis in self.guides:
                # Constant apparent thickness after projection.
                grad = np.hypot(axis[0] - nx*axis[2]/ratio, axis[1] - ny*axis[2]/ratio)
                distance = np.abs(axis @ offsets) / np.maximum(grad, 1e-7)
                coverage = np.clip(self.pen + .5 - distance, 0, 1)
                shaded *= (1. - .52*coverage)[:, None]
        rgb[hit] = np.clip(shaded, 0, 255)


def _frame(view, size):
    """One metric transform for centers, cell, hull, ellipsoids and the inset."""
    atoms = view["atoms"]
    if not 1 <= len(atoms) <= 1500:
        raise ValueError("位移场景中的位置数无效，请重新生成图件。")
    rotation = np.asarray(view["rotation"], dtype=float)
    if rotation.shape != (3, 3) or not np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-7):
        raise ValueError("位移场景的视角记录无效。")
    screen = np.diag([1., -1., 1.]) @ rotation
    basis = np.asarray(view["basis"], dtype=float) @ screen.T
    corners = np.asarray(list(product((0, 1), repeat=3))) @ basis
    points = np.asarray([o["position"] for o in atoms], dtype=float) @ screen.T
    # Frame the 99% profile at both probabilities so toggling probability
    # changes the actual size of the ellipsoids, not the image scale.
    radii = np.array([max(o["radii"]) if o["radii"] else 0. for o in atoms])
    margin = radii[:, None] * FACTORS[99] / view["factor"]
    frame = np.concatenate((points - margin, points + margin))
    if view["scope"] == "cell":
        frame = np.concatenate((frame, corners))
    if not np.isfinite(frame).all() or not np.isfinite(basis).all():
        raise ValueError("位移几何数据异常，请重新读取原件。")
    lo, hi = frame.min(axis=0), frame.max(axis=0)
    width, height = size
    zoom = float(view["zoom"])
    if not .1 <= zoom <= 4:
        raise ValueError("请将视图缩放设为 0.1–4 倍。")
    scale = .90 * zoom * min(width / max(1e-9, hi[0]-lo[0]), height / max(1e-9, hi[1]-lo[1]))
    offset = np.array([width*.5, height*.5, 0.]) - .5 * scale * (lo + hi)
    return points * scale + offset, corners * scale + offset, screen, basis, scale


def raster(view, size, dpi, mono=False, transparent=False, *, viewport=None):
    """Return RGB body plus lightweight projected positions for vector labels."""
    width, height = size
    if not (1 <= width <= 6500 and 1 <= height <= 6500 and width*height <= 32_000_000):
        raise ValueError("概率椭球图尺寸超出范围，请减小版宽或分辨率。")
    image = Image.new("RGBA", size, (0, 0, 0, 0)) if transparent else Image.new("RGB", size, "white")
    points, corners, screen, basis, scale = _frame(view, viewport or size)
    solid, faces, lines = [], [], []
    thin = max(.75, dpi / 220.)
    atoms = view["atoms"]
    if view["scope"] == "cell":
        color = (107,)*3 if mono else (84, 104, 134)
        for index, pos in enumerate(corners):
            for diff in (1, 2, 4):
                if not index & diff:
                    lines.append(((pos, corners[index | diff]), color, 190, thin))
    for a, b in view["bonds"]:
        rgb = (72,)*3 if mono else (57, 68, 86)
        lines.append(((points[a], points[b]), rgb, 210, thin*1.6))
    edges = set()
    for poly in view["polyhedra"]:
        color = _color(atoms[poly["center"]]["element"], mono)
        for face in poly["faces"]:
            for a, b in zip(face, face[1:] + face[:1]):
                edge = (min(a, b), max(a, b))
                if edge not in edges:
                    lines.append(((points[a], points[b]), tuple(int(.57*x) for x in color), 235, thin))
                    edges.add(edge)
            for a, b in zip(face[1:], face[2:]):
                faces.append(((points[face[0]], points[a], points[b]), color, 68))
    bounds = []
    for atom, center in zip(atoms, points):
        color = _color(atom["element"], mono)
        if atom["kind"] == "position":
            # Explicit missing-data glyph. Its fixed print size has no
            # physical radius and never contributes to the atom surface.
            r = 1.15 * dpi/72
            for sign in (-1, 1):
                d = np.array((r, sign*r, 0.))
                lines.append(((center-d, center+d), color, 255, thin*1.6))
            bounds.append(r)
            continue
        radii = np.asarray(atom["radii"], dtype=float)*scale
        axes = screen @ np.asarray(atom["axes"], dtype=float)
        if (radii.shape != (3,) or not np.isfinite(radii).all() or min(radii) <= 0
                or not np.allclose(axes.T @ axes, np.eye(3), atol=1e-7)):
            raise ValueError("椭球半轴或方向无效，请重新生成位移图。")
        r = float(max(radii))
        shape = _Ellipsoid(axes, radii, max(.32, dpi / 530.))
        solid.append((center, r, color, shape))
        bounds.append(r)
    poly_raster.render(image, (), faces, lines, ellipsoids=solid)
    return image, points, bounds, basis, scale


def _draw_axes(ax, basis, x, y, radius, mono, font):
    """Do not hide a projected end-on axis or place its label on another."""
    directions = basis / np.linalg.norm(basis, axis=1)[:, None]
    used = []
    for n, (dx, dy, dz) in enumerate(directions):
        color = ".22" if mono else np.array(_AXES[n])/255.
        norm = math.hypot(dx, dy)
        if norm < .12:
            ax.plot(x, y, marker="o", markersize=font*.58, mec=color, mfc="white",
                    mew=.7, zorder=4)
            ax.plot(x, y, marker="." if dz > 0 else "x", color=color, markersize=font*.4,
                    mew=.6, zorder=5)
            angle = 3*math.pi/4
        else:
            angle = math.atan2(dy, dx)
            ax.annotate("", xy=(x+radius*dx, y+radius*dy), xytext=(x, y),
                        arrowprops=dict(arrowstyle="-|>", color=color, linewidth=.85,
                                        shrinkA=0, shrinkB=0, mutation_scale=font*.78))
        for step in (0, 1, -1, 2, -2, 3, -3, 4, -4):
            t = angle + step*math.pi/4
            if all(math.cos(t-prev) < .68 for prev in used):
                used.append(t)
                break
        if abs(t - angle) > .1 and norm >= .12:
            ax.plot([x+radius*dx, x+1.12*radius*math.cos(t)],
                    [y+radius*dy, y+1.12*radius*math.sin(t)], color=color, lw=.42, ls=":")
        ax.text(x + 1.42*radius*math.cos(t), y + 1.42*radius*math.sin(t), "abc"[n],
                color=color, ha="center", va="center", fontsize=font, fontstyle="italic")


def _site_labels(ax, view, points, bounds, width, height, font, dpi):
    """Small local shells only. Decline a label rather than overwrite data."""
    from matplotlib import patheffects
    from matplotlib.backends.backend_agg import RendererAgg
    from matplotlib.font_manager import FontProperties
    from matplotlib.path import Path
    from matplotlib.transforms import Bbox
    if view["scope"] != "local" or len(points) > 18:
        return
    used = []
    letters = font * dpi / 72.
    # Measure the selected publication font, including the white halo.
    # A fixed character count is inaccurate for e.g. Mg1 versus I1.
    renderer = RendererAgg(1, 1, 288)
    prop = FontProperties(size=font)
    padding = 1.1*dpi/72
    # Prefer gaps between bonds and polyhedron edges, then minimise the
    # number of crossings. The outline keeps labels clear in a dense shell.
    segments = {tuple(sorted(bond)) for bond in view["bonds"]}
    for poly in view["polyhedra"]:
        for face in poly["faces"]:
            segments.update(tuple(sorted(e)) for e in zip(face, face[1:]+face[:1]))
    edges = [Path(points[[a,b], :2]) for a,b in segments]
    turns = (0, 4, -4, 8, -8, 12, -12, 16,
             *(k for n in range(1, 16) if n % 4 for k in (n, -n)))
    order = sorted(range(len(points)), key=lambda j: (j not in view["centers"], -points[j, 2]))
    for i in order:
        label = view["atoms"][i]["label"]
        if len(label) > 12 or not label.isascii():
            continue
        x, y = points[i, :2]
        if not (0 < x < width and 0 < y < height):
            continue
        if any(j != i and p[2] > points[i, 2] and math.hypot(p[0]-x, p[1]-y) < bounds[j]
               for j, p in enumerate(points)):
            continue
        advance = renderer.get_text_width_height_descent(label, prop, False)[0]
        w, h = .5*advance*dpi/288 + padding, .75*letters + padding
        start = math.atan2(y-height/2, x-width/2)
        best = None
        for turn in turns:
            angle = start + turn*math.pi/16
            cs, sn = math.cos(angle), math.sin(angle)
            reach = bounds[i] + abs(cs)*w + abs(sn)*h + .15*padding
            tx, ty = x + cs*reach, y + sn*reach
            if tx - w < 0 or tx + w >= width or ty - h < 0 or ty + h >= height:
                continue
            if any(abs(tx-u) < w+a and abs(ty-v) < h+b for u,v,a,b in used):
                continue
            if any(math.hypot(max(0., abs(tx-p[0])-w), max(0., abs(ty-p[1])-h)) < r
                   for p, r in zip(points, bounds)):
                continue
            box = Bbox.from_extents(tx-w, ty-h, tx+w, ty+h)
            crossings = sum(edge.intersects_bbox(box, filled=False) for edge in edges)
            if best is None or crossings < best[0]:
                best = (crossings, tx, ty)
            if not crossings:
                break
        if best is not None:
            _, tx, ty = best
            ax.text(tx, ty, label, fontsize=font, ha="center", va="center",
                    color=".16", parse_math=False,
                    path_effects=[patheffects.withStroke(linewidth=1.5, foreground="white")])
            used.append((tx, ty, w, h))


def draw(ax, view, *, dpi, monochrome, transparent=False):
    """Vector labels and a single depth-sorted image, for all publication formats."""
    from matplotlib import rcParams
    if type(dpi) not in (int, float) or not 60 <= dpi <= 1200:
        raise ValueError("请检查椭球图输出分辨率。")
    bb = ax.get_position()
    fig_width, fig_height = ax.figure.get_size_inches()
    # Round only the raster allocation. The same physical viewport must
    # choose the same scale-bar interval and label sizes at 150/300/600 dpi.
    width = fig_width * bb.width * dpi
    full_height = fig_height * bb.height * dpi
    # Preserve readable print sizes at 70 mm. Secondary labels, including
    # mixed Uiso / missing-data counts, have the same 6 pt safety floor.
    font = max(6., min(8., rcParams["font.size"], .044*width*72/dpi,
                       .055*full_height*72/dpi))
    unit = font*dpi/72
    footer = max(.16*full_height, 5*unit)
    header = max(.077*full_height, 1.8*unit)
    height = full_height - footer - header
    if width < 12*unit or height < 6*unit:
        raise ValueError("当前版面太小，请放大图框。")
    size = (math.ceil(width), math.ceil(height))
    image, points, bounds, basis, scale = raster(view, size, dpi, monochrome, transparent,
                                                viewport=(width, height))
    ax.imshow(image, extent=(0, image.width, image.height, 0), origin="upper", interpolation="lanczos")
    ax.set(xlim=(0, width), ylim=(height+footer, -header), aspect="equal")
    ax.set_axis_off()
    _site_labels(ax, view, points, bounds, width, height, max(6., font*.93), dpi)
    center_y = height + .5*footer
    _draw_axes(ax, basis, .52*footer, center_y, .25*footer, monochrome, font)
    # Physical scale is measured along the screen plane in Cartesian Å.
    ideal = .15 * width / scale
    tick = max(k*10**math.floor(math.log10(ideal)) for k in (1, 2, 5)
               if k*10**math.floor(math.log10(ideal)) <= ideal)
    right = width - 1.1*unit
    left = right - tick * scale
    ax.plot([left, right], [center_y]*2, color=".16", lw=1.1)
    ax.text((left+right)/2, center_y-unit, f"{tick:g} Å", ha="center", va="center", fontsize=font)
    ax.text(unit, -header*.48, f"{view['probability']}%", ha="left", va="center", fontsize=font)
    names = list(dict.fromkeys(o["element"] for o in view["atoms"]))
    # Keep the legend in a reserved strip, outside all atom labels.
    if len(names) <= int((width-5*unit)/(3.4*unit)):
        for i, name in enumerate(names[::-1]):
            x = width - (1.65+3.4*i)*unit
            color = np.asarray(_color(name, monochrome))/255.
            ax.plot(x-.94*unit, -header*.48, marker="o", color=color, mec=".2", mew=.3,
                    markersize=font*.73)
            ax.text(x-.25*unit, -header*.48, name, fontsize=font, ha="left", va="center")
    notes = []
    if view["counts"]["position"]:
        notes.append("× " + str(view["counts"]["position"]))
    if view["counts"]["isotropic"]:
        notes.append("Uiso " + str(view["counts"]["isotropic"]))
    if notes:
        ax.text(.45*width, center_y, "  /  ".join(notes), fontsize=max(6., font*.85),
                ha="center", va="center")
