# -*- coding: utf-8 -*-
"""/api/peaks | /api/fit | /api/theme"""
import base64
import os
import tempfile

import jws2csv as J
from core.settings import _DATA_ROOT_LOCK

from .core import STATE, plot_from, series, active_spectrum


def _float(q, key):
    try:
        raw = q.get(key, [None])[0]
        return float(raw) if raw not in (None, "") else None
    except Exception:      # noqa: BLE001
        return None


def peaks(q):
    path = active_spectrum(q)
    thresh = float(q.get("thresh", ["7"])[0])
    dist = float(q.get("dist", ["12"])[0])
    lo, hi = _float(q, "lo"), _float(q, "hi")
    _xlabel, ser = series(path)
    _lab, xs, ys, _c = ser[0]
    # 走 analyze_peaks：带预处理，且每条峰都带 base / prominence / fwhm
    plot = plot_from(q)
    plot["peak_min_dist"] = dist
    plot["peak_thresh_pct"] = thresh
    found = J.analyze_peaks(xs, ys, plot)
    # 拖选的区间：只保留落在窗口内的峰（前端画选区时用）
    if lo is not None and hi is not None and hi > lo:
        found = [p for p in found if lo <= p.get("x", 0) <= hi]
    top = max([p.get("y", 0) for p in found] or [1]) or 1
    return {"peaks": [{"x": round(p.get("x", 0), 1), "y": round(p.get("y", 0), 3),
                       "rel": round(p.get("y", 0) / top, 3),
                       "base": round(p.get("base", 0), 1),
                       "fwhm": round(p.get("fwhm", 0), 1),
                       "prominence": round(p.get("prominence", 0), 1)}
                      for p in found],
            "window": [lo, hi] if lo is not None and hi is not None else None}


def fit(q):
    """分峰拟合：区间内多峰拟合，返回参数与 ±σ，可选叠图 PNG。"""
    path = active_spectrum(q)
    _xlabel, ser = series(path)
    _lab, xs, ys, _c = ser[0]
    lo = _float(q, "lo")
    hi = _float(q, "hi")
    if lo is None or hi is None or hi <= lo:
        lo, hi = min(xs), max(xs)
    try:
        n = max(1, min(8, int(q.get("n", ["4"])[0])))
    except Exception:      # noqa: BLE001
        n = 4
    share = q.get("share", ["0"])[0] in ("1", "true", "yes")
    res = J.fit_multi_peak(xs, ys, lo=lo, hi=hi, max_peaks=n, share_width=share,
                           plot={"baseline": "none", "smooth_window": 1},
                           processed=False)
    r = res["result"]
    bg = r.get("background") or {}
    out = {"range": [round(res["range"][0], 2), round(res["range"][1], 2)],
           "r2": round(r.get("r2", 0.0), 4),
           "dof": r.get("dof", 0),
           "background": {"c0": round(bg.get("c0", 0.0), 3),
                          "c0_err": round(bg.get("c0_err", 0.0), 3)},
           "peaks": [{"center": round(p["center"], 2), "center_err": round(p["center_err"], 2),
                      "height": round(p["height"], 2), "height_err": round(p["height_err"], 2),
                      "fwhm": round(p["fwhm"], 2), "fwhm_err": round(p["fwhm_err"], 2),
                      "area": round(p["area"], 2), "area_err": round(p["area_err"], 2)}
                     for p in r["peaks"]]}
    band = None
    if q.get("band", ["0"])[0] in ("1", "true", "yes"):
        try:
            import speclib
            _lo, _hi = speclib.model_band(res["xs"], r["peaks"], bg, r["keys"], r["cov"])
            band = (res["xs"], _lo, _hi)
        except Exception:      # noqa: BLE001
            band = None
    if q.get("png", ["0"])[0] in ("1", "true", "yes"):
        overlay = [("实测", xs, ys, J.overlay_color(0)),
                   ("拟合", res["xs"], res["fit"], "#1a5fb4")]
        for k, comp in enumerate(res["components"]):
            overlay.append(("峰%d" % (k + 1), res["xs"], comp, J.overlay_color(k + 1)))
        with tempfile.TemporaryDirectory(prefix="crystal-plot-") as directory:
            tmp = os.path.join(directory, "_webui_fit.png")
            J.render_png(tmp, overlay, "", _xlabel or "X", "Intensity",
                         plot={"baseline": "none", "smooth_window": 1,
                               "show_grid": False, "legend_pos": "right",
                               "annotate_peaks": False},
                         width=1800, height=1100, band=band)
            with open(tmp, "rb") as fh:
                out["png"] = base64.b64encode(fh.read()).decode("ascii")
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
