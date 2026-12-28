# -*- coding: utf-8 -*-
"""论文级多面体渲染（Publication-grade polyhedral renderer）。

目标：做出期刊插图那种效果 —— 半透明配位多面体 + 细边、饱和的元素配色、
白色背景、晶胞框、坐标轴三角，而不是现在的"球棍调了个透明度"。

桌面端按像素深度合成。缺少 NumPy 时保留 Pillow 的近似分层输出。
"""
import io
import math
import os
import tempfile

try:
    from PIL import Image, ImageDraw, ImageFont
except Exception:      # noqa: BLE001
    Image = None

import structurelib as S


# 论文常用元素配色（饱和、彼此区分明显）
ELEM_COLORS = {
    "Si": (0, 174, 239),      # 青
    "Al": (30, 64, 175),      # 深蓝
    "Mg": (250, 204, 21),     # 黄
    "Na": (192, 38, 211),     # 品红
    "K":  (147, 51, 234),
    "Ca": (34, 197, 94),      # 绿
    "Fe": (234, 88, 12),      # 橙
    "Ti": (14, 165, 233),
    "Zr": (16, 185, 129),
    "O":  (220, 38, 38),      # 红
    "H":  (229, 231, 235),
    "C":  (55, 65, 81),
}
DEFAULT_COLOR = (120, 120, 140)

# 全表配色（118 种）：原来只覆盖 13 种元素，Cs 这类会落到兜底的深紫色。
# 这里先铺全表，再用上面这份"出版配色"覆盖常用元素，保证两处一致。
try:
    import elements as _EL
    ELEM_COLORS = dict(_EL.polyrender_colors())
    ELEM_COLORS.update({
        "Si": (0, 174, 239), "Al": (30, 64, 175), "Mg": (250, 204, 21),
        "Na": (192, 38, 211), "K": (147, 51, 234), "Ca": (34, 197, 94),
        "Fe": (234, 88, 12), "Ti": (14, 165, 233), "Zr": (16, 185, 129),
        "O": (220, 38, 38), "H": (229, 231, 235), "C": (55, 65, 81),
    })
except Exception:      # noqa: BLE001
    pass


def color_of(sym):
    return ELEM_COLORS.get(sym, DEFAULT_COLOR)


def _shade(rgb, k):
    return tuple(max(0, min(255, int(c * k))) for c in rgb)


def _rot(p, yaw, pitch, roll=0.0):
    x, y, z = p
    cy, sy = math.cos(yaw), math.sin(yaw)
    x, z = x * cy + z * sy, -x * sy + z * cy
    cp, sp = math.cos(pitch), math.sin(pitch)
    y, z = y * cp - z * sp, y * sp + z * cp
    if roll:
        cr, sr = math.cos(roll), math.sin(roll)
        x, y = x * cr - y * sr, x * sr + y * cr
    return (x, y, z)


def _norm(v):
    n = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / n for c in v)


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


from workbench.sc_fonts import paper_font as _font, raster_text, raster_width


def _sphere(draw, cx, cy, r, rgb, alpha=255, light=True):
    """带高光与暗边的球。

    四层：暗边 -> 主色 -> 受光面 -> 高光点。少一层就会像贴纸，
    多一层（渐变）在纯 PIL 里代价太高，四层是最划算的近似。
    """
    if r <= 0.4:
        return
    draw.ellipse([cx - r, cy - r, cx + r, cy + r],
                 fill=tuple(_shade(rgb, 0.58)) + (alpha,))
    if light:
        r2 = r * 0.90
        draw.ellipse([cx - r2, cy - r2, cx + r2, cy + r2],
                     fill=tuple(_shade(rgb, 0.80)) + (alpha,))
        r3 = r * 0.62
        ox, oy = cx - r * 0.18, cy - r * 0.20
        draw.ellipse([ox - r3, oy - r3, ox + r3, oy + r3],
                     fill=tuple(_shade(rgb, 1.00)) + (alpha,))
        r4 = max(1.2, r * 0.26)
        sx2, sy2 = cx - r * 0.34, cy - r * 0.36
        draw.ellipse([sx2 - r4, sy2 - r4, sx2 + r4, sy2 + r4],
                     fill=(255, 255, 255, int(alpha * 0.85)))


def _ball_radius(r):
    """把共价半径压成"视觉半径"：sqrt 压缩，避免 Cs(2.44) 比 Si(1.11) 大 10 倍体积。"""
    try:
        r = float(r)
    except Exception:      # noqa: BLE001
        r = 1.0
    r = max(0.2, min(3.2, r))
    return 0.62 * (r ** 0.5)


def build_scene(model, hide_centres=True, o_radius=0.26, polys=None,
                include_images=True, prune_centre=None, prune_r=None):
    """把模型拆成"面 + 球"两类可绘制对象（都带深度用于画家算法）。

    polys 给定时直接用（大簇要用整模型算出来的多面体，而不是子模型的）。
    """
    if polys is None:
        polys = S.polyhedra(model)
    atoms = model["atoms"]

    drawn_centres = set()
    faces = []
    def _far(pos):
        if prune_centre is None or prune_r is None:
            return False
        return ((pos[0] - prune_centre[0]) ** 2
                + (pos[1] - prune_centre[1]) ** 2
                + (pos[2] - prune_centre[2]) ** 2) > prune_r * prune_r

    # 接触强度：共享顶点越多，说明这个多面体越"挤"，画面上要压暗一点。
    # 旧版按中心距离粗判，边缘共享和面共享分不出来；这里直接数共享原子。
    from collections import defaultdict
    _atom2poly = defaultdict(set)
    for _i, _p in enumerate(polys):
        for _nb in _p["neighbours"]:
            if not _nb.get("image"):
                _atom2poly[_nb["index"]].add(_i)
    _shared = []
    for _p in polys:
        _s = 0
        for _nb in _p["neighbours"]:
            if _nb.get("image"):
                continue
            _s += max(0, len(_atom2poly[_nb["index"]]) - 1)
        _shared.append(_s)

    for _pi, p in enumerate(polys):
        rgb = color_of(p["element"])
        drew = False
        masks = p.get("edge_masks")
        for fi, tri in enumerate(p["faces"]):
            a, b, c = tri
            cen = ((a[0] + b[0] + c[0]) / 3.0,
                   (a[1] + b[1] + c[1]) / 3.0,
                   (a[2] + b[2] + c[2]) / 3.0)
            n = _norm(_cross(_sub(b, a), _sub(c, a)))
            centre_cart = p.get("centre_cart")
            if centre_cart is None:
                centre_cart = atoms[p["index"]]["cart"]
            faces.append({"pts": (a, b, c), "normal": n, "depth": cen,
                          "rgb": rgb, "centre": centre_cart, "edges": masks[fi] if masks else 7,
                          "contact": _shared[_pi] if _pi < len(_shared) else 0})
            drew = True
        if drew:
            drawn_centres.add(p["index"])

    balls = []
    for i, a in enumerate(atoms):
        el = a["element"]
        if _far(a["cart"]):
            continue
        _r = _ball_radius(a.get("r", 1.0)) * (o_radius / 0.26 if el in S.ANIONS else 1.0)
        if el in S.ANIONS:
            balls.append({"pos": tuple(a["cart"]), "rgb": color_of(el),
                          "r": o_radius, "el": el, "index": i})
        elif not hide_centres:
            balls.append({"pos": tuple(a["cart"]), "rgb": color_of(el),
                          "r": _r, "el": el, "index": i})
    # Different coordination centres can share the same translated site.
    # Preserve its original identity even when rendering a single local cluster.
    for nb in (S.periodic_neighbours(polys) if include_images else []):
        balls.append({"pos": tuple(nb["pos"]), "rgb": color_of(nb["element"]), "r": o_radius,
                      "el": nb["element"], "index": -1, "source_index": nb["index"],
                      "shift": nb.get("shift"), "periodic": True})
    return faces, balls


def _subset_model(model, keep):
    keep = sorted(keep)
    remap = {old: new for new, old in enumerate(keep)}
    atoms = []
    for old in keep:
        a = dict(model["atoms"][old])
        atoms.append(a)
    bonds = []
    for b in model.get("bonds", []):
        i, j = b.get("i"), b.get("j")
        if i in remap and j in remap:
            nb = dict(b)
            nb["i"] = remap[i]
            nb["j"] = remap[j]
            bonds.append(nb)
    out = dict(model)
    out["atoms"] = atoms
    out["bonds"] = bonds
    return out


def cluster_model(model, element="Si", shells=1, pick=0, extra=1.15):
    """取某个阳离子的配位环境（1–2 个配位壳），像论文里的 small / large cluster。"""
    atoms = model["atoms"]
    cands = [i for i, a in enumerate(atoms) if a["element"] == element]
    if not cands:
        raise RuntimeError("结构里没有元素 %s" % element)
    centre = cands[min(pick, len(cands) - 1)]
    bonds = model.get("bonds", [])
    adj = {i: [] for i in range(len(atoms))}
    blen = {}
    for b in bonds:
        i, j = b["i"], b["j"]
        adj[i].append(j)
        adj[j].append(i)
        blen[(min(i, j), max(i, j))] = b.get("length") or 0.0

    shell = {centre}
    frontier = {centre}
    for _ in range(max(1, int(shells))):
        nxt = set()
        for i in frontier:
            for j in adj.get(i, []):
                if j not in shell:
                    nxt.add(j)
        shell |= nxt
        frontier = nxt
    # 只保留与别人有键的原子，避免画面里出现孤零零的球
    keep = {i for i in shell if i == centre or adj.get(i)}
    return _subset_model(model, keep), centre, keep


def render_poly(src, out_path, width=1400, height=1100, yaw_deg=22.0, pitch_deg=14.0,
                bg=(255, 255, 255), show_cell=True, show_axes=True, title="",
                labels=None, alpha=205, edge_width=1.3, zoom=1.0, cell_rgb=(90, 90, 105),
                o_radius=0.26, label_prefix="", cluster=None, supersample=1, fit_orbit=False,
                periodic="", roll_deg=0.0):
    """渲染一张论文级多面体图。

    src 可以是 CIF 路径、或已经 build 好的 model 字典。
    labels: [(x, y, "text")] 画面坐标百分比（0-1），用于 (A)/(B) 之类角标。
    """
    if Image is None:
        raise RuntimeError("Pillow 不可用")
    # 超采样：内部放大 ss 倍画，最后 LANCZOS 缩回去。
    # 2 倍就能把多面体棱和小球的锯齿压到看不见，4 倍用于正式投稿图。
    _ss = max(1, int(supersample or 1))
    out_w, out_h = int(width), int(height)
    if not (0 < out_w <= 12000 and 0 < out_h <= 12000 and 1 <= _ss <= 4
            and out_h * out_w * _ss ** 2 <= 72_000_000):
        raise ValueError("图像过大，请减小尺寸或超采样倍数。")
    if _ss > 1:
        width, height = out_w * _ss, out_h * _ss
        edge_width = float(edge_width) * _ss
    if isinstance(src, dict):
        model = src
    else:
        model = S.build_model(S.parse_structure(src))

    # cluster={"element": "Si", "shells": 1} -> 按"多面体层数"取簇
    # 只保留与中心多面体共享顶点、逐层扩展的那一圈，画面里不会留下漂浮碎片。
    polys_override = None
    if cluster:
        from collections import defaultdict
        el = str(cluster.get("element") or "")
        shells = max(1, int(cluster.get("shells") or 1))
        pick = int(cluster.get("pick") or 0)
        full_polys = S.polyhedra(model)
        full_atoms = model["atoms"]
        if not full_polys:
            raise ValueError("当前结构没有可绘制的配位多面体。请核对成键或另存当前视图。")
        if not el:
            el = next((p["element"] for p in full_polys if p["element"] == "Si"), full_polys[0]["element"])
        cands = [i for i, poly in enumerate(full_polys) if poly["element"] == el
                 and ("centre" not in cluster or poly["index"] == cluster["centre"])]
        if not cands:
            raise ValueError("找不到所选 %s 配位中心，请核对成键和位点。" % el)
        root = cands[min(pick, len(cands) - 1)]

        atom2poly = defaultdict(set)
        for i, poly in enumerate(full_polys):
            for nb in poly["neighbours"]:
                atom2poly[nb["index"]].add(i)

        keep = {root}
        layer = {root}
        for _ in range(shells - 1):
            nxt = set()
            for i in layer:
                for nb in full_polys[i]["neighbours"]:
                    for j in atom2poly.get(nb["index"], ()):
                        if j not in keep:
                            nxt.add(j)
            keep |= nxt
            layer = nxt

        keep_atoms = set()
        polys_override = []
        for i in sorted(keep):
            poly = full_polys[i]
            poly = dict(poly)
            poly["centre_cart"] = full_atoms[poly["index"]]["cart"]
            polys_override.append(poly)
            keep_atoms.add(poly["index"])
            for nb in poly["neighbours"]:
                if not nb.get("image"):
                    keep_atoms.add(nb["index"])
        model = _subset_model(model, keep_atoms)

    if not model.get("atoms"):
        raise RuntimeError("结构里没有原子")

    faces, balls = build_scene(model, o_radius=o_radius, polys=polys_override)
    if not faces:
        raise ValueError("当前结构没有可绘制的配位多面体。请核对成键或另存当前视图。")
    yaw = math.radians(yaw_deg)
    pitch = math.radians(pitch_deg)
    roll = math.radians(roll_deg)

    # One transform for vertices, atoms and cell. For a rotation, derive a
    # fixed centre and enclosing cylinder once in model coordinates, so the
    # image never zooms or recentres as the projected bounds change.
    points = [v for face in faces for v in face["pts"]] + [b["pos"] for b in balls]
    if show_cell:
        points.extend(p for _, p in _cell_corners(model))
    pad = max((b["r"] for b in balls), default=0.) * 1.15
    if fit_orbit:
        mid = tuple((min(v) + max(v))/2 for v in zip(*points))
        cx, cy, z0 = _rot(mid, yaw, pitch, roll)
        radius = max(math.hypot(p[0] - mid[0], p[2] - mid[2]) for p in points)
        elevation = max(abs(p[1] - mid[1]) for p in points)
        span_x = 2 * (radius + pad)
        span_y = 2 * (elevation*abs(math.cos(pitch)) + radius*abs(math.sin(pitch)) + pad)
        span_x, span_y = (abs(math.cos(roll))*span_x + abs(math.sin(roll))*span_y,
                          abs(math.cos(roll))*span_y + abs(math.sin(roll))*span_x)
    else:
        limits = [(min(axis), max(axis)) for axis in zip(*(_rot(p, yaw, pitch, roll) for p in points))]
        cx, cy, z0 = ((lo + hi)/2 for lo, hi in limits)
        span_x, span_y = (hi - lo + 2*pad for lo, hi in limits[:2])
    title_h = 0 if not title else int(height * 0.075)
    usable_h = (height - title_h)*.88
    inset = min(width, height)*.18 if show_axes or periodic else 0
    left = max(width*.06, inset)
    usable_w = width*.94 - left
    scale = min(usable_w / max(span_x, 1e-6), usable_h / max(span_y, 1e-6)) * zoom

    def proj(p):
        x, y, z = _rot(p, yaw, pitch, roll)
        return (left + usable_w / 2 + (x - cx) * scale,
                title_h + (height - title_h) / 2 - (y - cy) * scale,
                (z - z0) * scale)

    img = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(img, "RGBA")

    polygons, strokes, edges = [], [], set()
    key = _norm((-0.45, 0.60, 0.72))
    fill = _norm((0.55, -0.35, 0.45))
    for face in faces:
        n = _rot(face["normal"], yaw, pitch, roll)
        pts = [proj(q) for q in face["pts"]]
        shade = max(.60, 1 - .030 * face["contact"])
        lum = (.60 + .34*max(0., _dot(n, key)) + .16*max(0., _dot(n, fill))) * shade
        base = _shade(face["rgb"], lum)
        polygons.append((pts, base, int(alpha*.30) if n[2] <= 0 else alpha))
        for i in range(3):
            if not face["edges"] & (1 << i):
                continue
            ends = tuple(sorted((pts[i], pts[(i+1) % 3])))
            if ends in edges:
                continue
            edges.add(ends)
            strokes.append((ends, _shade(face["rgb"], .50), 235, edge_width))
    if show_cell:
        corners = [(v, proj(p)) for v, p in _cell_corners(model)]
        for a, pa in corners:
            for b, pb in corners:
                if a < b and sum(abs(i-j) for i, j in zip(a, b)) == 1:
                    strokes.append(((pa, pb), cell_rgb, 160, max(1., _ss*.95)))
    show_key = periodic in ("zh", "en") and any(b.get("periodic") for b in balls)
    spheres = [(proj(b["pos"]), max(1.2*_ss, b["r"] * scale), b["rgb"],
                bool(show_key and b.get("periodic"))) for b in balls]
    try:
        from workbench.poly_raster import render
    except ModuleNotFoundError as error:
        if error.name != "numpy":
            raise
        _painter(draw, spheres, polygons, strokes)
    else:
        render(img, spheres, polygons, strokes)
        draw = ImageDraw.Draw(img, "RGBA")

    if show_axes:
        _draw_axes(draw, model, yaw, pitch, width, height, title_h, roll)
    if show_key:
        _image_key(draw, width, height, periodic, show_axes)

    if title:
        f = _font(max(16, int(height * 0.032)))
        tw = raster_width(draw, title, font=f)
        raster_text(draw, ((width - tw) / 2, height * 0.018), title, font=f, fill=(20, 20, 24))

    if labels:
        f = _font(max(15, int(height * 0.030)))
        for item in labels:
            x, y, text = item[0], item[1], item[2]
            raster_text(draw, (x * width, y * height), text, font=f, fill=(15, 15, 18))

    if _ss > 1:
        img = img.resize((out_w, out_h), Image.LANCZOS)

    if isinstance(out_path, io.BytesIO):
        img.save(out_path, format="PNG")
    else:
        os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
        img.save(out_path)
    return out_path


def _painter(draw, balls, polygons, strokes):
    """Pillow-only compatibility path for classic standalone scripts."""
    pieces = [(p[2], "atom", (p, r, col, ring)) for p, r, col, ring in balls]
    for pts, col, a in polygons:
        pieces.append((sum(p[2] for p in pts)/3, "face", (pts, col, a)))
    for pts, col, a, w in strokes:
        pieces.append((sum(p[2] for p in pts)/2, "line", (pts, col, a, w)))
    for _, kind, params in sorted(pieces, key=lambda item: item[0]):
        if kind == "atom":
            pos, radius, rgb, ring = params
            _sphere(draw, *pos[:2], radius, rgb)
            if ring:
                _image_ring(draw, *pos[:2], radius)
            continue
        pts, col, a = params[:3]
        xy = [p[:2] for p in pts]
        if kind == "line":
            draw.line(xy, fill=tuple(col)+(a,), width=max(1, round(params[-1])))
        else:
            draw.polygon(xy, fill=tuple(col)+(a,))


def _image_ring(draw, x, y, r):
    k = .78*r
    draw.ellipse((x-k, y-k, x+k, y+k), outline="white", width=max(1, round(r*.15)))


def _image_key(draw, width, height, language, axes):
    """Shape coding survives grayscale printing and never changes an element colour."""
    size = min(width, height)
    x, y = .089*size, height - (.21 if axes else .06)*size
    face = _font(max(9, round(size*(.020 if language == "en" else .024))))
    title = "Periodic" if language == "en" else "周期像"
    radius = .54*face.size
    start = x - (raster_width(draw, title, font=face) + radius*2.8)/2
    centre = max(start + radius, 1.4*radius)
    ink = (36, 66, 107)
    draw.ellipse((centre-radius, y-radius, centre+radius, y+radius), fill=ink)
    _image_ring(draw, centre, y, radius)
    raster_text(draw, (centre + 1.7*radius, y), title, font=face, fill=ink, anchor="lm")


def _cell_corners(model):
    m = model.get("cell_matrix")
    if not m:
        return
    from itertools import product
    for v in product((0, 1), repeat=3):
        yield v, tuple(sum(m[j][i]*v[j] for j in range(3)) for i in range(3))


def _draw_axes(draw, model, yaw, pitch, width, height, title_h, roll=0.0):
    """The axis directions use the very same projection as the model."""
    matrix = model.get("cell_matrix")
    if not matrix:
        return
    size = min(width, height)
    ox, oy = .089*size, height - .091*size
    length, stroke = size*.046, max(1, round(size*.0026))
    font = _font(max(9, round(size*.025)))
    labels = []
    colours = ((198, 41, 68), (0, 126, 100), (27, 88, 207))
    directions = [_rot(_norm(v), yaw, pitch, roll) for v in matrix]
    end_on = any(math.hypot(x, y) < .095 for x, y, _ in directions)
    for idx, (x, y, z) in enumerate(directions):
        y = -y
        norm = math.hypot(x, y)
        colour = colours[idx]
        if norm < .095:
            # Dot = towards the viewer; cross = away.
            r = .17*length
            draw.ellipse((ox-r, oy-r, ox+r, oy+r), outline=colour, width=stroke)
            if z > 0:
                r *= .37
                draw.ellipse((ox-r, oy-r, ox+r, oy+r), fill=colour)
            else:
                r *= .63
                for sign in (1, -1):
                    draw.line([(ox-r, oy-sign*r), (ox+r, oy+sign*r)], fill=colour, width=stroke)
            ux, uy = -.76, .65
            end = .4*length
        else:
            ux, uy = x/norm, y/norm
            end = length * norm
            origin = (ox+ux*.14*length, oy+uy*.14*length) if end_on and norm > .2 else (ox, oy)
            tip = ox+ux*end, oy+uy*end
            arrow = min(.23*length, .50*end)
            base = tip[0]-arrow*ux, tip[1]-arrow*uy
            draw.line([origin, base], fill=colour, width=stroke)
            draw.polygon([tip, (base[0]+arrow*.45*uy, base[1]-arrow*.45*ux),
                          (base[0]-arrow*.45*uy, base[1]+arrow*.45*ux)], fill=colour)
        # Keep labels apart even when two projected directions nearly coincide.
        for shift in (0, 1, -1, 2, -2):
            reach = max(end, .52*length) + .64*font.size
            lx = ox + reach*ux - shift*font.size*uy
            ly = oy + reach*uy + shift*font.size*ux
            if (min(lx, ly, height-ly, size*.178-lx) > .6*font.size and
                    all(math.hypot(lx-px, ly-py) > font.size for px, py, *_ in labels)):
                break
        labels.append((lx, ly, "abc"[idx], colour))
    for x, y, name, colour in labels:
        raster_text(draw, (x, y), name, font=font, fill=colour, anchor="mm")


def render_panels(out_path, panels, width=1600, height=1000, cols=2, gap=18,
                  bg=(255, 255, 255), title="", col_titles=None,
                  caption_h=46, title_h=0, supersample=2):
    """多面板拼图：像论文 Figure 3 那样的 (A)/(B)/(C)/(D)。

    panels: [{"src": cif 或 "model": dict, "label": "(A)", "caption": "Small cluster",
              "opts": {传给 render_poly 的参数}}]
    col_titles: ["Alexandrite", "Cordierite"] 之类，画在每列上方。
    """
    if Image is None:
        raise RuntimeError("Pillow 不可用")
    n = len(panels)
    if n == 0:
        raise ValueError("没有面板")
    cols = max(1, min(int(cols), n))
    rows = (n + cols - 1) // cols
    title_h = title_h or (int(height * 0.06) if title else 0)
    colh = (int(height * 0.05) if col_titles else 0)

    pw = (width - gap * (cols - 1)) // cols
    ph = (height - title_h - colh - gap * (rows - 1)) // rows

    canvas = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(canvas)

    # 顶标题
    if title:
        f = _font(max(20, int(height * 0.030)))
        tw = raster_width(draw, title, font=f)
        raster_text(draw, ((width - tw) / 2, height * 0.012), title, font=f,
                  fill=(20, 20, 24))

    # 列标题
    if col_titles:
        f = _font(max(18, int(height * 0.026)))
        for c, ct in enumerate(col_titles[:cols]):
            cx = c * (pw + gap) + pw / 2
            tw = raster_width(draw, ct, font=f)
            raster_text(draw, (cx - tw / 2, title_h + height * 0.008), ct, font=f,
                      fill=(15, 15, 20))

    for i, panel in enumerate(panels):
        r, c = divmod(i, cols)
        x0 = c * (pw + gap)
        y0 = title_h + colh + r * (ph + gap)
        inner_h = max(60, ph - caption_h)
        with io.BytesIO() as tmp:
            opts = dict(panel.get("opts") or {})
            src = panel["model"] if "model" in panel else panel.get("src")
            render_poly(src, tmp, width=pw, height=inner_h,
                        title="", labels=None,
                        show_cell=opts.pop("show_cell", True),
                        show_axes=opts.pop("show_axes", True),
                        cluster=opts.pop("cluster", None),
                        yaw_deg=opts.pop("yaw_deg", 24.0),
                        pitch_deg=opts.pop("pitch_deg", 16.0),
                        bg=bg, supersample=supersample, **opts)
            with Image.open(tmp) as frame:
                canvas.paste(frame.convert("RGB"), (x0, y0))

        # 角标 + 说明
        fl = _font(max(19, int(height * 0.028)))
        lab = panel.get("label") or ""
        if lab:
            raster_text(draw, (x0 + 16, y0 + 8), lab, font=fl, fill=(20, 20, 24))
        cap = panel.get("caption") or ""
        if cap:
            fc = _font(max(17, int(height * 0.024)))
            tw = raster_width(draw, cap, font=fc)
            raster_text(draw, (x0 + pw / 2 - tw / 2, y0 + inner_h + 6), cap, font=fc,
                      fill=(35, 35, 40))

    canvas.save(out_path, format="PNG" if isinstance(out_path, io.BytesIO) else None)
    return out_path


def render_anim(src, out_path, frames=36, width=900, height=760, yaw0=0.0,
                pitch_deg=16.0, duration_ms=90, cluster=None, supersample=1,
                loop=True, periodic=""):
    """绕竖直轴旋转的 GIF（对照 chemistry.ink / 花火的动图导出）。

    逐帧调用 render_poly，最后用 Pillow 合成调色板 GIF。
    帧数越多文件越大：36 帧 900×760 大约 2–4 MB。
    """
    if Image is None:
        raise RuntimeError("Pillow 不可用")
    frames = max(6, min(120, int(frames)))
    if not isinstance(src, dict):
        src = S.build_model(S.parse_structure(src))
    tmpdir = tempfile.mkdtemp(prefix="_anim_")
    paths = []
    try:
        for i in range(frames):
            yaw = yaw0 + 360.0 * i / frames
            fp = os.path.join(tmpdir, "f%03d.png" % i)
            render_poly(src, fp, width=width, height=height,
                        yaw_deg=yaw, pitch_deg=pitch_deg, cluster=cluster,
                        supersample=supersample, fit_orbit=True, periodic=periodic)
            paths.append(fp)
        # Sample ALL orientations for a stable palette, including surfaces
        # hidden in frame zero. Retain only indexed images in memory.
        atlas = Image.new("RGB", (96*frames, 96), "white")
        for i, path in enumerate(paths):
            with Image.open(path) as im:
                atlas.paste(im.resize((96, 96)), (i*96, 0))
        palette = atlas.convert("P", palette=Image.ADAPTIVE, colors=256)
        imgs = []
        for path in paths:
            with Image.open(path) as im:
                imgs.append(im.quantize(palette=palette, dither=Image.Dither.NONE))
        pal, rest = imgs[0], imgs[1:]
        pal.save(out_path, save_all=True, append_images=rest,
                 duration=max(20, int(duration_ms)), optimize=False,
                 **({"loop": 0} if loop else {}))
    finally:
        import shutil
        shutil.rmtree(tmpdir, ignore_errors=True)
    return out_path
