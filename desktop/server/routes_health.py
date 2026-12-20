# -*- coding: utf-8 -*-
"""/api/health —— 环境自检：数据目录、库、可写性、版本。

用户遇到"用不了"时先看这里，比猜快。
"""
import os
import sys

import jws2csv as J
from core import settings

from .core import STATE


def _count_dir(path, ext=None):
    if not path or not os.path.isdir(path):
        return 0
    n = 0
    try:
        for name in os.listdir(path):
            if ext is None or name.lower().endswith(ext):
                n += 1
    except OSError:
        return 0
    return n


def health(_q):
    status = settings.data_status()
    root, writable = status["path"], status["available"]
    if not writable:
        return dict(version=J._MANUAL_VERSION, frozen=bool(getattr(sys, "frozen", False)),
                    data_root=root, writable=False, data_issue=status, files=0, active=None,
                    refs=0, rruff=0, cif=0, export_dir="", report_dir="", theme=STATE["theme"])

    try:
        rruff = len(J.rruff_available_keys())
    except Exception:      # noqa: BLE001
        rruff = 0

    return {
        "version": J._MANUAL_VERSION,
        "frozen": bool(getattr(sys, "frozen", False)),
        "data_root": root,
        "writable": writable,
        "files": len(STATE["files"]),
        "active": STATE["active"],
        "refs": _count_dir(J.ref_dir()),
        "rruff": rruff,
        "cif": _count_dir(os.path.join(root, "晶体结构"), ".cif"),
        "export_dir": os.path.join(root, "导出"),
        "report_dir": os.path.join(root, "分析结果"),
        "theme": STATE["theme"],
    }


ROUTES = {
    ("GET", "/api/health"): health,
}
