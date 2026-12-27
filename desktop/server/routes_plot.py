# -*- coding: utf-8 -*-
"""/api/preview | /api/structure"""
from .core import (preview, structure_png, structure_poly, active_spectrum)
from .curve_query import check_identity, curve_identity, describe, options, window


def _int(q, key, default):
    try:
        return int(q.get(key, [default])[0])
    except Exception:      # noqa: BLE001
        return default


def _float(q, key, default=None):
    try:
        raw = q.get(key, [None])[0]
        return float(raw) if raw not in (None, "") else default
    except Exception:      # noqa: BLE001
        return default


def _preview(q):
    path = active_spectrum(q)
    limits, style = window(q), options(q)
    lo, hi = limits or (None, None)
    identity = curve_identity(q, path)
    result = preview(path, _int(q, "w", 1000), _int(q, "h", 640),
                     q.get("mode", ["spectrum"])[0], xmin=lo, xmax=hi,
                     meta=q.get("meta", ["0"])[0] in ("1", "true", "yes"),
                     extra=style)
    check_identity(path, identity)
    if isinstance(result, dict):
        result.update(describe(result.get("xlabel"), limits, style), **identity)
    return result


def structure(q):
    meta = q.get("meta", ["0"])[0] in ("1", "true", "yes")
    # 多面体风格走论文级渲染器（白底、玻璃多面体、可切配位簇）
    style = str(q.get("style", ["ball"])[0]).lower()
    if style == "poly":
        return structure_poly(_int(q, "w", 1200), _int(q, "h", 900),
                              cluster=str(q.get("cluster", [""])[0]),
                              shells=_int(q, "shells", 1),
                              yaw=_float(q, "yaw", 24.0),
                              pitch=_float(q, "pitch", 16.0), query=q)[0]
    view = {}
    for k in ("yaw", "pitch", "zoom", "pan_x", "pan_y"):
        v = _float(q, k)
        if v is not None:
            view[k] = v
    out = structure_png(_int(q, "w", 900), _int(q, "h", 700), meta=meta,
                        view=view or None, query=q)
    if meta:
        return out
    data, _name = out
    return data


ROUTES = {
    ("GET", "/api/preview"): _preview,
    ("GET", "/api/structure"): structure,
}
