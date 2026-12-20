# -*- coding: utf-8 -*-
"""/api/recent | /api/openfolder —— 最近打开与"打开数据文件夹"（原版设置/数据库菜单）。"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import jws2csv as J

from .core import STATE


_RECENT_LIMIT = 15


def _recent_path():
    # Never import the old cross-library INI history. A copied library must
    # not expose paths recorded under a different data directory either.
    root = Path(J.data_root())
    scope = hashlib.sha256(os.fsencode(os.path.normcase(os.path.abspath(root)))).hexdigest()
    return root / (".recent-v5-" + scope + ".json")


def _eligible(value, root):
    if (not isinstance(value, str) or not os.path.isabs(value) or "\x00" in value
            or value.lower().endswith(".zip")):
        return False
    # Direct selection of a managed project copy or an extracted member is
    # not a durable reference to the original file.
    source = Path(os.path.abspath(value))
    return (not source.is_relative_to(root / "项目") and not source.is_relative_to(root / "导入包")
            and not (source.parent == root and
                     (source.name.startswith(".recent-") or source.name == "会话.json")))


def _read_recent(path):
    # Do not stat old paths, including disconnected drives, during a menu read.
    if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
        return []
    try:
        with path.open("rb") as src:
            raw = src.read(2 * 1024 * 1024 + 1)
        if len(raw) > 2 * 1024 * 1024:
            return []
        items = json.loads(raw)
        if not isinstance(items, list) or len(items) > _RECENT_LIMIT:
            return []
        return [p for p in items if _eligible(p, path.parent)]
    except (OSError, ValueError, RecursionError):
        return []


def recent_snapshot():
    path = _recent_path()
    items = _read_recent(path)
    revision = hashlib.sha256(json.dumps([path.name, items]).encode()).hexdigest()
    return {"items": items, "revision": revision}


def recent(_q):
    from .routes_desktop import PROJECT_LOCK
    with PROJECT_LOCK:
        return recent_snapshot()


def remember_selected(paths):
    """Called under PROJECT_LOCK, for explicit individual user selections only."""
    pending = None
    try:
        path = _recent_path()
        paths = [p for p in paths if _eligible(p, path.parent)]
        if not paths or path.is_symlink() or getattr(path, "is_junction", lambda: False)():
            return
        items = []
        seen = set()
        for value in [*paths, *_read_recent(path)]:
            key = os.path.normcase(value)
            if key not in seen:
                seen.add(key)
                items.append(value)
            if len(items) == _RECENT_LIMIT:
                break
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf8", dir=path.parent,
                                         prefix=".recent-", suffix=".tmp", delete=False) as out:
            pending = Path(out.name)
            json.dump(items, out, ensure_ascii=False)
        os.replace(pending, path)
        pending = None
    except (OSError, ValueError):
        # An optional menu history must not invalidate a successful import.
        pass
    finally:
        if pending is not None:
            try:
                pending.unlink(missing_ok=True)
            except OSError:
                pass


def openfolder(q):
    which = str(q.get("which", ["data"])[0])
    if which == "active":
        p = STATE["active"]
        if not p:
            raise ValueError("还没有打开的文件")
        target = os.path.dirname(p)
    elif which == "ref":
        target = J.ref_dir()
    elif which == "export":
        target = os.path.join(J.data_root(), "导出")
    elif which == "report":
        target = J.results_dir()      # 分析结果/：报告、拟合、聚类都写这里
    else:
        target = J.data_root()
    if not os.path.isdir(target):
        os.makedirs(target, exist_ok=True)
    # dry=1 只回路径、不真的弹资源管理器——自动化测试用，否则每跑一次跳一个窗口
    if str(q.get("dry", ["0"])[0]) in ("1", "true", "yes"):
        return {"opened": target, "path": target, "dry": True}
    try:
        if sys.platform.startswith("win"):
            os.startfile(target)      # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", target])
        else:
            subprocess.Popen(["xdg-open", target])
    except Exception as exc:      # noqa: BLE001
        raise RuntimeError("打不开文件夹：%s" % exc)
    return {"opened": target, "path": target}


ROUTES = {
    ("GET", "/api/recent"): recent,
    ("GET", "/api/openfolder"): openfolder,
}
