"""Frozen studio geometry and camera replay for publication.

Only explicit cell images are included. Coordinates are taken from the
archived, one-based table, never re-expanded from a mutable CIF or re-bonded.
"""
import math

import numpy as np
from PIL import Image, ImageColor

from .crystal_camera import rotation
from .poly_raster import render

_STYLE = {"ballStick": 1., "spaceFill": 1.55, "wireframe": .35, "polyhedra": .55}
_LABEL = {"ballStick": "球棍", "spaceFill": "空间填充", "wireframe": "线框", "polyhedra": "多面体"}
_AXIS = ((205, 39, 68), (0, 128, 98), (29, 91, 207))


def freeze(scene, state, viewport=None):
    """Compact topology: each face references the **same** ordered atoms."""
    if viewport is None:
        viewport = [800., 800.]
    if (not isinstance(viewport, list) or len(viewport) != 2 or
            any(type(v) not in (int, float) or not 1 <= v <= 65536 for v in viewport)):
        raise ValueError("晶体视图尺寸无效，请调整窗口后重新归档。")
    atoms = scene["atoms"]
    style = state["style"]
    bonds, faces = [], []
    if state["bonds"] and style in ("ballStick", "wireframe"):
        bonds = [[b["i"], b["j"]] for b in scene["bonds"]]
    if style == "polyhedra":
        if not scene["polys"]:
            raise ValueError("当前视图没有配位多面体，请改用球棍或线框。")
        for poly in scene["polys"]:
            ids = {tuple(atoms[i][key] for key in "xyz"): i for i in poly["neighbours"]}
            for face, mask in zip(poly["faces"], poly["edge_masks"], strict=True):
                try:
                    faces.append([poly["centre"], *(ids[tuple(v)] for v in face), mask])
                except KeyError:
                    raise ValueError("配位面与当前原子位置不一致，请重新加载结构。") from None
    return dict(revision=1, viewport=viewport, radii=[a["r"] for a in atoms],
                colors={a["element"]: a["color"] for a in atoms}, bonds=bonds, faces=faces)


def frame(data):
    """Return logical-pixel coordinates in Flutter Projection3 convention."""
    section = data["section"]
    studio = section["studio"]
    state, geometry = studio["state"], studio["render"]
    if geometry["revision"] != 1:
        raise ValueError("无法读取此版本的晶体显示参数，请更新后重试。")
    width, height = geometry["viewport"]
    camera = state["camera"]
    planar = state["mode"] == "projection"
    perspective = not planar and camera.get("perspective", False)
    if planar:
        basis = np.asarray(section["axes"], dtype=float)
    else:
        rotate = rotation({k: math.degrees(camera.get(k, 0.)) for k in ("yaw", "pitch", "roll")})
        basis = np.asarray([rotate(v) for v in np.eye(3)]).T
    corners = np.asarray(studio["cell_corners"], dtype=float)
    centre = (corners[0] + corners[-1]) * .5
    xyz = np.asarray([[row[k+" (Å)"] for k in "XYZ"] for row in data["rows"]])
    radii = np.asarray(geometry["radii"])
    if len(xyz) != len(radii) or not len(xyz):
        raise ValueError("晶体坐标表与保存的视图不一致。")
    factor = _STYLE[state["style"]]
    radius = max(1e-9, np.linalg.norm(corners-centre, axis=1).max(),
                 (np.linalg.norm(xyz-centre, axis=1) + radii*max(1., factor)).max())
    rotated = (np.vstack((xyz, corners)) - centre) @ basis.T
    if perspective:
        magnification = 1. / (1. - rotated[:, 2] / (4.*radius))
    else:
        magnification = np.ones(len(rotated))
    base = max(1., min(width, height)-48.) / (2.*radius)
    if perspective:
        base *= math.sqrt(15./16.)

    def project(zoom, pan_x, pan_y):
        scale = base * zoom * magnification
        pixels = rotated * scale[:, None] * [1., -1., 1.]
        pixels[:, 0] += width*(.5 + pan_x)
        pixels[:, 1] += height*(.5 + pan_y)
        return pixels, np.maximum(1.6, radii*factor*scale[:-8])

    pixels, bounds = project(camera["zoom"], camera["pan_x"], camera["pan_y"])
    xy = pixels[:-8, :2]
    distance = np.linalg.norm(xy - np.clip(xy, 0., [width, height]), axis=1)
    # A translated empty viewport can result from a very narrow window or a
    # pasted camera. Never silently export a blank panel or overwrite its pose.
    refit = not np.any(distance < bounds)
    if refit:
        pixels, bounds = project(1., 0., 0.)
    cropped = np.any((pixels[:-8, :2] - bounds[:, None] < 0) |
                     (pixels[:-8, :2] + bounds[:, None] > [width, height]))
    axes = (corners[[4, 2, 1]] - corners[0]) @ basis.T
    return dict(points=pixels[:-8], corners=pixels[-8:], bounds=bounds, axes=axes,
                refit=bool(refit), cropped=bool(cropped), perspective=perspective)


def describe(studio):
    state, geometry = studio["state"], studio["render"]
    camera = state["camera"]
    if state["mode"] == "projection":
        pose = "晶面法向正交投影"
    else:
        pose = "透视投影" if camera.get("perspective") else "正交投影"
        angles = "、".join(f"{math.degrees(camera.get(k, 0)):.4g}°" for k in ("yaw", "pitch", "roll"))
        pose += f" · 依次绕 Y、X、Z 旋转 {angles}"
    if geometry.get("refit"):
        pose += " · 原视野中无原子，出版图已保持方向并重新居中适配"
    else:
        pose += f" · 缩放 {camera['zoom']:.4g} 倍"
        for key, positive, negative in (("pan_x", "右", "左"), ("pan_y", "下", "上")):
            delta = camera[key]
            if delta:
                pose += f" · 向{positive if delta > 0 else negative}平移 {abs(delta):.3%}"
        if geometry.get("cropped"):
            pose += " · 视野裁切部分原子"
    layers = (["晶胞"] if state["cell"] else []) + (["晶轴"] if state["axes"] else [])
    if geometry["bonds"]:
        layers.append("键")
    return " · ".join([_LABEL[state["style"]], pose, *layers])


def _colors(geometry, mono):
    colors = {}
    for element, text in geometry["colors"].items():
        rgb = ImageColor.getrgb(text)
        if mono:
            luma = round(np.dot(rgb, (.2126, .7152, .0722)))
            rgb = (min(218, max(62, luma)),)*3
        colors[element] = rgb
    return colors


def measurement_rows(data):
    """Signed values and one-based display indices exactly as archived."""
    section = data["section"]
    paths = [("保留", item["atoms"], item["metrics"]) for item in section["studio"]["measurements"]]
    if len(section["selected"]) >= 2:
        paths.append(("当前", section["selected"], data["metrics"]))
    metrics = ("A–B (Å)", "B–C (Å)", "C–D (Å)", "A–B–C (°)", "B–C–D (°)", "A–B–C–D (°)")
    for n, (kind, ids, values) in enumerate(paths, 1):
        row = {"序号": n, "记录": kind}
        for i, letter in enumerate("ABCD"):
            index = ids[i] if i < len(ids) else None
            row[letter+" 序号"] = index
            site = data["rows"][index-1] if index is not None else {}
            for key in ("标签", "独立位点", "对称操作"):
                row[letter+" "+key] = site.get(key)
            # Keep the entire translation as one text field in spreadsheets.
            row[letter+" 晶胞平移 [a b c]"] = f"[{site['平移']}]" if "平移" in site else None
        row.update((k, values.get(k)) for k in metrics)
        yield row


def raster(data, view, size, dpi, mono=False, transparent=False, line=1.):
    """Atoms, bonds, polyhedron faces, edges and measures share one z-buffer."""
    studio = data["section"]["studio"]
    geometry, state = studio["render"], studio["state"]
    width, height = size
    if min(size) < 2 or width*height > 36_000_000:
        raise ValueError("晶体图框尺寸异常，请调整版宽或分辨率。")
    scale = min(width/geometry["viewport"][0], height/geometry["viewport"][1])
    px = line*dpi/72.
    points = view["points"]*scale
    bounds = view["bounds"]*scale
    colors = _colors(geometry, mono)
    rgb = [colors[r["元素"]] for r in data["rows"]]
    image = Image.new("RGBA" if transparent else "RGB", size,
                      (255, 255, 255, 0) if transparent else (255, 255, 255))
    picks = state["picks"]
    # Equal surface depths retain the last painted marker in the studio.
    order = sorted(range(len(points)), key=lambda i: (points[i,2], i), reverse=True)
    balls = [(points[i], bounds[i], rgb[i], i in picks) for i in order]
    polygons, lines = [], []
    if state["cell"]:
        corners = view["corners"] * scale
        for i, start in enumerate(corners):
            for axis, bit in enumerate((4, 2, 1)):
                if i & bit:
                    continue
                arrow = state["axes"] and i == 0
                color = _AXIS[axis] if arrow else (103, 127, 153)
                if mono:
                    color = (36,)*3 if arrow else (124,)*3
                lines.append(((start, corners[i+bit]), color, 248 if arrow else 185,
                              px*(.85 if arrow else .52)))
    for i, j in geometry["bonds"]:
        lines.append(((points[i], points[j]), (92,)*3, 242, .9*px))
    edges = set()
    for centre, i, j, k, mask in geometry["faces"]:
        ids = (i, j, k)
        face = [points[n] for n in ids]
        u, v = face[1]-face[0], face[2]-face[0]
        normal = np.cross(u, v)
        norm = np.linalg.norm(normal)
        if norm < 1e-10:
            continue
        # Screen Y points down. Choose the outward normal from the centre.
        if np.dot(normal, face[0]-points[centre]) < 0:
            normal = -normal
        normal /= norm
        light = .73 + .25*max(0., float(np.dot(normal, (-.45, -.60, .66))))
        color = rgb[centre]
        polygons.append((face, tuple(round(c*light) for c in color), 133 if normal[2] >= 0 else 70))
        for n, a in enumerate(ids):
            b = ids[(n+1) % 3]
            edge = min(a, b), max(a, b)
            if mask & (1 << n) and edge not in edges:
                edges.add(edge)
                lines.append(((points[a], points[b]), tuple(round(c*.53) for c in color), 214, .55*px))
    for i, j in zip(picks, picks[1:]):
        lines.append(((points[i], points[j]), (30,)*3 if mono else (19, 70, 146), 255, 1.1*px))
    render(image, balls, polygons, lines)
    return image, points, bounds


def _marks(ax, picks, points, radii, width, height, font, dpi, mono):
    """Skip an obscured label rather than flagging the nearer atom."""
    used = []
    unit = font*dpi/72
    for letter, i in zip("ABCD", picks):
        x, y, z = points[i]
        r = radii[i]
        if not (0 <= x <= width and 0 <= y <= height):
            continue
        disc = radii**2 - ((points[:, :2] - [x, y])**2).sum(axis=1)
        front = points[:, 2]+np.sqrt(np.maximum(0., disc))
        later = (points[:, 2] > z) | ((points[:, 2] == z) & (np.arange(len(points)) > i))
        if np.any((disc >= 0.) & ((front > z+r+1.e-6) |
                                 ((np.abs(front-z-r) <= 1.e-6) & later))):
            continue
        for n in range(48):
            angle = (n%16-2)*math.pi/8
            reach = (1. + .75*(n//16))*unit
            tx, ty = x + (r+reach)*math.cos(angle), y + (r+reach)*math.sin(angle)
            if (min(tx, ty, width-tx, height-ty) < .75*unit or
                    any(math.hypot(tx-a, ty-b) < 1.6*unit for a,b in used) or
                    np.any(((points[:, :2]-[tx, ty])**2).sum(axis=1) < (radii+.70*unit)**2)):
                continue
            used.append((tx, ty))
            if n >= 16:
                ax.plot([x+r*math.cos(angle), tx], [height-y-r*math.sin(angle), height-ty],
                        lw=.45, color="black" if mono else "#104793")
            ax.text(tx, height-ty, letter, ha="center", va="center", fontsize=font,
                    color="black" if mono else "#104793", fontweight="bold",
                    bbox=dict(boxstyle="circle,pad=.08", facecolor="white", edgecolor="none"))
            break


def draw(fig, data, cfg, *, preview=False):
    """Respect the stored viewport aspect ratio. Reserve a separate compass band."""
    from .crystal_adp_render import _draw_axes
    studio = data["section"]["studio"]
    geometry, state = studio["render"], studio["state"]
    view = frame(data)
    # At 150 dpi preview resolution a thin stroke would alias on axial views.
    dpi = 300 if preview else cfg["dpi"]
    ax = fig.add_subplot(111)
    box = ax.get_position()
    inch = fig.bbox.width / fig.dpi, fig.bbox.height / fig.dpi
    width, height = box.width * inch[0] * dpi, box.height * inch[1] * dpi
    font = max(5., min(cfg["font"], .043*width*72/dpi, .06*height*72/dpi))
    unit = font*dpi/72
    mono = cfg["mono"]
    palette = sorted(_colors(geometry, mono).items()) if cfg["legend"] else []
    show = [f"{letter} #{i+1}" for letter,i in zip("ABCD", state["picks"])]
    if geometry["refit"]:
        show.append("已重新居中")
    axis_width = 5.5*unit if state["axes"] else 0
    cols = max(1, int((width - axis_width)/(4.2*unit)))
    rows = math.ceil(len(palette)/cols)
    if rows > 4:
        raise ValueError("元素图例过多，请加宽版面或关闭图例后另附元素表。")
    footer = max(4.8*unit if state["axes"] else 0.,
                 (rows + bool(show))*1.55*unit)
    vw, vh = geometry["viewport"]
    ratio = min(width/vw, (height-footer)/vh)
    w, h = round(vw*ratio), round(vh*ratio)
    image, points, radii = raster(data, view, (w, h), dpi, mono, cfg.get("transparent", False), cfg["line"])
    ax.imshow(image, extent=(0, w, 0, h), origin="upper", interpolation="lanczos")
    if state["picks"]:
        _marks(ax, state["picks"], points, radii, w, h, font, dpi, mono)
    left = .5*(w-width)
    if state["axes"]:
        _draw_axes(ax, view["axes"], left+.5*axis_width, -.5*footer, 1.05*unit, mono, font*.9)
    available = width - axis_width
    centre = left + axis_width + .5*available
    top = -.5*footer + .775*unit*(rows + bool(show) - 1)
    for n, (label, color) in enumerate(palette):
        row, col = divmod(n, cols)
        total = min(cols, len(palette)-row*cols)
        x = centre + (col-.5*(total-1))*4.2*unit
        y = top - row*1.55*unit
        ax.plot(x-1.1*unit, y, "o", ms=.70*font, mec=".25", mew=.45,
                mfc=np.asarray(color)/255.)
        ax.text(x-.43*unit, y, label, va="center", fontsize=.90*font, parse_math=False)
    if show:
        text = "   ".join(show)
        scale = min(1., available/(len(text)*.71*unit))
        ax.text(centre, top-rows*1.55*unit, text, fontsize=font*scale,
                ha="center", va="center", color=".18", parse_math=False)
    ax.set(xlim=(.5*(w-width), .5*(w+width)), ylim=(-footer, h), aspect="equal")
    ax.set_axis_off()
