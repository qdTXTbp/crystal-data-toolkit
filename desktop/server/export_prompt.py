"""Plan an explicit desktop export before its handler runs. No output is written here."""
from dataclasses import dataclass
import os
from pathlib import Path, PureWindowsPath
import re
from threading import Lock


@dataclass(frozen=True)
class Plan:
    folder: bool
    name: str = ""


_FOLDER = Plan(True)
_PICKER = Lock()
_INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f\u202a-\u202e\u2066-\u2069]')
_DEVICE = re.compile(r"(?:CON|PRN|AUX|NUL|CLOCK\$|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9¹²³])", re.I)


def _reserved(part):
    return bool(_DEVICE.fullmatch(part.split(".", 1)[0].rstrip(" ")))


def _file(name, suffix):
    # Suggestions are leaf names even if a label is itself a path.
    leaf = _INVALID.sub("_", name).strip(" .")[:100].rstrip(" .") or "导出"
    if _reserved(leaf):
        leaf = "_" + leaf
    return Plan(False, f"{leaf}.{suffix}")


def _value(arg, key, default=""):
    value = arg.get(key)
    if isinstance(value, list):
        value = value[0] if value else default
    return value if isinstance(value, str) else default


def _source(arg):
    for key in ("_source_name", "expected", "path"):
        if value := _value(arg, key):
            return PureWindowsPath(value).stem
    return ""


def _named(arg, label, suffix):
    source = _source(arg)
    if not source:
        for key in ("result", "asset", "job", "id", "project"):
            if value := _value(arg, key):
                source = value[:12]
                break
    return _file(f"{source}_{label}" if source else label, suffix)


def _get(path, arg):
    save = _value(arg, "save") in ("1", "true", "yes")
    fmt = _value(arg, "fmt", "png").lower()
    if path == "/api/export":
        # These two branches write files even without save=1.
        if fmt == "peaks":
            return _named(arg, "峰表", "csv")
        if fmt == "xlsx" or save and fmt in ("png", "svg", "pdf", "csv"):
            return _named(arg, "光谱", fmt)
    if path == "/api/report":
        return _named(arg, "分析报告", "html")
    if path == "/api/chart/export" and fmt in ("png", "svg", "pdf"):
        kind = _value(arg, "type", "chart")
        captions = {"chart": "图表", "line": "折线图", "stem": "峰棒图", "scatter": "散点图",
                    "bar": "峰强柱状图", "box": "箱线图", "waterfall": "瀑布图", "mirror": "镜像图",
                    "polar": "极坐标图", "diffraction": "衍射图", "heatmap": "强度热图", "ternary": "三元成分图"}
        return _file(_value(arg, "title") or captions.get(kind, "图表"), fmt)
    if path == "/api/tool" and save and _value(arg, "name") in ("cluster", "identify_batch"):
        return _file("聚类分析_分组" if _value(arg, "name") == "cluster" else "批量鉴定", "csv")
    if path == "/api/molecule" and save:
        return _file(_value(arg, "name") or "分子结构", "svg" if fmt == "svg" else "png")
    if path == "/api/structure/export" and save:
        fmt = _value(arg, "fmt", "cif").lower()
        if fmt in ("cif", "html"):
            name = _value(arg, "name")
            if name and name != "edited":
                return _file(name, fmt)
            return _named(arg, "编辑结构", fmt)
    if path == "/api/structure/figure":
        return _named(arg, "多面体", "png")
    if path == "/api/structure/anim":
        return _named(arg, "旋转图", "gif")
    if path == "/api/structure/panels":
        if arg.get("preview") == ["1"]:
            # routes_structure.panels validates the complete preview contract,
            # renders in memory and cannot reach a destination on this branch.
            return None
        return _file("多面板", "png")
    if path == "/api/desktop/project/publication" and _value(arg, "preview") != "1":
        return _named(arg, "出版图表", "zip")
    if path == "/api/desktop/project/report":
        return _named(arg, "样品分析报告", "html")
    if path in ("/api/desktop/project/csv", "/api/desktop/project/json"):
        return _named(arg, "分析结果", path.rsplit("/", 1)[1])
    return None


_SERIES = {
    "project/spc/export": "SPC序列",
    "project/opus/export": "OPUS序列",
    "project/jws/export": "JWS信号",
    "project/jcamp/export": "JCAMP谱块",
    "project/text/export": "文本信号",
}


def plan_for(method, path, arg):
    """Pure routing policy. Optional _source_name supplies a server-known input name."""
    if not isinstance(arg, dict):
        return None
    if method == "GET":
        return _get(path, arg)
    if method != "POST":
        return None
    if path == "/api/batch/start":
        return _FOLDER
    if path == "/api/structure/view-export":
        label = "三视图" if arg.get("three") is True else "结构视角"
        return _named(arg, label, "png")
    if not path.startswith("/api/desktop/"):
        return None
    route = path.removeprefix("/api/desktop/")
    action = arg.get("action")
    if route == "references":
        if action == "rruff":
            if arg.get("op") == "columns":
                return _file("IMA-选列", "csv")
            if arg.get("op") == "saveMany":
                return _FOLDER
            if arg.get("op") == "save":
                from workbench.rruff_site import leaf
                name = leaf("", _value(arg, "name"))
                if not name:
                    raise ValueError("请先核对 RRUFF 附件名称。")
                stem, _, suffix = name.rpartition(".")
                return _file(stem, suffix.lower())
            return None
        if action == "export":
            return _file("参考库收藏", "json")
        if action == "save" and arg.get("format") in ("cif", "json", "csv", "yml", "ris"):
            title = _value(arg, "source") + "-" + _value(arg, "id")
            return _file(title, arg["format"])
        return None
    if route == "figures/proof" and action == "choose":
        tag = {"publication": "出版图表", "report": "样品报告", "panels": "多子图", "workflow": "工作流报告"}.get(_value(arg, "kind"))
        if tag:
            from .figure_delivery import suggested_label
            suffix = "html" if arg["kind"] == "report" else "zip"
            suggested = suggested_label(arg)
            return _file(suggested or tag, suffix)
    if route in _SERIES:
        return _named(arg, _SERIES[route], "zip")
    if route == "project/issues":
        return _named(arg, "导入质检", "csv")
    if route == "project/archive":
        if action == "backup":
            return _file("样品库", "crystalbackup")
        if action == "diagnostics":
            return _file("脱敏诊断", "json")
    if route == "spectroscopy/drift" and arg.get("export") is True:
        return _named(arg, "光谱定量-质控趋势", "csv")
    if route == "instruments/method/export":
        if arg.get("format") == "json":
            return _named(arg, "仪器方法", "json")
        if arg.get("format") == "original":
            return _FOLDER
    if route == "instruments/compare" and action == "original":
        return _FOLDER
    if route == "extensions" and action == "materialize" and arg.get("kind") == "export":
        # Parser and algorithm materialization only creates an internal derived asset.
        fmt = arg.get("format")
        return _named(arg, "扩展", fmt) if fmt in ("csv", "tsv", "xy", "jsonl") else _FOLDER
    if route == "workflows/groups" and action == "export_start":
        return _FOLDER
    if action != "export":
        return None
    if route == "spectroscopy/workspace" and arg.get("format") in ("csv", "svg"):
        return _named(arg, "光谱选区", arg["format"])
    if route == "spectroscopy/window":
        return _FOLDER if arg.get("background") is True else _named(arg, "谱图实测点", "csv")
    if route == "workflows/groups":
        return _named(arg, "工作流报告", "zip")
    if route == "project/batch":
        return _named(arg, "批次图表", "zip")
    if route == "figures":
        return _named(arg, "多子图", "zip")
    if route == "project/protection":
        return _named(arg, "科研项目", "crystalproject")
    if route == "crystallography/gsas":
        return _named(arg, "GSAS", "xye")
    if route == "learning":
        return _file("使用说明书与实操课程", "html")
    return None


def _validate(selection, plan):
    """Validate the native selection before returning it; the writer must still use exclusive creation."""
    raw = os.fspath(selection)
    if not isinstance(raw, str) or raw.startswith(("\\", "//")):
        raise ValueError("请选择本机磁盘中的绝对路径。")
    parts = raw.replace("\\", "/").split("/")
    if os.name == "nt" and not re.fullmatch("[A-Za-z]:", parts[0]):
        raise ValueError("请选择本机磁盘中的绝对路径。")
    for part in parts[1:]:
        if part and (part.endswith((" ", ".")) or _INVALID.search(part) or _reserved(part)
                     or len(part.encode("utf-16-le")) > 510):
            raise ValueError("路径中含有非法字符、设备名或过长的名称，请重新选择。")
    target = Path(raw)
    if not target.is_absolute() or ".." in target.parts:
        raise ValueError("请选择本机磁盘中的绝对路径。")
    directory = target if plan.folder else target.parent
    if not directory.is_dir() or directory.resolve(strict=True) != directory:
        raise ValueError("请选择已存在且未重定向的文件夹。")
    if not plan.folder:
        if not parts[-1]:
            raise ValueError("请输入导出文件名。")
        suffix = Path(plan.name).suffix
        if not suffix or target.suffix.casefold() != suffix.casefold():
            raise ValueError(f"文件格式与导出内容不符，请使用 {suffix} 后缀。")
        # lstat sees broken links too. Permission errors must not imply a free name.
        try:
            target.lstat()
        except FileNotFoundError:
            pass
        else:
            raise ValueError("该名称已存在。为保留原件和已有结果，请输入新的文件名。")
    return target


def ask(plan):
    """Open a native Tk selector only for an explicit desktop request. Cancel means no export."""
    import tkinter as tk
    from tkinter import filedialog, messagebox

    with _PICKER:
        root = tk.Tk()
        try:
            root.withdraw()
            try:
                root.attributes("-topmost", True)
            except tk.TclError:
                pass
            while True:
                if plan.folder:
                    raw = filedialog.askdirectory(parent=root, title="选择导出文件夹", mustexist=True)
                else:
                    suffix = Path(plan.name).suffix
                    raw = filedialog.asksaveasfilename(
                        parent=root, title="另存为", initialfile=plan.name, defaultextension=suffix,
                        filetypes=[(suffix[1:].upper() + " 文件", "*" + suffix)], confirmoverwrite=False)
                if not raw:
                    return None
                try:
                    return _validate(raw, plan)
                except (ValueError, OSError, RuntimeError) as exc:
                    reason = str(exc) if isinstance(exc, ValueError) else "无法检查所选位置，请检查目录和访问权限。"
                    if not messagebox.askretrycancel("无法保存到该位置", reason, parent=root):
                        return None
        finally:
            root.destroy()
