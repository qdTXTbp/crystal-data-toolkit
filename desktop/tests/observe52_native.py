"""Read MSAA only on the new inactive desktop, in a verified test job.

No system input, focus switching, screen reads or clipboard access. This is
deliberately separate from the pixel captures in observe52_scene.py.
"""
import ctypes as c
from ctypes import wintypes as w
import json
from contextlib import closing
import hashlib
import sqlite3
import threading
import time
import uuid

from private_windows import api
from smoke_window import _Windows, JobLimits


def private(label):
    win = _Windows()
    user = c.WinDLL("user32", use_last_error=True)
    desktop = api(user, "GetThreadDesktop", w.HANDLE, w.DWORD)(threading.get_native_id())
    name, size = c.create_unicode_buffer(128), w.DWORD()
    if (not win.info(desktop, 2, name, c.sizeof(name), c.byref(size)) or name.value != label):
        raise RuntimeError("Unexpected desktop")
    win.isolated(desktop)
    return win, user, desktop


class Variant(c.Structure):
    # Only VT_I4 child indices are sent. Two pointers cover the BRECORD union.
    _fields_ = [("kind", w.WORD), ("reserved", w.WORD * 3), ("payload", c.c_void_p * 2)]


def method(p, slot, *types):
    """IAccessible, IDispatch and IUnknown from oleacc.h."""
    address = c.cast(p, c.POINTER(c.POINTER(c.c_void_p))).contents[slot]
    func = c.WINFUNCTYPE(c.c_long, c.c_void_p, *types)(address)
    return lambda *args: func(p, *args)


class Accessible:
    def __init__(self, user, view):
        self.view = view
        self.ole = c.WinDLL("ole32")
        if api(self.ole, "CoInitializeEx", c.c_long, w.LPVOID, w.DWORD)(None, 2) < 0:
            raise RuntimeError("MSAA needs a COM apartment")
        self.iid = (c.c_byte * 16).from_buffer_copy(
            uuid.UUID("618736e0-3c3d-11cf-810c-00aa00389b71").bytes_le)
        self.attach = api(c.WinDLL("oleacc"), "AccessibleObjectFromWindow", c.c_long,
                          w.HWND, w.DWORD, w.LPVOID, w.LPVOID)
        self.free = api(c.WinDLL("oleaut32"), "SysFreeString", None, c.c_void_p)
        self.local = api(user, "ScreenToClient", w.BOOL, w.HWND, c.POINTER(w.POINT))
        size = w.RECT()
        if not api(user, "GetClientRect", w.BOOL, w.HWND, c.POINTER(w.RECT))(view, c.byref(size)):
            raise c.WinError(c.get_last_error())
        self.width, self.height = size.right, size.bottom
        self.dpi = api(user, "GetDpiForWindow", w.UINT, w.HWND)(view)

    def read(self, *, allowed_values=()):
        root = c.c_void_p()
        # OBJID_CLIENT, not the desktop, taskbar or a foreground window.
        if self.attach(self.view, 0xfffffffc, self.iid, c.byref(root)) != 0 or not root:
            raise RuntimeError("No accessible Flutter view")
        try:
            return list(self._nodes(root, allowed_values=allowed_values))
        finally:
            method(root, 2)()  # IUnknown::Release

    def _nodes(self, ptr, depth=0, allowed_values=()):
        # Read-only SelectableText may expose its file path as accValue. Retain
        # only exact matches for the caller's known, synthetic input paths.
        for slot in ((10, 11) if allowed_values else (10,)):
            text = c.c_void_p()
            if method(ptr, slot, Variant, w.LPVOID)(Variant(3), c.byref(text)) != 0 or not text:
                continue
            try:
                value = c.wstring_at(text)
                if not value or slot == 11 and value not in allowed_values:
                    continue
                left, top, width, height = rect = [w.LONG() for _ in range(4)]
                locate = method(ptr, 22, *([w.LPVOID] * 4), Variant)
                if locate(*(c.byref(v) for v in rect), Variant(3)) == 0:
                    pt = w.POINT(left.value + width.value // 2, top.value + height.value // 2)
                    if (self.local(self.view, c.byref(pt)) and 0 < pt.x < self.width and
                            0 < pt.y < self.height):
                        yield value, pt.x, pt.y
            finally:
                self.free(text)
        count = w.LONG()
        if depth > 40 or method(ptr, 8, w.LPVOID)(c.byref(count)) != 0:
            return
        for i in range(1, count.value + 1):
            key, dispatch = Variant(3), c.c_void_p()
            key.payload[0] = i  # CHILDID_SELF is zero, MSAA children start at one.
            if method(ptr, 9, Variant, w.LPVOID)(key, c.byref(dispatch)) != 0 or not dispatch:
                continue
            try:
                child = c.c_void_p()
                if method(dispatch, 0, w.LPVOID, w.LPVOID)(self.iid, c.byref(child)) == 0 and child:
                    try:
                        yield from self._nodes(child, depth + 1, allowed_values)
                    finally:
                        method(child, 2)()
            finally:
                method(dispatch, 2)()


def inspect_peaks(data):
    path = data / "项目/projects.sqlite3"
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        assets = db.execute("SELECT id,name,sha256,content FROM assets").fetchall()
        rows = db.execute("SELECT * FROM results ORDER BY rowid").fetchall()
        if len(assets) != 1 or [r["operation"] for r in rows] != ["peaks", "preprocess", "peaks"]:
            raise AssertionError("Unexpected records in the disposable empty library")
        source, prep, peaks = assets[0], rows[1], rows[-1]
        params, result = json.loads(peaks["params"]), json.loads(peaks["data"])
        origins = params["provenance"]
        xs = [row["x"] for row in result["rows"]]
        if (not (prep["asset"] == peaks["asset"] == source["id"]) or
                hashlib.sha256(source["content"]).hexdigest() != source["sha256"] or
                origins["inputs"][0]["sha256"] != source["sha256"] or
                params["preparation"]["baseline"] != "linear" or origins["parent"] != prep["id"]
                or xs != [464.0, 608.0]):
            raise AssertionError("Peaks, original or preparation lineage differ")
        return dict(file=source["name"], sha256=source["sha256"], axis=result["axis"],
                    prepared=prep["id"], parent=origins["parent"], peaks=peaks["id"], x=xs)


def run(label, exe, data, env, *, studio=False, drop=False):
    win, user, desktop = private(label)
    api(user, "SetProcessDpiAwarenessContext", w.BOOL, w.HANDLE)(-4)
    find = api(user, "FindWindowExW", w.HWND, w.HWND, w.HWND, w.LPCWSTR, w.LPCWSTR)
    marker = data / "备份/增量/session.state"
    if data.exists() and any(data.iterdir()):
        raise RuntimeError("The native exercise must start with a new empty library")
    job = win.make_job(None, None)
    if not job:
        raise c.WinError(c.get_last_error())
    pi = reader = None
    try:
        limits = JobLimits(flags=0x2000)  # KILL_ON_JOB_CLOSE, including the frozen service
        if not win.limit(job, 9, c.byref(limits), c.sizeof(limits)):
            raise c.WinError(c.get_last_error())
        block = c.create_unicode_buffer("".join(f"{k}={v}\0" for k, v in sorted(env.items())))
        start = time.perf_counter()
        pi = win.launch(job, label, exe, exe.parent, block)
        elapsed = lambda: round(1000 * (time.perf_counter() - start), 1)
        while elapsed() < 45000:
            windows = win.owned_windows(desktop, {pi.pid})
            if windows and marker.exists() and marker.read_bytes() == b"open":
                main = windows[0][1]
                break
            time.sleep(.06)
        else:
            raise RuntimeError("No ready workspace")
        view = find(main, None, "FLUTTERVIEW", None)

        def guard():
            win.isolated(desktop)
            owner = w.DWORD()
            if (not view or (pi.pid, main) not in win.owned_windows(desktop, {pi.pid})
                    or not win.visible(view) or not win.owner(view, c.byref(owner))
                    or owner.value != pi.pid or view != find(main, None, "FLUTTERVIEW", None)):
                raise RuntimeError("The staged Flutter view was detached")
            handle = win.verified_process(job, pi.pid, exe)
            if not handle:
                raise RuntimeError("Process no longer verified")
            win.close(handle)

        guard()
        reader = Accessible(user, view)
        trace = dict(ready_ms=elapsed(), desktop="inactive", dpi=reader.dpi,
                     client=[reader.width, reader.height], clicks=[])
        def click(match):
            title, x, y = match
            trace["clicks"].append(dict(ms=elapsed(), label=title, x=x, y=y))
            # Target-specific window messages only. Recheck before each message.
            for message, buttons in [(0x200, 0), (0x201, 1), (0x202, 0)]:
                guard()
                if not win.post(view, message, buttons, x | (y << 16)):
                    raise c.WinError(c.get_last_error())
                time.sleep(.04)
            time.sleep(.45)

        if drop:
            from observe52_drop import exercise
            exercise(win, main, reader, guard, data, trace, elapsed, click)
        elif studio:
            checkpoints = [
                ("打开拉曼示例", []), ("预处理", ["合成拉曼.csv"]),
                ("预览", ["端点连线"]), ("应用", ["预览 · 待应用"]),
                ("找峰", ["草稿 · 未归档"]), ("预览", ["处理谱"]),
                ("应用", ["峰表 (2)", "预览 · 待应用"]),
                ("归档", ["草稿 · 未归档", "峰表 (2)"]),
                (None, ["已归档 · v2"])]
            for command, required in checkpoints:
                deadline = time.monotonic() + 20
                while time.monotonic() < deadline:
                    guard()
                    nodes = reader.read()
                    shown = "\n".join(n[0] for n in nodes)
                    # Prefer the toolbar. The tree may include earlier result names.
                    buttons = [n for n in nodes if n[0].splitlines()[0].split(". ")[0] == command]
                    if all(s in shown for s in required) and (not command or buttons):
                        break
                    time.sleep(.10)
                else:
                    print("Isolated window labels", [n[0] for n in nodes][:80])
                    raise RuntimeError("Missing studio action", command, required)
                if command == "打开拉曼示例":
                    trace.update(home_ms=elapsed(), home=[n[0] for n in nodes])
                if command is None:
                    trace.update(archive=required[0], archive_ms=elapsed())
                    break
                click(min(buttons, key=lambda n: n[1]))
        else:
            for prefix in ["拉曼光谱", "预处理", "④ 背景扣除", "端点连线", "预览处理",
                           "保存为新结果", "找峰", "分析并保存", "结果表", "1–2 / 2"]:
                deadline = time.monotonic() + 16
                while time.monotonic() < deadline:
                    guard()
                    nodes = reader.read()
                    match = next((n for n in nodes if n[0].startswith(prefix)), None)
                    if match and (prefix != "保存为新结果" or
                                  not any("预览后可查看" in n[0] for n in nodes)):
                        break
                    time.sleep(.10)
                else:
                    raise RuntimeError("MSAA did not find " + prefix)
                if prefix == "拉曼光谱":
                    trace["home_ms"] = elapsed()
                    trace["home"] = [n[0] for n in nodes]
                if prefix == "1–2 / 2":
                    trace.update(table=prefix, table_ms=elapsed())
                    break
                click(match)
        guard()
        at = elapsed()
        if not win.post(main, 0x10, 0, 0):
            raise c.WinError(c.get_last_error())
        win.exited(pi.process, 15000, "Flutter")
        if marker.read_bytes() != b"closed":
            raise RuntimeError("Native recovery marker not closed")
        trace.update(close_ms=round(elapsed() - at, 1), exit=0, marker="closed")
        if drop:
            from observe52_drop import verify_empty
            trace["verified"] = verify_empty(data)
        else:
            trace["verified"] = inspect_peaks(data)
        return trace
    finally:
        if reader is not None:
            api(reader.ole, "CoUninitialize", None)()
        if pi:
            win.close(pi.process)
        win.close(job)
