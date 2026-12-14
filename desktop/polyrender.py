# -*- coding: utf-8 -*-
"""论文级多面体渲染（Publication-grade polyhedral renderer）。

目标：做出期刊插图那种效果 —— 半透明配位多面体 + 细边、饱和的元素配色、
白色背景、晶胞框、坐标轴三角，而不是现在的"球棍调了个透明度"。

只依赖 PIL 和 math（与 structurelib 保持一致，不引 numpy）。
"""
import math
import os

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


def _rot(p, yaw, pitch):
    x, y, z = p
    cy, sy = math.cos(yaw), math.sin(yaw)
    x, z = x * cy + z * sy, -x * sy + z * cy
    cp, sp = math.cos(pitch), math.sin(pitch)
    y, z = y * cp - z * sp, y * sp + z * cp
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


def _font(size):
    for name in ("msyh.ttc", "segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:      # noqa: BLE001
            continue
    return ImageFont.load_default()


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
        for tri in p["faces"]:
            a, b, c = tri
            cen = ((a[0] + b[0] + c[0]) / 3.0,
                   (a[1] + b[1] + c[1]) / 3.0,
                   (a[2] + b[2] + c[2]) / 3.0)
            n = _norm(_cross(_sub(b, a), _sub(c, a)))
            centre_cart = p.get("centre_cart")
            if centre_cart is None:
                centre_cart = atoms[p["index"]]["cart"]
            faces.append({"pts": (a, b, c), "normal": n, "depth": cen,
                          "rgb": rgb, "centre": centre_cart,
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
    # 多面体顶点如果落在周期像上（原模型里没有这个原子），补一个 O
    for p in (polys if include_images else []):
        for nb in p["neighbours"]:
            if nb.get("image") and nb.get("element") in S.ANIONS:
                balls.append({"pos": tuple(nb["pos"]), "rgb": color_of(nb["element"]),
                              "r": o_radius, "el": nb["element"], "index": -1})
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
                o_radius=0.26, label_prefix="", cluster=None, supersample=1):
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
        el = str(cluster.get("element") or "Si")
        shells = max(1, int(cluster.get("shells") or 1))
        pick = int(cluster.get("pick") or 0)
        full_polys = S.polyhedra(model)
        full_atoms = model["atoms"]
        cands = [i for i, poly in enumerate(full_polys) if poly["element"] == el]
        if not cands:
            raise RuntimeError("结构里没有 %s 的配位多面体" % el)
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
        # 跨周期边界的配位氧不在这张图的原子表里，它们只以"邻居坐标"存在，
        # 于是多面体有 4 个顶点、球却只有 3 个。这里把这类顶点补成真实的球。
        _extras = []
        _seen = set()
        for _i in sorted(keep):
            for _nb in full_polys[_i]["neighbours"]:
                if not _nb.get("image"):
                    continue
                _c = _nb.get("pos") or _nb.get("cart")
                if not _c:
                    continue
                _key = (round(_c[0], 3), round(_c[1], 3), round(_c[2], 3))
                if _key in _seen:
                    continue
                _seen.add(_key)
                _extras.append({"element": _nb["element"], "cart": tuple(_c)})
        if _extras:
            model = dict(model)
            model["atoms"] = list(model["atoms"]) + _extras

    if not model.get("atoms"):
        raise RuntimeError("结构里没有原子")

    # 按半径裁剪只适用于"没有多面体清单"的老路径；
    # 有 polys_override 时，簇已经按共享顶点连通取好，再裁会切掉半张网络。
    prune_c = prune_r = None
    if cluster and polys_override is None:
        el = str(cluster.get("element") or "Si")
        cents = [a["cart"] for a in model["atoms"] if a["element"] == el]
        if cents:
            prune_c = tuple(cents[0])
            # 半径按"壳数 × 平均键长 × 1.35"估计
            lens = [b.get("length") or b.get("d") or 1.6
                    for b in model.get("bonds", [])]
            avg = (sum(lens) / len(lens)) if lens else 1.6
            prune_r = avg * (int(cluster.get("shells") or 1) + 0.35) * 1.35
    faces, balls = build_scene(model, o_radius=o_radius, polys=polys_override,
                               include_images=polys_override is None,
                               prune_centre=prune_c, prune_r=prune_r)
    yaw = math.radians(yaw_deg)
    pitch = math.radians(pitch_deg)

    # 全部点先转到视空间，求包围盒 -> 自适应缩放
    pts_all = []
    for f in faces:
        for p in f["pts"]:
            pts_all.append(_rot(p, yaw, pitch))
    for b in balls:
        pts_all.append(_rot(b["pos"], yaw, pitch))
    if not pts_all:
        raise RuntimeError("没有可画的东西")

    xs = [p[0] for p in pts_all]
    ys = [p[1] for p in pts_all]
    zs = [p[2] for p in pts_all]
    # 包围盒只算原子中心；球有半径，贴边的球会被画框切掉。
    # 这里按最大球半径外扩，保证整颗球都在画面里。
    _ball_r = max([b["r"] for b in balls] or [0.0])
    _pad = _ball_r * 1.15
    span_x = (max(xs) - min(xs) or 1.0) + 2 * _pad
    span_y = (max(ys) - min(ys) or 1.0) + 2 * _pad
    span_z = (max(zs) - min(zs)) or 1.0

    margin = 0.10
    title_h = 0 if not title else int(height * 0.075)
    usable_w = width * (1 - 2 * margin)
    usable_h = (height - title_h) * (1 - 2 * margin)
    scale = min(usable_w / span_x, usable_h / span_y) * zoom

    cx = (max(xs) + min(xs)) / 2.0
    cy = (max(ys) + min(ys)) / 2.0
    z0 = (max(zs) + min(zs)) / 2.0

    def proj(p):
        q = _rot(p, yaw, pitch)
        return (width / 2.0 + (q[0] - cx) * scale,
                title_h + (height - title_h) / 2.0 - (q[1] - cy) * scale,
                q[2] - z0)

    img = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(img, "RGBA")

    # 双光：主光在左上前方，补光在右后下方，面片不会一律发死
    key = _norm((-0.45, 0.60, 0.72))
    fill = _norm((0.55, -0.35, 0.45))

    # ---------- 逐面排序（互穿多面体时比整体排序更准） ----------
    key = _norm((-0.45, 0.60, 0.72))
    fill = _norm((0.55, -0.35, 0.45))

    centres = [f["centre"] for f in faces]
    uniq = []
    for c in centres:
        if all(sum((c[i] - u[i]) ** 2 for i in range(3)) > 1e-6 for u in uniq):
            uniq.append(c)

    def _contact(c):
        n = 0
        for o in uniq:
            if o is c or (o[0] == c[0] and o[1] == c[1] and o[2] == c[2]):
                continue
            if sum((c[i] - o[i]) ** 2 for i in range(3)) < 4.5 * 4.5:
                n += 1
        return n

    face_items = []
    for f in faces:
        n = _rot(f["normal"], yaw, pitch)
        pts = [proj(q) for q in f["pts"]]
        far = min(q[2] for q in pts)
        face_items.append({
            "pts": pts, "far": far, "n": n,
            "back": _dot(n, (0.0, 0.0, 1.0)) <= 0.0,
            "rgb": f["rgb"], "contact": f.get("contact", 0),
        })

    ball_items = []
    for b in balls:
        q = proj(b["pos"])
        ball_items.append({"depth": q[2], "x": q[0], "y": q[1],
                           "r": max(1.2, b["r"] * scale), "rgb": b["rgb"]})

    if show_cell:
        _draw_cell(draw, model, proj, cell_rgb)

    # 面与原子放进同一条深度序列（画家算法）：背面的氧会被前面的面盖住，
    # 前面的氧又压在面上 —— 这才是正确的遮挡关系。
    face_items.sort(key=lambda it: it["far"])

    drawn_edges = set()
    for it in face_items:
        shade = max(0.60, 1.0 - 0.030 * it["contact"])
        lum = (0.60
               + 0.34 * max(0.0, _dot(it["n"], key))
               + 0.16 * max(0.0, _dot(it["n"], fill))) * shade
        base = _shade(it["rgb"], lum)
        a_use = int(alpha * 0.30) if it["back"] else alpha
        draw.polygon([(q[0], q[1]) for q in it["pts"]],
                     fill=tuple(base) + (a_use,))
        edge_rgb = tuple(_shade(it["rgb"], 0.50)) + (235,)
        pts = it["pts"]
        for a, b in ((0, 1), (1, 2), (2, 0)):
            p1, p2 = pts[a], pts[b]
            k1 = (round(p1[0]), round(p1[1]))
            k2 = (round(p2[0]), round(p2[1]))
            ek = (k1, k2) if k1 <= k2 else (k2, k1)
            if ek in drawn_edges:
                continue
            drawn_edges.add(ek)
            draw.line([(p1[0], p1[1]), (p2[0], p2[1])], fill=edge_rgb,
                      width=max(1, int(edge_width)))

    # 顶点原子最后画：不透明，不会被半透明面糊成灰盘
    ball_items.sort(key=lambda it: it["depth"])
    for it in ball_items:
        _sphere(draw, it["x"], it["y"], it["r"], it["rgb"])

    if show_axes:
        _draw_axes(draw, model, yaw, pitch, width, height, title_h)

    if title:
        f = _font(max(16, int(height * 0.032)))
        tw = draw.textlength(title, font=f)
        draw.text(((width - tw) / 2, height * 0.018), title, font=f, fill=(20, 20, 24))

    if labels:
        f = _font(max(15, int(height * 0.030)))
        for item in labels:
            x, y, text = item[0], item[1], item[2]
            draw.text((x * width, y * height), text, font=f, fill=(15, 15, 18))

    if _ss > 1:
        img = img.resize((out_w, out_h), Image.LANCZOS)

    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    img.save(out_path)
    return out_path


def _draw_cell(draw, model, proj, rgb):
    m = model.get("cell_matrix")
    if not m:
        return
    corners = []
    for i in (0, 1):
        for j in (0, 1):
            for k in (0, 1):
                p = (m[0][0] * i + m[1][0] * j + m[2][0] * k,
                     m[0][1] * i + m[1][1] * j + m[2][1] * k,
                     m[0][2] * i + m[1][2] * j + m[2][2] * k)
                corners.append(((i, j, k), proj(p)))
    edges = []
    for (a, pa) in corners:
        for (b, pb) in corners:
            if a == b:
                continue
            diff = sum(abs(a[t] - b[t]) for t in range(3))
            if diff == 1 and a < b:
                edges.append((pa, pb))
    for pa, pb in edges:
        draw.line([(pa[0], pa[1]), (pb[0], pb[1])], fill=tuple(rgb) + (150,), width=1)


def _draw_axes(draw, model, yaw, pitch, width, height, title_h):
    m = model.get("cell_matrix")
    if not m:
        return
    origin = (0, 0, 0)
    f = _font(max(13, int(height * 0.024)))
    ox, oy = width * 0.085, height * 0.90

    def proj(p):
        q = _rot(p, yaw, pitch)
        return (ox + q[0] * 34, oy - q[1] * 34)

    names = "abc"
    for idx in range(3):
        v = (m[idx][0], m[idx][1], m[idx][2])
        L = math.sqrt(sum(c * c for c in v)) or 1.0
        v = tuple(c / L * 1.0 for c in v)
        p1 = proj(v)
        col = [(214, 39, 40), (44, 160, 44), (31, 119, 180)][idx]
        draw.line([(proj(origin)[0], proj(origin)[1]), (p1[0], p1[1])],
                  fill=col + (235,), width=2)
        # 箭头
        ang = math.atan2(p1[1] - proj(origin)[1], p1[0] - proj(origin)[0])
        for s in (-0.42, 0.42):
            draw.line([(p1[0], p1[1]),
                       (p1[0] - 9 * math.cos(ang + s), p1[1] - 9 * math.sin(ang + s))],
                      fill=col + (235,), width=2)
        draw.text((p1[0] + 6, p1[1] - 12), names[idx], font=f, fill=col)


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
        tw = draw.textlength(title, font=f)
        draw.text(((width - tw) / 2, height * 0.012), title, font=f,
                  fill=(20, 20, 24))

    # 列标题
    if col_titles:
        f = _font(max(18, int(height * 0.026)))
        for c, ct in enumerate(col_titles[:cols]):
            cx = c * (pw + gap) + pw / 2
            tw = draw.textlength(ct, font=f)
            draw.text((cx - tw / 2, title_h + height * 0.008), ct, font=f,
                      fill=(15, 15, 20))

    for i, panel in enumerate(panels):
        r, c = divmod(i, cols)
        x0 = c * (pw + gap)
        y0 = title_h + colh + r * (ph + gap)
        inner_h = max(60, ph - caption_h)
        tmp = os.path.join(os.path.dirname(os.path.abspath(out_path)),
                           "_panel_%d.png" % i)
        opts = dict(panel.get("opts") or {})
        src = panel.get("model") or panel.get("src")
        render_poly(src, tmp, width=pw, height=inner_h,
                    title="", labels=None,
                    show_cell=opts.pop("show_cell", True),
                    show_axes=opts.pop("show_axes", True),
                    cluster=opts.pop("cluster", None),
                    yaw_deg=opts.pop("yaw_deg", 24.0),
                    pitch_deg=opts.pop("pitch_deg", 16.0),
                    bg=bg, supersample=supersample, **opts)
        canvas.paste(Image.open(tmp).convert("RGB"), (x0, y0))
        os.remove(tmp)

        # 角标 + 说明
        fl = _font(max(19, int(height * 0.028)))
        lab = panel.get("label") or ""
        if lab:
            draw.text((x0 + 16, y0 + 8), lab, font=fl, fill=(20, 20, 24))
        cap = panel.get("caption") or ""
        if cap:
            fc = _font(max(17, int(height * 0.024)))
            tw = draw.textlength(cap, font=fc)
            draw.text((x0 + pw / 2 - tw / 2, y0 + inner_h + 6), cap, font=fc,
                      fill=(35, 35, 40))

    canvas.save(out_path)
    return out_path


def render_anim(src, out_path, frames=36, width=900, height=760, yaw0=0.0,
                pitch_deg=16.0, duration_ms=90, cluster=None, supersample=1,
                loop=True):
    """绕竖直轴旋转的 GIF（对照 chemistry.ink / 花火的动图导出）。

    逐帧调用 render_poly，最后用 Pillow 合成调色板 GIF。
    帧数越多文件越大：36 帧 900×760 大约 2–4 MB。
    """
    if Image is None:
        raise RuntimeError("Pillow 不可用")
    frames = max(6, min(120, int(frames)))
    import tempfile
    tmpdir = tempfile.mkdtemp(prefix="_anim_")
    paths = []
    try:
        for i in range(frames):
            yaw = yaw0 + 360.0 * i / frames
            fp = os.path.join(tmpdir, "f%03d.png" % i)
            render_poly(src, fp, width=width, height=height,
                        yaw_deg=yaw, pitch_deg=pitch_deg, cluster=cluster,
                        supersample=supersample)
            paths.append(fp)
        imgs = [Image.open(f).convert("RGB") for f in paths]
        # 统一调色板，避免逐帧换色造成闪烁
        pal = imgs[0].convert("P", palette=Image.ADAPTIVE, colors=192)
        rest = [im.convert("P", palette=Image.ADAPTIVE, colors=192) for im in imgs[1:]]
        pal.save(out_path, save_all=True, append_images=rest,
                 duration=max(20, int(duration_ms)), loop=0 if loop else 1,
                 optimize=True)
    finally:
        import shutil
        shutil.rmtree(tmpdir, ignore_errors=True)
    return out_path
