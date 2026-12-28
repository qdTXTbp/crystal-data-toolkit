"""Managed GSAS-II receipts, complete-tree checks and reversible local retirement."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import tempfile

from . import components523_manifest as kit
from .components523_fetch import checkpoint

SLOT = re.compile(r"gsas-[a-z0-9_]{8,32}")
_RECEIPT = ".crystal-component.json"
_UNTRUSTED = "工作台组件归属、清单或内容已变化，已停止操作。"
_LINKED = "组件目录含链接、重解析点或特殊文件，已停止操作。"


def _receipt(slot, token):
    pinned = json.dumps(list(kit.PACKAGES), separators=(",", ":")).encode("ascii")
    return json.dumps(dict(schema=1, owner="CrystalDataToolkit", slot=slot, id=token, version=kit.VERSION,
                           manifest_sha256=sha256(pinned).hexdigest()), sort_keys=True).encode("ascii")


def _stat(path, *, directory=False, links=1):
    info = path.lstat()
    if (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or stat.S_ISLNK(info.st_mode) or
            (not stat.S_ISDIR(info.st_mode) if directory else
             not stat.S_ISREG(info.st_mode) or info.st_nlink != links)):
        raise ValueError(_LINKED)
    return info


def _directory(path):
    info = _stat(path, directory=True)
    if not path.is_absolute() or str(path).startswith(("\\\\", "//")) or path.resolve(strict=True) != path:
        raise ValueError(_LINKED)
    return info.st_dev, info.st_ino


def _identity(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def create_receipt(folder, token):
    _directory(folder)
    if not SLOT.fullmatch(folder.name):
        raise ValueError(_UNTRUSTED)
    with (folder/_RECEIPT).open("xb") as stream:
        stream.write(_receipt(folder.name, token))


def owns(folder, token):
    try:
        _directory(folder)
        marker = folder/_RECEIPT
        return (SLOT.fullmatch(folder.name) is not None and _stat(marker).st_size < 1024
                and marker.read_bytes() == _receipt(folder.name, token))
    except (ValueError, OSError):
        return False


@lru_cache(maxsize=1)
def _stream_api():
    import ctypes
    from ctypes import wintypes as win

    class Stream(ctypes.Structure):
        _fields_ = [("size", ctypes.c_longlong), ("name", win.WCHAR * 296)]

    library = ctypes.WinDLL("kernel32", use_last_error=True)
    first = library.FindFirstStreamW
    first.argtypes = [win.LPCWSTR, win.DWORD, ctypes.POINTER(Stream), win.DWORD]
    first.restype = win.HANDLE
    following = library.FindNextStreamW
    following.argtypes = [win.HANDLE, ctypes.POINTER(Stream)]
    following.restype = win.BOOL
    close = library.FindClose
    close.argtypes = [win.HANDLE]
    close.restype = win.BOOL
    return ctypes, win, Stream, first, following, close


def _streams(path, interpreter=False):
    """Reject unrecorded NTFS data streams, including streams on directories."""
    if os.name != "nt":
        return
    ctypes, win, Stream, first, following, close = _stream_api()
    result = Stream()
    handle = first(str(path), 0, ctypes.byref(result), 0)
    if handle == win.HANDLE(-1).value:
        if ctypes.get_last_error() != 38 or interpreter:  # ERROR_HANDLE_EOF for directories
            raise ValueError("无法核实文件数据流，已保留组件文件。")
        return
    zone_seen = False
    try:
        while True:
            if result.name != "::$DATA":
                zone = b"[ZoneTransfer]\r\nZoneId=3\r\n"
                if (not interpreter or result.name != ":Zone.Identifier:$DATA" or result.size != len(zone)
                        or Path(str(path)+":Zone.Identifier").read_bytes() != zone):
                    raise ValueError("组件目录含额外文件数据流，已保留所有文件。")
                zone_seen = True
            if not following(handle, ctypes.byref(result)):
                if ctypes.get_last_error() != 38:
                    raise ValueError("无法读取完整文件数据流，已保留所有文件。")
                break
    finally:
        close(handle)
    if interpreter and not zone_seen:
        raise ValueError("组件下载来源标记缺失，已保留全部文件。")


@dataclass(frozen=True)
class File:
    path: Path
    identity: tuple


@dataclass
class Inventory:
    directories: dict
    files: list
    fingerprint: str


def inventory(folder, token, cancel, *, before_removal=False):
    if not owns(folder, token):
        raise ValueError(_UNTRUSTED)
    result = Inventory({}, [], "")
    digest = sha256(token.encode("ascii"))

    def reject(exc):
        raise exc

    for here, dirs, files in os.walk(folder, onerror=reject):
        checkpoint(cancel)
        here = Path(here)
        relative = here.relative_to(folder)
        result.directories[relative] = _directory(here)
        if before_removal:
            _streams(here)
        digest.update(b"D"+relative.as_posix().encode("utf8")+b"\0")
        dirs.sort()
        for name in dirs:
            _stat(here/name, directory=True)
        for name in sorted(files):
            checkpoint(cancel)
            path, sub = here/name, relative/name
            info = _stat(path)
            if before_removal:
                _streams(path, sub.as_posix() == "python/python.exe")
            digest.update(b"F"+sub.as_posix().encode("utf8")+b"\0")
            body = sha256()
            with path.open("rb") as stream:
                while block := stream.read(1024**2):
                    checkpoint(cancel)
                    body.update(block)
            if _identity(info) != _identity(_stat(path)):
                raise ValueError(_UNTRUSTED)
            digest.update(body.digest())
            result.files.append(File(sub, _identity(info)))
    result.fingerprint = digest.hexdigest()
    return result


def _check_file(path, saved, links):
    if _identity(_stat(path, links=links)) != saved.identity:
        raise ValueError(_UNTRUSTED)


def _restore(folder, staged, plan, deleted):
    # Restore original names only, never replacing a new file or following a link.
    for relative in plan.directories:
        child = staged/relative
        child.mkdir(exist_ok=True)
        _directory(child)
    for saved, link in deleted:
        target = staged/saved.path
        if os.path.lexists(target):
            raise ValueError("恢复时发现同名文件，已保留原有文件和临时副本。")
        _check_file(link, saved, 1)
        link.rename(target)
    if os.path.lexists(folder):
        raise ValueError("工作台组件目录已被占用，原副本保留在临时目录中。")
    staged.rename(folder)


def retire(root, folder, plan, commit, cancel, progress):
    """Only remove the checked files, using temporary same-volume rollback links.

    Renaming the slot first isolates it from the normal lookup paths. The recovery
    links are created *after* verifying a one-link tree. Their inode and link count
    are checked again before every deletion. A failed commit restores the whole slot.
    """
    _directory(root)
    if (folder.parent != root or not SLOT.fullmatch(folder.name)
            or _directory(folder) != plan.directories[Path(".")]):
        raise ValueError(_UNTRUSTED)
    checkpoint(cancel)
    scratch = Path(tempfile.mkdtemp(prefix=".retire-", dir=root))
    _directory(scratch)
    staged = scratch/folder.name
    moved = committed = False
    backup, deleted = [], []
    cleanup_ok = True
    try:
        folder.rename(staged)
        moved = True
        for sub, identity in plan.directories.items():
            if _directory(staged/sub) != identity:
                raise ValueError(_UNTRUSTED)
        progress(66, "准备可恢复的卸载")
        for index, saved in enumerate(plan.files):
            checkpoint(cancel)
            path, link = staged/saved.path, scratch/str(index)
            _check_file(path, saved, 1)
            link.hardlink_to(path)
            backup.append((saved, link))
            _check_file(link, saved, 2)
        progress(82, "移除已验证的工作台副本")
        for saved, link in backup:
            checkpoint(cancel)
            path = staged/saved.path
            if _directory(path.parent) != plan.directories[saved.path.parent]:
                raise ValueError(_UNTRUSTED)
            _check_file(path, saved, 2)
            _check_file(link, saved, 2)
            path.unlink()
            deleted.append((saved, link))
        for sub, identity in reversed(plan.directories.items()):
            checkpoint(cancel)
            child = staged/sub
            if _directory(child) != identity:
                raise ValueError(_UNTRUSTED)
            child.rmdir()  # Never recursively delete files that appeared during removal.
        progress(98, "更新本机组件记录")
        checkpoint(cancel)
        commit()
        committed = True
    finally:
        if moved and not committed:
            _restore(folder, staged, plan, deleted)
        for saved, link in backup:
            try:
                if os.path.lexists(link):
                    if committed:
                        _check_file(link, saved, 1)
                    elif (_identity(_stat(link, links=2))[:2] != saved.identity[:2]
                          or not link.samefile(folder/saved.path)):
                        raise ValueError(_UNTRUSTED)
                    link.unlink()
            except (OSError, ValueError):
                cleanup_ok = False
        try:
            scratch.rmdir()
        except OSError:
            cleanup_ok = False
    return cleanup_ok
