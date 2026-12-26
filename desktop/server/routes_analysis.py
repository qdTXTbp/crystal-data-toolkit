# -*- coding: utf-8 -*-
"""/api/peaks | /api/fit | /api/theme"""
import base64
import os
import tempfile

import jws2csv as J
from core.settings import _DATA_ROOT_LOCK

from .core import STATE, series, active_spectrum
from .curve_query import check_identity, clip, curve_identity, describe, options, selected_peaks, window


def peaks(q):
    path = active_spectrum(q)
    limits, plot = window(q), options(q)
    identity = curve_identity(q, path)
    xlabel, ser = series(path)
    check_identity(path, identity)
    found = selected_peaks(ser[0], limits, plot)
    top = max([p.get("y", 0) for p in found] or [1]) or 1
    return {"peaks": [{"x": p.get("x", 0), "y": p.get("y", 0),
                       "rel": round(p.get("y", 0) / top, 3),
                       "base": p.get("base", 0),
                       "fwhm": p.get("fwhm", 0),
                       "prominence": p.get("prominence", 0)}
                      for p in found],
            **describe(xlabel, limits, plot), **identity}


def fit(q):
    """分峰拟合：区间内多峰拟合，返回参数与 ±σ，可选叠图 PNG。"""
    path = active_spectrum(q)
    identity = curve_identity(q, path)
    _xlabel, ser = series(path)
    check_identity(path, identity)
    _lab, xs, ys, _c = ser[0]
    limits, plot = window(q), options(q)
    xs, ys = clip(xs, ys, limits, 8)
    lo, hi = limits or (min(xs), max(xs))
    try:
        requested = int(q.get("n", ["4"])[0])
    except (TypeError, ValueError) as exc:
        raise ValueError("峰数上限须为 1 至 8 的整数。") from exc
    # Keep the historical cap for older clients, echo the actual value.
    n = max(1, min(8, requested))
    share = q.get("share", ["0"])[0] in ("1", "true", "yes")
    res = J.fit_multi_peak(xs, ys, lo=lo, hi=hi, max_peaks=n, share_width=share,
                           plot=plot, processed=False)
    r = res["result"]
    bg = r.get("background") or {}
    out = {**identity, **describe(_xlabel, limits, plot), "range": list(res["range"]),
           "n": n, "share": share, "points": len(xs),
           "r2": round(r.get("r2", 0.0), 4),
           "dof": r.get("dof", 0),
           "background": {"c0": round(bg.get("c0", 0.0), 3),
                          "c0_err": round(bg.get("c0_err", 0.0), 3)},
           "peaks": [{"center": p["center"], "center_err": p["center_err"],
                      "height": round(p["height"], 2), "height_err": round(p["height_err"], 2),
                      "fwhm": p["fwhm"], "fwhm_err": p["fwhm_err"],
                      "area": round(p["area"], 2), "area_err": round(p["area_err"], 2)}
                     for p in r["peaks"]]}
    band = None
    if q.get("band", ["0"])[0] in ("1", "true", "yes"):
        try:
            import speclib
            _lo, _hi = speclib.model_band(res["xs"], r["peaks"], bg, r["keys"], r["cov"])
            band = (res["xs"], _lo, _hi)
        except Exception:      # noqa: BLE001
            out["warning"] = "当前结果无法估计不确定度带，请核对拟合参数。"
    if q.get("png", ["0"])[0] in ("1", "true", "yes"):
        overlay = [("输入", res["xs"], res["y"], J.overlay_color(0)),
                   ("拟合", res["xs"], res["fit"], "#1a5fb4")]
        for k, comp in enumerate(res["components"]):
            overlay.append(("峰%d" % (k + 1), res["xs"], comp, J.overlay_color(k + 1)))
        with tempfile.TemporaryDirectory(prefix="crystal-plot-") as directory:
            tmp = os.path.join(directory, "_webui_fit.png")
            J.render_png(tmp, overlay, "", _xlabel or "X", "Intensity",
                         plot={"baseline": "none", "smooth_window": 1,
                               "x_min": lo, "x_max": hi,
                               "show_grid": plot.get("show_grid", False), "legend_pos": "right",
                               "annotate_peaks": False},
                         width=1800, height=1100, band=band)
            with open(tmp, "rb") as fh:
                out["png"] = base64.b64encode(fh.read()).decode("ascii")
                out["png_b64"] = out["png"]
    return out


def theme(body):
    # 界面发的是 {"theme": "dark"}，早期实现只认 {"name": ...}，
    # 结果 Flutter 的深色开关从来没写进设置。两个键都接受。
    raw = body.get("name", body.get("theme", ""))
    name = "dark" if str(raw) == "dark" else "light"
    # A concurrent data-directory switch must not be lost to a stale INI snapshot.
    with _DATA_ROOT_LOCK:
        try:
            settings = J._load_settings(strict=True)
        except (OSError, UnicodeError) as exc:
            raise ValueError("无法读取现有设置，已保留原文件。") from exc
        settings["theme"] = name
        if not J._save_settings(settings):
            raise ValueError("无法保存主题，请检查设置目录的写入权限。")
        STATE["theme"] = name
    return {"theme": name}


ROUTES = {
    ("GET", "/api/peaks"): peaks,
    ("GET", "/api/fit"): fit,
    ("POST", "/api/theme"): theme,
}
