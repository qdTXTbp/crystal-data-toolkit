"""Traceable coreCIF displacement tables, ellipsoids and coordination shells.

This module never opens paths supplied by a project. Geometry, tensors and
site/image identifiers are saved together and can be rendered without a CIF.
"""
from __future__ import annotations

from itertools import combinations, product
import math
import re

import numpy as np

import structurelib as sl
from . import crystal_adp_tensor as tensors
from . import ivton


OPERATIONS = ("adp_table", "adp_ellipsoids", "coordination_ivton")
# Radius of a 3-D normal probability ellipsoid, sqrt(chi2.ppf(p, df=3)).
FACTORS = {50: 1.5381722544550522, 99: 3.3682141752187276}
_ZERO = (0, 0, 0)


def example_cif() -> bytes:
    """Simple synthetic P1 teaching model. No measured data or phase assignment."""
    labels = [
        ("Mg1", "Mg", 3, 5, 5), ("Si1", "Si", 9, 5, 5), ("Na1", "Na", 6, 1.9, 2),
        ("O1", "O", 1, 5, 5), ("O2", "O", 5, 5, 5),
        ("O3", "O", 3, 3, 5), ("O4", "O", 3, 7, 5),
        ("O5", "O", 3, 5, 3), ("O6", "O", 3, 5, 7),
        ("O7", "O", 9.93, 5.93, 5.93), ("O8", "O", 9.93, 4.07, 4.07),
        ("O9", "O", 8.07, 5.93, 4.07), ("O10", "O", 8.07, 4.07, 5.93),
    ]
    header = """data_synthetic_adp_demo
_chemical_name_common 'Synthetic coordination shells for teaching only'
_cell_length_a 12
_cell_length_b 10
_cell_length_c 10
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
_space_group_IT_number 1
_space_group_name_H-M_alt 'P 1'
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
"""
    positions = "".join(f"{name} {element} {x/12:.16g} {y/10:.16g} {z/10:.16g}\n"
                        for name, element, x, y, z in labels)
    tags = "loop_\n_atom_site_aniso_label\n" + "".join(
        "_atom_site_aniso_U_" + code + "\n" for code in tensors._COMPONENTS)
    examples = {
        "Mg": "0.0100(2) 0.0225(3) 0.0400(4) 0.0000(1) 0.0000(1) 0.0000(1)",
        "Si": "0.0170(2) 0.0090(2) 0.0150(3) 0.0030(1) 0.0010(1) -0.0004(1)",
        "Na": "0.0310(6) 0.0160(4) 0.0240(4) 0.0040(3) 0.0030(3) -0.0020(3)",
        "O": "0.0120(3) 0.0140(3) 0.0210(4) -0.0020(2) 0.0030(2) 0.0040(3)",
    }
    adp = "".join(f"{name} {examples[el]}\n" for name, el, *_ in labels)
    return (header + positions + tags + adp).encode("ascii")


def _labels(value, st):
    available = {s["label"] for s in st["sites"]}
    if value in (None, ""):
        return [st["sites"][0]["label"]]
    if isinstance(value, str):
        value = [value] if value in available else re.split("[,，]", value)
    if not isinstance(value, list) or not 1 <= len(value) <= 32:
        raise ValueError("请选 1–32 个中心位点，多个标签用逗号分隔。")
    result = []
    for label in value:
        if not isinstance(label, str) or label.strip() not in available:
            hint = "、".join(s["label"] for s in st["sites"][:6])
            raise ValueError(f"中心位点未找到，请按 CIF 原标签输入，例如 {hint}。")
        if label.strip() in result:
            raise ValueError("中心位点重复，请每个位点只填一次。")
        result.append(label.strip())
    return result


def _indices(value):
    if isinstance(value, str) and value.strip():
        parts = re.split(r"[,，\s]+", value.strip())
        if not all(v.isascii() and v.isdigit() and len(v) <= 3 for v in parts):
            raise ValueError("请填写邻位编号，多个编号用逗号分隔。")
        value = [int(v) for v in parts]
    if value is None or value == "":
        return None
    if (not isinstance(value, list) or not 1 <= len(value) <= 200
            or not all(type(v) is int and 1 <= v <= 200 for v in value)
            or len(value) != len(set(value))):
        raise ValueError("请按当前候选列表选择不同的邻位编号，从 1 开始。")
    return sorted(value)


def _settings(operation, st, options):
    from . import crystal_camera as camera
    from .lattice import numeric
    labels = _labels(options.get("center"), st)
    radius = numeric(options.get("radius", 2.6), "配位截断半径")
    if not 0 < radius <= 12:
        raise ValueError("配位截断半径须大于 0 且不超过 12 Å。")
    element = options.get("element", "")
    if not isinstance(element, str) or element.strip().capitalize() not in {
            "", *(s["element"] for s in st["sites"])}:
        raise ValueError("配位元素不在该晶胞内。请填写元素符号，或留空查看全部邻位。")
    params = dict(center=",".join(labels), radius=radius, element=element.strip().capitalize())
    if any("," in label or "，" in label for label in labels):
        params["center"] = labels
    neighbors = _indices(options.get("neighbors"))
    if operation == "coordination_ivton":
        params.update(ivton.bond_options(options))
    else:
        probability = options.get("probability", 50)
        if type(probability) not in (float, int) or probability not in FACTORS:
            raise ValueError("请将椭球概率设为 50% 或 99%。")
        scope = options.get("scope", "local")
        if scope not in ("local", "cell"):
            raise ValueError("请选择局部配位或整体晶胞。")
        polyhedra = options.get("polyhedra", True)
        if type(polyhedra) is not bool:
            raise ValueError("请明确是否叠加配位多面体。")
        direction = camera.label(camera.direction(options.get("direction", "001")))
        default = {} if "direction" in options else dict(yaw=28., pitch=-19.)
        pose = camera.validate(options.get("camera", default))
        params.update(probability=int(probability), scope=scope, polyhedra=polyhedra,
                      direction=direction, camera=pose)
    if neighbors is not None:
        if len(labels) != 1 or params.get("scope") == "cell":
            raise ValueError("手选邻位请使用单个中心和局部配位视图。")
        params["neighbors"] = neighbors
    return labels, params


def _frac(atom):
    return np.array([atom[k] for k in ("fx", "fy", "fz")])


def _centers(st, atoms, labels, scope):
    result = []
    for label in labels:
        target = _frac(next(s for s in st["sites"] if s["label"] == label))
        selected = []
        for index, atom in enumerate(atoms):
            if atom["label"] != label:
                continue
            delta = _frac(atom) - target
            if scope == "cell" or np.max(np.abs(delta - np.rint(delta))) <= 1e-4:
                selected.append(index)
        if not selected:
            raise ValueError(f"找不到 {label} 的原始位置，请检查对称操作中是否含恒等操作。")
        result.extend(selected)
    if len(result) > 128:
        raise ValueError("等价中心超过 128 个，请减少所选中心，或改用局部配位视图。")
    return result


def _candidates(matrix, atoms, index, params, budget):
    """Bounding inequalities use inverse-basis norms even for a skew cell."""
    radius = params["radius"]
    limits = radius * np.linalg.norm(np.linalg.inv(matrix), axis=0) + 1e-9
    if not np.isfinite(limits).all() or np.any(limits > 100):
        raise ValueError("周期像范围过大，请核对晶胞，或减小配位半径。")
    center = atoms[index]
    origin = _frac(center)
    candidates = []
    for other, atom in enumerate(atoms):
        delta = _frac(atom) - origin
        if other != index and np.linalg.norm((delta - np.rint(delta)) @ matrix) < 1e-6:
            raise ValueError(f"{center['label']} 与 {atom['label']} 占据同一位置，请先处理混合占位。")
        if params["element"] and atom["element"] != params["element"]:
            continue
        bounds = [range(math.ceil(-lim - v), math.floor(lim - v) + 1)
                  for v, lim in zip(delta, limits)]
        budget[0] -= math.prod(map(len, bounds))
        if budget[0] < 0:
            raise ValueError("周期检索过大，请减少中心、指定邻位元素或减小半径。")
        for shift in product(*bounds):
            if other == index and shift == _ZERO:
                continue
            vector = (delta + shift) @ matrix
            distance = float(np.linalg.norm(vector))
            if distance > radius + 1e-9:
                continue
            if distance < 1e-6:
                raise ValueError("配位层含重合位点，请先处理混合占位。")
            candidates.append(dict(center=center["label"], center_op=center["symmetry_op"],
                                   label=atom["label"], atom=other, source_site=atom["source_site"],
                                   symmetry_op=atom["symmetry_op"], element=atom["element"],
                                   shift=list(shift), vector=vector.tolist(), distance=distance))
            if len(candidates) > 200:
                raise ValueError("候选邻位超过 200 个，请先指定邻位元素或减小半径。")
    candidates.sort(key=lambda c: (round(c["distance"], 9), c["label"], c["symmetry_op"], c["shift"]))
    chosen = params.get("neighbors")
    if chosen and chosen[-1] > len(candidates):
        raise ValueError(f"{center['label']} 当前只有 {len(candidates)} 个候选邻位，请重新选择。")
    for number, item in enumerate(candidates, 1):
        item.update(number=number, selected=chosen is None or number in chosen)
    return candidates


def _check_shell(center, selected, atoms, sites):
    for site in [center] + [atoms[row["atom"]] for row in selected]:
        entry = sites[site["label"]]
        if (site["occ"] != 1 or entry.get("_atom_site_occupancy") in ("?", ".") or
                entry.get("_atom_site_disorder_group", ".") not in ("0", ".")):
            raise ValueError(f"{site['label']} 的占位不完整、未知或有无序，请先选定可信的独立配位层。")
    for a, b in combinations(selected, 2):
        if math.dist(a["vector"], b["vector"]) < 1e-6:
            raise ValueError(f"邻位 {a['label']} 与 {b['label']} 重合，请先处理混合占位。")


def _coordination(st, atoms, shells, params, warnings):
    def presented(value):
        # Keep unrounded values in details. Do not publish roundoff as a
        # measured nonzero eccentricity in an ideal octahedron.
        return 0. if value is not None and abs(value) < 1e-13 else value

    rows = []
    details = []
    settings = ivton.bond_options(params)
    if "r0" in settings and len({atoms[i]["element"] for i, _ in shells}) != 1:
        raise ValueError("手动键价参数只能用于同一中心元素，请按离子对分别计算。")
    for index, selection in shells:
        center = atoms[index]
        label = center["label"]
        values = ivton.parameters(center["element"], [c["element"] for c in selection],
                                  [c["vector"] for c in selection], settings,
                                  lambda note: warnings.append(f"{label} · {note}"))
        shape = values["shape"] or {}
        rows.append({"位点": label, "配位数": values["cn"], "平均键长 (Å)": values["mean"],
                     "键价和 (v.u.)": values["bvs"], "体积 (Å³)": values["volume"],
                     "体积畸变": presented(shape.get("vd")), "非球形度": presented(shape.get("asp")),
                     "偏心率": presented(shape.get("ecc"))})
        details.append(dict(label=label, source_site=center["source_site"], **values))
    if settings.get("bvs_preset"):
        warnings.append("按选定的 Mg²⁺、Na⁺、S⁶⁺ 与 O²⁻ 参数计算。请核对实际氧化态。")
    warnings.append("配位层由半径、元素和所选周期像定义，请核对键合关系。三项形状指标均为无量纲比值。")
    return dict(rows=rows, coordination=details, cell=list(st["cell"]),
                table_groups=[[0, 1, 2, 3, 4], [0, 5, 6, 7]],
                method="IVTON 定义 · 最小径向离差球心、样本标准差、同半径理想参照体",
                summary=f"{len(rows)} 个中心 · 近邻距离 ≤ {params['radius']:g} Å · 凸包体积与配位畸变")


def _view(matrix, params):
    from . import crystal_camera
    uvw = crystal_camera.direction(params["direction"])
    z = np.asarray(uvw) @ matrix
    z /= np.linalg.norm(z)
    up = matrix[1] if not any(uvw[:2]) else matrix[2]
    x = np.cross(up, z)
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    rotate = crystal_camera.rotation(params["camera"])
    return np.array([rotate(v) for v in np.array([x, y, z]).T]).T


def _symmetry(st, matrix):
    direct = matrix.T
    inverse = np.linalg.inv(direct)
    rotations = []
    for rotation, translation in st["ops"]:
        if not all(math.isfinite(v) and abs(v) < 1e6 for v in translation):
            raise ValueError("对称操作中有无效的平移量。")
        cart = direct @ np.asarray(rotation) @ inverse
        if not np.allclose(cart.T @ cart, np.eye(3), rtol=1e-5, atol=1e-5):
            raise ValueError("晶胞度量与对称操作不一致，请核对空间群设置和晶胞夹角。")
        rotations.append(cart)
    return rotations


def _special_positions(st, adp, rotations, warnings):
    for site, tensor in zip(st["sites"], adp["records"]):
        if tensor["state"] != "valid":
            continue
        u = np.asarray(tensor["u_cart"])
        point = _frac(site)
        for (op, shift), rot in zip(st["ops"], rotations):
            diff = np.asarray(op) @ point + shift - point
            if np.max(np.abs(diff - np.rint(diff))) > 1e-4:
                continue
            if not np.allclose(rot @ u @ rot.T, u, rtol=2e-3, atol=2e-5):
                tensor["state"] = "site_symmetry_conflict"
                warnings.append(f"{site['label']} 的位移张量与特殊位置对称性不一致，已保留原值并跳过椭球。")
                break


def _scene(st, matrix, atoms, shells, params, adp, rotations, warnings):
    from .coordination import hull
    probability = params["probability"]
    factor = FACTORS[probability]
    cell = params["scope"] == "cell"
    objects = []
    links = []
    solids = []
    lookup = {}

    def insert(index, shift=_ZERO):
        key = (index, tuple(shift))
        if key in lookup:
            return lookup[key]
        if len(objects) >= 1500:
            raise ValueError("显示位置超过 1500 个，请改为局部视图或减少配位中心。")
        atom = atoms[index]
        record = adp["records"][atom["source_site"]-1]
        pos = (_frac(atom) + shift) @ matrix
        item = dict(label=atom["label"], element=atom["element"], position=pos.tolist(),
                    source_site=atom["source_site"], symmetry_op=atom["symmetry_op"],
                    shift=list(shift), kind="position", radii=None, u_cart=None, axes=None)
        if record["state"] == "valid":
            rotation = rotations[atom["symmetry_op"]-1]
            u = rotation @ np.asarray(record["u_cart"]) @ rotation.T
            eig, axes = np.linalg.eigh(u)
            if np.linalg.det(axes) < 0:
                axes[:, 0] *= -1
            item.update(kind="anisotropic", u_cart=u.tolist(), axes=axes.tolist(),
                        radii=(factor * np.sqrt(eig)).tolist())
        elif record["state"] == "isotropic":
            u = record["u_iso"]
            item.update(kind="isotropic", u_cart=(u * np.eye(3)).tolist(), axes=np.eye(3).tolist(),
                        radii=[factor * math.sqrt(u)] * 3)
        lookup[key] = len(objects)
        objects.append(item)
        return lookup[key]

    if cell:
        for i in range(len(atoms)):
            insert(i)
    centers = []
    for index, selection in shells:
        center = insert(index)
        centers.append(center)
        ids = [insert(row["atom"], row["shift"]) for row in selection]
        links.extend([center, other] for other in ids)
        if params["polyhedra"]:
            shell = hull([row["vector"] for row in selection])
            if shell:
                faces = [[ids[j] for j in face] for face in shell["faces"]]
                solids.append(dict(center=center, faces=faces, volume=float(shell["volume"])))
            else:
                warnings.append(f"{atoms[index]['label']} 无法围成配位多面体，请选择 4–16 个非共面邻位。")
    counts = {kind: sum(o["kind"] == kind for o in objects)
              for kind in ("anisotropic", "isotropic", "position")}
    if not counts["anisotropic"]:
        raise ValueError("当前视图没有可绘制的正定各向异性位移张量。请查看参数表或更换中心。")
    if counts["position"]:
        warnings.append("十字仅标示缺少有效位移参数的位置，不代表原子大小或概率。")
    if counts["isotropic"]:
        warnings.append("明示 Uiso/Biso 的位点按同一概率画等方球，未赋予方向。")
    if cell and any(any(o["shift"]) for o in objects):
        warnings.append("为补全跨边界配位，晶胞外另绘相邻周期像。")
    if params["camera"]["zoom"] > 1:
        warnings.append("当前视图已放大，边缘位点可能不在画面内。缩放设为 1 可查看全图。")
    view = dict(atoms=objects, bonds=links, polyhedra=solids, centers=centers, counts=counts,
                basis=matrix.tolist(), rotation=_view(matrix, params).tolist(),
                zoom=params["camera"]["zoom"], probability=probability, factor=factor,
                scope=params["scope"], direction=params["direction"])
    rows = []
    for item in objects:
        short, medium, long = item["radii"] or (None, None, None)
        rows.append({"位点": item["label"], "对称操作": item["symmetry_op"],
                     "周期平移": " ".join(map(str, item["shift"])),
                     "类型": {"isotropic": "各向同性", "anisotropic": "各向异性", "position": "仅位置"}[item["kind"]],
                     "短半轴 (Å)": short, "中半轴 (Å)": medium, "长半轴 (Å)": long})
    return dict(rows=rows, adp_scene=view, adp=adp,
                method="Ucart = A N U N Aᵀ · 三维正态分布等概率面 · 正交投影",
                summary=f"{probability}% 概率 · {counts['anisotropic']} 个位移椭球 · {len(solids)} 个多面体")


def analyze(content: bytes, operation: str, options: dict):
    """Return canonical, replayable parameters and an immutable result snapshot."""
    if operation not in OPERATIONS or not isinstance(options, dict):
        raise ValueError("请选择位移参数表、概率椭球图或配位多面体参数。")
    st, matrix, block, sites, warnings = tensors.structure(content)
    if operation != "coordination_ivton":
        adp, table = tensors.tensor_table(st, matrix, block, sites, warnings)
        rotations = _symmetry(st, matrix)
        _special_positions(st, adp, rotations, warnings)
        if operation == "adp_table":
            count = sum(r["state"] == "valid" for r in adp["records"])
            return {}, dict(rows=table, adp=adp, warnings=list(dict.fromkeys(warnings)),
                            table_groups=[[0, 1, 2, 3], [0, 4, 5, 6]],
                            method="IUCr coreCIF Uᵢⱼ (Å²) · 原晶胞基底，括号为末位标准不确定度",
                            summary=f"{len(table)} 个位点 · {count} 个可绘制张量 · Uᵢⱼ (Å²)")
    else:
        _symmetry(st, matrix)
    if any(code.startswith("bad_symop:") for code in st["warnings"]):
        raise ValueError("CIF 含无法解析的对称操作，请修正后再展开邻位。")
    if "no_symmetry" in st["warnings"] and any("恒等操作" in w for w in warnings):
        raise ValueError("缺少对称操作。请补充空间群编号或对称操作。确为 P1 时请显式标明。")
    labels, params = _settings(operation, st, options)
    atoms = sl.expand(st, merge_disorder=False)
    indices = _centers(st, atoms, labels, params.get("scope", "local"))
    candidates, shells = [], []
    budget = [500_000]
    for index in indices:
        neighbors = _candidates(matrix, atoms, index, params, budget)
        selection = [n for n in neighbors if n["selected"]]
        _check_shell(atoms[index], selection, atoms, sites)
        shells.append((index, selection))
        candidates.extend(neighbors)
        if len(candidates) > 3000:
            raise ValueError("候选邻位总数超过 3000，请缩小配位半径。")
    if params.get("neighbors"):
        keys = [[c["center"], c["label"], c["source_site"], c["symmetry_op"], *c["shift"]]
                for c in candidates if c["selected"]]
        if "neighbor_keys" in options and options["neighbor_keys"] != keys:
            raise ValueError("候选邻位与原记录不一致，请重新确认编号和周期像。")
        params["neighbor_keys"] = keys
    if operation == "coordination_ivton":
        data = _coordination(st, atoms, shells, params, warnings)
    else:
        data = _scene(st, matrix, atoms, shells, params, adp, rotations, warnings)
    data.update(neighbors=candidates, warnings=list(dict.fromkeys(warnings)))
    return params, data


def draw(ax, data, *, dpi=300, monochrome=False, transparent=False):
    """Draw onto a normal two-dimensional Matplotlib Axes."""
    from .crystal_adp_render import draw as render
    return render(ax, data["adp_scene"], dpi=dpi, monochrome=monochrome, transparent=transparent)
