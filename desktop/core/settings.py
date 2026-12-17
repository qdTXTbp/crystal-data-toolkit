# -*- coding: utf-8 -*-
"""设置文件与数据目录。纯标准库；不 import tkinter。

设置是 app_dir()/工具设置.ini 里的 key=value 文本，行首 # 为注释。
数据目录默认 app_dir()/工具数据，写不进去时退回 LOCALAPPDATA。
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
        with open(_settings_path(), "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                data[key.strip()] = value.strip()
    except FileNotFoundError:
        pass
    except OSError:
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
    try:
        os.makedirs(path, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path, prefix=".write-", suffix=".tmp") as probe:
            probe.write(b"1")
            probe.flush()
        return True
    except OSError:
        return False

def data_root(create=True):
    with _DATA_ROOT_LOCK:
        return _resolve_data_root(create)

def _resolve_data_root(create):
    if _DATA_ROOT_CACHE[0]:
        return _DATA_ROOT_CACHE[0]
    # 环境变量优先：便携部署（数据放移动盘）与自动化测试（隔离数据根）都要用到。
    # 必须在读设置文件之前判断，否则测试会写进用户的真实数据目录。
    env_root = os.environ.get("CRYSTAL_DATA_ROOT")
    if env_root:
        env_root = os.path.abspath(env_root)
        if create:
            try:
                os.makedirs(env_root, exist_ok=True)
            except OSError:
                pass
        if os.path.isdir(env_root):
            _DATA_ROOT_CACHE[0] = env_root
            return env_root
    custom = _load_settings().get("data_dir")
    if custom and os.path.isdir(custom):
        _DATA_ROOT_CACHE[0] = custom
        return custom
    default = os.path.join(_app_dir(), _DATA_ROOT_NAME)
    if _can_write(default) or not create:
        _DATA_ROOT_CACHE[0] = default
        return default
    local = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    fallback = os.path.join(local, "拉曼光谱工具", _DATA_ROOT_NAME)
    legacy = os.path.join(local, "光谱转换工具", _DATA_ROOT_NAME)
    if not os.path.isdir(fallback) and os.path.isdir(legacy):
        fallback = legacy          # 沿用旧目录名，避免升级后找不到原有数据
    _can_write(fallback)
    _DATA_ROOT_CACHE[0] = fallback
    return fallback

def set_data_root(path):
    path = os.path.abspath(path)
    os.makedirs(path, exist_ok=True)
    with _DATA_ROOT_LOCK:
        try:
            data = _load_settings(strict=True)
        except (OSError, UnicodeError):
            # An unreadable INI is not an empty settings file.
            return False
        data["data_dir"] = path
        if not _save_settings(data):
            return False
        _DATA_ROOT_CACHE[0] = path
        return True
