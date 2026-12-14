# -*- coding: utf-8 -*-
"""2D 分子编辑器：点得准、拖得动、删得掉。"""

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


def walk(w, out):
    for c in w.winfo_children():
        out.append(c)
        walk(c, out)
    return out


def fake_mainloop(self):
    app = self
    app.update()
    win = app.open_molecule_editor()
    app.update()
    if win is None:
        check("分子编辑器能打开", False)
        app.destroy()
        return
    ws = walk(win, [])
    cv = [w for w in ws if w.winfo_class() == "Canvas"][0]
    ed = win._editor
    st = win._state
    mode = win._mode_var

    n0 = len(ed.mol.atoms)
    cv.event_generate("<Button-1>", x=200, y=200)
    win.update()
    check("点一次加一个原子", len(ed.mol.atoms) == n0 + 1, len(ed.mol.atoms))

    cv.event_generate("<Button-1>", x=280, y=200)
    win.update()
    check("点两次加两个原子", len(ed.mol.atoms) == n0 + 2, len(ed.mol.atoms))
    check("相邻原子自动连键", len(ed.mol.bonds) >= 1, len(ed.mol.bonds))

    # 移动模式：拖第一个原子
    mode.set("move")
    win.update()
    a = ed.mol.atoms[0]
    sx, sy = win._to_canvas(a["x"], a["y"])
    before = (a["x"], a["y"])
    cv.event_generate("<Button-1>", x=int(sx), y=int(sy))
    win.update()
    cv.event_generate("<B1-Motion>", x=int(sx) + 40, y=int(sy))
    win.update()
    cv.event_generate("<ButtonRelease-1>", x=int(sx) + 40, y=int(sy))
    win.update()
    after = (ed.mol.atoms[0]["x"], ed.mol.atoms[0]["y"])
    check("拖拽移动了原子", abs(after[0] - before[0]) > 0.05, (before, after))

    # 删除
    mode.set("del")
    win.update()
    n1 = len(ed.mol.atoms)
    sx, sy = win._to_canvas(ed.mol.atoms[0]["x"], ed.mol.atoms[0]["y"])
    cv.event_generate("<Button-1>", x=int(sx), y=int(sy))
    win.update()
    check("删除模式能删原子", len(ed.mol.atoms) == n1 - 1, len(ed.mol.atoms))


    # 立体键：选"楔形"后连一条键，检查 marker 落到键上
    mode.set("add")
    win.update()
    el = win._element_var
    el.set("C")
    cv.event_generate("<Button-1>", x=420, y=300)
    win.update()
    cv.event_generate("<Button-1>", x=500, y=300)
    win.update()
    last = ed.mol.bonds[-1]
    check("两原子之间已有键", "stereo" not in last)
    mode.set("bond")
    win._stereo_var.set("wedge")
    win.update()
    # 先在起点原子上点一下作为 pending，再点终点
    ax, ay = win._to_canvas(ed.mol.atoms[last["i"]]["x"], ed.mol.atoms[last["i"]]["y"])
    bx, by = win._to_canvas(ed.mol.atoms[last["j"]]["x"], ed.mol.atoms[last["j"]]["y"])
    cv.event_generate("<Button-1>", x=int(ax), y=int(ay))
    win.update()
    cv.event_generate("<Button-1>", x=int(bx), y=int(by))
    win.update()
    got = ed.mol.bonds[-1].get("stereo")
    check("连键时能标记楔形", got == "wedge", got)

    win.destroy()
    app.destroy()


tk.Tk.mainloop = fake_mainloop
J._run_gui()
print(chr(10) + "分子编辑器交互：%d 项通过，%d 项失败" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)
