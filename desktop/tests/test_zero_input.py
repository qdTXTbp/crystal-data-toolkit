# -*- coding: utf-8 -*-
"""从零制表 / 从零画图：不打开任何文件也要能用。

用户原话："大多数功能都要先选择文件才能打开，我要求能够让用户从零制表"。
表格走文本框；图表走 parse_xy_text（纯函数，不开模态框，避免测试挂死）。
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

    # ---- 表格：不碰文件，用文本框里的数据 ----
    win = app.open_table_studio()
    app.update()
    check("表格工坊能打开", win is not None)
    if win is not None:
        texts = [w for w in walk(win) if w.winfo_class() == "Text"]
        check("有输入框与输出框", len(texts) >= 2, len(texts))
        if texts:
            raw = texts[0]
            content = raw.get("1.0", "end").strip()
            check("预置示例数据（打开就能用）",
                  len(content.splitlines()) >= 3, len(content.splitlines()))
            clicked = False
            for w in walk(win):
                try:
                    if "用文本框数据" in str(w.cget("text")):
                        w.invoke()
                        clicked = True
                        break
                except Exception:
                    continue
            app.update()
            check("有「用文本框数据」按钮", clicked)
            if len(texts) >= 2:
                out_text = texts[1].get("1.0", "end").strip()
                check("不打开文件也能生成表格", len(out_text) > 20, out_text[:30])
                check("生成的是 LaTeX", "tabular" in out_text or "begin{table}" in out_text)
        win.destroy()

    # ---- 图表：手动输入解析（纯函数）----
    xs, ys = J.parse_xy_text("1, 2" + chr(10) + "2 4" + chr(10) + "3, 6")
    check("手动数据能解析成两列", xs == [1.0, 2.0, 3.0] and ys == [2.0, 4.0, 6.0], (xs, ys))
    bad_xs, bad_ys = J.parse_xy_text("坏行" + chr(10) + "1,2")
    check("坏行被跳过", bad_xs == [1.0] and bad_ys == [2.0], (bad_xs, bad_ys))

    win2 = app.open_chart_studio()
    app.update()
    check("科学图表能打开", win2 is not None)
    if win2 is not None:
        combo = None
        for w in walk(win2):
            if w.winfo_class() == "TCombobox":
                try:
                    if any("手动输入" in str(v) for v in w.cget("values")):
                        combo = w
                        break
                except Exception:
                    continue
        check("数据源里有「手动输入」", combo is not None)
        win2.destroy()

    app.destroy()


tk.Tk.mainloop = fake_mainloop
J._run_gui()
print(chr(10) + "从零制表/画图：%d 项通过，%d 项失败" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)
