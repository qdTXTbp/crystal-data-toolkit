# -*- coding: utf-8 -*-
"""/api/recent | /api/openfolder —— 最近打开与"打开数据文件夹"（原版设置/数据库菜单）。"""
import os
import subprocess
import sys

import jws2csv as J

from .core import STATE


def recent(_q):
    try:
        items = J._load_settings().get("recent_files") or []
    except Exception:      # noqa: BLE001
        items = []
    if isinstance(items, str):
        try:
            import json
            items = json.loads(items)
        except Exception:      # noqa: BLE001
            items = []
    items = [p for p in items if isinstance(p, str)]
    return {"items": items[:20]}


def openfolder(q):
    which = str(q.get("which", ["data"])[0])
    if which == "active":
        p = STATE["active"]
        if not p:
            raise ValueError("还没有打开的文件")
        target = os.path.dirname(p)
    elif which == "ref":
        target = J.ref_dir()
    elif which == "export":
        target = os.path.join(J.data_root(), "导出")
    elif which == "report":
        target = J.results_dir()      # 分析结果/：报告、拟合、聚类都写这里
    else:
        target = J.data_root()
    if not os.path.isdir(target):
        os.makedirs(target, exist_ok=True)
    # dry=1 只回路径、不真的弹资源管理器——自动化测试用，否则每跑一次跳一个窗口
    if str(q.get("dry", ["0"])[0]) in ("1", "true", "yes"):
        return {"opened": target, "path": target, "dry": True}
    try:
        if sys.platform.startswith("win"):
            os.startfile(target)      # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", target])
        else:
            subprocess.Popen(["xdg-open", target])
    except Exception as exc:      # noqa: BLE001
        raise RuntimeError("打不开文件夹：%s" % exc)
    return {"opened": target, "path": target}


ROUTES = {
    ("GET", "/api/recent"): recent,
    ("GET", "/api/openfolder"): openfolder,
}
