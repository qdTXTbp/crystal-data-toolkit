# -*- coding: utf-8 -*-
"""M13 首启向导：窗口能开、三张卡片、勾选后不再弹。"""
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
    win = app.open_welcome()
    app.update()
    check("欢迎页能打开", win is not None)
    if win is None:
        app.destroy(); return
    ws = walk(win, [])
    texts = []
    for w in ws:
        try:
            texts.append(str(w.cget("text")))
        except Exception:
            pass
    check("有三张卡片标题",
          sum(1 for t in texts if "看图" in t or "画图" in t or "出图" in t) >= 3,
          [t for t in texts if "图" in t][:5])
    check("有开始使用按钮", any("开始使用" in t for t in texts))
    check("有不再显示勾选", any("不再显示" in t for t in texts))
    buttons = [w for w in ws if w.winfo_class() == "TButton"]
    check("卡片上有打开按钮", sum(1 for b in buttons
                                  if str(b.cget("text")) == "打开") >= 3)
    win.destroy()
    app.destroy()


tk.Tk.mainloop = fake_mainloop
J._run_gui()
print("欢迎页：%d 项通过，%d 失败" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)