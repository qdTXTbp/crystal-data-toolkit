# -*- coding: utf-8 -*-
"""分子结构图：点「生成」必须真的出图。

用户反馈"点击生成没有反应"——根因是 cheminfo 没在模块级导入，
NameError 被 Tk 回调吞掉，界面上什么都不发生。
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

    check("cheminfo 已在模块级可用", getattr(J, "cheminfo", None) is not None)
    check("mollib 已在模块级可用", getattr(J, "mollib", None) is not None)

    win = app.open_molecule_figure()
    app.update()
    check("窗口能打开", win is not None)
    if win is None:
        app.destroy()
        return

    canvases = [w for w in walk(win) if w.winfo_class() == "Canvas"]
    check("有画布", len(canvases) >= 1, len(canvases))

    btn = None
    for w in walk(win):
        try:
            if str(w.cget("text")) == "生成":
                btn = w
                break
        except Exception:
            continue
    check("有「生成」按钮", btn is not None)
    if btn is not None:
        btn.invoke()
        app.update()

    if canvases:
        items = canvases[0].find_all()
        check("点生成后画布上有内容（不是空白）", len(items) >= 1, len(items))

    labels = []
    for w in walk(win):
        if w.winfo_class() == "TLabel":
            try:
                labels.append(str(w.cget("text")))
            except Exception:
                pass
    joined = " | ".join(labels)
    check("状态栏给出了分子式", "已生成" in joined, joined[:60])

    # 切到 3D 也要能出图
    combo = None
    for w in walk(win):
        if w.winfo_class() == "TCombobox":
            combo = w
            break
    if combo is not None:
        combo.set("3D 球棍")
        if btn is not None:
            btn.invoke()
            app.update()
        items = canvases[0].find_all() if canvases else []
        check("切 3D 后仍能出图", len(items) >= 1, len(items))

    win.destroy()
    app.destroy()


tk.Tk.mainloop = fake_mainloop
J._run_gui()
print(chr(10) + "分子结构图：%d 项通过，%d 项失败" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)
