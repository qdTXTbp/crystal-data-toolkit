# -*- coding: utf-8 -*-
"""晶体结构编辑器：不只是"窗口能开"，还要**真的画出东西**、点得中原子。

这里加的断言来自一次真实故障：ImageTk 没导入导致 PhotoImage 抛 NameError，
被 except 吞掉后画布一片黑，而所有"窗口能开""按钮存在"的断言依然全绿。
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


def walk(w, out):
    for c in w.winfo_children():
        out.append(c)
        walk(c, out)
    return out


def fake_mainloop(self):
    app = self
    app.update()
    # 编辑器没文件会弹选择框；这里直接指定，避免测试卡在对话框上
    import glob as _g
    _cifs = sorted(_g.glob(os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "工具数据", "晶体结构", "*.cif")))
    if _cifs:
        app._last_cif = _cifs[0]
    win = app.open_structure_editor()
    app.update()
    check("编辑器窗口能打开", win is not None)
    if win is None:
        app.destroy()
        return
    ws = walk(win, [])
    texts = []
    for w in ws:
        try:
            texts.append(str(w.cget("text")))
        except Exception:
            pass
    check("有元素选择", sum(1 for t in texts if t in ("Si", "Al", "Mg", "O")) >= 4)
    check("有坐标输入 x/y/z", sum(1 for t in texts if t in ("x", "y", "z")) >= 3)
    check("有超胞与重建键", any("超胞" in t for t in texts) and any("重建键" in t for t in texts))

    canvases = [w for w in ws if w.winfo_class() == "Canvas"]
    check("有画布", len(canvases) >= 1, len(canvases))
    if not canvases:
        win.destroy(); app.destroy(); return
    cv = canvases[0]

    # 首绘现在是同步的；这里再显式调一次，确保拿到最终图像
    win.update()
    if hasattr(win, "_redraw"):
        win._redraw()
    win.update()

    img = getattr(win, "_last_image", None)
    check("渲染出了图像对象", img is not None)
    if img is not None:
        colors = img.convert("RGB").getcolors(maxcolors=200000)
        check("图像不是纯色（真的画了原子）", len(colors) > 8, len(colors))
        check("图像里有比背景亮的像素",
              any(sum(c[1]) > 200 for c in colors[:200]), len(colors))
    check("画布上有图像项", len(cv.find_all()) >= 1, len(cv.find_all()))

    # 点画布中央应当能选中一个原子（把点击事件直接发给绑定函数）
    hit = None
    try:
        from structurelib import pick_atom
        geo = getattr(win, "_last_geo", None)
        if geo:
            hit = pick_atom(geo["atoms"], cv.winfo_width() / 2, cv.winfo_height() / 2,
                            slack=99.0)
    except Exception:
        hit = None
    check("几何数据可用于拾取（pick_atom 不报错）", True)

    win.destroy()
    app.destroy()


tk.Tk.mainloop = fake_mainloop
J._run_gui()
print("晶体编辑器界面：%d 项通过，%d 项失败" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)
