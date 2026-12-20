# -*- coding: utf-8 -*-
"""/api/batch/start | /api/batch/status | /api/batch/cancel —— 批处理（线程 + 轮询）。

一次只跑一个批次：状态放在进程内，前端每 0.8 s 轮询一次。
"""
import csv as _csv
import io
import os
import threading
import time

import jws2csv as J

from .core import STATE, series


def _export_any(path, out, formats, skip_existing=False):
    """JWS 走工具自带的转换器；CSV/TXT 这类已经是数值表的，走通用导出。

    返回 (目标路径, 是否跳过)。
    """
    base = os.path.splitext(os.path.basename(path))[0]
    dest = os.path.join(out, base + ".png" if "png" in formats else base + ".csv")
    if path.lower().endswith((".jws", ".jrs")):
        d, _spec, skipped = J.convert_file(path, out_dir=out, formats=formats,
                                           skip_existing=skip_existing)
        return d, bool(skipped)

    xlabel, ser = series(path)
    if not ser:
        raise ValueError("读不出数据")
    wrote = []
    if "png" in formats:
        p = os.path.join(out, base + ".png")
        J.render_png(p, ser, base, xlabel or "x", "Intensity",
                     plot=dict(J._plot_opts(None)), width=1600, height=1000)
        wrote.append(p)
    if "csv" in formats:
        p = os.path.join(out, base + ".csv")
        with io.open(p, "w", encoding="utf-8-sig", newline="") as fh:
            w = _csv.writer(fh)
            w.writerow([xlabel or "x"] + [lab for lab, _x, _y, _c in ser])
            n = max(len(s[1]) for s in ser)
            for i in range(n):
                row = [ser[0][1][i] if i < len(ser[0][1]) else ""]
                for _lab, xs, ys, _c in ser:
                    row.append(ys[i] if i < len(ys) else "")
                w.writerow(row)
        wrote.append(p)
    return (wrote[0] if wrote else dest), False

LOCK = threading.Lock()
BATCH = {"skip": False, "running": False, "cancel": False, "total": 0, "done": 0, "failed": 0,
         "current": "", "started": 0.0, "finished": 0.0,
         "log": [], "results": [], "out": ""}


def _snapshot():
    with LOCK:
        snap = {"running": BATCH["running"], "total": BATCH["total"],
                "done": BATCH["done"], "failed": BATCH["failed"],
                "current": BATCH["current"], "out": BATCH["out"],
                "elapsed": round((BATCH["finished"] or time.time()) - BATCH["started"], 2)
                if BATCH["started"] else 0.0,
                "log": list(BATCH["log"][-80:]),
                "results": list(BATCH["results"][-200:])}
    return snap


def _worker(paths, formats, out):
    for p in paths:
        with LOCK:
            if BATCH["cancel"]:
                BATCH["log"].append("已取消，剩余 %d 个未处理" %
                                    (len(paths) - BATCH["done"] - BATCH["failed"]))
                break
            BATCH["current"] = os.path.basename(p)
        try:
            dest, skipped = _export_any(p, out, formats, skip_existing=BATCH["skip"])
            with LOCK:
                BATCH["done"] += 1
                BATCH["results"].append({"path": p, "out": dest, "ok": True,
                                         "skipped": bool(skipped)})
                BATCH["log"].append(("跳过（已存在）%s" if skipped else "完成 %s") %
                                    os.path.basename(p))
        except Exception as exc:      # noqa: BLE001
            with LOCK:
                BATCH["failed"] += 1
                BATCH["results"].append({"path": p, "ok": False,
                                         "error": "%s: %s" % (type(exc).__name__, exc)})
                BATCH["log"].append("失败 %s：%s" % (os.path.basename(p), exc))
    with LOCK:
        BATCH["running"] = False
        BATCH["current"] = ""
        BATCH["finished"] = time.time()
        BATCH["log"].append("批次结束：成功 %d，失败 %d" % (BATCH["done"], BATCH["failed"]))


def batch_start(body):
    with LOCK:
        if BATCH["running"]:
            raise ValueError("已有批次在跑")
        paths = list(body.get("paths") or STATE["files"])
        if not paths:
            raise ValueError("没有要处理的文件")
        formats = list(body.get("formats") or ["csv"])
        BATCH["skip"] = bool(body.get("skip_existing"))
        out = str(body.get("out") or os.path.join(J.data_root(), "批量输出"))
        os.makedirs(out, exist_ok=True)
        BATCH.update({"running": True, "cancel": False, "total": len(paths),
                      "done": 0, "failed": 0, "current": "", "started": time.time(),
                      "finished": 0.0, "log": ["开始：%d 个文件 → %s" % (len(paths), out)],
                      "results": [], "out": out})
    threading.Thread(target=_worker, args=(paths, formats, out), daemon=True).start()
    return _snapshot()


def batch_status(_q):
    return _snapshot()


def batch_cancel(_body):
    with LOCK:
        if BATCH["running"]:
            BATCH["cancel"] = True
            BATCH["log"].append("收到取消请求，正在收尾…")
    return _snapshot()


ROUTES = {
    ("POST", "/api/batch/start"): batch_start,
    ("GET", "/api/batch/status"): batch_status,
    ("POST", "/api/batch/cancel"): batch_cancel,
}
