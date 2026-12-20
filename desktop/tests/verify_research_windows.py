"""Exercise the current local Windows runner on an inactive desktop.

Run from desktop with a trusted, freshly linked UI in flutter_ui/build.
Pass the executable path as the only argument. No server or real data needed.
"""
import ctypes as c
from ctypes import wintypes as w
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
import uuid

from private_windows import ROOT, _private_child, api

BUILD = (ROOT / "flutter_ui/build").resolve()


def scene(length):
    return {
        "name": "synthetic.cif", "view_id": f"v{length}",
        "cell": [6, 6, 6, 90, 90, 90],
        "cell_corners": [[a, b, d] for a in (-3, 3) for b in (-3, 3) for d in (-3, 3)],
        "atoms": [
            dict(index=i, element="Si", x=x, y=y, z=z, frac=[0, 0, 0], occupancy=1, label=f"Si{i}")
            for i, (x, y, z) in enumerate([(-length, 0, 0), (0, 0, 0), (0, length, 0)])
        ],
        "bonds": [], "summary": {"cell": {"volume": 216}, "symmetry": {"sg": "P 1", "it": 1}},
    }


class Editor:
    def __init__(self, exe):
        self.p = subprocess.Popen([str(exe), "--research-window-v1"], cwd=exe.parent,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=sys.stderr, creationflags=subprocess.CREATE_NO_WINDOW)
        self.frames = queue.Queue()
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        for line in self.p.stdout:
            if line.startswith(b"RESEARCH1 "):
                self.frames.put(json.loads(line[10:]))
        self.frames.put(None)

    def send(self, kind, **values):
        frame = json.dumps(dict(type=kind, **values), ensure_ascii=False)
        self.p.stdin.write(("RESEARCH1 " + frame + "\n").encode())
        self.p.stdin.flush()

    def expect(self, kind):
        while True:
            event = self.frames.get(timeout=18)
            if not event:
                raise RuntimeError(f"Window exited before {kind}, code {self.p.poll()}")
            if event["type"] == kind:
                return event
            if event["type"] != "state":
                raise RuntimeError(f"Expected {kind}, got {event['type']}")

    def stop(self):
        if self.p.poll() is None:
            self.p.kill()
        self.p.wait(timeout=5)
        self.p.stdin.close()
        self.p.stdout.close()


def exercise(label, exe):
    user = c.WinDLL("user32", use_last_error=True)
    desktop = api(user, "GetThreadDesktop", w.HANDLE, w.DWORD)(threading.get_native_id())
    info = api(user, "GetUserObjectInformationW", w.BOOL, w.HANDLE, c.c_int,
               w.LPVOID, w.DWORD, c.POINTER(w.DWORD))
    text, used, active = c.create_unicode_buffer(128), w.DWORD(), w.BOOL()
    if (not re.fullmatch(r"Research-[0-9a-f]{32}", label)
            or not info(desktop, 2, text, c.sizeof(text), c.byref(used)) or text.value != label
            or not info(desktop, 6, c.byref(active), c.sizeof(active), c.byref(used)) or active.value):
        raise RuntimeError("Expected inactive test desktop")
    print("PRIVATE DESKTOP VERIFIED")
    find = api(user, "FindWindowW", w.HWND, w.LPCWSTR, w.LPCWSTR)
    owner = api(user, "GetWindowThreadProcessId", w.DWORD, w.HWND, c.POINTER(w.DWORD))
    visible = api(user, "IsWindowVisible", w.BOOL, w.HWND)
    post = api(user, "PostMessageW", w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
    windows = []
    try:
        for i in (1, 2):
            window = Editor(exe)
            windows.append(window)
            title = f"三维测量 · 合成样品 {i} · synthetic.cif"
            window.send("open", tool="crystal", project=f"P{i}", label=title,
                        data={"geometry": scene(i), "name": "synthetic.cif"}, initial={})
            window.expect("ready")
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                hwnd = find("FLUTTER_RUNNER_WIN32_WINDOW", title)
                pid = w.DWORD()
                if hwnd and visible(hwnd) and owner(hwnd, c.byref(pid)) and pid.value == window.p.pid:
                    window.hwnd = hwnd
                    break
                time.sleep(.05)
            else:
                raise RuntimeError(f"Window {i} title or owner mismatch")
        a, b = windows
        print("PASS two native windows with distinct titles and owners")
        for window in windows:
            window.send("freeze")
            if window.expect("frozen").get("ok") is not True:
                raise RuntimeError("Editor refused clean shutdown checkpoint")
            window.send("resume")
        print("PASS freeze and resume")
        a.send("focus")
        if not post(a.hwnd, 0x0010, 0, 0):
            raise c.WinError(c.get_last_error())
        a.expect("finished")
        if a.p.wait(timeout=10) != 0 or b.p.poll() is not None:
            raise RuntimeError("Window lifecycle mismatch")
        print("PASS WM_CLOSE affects its own window only")
        b.send("freeze")
        if not b.expect("frozen").get("ok"):
            raise RuntimeError("Second editor not responsive")
        b.send("quit")
        if b.p.wait(timeout=10) != 0:
            raise RuntimeError("Quit failed")
        print("PASS second window remains responsive and exits cleanly")
    finally:
        for window in windows:
            window.stop()


def main(exe):
    if os.name != "nt" or Path.cwd() != ROOT:
        raise ValueError("Run from the Windows desktop source folder")
    with tempfile.TemporaryDirectory(dir=BUILD, prefix="research-check-") as temp:
        root = Path(temp)
        env = {k: os.environ[k] for k in ("SystemRoot", "PATH", "WINDIR", "COMSPEC") if k in os.environ}
        for k in ("TEMP", "TMP", "TMPDIR", "LOCALAPPDATA", "APPDATA", "USERPROFILE"):
            env[k] = temp
        label = "Research-" + uuid.uuid4().hex
        code = _private_child(label, root, env, [sys.executable, "-B", str(Path(__file__).resolve()),
                                                   str(exe), label])
        output = (root / "test.log").read_text(encoding="utf-8")
        print(output)
        if code != 0 or output.count("PASS ") != 4:
            raise SystemExit(f"Editor test failed ({code})")


if __name__ == "__main__":
    binary = Path(sys.argv[1]).resolve(strict=True)
    if not binary.is_relative_to(BUILD) or binary.name not in ("research.exe", "crystal_ui.exe"):
        raise SystemExit("Expected a local test runner in flutter_ui/build")
    if len(sys.argv) == 2:
        main(binary)
    elif len(sys.argv) == 3 and Path.cwd().parent == BUILD and Path.cwd().name.startswith("research-check-"):
        sys.stdout = sys.stderr = Path("test.log").open("x", encoding="utf-8", buffering=1)
        exercise(sys.argv[2], binary)
    else:
        raise SystemExit(2)
