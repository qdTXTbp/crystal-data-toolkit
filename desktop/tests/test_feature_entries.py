# -*- coding: utf-8 -*-
"""功能入口盘点：每个功能在界面上都要能找到。

用户原话："所有功能都要有入口和UI"。
所以这里不测算法，只测"点得到"——找不到入口的功能等于不存在。
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tkinter as tk
import jws2csv as J   # noqa: E402

ok = [0, 0]
MISSING = []


def check(label, cond, extra=""):
    if cond:
        ok[0] += 1
        print("  [OK] %s %s" % (label, extra))
    else:
        ok[1] += 1
        MISSING.append(label)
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
    ws = walk(app)
    texts = []
    for w in ws:
        try:
            texts.append(str(w.cget("text")))
        except Exception:
            pass
    joined = " | ".join(texts)

    # 结构类
    for key in ("编辑晶体结构", "画分子", "CrystalWalk 三维", "导出交互式 3D", "衍射模拟"):
        check("结构页有「%s」" % key, key in joined)
    # 图表与表格（本次新增）
    for key in ("科学图表", "分子结构图", "表格工坊", "列表与文献工坊"):
        check("分析页有「%s」" % key, key in joined)
    # 谱学分析：P1 之后不再占页签，入口在命令面板与分析工具菜单里
    palette = " ".join(label for _cat, label, _d, _c in app._palette_items())
    for key in ("分峰", "定量", "批处理", "导出分析报告"):
        check("命令面板有「%s」" % key, key in palette)

    # 打开两个工坊，确认真有界面
    for name, opener in (("科学图表", app.open_chart_studio),
                         ("分子结构图", app.open_molecule_figure),
                         ("表格工坊", app.open_table_studio),
                         ("列表与文献工坊", app.open_list_studio)):
        try:
            win = opener()
            app.update()
            ok_open = win is not None and len(walk(win)) > 3
            check("%s 能打开且有控件" % name, ok_open)
            if win is not None:
                win.destroy()
        except Exception as exc:      # noqa: BLE001
            check("%s 能打开且有控件" % name, False, str(exc)[:60])

    app.destroy()


tk.Tk.mainloop = fake_mainloop
J._run_gui()
print(chr(10) + "功能入口盘点：%d 项通过，%d 项缺失" % (ok[0], ok[1]))
if MISSING:
    print("缺失：", "、".join(MISSING))
sys.exit(1 if ok[1] else 0)
