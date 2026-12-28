# -*- coding: utf-8 -*-
"""/api/state | /api/add | /api/active | /api/remove | /api/clear"""
import os

import jws2csv as J

from core import settings
from .ternary_table import chart_hint
from .core import STATE, SPECTRUM_EXT, list_files, reload_session, save_session


def get_state(_q):
    root = settings.data_status()
    common = dict(theme=STATE["theme"], version=J._MANUAL_VERSION)
    if not root["available"]:
        return dict(common, files=[], active=None, data_issue=root)
    reload_session(pending_only=True)
    return dict(common, files=list_files(), active=STATE["active"], **chart_hint(STATE["active"]))


def _import_dir(path, limit=3000):
    """递归收一个目录里的**所有**文件。

    以前只收光谱扩展名，结果用户的数据包里 .cif / 索引 .csv 全被吞掉，
    左侧树里只剩几个 .jws —— 用户的原话是「所有文件都要显示」。
    """
    out = []
    for root, dirs, names in os.walk(path):
        dirs[:] = [d for d in sorted(dirs) if not d.startswith(".")]
        for name in sorted(names):
            if name.startswith(".") or name.lower().endswith((".tmp", ".log")):
                continue
            out.append(os.path.join(root, name))
            if len(out) >= limit:
                return out
    return out


def _import_zip(zip_path, limit=3000):
    """把 zip 解到 工具数据/导入包/<名字>/ 再当目录收。已解过就复用。"""
    import zipfile

    stem = os.path.splitext(os.path.basename(zip_path))[0]
    dest = os.path.join(J.data_root(), "导入包", stem)
    if not os.path.isdir(dest):
        os.makedirs(dest, exist_ok=True)
        with zipfile.ZipFile(zip_path) as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                # 防 zip-slip：只取文件名，丢掉任何 ../ 路径
                name = os.path.basename(info.filename)
                if not name:
                    continue
                with zf.open(info) as src, open(os.path.join(dest, name), "wb") as dst:
                    dst.write(src.read())
    return _import_dir(dest, limit)


def add_selected(body):
    # The project materializer calls post_add directly. Its internal copies
    # must never become personal recent-file entries.
    from .routes_desktop import PROJECT_LOCK
    from .routes_sys import recent_snapshot
    with PROJECT_LOCK:
        if "recent_revision" in body:
            current = recent_snapshot()
            paths = body.get("paths")
            if (body["recent_revision"] != current["revision"] or not isinstance(paths, list)
                    or len(paths) != 1 or paths[0] not in current["items"]):
                raise ValueError("数据目录或最近记录已变化，请重新打开列表。")
            if not os.path.isfile(paths[0]):
                raise ValueError("文件不存在或当前无法访问，请重新选择。")
            return post_add(body, remember=True)
        return post_add(body, remember=body.get("remember", True) is True)


def post_add(body, *, remember=False):
    selected = []
    added = []
    notes = []
    for p in body.get("paths", []):
        p = os.path.abspath(str(p))
        if os.path.isdir(p):
            got = _import_dir(p)
            notes.append("%s：%d 个文件" % (os.path.basename(p), len(got)))
            for f in got:
                if f not in STATE["files"]:
                    STATE["files"].append(f)
                    added.append(f)
        elif p.lower().endswith(".zip") and os.path.isfile(p):
            got = _import_zip(p)
            notes.append("%s：解出 %d 个文件" % (os.path.basename(p), len(got)))
            for f in got:
                if f not in STATE["files"]:
                    STATE["files"].append(f)
                    added.append(f)
        elif os.path.isfile(p):
            if p not in STATE["files"]:
                STATE["files"].append(p)
                added.append(p)
            if remember:
                selected.append(p)
    if "recent_revision" in body and selected:
        STATE["active"] = selected[0]
    elif added and not STATE["active"]:
        STATE["active"] = added[0]
    if selected:
        from .routes_sys import remember_selected
        remember_selected(selected)
    save_session()
    return {"files": list_files(), "active": STATE["active"],
            "added": len(added), "notes": notes, **chart_hint(STATE["active"])}


def post_active(body):
    p = os.path.abspath(str(body.get("path") or ""))
    if p in STATE["files"]:
        STATE["active"] = p
    save_session()
    return {"active": STATE["active"], **chart_hint(STATE["active"])}


def post_remove(body):
    p = os.path.abspath(str(body.get("path") or ""))
    if p in STATE["files"]:
        STATE["files"].remove(p)
        if STATE["active"] == p:
            STATE["active"] = STATE["files"][0] if STATE["files"] else None
    save_session()
    return {"files": list_files(), "active": STATE["active"], **chart_hint(STATE["active"])}


TEXT_EXT = (".csv", ".txt", ".dat", ".tsv", ".xy", ".asc", ".dpt")


def table(q):
    """前 N 行原始数据，给底部"工作表"用。

    以前只读 STATE["active"]：活动文件是 .jws（二进制）时，整页全是乱码。
    现在优先用 path 参数，并且只接受文本类扩展名。
    """
    from .curve_query import table_path
    from .routes_table_export import _read
    path = table_path(q)
    if not path:
        raise ValueError("no active file")
    if not str(path).lower().endswith(TEXT_EXT):
        raise ValueError("这个文件不是文本表（%s），换一个 CSV" % os.path.splitext(str(path))[1])
    try:
        limit = max(1, min(2000, int(q.get("rows", ["200"])[0])))
    except Exception:      # noqa: BLE001
        limit = 200
    header, body = _read(path, limit)
    return {"header": header, "rows": body, "shown": len(body), "limit": limit, "path": path}


def pick(_q):
    """在本机弹出系统文件对话框，返回选中的路径。

    对话框由后端（Python 侧）弹，Flutter 只发起请求 —— 这样前端不用引
    file_selector 之类的插件，保持零第三方包。
    Tk 在 Windows 上允许在非主线程创建独立解释器；这里每次调用自建自销。
    """
    kind = str(_q.get("kind", ["spectrum"])[0]).lower()
    if kind == "rruff":
        title, ftypes = "RRUFF ZIP", [("RRUFF","*.zip")]
    elif kind == "ternary":
        title = "选择三元成分表"
        ftypes = [("三列组分及可选的分组", "*.csv *.txt *.tsv *.dat")]
    elif kind == "vendor_results":
        from workbench.method_fields import EXCHANGE
        title, ftypes = "选择厂商定量结果表", [("结果表", " ".join("*" + s for s in sorted(EXCHANGE)))]
    elif kind == "pls_model":
        title, ftypes = "选择 PLS1 模型文件", [("PLS1 模型记录", "*.json")]
    elif kind == "instrument_status":
        title, ftypes = "选择本机仪器状态快照", [("状态快照", "*.json")]
    elif kind == "instrument_method":
        from workbench.method_fields import EXCHANGE, OPAQUE
        title, ftypes = "选择仪器方法", [
            ("参数交换表", " ".join("*" + s for s in sorted(EXCHANGE))),
            ("原始方法附件（仅归档）", " ".join("*" + s for s in sorted(OPAQUE)))]
    elif kind == "extension":
        title, ftypes = "选择扩展清单", [("JSON 清单","*.json")]
    elif kind == "project":
        title, ftypes = "选择科研项目包", [("科研项目包","*.crystalproject")]
    elif kind == "backup":
        title, ftypes = "选择样品库备份", [("样品库","*.crystalbackup")]
    elif kind == "photo":
        title, ftypes = "选择包裹体照片", [("照片","*.jpg *.jpeg *.png")]
    elif kind == "spectroscopy":
        from workbench import analysis
        title = "选择红外、拉曼或 UV–Vis–NIR 光谱"
        formats = analysis.TEXT | analysis.SPECTRUM | analysis.opus.SUFFIXES
        ftypes = [("光谱", " ".join("*" + s for s in sorted(formats))),
                  ("Bruker OPUS · 含数字扩展名", "*.opus *.0 *.1 *.0000 *.? *.?? *.??? *.???? *.????? *.??????"),
                  ("所有文件", "*.*")]
    elif kind == "xrd":
        from workbench import analysis
        title = "选择粉末衍射数据"
        formats = analysis.TEXT | analysis.SPECTRUM | analysis.gsas_std.SUFFIXES
        ftypes = [("粉末衍射", " ".join("*" + s for s in sorted(formats))),
                  ("GSAS 单 BANK · CONST STD", "*.gsa *.gsas *.raw"), ("所有文件", "*.*")]
    elif kind == "cif":
        title = "选择 CIF 结构文件"
        ftypes = [("CIF 文件", "*.cif *.cif2"), ("所有文件", "*.*")]
    elif kind == "dir":
        title = "选择数据包 / 目录"
        ftypes = [("所有文件", "*.*")]
    elif kind == "project_auto":
        from workbench import analysis, import_advisor
        title = "选择数据文件 · 自动识别"
        formats = (analysis.TEXT | analysis.SPECTRUM | analysis.STRUCTURE |
                   analysis.gsas_std.SUFFIXES | analysis.opus.SUFFIXES | set(import_advisor.PHOTOS))
        ftypes = [("科研数据与照片", " ".join("*" + s for s in sorted(formats))),
                  ("Bruker OPUS · 含数字扩展名", "*.opus *.0 *.1 *.0000 *.? *.?? *.??? *.???? *.????? *.??????"),
                  ("所有文件", "*.*")]
    elif kind == "project_table":
        from workbench import analysis
        title = "选择普通表格"
        ftypes = [("科研表格", " ".join("*" + s for s in sorted(analysis.TEXT | {".xlsx"}))),
                  ("Excel 工作簿", "*.xlsx"), ("所有文件", "*.*")]
    elif kind == "csv":
        # 标定曲线 / 峰位表 / 参考谱：界面里要的是"选一个表格"，不是整谱
        title = "选择表格文件（CSV/TXT）"
        ftypes = [("表格", "*.csv *.txt *.dat *.tsv"), ("所有文件", "*.*")]
    else:
        title = "选择数据文件"
        ftypes = [("光谱 / 数据表 / 数据包", " ".join("*" + suffix for suffix in (*SPECTRUM_EXT, ".zip"))),
                  ("所有文件", "*.*")]

    # dry=1 只回显配置、不弹窗——自动化测试用，避免挂起
    if _q.get("dry", ["0"])[0] in ("1", "true", "yes"):
        return {"dry": True, "title": title,
                "filetypes": [[a, b] for a, b in ftypes],
                "paths": []}

    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    try:
        root.attributes("-topmost", True)
    except Exception:      # noqa: BLE001
        pass
    try:
        if kind == "dir":
            one = filedialog.askdirectory(parent=root, title=title)
            picked = ([one] if one else [])
        elif kind in ("pls_model", "ternary"):
            one = filedialog.askopenfilename(parent=root, title=title, filetypes=ftypes)
            picked = [one] if one else []
        else:
            picked = filedialog.askopenfilenames(
                parent=root, title=title, filetypes=ftypes)
    finally:
        try:
            root.destroy()
        except Exception:      # noqa: BLE001
            pass
    return {"paths": list(picked or [])}


def post_clear(_body):
    STATE["files"].clear()
    STATE["active"] = None
    save_session()
    return {"files": [], "active": None}


ROUTES = {
    ("GET", "/api/state"): get_state,
    ("POST", "/api/add"): add_selected,
    ("POST", "/api/active"): post_active,
    ("POST", "/api/remove"): post_remove,
    ("GET", "/api/table"): table,
    ("GET", "/api/pick"): pick,
    ("POST", "/api/clear"): post_clear,
}
