# -*- coding: utf-8 -*-
"""晶体编辑器：转得动、缩得放、点得中。

这三条来自用户实测反馈："不能转动视窗也不能缩放，也不能正常编辑"。
之前的测试只查"图像非纯色"，所以视口没接上旋钮它也全绿。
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
    # 编辑器现在没文件会弹选择框；交互测试只管交互，直接指定上次文件
    import glob as _g
    _cifs = sorted(_g.glob(os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "工具数据", "晶体结构", "*.cif")))
    if _cifs:
        app._last_cif = _cifs[0]
    win = app.open_structure_editor()
    app.update()
    if win is None:
        check("编辑器能打开", False)
        app.destroy()
        return
    ws = walk(win, [])
    cv = [w for w in ws if w.winfo_class() == "Canvas"][0]
    st = win._state

    cam = st["camera"]
    yaw0 = cam.yaw
    # 模拟一次拖拽（按下 → 移动 60px → 松开）
    cv.event_generate("<ButtonPress-1>", x=200, y=200)
    win.update()
    cv.event_generate("<B1-Motion>", x=260, y=230)
    win.update()
    cv.event_generate("<ButtonRelease-1>", x=260, y=230)
    win.update()
    check("拖拽改变了偏航角", abs(cam.yaw - yaw0) > 0.1,
          "%.3f → %.3f" % (yaw0, cam.yaw))
    check("拖拽同时改变了俯仰角", abs(cam.pitch - 0.35) > 0.01, round(cam.pitch, 3))

    zoom0 = cam.zoom
    cv.event_generate("<Button-4>", x=200, y=200)      # X11 滚轮上
    win.update()
    if abs(cam.zoom - zoom0) < 1e-6:
        # 有些平台只发 MouseWheel
        try:
            cv.event_generate("<MouseWheel>", delta=120, x=200, y=200)
            win.update()
        except Exception:
            pass
    check("滚轮能放大", cam.zoom > zoom0, "%.2f → %.2f" % (zoom0, cam.zoom))

    # 复位后点中一个原子：在几何里挑一个屏幕内的原子，按它的坐标点
    cam.yaw, cam.pitch, cam.zoom = 0.436, 0.314, 1.0
    cam.pan_x = cam.pan_y = 0.0
    win._redraw()
    win.update()
    geo = st.get("geo") or {}
    atoms = geo.get("atoms") or []
    check("有可点的原子几何", len(atoms) > 0, len(atoms))
    if atoms:
        target = min(atoms, key=lambda a: abs(a["x"] - cv.winfo_width() / 2)
                     + abs(a["y"] - cv.winfo_height() / 2))
        cv.event_generate("<ButtonPress-1>", x=int(target["x"]), y=int(target["y"]))
        win.update()
        cv.event_generate("<ButtonRelease-1>", x=int(target["x"]), y=int(target["y"]))
        win.update()
        check("单击能选中原子", st["sel"] is not None, st["sel"])
        sel = st["sel"]
        if sel is not None:
            check("选中的就是点到的那个原子", sel == target.get("index"),
                  (sel, target.get("index")))

    # 平移（右键拖；Shift+左键在部分平台合成事件里拿不到 state 位）
    px0 = cam.pan_x
    cv.event_generate("<ButtonPress-3>", x=300, y=300)
    win.update()
    cv.event_generate("<B3-Motion>", x=340, y=310)
    win.update()
    cv.event_generate("<ButtonRelease-3>", x=340, y=310)
    win.update()
    check("右键拖 能平移", abs(cam.pan_x - px0) > 5, round(cam.pan_x, 1))

    win.destroy()
    app.destroy()


tk.Tk.mainloop = fake_mainloop
J._run_gui()
print(chr(10) + "编辑器交互：%d 项通过，%d 项失败" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)
