# -*- coding: utf-8 -*-
"""编辑器必须能自己选 CIF：没文件时弹框，框里选谁就开谁，窗口内还能换。

用户反馈原话："编辑晶体结构的功能无法选择CIF文件"。
之前的行为是去数据目录偷偷拿第一个，用户既不知道开了哪个也换不了。
"""

import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tkinter as tk
from tkinter import filedialog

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


def fake_mainloop(self):
    app = self
    app.update()

    if not CIFS:
        check("有可测的 CIF 文件", False, "工具数据/晶体结构 为空")
        app.destroy()
        return

    # 情形一：没有上次文件 → 必须弹选择框
    if hasattr(app, "_last_cif"):
        delattr(app, "_last_cif")
    calls = {"n": 0}

    def fake_ask(**kwargs):
        calls["n"] += 1
        check("弹的是 CIF 选择框", True, kwargs.get("title", ""))
        return CIFS[0]

    orig = filedialog.askopenfilename
    filedialog.askopenfilename = fake_ask
    try:
        win = app.open_structure_editor()
        app.update()
    finally:
        filedialog.askopenfilename = orig

    check("没文件时会弹框（不是静默退出）", calls["n"] == 1, calls["n"])
    check("选了文件就能打开编辑器", win is not None)
    if win is None:
        app.destroy()
        return

    # 情形二：窗口里有「打开 CIF…」按钮，能换文件
    texts = []
    for w in walk(win):
        try:
            texts.append(str(w.cget("text")))
        except Exception:
            pass
    check("窗口内有「打开 CIF…」", any("打开 CIF" in t for t in texts), texts[:6])

    if len(CIFS) >= 2:
        def fake_ask2(**kwargs):
            return CIFS[1]

        orig2 = filedialog.askopenfilename
        filedialog.askopenfilename = fake_ask2
        try:
            # 点按钮：找那个按钮直接 invoke
            for w in walk(win):
                try:
                    if "打开 CIF" in str(w.cget("text")):
                        w.invoke()
                        break
                except Exception:
                    continue
            app.update()
        finally:
            filedialog.askopenfilename = orig2
        check("换文件后标题跟着变",
              os.path.basename(CIFS[1]) in win.title(), win.title()[:60])

    win.destroy()
    app.destroy()


tk.Tk.mainloop = fake_mainloop
J._run_gui()
print(chr(10) + "编辑器选文件：%d 项通过，%d 项失败" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)
