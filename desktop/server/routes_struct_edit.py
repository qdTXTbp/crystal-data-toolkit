# -*- coding: utf-8 -*-
"""/api/structure/measure —— 结构里的键长 / 键角测量。

几何由 structurelib.render_structure(return_geometry=True) 给出屏幕坐标，
真实距离用模型里的 cart 坐标算，所以不受旋转缩放影响。
"""
import math

import jws2csv as J

from .core import structure_locked

try:
    import structurelib
except Exception:      # noqa: BLE001
    structurelib = None


def _model():
    from .routes_struct_pick import _model as current_model
    return current_model()


@structure_locked
def measure(q):
    idx = []
    for key in ("i", "j", "k", "l"):
        raw = q.get(key, [None])[0]
        if raw not in (None, ""):
            value = float(raw)
            if not value.is_integer():
                raise ValueError("请重新选择原子。")
            idx.append(int(value))
    if len(idx) < 2:
        raise ValueError("至少要两个原子")
    from .structure_display import check_view
    model = _model()
    check_view(model, q)
    atoms = model.get("atoms") or []
    # Additional indices are accepted only for the exact displayed model.
    # Never take coordinates, translations or an unrestricted offset from a client.
    if (any(i >= len(atoms) for i in idx) and q.get("images") == ["1"] and
            q.get("view") and "cell_matrix" in model):
        images = structurelib.periodic_neighbours(structurelib.polyhedra(model))
        atoms = atoms + [dict(element=nb["element"], cart=nb["pos"],
                              image_of=nb["index"], shift=nb["shift"]) for nb in images]
    pts = []
    labels = []
    for i in idx:
        if i < 0 or i >= len(atoms):
            raise ValueError("原子序号越界：%d" % i)
        a = atoms[i]
        cart = a.get("cart") or [0, 0, 0]
        pts.append([float(v) for v in cart])
        labels.append("%s#%d" % (a.get("element", "?"), a.get("image_of", i)) +
                      (f" {a['shift']}" if "image_of" in a else ""))
    out = {"atoms": labels}

    def dist(p, q2):
        return math.sqrt(sum((p[m] - q2[m]) ** 2 for m in range(3)))

    for n in range(len(pts)):
        for m in range(n + 1, len(pts)):
            out["d%d%d" % (n + 1, m + 1)] = round(dist(pts[n], pts[m]), 3)

    if len(pts) >= 3:
        a, b, c = pts[0], pts[1], pts[2]
        v1 = [a[m] - b[m] for m in range(3)]
        v2 = [c[m] - b[m] for m in range(3)]
        n1 = math.sqrt(sum(v * v for v in v1))
        n2 = math.sqrt(sum(v * v for v in v2))
        if n1 > 1e-9 and n2 > 1e-9:
            cos = sum(v1[m] * v2[m] for m in range(3)) / (n1 * n2)
            cos = max(-1.0, min(1.0, cos))
            out["angle"] = round(math.degrees(math.acos(cos)), 2)
    if len(pts) >= 4 and structurelib is not None:
        # 四点 -> 二面角（扭转角）
        val = structurelib.dihedral(pts[0], pts[1], pts[2], pts[3])
        if val is not None:
            out["torsion"] = round(val, 2)
    return out


ROUTES = {
    ("GET", "/api/structure/measure"): measure,
}
