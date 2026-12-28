"""Three-layer octahedral slabs in tetragonal n=3 Aurivillius parents."""
from __future__ import annotations

from itertools import product
import math
import numpy as np

from .coordination import hull
from .tilt_symmetry import LABELS, register, decompose


_X = ("x3p", "x1m", "x2p")
_IMAGES = np.array(list(product((-1, 0, 1), repeat=3)))
_BLOCKS = (0., .5)


def _octahedra(reg, params):
    center, ligand = params.get("center", "Ti"), params.get("ligand", "O")
    elements = np.array([a["element"] for a in reg.atoms])
    metal, oxygen = np.flatnonzero(elements == center), np.flatnonzero(elements == ligand)
    if len(metal) != 12 or not len(oxygen) or center == ligand:
        raise ValueError("本图需要母相中有两个三层八面体块。请核对中心和配位元素，示例分别为 Ti、O。")
    cutoff = params.get("cutoff", 2.6)
    if 2 * cutoff >= min(np.linalg.norm(reg.basis, axis=1)):
        raise ValueError("配位半径过大，已达到公共晶胞最短边的一半，请缩小半径。")
    shell = []
    for i in metal.tolist():
        z = reg.frac[i, 2]
        block = round(2*z)*.5
        dz = z - block
        level = 0 if abs(dz) < 1e-6 else (1 if dz > 0 else -1)
        if abs(dz) >= .2:
            raise ValueError("中心原子不在三层块内，请核对母相 c 轴和原点。")
        v = reg.frac[oxygen] - reg.frac[i]
        shift = -np.rint(v).astype(int)
        r = (v+shift) @ reg.basis
        keep = np.linalg.norm(r, axis=1) <= cutoff
        if int(keep.sum()) != 6:
            raise ValueError(f"{reg.atoms[i]['label']} 在 {cutoff:g} Å 内有 {int(keep.sum())} 个配位原子，"
                             "需要 6 个。请调整半径并检查配位元素。")
        coords = r[keep]
        poly = hull(coords)
        if not poly or len(poly["faces"]) != 8 or any(len(f) != 3 for f in poly["faces"]):
            raise ValueError("配位壳层未形成八面体，请核对母相位点和配位半径。")
        shell.append(dict(i=i, block=block % 1, level=level, indices=oxygen[keep].tolist(),
                          images=shift[keep].tolist(), vertices=coords.tolist(), faces=poly["faces"]))
    for b in _BLOCKS:
        counts = [sum(t["block"] == b and t["level"] == j for t in shell) for j in (-1, 0, 1)]
        if counts != [2, 2, 2]:
            raise ValueError("未识别出两个完整三层块。母相需在 z = 0、½ 各有一层中心八面体。")
    return shell


def _rotation(octet, vectors):
    # Constrained proper-rotation fit to the six centre-relative bonds.
    p = np.asarray(octet["vertices"])
    q = p + vectors[octet["indices"]] - vectors[octet["i"]]
    u, _, vt = np.linalg.svd(p.T @ q)
    rot = (u @ np.diag((1., 1., np.linalg.det(u @ vt))) @ vt).T
    sine = np.array([rot[2, 1]-rot[1, 2], rot[0, 2]-rot[2, 0], rot[1, 0]-rot[0, 1]]) * .5
    sine_norm = np.linalg.norm(sine)
    degrees = math.degrees(math.atan2(sine_norm, (np.trace(rot)-1)*.5))
    axis_angle = sine * degrees/sine_norm if sine_norm > 1e-12 else np.zeros(3)
    return dict(center=octet["i"], block=octet["block"], level=octet["level"],
                rotation_deg=axis_angle.tolist(), rms=float(np.linalg.norm(p @ rot.T - q)/math.sqrt(6)))


def _choose(request, modes):
    def active(key):
        return modes[key]["As"] > 1e-6
    if request == "auto":
        if all(map(active, _X)):
            return _X
        if active("m1p"):
            return ("m1p",)
        request = max(_X, key=lambda k: modes[k]["As"])
    selected = _X if request == "triplet" else (request,)
    for key in selected:
        if not active(key):
            raise ValueError(f"{LABELS[key]} 投影为零或低于 10⁻⁶ Å，无法从数据确定方向。请核对母相或选择其他模式。")
    return selected


def _copies(reg, origin, indices):
    for i in indices:
        plane = abs(reg.frac[i, 2] + _IMAGES[:, 2] - origin[2]) < .2
        for shift in _IMAGES[plane]:
            yield i, (reg.frac[i] + shift - origin) @ reg.basis


def _slab(reg, shell, block, axis, key, arrows, *, all_layers=False):
    group = {o["i"]: o for o in shell if o["block"] == block}
    i0 = min((i for i, o in group.items() if not o["level"]),
             key=lambda i: tuple(reg.frac[i]))
    origin = reg.frac[i0]
    top = axis == "top"
    a = reg.info["parent_cell"][0]
    glyphs, points = [], []
    if top:
        # An exterior layer in front would completely hide an inner rotation.
        layer = 1 if key == "x1m" else 0
        for i, r in _copies(reg, origin, group):
            if (all_layers or group[i]["level"] == layer) and np.linalg.norm(r[:2]) < 1.01*a:
                points.append(dict(center=i, position=r.tolist()))
        cut = "triple" if all_layers else ("outer" if layer else "inner")
    else:
        cut = "triple"
        if axis == "axial":
            for i, r in _copies(reg, origin, group):
                if abs(r[0]) < 1.01*a and abs(r[1]) < 1e-6:
                    points.append(dict(center=i, position=r.tolist()))
            for i, r in _copies(reg, origin, arrows):
                if abs(r[0]) < a and -.51*a < r[1] < 0 and abs(r[2]) < .095*reg.basis[2, 2]:
                    glyphs.append(dict(site=i, position=r.tolist()))
            if len(glyphs) != 4:
                raise ValueError("三层块中未找到预期的层内位移位点，请检查箭头元素，示例为 Bi。")
        else:
            # Horizontal [110] or [1 -1 0]. Only one repeat in depth.
            factor = 1 if axis == "diag" else -1
            for i, r in _copies(reg, origin, group):
                x, y = (r[0]+factor*r[1])/a, (r[0]-factor*r[1])/a
                if abs(x) < 1.01 and -.1 < y < 1.1:
                    points.append(dict(center=i, position=r.tolist()))
    expected = (15 if all_layers else 5) if top else 9
    if len(points) != expected:
        raise ValueError("未找到规则的角共享八面体层。请核对中心原子与母相原点。")
    return dict(axis=axis, block=block, cut=cut, points=points, arrows=glyphs)


def _panels(reg, shell, modes, selected, params, warnings):
    panels = []
    all_layers = params.get("all_layers", False)
    for key in selected:
        mode = modes[key]
        scale_type = params.get("scale", "observed")
        multiplier = 1 if scale_type == "observed" else params.get("amplitude", .5)/mode[scale_type]
        vectors = np.asarray(mode["vectors"]) * multiplier
        if np.max(np.linalg.norm(vectors, axis=1)) > .95:
            raise ValueError("模拟振幅使位移超过 0.95 Å，请减小振幅或选择实测投影。")
        plotted = dict(key=key, multiplier=multiplier, plotted_As=mode["As"]*multiplier)
        if key == "m1p":
            arrow_element = params.get("arrow_element", "Bi")
            arrows = [i for i,a in enumerate(reg.atoms) if a["element"] == arrow_element]
            gain = params.get("arrow_gain", 10.)
            for block in _BLOCKS:
                side = _slab(reg, shell, block, "axial", key, arrows)
                polarities = []
                for g in side["arrows"]:
                    u = vectors[g["site"]]
                    if abs(u[2]) < 1e-7 or np.linalg.norm(u[:2]) > 1e-7:
                        raise ValueError("所选原子没有明确的 M₁⁺ 轴向位移。请核对箭头元素或改选 X 模式。")
                    g["vector"] = u.tolist()
                    polarities.append(g["position"][2]*u[2])
                orientation = ("in" if max(polarities)<0 else "out" if min(polarities)>0 else "mixed")
                panels.append(dict(**plotted, side=side, top=_slab(reg, shell, block, "top", key, (),
                                                                  all_layers=all_layers),
                                   arrow_element=arrow_element, gain=gain, orientation=orientation))
            if max(abs(g["vector"][2])*gain for p in panels for g in p["side"]["arrows"]) > 1.95:
                raise ValueError("位移箭头会越过相邻层，请减小箭头倍率或模拟振幅。")
            if min(abs(g["vector"][2])*gain for p in panels for g in p["side"]["arrows"]) < .35:
                raise ValueError("位移箭头过短，请提高箭头倍率或使用指定模拟振幅。")
        else:
            axis = "diag" if mode["arms"][0]["As"] >= mode["arms"][1]["As"] else "cross"
            def strength(b):
                return max(np.linalg.norm(o["rotation_deg"]) for o in mode["octahedra"]
                           if o["block"] == b and (key == "x3p" or bool(o["level"]) == (key == "x1m")))
            choice = params.get("block", "auto")
            block = max(_BLOCKS, key=strength) if choice == "auto" else float(choice)
            if strength(block) < 1e-5:
                warnings.append(f"{LABELS[key]} 在指定层未检出刚体转动，图中保留该对称性的实际位移。")
            panels.append(dict(**plotted, side=_slab(reg, shell, block, axis, key, ()),
                               top=_slab(reg, shell, block, "top", key, (), all_layers=all_layers)))
    return panels


def analyze(parent, daughter, params):
    reg = register(parent, daughter, params)
    modes = decompose(reg)
    selected = _choose(params.get("mode", "auto"), modes)
    shell = _octahedra(reg, params)
    for key in _X:
        modes[key]["octahedra"] = [_rotation(s, np.asarray(modes[key]["vectors"])) for s in shell]
    warnings = ["振幅为母相正交基下同一不可约表示的总投影。已剔除均匀晶格形变，未拟合声学平移或传播标准不确定度。"]
    panels = _panels(reg, shell, modes, selected, params, warnings)
    if params.get("scale", "observed") != "observed":
        warnings.append("图中按指定振幅缩放。表格保留原始投影，箭头另按图示倍率绘制。")
    if "m1p" in selected:
        warnings.append("箭头仅显示层内所选原子的 M₁⁺ 分量，背景为母相叠加实测 X₂⁺。")
    else:
        warnings.append("每幅图独立叠加一种对称性。侧视图含三层，俯视图显示指定层。")
    if params.get("all_layers"):
        warnings.append("俯视图含全部三层。中层可能受遮挡，取消“俯视全部三层”可查看活动层。")
    rows = []
    for i, mapping in enumerate(reg.mapping):
        r = dict(编号=i+1, 母相位点=mapping["parent"], 子相位点=mapping["child"],
                 母相操作=mapping["parent_op"], 子相操作=mapping["child_op"], 母相陪集=mapping["coset"],
                 子相平移=", ".join(map(str, mapping["image"])))
        for k, v in [("总位移", reg.vectors[i])] + [(LABELS[q], modes[q]["vectors"][i]) for q in selected]:
            r.update({f"{k} Δ{letter} (Å)": float(x) for letter, x in zip("xyz", v)})
        rows.append(r)
    text = " · ".join(f"{LABELS[k]} {modes[k]['As']:.5f}" for k in selected)
    origin = ", ".join(f"{v:g}" for v in reg.info["origin"])
    return dict(axis="I4/mmm · 八面体倾转与位移模式",
                summary=f"匹配 {len(rows)} 个位置 · 原点 ({origin}) · As (Å) · {text}",
                rows=rows, warnings=warnings, modes=modes, selected=list(selected), panels=panels,
                registration=reg.info, common_fractional=reg.frac.tolist(), mapping=reg.mapping,
                octahedra=shell, vectors=reg.vectors.tolist())
