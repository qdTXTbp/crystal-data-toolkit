# -*- coding: utf-8 -*-
"""设置文件与数据目录。纯标准库；不 import tkinter。

设置是 app_dir()/工具设置.ini 里的 key=value 文本，行首 # 为注释。
首次使用时才允许把不可创建的默认目录改放 LOCALAPPDATA。已有目录失联时等待恢复。
"""
import os
import sys
import tempfile
import threading

from .i18n import T


def app_dir():
    if getattr(sys, "frozen", False):
        d = os.path.dirname(os.path.abspath(sys.executable))
        # 打包版把后端放在 CrystalServer/ 子目录里；工具数据 要落在它旁边，
        # 而不是塞进程序目录内部（否则用户找不到导出/报告）。
        if os.path.basename(d).lower() == "crystalserver":
            d = os.path.dirname(d)
        return d
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# 旧名字，供迁移过来的函数继续使用
_app_dir = app_dir


_DATA_ROOT_NAME = "工具数据"

_SETTINGS_NAME = "工具设置.ini"

_DATA_ROOT_CACHE = [None]
_DATA_ROOT_LOCK = threading.RLock()

def _settings_path():
    return os.path.join(_app_dir(), _SETTINGS_NAME)

def _load_settings(*, strict=False):
    data = {}
    try:
        with open(_settings_path(), "r", encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                key, separator, value = line.partition("=")
                if not separator:
                    if strict and line.startswith("data_dir"):
                        raise ValueError("数据目录设置缺少等号。")
                    continue
                if strict and key.strip() == "data_dir" and ("data_dir" in data or not value.strip()):
                    raise ValueError("数据目录设置重复或为空。")
                data[key.strip()] = value.strip()
    except FileNotFoundError:
        pass
    except (OSError, UnicodeError):
        if strict:
            raise
    return data

def _save_settings(data):
    path = _settings_path()
    pending = None
    try:
        # Write beside the original so replacement stays on the same volume.
        # Close the temporary file before replacing it on Windows.
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8",
                                         dir=os.path.dirname(path), prefix=".settings-",
                                         suffix=".tmp", delete=False) as f:
            pending = f.name
            f.write(T("# 晶体数据处理工具 设置文件（请勿删除本文件）\n"))
            for key, value in data.items():
                f.write("%s=%s\n" % (key, value))
            f.flush()
            os.fsync(f.fileno())
        os.replace(pending, path)
        pending = None
        return True
    except (OSError, UnicodeError):
        return False
    finally:
        if pending is not None:
            try:
                os.unlink(pending)
            except OSError:
                pass

def _can_write(path):
    """Only probe an existing directory. A disk reconnect must never create a new library."""
    try:
        with tempfile.NamedTemporaryFile(dir=path, prefix=".write-", suffix=".tmp") as probe:
            probe.write(b"1")
            probe.flush()
        return True
    except OSError:
        return False

def data_root(create=True):
    with _DATA_ROOT_LOCK:
        return _resolve_data_root(create)

class DataRootUnavailable(ValueError):
    """An explicit or already opened library must never silently change location."""

    def __init__(self, path, code, reason):
        super().__init__(reason)
        self.path, self.code, self.reason = path, code, reason


def configured_data_dir():
    env = os.environ.get("CRYSTAL_DATA_ROOT")
    if env:
        return env
    try:
        return _load_settings(strict=True).get("data_dir")
    except (OSError, ValueError) as exc:
        raise DataRootUnavailable(_settings_path(), "settings",
                                  "无法读取工具设置，请检查权限和数据目录设置后重试。") from exc


def _require_root(path, *, probe):
    if not os.path.isabs(path) or any(ord(c) < 32 for c in path):
        raise DataRootUnavailable(path, "invalid", "数据目录路径无效，请核对完整路径。")
    if not os.path.isdir(path):
        raise DataRootUnavailable(path, "missing", "找不到原数据目录，请接回数据盘或恢复该目录后重试。")
    if probe and not _can_write(path):
        raise DataRootUnavailable(path, "unwritable", "无法写入原数据目录，请检查权限和剩余空间后重试。")
    return path


def _resolve_data_root(create):
    cached = _DATA_ROOT_CACHE[0]
    if cached:
        return _require_root(cached, probe=False)
    root = configured_data_dir()
    if root:
        # Explicit deployment paths and saved user choices must already exist.
        root = _require_root(root, probe=create)
    else:
        default = os.path.join(_app_dir(), _DATA_ROOT_NAME)
        if os.path.lexists(default):
            root = _require_root(default, probe=create)
        elif not create:
            return default
        else:
            try:
                os.mkdir(default)
                root = default
            except FileExistsError:
                root = default
            except OSError as exc:
                if os.path.lexists(default) or not os.path.isdir(_app_dir()):
                    raise DataRootUnavailable(default, "unwritable", "无法访问原数据目录。") from exc
                local = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
                root = os.path.join(local, "拉曼光谱工具", _DATA_ROOT_NAME)
                legacy = os.path.join(local, "光谱转换工具", _DATA_ROOT_NAME)
                if not os.path.lexists(root) and os.path.isdir(legacy):
                    root = legacy
                try:
                    os.makedirs(root, exist_ok=True)
                except OSError as error:
                    raise DataRootUnavailable(root, "unwritable", "无法创建用户数据目录。") from error
            _require_root(root, probe=True)
    if create:
        _DATA_ROOT_CACHE[0] = root
    return root


def data_status():
    override = bool(os.environ.get("CRYSTAL_DATA_ROOT"))
    with _DATA_ROOT_LOCK:
        try:
            cached = _DATA_ROOT_CACHE[0]
            path = _require_root(_resolve_data_root(True), probe=bool(cached))
        except DataRootUnavailable as exc:
            return dict(path=exc.path, override=override, available=False,
                        code=exc.code, reason=exc.reason, can_change=not override and exc.code != "settings")
        return dict(path=path, override=override, available=True, can_change=not override)


def set_data_root(path, *, create=True):
    if os.environ.get("CRYSTAL_DATA_ROOT"):
        return False
    path = os.path.abspath(path)
    if create:
        os.makedirs(path, exist_ok=True)
    with _DATA_ROOT_LOCK:
        if not os.path.isdir(path) or not _can_write(path):
            return False
        try:
            data = _load_settings(strict=True)
        except (OSError, ValueError):
            # An unreadable INI is not an empty settings file.
            return False
        data["data_dir"] = path
        if not _save_settings(data):
            return False
        _DATA_ROOT_CACHE[0] = path
        return True
