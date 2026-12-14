# -*- coding: utf-8 -*-
"""晶体三维引擎（v4.3 从零重写）——纯 Python + PIL，不依赖浏览器。

设计参照三个成熟工具的能力面，但代码是新的：

  · **ReciPro**：晶胞坐标系、配位多面体、原子标签、距离/角度测量、对称展开。
  · **CrysViz**：视图控制分层（原子/键/晶胞/多面体各自可开关）、拾取原子。
  · **CrystalWalk**：以"晶格点"为编辑单位——加/删/改原子都落在分数坐标上。

与旧实现的区别：
  旧版每次操作都重新调 render_structure 出一张整图，视角参数靠外部传，
  编辑器自己拿不到相机状态，于是"转不动、缩不了"。
  这里把 **相机** 与 **场景** 分开：相机是一个普通对象（yaw/pitch/zoom/pan），
  Tk 窗口只改相机再重绘，拾取也用同一套投影，点到哪算哪。

坐标约定：右手系，y 轴向上；投影到屏幕时 y 取反。
"""

import math

try:
    from PIL import Image, ImageDraw
    _HAVE_PIL = True
except Exception:      # noqa: BLE001
    _HAVE_PIL = False

__all__ = ["Camera", "Scene", "render", "make_scene", "polyhedron_faces",
           "measure_distance", "measure_angle", "ELEMENT_COLORS"]

# 元素颜色与半径（显示用；与结构库保持一致的口径）
ELEMENT_COLORS = {
    "H": (240, 240, 240), "C": (60, 60, 60), "N": (48, 80, 248),
    "O": (220, 40, 40), "F": (144, 224, 80), "Na": (171, 92, 242),
    "Mg": (138, 255, 0), "Al": (191, 166, 166), "Si": (240, 200, 160),
    "P": (255, 128, 0), "S": (255, 255, 48), "Cl": (31, 240, 31),
    "K": (143, 64, 212), "Ca": (61, 255, 0), "Ti": (191, 194, 199),
    "Fe": (224, 102, 51), "Mn": (156, 122, 199), "Zn": (125, 128, 176),
    "Cs": (87, 23, 143), "Ba": (0, 201, 0), "Sr": (0, 255, 0),
    "B": (255, 181, 181), "Li": (204, 128, 255), "Be": (194, 255, 0),
    "Zr": (148, 224, 224), "Rb": (112, 46, 176), "Cr": (138, 153, 199),
    "Ni": (80, 208, 80), "Co": (240, 144, 160), "Cu": (200, 128, 51),
}
_RADII = {"H": 0.35, "C": 0.70, "N": 0.65, "O": 0.60, "F": 0.50,
          "Na": 1.02, "Mg": 0.72, "Al": 0.535, "Si": 0.40, "P": 1.00,
          "S": 1.00, "Cl": 1.00, "K": 1.38, "Ca": 1.00, "Ti": 0.605,
          "Fe": 0.645, "Mn": 0.58, "Zn": 0.74, "Cs": 1.67, "Ba": 1.35,
          "Sr": 1.18, "B": 0.85, "Li": 0.76, "Be": 0.45, "Zr": 0.72,
          "Rb": 1.52, "Cr": 0.615, "Ni": 0.69, "Co": 0.745, "Cu": 0.73}


def _color(el):
    return ELEMENT_COLORS.get(el, (170, 170, 180))


def _radius(el):
    return _RADII.get(el, 0.75)


class Camera(object):
    """轨道相机：绕场景中心转，yaw 绕竖轴，pitch 抬头低头。"""

    def __init__(self, yaw=0.60, pitch=0.35, zoom=1.0, pan_x=0.0, pan_y=0.0,
                 distance=None, perspective=True):
        self.yaw = float(yaw)
        self.pitch = float(pitch)
        self.zoom = float(zoom)
        self.pan_x = float(pan_x)
        self.pan_y = float(pan_y)
        self.distance = distance            # None = 按场景半径自动
        self.perspective = bool(perspective)

    def copy(self):
        return Camera(self.yaw, self.pitch, self.zoom, self.pan_x, self.pan_y,
                      self.distance, self.perspective)

    def rotate(self, v):
        """世界坐标 → 相机坐标（正交旋转，长度不变）。"""
        x, y, z = v
        cy, sy = math.cos(self.yaw), math.sin(self.yaw)
        x1 = x * cy + z * sy
        z1 = -x * sy + z * cy
        cp, sp = math.cos(self.pitch), math.sin(self.pitch)
        y1 = y * cp - z1 * sp
        z2 = y * sp + z1 * cp
        return (x1, y1, z2)

    def project(self, v, center, size, radius, dist=None):
        """世界点 → (屏幕 x, 屏幕 y, 相机系深度, 透视缩放)。

        透视会把远处的点拉向画面中心，这才有纵深；
        关掉透视就是教科书式的正交投影（CrysViz 里也是可选项）。
        """
        w, h = size
        cx, cy, cz = center
        p = self.rotate((v[0] - cx, v[1] - cy, v[2] - cz))
        d = dist if dist is not None else (self.distance or radius * 3.2)
        scale = min(w, h) * 0.42 / max(radius, 1e-6) * self.zoom
        if self.perspective and d > 0:
            k = d / max(1e-6, d - p[2])
            k = max(0.35, min(3.0, k))
        else:
            k = 1.0
        sx = w / 2.0 + self.pan_x + p[0] * scale * k
        sy = h / 2.0 + self.pan_y - p[1] * scale * k
        return (sx, sy, p[2], k * scale)


class Scene(object):
    """场景：原子（笛卡尔坐标）+ 键 + 晶胞 + 多面体中心。"""

    def __init__(self):
        self.atoms = []          # {"element","pos","frac","index"}
        self.bonds = []          # {"i","j"}
        self.cell = None         # {"a","b","c","alpha","beta","gamma","vectors"}
        self.centers = []        # 多面体中心原子下标
        self.origin = (0.0, 0.0, 0.0)

    # ---------- 几何 ----------
    def bounds(self):
        if not self.atoms:
            return ((0.0, 0.0, 0.0), 1.0)
        xs = [a["pos"][0] for a in self.atoms]
        ys = [a["pos"][1] for a in self.atoms]
        zs = [a["pos"][2] for a in self.atoms]
        c = ((min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0,
             (min(zs) + max(zs)) / 2.0)
        r = max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)) / 2.0
        return (c, max(r, 1.0))

    def cell_edges(self):
        """晶胞的 12 条棱（世界坐标）。晶胞以原点为一个顶点。"""
        if not self.cell:
            return []
        a, b, c = self.cell["vectors"]
        def add(*vs):
            return (sum(v[0] for v in vs), sum(v[1] for v in vs),
                    sum(v[2] for v in vs))
        corners = [add(), a, b, c, add(a, b), add(a, c), add(b, c), add(a, b, c)]
        pairs = [(0, 1), (0, 2), (0, 3), (1, 4), (1, 5), (2, 4),
                 (2, 6), (3, 5), (3, 6), (4, 7), (5, 7), (6, 7)]
        return [(corners[p], corners[q]) for p, q in pairs]


def polyhedron_faces(center, neighbors, tol=1e-6):
    """以 center 为顶点、neighbors 为配位原子，给配位多面体的面。

    做法是**真正的凸包平面判定**：某一组三点构成的平面，若其余所有配位原子
    都在同一侧，这三点就是一个面。四配位得 4 个面（四面体），
    六配位得 8 个面（八面体）。

    之前的"三角形重心离中心多近"是个伪判据：配位不对称时会连出跨越整个
    结构的大三角形——画面上就是一片糊住原子的绿色。
    """
    pts = [p for p in neighbors if p != center]
    if len(pts) < 3:
        return []
    n = len(pts)
    faces = []
    for i in range(n):
        for j in range(i + 1, n):
            for k in range(j + 1, n):
                a, b, c = pts[i], pts[j], pts[k]
                u = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
                v = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
                nx = u[1] * v[2] - u[2] * v[1]
                ny = u[2] * v[0] - u[0] * v[2]
                nz = u[0] * v[1] - u[1] * v[0]
                norm = math.sqrt(nx * nx + ny * ny + nz * nz)
                if norm < 1e-9:
                    continue
                nx, ny, nz = nx / norm, ny / norm, nz / norm
                side = None
                ok = True
                for m in range(n):
                    if m in (i, j, k):
                        continue
                    q = pts[m]
                    d = nx * (q[0] - a[0]) + ny * (q[1] - a[1]) + nz * (q[2] - a[2])
                    if abs(d) < 1e-7:
                        continue
                    s = 1 if d > 0 else -1
                    if side is None:
                        side = s
                    elif s != side:
                        ok = False
                        break
                if ok:
                    faces.append((a, b, c))
    return faces


def bond_end(scene, bond, start=None):
    """键的另一端在世界坐标里的实际位置（含周期平移）。

    结构库算的是最小镜像距离，atom 坐标本身不带平移；
    直接拿两个 atom 坐标连线，会画出横穿整个晶胞的长棍。
    """
    i, j = bond["i"], bond["j"]
    vec = bond.get("vec") or (0.0, 0.0, 0.0)
    pj = scene.atoms[j]["pos"]
    pj = (pj[0] + vec[0], pj[1] + vec[1], pj[2] + vec[2])
    if start is None or start == i:
        return scene.atoms[i]["pos"], pj
    pi = scene.atoms[i]["pos"]
    pi = (pi[0] + vec[0], pi[1] + vec[1], pi[2] + vec[2])
    return scene.atoms[j]["pos"], pi


def make_scene(model, polyhedra=True):
    """把结构模型（分数坐标 + 晶胞）转成场景。"""
    cell = model["cell"]
    cv = _cell_vectors(cell)
    sc = Scene()
    sc.cell = (dict(cell) if isinstance(cell, dict) else {
        "a": cell[0], "b": cell[1], "c": cell[2],
        "alpha": cell[3], "beta": cell[4], "gamma": cell[5]})
    sc.cell["vectors"] = cv
    for i, a in enumerate(model["atoms"]):
        pos = _cart((a["fx"], a["fy"], a["fz"]), cv)
        sc.atoms.append({"element": a["element"], "pos": pos,
                         "frac": (a["fx"], a["fy"], a["fz"]), "index": i})
    for b in model.get("bonds") or []:
        sh = b.get("shift") or (0, 0, 0)
        vec = (sh[0] * cv[0][0] + sh[1] * cv[1][0] + sh[2] * cv[2][0],
               sh[0] * cv[0][1] + sh[1] * cv[1][1] + sh[2] * cv[2][1],
               sh[0] * cv[0][2] + sh[1] * cv[1][2] + sh[2] * cv[2][2])
        sc.bonds.append({"i": int(b["i"]), "j": int(b["j"]), "shift": tuple(sh),
                         "vec": vec})
    if polyhedra:
        sc.centers = _centers(sc)
    return sc


def _cell_vectors(cell):
    """分数坐标 → 笛卡尔：按晶体学惯例（a 沿 x，b 在 xy 面内）。

    结构库给的 cell 是**元组** (a, b, c, alpha, beta, gamma)，不是字典；
    两种都接受——之前只认字典，接真数据时报
    "tuple indices must be integers"。
    """
    if isinstance(cell, dict):
        a, b, c = float(cell["a"]), float(cell["b"]), float(cell["c"])
        al = math.radians(float(cell.get("alpha", 90.0)))
        be = math.radians(float(cell.get("beta", 90.0)))
        ga = math.radians(float(cell.get("gamma", 90.0)))
    else:
        a, b, c = float(cell[0]), float(cell[1]), float(cell[2])
        al = math.radians(float(cell[3]))
        be = math.radians(float(cell[4]))
        ga = math.radians(float(cell[5]))
    va = (a, 0.0, 0.0)
    vb = (b * math.cos(ga), b * math.sin(ga), 0.0)
    cx = c * math.cos(be)
    cy = c * (math.cos(al) - math.cos(be) * math.cos(ga)) / max(1e-9, math.sin(ga))
    cz = math.sqrt(max(0.0, c * c - cx * cx - cy * cy))
    return (va, vb, (cx, cy, cz))


def _cart(frac, cv):
    fx, fy, fz = frac
    return (fx * cv[0][0] + fy * cv[1][0] + fz * cv[2][0],
            fx * cv[0][1] + fy * cv[1][1] + fz * cv[2][1],
            fx * cv[0][2] + fy * cv[1][2] + fz * cv[2][2])


_NOT_CENTER = {"O", "F", "Cl", "Br", "I", "H", "N"}
# 大半径碱金属/碱土金属的配位多面体有 9–12 个顶点，画出来会横跨整个晶胞，
# 把结构糊成一片。默认只画 4–6 配位的"紧凑"多面体。
_LARGE_CATIONS = {"Cs", "Rb", "K", "Na", "Ba", "Sr", "Ca", "Li"}


def _centers(sc):
    """配位多面体中心：配位数 ≥ 4，且不是氧/卤素这类阴离子。

    只看度数会把每个氧都算成中心（一个氧连 4 个硅时），
    画出来满屏绿三角——ReciPro 只对阳离子画多面体。
    """
    deg = {}
    for b in sc.bonds:
        deg[b["i"]] = deg.get(b["i"], 0) + 1
        deg[b["j"]] = deg.get(b["j"], 0) + 1
    out = []
    for i, d in deg.items():
        el = sc.atoms[i]["element"]
        if el in _NOT_CENTER or el in _LARGE_CATIONS:
            continue
        if 4 <= d <= 6:
            out.append(i)
    return sorted(out)


# ---------------------------------------------------------------- 渲染
def render(scene, camera, size=(720, 560), style="ball", bg=(18, 22, 30),
           show_cell=True, show_axes=True, show_labels=False,
           show_polyhedra=True, highlight=None, hide_elements=None,
           legend=True, title="", legend_text=None, info_lines=None):
    """画一帧。返回 (PIL.Image, geometry)。

    geometry 里带每个原子的屏幕坐标与半径，供拾取与选中高亮使用——
    拾取和高亮必须与这一帧用的是同一套投影，否则"点哪选哪"必然错位。
    """
    if not _HAVE_PIL:
        raise RuntimeError("需要 Pillow")
    w, h = int(size[0]), int(size[1])
    img = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(img, "RGBA")
    center, radius = scene.bounds()

    hidden = set(hide_elements or ())
    geo_atoms = []
    for a in scene.atoms:
        if a["element"] in hidden:
            continue
        sx, sy, depth, k = camera.project(a["pos"], center, (w, h), radius)
        r = _radius(a["element"]) * (0.34 if style == "ball" else 1.0) * k
        geo_atoms.append({"index": a["index"], "x": sx, "y": sy,
                          "r": max(1.6, r), "depth": depth,
                          "element": a["element"]})

    def proj(p):
        sx, sy, d, k = camera.project(p, center, (w, h), radius)
        return (sx, sy, d, k)

    order = sorted(range(len(geo_atoms)), key=lambda i: geo_atoms[i]["depth"])

    # 1) 晶胞棱（先画，压在原子下面）
    if show_cell and scene.cell:
        for p, q in scene.cell_edges():
            a1, b1 = proj(p), proj(q)
            draw.line([(a1[0], a1[1]), (b1[0], b1[1])],
                      fill=(120, 140, 170, 150), width=1)

    # 2) 多面体面（半透明，按平均深度排）
    if show_polyhedra and scene.centers:
        faces = []
        for ci in scene.centers:
            neigh = []
            for b in scene.bonds:
                if ci not in (b["i"], b["j"]):
                    continue
                self_p, other_p = bond_end(scene, b, start=ci)
                neigh.append(other_p)
            if len(neigh) < 3:
                continue
            for tri in polyhedron_faces(scene.atoms[ci]["pos"], neigh):
                pts = [proj(v) for v in tri]
                faces.append((sum(p[2] for p in pts) / 3.0, pts))
        for _d, pts in sorted(faces, key=lambda t: t[0]):
            draw.polygon([(p[0], p[1]) for p in pts],
                         fill=(90, 170, 220, 26), outline=(120, 200, 240, 70))

    # 3) 键（远的先画）
    for i in order:
        pass
    for b in scene.bonds:
        if b["i"] >= len(scene.atoms) or b["j"] >= len(scene.atoms):
            continue
        _pa, _pb = bond_end(scene, b)
        p1 = proj(_pa)
        p2 = proj(_pb)
        # 线宽跟着透视缩放走：远处的键细，近处的粗，但夹在 1–4 像素
        _k = (p1[3] + p2[3]) / 2.0
        _base = min(1.2, 0.02 * _k)
        wpx = max(1, min(4, int(round(_base * 2.2))))
        draw.line([(p1[0], p1[1]), (p2[0], p2[1])],
                  fill=(140, 146, 158, 200), width=wpx)

    # 4) 原子球（带简单高光，远小近大）
    for i in order:
        g = geo_atoms[i]
        el = g["element"]
        base = _color(el)
        r = g["r"]
        draw.ellipse([g["x"] - r, g["y"] - r, g["x"] + r, g["y"] + r],
                     fill=base + (255,), outline=(20, 24, 30, 200))
        hr = r * 0.45
        draw.ellipse([g["x"] - r * 0.45 - hr * 0.4, g["y"] - r * 0.45 - hr * 0.4,
                      g["x"] - r * 0.45 + hr, g["y"] - r * 0.45 + hr],
                     fill=(255, 255, 255, 90))
        if highlight is not None and g["index"] == highlight:
            draw.ellipse([g["x"] - r - 3, g["y"] - r - 3,
                          g["x"] + r + 3, g["y"] + r + 3],
                         outline=(240, 192, 64, 255), width=2)
        if show_labels and r > 6:
            draw.text((g["x"] + r * 0.7, g["y"] - r * 0.7), el, fill=(20, 20, 20, 255))

    # 5) 坐标轴（左下角固定位置的小三轴，不随场景缩放）
    if show_axes:
        ox, oy = 46, h - 46
        for vec, col, lab in (((1, 0, 0), (230, 80, 80), "a"),
                              ((0, 1, 0), (90, 200, 90), "b"),
                              ((0, 0, 1), (90, 140, 230), "c")):
            p = camera.rotate(vec)
            draw.line([(ox, oy), (ox + p[0] * 28, oy - p[1] * 28)],
                      fill=col, width=2)
            draw.text((ox + p[0] * 32 - 3, oy - p[1] * 32 - 4), lab, fill=col)

    # 标题
    if title:
        draw.text((12, 8), title, fill=(235, 240, 246, 255))

    # 图例：按元素统计（只统计当前可见的）
    if legend:
        counts = {}
        for a in scene.atoms:
            if a["element"] in hidden:
                continue
            counts[a["element"]] = counts.get(a["element"], 0) + 1
        y = 30 if title else 14
        for el, n in sorted(counts.items(), key=lambda kv: -kv[1]):
            col = _color(el)
            draw.rectangle([w - 96, y, w - 86, y + 10], fill=col + (255,))
            draw.text((w - 80, y - 2), "%s %d" % (el, n), fill=(225, 232, 240, 255))
            y += 16

    # 自定义图例文字（导出设置里可填）
    if legend_text:
        draw.text((w - 200, h - 22), str(legend_text)[:48], fill=(180, 190, 200, 255))

    return img, {"atoms": geo_atoms, "center": center, "radius": radius,
                 "size": (w, h), "hidden": hidden}


def pick(geo, x, y, slack=1.0):
    """屏幕点选：落在球内的取最靠前的（与 render 的 depth 约定一致）。"""
    hits = []
    for a in geo["atoms"]:
        dx, dy = a["x"] - x, a["y"] - y
        if dx * dx + dy * dy <= (a["r"] * slack + 2.0) ** 2:
            hits.append(a)
    if hits:
        return max(hits, key=lambda a: (a["depth"], a["r"]))
    return None


def measure_distance(scene, i, j):
    return math.dist(scene.atoms[i]["pos"], scene.atoms[j]["pos"])


def measure_angle(scene, i, j, k):
    import math as _m
    a, b, c = (scene.atoms[i]["pos"], scene.atoms[j]["pos"], scene.atoms[k]["pos"])
    v1 = (a[0] - b[0], a[1] - b[1], a[2] - b[2])
    v2 = (c[0] - b[0], c[1] - b[1], c[2] - b[2])
    n1 = _m.sqrt(sum(v * v for v in v1)) or 1e-9
    n2 = _m.sqrt(sum(v * v for v in v2)) or 1e-9
    cos = sum(v1[t] * v2[t] for t in range(3)) / (n1 * n2)
    return _m.degrees(_m.acos(max(-1.0, min(1.0, cos))))
