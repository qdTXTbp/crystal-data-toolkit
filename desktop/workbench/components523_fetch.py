"""Download the reviewed GSAS-II kit into an empty, private directory.

Archives are data. Never execute an installer, pip, a wheel entry point, a post-install
script or a command supplied by the network. Keep the transfer independent of projects.
"""
from contextlib import contextmanager
import hashlib
from http.client import HTTPException
import os
from pathlib import PureWindowsPath
import shutil
import stat
import tarfile
from tempfile import TemporaryFile
from threading import Event, Thread
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import zipfile

from . import components523_manifest as manifest
from . import windows_release

MIB = 1024 ** 2
SOURCE_LIMIT = 32 * MIB
EXPANDED_LIMIT = 1200 * MIB
FILE_LIMIT = 30000
DOWNLOAD_LIMIT = sum(p.size or SOURCE_LIMIT for p in manifest.PACKAGES)
_CDN = {"release-assets.githubusercontent.com", "objects.githubusercontent.com"}


def checkpoint(cancel):
    if cancel is not None and cancel.is_set():
        raise InterruptedError("已取消专业组件操作。")


def _redirect(source, target):
    parts = urlsplit(target)
    if (urlsplit(source).netloc not in {"github.com", *_CDN}
            or parts.scheme != "https" or parts.netloc not in _CDN
            or parts.fragment or "\\" in target or not target.isascii()):
        raise ValueError("组件下载被重定向到未批准的地址，已中止。")


class _OnlyCDN(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _redirect(req.full_url, newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


@contextmanager
def _watch(proc, cancel):
    # curl can be blocked inside a connection or read. Do not mark the job cancelled
    # until the process has stopped and its context manager has reaped it.
    finished = Event()

    def watch():
        while not finished.wait(.2):
            if cancel is not None and cancel.is_set():
                if proc.poll() is None:
                    try:
                        proc.kill()
                    except OSError:
                        pass
                return

    thread = Thread(target=watch, daemon=True)
    thread.start()
    try:
        yield
    finally:
        finished.set()
        thread.join()


def _open(package, cancel):
    if package not in manifest.PACKAGES:
        raise ValueError("组件来源未登记。")
    if os.name == "nt" and windows_release.executable().is_file():
        return windows_release.response(package.url, _redirect, package.size or SOURCE_LIMIT,
                                        False, track=lambda process: _watch(process, cancel))
    request = Request(package.url, headers={"User-Agent": "CrystalDataToolkit-Desktop",
                                            "Accept-Encoding": "identity"})
    return build_opener(_OnlyCDN()).open(request, timeout=15)


def _download(package, target, cancel, report):
    limit = package.size or SOURCE_LIMIT
    for attempt in range(2):
        checkpoint(cancel)
        target.seek(0)
        target.truncate()
        size = 0
        digest = hashlib.sha256()
        try:
            with _open(package, cancel) as response:
                if getattr(response, "status", 200) != 200:
                    raise OSError("Unexpected HTTP status")
                while True:
                    checkpoint(cancel)
                    block = response.read(256 * 1024)
                    if not block:
                        break
                    size += len(block)
                    if size > limit:
                        raise ValueError(f"{package.name} 超出登记大小，已停止。")
                    digest.update(block)
                    target.write(block)
                    report(size)
            checkpoint(cancel)
            if package.size and size != package.size:
                raise OSError("Transfer incomplete")
            if digest.hexdigest() != package.sha256:
                raise ValueError(f"{package.name} 的 SHA-256 不符，未安装。请检查组件清单更新。")
            target.seek(0)
            return
        except (OSError, HTTPException):
            checkpoint(cancel)
            if attempt:
                raise ValueError(f"{package.name} 下载中断，请检查网络和磁盘空间后重试。") from None


def _parts(name):
    # Windows also treats trailing spaces, dots, device names and alternate streams
    # specially. Reject them even if the tests run on a different host OS.
    if not name or "\\" in name or PureWindowsPath(name).anchor:
        raise ValueError("组件压缩包路径异常。")
    parts = name.rstrip("/").split("/")
    for part in parts:
        if (not part or part.endswith((" ", ".")) or any(
                ord(c) < 32 or c in '<>:"|?*' for c in part)
                or part.partition(".")[0].upper().rstrip(" ") in
                {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
                or (len(part.partition(".")[0]) == 4 and part[:3].upper() in ("COM", "LPT")
                    and part[3] in "0123456789¹²³")):
            raise ValueError("组件压缩包含无效文件名。")
    return parts


def _path(kind, name):
    parts = _parts(name)
    if kind == "source":
        if parts[0] != "GSAS-II-" + manifest.COMMIT:
            raise ValueError("GSAS-II 源码目录与登记提交不符。")
        if len(parts) == 1 or parts[1] not in ("GSASII", "LICENSE", "sources"):
            return None  # Skip docs and their upstream symlinks.
        return ["engine", *parts[1:]]
    if kind == "binary":
        # The pinned upstream Win64 archive also carries two standalone
        # lattice utilities. The refinement worker needs neither executable.
        if name in {"convcell.exe", "LATTIC.exe"}:
            return None
        if len(parts) != 1 or not name.lower().endswith((".dll", ".pyd", ".txt")):
            raise ValueError("GSAS-II 计算库文件异常。")
        return ["engine", "GSASII", *parts]
    if kind == "python":
        if parts[0] != "python":
            raise ValueError("解释器目录与清单不符。")
        return parts
    if kind != "wheel":
        raise ValueError("组件格式未知。")
    if parts[0].endswith(".data"):
        if parts[1:2] in (["purelib"], ["platlib"]):
            parts = parts[2:]
        elif parts[1:2] in (["data"], ["headers"], ["scripts"]):
            # Wheel scripts are not used. System-wide data is never installed.
            return None
        else:
            raise ValueError("依赖包包含未知数据目录。")
    if not parts or parts[-1].lower().endswith(".pth"):
        raise ValueError("依赖包包含未批准的启动项。")
    return ["python", "Lib", "site-packages", *parts]


class _Extract:
    def __init__(self, directory, cancel):
        self.directory = directory.resolve(strict=True)
        self.cancel = cancel
        self.size = 0
        self.count = 0

    def _copy(self, parts, size, source):
        self.count += 1
        self.size += size
        if size < 0 or self.size > EXPANDED_LIMIT or self.count > FILE_LIMIT:
            raise ValueError("组件展开大小或文件数量异常。")
        dest = self.directory.joinpath(*parts)
        # Do not allow links, aliases, junctions or duplicate names to replace
        # anything. All extraction runs in a brand-new, non-shared install slot.
        if dest.resolve() != dest:
            raise ValueError("组件目录指向其他位置，已停止。")
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as output:
            while size:
                checkpoint(self.cancel)
                chunk = source.read(min(size, 256 * 1024))
                if not chunk:
                    raise ValueError("组件文件未完整展开。")
                output.write(chunk)
                size -= len(chunk)

    def unpack(self, kind, path):
        if kind in ("source", "wheel"):
            with zipfile.ZipFile(path) as archive:
                for info in archive.infolist():
                    checkpoint(self.cancel)
                    if info.is_dir():
                        continue
                    # zipfile normalizes backslashes on Windows. Validate the original
                    # name, before normalization or NUL truncation can hide input.
                    dest = _path(kind, info.orig_filename)
                    if dest is None:
                        continue
                    if stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG):
                        raise ValueError("组件包不允许链接或特殊文件。")
                    with archive.open(info) as source:
                        self._copy(dest, info.file_size, source)
            return
        with tarfile.open(fileobj=path, mode="r|gz") as archive:
            for entry in archive:
                checkpoint(self.cancel)
                if entry.isdir():
                    continue
                if not entry.isfile():
                    raise ValueError("组件包不允许链接或特殊文件。")
                dest = _path(kind, entry.name)
                if dest is None:
                    continue
                with archive.extractfile(entry) as source:
                    self._copy(dest, entry.size, source)


def provision(directory, cancel, progress):
    if shutil.disk_usage(directory).free < EXPANDED_LIMIT + DOWNLOAD_LIMIT:
        raise ValueError("磁盘可用空间不足，安装 GSAS-II 请预留 1.4 GB。")
    extract = _Extract(directory, cancel)
    done = 0
    last = -1
    for package in manifest.PACKAGES:
        checkpoint(cancel)

        def report(size):
            nonlocal last
            value = int(78 * (done + size) / DOWNLOAD_LIMIT)
            if value > last:
                progress(value, f"下载并校验 {package.name}")
                last = value

        try:
            with TemporaryFile(dir=directory) as stream:
                _download(package, stream, cancel, report)
                done += package.size or SOURCE_LIMIT
                progress(int(78 * done / DOWNLOAD_LIMIT), f"正在配置 {package.name}")
                extract.unpack(package.kind, stream)
        except (tarfile.TarError, zipfile.BadZipFile, EOFError):
            raise ValueError(f"{package.name} 结构损坏，未安装。") from None
    checkpoint(cancel)
    for relative in ("python/python.exe", "engine/LICENSE", "engine/GSASII/GSASIIscriptable.py",
                     "engine/GSASII/pypowder.cp312-win_amd64.pyd", "engine/GSASII/pyspg.cp312-win_amd64.pyd"):
        if not (directory / relative).is_file():
            raise ValueError("GSAS-II 组件缺少运行文件或许可。")
    if os.name == "nt":
        from .updates import _mark_internet_zone
        _mark_internet_zone(directory / "python/python.exe")
