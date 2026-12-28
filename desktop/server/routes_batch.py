# -*- coding: utf-8 -*-
"""/api/batch/start | /api/batch/status | /api/batch/cancel —— 批处理（线程 + 轮询）。

一次只跑一个批次：状态放在进程内，前端每 0.8 s 轮询一次。
"""
import csv as _csv
import io
import os
import tempfile
import threading
import time

import jws2csv as J

from .core import STATE, series
from .export_destination import selected_folder


def _export_any(path, out, formats, skip_existing=False):
    """JWS 走工具自带的转换器；CSV/TXT 这类已经是数值表的，走通用导出。

    返回 (目标路径, 是否跳过)。
    """
    base = os.path.splitext(os.path.basename(path))[0]
    if path.lower().endswith((".jws", ".jrs")):
        d, _spec, skipped = J.convert_file(path, out_dir=out, formats=formats,
                                           skip_existing=skip_existing)
        return d, bool(skipped)

    if not ("csv" in formats or "png" in formats):
        raise ValueError("此类光谱批处理支持 CSV 或 PNG，请选择至少一种可用格式。")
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
    return wrote[0], False

LOCK = threading.Lock()
BATCH = {"skip": False, "running": False, "cancel": False, "total": 0, "done": 0, "failed": 0,
         "current": "", "started": 0.0, "finished": 0.0,
         "log": [], "results": [], "out": ""}


def _snapshot_locked():
    """While running, cancel means stop requested. At rest it means work was left."""
    return {"running": BATCH["running"], "cancel": BATCH["cancel"], "total": BATCH["total"],
            "done": BATCH["done"], "failed": BATCH["failed"],
            "current": BATCH["current"], "out": BATCH["out"],
            "elapsed": round((BATCH["finished"] or time.time()) - BATCH["started"], 2)
            if BATCH["started"] else 0.0,
            "log": list(BATCH["log"][-80:]),
            "results": list(BATCH["results"][-200:])}


def _worker(paths, formats, out, fresh=False):
    # A legacy client can explicitly choose an input directory. Protect its
    # source files too; a new private batch folder needs no pre-scan.
    reserved = set()
    if not fresh:
        folder = os.path.normcase(os.path.realpath(out))
        reserved = {os.path.splitext(os.path.basename(p))[0].casefold() for p in paths
                    if p.lower().endswith((".csv", ".png", ".xlsx"))
                    and os.path.normcase(os.path.realpath(os.path.dirname(os.path.abspath(p)))) == folder}
    for index, p in enumerate(paths, 1):
        with LOCK:
            if BATCH["cancel"]:
                break
            BATCH["current"] = os.path.basename(p)
        try:
            stem = os.path.splitext(os.path.basename(p))[0].casefold()
            names = {stem}
            instrument = p.lower().endswith((".jws", ".jrs"))
            if instrument:
                names.update(stem + "_" + fmt for fmt in ("peaks", "fit") if fmt in formats)
            # Reserve the whole output set, including JWS peak and fit tables.
            # A previous input must never satisfy another input's skip check.
            if reserved.intersection(names):
                target = tempfile.mkdtemp(prefix=f"第{index:04d}份_", dir=out)
            else:
                reserved.update(names)
                target = out
            dest, skipped = _export_any(p, target, formats, skip_existing=BATCH["skip"])
            with LOCK:
                BATCH["current"] = ""
                BATCH["done"] += 1
                BATCH["results"].append({"path": p, "out": dest, "ok": True,
                                         "skipped": bool(skipped)})
                BATCH["log"].append(("跳过（已存在）%s" if skipped else "完成 %s") %
                                    os.path.basename(p))
                if not instrument:
                    missing = [fmt.upper() for fmt in formats if fmt not in ("csv", "png")]
                    if missing:
                        BATCH["log"].append(f"{os.path.basename(p)} 不支持 {', '.join(missing)}，仅写出支持的格式。")
        except Exception as exc:      # noqa: BLE001
            with LOCK:
                BATCH["current"] = ""
                BATCH["failed"] += 1
                BATCH["results"].append({"path": p, "ok": False,
                                         "error": "%s: %s" % (type(exc).__name__, exc)})
                BATCH["log"].append("失败 %s：%s" % (os.path.basename(p), exc))
    with LOCK:
        remaining = len(paths) - BATCH["done"] - BATCH["failed"]
        BATCH["cancel"] = BATCH["cancel"] and remaining > 0
        BATCH["running"] = False
        BATCH["current"] = ""
        BATCH["finished"] = time.time()
        if BATCH["cancel"]:
            BATCH["log"].append("批次已停止，成功 %d 份，失败 %d 份，未处理 %d 份" %
                                (BATCH["done"], BATCH["failed"], remaining))
        else:
            BATCH["log"].append("批次已完成，成功 %d 份，失败 %d 份" % (BATCH["done"], BATCH["failed"]))


def batch_start(body):
    with LOCK:
        if BATCH["running"]:
            raise ValueError("已有批次在跑")
        paths = body.get("paths", STATE["files"])
        if not paths:
            raise ValueError("没有要处理的文件")
        if not isinstance(paths, (list, tuple)) or any(
                not isinstance(p, str) or not p.strip() or "\0" in p for p in paths):
            raise ValueError("请选择有效的批处理文件。")
        formats = body.get("formats", ["csv"])
        if not formats or not isinstance(formats, (list, tuple)) or any(
                fmt not in ("csv", "png", "xlsx", "peaks", "fit") for fmt in formats):
            raise ValueError("请选择支持的批处理格式。")
        paths, formats = list(paths), list(formats)
        # Resolve the request-local selection before handing work to a thread.
        folder = selected_folder()
        if folder is not None:
            if not folder.is_dir() or folder.resolve(strict=True) != folder:
                raise ValueError("所选批处理目录已发生变化，请重新选择。")
            out = tempfile.mkdtemp(prefix=time.strftime("批量输出_%Y%m%d_%H%M%S_"), dir=folder)
        else:
            out = str(body.get("out") or os.path.join(J.data_root(), "批量输出"))
            os.makedirs(out, exist_ok=True)
        BATCH["skip"] = bool(body.get("skip_existing"))
        BATCH.update({"running": True, "cancel": False, "total": len(paths),
                      "done": 0, "failed": 0, "current": "", "started": time.time(),
                      "finished": 0.0, "log": ["开始：%d 个文件 → %s" % (len(paths), out)],
                      "results": [], "out": out})
        started = _snapshot_locked()
    try:
        threading.Thread(target=_worker, args=(paths, formats, out, folder is not None), daemon=True).start()
    except RuntimeError:
        with LOCK:
            BATCH.update(running=False, finished=time.time())
        raise
    return started


def batch_status(_q):
    with LOCK:
        return _snapshot_locked()


def batch_cancel(_body):
    with LOCK:
        remaining = BATCH["total"] - BATCH["done"] - BATCH["failed"]
        if BATCH["running"] and not BATCH["cancel"] and remaining > 0:
            BATCH["cancel"] = True
            if not BATCH["current"]:
                message = "正在停止，不再处理下一份"
            elif remaining == 1:
                message = "已在处理最后一份，当前文件完成后结束"
            else:
                message = "当前文件完成后停止，保留已导出的文件"
            BATCH["log"].append(message)
        return _snapshot_locked()


ROUTES = {
    ("POST", "/api/batch/start"): batch_start,
    ("GET", "/api/batch/status"): batch_status,
    ("POST", "/api/batch/cancel"): batch_cancel,
}
