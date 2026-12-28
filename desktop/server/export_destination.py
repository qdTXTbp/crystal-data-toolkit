"""A destination picked by the local UI belongs to one export only."""
from collections import OrderedDict
from threading import Lock
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import stat
from tempfile import TemporaryDirectory


@dataclass(frozen=True)
class Destination:
    path: Path
    folder: bool


_choice = ContextVar("export_choice", default=None)


@contextmanager
def destination(path, folder=False):
    """Called only with a native picker result, never with a client-supplied path."""
    path = Path(path)
    parent = path if folder else path.parent
    if not path.is_absolute() or not parent.is_dir():
        raise ValueError("所选保存目录已不可用，请重新选择。")
    if not folder and os.path.lexists(path):
        raise FileExistsError("同名文件已存在，请换一个名称。")
    token = _choice.set(Destination(path, folder))
    try:
        yield
    finally:
        _choice.reset(token)


def selected_file():
    choice = _choice.get()
    if choice is None:
        return None
    if choice.folder:
        raise ValueError("请选择导出文件名。")
    return choice.path


def selected_folder():
    choice = _choice.get()
    if choice is None:
        return None
    if not choice.folder:
        raise ValueError("请选择导出文件夹。")
    return choice.path


def _unique(path):
    candidate = path
    n = 1
    while os.path.lexists(candidate):
        n += 1
        candidate = path.with_stem(f"{path.stem}_v{n}")
    return candidate


def _same_type(first, second):
    aliases = {".jpeg": ".jpg", ".tiff": ".tif", ".htm": ".html"}
    a, b = first.suffix.lower(), second.suffix.lower()
    return aliases.get(a, a) == aliases.get(b, b)


@contextmanager
def export_target(default_dir, filename):
    """Write a complete single file beside its destination, then publish once.

    Windows rename refuses replacement. POSIX link creates a new name only
    when it does not exist. In either case the private staging file is cleaned
    by TemporaryDirectory even if generation or publication fails.
    """
    name = Path(filename)
    if (not name.name or name.name != str(filename) or name.name in (".", "..")
            or ":" in name.name or any(ord(c) < 32 for c in name.name)
            or (hasattr(os.path, "isreserved") and os.path.isreserved(name.name))):
        raise ValueError("导出文件名无效。")
    choice = _choice.get()
    if choice is None:
        folder = Path(default_dir)
        folder.mkdir(parents=True, exist_ok=True)
        final = _unique(folder / name)
    elif choice.folder:
        final = _unique(choice.path / name)
    else:
        final = choice.path
        if not _same_type(final, name):
            raise ValueError(f"请选择 {name.suffix} 类型的文件。")
    with TemporaryDirectory(dir=final.parent, prefix=".crystal-") as staging:
        temporary = Path(staging) / ("result" + name.suffix)
        yield temporary, final
        meta = temporary.lstat()
        if not stat.S_ISREG(meta.st_mode) or not meta.st_size:
            raise ValueError("没有生成有效的导出文件。")
        try:
            if os.name == "nt":
                temporary.rename(final)
            else:
                os.link(temporary, final)
        except FileExistsError as exc:
            raise FileExistsError("目标已存在，未覆盖原件。请重新选择文件名。") from exc


# Never put external paths into project records, backups or portable reports.
# Forget them on exit and limit the in-process cache for long workstation runs.
_external = OrderedDict()
_external_lock = Lock()


def external_status(root, key):
    with _external_lock:
        saved = _external.get((Path(root).resolve(), key))
    if saved is None:
        return "unknown"
    path, expected = saved
    try:
        current = path.lstat()
        if (not stat.S_ISREG(current.st_mode) or not os.path.samestat(current, expected)
                or current.st_size != expected.st_size or current.st_mtime_ns != expected.st_mtime_ns):
            return "changed"
        return "present"
    except FileNotFoundError:
        return "missing"
    except OSError:
        return "unavailable"


class _PendingCopy(dict):
    """Wire-compatible result. Its undo is deliberately never serialized."""

    def __init__(self, result, base, final, owner):
        super().__init__(result, path=str(final))
        self.base = base
        self.final = final
        self.owner = owner

    def rollback(self, checksum):
        from core.output import discard_created

        with _external_lock:
            _external.pop((self.base, self.get("output")), None)
        discard_created(self.final, self.owner, complete=True, checksum=checksum)
        try:
            self.final.lstat()
        except FileNotFoundError:
            return
        except OSError:
            pass
        raise ValueError("导出登记失败。所选位置的文件已变化、正在使用或归属无法核实，未删除。请核对保存位置。")


def delivery(root, *, transaction=False):
    """Bind this job's local output root and choice before dispatching a worker.

    Registered project assets must stay available for history, verification
    and packaging. Give the user a separate file without registering the
    external path or changing the source of those operations.
    """
    choice = _choice.get()
    if choice is None:
        return None
    base = Path(root).resolve()

    def deliver(result):
        try:
            if not isinstance(result, dict) or not result.get("path"):
                raise ValueError("未找到本次的导出文件。")
            src = Path(result["path"])
            if (not src.is_absolute() or src.is_symlink() or not src.is_file()
                    or not src.resolve(strict=True).is_relative_to(base)):
                raise ValueError("导出文件不在工具数据目录内。")
            if (not choice.folder and src.resolve() == choice.path.resolve()):
                return result
            if choice.folder and src.parent.resolve() == choice.path.resolve():
                return result
            with destination(choice.path, choice.folder):
                with export_target(src.parent, src.name) as (stage, final):
                    with src.open("rb") as source, stage.open("xb") as target:
                        before = os.fstat(source.fileno())
                        if transaction:
                            created = os.fstat(target.fileno())
                        shutil.copyfileobj(source, target, length=1024 * 1024)
                        after = os.fstat(source.fileno())
                        if (target.tell() != before.st_size or
                                (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns)):
                            raise ValueError("导出文件在写入时发生了变化。")
                    if transaction:
                        # A destination can be replaced as soon as it is published.
                        # Capture the completed private file, after its handle closes.
                        owner = stage.lstat()
                        if (not stat.S_ISREG(owner.st_mode) or not os.path.samestat(created, owner)
                                or owner.st_size != before.st_size):
                            raise ValueError("待交付文件发生变化，已停止导出。")
            key = result.get("output")
            if isinstance(key, str) and key:
                try:
                    info = owner if transaction else final.lstat()
                except OSError:
                    pass  # Delivery already succeeded. Do not report an export failure.
                else:
                    with _external_lock:
                        _external[base, key] = final, info
                        if len(_external) > 2048:
                            _external.popitem(last=False)
            if transaction:
                return _PendingCopy(result, base, final, owner)
            return {**result, "path": str(final)}
        except (ValueError, OSError) as exc:
            if transaction:
                raise ValueError(f"未保存到所选位置，已取消本次登记。{exc}") from exc
            raise ValueError(f"工具中的文件已保留，但未保存到所选位置。{exc}") from exc
    return deliver


class ExportCancelled(Exception):
    """Normal user cancellation, before invoking the requested exporter."""


def run_interactive(method, path, handler, arg):
    """Opt-in desktop dispatch. An untrusted request never supplies a target."""
    from . import export_prompt
    from .core import STATE, active_spectrum, cif_path

    if not isinstance(arg, dict):
        return handler(arg)
    hints = arg
    if path == "/api/desktop/extensions" and arg.get("action") == "materialize":
        # Materializing a derived table is not an export. Trust only the
        # saved operation type, never a kind sent in the request.
        from .routes_desktop import store
        params = store().result(arg["project"], arg.get("result"))["params"]
        hints = {**arg, "kind": params["kind"], "format": (params.get("config") or {}).get("format")}
    plan = export_prompt.plan_for(method, path, hints)
    if plan is None:
        return handler(arg)

    # The picker can remain open while another document becomes active.
    # Never silently apply a name selected for one source to another.
    structure = path.startswith("/api/structure/")
    spectrum = path in ("/api/report", "/api/export") or (
        path == "/api/chart/export" and "expected" in arg)
    source = cif_path() if structure else active_spectrum(arg) if spectrum else None
    model = STATE.get("edit_model") if structure else None
    if source:
        plan = export_prompt.plan_for(method, path, {**hints, "_source_name": source})
    chosen = export_prompt.ask(plan)
    if chosen is None:
        raise ExportCancelled()
    if structure and (source != cif_path() or model is not None and STATE.get("edit_model") is not model):
        raise ValueError("选择保存位置期间晶体结构已更改，请重新导出。")
    if spectrum and source != active_spectrum(arg):
        raise ValueError("选择保存位置期间光谱已更改，请重新导出。")
    with destination(chosen, plan.folder):
        if not path.startswith("/api/desktop/") or path in (
                "/api/desktop/learning", "/api/desktop/references", "/api/desktop/project/issues", "/api/desktop/figures/proof",
                "/api/desktop/project/protection", "/api/desktop/project/archive"):
            return handler(arg)
        if ((path == "/api/desktop/workflows/groups" and arg.get("action") == "export_start")
                or (path == "/api/desktop/spectroscopy/window" and arg.get("background") is True)):
            # These handlers capture their own delivery callback for the worker.
            return handler(arg)
        from core import settings
        send = delivery(settings.data_root())
        return send(handler(arg))
