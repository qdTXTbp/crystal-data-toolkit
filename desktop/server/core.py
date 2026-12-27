# -*- coding: utf-8 -*-
"""进程内状态 + 几个公共辅助（被 routes_* 共用）。"""
import base64
from functools import wraps
from threading import RLock
from pathlib import Path
from core import curve_import, settings
import os
import tempfile

import jws2csv as J

try:
    import structurelib
except Exception:      # noqa: BLE001
    structurelib = None

WEBUI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "webui")
def _initial_theme():
    try:
        return "dark" if str(J._load_settings().get("theme")) == "dark" else "light"
    except Exception:      # noqa: BLE001
        return "light"


def _session_path():
    return os.path.join(J.data_root(), "会话.json")


_waiting_for_root = False


def _load_session():
    global _waiting_for_root
    try:
        import json
        with open(_session_path(), "r", encoding="utf-8") as fh:
            d = json.load(fh)
        files = [p for p in (d.get("files") or []) if os.path.isfile(p)]
        active = d.get("active") if d.get("active") in files else (files[0] if files else None)
        return files, active
    except settings.DataRootUnavailable:
        _waiting_for_root = True
        return [], None
    except Exception:      # noqa: BLE001
        return [], None


def save_session():
    """把当前文件列表写到 工具数据/会话.json —— 打包版每次启动都新起后端，
    不落盘的话"上次加的文件"一关就没了。"""
    try:
        import json
        with open(_session_path(), "w", encoding="utf-8") as fh:
            json.dump({"files": STATE["files"], "active": STATE["active"]}, fh,
                      ensure_ascii=False, indent=1)
    except Exception:      # noqa: BLE001
        pass


_FILES0, _ACTIVE0 = _load_session()
STATE = {"files": _FILES0, "active": _ACTIVE0, "theme": _initial_theme()}


# The HTTP server is threaded. A source switch, edit and snapshot selection
# must agree on one (CIF, working model, history) tuple. Rendering a captured
# model runs outside this lock and never modifies it in place.
_structure_lock = RLock()


def structure_locked(fn):
    @wraps(fn)
    def guarded(*args, **kwargs):
        with _structure_lock:
            return fn(*args, **kwargs)
    return guarded


@structure_locked
def reload_session(*, pending_only=False):
    global _waiting_for_root
    if pending_only and not _waiting_for_root:
        return
    _waiting_for_root = False
    files, active = _load_session()
    STATE.update(files=files, active=active, cif=None, edit_model=None, edit_undo=[], edit_redo=[])


def list_files():
    out = []
    for p in STATE["files"]:
        try:
            st = os.stat(p)
            out.append({"path": p, "name": os.path.basename(p),
                        "kind": os.path.splitext(p)[1].lstrip(".").upper(),
                        "size": st.st_size,
                        "dir": os.path.dirname(p)})
        except OSError:
            out.append({"path": p, "name": os.path.basename(p), "kind": "?",
                        "size": 0, "dir": os.path.dirname(p)})
    return out


def _series_from_spectrum(path, palette=None):
    """JWS（OLE2 二进制）以及其它由 Spectrum 认识的格式，走这条。

    之前所有文件一律喂给 load_csv_series，.jws 读成文本当然没有数值，
    于是每一台仪器导出的 .jws 都报"文件里没有找到可用的数值数据"。
    """
    axis, source = J.read_any_series(path)
    rows = []
    for i, (label, xs, ys) in enumerate(source):
        n = min(len(xs), len(ys))
        if n < 3:
            continue
        rows.append((str(label or ("通道 %d" % (i + 1))), list(xs[:n]), list(ys[:n])))
    if not rows:
        raise ValueError("文件里没有可用的数值数据")
    return axis, [(lab, x, y, J.overlay_color(i, palette))
                  for i, (lab, x, y) in enumerate(rows)]


def _looks_like_spectrum(xs, min_pts=8):
    """首列必须是单调递增（或递减）的数值，否则不是光谱。

    审查里发现：把 CIF 索引表（mineral/formula/...）拖进来，
    它被当成 8 条光谱画了出去。这里挡在入口。
    """
    try:
        vals = [float(v) for v in xs]
    except Exception:      # noqa: BLE001
        return False
    if len(vals) < min_pts:
        return False
    diffs = [vals[i + 1] - vals[i] for i in range(len(vals) - 1)]
    inc = all(d > 0 for d in diffs)
    dec = all(d < 0 for d in diffs)
    return inc or dec


class NotASpectrum(ValueError):
    """文件能读，但不是光谱（例如索引表 / 参数表）。"""


def _opus_path(path):
    from workbench.opus import is_opus
    return is_opus(Path(path).suffix)


def _is_spectrum(path):
    return str(path).lower().endswith(SPECTRUM_EXT) or _opus_path(path)


def series(path, palette=None, strict=False, *, calibration=False, all_traces=False):
    ext = os.path.splitext(path)[1].lower()
    if ext in curve_import.TEXT:
        file = Path(path)
        content = file.read_bytes()
        if not content.startswith(b"\xd0\xcf\x11\xe0"):
            mapping = None
            if file.parent.parent.parent == Path(J.data_root()) / "项目":
                from .routes_desktop import store
                mapping = store().mapping_for(file.parent.parent.name, file.parent.name, content)
            curve = curve_import.parse(content, mapping=mapping, monotonic=not calibration)
            xlabel, xs, channels = curve.values()
            return xlabel, [(lab, xs, ys, J.overlay_color(i, palette))
                            for i, (lab, ys) in enumerate(channels)]
    elif _is_spectrum(path):
        file = Path(path)
        if (ext == ".spc" or _opus_path(file)) and file.parent.parent.parent == Path(J.data_root()) / "项目":
            # A materialized original still contains the unselected traces.
            from .routes_desktop import store, _read_asset
            from workbench import analysis
            db = store()
            project, key = file.parent.parent.name, file.parent.name
            asset = db.asset(project, key)
            if asset["suffix"] != ext or _read_asset(file) != asset["content"]:
                raise ValueError("仪器快照已更改，请从样品库重新打开。")
            xlabel, xs, channels = analysis.read_series(asset)
            if not all_traces and len(channels) > 1:
                raise ValueError("此操作只处理一条谱。请在样品库中明确选择要分析的通道。")
            return xlabel, [(lab, xs, ys, J.overlay_color(i, palette))
                            for i, (lab, ys) in enumerate(channels)]
        if _opus_path(file):
            raise ValueError("请在样品库中选择并保存 OPUS 谱块与帧，再从样品打开。")
        xlabel, rows = _series_from_spectrum(path, palette)
        if ext == ".spc" and not all_traces and len(rows) > 1:
            raise ValueError("请在样品库中选择单条 SPC 子谱后执行该操作。")
        if strict and not _looks_like_spectrum(rows[0][1], min_pts=3):
            raise NotASpectrum("曲线横坐标必须严格单调。")
        return xlabel, rows
    try:
        xlabel, rows = J.load_csv_series(path)
    except Exception as exc:      # noqa: BLE001
        # 只有"看起来像二进制谱"的才回退到 Spectrum；纯文本表格读不出来就如实报错，
        # 不然 .csv 索引表会冒出"不是有效的 OLE2 文档"这种误导人的消息。
        head = b""
        try:
            with open(path, "rb") as fh:
                head = fh.read(8)
        except OSError:
            pass
        if head[:4] == b"\xd0\xcf\x11\xe0":
            spec = J.Spectrum(path)
            xs = list(spec.x_values())
            return spec.axis_name(), [
                ("通道 %d" % (i + 1), xs, list(ys), J.overlay_color(i, palette))
                for i, ys in enumerate(spec.y_data or [])
            ]
        raise exc if isinstance(exc, Exception) else ValueError("读不了这个文件")
    # 审查发现：索引表/参数表也会被当光谱画。首列不单调就直接说清楚。
    # 只在画图路径（strict）拦：标定表等 2 列表格仍要能读。
    if strict and rows and not _looks_like_spectrum(rows[0][1]):
        raise NotASpectrum(
            "「%s」不是光谱数据（首列需要单调递增的数值）。\n"
            "如果它是表格/索引，请用「视图 → 工作表」查看。" % os.path.basename(path))

    # 颜色必须给：render_png 在 col 为 None 时不画线（只剩峰标注）
    return xlabel, [(lab, xs, ys, J.overlay_color(i, palette))
                    for i, (lab, xs, ys) in enumerate(rows)]


def plot_from(q):
    """把查询参数翻译成 render_png / analyze_peaks 认的 plot 字典。

    只认白名单里的键，值非法就忽略——前端传什么都不会把出图搞崩。
    """
    plot = {}
    try:
        sw = q.get("smooth", [None])[0]
        if sw not in (None, ""):
            plot["smooth_window"] = max(1, min(101, int(float(sw))))
    except Exception:      # noqa: BLE001
        pass
    for key, target in (("baseline", "baseline"), ("normalize", "normalize"),
                        ("ir", "ir_correct"), ("smooth_mode", "smooth_mode")):
        val = q.get(key, [None])[0]
        if val not in (None, "", "none") or key == "baseline":
            if val not in (None, ""):
                plot[target] = val
    if q.get("despike", ["0"])[0] in ("1", "true", "yes"):
        plot["despike"] = True
    # 高级设置：峰参数、坐标轴、图面
    try:
        if q.get("pthr", [None])[0] not in (None, ""):
            plot["peak_thresh_pct"] = max(0.1, min(100.0, float(q["pthr"][0])))
        if q.get("pdist", [None])[0] not in (None, ""):
            plot["peak_min_dist"] = max(0.1, float(q["pdist"][0]))
    except Exception:      # noqa: BLE001
        pass
    for key, target in (("ymin", "y_min"), ("ymax", "y_max")):
        try:
            raw = q.get(key, [None])[0]
            if raw not in (None, ""):
                plot[target] = float(raw)
        except Exception:      # noqa: BLE001
            pass
    for key, target in (("grid", "show_grid"), ("title", "show_title"),
                        ("yticks", "show_y_ticks"), ("tickin", "tick_in"),
                        ("minor", "minor_ticks"), ("frame", "frame_box")):
        raw = q.get(key, [None])[0]
        if raw not in (None, ""):
            plot[target] = raw in ("1", "true", "yes")
    for key, target in (("xlab", "x_label"), ("ylab", "y_label"),
                        ("ttl", "title_text"),
                        ("palette", "palette"), ("preset", "preset")):
        raw = q.get(key, [None])[0]
        if raw not in (None, ""):
            plot[target] = raw
    return plot


def preview(path, w, h, mode, xmin=None, xmax=None, meta=False, extra=None):
    """返回 PNG 字节；meta=True 时返回 {png(base64), geom} 供前端做坐标换算。"""
    pal = (extra or {}).get("palette")
    xlabel, ser = series(path, pal, strict=True, all_traces=True)
    from .curve_query import axis_unit, clipped, figure_options
    if xmin is not None and xmax is not None:
        ser = clipped(ser, (xmin, xmax), 2)
    if not ser:
        raise ValueError("empty spectrum")
    plot = figure_options(extra or {}, (xmin, xmax), mode)
    with tempfile.TemporaryDirectory(prefix="crystal-plot-") as directory:
        tmp = os.path.join(directory, "_webui_preview.png")
        # 2 倍渲染再缩回：字体是固定像素，1 倍时标题过大
        title = plot.get("title_text") or os.path.splitext(os.path.basename(path))[0]
        geom = J.render_png(tmp, ser, title,
                            plot.get("x_label") or xlabel or "X", plot.get("y_label") or "Intensity",
                            plot=plot, width=w * 2, height=h * 2, return_geometry=True)
        with open(tmp, "rb") as fh:
            data = fh.read()
    if meta:
        return {"png": base64.b64encode(data).decode("ascii"), "geom": geom,
                "xlabel": xlabel or "", "x_unit": axis_unit(xlabel)}
    return data


def cif_path():
    """当前该用哪个 CIF：用户导入的优先，否则回落到 工具数据/晶体结构 里的第一个。"""
    p = STATE.get("cif")
    if p:
        # Losing an explicit source must not silently select another sample.
        return p if os.path.isfile(p) else None
    folder = os.path.join(J.data_root(), "晶体结构")
    if os.path.isdir(folder):
        for f in sorted(os.listdir(folder)):
            if f.lower().endswith(".cif"):
                return os.path.join(folder, f)
    return None


SPECTRUM_EXT = (".csv", ".jws", ".jrs", ".spc", ".jdx", ".dx", ".txt", ".dat",
                ".asc", ".xy", ".tsv", ".dpt", ".xlsx", ".xlsm")


def active_spectrum(q=None):
    """当前曲线无效时向用户报告，禁止回退到另一个样品。"""
    act = STATE.get("active")
    expected = (q or {}).get("expected", [None])[0]
    if expected is not None and (expected != act or not _is_spectrum(expected)):
        raise ValueError("当前曲线已切换或不是光谱，请重新选择文件。")
    if act and _is_spectrum(act):
        return act
    for p in STATE.get("files") or []:
        if not _is_spectrum(p):
            continue
        try:
            _x, ser = series(p)
            if ser and len(ser[0][1]) >= 3:
                return p
        except Exception:      # noqa: BLE001
            continue
    raise ValueError("没有可用的光谱：先导入一条 .jws/.csv 谱")


def structure_poly(w, h, style="poly", cluster=None, shells=1, yaw=24.0, pitch=16.0, *, query=None):
    """论文级多面体渲染（polyrender）。"""
    import polyrender

    from .routes_structure import _active_model
    path, model = _active_model(query or {})
    cl = None
    if cluster and cluster not in ("", "none", "0"):
        cl = {"element": cluster, "shells": int(shells)}
    with tempfile.TemporaryDirectory(prefix="crystal-poly-") as folder:
        target = Path(folder) / "view.png"
        polyrender.render_poly(
            model, str(target), width=w, height=h, yaw_deg=float(yaw), pitch_deg=float(pitch),
            show_cell=True, show_axes=True, cluster=cl, bg=(255, 255, 255))
        return target.read_bytes(), os.path.basename(path)


def structure_png(w, h, meta=False, view=None, *, query=None):
    if structurelib is None:
        raise RuntimeError("structurelib missing")
    from .routes_structure import _active_model
    path, model = _active_model(query or {})
    opts = {"width": w, "height": h}
    # 视角参数：界面上拖动旋转/滚轮缩放都通过它回到后端重绘
    if view:
        for k in ("yaw", "pitch", "zoom", "pan_x", "pan_y"):
            if view.get(k) is not None:
                opts[k] = float(view[k])
    with tempfile.TemporaryDirectory(prefix="crystal-preview-") as folder:
        target = Path(folder) / "view.png"
        geo = structurelib.render_structure(str(target), model, opts=opts, return_geometry=True)
        data = target.read_bytes()
    if not meta:
        return data, os.path.basename(path)
    atoms = []
    for a in (geo.get("atoms") or []):
        idx = a.get("index")
        el = a.get("element") or ""
        if idx is None or not el:
            continue
        atoms.append({"i": idx, "el": el,
                      "x": round(float(a.get("x", 0)), 1),
                      "y": round(float(a.get("y", 0)), 1),
                      "r": round(float(a.get("r", 0)), 2)})
    return {"png": base64.b64encode(data).decode("ascii"),
            "geom": {"width": geo.get("width"), "height": geo.get("height"),
                     "atoms": atoms},
            "name": os.path.basename(path)}
