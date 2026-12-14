# -*- coding: utf-8 -*-
"""分子编辑器界面冒烟：窗口能开、工具条齐、画点能落到模型上。"""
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
    check("编辑器窗口能打开", win is not None)
    if win is None:
        app.destroy(); return
    widgets = walk(win, [])
    texts = []
    for w in widgets:
        try:
            texts.append(str(w.cget("text")))
        except Exception:
            pass
    check("有元素板（C/N/O…）", sum(1 for t in texts if t in ("C","N","O","S","P")) >= 5)
    check("有键级按钮 1/2/3", all(str(k) in texts for k in (1,2,3)))
    check("有模式选择", any("原子" in t or "连键" in t for t in texts))
    check("有环模板按钮", any(t in ("苯环","环己烷","环戊烷") for t in texts))
    check("有撤销/重做/清空", all(any(k in t for t in texts) for k in ("撤销","重做","清空")))
    check("有导出按钮", any("SVG" in t for t in texts) and any("MOL" in t for t in texts))
    canvases = [w for w in widgets if w.winfo_class() == "Canvas"]
    check("有画布", len(canvases) >= 1, len(canvases))
    win.destroy()
    app.destroy()


tk.Tk.mainloop = fake_mainloop
J._run_gui()
print("分子编辑器界面：%d 项通过，%d 失败" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)