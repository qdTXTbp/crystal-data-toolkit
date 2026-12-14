# -*- coding: utf-8 -*-
"""「绘图」页：科学图表、分子结构图、表格、列表与文献，四个入口都要在。

用户原话："我没看到这些图表制图的入口" —— 功能有，但埋在「分析」里等于没有。
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tkinter as tk
import jws2csv as J   # noqa: E402

ok = [0, 0]


def check(label, cond, extra=""):
    if cond:
        ok[0] += 1
        print("  [OK] %s %s" % (label, extra))
    else:
        ok[1] += 1
        print("  [FAIL] %s %s" % (label, extra))


def walk(w, out=None):
    out = [] if out is None else out
    for c in w.winfo_children():
        out.append(c)
        walk(c, out)
    return out


def fake_mainloop(self):
    app = self
    app.update()
    nb = app.left_nb
    tabs = [nb.tab(t, "text") for t in nb.tabs()]
    check("有独立的「绘图」页", "绘图" in tabs, tabs)

    if "绘图" not in tabs:
        app.destroy()
        return
    frame = None
    for t in nb.tabs():
        if nb.tab(t, "text") == "绘图":
            frame = app.nametowidget(t)
            break
    texts = []
    for w in walk(frame):
        try:
            texts.append(str(w.cget("text")).strip())
        except Exception:
            pass
    joined = " ".join(texts)
    for key in ("科学图表", "分子结构图", "表格工坊", "列表与文献工坊"):
        check("绘图页有「%s」" % key, key in joined)

    # 两个新窗口能打开
    for name, opener in (("科学图表", app.open_chart_studio),
                         ("分子结构图", app.open_molecule_figure)):
        try:
            win = opener()
            app.update()
            check("%s 能打开" % name, win is not None and len(walk(win)) > 3)
            if win is not None:
                win.destroy()
        except Exception as exc:      # noqa: BLE001
            check("%s 能打开" % name, False, str(exc)[:60])

    app.destroy()


tk.Tk.mainloop = fake_mainloop
J._run_gui()
print(chr(10) + "绘图页自测：%d 项通过，%d 项失败" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)
