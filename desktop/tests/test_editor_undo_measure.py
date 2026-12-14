# -*- coding: utf-8 -*-
"""编辑器：量距离要出数，编辑要能撤销。

用户原话："测量距离不可用，而且操作不能撤销"。
所以这里真的点按钮、真的撤销，看模型是否回到上一步。
"""

import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tkinter as tk

import jws2csv as J   # noqa: E402

ok = [0, 0]
CIFS = sorted(glob.glob(os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "工具数据", "晶体结构", "*.cif")))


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


def find_button(win, keyword):
    for w in walk(win):
        try:
            if keyword in str(w.cget("text")):
                return w
        except Exception:
            continue
    return None


def status_text(win):
    out = []
    for w in walk(win):
        if w.winfo_class() == "TLabel":
            try:
                t = str(w.cget("text"))
                if t:
                    out.append(t)
            except Exception:
                pass
    return " | ".join(out)


def fake_mainloop(self):
    app = self
    app.update()
    if not CIFS:
        check("有可测 CIF", False)
        app.destroy()
        return
    app._last_cif = CIFS[0]
    win = app.open_structure_editor()
    app.update()
    check("编辑器能打开", win is not None)
    if win is None:
        app.destroy()
        return
    st = win._state

    # ---- 量距离 ----
    st["sel"] = 0
    btn = find_button(win, "测量距离")
    check("有「测量距离」按钮", btn is not None)
    btn.invoke()
    app.update()
    st["sel"] = 1
    btn.invoke()
    app.update()
    txt = status_text(win)
    check("两次选择后给出了距离", "距离" in txt and "Å" in txt, txt[-60:])

    # ---- 撤销 ----
    n0 = len(st["model"]["atoms"])
    elbtn = find_button(win, "加原子")
    check("有「加原子」按钮", elbtn is not None)
    elbtn.invoke()
    app.update()
    n1 = len(st["model"]["atoms"])
    check("加原子后模型变了", n1 == n0 + 1, (n0, n1))

    undo = find_button(win, "撤销")
    check("有「撤销」按钮", undo is not None)
    undo.invoke()
    app.update()
    n2 = len(st["model"]["atoms"])
    check("撤销后回到加之前", n2 == n0, (n0, n2))

    redo = find_button(win, "重做")
    check("有「重做」按钮", redo is not None)
    redo.invoke()
    app.update()
    n3 = len(st["model"]["atoms"])
    check("重做后又是加之后", n3 == n0 + 1, (n0, n3))

    # ---- 删除也能撤销 ----
    st["sel"] = None
    delbtn = find_button(win, "删除选中原子")
    st["sel"] = 0
    before = len(st["model"]["atoms"])
    delbtn.invoke()
    app.update()
    check("删除生效", len(st["model"]["atoms"]) == before - 1)
    find_button(win, "撤销").invoke()
    app.update()
    check("删除也能撤销", len(st["model"]["atoms"]) == before, len(st["model"]["atoms"]))

    win.destroy()
    app.destroy()


tk.Tk.mainloop = fake_mainloop
J._run_gui()
print(chr(10) + "量距离/撤销：%d 项通过，%d 项失败" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)
