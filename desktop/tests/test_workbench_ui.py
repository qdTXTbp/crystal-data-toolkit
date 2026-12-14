# -*- coding: utf-8 -*-
"""M10 绘图工作台 / M12 主题 / M13 命令面板：界面冒烟。"""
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
    win = app.open_workbench()
    app.update()
    if win is not None and hasattr(win, "_redraw"):
        win._redraw()
        app.update()
    check("工作台能打开", win is not None)
    if win is None:
        app.destroy(); return
    ws = walk(win, [])
    texts = []
    for w in ws:
        try:
            texts.append(str(w.cget("text")))
        except Exception:
            pass
    lists = [w for w in ws if w.winfo_class() == "Listbox"]
    canvases = [w for w in ws if w.winfo_class() == "Canvas"]
    entries = [w for w in ws if w.winfo_class() == "TEntry"]
    combos = [w for w in ws if w.winfo_class() == "TCombobox"]
    check("左栏对象列表存在", len(lists) >= 1, len(lists))
    check("中栏画布存在", len(canvases) >= 1, len(canvases))
    check("右栏有属性输入（标题）", len(entries) >= 1)
    check("右栏有尺寸/样式下拉", len(combos) >= 2, len(combos))
    check("有加结构/加分子按钮",
          any("结构" in t for t in texts) and any("分子" in t for t in texts))
    check("有导出按钮", any("SVG" in t or "PNG" in t for t in texts))
    check("有主题按钮", any("主题" in t for t in texts))

    # 空工作台时画布应显示提示文字（不是一片空白）
    cv = canvases[0] if canvases else None
    if cv is not None:
        check("空画布上有提示", len(cv.find_all()) >= 1, len(cv.find_all()))

    pal = app.open_command_palette()
    app.update()
    check("命令面板能打开", pal is not None)
    if pal is not None:
        pws = walk(pal, [])
        bounds = [w for w in pws if w.winfo_class() == "Listbox"]
        check("命令面板有命令列表", len(bounds) >= 1)
        n_cmd = bounds[0].size() if bounds else 0
        check("命令数 >= 6", n_cmd >= 6, n_cmd)
        pal.destroy()

    before = getattr(app, "_theme_dark", None)
    app._apply_theme(not before if before is not None else True)
    app.update()
    check("主题切换不报错", True)
    win.destroy()
    app.destroy()


tk.Tk.mainloop = fake_mainloop
J._run_gui()
print("工作台界面：%d 项通过，%d 失败" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)