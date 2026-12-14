# -*- coding: utf-8 -*-
"""中文本地化：所有新窗口里不许留英文标签。

判据是"可见文本里有没有拉丁字母为主的片段"——
booktabs / siunitx / key 这类技术词曾直接摆在界面上。
"""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tkinter as tk
import jws2csv as J   # noqa: E402

ok = [0, 0]
LEAKS = []
# 允许保留的专有名词：文献格式名、软件名
ALLOW = {"BibTeX", "LaTeX", "Markdown", "HTML", "CSV", "SVG", "PNG", "MOL",
         "Ketcher", "Kekule", "CrystalWalk", "PDF", "FIG", "ID", "3D", "2D"}
# Tk 内部变量名（PY_VAR1 之类）不是界面文字，滤掉
INTERNAL = re.compile(r"^PY_VAR\d+$")


def check(label, cond, extra=""):
    if cond:
        ok[0] += 1
        print("  [OK] %s %s" % (label, extra))
    else:
        ok[1] += 1
        LEAKS.append(label)
        print("  [FAIL] %s %s" % (label, extra))


def walk(w, out=None):
    out = [] if out is None else out
    for c in w.winfo_children():
        out.append(c)
        walk(c, out)
    return out


def visible_texts(win):
    out = []
    for w in walk(win):
        try:
            t = str(w.cget("text")).strip()
        except Exception:
            continue
        if t:
            out.append(t)
    return out


def latin_only(label):
    """整条标签里没有汉字、且不是白名单里的专有名词。"""
    if INTERNAL.match(label.strip()):
        return False
    if re.search(r"[一-鿿]", label):
        return False
    token = label.strip(" :：*·")
    if token in ALLOW:
        return False
    if token.lower() in {a.lower() for a in ALLOW}:
        return False
    # 纯数字、纯符号、路径不算
    if re.fullmatch(r"[dW_]+", token):
        return False
    # 单个技术缩写（如 Si、Al 元素符号）允许
    if re.fullmatch(r"[A-Z][a-z]?", token):
        return False
    return bool(re.search(r"[A-Za-z]", token))


def fake_mainloop(self):
    app = self
    app.update()

    # 主窗口
    main_leaks = [t for t in visible_texts(app) if latin_only(t)]
    check("主窗口没有英文残留", not main_leaks, main_leaks[:5])

    # 三个工坊
    for name, opener in (("图表工坊", app.open_chart_studio),
                         ("表格工坊", app.open_table_studio),
                         ("列表与文献工坊", app.open_list_studio)):
        try:
            win = opener()
            app.update()
            if win is None:
                check("%s 能打开" % name, False)
                continue
            leaks = [t for t in visible_texts(win) if latin_only(t)]
            check("%s 已汉化" % name, not leaks, leaks[:6])
            win.destroy()
        except Exception as exc:      # noqa: BLE001
            check("%s 能打开" % name, False, str(exc)[:60])

    app.destroy()


tk.Tk.mainloop = fake_mainloop
J._run_gui()
print(chr(10) + "本地化自测：%d 项通过，%d 处英文残留" % (ok[0], ok[1]))
if LEAKS:
    print("残留：", "、".join(LEAKS))
sys.exit(1 if ok[1] else 0)
