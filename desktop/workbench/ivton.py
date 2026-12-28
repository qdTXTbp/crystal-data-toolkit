"""Coordination polyhedra in Cartesian Å, using the published IVTON definitions.

Balić-Žunić & Makovicky (1996), doi:10.1107/S0108768195008251
Makovicky & Balić-Žunić (1998), doi:10.1107/S0108768198003905
Brese & O'Keeffe (1991), doi:10.1107/S0108768190011041

Here vd, asp and ecc are dimensionless fractions, as in Acta Cryst. E
(2020) 76, doi:10.1107/S2056989020005873, Table 1. IVTON itself is not
invoked. The caller supplies an explicit coordination shell, not a molecule.
"""
from __future__ import annotations

import math

import numpy as np


# Volume of each ideal polyhedron inscribed in a unit sphere. For an n-gonal
# bipyramid, two unit-height pyramids share a regular inscribed n-gon.
_IDEAL = {
    4: ("正四面体", 8 / (9 * math.sqrt(3))),
    5: ("正三角双锥", math.sin(2 * math.pi / 3)),
    6: ("正八面体", 4 / 3),
    7: ("正五角双锥", 5 * math.sin(2 * math.pi / 5) / 3),
}
# The 1991 Na–O value differs from some later parameter tables. Never
# choose oxidation states from the element alone without the user's opt-in.
_BRESE = {"Mg": ("Mg²⁺", 1.693), "Na": ("Na⁺", 1.800), "S": ("S⁶⁺", 1.624)}
_REFERENCE = "Brese & O’Keeffe (1991) · doi:10.1107/S0108768190011041"


def bond_options(options: dict) -> dict:
    """Return only the user-selected, replayable bond-valence settings."""
    preset = options.get("bvs_preset")
    if preset not in (None, "", "none", "manual", "brese1991"):
        raise ValueError("请选择键价参数来源或关闭键价和计算。")
    values = [options.get(key) for key in ("r0", "b", "source")]
    present = [v is not None and v != "" for v in values]
    if preset == "brese1991":
        if any(present):
            raise ValueError("选用文献键价参数时，请清空手动参数。")
        return {"bvs_preset": preset}
    if not any(present) and preset != "manual":
        return {}
    if not all(present) or preset == "none":
        raise ValueError("请同时填入 R₀、b 和参数来源，或清空三项只计算几何指标。")
    r0, b, source = values
    if not (type(r0) in (float, int) and .1 <= r0 <= 5 and
            type(b) in (float, int) and .05 <= b <= 2):
        raise ValueError("请核对键价单位。R₀ 须为 0.1–5 Å，b 须为 0.05–2 Å。")
    if not (isinstance(source, str) and source.strip() and source.isprintable() and len(source) <= 240):
        raise ValueError("请填写离子对、氧化态与键价参数出处，限 240 个单行字符。")
    return {"r0": float(r0), "b": float(b), "source": source.strip()}


def _bond_valence(center, ligands, lengths, settings, warn):
    if not settings:
        warn("未指定键价参数，键价和留空。")
        return None
    if len(set(ligands)) != 1:
        warn("含多个配体元素，请分别核对离子对和参数，未计算键价和。")
        return None
    if settings.get("bvs_preset") == "brese1991":
        if center not in _BRESE or ligands[0] != "O":
            warn("所选参数仅适用于 Mg²⁺、Na⁺、S⁶⁺ 与 O²⁻ 的离子对，未计算该中心的键价和。")
            return None
        ion, r0 = _BRESE[center]
        params = dict(pair=ion + "–O²⁻", r0=r0, b=.37, source=_REFERENCE)
    else:
        params = dict(pair=f"{center}–{ligands[0]}", **settings)
    terms = [math.exp((params["r0"] - d) / params["b"]) for d in lengths]
    return dict(**params, values=terms, sum=math.fsum(terms))


def _fit_center(points):
    """Minimize the variance of squared radii (IVTON centroid criterion).

    The coordinates are already centered and scaled. Subtracting mean
    squared radius cancels the constant c·c term, leaving a linear problem.
    Use the ordinary, unsquared radii for asphericity and eccentricity.
    """
    norm2 = np.einsum("ij,ij->i", points, points)
    center, _, rank, _ = np.linalg.lstsq(2 * points, norm2 - norm2.mean(), rcond=1e-10)
    if rank < 3:
        raise ValueError("邻位接近共面，无法稳定拟合配位球。")
    return center, np.linalg.norm(points - center, axis=1)


def _contains(points, faces, center):
    """Mean of the vertices is at the origin and is inside every face."""
    for face in faces:
        a, b, c = points[face[:3]]
        normal = np.cross(b - a, c - a)
        if normal @ a < 0:
            normal = -normal
        if normal @ (center - a) > 1e-8 * np.linalg.norm(normal):
            return False
    return True


def shape(vectors, shell):
    """Calculate the three shape indices and their geometric intermediates."""
    p = np.asarray(vectors, dtype=float)
    if not shell or p.ndim != 2 or p.shape[1] != 3 or not np.isfinite(p).all():
        raise ValueError("形状指标需要 4–16 个不共面的配位顶点。")
    n = len(p)
    if {i for face in shell["faces"] for i in face} != set(range(n)):
        raise ValueError("有邻位落在凸包内部或边上，请核对配位层。")
    origin = p.mean(axis=0)
    scale = float(np.max(np.linalg.norm(p - origin, axis=1)))
    if scale <= 1e-8:
        raise ValueError("邻位过于接近，无法拟合配位球。")
    points = (p - origin) / scale
    if not _contains(points, shell["faces"], -origin / scale):
        raise ValueError("中心原子在配位凸包外，形状指标留空。请核对邻位。")
    center, radii = _fit_center(points)
    if not _contains(points, shell["faces"], center):
        raise ValueError("拟合球心位于配位凸包外，形状指标留空。")
    offset = origin + scale * center
    radius = float(radii.mean() * scale)
    std = float(radii.std(ddof=1) * scale)
    distance = float(np.linalg.norm(offset))
    ref = _IDEAL.get(n)
    ideal = ref[1] * radius ** 3 if ref else None
    return dict(centroid=offset.tolist(), radius=radius, radius_sd=std,
                offset=distance, asp=std / radius, ecc=distance / radius,
                reference=ref[0] if ref else None, ideal_volume=ideal,
                vd=1. - shell["volume"] / ideal if ideal else None)


def parameters(center, ligands, vectors, settings, warn):
    """Return CN, mean bond length, bond valence sum, volume and shape."""
    from .coordination import hull
    if not vectors or len(vectors) != len(ligands):
        raise ValueError("未找到配位邻位，请放宽半径或更换配位元素。")
    lengths = [math.hypot(*p) for p in vectors]
    bv = _bond_valence(center, ligands, lengths, settings, warn)
    shell = hull(vectors)
    result = dict(cn=len(lengths), distances=lengths, mean=math.fsum(lengths) / len(lengths),
                  bond_valence=bv, bvs=bv["sum"] if bv else None, volume=None, shape=None)
    if not shell:
        warn("至少需要 4 个不共面的独立邻位，最多 16 个，体积与形状指标留空。")
        return result
    result["volume"] = float(shell["volume"])
    try:
        result["shape"] = shape(vectors, shell)
    except ValueError as exc:
        warn(str(exc))
    else:
        if result["shape"]["vd"] is None:
            warn("当前仅为 4–7 配位指定理想参照体，体积畸变留空。")
    return result
