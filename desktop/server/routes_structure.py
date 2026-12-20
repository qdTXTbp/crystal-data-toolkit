# -*- coding: utf-8 -*-
"""/api/cif（切换 CIF） | /api/xrd（粉末衍射模拟）"""
import io
import math
import os
import tempfile
import threading

import jws2csv as J

from .core import STATE, active_spectrum, cif_path
from .curve_query import axis_unit, clip, number, window

try:
    import structurelib
except Exception:      # noqa: BLE001
    structurelib = None


def _cif_path():
    from .core import cif_path
    return cif_path()


def _model():
    if structurelib is None:
        raise RuntimeError("structurelib 不可用")
    p = _cif_path()
    if not p:
        raise RuntimeError("还没有 CIF，先导入一个")
    from .routes_struct_pick import _model as current_model
    return p, current_model()


def get_cif(_q):
    p = _cif_path()
    return {"path": p, "name": os.path.basename(p) if p else None,
            "count": len(STATE["files"])}


def post_cif(body):
    p = str(body.get("path") or "").strip()
    if not p or not os.path.isfile(p):
        raise ValueError("CIF 文件不存在：%s" % p)
    if not p.lower().endswith((".cif", ".cif2")):
        raise ValueError("不是 CIF 文件")
    # 先解析一次，解析不过就不改状态（避免界面上"导入成功但渲染空白"）
    if structurelib is not None:
        structurelib.parse_structure(p)
    if STATE.get("cif") != p:
        STATE.update(cif=p, edit_model=None, edit_undo=[], edit_redo=[])
    return {"path": p, "name": os.path.basename(p)}


def _powder_input(model, hi):
    st = model.get("_powder_source")
    if st is not None and not STATE.get("edit_undo"):
        return structurelib.powder_model(st, structurelib.CUKA, hi)
    # Do not silently replay the source CIF after the user edits the model.
    if model.get("mixed"):
        raise ValueError("已编辑的混占结构不能按代表原子模拟，请复核位点或重置编辑。")
    return model


def _active_model(q):
    path, model = _model()
    if "expected_cif" in q and path != q["expected_cif"][0]:
        raise ValueError("当前晶体结构已切换，请重新选择 CIF。")
    return path, model


def _xrd_limits(q, fallback):
    lo, hi = window(q) or fallback
    if lo < 0 or hi > 180 or hi <= lo:
        raise ValueError("请检查 2θ 区间，须在 0° 到 180° 以内且下限小于上限。")
    return lo, hi


def xrd(q):
    p, model = _active_model(q)
    lo, hi = _xrd_limits(q, (5.0, 90.0))
    fwhm = number(q, "fwhm", "半高宽", 0.12)
    if fwhm <= 0:
        raise ValueError("半高宽必须大于零。")
    res = structurelib.powder_pattern(_powder_input(model, hi), two_theta=(lo, hi), fwhm=fwhm)
    def _hkl(r):
        try:
            return "%d%d%d" % (int(r["h"]), int(r["k"]), int(r["l"]))
        except Exception:      # noqa: BLE001
            return ""

    refs = [{"tt": round(float(r.get("two_theta", 0)), 3),
             "i": round(float(r.get("rel", 0)), 2),
             "hkl": _hkl(r)}
            for r in res["reflections"][:400]]

    if q.get("fmt", ["json"])[0] != "png":
        return {"cif": os.path.basename(p), "range": [lo, hi], "fwhm": fwhm,
                "count": res["count"], "reflections": refs}

    import charts
    import svgpreview

    xs = [r["tt"] for r in refs]
    ys = [r["i"] for r in refs]
    if not xs:
        raise ValueError("这个 CIF 在该角度范围内没有反射")
    svg = charts.stem_svg(xs, ys, title="XRD 模拟 · " + os.path.basename(p),
                          xlabel="2θ (°)", ylabel="相对强度")
    with tempfile.TemporaryDirectory(prefix="crystal-powder-") as folder:
        tmp = os.path.join(folder, "simulation.png")
        svgpreview.render(svg, tmp, scale=2)
        with io.open(tmp, "rb") as fh:
            return fh.read()


_CMP_LOCK = threading.Lock()
_CMP = {"key": None, "res": None, "meas": None, "sim": None, "png": None}


def _rounded(value, digits=4):
    if value is None:
        return None
    numeric = float(value)
    return round(numeric, digits) if math.isfinite(numeric) else None


def compare(q):
    """实测谱（当前文件）与 CIF 模拟谱的峰位比对。

    按原件、数据指纹、区间和容差缓存完整网格搜索结果，JSON 和 PNG 使用同一次比对。
    """
    if structurelib is None:
        raise RuntimeError("structurelib 不可用")
    path = active_spectrum(q)
    p, model = _active_model(q)
    _xlabel, ser = _series_of(path)
    if axis_unit(_xlabel) not in ("", "°"):
        raise ValueError("请先选择横轴为 2θ（°）的实测 XRD 数据。")
    if not ser or len(ser) > 1:
        raise ValueError("请选择一条实测 XRD 曲线。")
    _lab, xs, ys, _c = ser[0]
    if not xs:
        raise ValueError("实测谱是空的")
    lo, hi = _xrd_limits(q, (max(5.0, float(min(xs))), min(120.0, float(max(xs)))))
    xs, ys = clip(xs, ys, (lo, hi), 3)
    if xs[0] > xs[-1]:
        xs, ys = xs[::-1], ys[::-1]
    top = max(ys)
    if top <= 0 or top == min(ys):
        raise ValueError("当前区间缺少可用的衍射强度变化。")
    meas = {"two_theta": list(xs), "intensity": [100.0 * v / top for v in ys],
            "min": min(xs), "max": max(xs)}
    tol = number(q, "tol", "匹配容差", 0.3)
    if tol <= 0:
        raise ValueError("匹配容差必须大于零。")
    sim = structurelib.powder_pattern(_powder_input(model, hi), two_theta=(lo, hi), fwhm=0.12)
    # 444 条反射里有大量 1% 以下的弱峰，匹配时纯属拖慢：先按相对强度截断
    sim["reflections"] = [r for r in sim["reflections"] if r.get("rel", 0) >= 1.0]
    # Preserve narrow peaks on dense scans. Include the actual data in the cache
    # key so editing a structure or replacing a scan at the same path invalidates it.
    import hashlib
    from array import array
    fingerprint = hashlib.sha256()
    for series in (meas["two_theta"], meas["intensity"], sim["two_theta"], sim["intensity"]):
        fingerprint.update(len(series).to_bytes(8, "little"))
        fingerprint.update(array("d", series))
    key = (p, path, lo, hi, tol, fingerprint.digest())
    with _CMP_LOCK:
        cached = _CMP.copy() if _CMP["key"] == key else None
    if cached:
        res, meas, sim = cached["res"], cached["meas"], cached["sim"]
    else:
        try:
            res = structurelib.match_powder(sim, meas, tol=tol)
        except structurelib.StructureError as exc:
            if "no_overlap" in str(exc):
                raise ValueError("实测与模拟的有效交叠点不足，请扩大角度区间。") from exc
            raise
        with _CMP_LOCK:
            _CMP.update({"key": key, "res": res, "meas": meas, "sim": sim, "png": None})

    if q.get("fmt", ["json"])[0] == "png":
        if cached and cached["png"] is not None:
            return cached["png"]
        if any(_rounded(res.get(k)) is None for k in ("r", "shift", "scale")):
            raise ValueError("当前比对缺少有效拟合参数，无法绘制比对图。")
        with tempfile.TemporaryDirectory(prefix="crystal-xrd-") as folder:
            out = os.path.join(folder, "compare.png")
            structurelib.render_xrd_match(
                out, meas, sim, res,
                title="XRD 峰位比对 · " + os.path.basename(p))
            with open(out, "rb") as fh:
                image = fh.read()
        with _CMP_LOCK:
            if _CMP["key"] == key:
                _CMP["png"] = image
        return image

    matches = []
    for m in res.get("matches") or []:
        matches.append({"h": m.get("h"), "k": m.get("k"), "l": m.get("l"),
                        "pred": _rounded(m.get("pred"), 3), "obs": _rounded(m.get("obs"), 3),
                        "delta": _rounded(m.get("delta"), 3)})
    return {"cif": os.path.basename(p), "file": os.path.basename(path),
            "r": _rounded(res.get("r")), "range": [lo, hi], "tol": tol,
            "hit": res.get("hit"), "total": res.get("total"),
            "shift": _rounded(res.get("shift")), "scale": _rounded(res.get("scale")),
            "mean_delta": _rounded(res.get("mean_delta")),
            "verdict": res.get("verdict"),
            "matches": matches}


def _series_of(path):
    from .core import series
    return series(path)




def _norm_radius(r):
    """与 polyrender._ball_radius 相同的压缩：Cs(2.44) 不再比 Si(1.11) 大一个量级。"""
    try:
        r = float(r)
    except Exception:      # noqa: BLE001
        r = 1.0
    r = max(0.2, min(3.2, r))
    return round(0.62 * (r ** 0.5), 3)


def _element_color(el):
    """颜色取 elements.py 的全表（118 种），未知元素用中性灰。"""
    try:
        import elements as _E
        return _E.color_of(el, "#8c8c99")
    except Exception:      # noqa: BLE001
        pass
    table = {
        "H": "#e5e7eb", "C": "#374151", "N": "#3050f8", "O": "#dc2626",
        "F": "#90e050", "Na": "#c026d3", "Mg": "#facc15", "Al": "#1e40af",
        "Si": "#00aeef", "P": "#ff8000", "S": "#facc15", "Cl": "#1ff01f",
        "K": "#9333ea", "Ca": "#22c55e", "Ti": "#0ea5e9", "Mn": "#9c7ac7",
        "Fe": "#ea580c", "Co": "#f090a0", "Ni": "#50d050", "Cu": "#c88033",
        "Zn": "#7d80b0", "Sr": "#00c900", "Zr": "#10b981", "Ba": "#00c900",
        "Cs": "#57178f", "Pb": "#575961", "U": "#008fff",
    }
    return table.get(el, "#c8c8c8")


def geometry(_q):
    """本地渲染所需的完整几何（一次取回，之后拖动不再请求）。"""
    from .structure_display import view_geometry
    path, model = _model()
    return {**view_geometry(model, os.path.basename(path)), "source_path": path}


def view_export(body):
    """Export the edited structure using the current camera and display choices."""
    from pathlib import Path
    from uuid import uuid4
    from .export_destination import export_target

    path, model = _model()
    style = {"ballStick": "ball", "spaceFill": "space", "wireframe": "wire",
             "polyhedra": "poly"}.get(body.get("style"), "ball")
    three = body.get("three") is True
    width = max(520, min(2400, int(body.get("width", 1600))))
    height = max(460, min(1800, int(body.get("height", 1200))))
    zoom = float(body.get("zoom", 1))
    yaw, pitch = float(body.get("yaw", .6)), float(body.get("pitch", .35))
    if not all(__import__("math").isfinite(x) for x in (zoom, yaw, pitch)):
        raise ValueError("相机参数不是有限数值。")
    info_items = list(set(body.get("items", structurelib.SUMMARY_ITEMS)) & set(structurelib.SUMMARY_ITEMS))
    opts = {"width": width, "height": height, "style": style,
            "supersample": 1 if three else 2, "perspective": False,
            "show_cell": body.get("cell", True), "yaw": yaw, "pitch": pitch,
            "zoom": max(.25, min(6, zoom)), "show_moments": body.get("moments", True),
            "legend": body.get("legend") if body.get("legend") in {"right", "top", "bottom", "none"} else "right",
            "show_info": body.get("info", True) and bool(info_items), "info_items": info_items,
            "hide_elements": body.get("hidden", []), "title_text": str(body.get("title") or model.get("name") or "")[:90],
            "legend_labels": body.get("labels") if isinstance(body.get("labels"), dict) else {}}
    out_dir = Path(J.data_root(create=False)) / "导出"
    tag = "三视图" if three else "结构视角"
    name = f"{Path(path).stem}_{tag}_{uuid4().hex[:8]}.png"
    with export_target(out_dir, name) as (temporary, final):
        if three:
            opts.update(width=max(520, width // 3), zoom=1.0)
            structurelib.render_three_views(temporary, model, opts=opts)
        else:
            structurelib.render_structure(temporary, model, opts=opts)
    return {"path": str(final)}


def figure(q):
    """导出论文级多面体图（白底、晶胞框、坐标轴三角）。"""
    import time

    import polyrender
    from .export_destination import export_target

    p = cif_path()
    if not p:
        raise ValueError("还没有导入 CIF")
    w = int(float(q.get("w", ["2400"])[0]))
    h = int(float(q.get("h", ["1800"])[0]))
    w = max(400, min(6000, w))
    h = max(300, min(6000, h))
    cluster = str(q.get("cluster", [""])[0])
    cl = None
    if cluster and cluster not in ("", "none", "0"):
        cl = {"element": cluster, "shells": int(float(q.get("shells", ["1"])[0]))}
    base = os.path.splitext(os.path.basename(p))[0]
    out_dir = os.path.join(J.data_root(create=False), "导出")
    stamp = time.strftime("%Y%m%d-%H%M%S") + "-%03d" % (int(time.time() * 1000) % 1000)
    with export_target(out_dir, "%s_多面体_%s.png" % (base, stamp)) as (temporary, final):
        polyrender.render_poly(
            p, str(temporary), width=w, height=h,
            yaw_deg=float(q.get("yaw", ["24"])[0]),
            pitch_deg=float(q.get("pitch", ["16"])[0]),
            show_cell=q.get("cell", ["1"])[0] in ("1", "true", "yes"),
            show_axes=q.get("axes", ["1"])[0] in ("1", "true", "yes"),
            cluster=cl,
            supersample=int(float(q.get("ss", ["2"])[0]) or 1),
        )
    return {"path": str(final), "width": w, "height": h,
            "cluster": cluster or None,
            "supersample": int(float(q.get("ss", ["2"])[0]) or 1)}


def anim(q):
    """旋转 GIF：绕竖直轴转一圈，用于汇报/网页里的动态结构图。"""
    import time

    import polyrender
    from .export_destination import export_target

    p = cif_path()
    if not p:
        raise ValueError("还没有导入 CIF")
    w = max(320, min(1600, int(float(q.get("w", ["800"])[0]))))
    h = max(260, min(1600, int(float(q.get("h", ["680"])[0]))))
    frames = max(6, min(90, int(float(q.get("frames", ["36"])[0]))))
    cluster = str(q.get("cluster", [""])[0])
    cl = None
    if cluster and cluster not in ("", "none", "0"):
        cl = {"element": cluster, "shells": int(float(q.get("shells", ["1"])[0]))}
    base = os.path.splitext(os.path.basename(p))[0]
    out_dir = os.path.join(J.data_root(create=False), "导出")
    stamp = time.strftime("%Y%m%d-%H%M%S") + "-%03d" % (int(time.time() * 1000) % 1000)
    with export_target(out_dir, "%s_旋转图_%s.gif" % (base, stamp)) as (temporary, final):
        polyrender.render_anim(
            p, str(temporary), frames=frames, width=w, height=h,
            pitch_deg=float(q.get("pitch", ["16"])[0]),
            duration_ms=int(float(q.get("ms", ["90"])[0])),
            cluster=cl,
            supersample=int(float(q.get("ss", ["1"])[0]) or 1),
        )
    return {"path": str(final), "frames": frames, "width": w, "height": h,
            "bytes": final.stat().st_size}


def panels(q):
    """多面板出版图：小簇 / 大簇（可两种 CIF 并排），带 (A)(B)(C)(D) 角标。"""
    import time

    import polyrender
    from .export_destination import export_target

    raw = str(q.get("cifs", [""])[0]).strip()
    cifs = [c for c in raw.split("|") if c and os.path.isfile(c)]
    if not cifs:
        p0 = cif_path()
        if not p0:
            raise ValueError("还没有导入 CIF")
        cifs = [p0]

    shells = int(float(q.get("shells", ["2"])[0]))
    element = str(q.get("element", ["Si"])[0])
    cols = int(float(q.get("cols", [str(len(cifs))])[0]))
    w = int(float(q.get("w", ["2000"])[0]))
    h = int(float(q.get("h", ["900"])[0]))

    labels = "ABCDEFGH"
    panels = []
    col_titles = []
    use = cifs[:4]
    for cif in use:
        name = os.path.splitext(os.path.basename(cif))[0]
        col_titles.append(name.split("_")[0])
    # 行优先排布：第一行全是小簇，第二行全是大簇 —— 这样每列才是同一种矿物
    for level, (cap, sh) in enumerate((("Small cluster", 1),
                                       ("Large cluster", max(2, shells)))):
        for cif in use:
            panels.append({
                "src": cif, "label": "(%s)" % labels[len(panels)],
                "caption": cap,
                "opts": {"cluster": {"element": element, "shells": sh},
                         "show_cell": False},
            })

    out_dir = os.path.join(J.data_root(create=False), "导出")
    stamp = time.strftime("%Y%m%d-%H%M%S") + "-%03d" % (int(time.time() * 1000) % 1000)
    with export_target(out_dir, "多面板_%s.png" % stamp) as (temporary, final):
        polyrender.render_panels(str(temporary), panels, width=w, height=h, cols=cols,
                                 supersample=int(float(q.get("ss", ["2"])[0]) or 1),
                                 col_titles=col_titles if len(cifs) > 1 else None,
                                 title=str(q.get("title", [""])[0] or ""))
    return {"path": str(final), "panels": len(panels), "cifs": len(cifs)}


ROUTES = {
    ("GET", "/api/cif"): get_cif,
    ("POST", "/api/cif"): post_cif,
    ("GET", "/api/xrd"): xrd,
    ("GET", "/api/xrd/compare"): compare,
    ("GET", "/api/structure/geometry"): geometry,
    ("POST", "/api/structure/view-export"): view_export,
    ("GET", "/api/structure/figure"): figure,
    ("GET", "/api/structure/panels"): panels,
    ("GET", "/api/structure/anim"): anim,
}
