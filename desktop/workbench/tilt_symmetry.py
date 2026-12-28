"""I4/mmm (139) displacive modes in a sqrt(2) x sqrt(2) x 1 common cell.

Rows are direct basis vectors, fractional coordinates multiply on the left.
The quotient by common-cell translations has order 64. For X the two
arms are projected independently using the little co-group D2h. At M and
Gamma the C4 operation is also necessary. See docs/倾转与位移-5.2.3.md.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import math
import re

import numpy as np

import structurelib as sl

from .crystal_adp_tensor import structure


COMMON = np.array(((1., -1., 0.), (1., 1., 0.), (0., 0., 1.)))
BASIS = {
    "p4": np.array(((1., 1., 0.), (-1., 1., 0.), (0., 0., 1.))),
    "pc": np.array(((.5, -.5, .5), (1., 1., 0.), (-1., 1., 0.))),
    "b": COMMON,
}
LABELS = {"x3p": "X₃⁺", "x1m": "X₁⁻", "x2p": "X₂⁺", "m1p": "M₁⁺", "g1p": "Γ₁⁺"}
_E = np.eye(3)
_C2 = np.diag((-1., -1., 1.))
_SW = _E[[1, 0, 2]]
_C4 = np.array(((0., -1., 0.), (1., 0., 0.), (0., 0., 1.)))
_BASE = np.linalg.inv(COMMON)


def _op_key(op):
    rotation, shift = op
    return tuple(np.asarray(rotation).flatten()), tuple(np.round(shift, 8) % 1)


def _read(content, parent):
    st, _, _, _, _ = structure(content)
    source = "母相" if parent else "子相"
    hm = re.sub(r"[\s_]", "", st["sg_name"]).lower()
    guess = {"i4/mmm": 139, "p4/mbm": 127, "pc": 7, "p1c1": 7, "b1a1": 7, "p1": 1}
    if st["it_number"] and hm in guess and guess[hm] != st["it_number"]:
        raise ValueError(f"{source}空间群名称与国际表编号不符，请核对 CIF。")
    if hm == "b1a1" and len(st["ops"]) != 4:
        raise ValueError("B 1 a 1 使用非常规基底，请在 CIF 中列出含 B 心平移的 4 个对称操作，或改用 Pc 原胞。")
    if "no_symmetry" in st["warnings"] and hm in guess and hm != "b1a1":
        st["ops"] = sl.symops_for(guess[hm])
        st["warnings"].remove("no_symmetry")
    if st["warnings"] or not st["ops"] or len(st["ops"]) * len(st["sites"]) > 3000:
        raise ValueError(f"{source}对称操作、占位率或无序组不完整，请先核对结构预览。")
    if any(s["occ"] != 1 or s.get("unconfirmed_element") for s in st["sites"]):
        raise ValueError(f"{source}位点必须满占位。请在 _atom_site_type_symbol 逐一注明元素，先处理混占和无序。")
    if any(abs(s[k]) > 100 for s in st["sites"] for k in ("fx", "fy", "fz")):
        raise ValueError(f"{source}分数坐标超出可匹配范围，请先核对原点与坐标单位。")
    operations = {_op_key(o) for o in st["ops"]}
    if len(operations) != len(st["ops"]):
        raise ValueError(f"{source}有重复的对称操作，请核对 CIF。")
    if parent:
        if (st["it_number"] not in (None, 139) or
                operations != {_op_key(o) for o in sl.symops_for(139)}):
            raise ValueError("母相应为标准原点的 I4/mmm（139）常规晶胞。请确认两份 CIF 的顺序。")
        a, b, c, *angles = st["cell"]
        if not (abs(a-b) < 1e-6 and all(abs(t-90) < 1e-6 for t in angles)
                and 1 < a < 50 and 5 < c < 200):
            raise ValueError("母相需要四方晶胞，a = b，α = β = γ = 90°。请核对晶格常数与长度单位。")
    elif hm == "b1a1" or (len(operations) == 4 and st["it_number"] == 7):
        expected = {_op_key((r, np.add(t, k))) for r, t in
                    [(_E, [0, 0, 0]), (np.diag([1., -1., 1.]), [.5, 0, 0])]
                    for k in ([0, 0, 0], [.5, 0, .5])}
        if operations != expected:
            raise ValueError("子相 B 1 a 1 对称操作与常规 B 心设置不符，请核对原点。")
        st["setting"] = "b"
    else:
        found = next((n for n in (127, 7, 1)
                      if operations == {_op_key(o) for o in sl.symops_for(n)}), None)
        if not found or (st["it_number"] or guess.get(hm, found)) != found:
            raise ValueError("子相支持标准 P4/mbm、Pc、显式 B 1 a 1，或列出全部位点的 P 1。请检查对称操作。")
        st["setting"] = {127: "p4", 7: "pc", 1: "p1"}[found]
    atoms = sl.expand(st, merge_disorder=False)
    if len(atoms) > (256 if parent else 512):
        raise ValueError("当前模式分解最多支持公共晶胞内 512 个原子，请检查是否重复扩胞。")
    return st, atoms


def _basis(st, params):
    preset = params.get("setting", "guo")
    setting = st["setting"] if preset == "guo" else preset
    if setting not in BASIS or (preset == "guo" and setting == "b"):
        raise ValueError("请在“子相基底”中指定与该 CIF 对应的晶轴，再填写子相原点。")
    if st["setting"] != "p1" and setting != st["setting"]:
        raise ValueError("选择的晶轴与子相空间群不符。请核对 P4/mbm、Pc 或 B 1 a 1 设置。")
    raw = params.get("origin", "").strip().replace("−", "-")
    if raw:
        try:
            origin = np.array([float(v) for v in re.split(r"[\s,，]+", raw)])
        except ValueError:
            origin = np.array([])
        if origin.shape != (3,) or not np.all(np.isfinite(origin)) or np.max(abs(origin)) > 4:
            raise ValueError("子相原点需填 3 个母相分数坐标，用空格或逗号分隔，如 0 0 0.5。")
    elif preset == "guo":
        origin = np.array((0., 0., .5) if setting == "p4" else (-.25544, -.24456, -.5))
    else:
        raise ValueError("自定义子相基底需要明确原点。两相同源点请填 0 0 0。")
    return setting, origin


def _coords(atoms):
    return np.array([[a[k] for k in ("fx", "fy", "fz")] for a in atoms])


def _wrap(x):
    # Do not let a very small negative round-off become a full-cell jump.
    out = x % 1
    out[np.isclose(out, 1., atol=1e-12, rtol=0.)] = 0
    return out


def _nearest(a, b, metric, elements, targets, *, symmetry=False):
    """Nearest images are exact here: COMMON @ A is orthogonal."""
    idx = np.empty(len(a), dtype=int)
    for symbol in sorted(set(elements)):
        left = np.flatnonzero(elements == symbol)
        right = np.flatnonzero(targets == symbol)
        diff = b[right][None, :, :] - a[left][:, None, :]
        d = np.linalg.norm((diff - np.rint(diff)) @ metric, axis=2)
        hits = np.argmin(d, axis=1)
        if symmetry and np.max(d[np.arange(len(left)), hits]) > 2e-6:
            raise ValueError("母相位点不能由 I4/mmm 操作精确互换，请检查特殊位置与原点。")
        if len(right) > 1 and np.min(np.diff(np.partition(d, 1)[:, :2], axis=1)) < 1e-5:
            raise ValueError(f"存在等距的 {symbol} 位点，无法唯一匹配。请核对原点或重选晶轴。")
        idx[left] = right[hits]
    if len(set(idx)) != len(a):
        raise ValueError("多个母相位点对应同一子相原子。请核对原点、晶轴和位点是否重合。")
    return idx


@dataclass
class Registration:
    atoms: list
    frac: np.ndarray
    basis: np.ndarray
    vectors: np.ndarray
    copies: int
    mapping: list
    info: dict


def register(parent, daughter, params):
    p, atoms = _read(parent, True)
    d, sites = _read(daughter, False)
    setting, origin = _basis(d, params)
    transform = BASIS[setting]
    integer_cell = np.rint(COMMON @ np.linalg.inv(transform)).astype(int)
    reference = np.diag(p["cell"][:3])
    metric = COMMON @ reference
    measured = integer_cell @ np.asarray(sl.cell_matrix(d["cell"]))
    # Singular values include shear even when all three lengths match.
    stretch = np.linalg.svd(np.linalg.solve(metric, measured), compute_uv=False)
    if np.max(abs(stretch - 1)) > .08:
        raise ValueError("两相晶轴或晶格参数不匹配。需要 √2 × √2 × 1 常规子胞或对应 Pc 原胞，主伸长应在 ±8% 内。")
    f = _coords(atoms)
    ideal = _wrap(np.concatenate((f, f + (1., 0., 0.))) @ _BASE)
    atoms = [dict(a, coset=k) for k in (0, 1) for a in atoms]
    child = _coords(sites)
    if setting == "pc":
        child = np.concatenate((child, child + (1., 0., 0.)))
        sites = sites * 2
    real = (child @ transform + origin) @ _BASE
    elements, targets = (np.array([a["element"] for a in cell]) for cell in (atoms, sites))
    if Counter(elements) != Counter(targets):
        raise ValueError("扩胞后两相元素种类或原子数不符，请核对晶胞设置、空间群、满占位和是否漏列原子。")
    for points, title in ((ideal, "母相"), (real, "子相")):
        delta = points[:, None, :] - points[None, :, :]
        pair_distances = np.linalg.norm((delta - np.rint(delta)) @ metric, axis=2)
        np.fill_diagonal(pair_distances, np.inf)
        if pair_distances.min() < 1e-4:
            raise ValueError(f"{title}有独立位点重合，请处理重复记录或混占后重试。")
    idx = _nearest(ideal, real, metric, elements, targets)
    diff = real[idx] - ideal
    shift = -np.rint(diff).astype(int)
    residual = diff + shift
    vectors = residual @ metric
    norms = np.linalg.norm(vectors, axis=1)
    if norms.max() > params.get("max_shift", 1.):
        label = atoms[int(norms.argmax())]["label"]
        raise ValueError(f"母相 {label} 的最近子相位点相差 {norms.max():.3f} Å，超过匹配限值。请先检查原点和晶轴。")
    # Equivalent translations in a non-primitive conventional daughter count
    # once per primitive cell. The Pc input was doubled for COMMON.
    copies = abs(round(np.linalg.det(integer_cell))) * sum(
        np.array_equal(r, _E) for r, _ in d["ops"])
    mapping = []
    for i, j in enumerate(idx):
        a, b = atoms[i], sites[j]
        delta = shift[i] @ integer_cell
        if setting == "pc" and j >= len(sites)//2:
            delta[0] += 1
        mapping.append(dict(parent=a["label"], parent_op=int(a["symmetry_op"]), coset=a["coset"],
                            child=b["label"], child_op=int(b["symmetry_op"]),
                            image=delta.tolist(), distance=float(norms[i])))
    info = dict(setting=setting, origin=origin.tolist(), child_to_parent=transform.tolist(),
                common_to_child=integer_cell.tolist(), child_space_group=d["setting"],
                max_match_distance=params.get("max_shift", 1.),
                parent_cell=list(p["cell"]), child_cell=list(d["cell"]),
                common_to_parent=COMMON.tolist(), principal_stretches=stretch.tolist(),
                child_copies=copies, parent_copies=4, maximum_shift=float(norms.max()))
    return Registration(atoms, ideal, metric, vectors, copies, mapping, info)


def decompose(reg):
    elements = np.array([a["element"] for a in reg.atoms])

    def action(rotation, t=(0., 0., 0.)):
        # A tetragonal parent in its standard orthonormal a,b,c frame has
        # the same Cartesian matrices as the fractional D4h operations.
        transformed = (reg.frac @ COMMON @ rotation.T + t) @ _BASE
        to = _nearest(transformed, reg.frac, reg.basis, elements, elements, symmetry=True)
        source = np.argsort(to)
        return lambda v: v[source] @ rotation.T

    a = action(_E, (1., 0., 0.))
    i = action(_E, (.5, .5, .5))
    c2, mirror, inversion, c4 = [action(r) for r in (_C2, _SW, -_E, _C4)]

    def projection(v, sign, op):
        return .5 * (v + sign * op(v))

    def project(v):
        out, arms = {}, {}
        # Signs under C2z, mirror (y,x,z), inversion, at (1/2,1/2,0).
        # The C4-related arm reverses the mirror sign iff C2z acts as -1.
        x = projection(v, -1, a)
        for key, (z, m, parity) in {"x3p": (-1, 1, 1), "x1m": (1, -1, -1),
                                    "x2p": (1, -1, 1)}.items():
            even = projection(projection(x, z, c2), parity, inversion)
            arm1 = projection(projection(even, -1, i), m, mirror)
            arm2 = projection(projection(even, +1, i), z*m, mirror)
            out[key] = arm1 + arm2
            arms[key] = (arm1, arm2)
        common = projection(projection(projection(projection(v, 1, a), 1, c2), 1, mirror), 1, inversion)
        common = projection(common, 1, c4)
        out["m1p"] = projection(common, -1, i)
        out["g1p"] = projection(common, +1, i)
        return out, arms

    v = reg.vectors
    modes, arms = project(v)
    unexplained = v - sum(modes.values())
    norm = lambda x: float(np.linalg.norm(x))
    check, _ = project(unexplained)
    if sum(norm(u) for u in check.values()) > 2e-8 or abs(
            sum(norm(x)**2 for x in modes.values()) + norm(unexplained)**2 - norm(v)**2) > 2e-8:
        raise ValueError("投影后未通过正交与重构检查。请检查 I4/mmm 原点和超胞变换。")

    def amplitude(u):
        return dict(As=norm(u)/math.sqrt(reg.copies), Ap=norm(u)*.5)

    labels = np.array([a["label"] for a in reg.atoms])
    result = {}
    for name, u in modes.items():
        m = dict(**amplitude(u), vectors=u.tolist(), label=LABELS[name],
                 sites={str(s): amplitude(u[labels == s]) for s in sorted(set(labels))})
        if name in arms:
            m["arms"] = [dict(**amplitude(h), vectors=h.tolist()) for h in arms[name]]
        result[name] = m
    result["residual"] = dict(**amplitude(unexplained), vectors=unexplained.tolist(), label="其他位移")
    return result
