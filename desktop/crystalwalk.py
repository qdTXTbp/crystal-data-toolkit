# -*- coding: utf-8 -*-
"""CrystalWalk（MIT）内嵌：把上游 WebGL 界面装进本工具的窗口里。

代码来源：https://github.com/gvcm/CWAPP （MIT，F. Bardella 等）
离线适配版位于 assets/crystalwalk，保留上游许可，禁用遥测与网络共享。

三个约束互相打架，只能这么解：
  1. CrystalWalk 是 WebGL 应用，只能在浏览器内核里跑 —— 用系统自带 WebView2。
  2. pywebview 要求 webview.start() 在**主线程**，而 Tk 占着主线程
     —— WebView 放到子进程。
  3. 用户要求"在工具内部"，不能是外面飘着的窗口
     —— 父进程用 Win32 把子进程窗口收进 Tk 框架：
        先 SetWindowLong(WS_CHILD)，再 SetParent，最后 MoveWindow 跟随布局。
"""

import os
import subprocess
import sys
import time

__all__ = ["available", "open_embedded", "open_window", "Embedded", "ENGINE", "SOURCE"]

ENGINE = "CrystalWalk (MIT)"
SOURCE = "https://github.com/gvcm/CWAPP"
_TITLE_PREFIX = "CrystalWalkEmbed"


def _base_dir():
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def _dir():
    return os.path.join(_base_dir(), "assets", "crystalwalk")


def available():
    return os.path.isfile(os.path.join(_dir(), "index.html"))


def _index_url():
    return "file:///" + os.path.join(_dir(), "index.html").replace(chr(92), "/")


class Embedded(object):
    """嵌入到 Tk 框架里的 CrystalWalk 窗口句柄。"""

    def __init__(self, hwnd, proc):
        self.hwnd = hwnd
        self.proc = proc

    def resize(self, width, height):
        try:
            import ctypes
            ctypes.windll.user32.MoveWindow(self.hwnd, 0, 0, int(width), int(height), True)
        except Exception:      # noqa: BLE001
            pass

    def close(self):
        try:
            import ctypes
            ctypes.windll.user32.DestroyWindow(self.hwnd)
        except Exception:      # noqa: BLE001
            pass
        try:
            if self.proc and self.proc.poll() is None:
                self.proc.terminate()
        except Exception:      # noqa: BLE001
            pass


def _spawn_child(title, url):
    if getattr(sys, "frozen", False):
        args = [sys.executable, "--crystalwalk-window", title, url]
    else:
        args = [sys.executable, os.path.join(_base_dir(), "jws2csv.py"),
                "--crystalwalk-window", title, url]
    return subprocess.Popen(args, close_fds=True)


def open_embedded(parent_widget, timeout=15.0):
    """把 CrystalWalk 嵌进 parent_widget（Tk 控件）。返回 Embedded。"""
    if not available():
        raise RuntimeError("缺少 assets/crystalwalk")
    import ctypes
    user32 = ctypes.windll.user32

    title = "%s_%d" % (_TITLE_PREFIX, int(time.time() * 1000) % 1000000)
    proc = _spawn_child(title, _index_url())

    hwnd = 0
    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(0.12)
        hwnd = user32.FindWindowW(None, title)
        if hwnd:
            break
        if proc.poll() is not None:
            raise RuntimeError("CrystalWalk 子进程提前退出（%s）" % proc.returncode)

    if not hwnd:
        try:
            proc.terminate()
        except Exception:      # noqa: BLE001
            pass
        raise RuntimeError("没等到 CrystalWalk 窗口")

    GWL_STYLE = -16
    WS_CHILD = 0x40000000
    WS_POPUP = 0x80000000
    style = user32.GetWindowLongW(hwnd, GWL_STYLE)
    user32.SetWindowLongW(hwnd, GWL_STYLE, (style & ~WS_POPUP) | WS_CHILD)

    parent = parent_widget.winfo_id()
    user32.SetParent(hwnd, parent)
    time.sleep(0.15)
    w = max(200, parent_widget.winfo_width())
    h = max(150, parent_widget.winfo_height())
    user32.MoveWindow(hwnd, 0, 0, w, h, True)
    return Embedded(hwnd, proc)


def open_window(title="CrystalWalk"):
    """单独窗口（不嵌入）：CLI 用，也作为嵌入失败时的兜底。"""
    if not available():
        raise RuntimeError("缺少 assets/crystalwalk")
    import webview
    webview.create_window(title, url=_index_url(), width=1200, height=800)
    webview.start()
    return True
