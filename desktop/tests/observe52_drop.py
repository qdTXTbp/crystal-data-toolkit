"""Bounded WM_DROPFILES exercise for a newly started disposable 5.2.0 window."""
import ctypes as c
from ctypes import wintypes as w
from contextlib import closing
import hashlib
import sqlite3
import struct
import time

from private_windows import api

FIXTURE = "隔离验证 · 拉曼谱.csv"
CONTENTS = ("Raman shift (cm^-1),Intensity\r\n" +
            "".join(f"{300+i},{1+30/(1+(i-16)**2)}\r\n" for i in range(33))).encode("utf-8-sig")


OTHER = "第二份对照 · 样品 乙.csv"
OTHER_CONTENTS = ("Raman shift (cm^-1),Intensity\r\n" +
                  "".join(f"{300+i},{3+20/(1+(i-20)**2)}\r\n" for i in range(33))).encode("utf-8-sig")


def fixtures(folder):
    from pathlib import Path
    build = Path(__file__).resolve().parents[1] / "flutter_ui/build"
    if (folder.resolve() != folder or folder.parent.parent != build or
            not folder.parent.name.startswith("observe52-") or folder.name not in {"drop","drop-multi"}):
        raise ValueError("Unexpected private fixture folder")
    files = {folder / FIXTURE: CONTENTS}
    if folder.name == "drop-multi":
        files[folder / OTHER] = OTHER_CONTENTS
    return files


def packet(paths):
    # DROPFILES.pFiles, pt.x, pt.y, client coordinates, wide characters.
    names = "\0".join(map(str, paths)) + "\0\0"
    return struct.pack("<IiiII", 20, 100, 100, 0, 1) + names.encode("utf-16-le")


def deliver(win, main, guard, path, *others):
    """One HDROP to the checked job window, with either one or two test files."""
    files = fixtures(path.parent)
    if ((path, *others) != tuple(files) or
            any(p.resolve() != p or p.read_bytes() != raw for p,raw in files.items())):
        raise ValueError("Unexpected drop fixture")
    guard()
    kernel = c.WinDLL("kernel32", use_last_error=True)
    allocate = api(kernel, "GlobalAlloc", w.HANDLE, w.UINT, c.c_size_t)
    lock = api(kernel, "GlobalLock", w.LPVOID, w.HANDLE)
    unlock = api(kernel, "GlobalUnlock", w.BOOL, w.HANDLE)
    free = api(kernel, "GlobalFree", w.HANDLE, w.HANDLE)
    payload = packet(files)
    hdrop = allocate(0x42, len(payload))  # GMEM_MOVEABLE | GMEM_ZEROINIT
    if not hdrop:
        raise c.WinError(c.get_last_error())
    try:
        ptr = lock(hdrop)
        if not ptr:
            raise c.WinError(c.get_last_error())
        c.memmove(ptr, payload, len(payload))
        unlock(hdrop)
        query = api(c.WinDLL("shell32"), "DragQueryFileW", w.UINT,
                    w.HANDLE, w.UINT, w.LPWSTR, w.UINT)
        if query(hdrop, 0xffffffff, None, 0) != len(files):
            raise RuntimeError("Incorrect file count in HDROP")
        for i, p in enumerate(files):
            check = c.create_unicode_buffer(len(str(p))+1)
            if not query(hdrop, i, check, len(check)) or check.value != str(p):
                raise RuntimeError("The test HDROP did not round trip")
        guard()
        if not win.post(main, 0x0233, hdrop, 0):
            raise c.WinError(c.get_last_error())
        # The receiver owns this WM_DROPFILES and calls DragFinish.
        hdrop = None
    finally:
        if hdrop:
            free(hdrop)


def poll(reader, guard, required, absent=(), *, paths=()):
    deadline = time.monotonic() + 20
    labels = []
    while time.monotonic() < deadline:
        guard()
        nodes = reader.read(allowed_values=paths)
        labels = [v[0] for v in nodes]
        shown = "\n".join(labels)
        if all(s in shown for s in required) and all(s not in shown for s in absent):
            return nodes
        time.sleep(.12)
    print("Isolated window labels", labels[:90])
    raise RuntimeError("Expected accessible text", required, absent)


def exercise(win, main, reader, guard, data, trace, elapsed, click):
    nodes = poll(reader, guard, ["打开拉曼示例"])
    trace.update(home_ms=elapsed(), home=[n[0] for n in nodes])
    files = fixtures(data.parent)
    for p, raw in files.items():
        with p.open("xb") as stream:
            stream.write(raw)
    trace.update(post_drop_ms=elapsed(), drop_count=len(files))
    deliver(win, main, guard, *files)
    expected = ["核对拖入的文件", FIXTURE, "选择测量技术与实际单位", "原始文件预览", "取消"]
    if len(files) > 1:
        expected.append("完整文件清单")
    # SelectableText exposes the single filename as a value on Windows.
    # Accept only our known synthetic name, including on the return check.
    names = (FIXTURE,) if len(files) == 1 else ()
    nodes = poll(reader, guard, expected, paths=names)
    trace.update(review_ms=elapsed(), review=[n[0] for n in nodes if any(k in n[0] for k in expected)])
    if len(files) > 1:
        expand = next(n for n in nodes if "完整文件清单" in n[0])
        click(expand)
        paths = tuple(map(str, files))
        nodes = poll(reader, guard, [*paths, "取消"], paths=paths)
        trace.update(list_ms=elapsed(), list_checked=[p.name for p in files])
    cancel, = (n for n in nodes if n[0].splitlines()[0].split(". ")[0] == "取消")
    click(cancel)
    poll(reader, guard, ["打开拉曼示例"], ["核对拖入的文件", *[p.name for p in files]], paths=names)
    trace.update(back_ms=elapsed(), cancelled=True)


def verify_empty(data):
    path = data / "项目/projects.sqlite3"
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        counts = {name: db.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
                  for name in ("projects", "assets", "results", "outputs")}
    files = fixtures(data.parent)
    if any(p.resolve() != p or p.read_bytes() != raw for p,raw in files.items()) or any(counts.values()):
        raise AssertionError("Cancelled drop changed the test source or the library")
    items = [dict(file=p.name, size=len(raw), sha256=hashlib.sha256(raw).hexdigest())
             for p,raw in files.items()]
    if len(items) == 1:
        return dict(**items[0], records=counts)
    return dict(files=items, records=counts)
