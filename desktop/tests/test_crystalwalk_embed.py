# -*- coding: utf-8 -*-
"""CrystalWalk 必须**嵌在工具窗口里**，不是外面飘着的窗口。

判据是 Win32 硬事实：子窗口的父句柄必须等于 Tk 框架的句柄。
只断言"函数没抛异常"是没用的——那正是上一轮的教训。
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ctypes
import tkinter as tk


ok = [0, 0]


def check(label, cond, extra=""):
    if cond:
        ok[0] += 1
        print("  [OK] %s %s" % (label, extra))
    else:
        ok[1] += 1
        print("  [FAIL] %s %s" % (label, extra))


def main():
    try:
        import crystalwalk as CW
    except Exception as exc:      # noqa: BLE001
        check("crystalwalk 模块可导入", False, str(exc)[:60])
        return
    check("模块可导入", True)
    check("上游代码就位（assets/crystalwalk）", CW.available(), CW.ENGINE)
    if not CW.available():
        return

    root = tk.Tk()
    root.geometry("760x520")
    holder = tk.Frame(root, bg="#0f141b")
    holder.pack(fill="both", expand=True, padx=8, pady=8)
    root.update()

    emb = None
    try:
        emb = CW.open_embedded(holder, timeout=20)
        check("拿到嵌入句柄", bool(emb and emb.hwnd), getattr(emb, "hwnd", None))
        if emb and emb.hwnd:
            got = ctypes.windll.user32.GetParent(emb.hwnd)
            want = holder.winfo_id()
            check("窗口的父句柄 == Tk 框架句柄（真的嵌进去了）", got == want,
                  "%s vs %s" % (got, want))
            emb.resize(500, 380)
            time.sleep(0.2)
    except Exception as exc:      # noqa: BLE001
        check("能嵌入 WebView", False, str(exc)[:80])
    finally:
        if emb is not None:
            emb.close()
        try:
            root.destroy()
        except Exception:      # noqa: BLE001
            pass

    print(chr(10) + "CrystalWalk 嵌入自测：%d 项通过，%d 项失败" % (ok[0], ok[1]))
    sys.exit(1 if ok[1] else 0)


main()
