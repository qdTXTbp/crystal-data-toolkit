"""Non-overwriting desktop exports."""

import os
import stat


def _same_output(before, current, complete):
    # Compare the creating handle's identity, not just the name or contents.
    return (before.st_ino and stat.S_ISREG(current.st_mode) and os.path.samestat(before, current)
            and (not complete or (before.st_size, before.st_mtime_ns) ==
                 (current.st_size, current.st_mtime_ns)))


def _verified_fd(fd, owner, complete, checksum):
    current = os.fstat(fd)
    if not _same_output(owner, current, complete):
        return False
    if checksum is None:
        return True
    # Only transactional rollback needs a full-content comparison. Bound the
    # read by the original length, even if another process appends to the file.
    from hashlib import sha256
    digest = sha256()
    left = current.st_size
    while left:
        chunk = os.read(fd, min(1024 * 1024, left))
        if not chunk:
            return False
        digest.update(chunk)
        left -= len(chunk)
    return digest.hexdigest() == checksum and _same_output(owner, os.fstat(fd), True)


def _discard_windows(path, owner, complete, checksum=None):
    """Pin the directory entry during rollback. Never delete by name after a check."""
    import ctypes
    from ctypes import wintypes
    import msvcrt

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateFileW
    create.restype = wintypes.HANDLE
    create.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                       wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    # GENERIC_READ | DELETE; no sharing; OPEN_EXISTING | FILE_FLAG_OPEN_REPARSE_POINT.
    handle = create(str(path), 0x80010000, 0, None, 3, 0x00200000, None)
    if handle == wintypes.HANDLE(-1).value:
        return  # Missing or in use: leave the original export error intact.
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except OSError:
        kernel.CloseHandle(wintypes.HANDLE(handle))
        raise
    try:
        if _verified_fd(fd, owner, complete, checksum):
            # FileDispositionInfo deletes only this handle's file on close.
            flag = wintypes.BOOL(1)
            kernel.SetFileInformationByHandle(wintypes.HANDLE(handle), 4,
                                               ctypes.byref(flag), ctypes.sizeof(flag))
    finally:
        os.close(fd)


def discard_created(path, owner, *, complete=False, checksum=None):
    """Best-effort rollback, only for a file we opened exclusively."""
    if owner is None:
        return
    try:
        if os.name == "nt":
            _discard_windows(path, owner, complete, checksum)
        elif _same_output(owner, path.lstat(), complete):
            if checksum is None:
                path.unlink()
                return
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0))
            try:
                if _verified_fd(fd, owner, complete, checksum) and _same_output(owner, path.lstat(), True):
                    path.unlink()
            finally:
                os.close(fd)
    except OSError:
        pass  # Preserve the primary failure if cleanup itself was refused.


def save_version(path, content, *, with_identity=False):
    from itertools import count
    for n in count(1):
        candidate = path if n == 1 else path.with_stem(f"{path.stem}_v{n}")
        try:
            handle = candidate.open("xb")
        except FileExistsError:
            continue
        owner = None
        try:
            with handle as stream:
                owner = os.fstat(stream.fileno())
                if stream.write(content) != len(content):
                    raise OSError("导出文件写入不完整。")
        except OSError:
            discard_created(candidate, owner)
            raise
        return (candidate, owner) if with_identity else candidate
