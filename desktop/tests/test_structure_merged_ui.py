# -*- coding: utf-8 -*-
"""合并后的晶体窗口：原来结构视图里的东西，一样都不能少。

用户要求："这两个功能合并到编辑晶体结构里，而且保留图 3/4/5 里的功能"。
所以这里逐条点验那些控件的存在，并确认老的独立入口已经撤掉。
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


def texts_of(win):
    out = []
    for w in walk(win):
        try:
            t = str(w.cget("text"))
        except Exception:
            continue
        if t:
            out.append(t)
    return out


def fake_mainloop(self):
    app = self
    app.update()

    # 1) 老入口应该已经合并掉
    main_texts = texts_of(app)
    check("结构页不再有独立的「打开 CIF 文件…」",
          not any(t.startswith("打开 CIF 文件") for t in main_texts))
    check("结构页不再有独立的「晶体结构视图（CIF）」",
          not any("晶体结构视图" in t for t in main_texts))
    check("保留「编辑晶体结构…」", any("编辑晶体结构" in t for t in main_texts))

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

    t = " | ".join(texts_of(win))
    # 图 3 的控件
    for key in ("显示元素", "沿 a 轴", "沿 b 轴", "沿 c 轴", "复位视角",
                "打开 CIF", "导出当前视角", "导出三视图", "在线检索",
                "晶胞", "多面体", "测量距离"):
        check("有「%s」" % key, key in t)
    check("有选择计数", "已选" in t)
    # 图 3 的周期排列（超胞）
    for key in ("超胞", "应用超胞", "重建键"):
        check("有「%s」" % key, key in t)
    # 图 2 的编辑能力
    for key in ("加原子", "删除选中原子", "移动选中原子", "应用到选中原子"):
        check("有「%s」" % key, key in t)

    # 图 5 的图例：渲染结果里应该出现元素与计数的文字（画在图上）
    img = getattr(win, "_last_image", None)
    check("渲染出了图像", img is not None)
    if img is not None:
        colors = img.convert("RGB").getcolors(maxcolors=300000)
        check("图像不是纯色", len(colors) > 20, len(colors))

    win.destroy()
    app.destroy()


tk.Tk.mainloop = fake_mainloop
J._run_gui()
print(chr(10) + "合并窗口自测：%d 项通过，%d 项失败" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)
