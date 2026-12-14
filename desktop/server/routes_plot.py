# -*- coding: utf-8 -*-
"""/api/preview | /api/structure"""
from .core import (STATE, plot_from, preview, structure_png, structure_poly,
                   active_spectrum)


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
    return preview(path, _int(q, "w", 1000), _int(q, "h", 640),
                   q.get("mode", ["spectrum"])[0],
                   xmin=_float(q, "xmin"), xmax=_float(q, "xmax"),
                   meta=q.get("meta", ["0"])[0] in ("1", "true", "yes"),
                   extra=plot_from(q))


def structure(q):
    meta = q.get("meta", ["0"])[0] in ("1", "true", "yes")
    # 多面体风格走论文级渲染器（白底、玻璃多面体、可切配位簇）
    style = str(q.get("style", ["ball"])[0]).lower()
    if style == "poly":
        return structure_poly(_int(q, "w", 1200), _int(q, "h", 900),
                              cluster=str(q.get("cluster", [""])[0]),
                              shells=_int(q, "shells", 1),
                              yaw=_float(q, "yaw", 24.0),
                              pitch=_float(q, "pitch", 16.0))[0]
    view = {}
    for k in ("yaw", "pitch", "zoom", "pan_x", "pan_y"):
        v = _float(q, k)
        if v is not None:
            view[k] = v
    out = structure_png(_int(q, "w", 900), _int(q, "h", 700), meta=meta,
                        view=view or None)
    if meta:
        return out
    data, _name = out
    return data


ROUTES = {
    ("GET", "/api/preview"): _preview,
    ("GET", "/api/structure"): structure,
}
