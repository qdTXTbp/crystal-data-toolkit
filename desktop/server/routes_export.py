# -*- coding: utf-8 -*-
"""/api/export —— 导出当前曲线为 png / svg / pdf / csv。

两种模式：
  save=1  → 写到 工具数据/导出/，返回 {"path": ...}（桌面端默认，省掉保存对话框）
  否则    → 直接回字节（目前只支持 png）
"""
import csv as _csv
import io
from pathlib import Path
from core.output import save_version
import os
import tempfile
import time
from types import SimpleNamespace

import jws2csv as J

from .core import STATE, series, active_spectrum, plot_from


def _out_dir():
    d = os.path.join(J.data_root(), "导出")
    os.makedirs(d, exist_ok=True)
    return d


def _stamp():
    return time.strftime("%Y%m%d-%H%M%S")


def export(q):
    path = active_spectrum(q)
    with tempfile.TemporaryDirectory(prefix="crystal-export-") as directory:
        return _export(q, path, directory)


def _export(q, path, directory):
    fmt = str(q.get("fmt", ["png"])[0]).lower()
    if fmt == "peaks":
        xlabel, ser = series(path)
        peaks = J.analyze_peaks(ser[0][1], ser[0][2], None)
        top = max([p.get("y", 0) for p in peaks] or [1]) or 1
        tmp = os.path.join(directory, "_export_peaks.csv")
        with io.open(tmp, "w", encoding="utf-8-sig", newline="") as fh:
            w = _csv.writer(fh)
            w.writerow(["#", "x", "y", "baseline", "prominence", "fwhm", "rel"])
            for i, p in enumerate(peaks, 1):
                w.writerow([i, round(p.get("x", 0), 3), round(p.get("y", 0), 3),
                            round(p.get("base", 0), 3), round(p.get("prominence", 0), 3),
                            round(p.get("fwhm", 0), 3),
                            round(p.get("y", 0) / top, 4)])
        with open(tmp, "rb") as fh:
            data = fh.read()
        base = os.path.splitext(os.path.basename(path))[0]
        out = os.path.join(_out_dir(), "%s_峰表_%s.csv" % (base, _stamp()))
        out = str(save_version(Path(out), data))
        return {"path": out, "bytes": len(data), "peaks": len(peaks), "fmt": "peaks"}
    if fmt not in ("png", "svg", "pdf", "csv", "xlsx"):
        raise ValueError("不支持的格式：%s" % fmt)

    # v3：先取样式参数，配色要作用在 series 取色之前
    _style = plot_from(q)
    xlabel, ser = series(path, _style.get("palette"), strict=True, all_traces=True)
    if not ser:
        raise ValueError("empty spectrum")
    base = os.path.splitext(os.path.basename(path))[0]
    if fmt == "xlsx":
        xs = ser[0][1]
        if any(row[1] != xs or len(row[2]) != len(xs) for row in ser):
            raise ValueError("Excel 图表要求各通道使用相同的横坐标。")
        spectrum = SimpleNamespace(x_values=lambda: xs, channel_number=len(ser),
                                   y_data=[row[2] for row in ser])
        out = os.path.join(_out_dir(), "%s_%s.xlsx" % (base, _stamp()))
        tmp = Path(directory) / "curve.xlsx"
        J._write_xlsx(str(tmp), spectrum, [xlabel or "x", *(row[0] for row in ser)], True)
        out = str(save_version(Path(out), tmp.read_bytes()))
        return {"path": out, "bytes": os.path.getsize(out), "fmt": fmt}
    title = base
    plot = dict(J._plot_opts(None))
    try:
        lo = q.get("xmin", [None])[0]
        hi = q.get("xmax", [None])[0]
        if lo not in (None, ""):
            plot["x_min"] = float(lo)
        if hi not in (None, ""):
            plot["x_max"] = float(hi)
    except Exception:      # noqa: BLE001
        pass
    for _k in ("palette", "preset"):
        if _style.get(_k):
            plot[_k] = _style[_k]

    tmp = os.path.join(directory, "_export." + fmt)
    if fmt == "png":
        pw, ph = 1800, 1200
        pre = plot.get("preset")
        if pre:
            import svgkit as _sk
            cfg = _sk.PRESETS.get(str(pre))
            if cfg:
                # 按 300 dpi 把 mm 换成像素，上限 4000 防内存爆
                pw = min(4000, int(round(cfg["width_mm"] / 25.4 * 300)))
                ph = min(4000, int(round(cfg["height_mm"] / 25.4 * 300)))
        J.render_png(tmp, ser, title, xlabel or "X", "Intensity",
                     plot=plot, width=pw, height=ph)
    elif fmt == "svg":
        import svgkit
        # plot_svg 返回 (svg_text, info)，info 里是图例/坐标信息，这里只要文本
        svg, _info = svgkit.plot_svg([(lab, xs, ys, col) for lab, xs, ys, col in ser],
                                     title=title, xlabel=xlabel or "",
                                     ylabel="Intensity",
                                     preset=plot.get("preset"),
                                     palette=plot.get("palette"))
        with io.open(tmp, "w", encoding="utf-8") as fh:
            fh.write(svg)
    elif fmt == "pdf":
        from PIL import Image
        J.render_png(tmp, ser, title, xlabel or "X", "Intensity",
                     plot=plot, width=1800, height=1200)
        with Image.open(tmp) as source:
            img = source.convert("RGB")
        img.save(tmp, "PDF", resolution=300.0)
    else:  # csv
        if any(row[1] != ser[0][1] or len(row[2]) != len(ser[0][1]) for row in ser):
            raise ValueError("共享横轴的 CSV 需要相同网格。请分别导出，或在样品库导出完整 SPC 序列。")
        with io.open(tmp, "w", encoding="utf-8-sig", newline="") as fh:
            w = _csv.writer(fh)
            w.writerow([xlabel or "x"] + [lab for lab, _x, _y, _c in ser])
            n = max(len(s[1]) for s in ser)
            for i in range(n):
                row = [ser[0][1][i] if i < len(ser[0][1]) else ""]
                for _lab, xs, ys, _c in ser:
                    row.append(ys[i] if i < len(ys) else "")
                w.writerow(row)

    with open(tmp, "rb") as fh:
        data = fh.read()

    if q.get("save", ["0"])[0] in ("1", "true", "yes"):
        name = "%s_%s.%s" % (base, _stamp(), fmt)
        out = os.path.join(_out_dir(), name)
        out = str(save_version(Path(out), data))
        return {"path": out, "bytes": len(data), "fmt": fmt}

    if fmt != "png":
        raise ValueError("%s 格式请用 save=1 导出（原始响应只支持 png）" % fmt)
    return data


ROUTES = {
    ("GET", "/api/export"): export,
}
