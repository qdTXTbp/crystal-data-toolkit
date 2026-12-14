# -*- coding: utf-8 -*-
"""分子模型（v4.0 M1）：原子/键/坐标、MOL V2000 读写、化学式、2D 渲染。

为什么自己写：用户要"自主绘制"，需要能任意增删改原子键的对象模型；
RDKit 那类库把分子做成不可变值，改一个原子要重建整个分子，还带 26 MB 依赖。
这里只实现"画分子图"需要的那一小部分：原子、键级、坐标、化学式。
"""

import math
import re

__all__ = ["Molecule", "ATOMIC_MASS", "ELEMENT_COLORS", "ELEMENT_RADII",
           "KNOWN_ELEMENTS", "molecule_svg", "molecule_3d_svg", "molecule_png"]

# 常见元素的相对原子质量（IUPAC 2021，取常用舍入值）
ATOMIC_MASS = {
    "H": 1.008, "He": 4.0026, "Li": 6.94, "Be": 9.0122, "B": 10.81, "C": 12.011,
    "N": 14.007, "O": 15.999, "F": 18.998, "Ne": 20.180, "Na": 22.990,
    "Mg": 24.305, "Al": 26.982, "Si": 28.085, "P": 30.974, "S": 32.06,
    "Cl": 35.45, "Ar": 39.948, "K": 39.098, "Ca": 40.078, "Sc": 44.956,
    "Ti": 47.867, "V": 50.942, "Cr": 51.996, "Mn": 54.938, "Fe": 55.845,
    "Co": 58.933, "Ni": 58.693, "Cu": 63.546, "Zn": 65.38, "Ga": 69.723,
    "Ge": 72.630, "As": 74.922, "Se": 78.971, "Br": 79.904, "Kr": 83.798,
    "Rb": 85.468, "Sr": 87.62, "Y": 88.906, "Zr": 91.224, "Nb": 92.906,
    "Mo": 95.95, "Ru": 101.07, "Rh": 102.91, "Pd": 106.42, "Ag": 107.87,
    "Cd": 112.41, "In": 114.82, "Sn": 118.71, "Sb": 121.76, "Te": 127.60,
    "I": 126.90, "Xe": 131.29, "Cs": 132.91, "Ba": 137.33, "La": 138.91,
    "Ce": 140.12, "W": 183.84, "Pt": 195.08, "Au": 196.97, "Hg": 200.59,
    "Pb": 207.2, "Bi": 208.98, "U": 238.03}

KNOWN_ELEMENTS = sorted(ATOMIC_MASS.keys())

# 球棍模型的显示颜色（接近 CPK/Jmol 惯例，但只用常见可读色）
ELEMENT_COLORS = {
    "H": (240, 240, 240), "C": (70, 70, 70), "N": (48, 80, 248), "O": (255, 13, 13),
    "F": (144, 224, 80), "Cl": (31, 240, 31), "Br": (166, 41, 41),
    "I": (148, 0, 148), "S": (255, 200, 50), "P": (255, 128, 0),
    "B": (255, 181, 181), "Si": (196, 168, 120), "Na": (171, 92, 242),
    "K": (143, 64, 212), "Mg": (138, 255, 0), "Ca": (61, 255, 0),
    "Fe": (224, 102, 51), "Zn": (125, 128, 176), "Cu": (200, 128, 51),
    "Al": (191, 166, 166), "Ti": (191, 179, 191), "Mn": (156, 122, 199),
}

# 显示半径（Å，球棍用 0.4 缩放）
ELEMENT_RADII = {
    "H": 0.31, "C": 0.76, "N": 0.71, "O": 0.66, "F": 0.57, "Cl": 1.02,
    "Br": 1.20, "I": 1.39, "S": 1.05, "P": 1.07, "B": 0.84, "Si": 1.11,
    "Na": 1.66, "K": 2.03, "Mg": 1.41, "Ca": 1.76, "Fe": 1.32, "Zn": 1.22,
    "Cu": 1.32, "Al": 1.21, "Ti": 1.60, "Mn": 1.39,
}


def element_color(sym):
    return ELEMENT_COLORS.get(sym, (160, 160, 160))


def element_radius(sym):
    return ELEMENT_RADII.get(sym, 0.8)


class Molecule(object):
    """一个分子：原子（元素 + 2D/3D 坐标）与键（端点 + 键级）。

    坐标统一用 Å；2D 画图时忽略 z，3D 时用 x/y/z。
    """

    def __init__(self, name=""):
        self.name = name
        self.atoms = []
        self.bonds = []

    # ---------- 基本编辑 ----------
    def add_atom(self, element, x=0.0, y=0.0, z=0.0, charge=0):
        el = str(element)
        if el not in ATOMIC_MASS:
            raise ValueError("不认识的元素：%s" % el)
        self.atoms.append({"element": el, "x": float(x), "y": float(y),
                           "z": float(z), "charge": int(charge)})
        return len(self.atoms) - 1

    def add_bond(self, i, j, order=1, stereo=None):
        """stereo: None / "wedge"（朝观察者）/ "dash"（背离观察者）。"""
        i, j = int(i), int(j)
        if i == j:
            raise ValueError("不能给自己连键")
        if not (0 <= i < len(self.atoms) and 0 <= j < len(self.atoms)):
            raise IndexError("原子下标越界")
        order = int(order)
        if order not in (1, 2, 3):
            raise ValueError("键级只能是 1/2/3")
        for b in self.bonds:
            if (b["i"], b["j"]) in ((i, j), (j, i)):
                b["order"] = order
                # 已有键也要能补上立体标记：加原子时会自动连单键，
                # 用户随后选"楔形"再点这条键，走的就是这个分支。
                if stereo in ("wedge", "dash"):
                    b["stereo"] = stereo
                elif stereo is None:
                    b.pop("stereo", None)
                return b
        bond = {"i": i, "j": j, "order": order}
        if stereo in ("wedge", "dash"):
            bond["stereo"] = stereo
        self.bonds.append(bond)
        return bond

    def remove_bond(self, i, j):
        before = len(self.bonds)
        self.bonds = [b for b in self.bonds
                      if not ({b["i"], b["j"]} == {int(i), int(j)})]
        return before - len(self.bonds)

    def remove_atom(self, idx):
        """删原子并重排所有下标（键表跟着改），这是编辑器最容易出错的地方。"""
        idx = int(idx)
        if not (0 <= idx < len(self.atoms)):
            raise IndexError("原子下标越界")
        del self.atoms[idx]
        new_bonds = []
        for b in self.bonds:
            if b["i"] == idx or b["j"] == idx:
                continue
            ni = b["i"] - 1 if b["i"] > idx else b["i"]
            nj = b["j"] - 1 if b["j"] > idx else b["j"]
            new_bonds.append({"i": ni, "j": nj, "order": b["order"]})
        self.bonds = new_bonds
        return True

    def neighbors(self, idx):
        out = set()
        for b in self.bonds:
            if b["i"] == idx:
                out.add(b["j"])
            elif b["j"] == idx:
                out.add(b["i"])
        return sorted(out)

    # ---------- 派生量 ----------
    def formula(self):
        """Hill 系统：C 在前、H 其次、其余按字母序；下标为 1 时省略。"""
        counts = {}
        for a in self.atoms:
            counts[a["element"]] = counts.get(a["element"], 0) + 1
        order = []
        if "C" in counts:
            order.append("C")
            if "H" in counts:
                order.append("H")
            order += sorted(k for k in counts if k not in ("C", "H"))
        else:
            order = sorted(counts)
        return "".join(k + ("" if counts[k] == 1 else str(counts[k])) for k in order)

    def molecular_weight(self):
        return sum(ATOMIC_MASS[a["element"]] for a in self.atoms)

    def total_charge(self):
        return sum(int(a.get("charge", 0)) for a in self.atoms)

    def bond_length(self, i, j, use_3d=True):
        a, b = self.atoms[i], self.atoms[j]
        dz = (a["z"] - b["z"]) if use_3d else 0.0
        return math.sqrt((a["x"] - b["x"]) ** 2 + (a["y"] - b["y"]) ** 2 + dz ** 2)

    # ---------- MOL V2000 读写 ----------
    def to_molblock(self, program="jws2csv"):
        """输出 MOL V2000 文本（ChemDraw / Avogadro / Mercury 都能读）。"""
        lines = [self.name or "molecule",
                 "  %-8s         3D" % program[:8],
                 "generated by Crystal Data Toolkit"]
        lines.append("%3d%3d  0  0  0  0  0  0  0  0999 V2000"
                     % (len(self.atoms), len(self.bonds)))
        for a in self.atoms:
            lines.append("%10.4f%10.4f%10.4f %-3s 0  0  0  0  0  0  0  0  0  0  0  0"
                         % (a["x"], a["y"], a["z"], a["element"]))
        for b in self.bonds:
            lines.append("%3d%3d%3d  0  0  0  0"
                         % (b["i"] + 1, b["j"] + 1, b["order"]))
        charges = [(k + 1, self.atoms[k].get("charge", 0))
                   for k in range(len(self.atoms)) if self.atoms[k].get("charge", 0)]
        for idx, q in charges:
            code = {1: 3, -1: 5, 2: 2, -2: 6}.get(q, 0)
            if code:
                lines.append("M  CHG  1%4d%4d" % (idx, code))
        lines.append("M  END")
        return "\n".join(lines) + "\n"

    @classmethod
    def from_molblock(cls, text):
        """读 MOL V2000。解析失败要报清楚第几行，否则用户只会看到"打不开"。"""
        lines = str(text).replace("\r\n", "\n").replace("\r", "\n").split("\n")
        if len(lines) < 4:
            raise ValueError("MOL 文件太短")
        mol = cls(lines[0].strip())
        counts = lines[3]
        try:
            n_atoms = int(counts[0:3])
            n_bonds = int(counts[3:6])
        except ValueError:
            raise ValueError("第 4 行不是 V2000 计数行：%r" % counts[:20])
        for k in range(n_atoms):
            ln = lines[4 + k]
            try:
                x = float(ln[0:10]); y = float(ln[10:20]); z = float(ln[20:30])
                el = ln[31:34].strip()
            except (ValueError, IndexError):
                raise ValueError("第 %d 行原子坐标解析失败：%r" % (4 + k + 1, ln[:30]))
            if el not in ATOMIC_MASS:
                el = el.capitalize()
            if el not in ATOMIC_MASS:
                raise ValueError("第 %d 行元素不认识：%r" % (4 + k + 1, el))
            mol.add_atom(el, x, y, z)
        for k in range(n_bonds):
            ln = lines[4 + n_atoms + k]
            try:
                i = int(ln[0:3]) - 1; j = int(ln[3:6]) - 1; order = int(ln[6:9])
            except (ValueError, IndexError):
                raise ValueError("第 %d 行成键解析失败" % (4 + n_atoms + k + 1))
            mol.add_bond(i, j, max(1, min(3, order)))
        for ln in lines:
            if ln.startswith("M  CHG"):
                parts = ln.split()
                try:
                    count = int(parts[2])
                    for t in range(count):
                        idx = int(parts[3 + 2 * t]) - 1
                        code = int(parts[4 + 2 * t])
                        q = {3: 1, 5: -1, 2: 2, 6: -2}.get(code, 0)
                        if 0 <= idx < len(mol.atoms):
                            mol.atoms[idx]["charge"] = q
                except (ValueError, IndexError):
                    pass
        return mol

    def to_molfile(self, path):
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(self.to_molblock())
        return path

    @classmethod
    def from_molfile(cls, path):
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return cls.from_molblock(fh.read())

    # ---------- 2D 自动布局 ----------
    def has_2d(self):
        if len(self.atoms) < 2:
            return False
        xs = [a["x"] for a in self.atoms]
        ys = [a["y"] for a in self.atoms]
        return (max(xs) - min(xs)) + (max(ys) - min(ys)) > 0.4

    def _find_rings(self, max_size=9):
        """找环：用 DFS 找出所有长度 ≤ max_size 的简单环（每个环只保留一次）。

        力导向布局画环会歪，真正要好看必须"环按正多边形摆"，所以先得把环找出来。
        """
        n = len(self.atoms)
        adj = {i: self.neighbors(i) for i in range(n)}
        rings = []
        seen = set()

        def canon(cycle):
            k = len(cycle)
            best = None
            for seq in (cycle, list(reversed(cycle))):
                for shift in range(k):
                    key = tuple(seq[shift:] + seq[:shift])
                    if best is None or key < best:
                        best = key
            return best

        for start in range(n):
            stack = [(start, [start])]
            while stack:
                cur, path = stack.pop()
                for nb in adj[cur]:
                    if nb == path[0] and len(path) >= 3:
                        key = canon(path)
                        if key not in seen:
                            seen.add(key)
                            rings.append(list(path))
                    elif nb not in path and len(path) < max_size and nb > start:
                        stack.append((nb, path + [nb]))
        rings.sort(key=len)
        return rings

    def auto_layout_2d(self, seed=7):
        """2D 布局：环按正多边形、链按锯齿（zig-zag）。

        化学画图不是力导向问题，是**制图规范**问题：
        环要正多边形（键角自动等于内角），链要 120° 锯齿。
        第一版用力导向，画出来键长对但形状歪，支链还会穿过去。
        """
        n = len(self.atoms)
        if n == 0:
            return self
        ideal = 1.45
        pos = {}

        # 1) 环：正多边形
        rings = self._find_rings()
        used_rings = []
        origin_x = 0.0
        for ring in rings:
            if any(i in pos for i in ring):
                continue
            k = len(ring)
            radius = ideal / (2.0 * math.sin(math.pi / k))
            for idx, atom_idx in enumerate(ring):
                ang = math.pi / k + 2.0 * math.pi * idx / k
                pos[atom_idx] = [origin_x + radius * math.cos(ang),
                                 radius * math.sin(ang)]
            used_rings.append(ring)
            origin_x += 2.2 * radius + 1.2

        # 2) 剩下的原子：从已放置的连接点向外做锯齿生长
        def place_tree(root):
            if root in pos:
                return
            pos[root] = [origin_x, 0.0]
            queue = [(root, 0.0)]        # (原子, 从父节点过来的方向角)
            while queue:
                cur, ang_in = queue.pop(0)
                nbrs = [j for j in self.neighbors(cur) if j not in pos]
                for t, nb in enumerate(nbrs):
                    if len(nbrs) == 1:
                        ang = ang_in + math.radians(60.0)
                    else:
                        # 支链：从父方向左右各 60° 分开
                        ang = ang_in + math.radians(60.0) * (1 if t % 2 == 0 else -1)
                    pos[nb] = [pos[cur][0] + ideal * math.cos(ang),
                               pos[cur][1] + ideal * math.sin(ang)]
                    queue.append((nb, ang))

        for i in range(n):
            if i not in pos:
                place_tree(i)
                origin_x += 2.4 * ideal

        cx = sum(q[0] for q in pos.values()) / n
        cy = sum(q[1] for q in pos.values()) / n
        for i, a in enumerate(self.atoms):
            a["x"] = pos[i][0] - cx
            a["y"] = pos[i][1] - cy
            a["z"] = 0.0
        return self

def molecule_svg(mol, width_mm=90.0, height_mm=80.0, font_size=9.0,
                dark=False, show_charge=True, bond_width=1.2):
    """2D 结构式。**优先用 RDKit 的 MolDraw2D**（成熟实现）；
    只有 RDKit 不可用时才退回本文件里的自绘实现。
    """
    try:
        return rdkit_draw_svg(mol, width_mm=width_mm, height_mm=height_mm,
                              font_size=font_size, dark=dark)
    except Exception:      # noqa: BLE001
        pass
    """把分子画成 2D SVG（键级、杂原子标签、形式电荷）。

    约定与教科书一致：碳原子不写符号、氢原子不画（除非显式建了 H）；
    双键用两条平行线、三键用三条，末端原子保留一条主线保证不断开。
    """
    from charts import _svg_head, _text

    if not mol.atoms:
        raise ValueError("分子里没有原子")
    xs = [a["x"] for a in mol.atoms]
    ys = [a["y"] for a in mol.atoms]
    span_x = (max(xs) - min(xs)) or 1.0
    span_y = (max(ys) - min(ys)) or 1.0

    W, H = width_mm * 3.6, height_mm * 3.6
    pad = 26.0
    # 等比缩放：x/y 用同一个比例，否则苯环会被画布里长宽比拉成椭圆
    scale = min((W - 2 * pad) / span_x, (H - 2 * pad) / span_y)
    cx = (max(xs) + min(xs)) / 2.0
    cy = (max(ys) + min(ys)) / 2.0

    fg = "#111111" if not dark else "#f2f4f8"
    bg = "#ffffff" if not dark else "#12161d"

    def P(a):
        return (W / 2 + (a["x"] - cx) * scale, H / 2 - (a["y"] - cy) * scale)

    # 环上双键的副线要画在环内：用一个简单判据——朝分子质心的一侧。
    # 不这么做时苯环会有几条副线跑到环外，看着像断开的键。
    gx = sum(a["x"] for a in mol.atoms) / float(len(mol.atoms))
    gy = sum(a["y"] for a in mol.atoms) / float(len(mol.atoms))

    out = [_svg_head(width_mm, height_mm, font_size)]
    out.append('<rect width="100%%" height="100%%" fill="%s"/>' % bg)

    # 有标签的原子（非碳）要把键缩到标签圆边上，否则线会戳进元素符号里
    def _label_radius(atom):
        q = int(atom.get("charge", 0))
        if atom["element"] == "C" and q == 0:
            return 0.0
        n_ch = len(atom["element"]) + (abs(q) if q else 0)
        return 9.0 + 2.2 * max(0, n_ch - 1)

    # 键：先画，压在原子标签下面
    for b in mol.bonds:
        p1, p2 = P(mol.atoms[b["i"]]), P(mol.atoms[b["j"]])
        _r1 = _label_radius(mol.atoms[b["i"]])
        _r2 = _label_radius(mol.atoms[b["j"]])
        if _r1 or _r2:
            _dx, _dy = p2[0] - p1[0], p2[1] - p1[1]
            _dd = math.hypot(_dx, _dy) or 1e-6
            _ux, _uy = _dx / _dd, _dy / _dd
            p1 = (p1[0] + _ux * _r1, p1[1] + _uy * _r1)
            p2 = (p2[0] - _ux * _r2, p2[1] - _uy * _r2)
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        d = math.hypot(dx, dy) or 1e-6
        ux, uy = dx / d, dy / d
        nx, ny = -uy, ux
        off = 2.4
        order = int(b.get("order", 1))
        st = b.get("stereo")
        if order == 1 and st == "wedge":
            # 立体键：从窄端到宽端的实心三角，表示键朝观察者伸出
            w0 = 0.8
            w1 = 4.6
            quad = [(p1[0] + nx * w0, p1[1] + ny * w0),
                    (p2[0] + nx * w1, p2[1] + ny * w1),
                    (p2[0] - nx * w1, p2[1] - ny * w1),
                    (p1[0] - nx * w0, p1[1] - ny * w0)]
            out.append('<polygon points="%s" fill="%s"/>'
                       % (" ".join("%.2f,%.2f" % q for q in quad), fg))
            continue
        if order == 1 and st == "dash":
            # 虚线键：越靠宽端越宽的短横
            n_seg = 6
            for k in range(n_seg):
                t0 = k / float(n_seg)
                t1 = (k + 0.55) / float(n_seg)
                ww = 0.7 + 2.6 * t0
                ax = p1[0] + (p2[0] - p1[0]) * t0
                ay = p1[1] + (p2[1] - p1[1]) * t0
                bx = p1[0] + (p2[0] - p1[0]) * t1
                by = p1[1] + (p2[1] - p1[1]) * t1
                out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" '
                           'stroke-width="%.2f" stroke-linecap="round"/>'
                           % (ax - nx * ww, ay - ny * ww, bx - nx * ww, by - ny * ww,
                              fg, ww * 0.9))
            continue
        if order == 1:
            out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" '
                       'stroke-width="%.2f" stroke-linecap="round"/>'
                       % (p1[0], p1[1], p2[0], p2[1], fg, bond_width))
        else:
            out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" '
                       'stroke-width="%.2f" stroke-linecap="round"/>'
                       % (p1[0], p1[1], p2[0], p2[1], fg, bond_width * 0.9))
            # 法向指向质心（屏幕坐标里 y 向下，所以用画面坐标算）
            mx, my = (p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0
            cx_px = W / 2 + (gx - cx) * scale
            cy_px = H / 2 - (gy - cy) * scale
            if nx * (cx_px - mx) + ny * (cy_px - my) < 0:
                nx, ny = -nx, -ny

            for k in range(1, order):
                # 副线沿**法向**整体平移 s（法向是 (nx, ny)，两分量都要用上）；
                # 第一版只加了 ny*s，副线全跑偏，环上看着像缺边。
                s = off * (1 if k % 2 else -1) * ((k + 1) // 2)
                sh = 0.18          # 副线两端各缩 18%，避免戳到相邻原子上
                ax = p1[0] + ux * (d * sh) + nx * s
                ay = p1[1] + uy * (d * sh) + ny * s
                bx = p2[0] - ux * (d * sh) + nx * s
                by = p2[1] - uy * (d * sh) + ny * s
                out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" '
                           'stroke="%s" stroke-width="%.2f" stroke-linecap="round"/>'
                           % (ax, ay, bx, by, fg, bond_width * 0.75))

    # 原子标签：非碳一律写元素符号；碳只在其有形式电荷时写
    for k, a in enumerate(mol.atoms):
        el = a["element"]
        q = int(a.get("charge", 0))
        if el == "C" and q == 0:
            continue
        x, y = P(a)
        label = el
        if show_charge and q:
            label += "+" * q if q > 0 else "−" * abs(q)
        r = 9.0 + 2.2 * max(0, len(label) - 1)
        out.append('<circle cx="%.2f" cy="%.2f" r="%.1f" fill="%s"/>'
                   % (x, y, r, bg))
        out.append(_text(x, y + font_size * 0.36, label, font_size * 1.15,
                         "middle", fg, "600"))
    out.append("</svg>")
    return "\n".join(out)


def rdkit_draw_png(mol, path, width_mm=90.0, height_mm=80.0, dark=False, scale=3):
    """用 RDKit 的 Cairo 后端直接出 PNG（与 SVG 同一套排版，像素级一致）。"""
    from rdkit.Chem.Draw import rdMolDraw2D
    rd = _to_rdkit(mol)
    w = int(width_mm * 3.6 * scale)
    h = int(height_mm * 3.6 * scale)
    drawer = rdMolDraw2D.MolDraw2DCairo(w, h)
    opts = drawer.drawOptions()
    opts.bondLineWidth = 2
    opts.setBackgroundColour((0.07, 0.09, 0.11, 1.0) if dark else (1.0, 1.0, 1.0, 1.0))
    rdMolDraw2D.PrepareAndDrawMolecule(drawer, rd)
    drawer.FinishDrawing()
    data = drawer.GetDrawingText()
    with open(path, "wb") as fh:
        fh.write(data)
    return path


def molecule_png(mol, path, width_px=900, dark=False, supersample=2):
    """优先 RDKit Cairo；不可用时退回 SVG + 本地预览器。"""
    try:
        return rdkit_draw_png(mol, path, dark=dark, scale=3)
    except Exception:      # noqa: BLE001
        pass
    """用 SVG 预览器把 2D 分子落成 PNG（编辑器里预览/导出用）。"""
    import svgpreview
    svg = molecule_svg(mol, width_mm=90.0, height_mm=80.0, dark=dark)
    return svgpreview.render(svg, path, scale=supersample)


def _rotate3(p, yaw, pitch):
    x, y, z = p[0], p[1], p[2]
    cy, sy = math.cos(yaw), math.sin(yaw)
    x, z = x * cy + z * sy, -x * sy + z * cy
    cp, sp = math.cos(pitch), math.sin(pitch)
    y, z = y * cp - z * sp, y * sp + z * cp
    return x, y, z


def molecule_3d_svg(mol, width_mm=100.0, height_mm=90.0, font_size=9.0,
                    yaw=0.55, pitch=0.35, style="ball", dark=False,
                    ball_scale=1.0, show_h=True):
    """分子 3D 视图（球棍 / 空间填充）。

    与晶体结构图共用同一套思路：先绕 yaw/pitch 旋转、按透视缩放，
    再按深度排序（远→近）画，球用 SVG 的 radialGradient 做球面光照。
    `style`: ball（球棍）/ spacefill（空间填充）/ wire（线框）。
    """
    from charts import _svg_head

    atoms = [a for a in mol.atoms if show_h or a["element"] != "H"]
    if not atoms:
        raise ValueError("分子里没有可显示的原子")
    keep = {id(a) for a in atoms}
    index = {id(a): k for k, a in enumerate(atoms)}

    rot = [_rotate3((a["x"], a["y"], a["z"]), yaw, pitch) for a in atoms]
    xs = [q[0] for q in rot]
    ys = [q[1] for q in rot]
    zs = [q[2] for q in rot]
    cx, cy = (max(xs) + min(xs)) / 2.0, (max(ys) + min(ys)) / 2.0
    span = max(max(xs) - min(xs), max(ys) - min(ys), 1e-6)
    zmid = (max(zs) + min(zs)) / 2.0
    zspan = max(max(zs) - min(zs), 1e-6)

    W, H = width_mm * 3.6, height_mm * 3.6
    pad = 24.0
    scale = (min(W, H) - 2 * pad) / (span * 1.15)

    fg = "#111111" if not dark else "#f2f4f8"
    bg = "#ffffff" if not dark else "#12161d"

    def persp(z):
        # 近大远小；系数别太大，否则分子前后两半大小差得离谱
        return 1.0 / (1.0 + (z - zmid) / (3.0 * zspan + 1e-9))

    def P(i):
        x, y, z = rot[i]
        k = scale * persp(z)
        return (W / 2 + (x - cx) * k, H / 2 - (y - cy) * k, z)

    # 每种元素一个径向渐变（球面光照），靠 br 控制高光位置
    defs = []
    grad_id = {}
    for el in sorted({a["element"] for a in atoms}):
        r, g, b = element_color(el)
        gid = "g_" + re.sub(r"[^A-Za-z0-9]", "_", el)
        grad_id[el] = gid
        defs.append(
            '<radialGradient id="%s" cx="35%%" cy="30%%" r="72%%">'
            '<stop offset="0%%" stop-color="#%02x%02x%02x"/>'
            '<stop offset="55%%" stop-color="#%02x%02x%02x"/>'
            '<stop offset="100%%" stop-color="#%02x%02x%02x"/></radialGradient>'
            % (gid, min(255, int(r + (255 - r) * 0.55)),
               min(255, int(g + (255 - g) * 0.55)),
               min(255, int(b + (255 - b) * 0.55)), r, g, b,
               int(r * 0.45), int(g * 0.45), int(b * 0.45)));

    out = [_svg_head(width_mm, height_mm, font_size)]
    out.append('<defs>%s</defs>' % "".join(defs))
    out.append('<rect width="100%%" height="100%%" fill="%s"/>' % bg)

    # 半径：空间填充用范德华半径，球棍缩到 0.35
    rfactor = 1.0 if style == "spacefill" else (0.16 if style == "wire" else 0.35)

    # 键（先画，被球压住）
    if style != "spacefill":
        for b in mol.bonds:
            ai, aj = mol.atoms[b["i"]], mol.atoms[b["j"]]
            if id(ai) not in keep or id(aj) not in keep:
                continue
            i, j = index[id(ai)], index[id(aj)]
            p1, p2 = P(i), P(j)
            # 键画成"两端粗中间细"的四边形，看起来像圆柱
            dx, dy = p2[0] - p1[0], p2[1] - p1[1]
            d = math.hypot(dx, dy) or 1e-6
            nx, ny = -dy / d, dx / d
            w = max(0.8, 2.2 * (persp(p1[2]) + persp(p2[2])) / 2.0 * ball_scale)
            out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" '
                       'stroke-width="%.2f" stroke-linecap="round" opacity="0.9"/>'
                       % (p1[0], p1[1], p2[0], p2[1], fg, w * 1.6))

    order = sorted(range(len(atoms)), key=lambda k: P(k)[2])   # 远 → 近
    for k in order:
        a = atoms[k]
        x, y, z = P(k)
        rad = max(1.0, element_radius(a["element"]) * rfactor * scale * persp(z) * 2.0
                   * ball_scale)
        out.append('<circle cx="%.2f" cy="%.2f" r="%.2f" fill="url(#%s)" '
                   'stroke="#00000022" stroke-width="0.4"/>'
                   % (x, y, rad, grad_id[a["element"]]))
    out.append("</svg>")
    return "\n".join(out)

# ---------------------------------------------------------------- RDKit 2D 绘制
def _to_rdkit(mol):
    """把我们的 Molecule 转成 RDKit 分子（带二维坐标与立体键方向）。"""
    from rdkit import Chem
    from rdkit.Geometry import Point3D

    rw = Chem.RWMol()
    idx_map = []
    for a in mol.atoms:
        atom = Chem.Atom(a["element"])
        atom.SetFormalCharge(int(a.get("charge", 0)))
        idx_map.append(rw.AddAtom(atom))
    kinds = {1: Chem.BondType.SINGLE, 2: Chem.BondType.DOUBLE,
             3: Chem.BondType.TRIPLE}
    dirs = {"wedge": Chem.BondDir.BEGINWEDGE, "dash": Chem.BondDir.BEGINDASH}
    for b in mol.bonds:
        i, j = idx_map[b["i"]], idx_map[b["j"]]
        rw.AddBond(i, j, kinds[int(b.get("order", 1))])
        st = b.get("stereo")
        if st in dirs:
            bond = rw.GetBondBetweenAtoms(i, j)
            bond.SetBondDir(dirs[st])
    m = rw.GetMol()
    conf = Chem.Conformer(m.GetNumAtoms())
    for k, a in enumerate(mol.atoms):
        conf.SetAtomPosition(k, Point3D(a["x"], a["y"], 0.0))
    m.AddConformer(conf)
    try:
        Chem.SanitizeMol(m)
    except Exception:      # noqa: BLE001
        pass
    return m


def rdkit_draw_svg(mol, width_mm=90.0, height_mm=80.0, font_size=9.0, dark=False):
    """用 RDKit 的 MolDraw2D 出 2D 结构式（成熟实现，立体化学/电荷/芳环都规范）。"""
    from rdkit.Chem.Draw import rdMolDraw2D

    rd = _to_rdkit(mol)
    if rd.GetNumAtoms() == 0:
        raise ValueError("分子里没有原子")
    w = int(width_mm * 3.6 * 2)
    h = int(height_mm * 3.6 * 2)
    drawer = rdMolDraw2D.MolDraw2DSVG(w, h)
    opts = drawer.drawOptions()
    opts.bondLineWidth = 2
    if dark:
        opts.setBackgroundColour((0.07, 0.09, 0.11, 1.0))
    else:
        opts.setBackgroundColour((1.0, 1.0, 1.0, 1.0))
    rdMolDraw2D.PrepareAndDrawMolecule(drawer, rd)
    drawer.FinishDrawing()
    svg = drawer.GetDrawingText()
    # RDKit 输出的是单引号属性 + xml 声明，统一成浏览器/我们的预览器都能吃的形式
    # RDKit 的 SVG 自带 xmlns 声明（在第二行），不要再注入一次，否则属性重复、
    # 严格 XML 解析器会直接报 duplicate attribute。
    svg = svg.replace("<?xml version='1.0' encoding='iso-8859-1'?>", "").strip()
    return svg
