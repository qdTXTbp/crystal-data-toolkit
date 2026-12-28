"""Bounded RRUFF transfers to a new staging file, never to the user's archive.

A normal GET is the only required capability. Only combine ranges from the
same effective URI with an identical strong validator (RFC 9110 section 15.3.7.3).
There is no on-disk cache of unfinished requests. Cancellation discards staging.
"""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
import math
import os
import re
import shutil
from threading import Event, Lock
from time import monotonic

SPLIT_MIN = 8 * 1024**2
BLOCK = 256 * 1024
_STRONG = re.compile(r'"[!#-~]{1,240}"')


class _Interrupted(Exception):
    """A read was cut short. Filesystem, user cancellation and format errors do not retry."""


def _header(response, name):
    headers = response.headers
    if hasattr(headers, "get_all"):
        values = headers.get_all(name, [])
    else:
        values = [v for k, v in headers.items() if k.casefold() == name.casefold()]
    if len(values)>1 or values and not isinstance(values[0], str):
        raise ValueError("数据包响应头不一致。")
    return values[0].strip() if values else ""


def _address(response, url):
    target = getattr(response, "geturl", None)
    return target() if callable(target) else url


def _length(response, limit):
    if _header(response, "Content-Encoding").lower() not in ("", "identity"):
        raise ValueError("参考库数据包编码不受支持。")
    size = _header(response, "Content-Length")
    if not size:
        return 0
    if (not re.fullmatch(r"[0-9]{1,12}", size) or not 0 < int(size) <= limit
            or _header(response, "Transfer-Encoding")):
        raise ValueError("数据包长度异常或超出预期大小。")
    return int(size)


def _full(response, folder, limit, update):
    if "html" in _header(response, "Content-Type").lower():
        update(stage="browser")
        raise ValueError("请在浏览器获取 ZIP 后导入。")
    if getattr(response, "status", 200) != 200 or _header(response, "Content-Range"):
        raise ValueError("未收到完整的参考库数据包。")
    size = _length(response, limit)
    if shutil.disk_usage(folder).free < (size or limit)+1024**2:
        raise ValueError("可用空间不足。")
    return size


def _part(response, address, url, tag, pos, size):
    if (getattr(response, "status", None) != 206 or _address(response, url) != address
            or _header(response, "ETag") != tag or not _STRONG.fullmatch(tag)
            or _header(response, "Content-Range").lower() != f"bytes {pos}-{size-1}/{size}"
            or "html" in _header(response, "Content-Type").lower()
            or _length(response, size) != size-pos):
        raise ValueError("数据包分段或版本不一致。")


class _Progress:
    def __init__(self, update, size):
        self.update, self.size = update, size
        self.lock = Lock()
        self.reset(1)

    def reset(self, streams, offset=0, *, resumed=False):
        self.current = [offset, 0]
        self.streams = streams
        self.resumed = resumed
        self.start = self.last = monotonic()
        self.offset = offset
        self.rate = 0
        self.update(received=offset, total=self.size, rate_bps=0, eta_seconds=None,
                    streams=streams, resumed=resumed)

    def add(self, lane, count, *, finish=False):
        with self.lock:
            self.current[lane] += count
            now = monotonic()
            if not finish and now-self.last < .18:
                return
            got = sum(self.current)
            if now-self.start >= .15:
                self.rate = int((got-self.offset)/(now-self.start))
            eta = math.ceil(max(0, self.size-got)/self.rate) if self.size and self.rate else None
            self.last = now
            self.update(received=got, rate_bps=self.rate, eta_seconds=0 if finish else eta)


def _copy(response, output, n, limit, check, meter, lane=0, *, prefix=False, abort=None):
    """Read a whole body of n bytes (0 means unknown) or a bounded prefix."""
    read = 0
    while True:
        check()
        if abort is not None and abort.is_set():
            return
        request = min(BLOCK, n-read if n else limit+1-read)
        if request <= 0 and prefix:
            return
        try:
            chunk = response.read(request or 1)
        except (OSError, HTTPException) as exc:
            raise _Interrupted from exc
        if not chunk:
            if n and read != n:
                raise _Interrupted
            if not read:
                raise ValueError("参考库返回空文件。")
            return
        if len(chunk)>request:
            raise ValueError("数据包超过预期大小。")
        read += len(chunk)
        if read > limit:
            raise ValueError("数据包超过预期大小。")
        if output.write(chunk) != len(chunk):
            raise OSError("磁盘写入不完整。")
        meter.add(lane, len(chunk))


def _split(response, output, url, address, size, tag, opener, check, meter):
    """Keep the original stream available as fallback for an unsupported range."""
    midpoint = size // 2
    stop = Event()
    meter.reset(2)

    def tail():
        check()
        try:
            with opener(url, start=midpoint, etag=tag) as part:
                _part(part, address, url, tag, midpoint, size)
                # Independent file offsets, disjoint writes and a single final file.
                with open(output.name, "r+b") as dest:
                    if not os.path.samestat(os.fstat(dest.fileno()), os.fstat(output.fileno())):
                        raise ValueError("下载暂存文件已变化。")
                    dest.seek(midpoint)
                    _copy(part, dest, size-midpoint, size-midpoint, check, meter, 1, abort=stop)
                return True
        except (ValueError, OSError, HTTPException, _Interrupted):
            return False

    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="rruff-range") as pool:
        task = pool.submit(tail)
        try:
            _copy(response, output, midpoint, midpoint, check, meter, prefix=True)
            output.flush()
            if task.result():
                check()
                return
        finally:
            stop.set()
    check()
    # The server ignored the range, declined it, or changed the representation.
    # Do not start another GET. Continue the original representation in order.
    output.truncate(midpoint)
    meter.reset(1, midpoint)
    _copy(response, output, size-midpoint, size-midpoint, check, meter)


def download(url, dest, limit, opener, check, update):
    check()
    update(stage="download", streams=1, resumed=False, rate_bps=0, eta_seconds=None)
    with opener(url) as response, dest.open("xb") as output:
        check()
        size = _full(response, dest.parent, limit, update)
        address = _address(response, url)
        tag = _header(response, "ETag")
        trusted = size and _STRONG.fullmatch(tag)
        meter = _Progress(update, size)
        try:
            if (trusted and size >= SPLIT_MIN and
                    _header(response,"Accept-Ranges").lower() == "bytes"):
                _split(response, output, url, address, size, tag, opener, check, meter)
            else:
                _copy(response, output, size, limit, check, meter)
        except _Interrupted:
            check()
            start = output.tell()
            if not trusted or not 0 < start < size:
                raise ValueError("数据包下载中断，未安装。") from None
            # One in-job recovery only. Stop on a bad range, and never append an
            # unconditional 200 response after the previously received bytes.
            output.truncate(start)
            try:
                with opener(url, start=start, etag=tag) as part:
                    check()
                    if getattr(part, "status", None) == 200:
                        output.seek(0)
                        output.truncate(0)
                        size = _full(part, dest.parent, limit, update)
                        meter = _Progress(update, size)
                        start = 0
                    else:
                        _part(part, address, url, tag, start, size)
                        meter.reset(1, start, resumed=True)
                    _copy(part, output, size-start, limit-start, check, meter)
            except _Interrupted:
                raise ValueError("参考库下载再次中断，未安装。请稍后重试。") from None
        check()
        output.flush()
        total = os.fstat(output.fileno()).st_size
        if not 0 < total <= limit or size and total != size or sum(meter.current) != total:
            raise ValueError("下载不完整。")
        meter.add(0, 0, finish=True)
