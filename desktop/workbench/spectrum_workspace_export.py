"""Versioned CSV and native vector output from exactly the interval selected in the workspace."""
import csv
from hashlib import sha256
from html import escape
from io import StringIO
import json
import math
import re

from . import outputs, sc_fonts
from .spectrum_workspace_source import window

COLORS = {"input": "#526987", "fit": "#1758D1", "baseline": "#AA681E", "difference": "#7546B2",
          "processed": "#08796C", "residual": "#A74441", "alternative": "#1177A9"}
COMPONENTS = ("#117B7E", "#935394", "#B16C1A", "#41723A", "#935244", "#5961AD", "#396A92", "#82632F")


def _plain(value):
    return re.sub(r"[\x00-\x1f\x7f-\x9f\ufffe\uffff]+", " ", str(value))


def _header(curve):
    # The raw input name can be arbitrary instrument text, including a spreadsheet formula.
    label = "输入信号" if curve["role"] == "input" else curve["label"]
    return f"{label} ({_plain(curve['unit']) or '单位未注明'})"


def _csv(job, meta, curves):
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow([meta["source"]["axis"], *map(_header, curves), "备注"])
    # A single note preserves provenance without adding non-sampling rows. The
    # existing curve reader recognizes the note and excludes it from Y channels.
    note = json.dumps(meta, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    for i, row in enumerate(zip(curves[0]["x"], *(v["y"] for v in curves), strict=True)):
        if not i % 4096:
            job.ensure_active()
        writer.writerow((*row, "" if i else note))
    return stream.getvalue().encode("utf-8-sig")


def _groups(curves):
    """Don't superimpose amplitudes with different units; residuals get their own scale."""
    groups = {}
    component = 0
    for curve in curves:
        role = curve["role"]
        if role == "component":
            color = COMPONENTS[component % len(COMPONENTS)]
            component += 1
        else:
            color = COLORS[role]
        key = (curve["unit"], role == "residual")
        groups.setdefault(key, []).append((curve, color))
    return list(groups.values())


def _svg(job, meta, curves, peaks):
    """One polyline vertex per measurement. A native viewBox keeps the exact abscissas."""
    groups = _groups(curves)
    height = 172 + 482 * len(groups)
    source = meta["source"]
    lo, hi = meta["range"]
    left, width, graph = 144, 992, 302
    stream = StringIO()
    write = stream.write
    write(f'<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="{height}" '
          f'viewBox="0 0 1200 {height}" role="img" aria-labelledby="title desc">\n')
    title = f"光谱选区   ·   {source['name'][:50]}"
    version = (f"已归档 v{meta['version']}" if meta["result"] else
               f"预处理 v{source['parent_version']}" if source["parent"] else "原件")
    caption = (f"{version}   ·   通道 {source['channel'] + 1}   ·   "
               f"{lo:g} – {hi:g} {source['x_unit']}   ·   {meta['points']:,} 点")
    if meta.get("operation") in ("peaks", "fit"):
        caption += f"   ·   {meta['peak_count']} 个峰"
    write(f'<title id="title">{escape(_plain(title))}</title><desc id="desc">{escape(caption)}</desc>\n')
    write('<metadata id="crystal-provenance">' +
          escape(json.dumps(meta, ensure_ascii=True, allow_nan=False), quote=False) + '</metadata>\n')
    write('<rect width="100%" height="100%" fill="#FFF"/><g font-family="' + sc_fonts.PAPER_STACK + '" xml:lang="zh-CN" '
          'font-size="16" fill="#243B58">\n')

    def text(x, y, value, attrs=""):
        write(f'<text x="{x:g}" y="{y:g}" {attrs}>{escape(_plain(value))}</text>\n')

    text(50, 48, title, 'font-size="25" font-weight="600"')
    text(50, 82, caption, 'font-size="18" fill="#425974"')
    for index, group in enumerate(groups):
        top = 200 + 482 * index
        low = min(min(v["y"]) for v, _ in group)
        high = max(max(v["y"]) for v, _ in group)
        pad = (high - low) * .07 or max(abs(high) * .05, 1e-12)
        bottom, ceiling = low - pad, high + pad
        span = ceiling - bottom
        if not math.isfinite(span) or span <= 0:
            raise ValueError("信号超出可绘图范围，请检查测量单位。")
        unit = group[0][0]["unit"] or "单位未注明"
        text(left, top - 68, f"信号 ({unit[:52]})", 'font-weight="600"')
        for n, (curve, color) in enumerate(group):
            x, y = left + n % 6 * 164, top - 42 + n // 6 * 23
            write(f'<line x1="{x}" x2="{x + 30}" y1="{y}" y2="{y}" stroke="{color}" stroke-width="3"/>')
            text(x + 38, y + 5, "输入信号" if curve["role"] == "input" else curve["label"])
        for i in range(6):
            y = top + graph * i / 5
            write(f'<line x1="{left}" x2="{left + width}" y1="{y}" y2="{y}" stroke="#DBE3ED"/>')
            text(left - 12, y + 5, f"{ceiling - span*i/5:.6g}", 'text-anchor="end"')
        for i in range(6):
            x = left + width * i / 5
            write(f'<line x1="{x}" x2="{x}" y1="{top}" y2="{top + graph}" stroke="#E5EBF2"/>')
            text(x, top + graph + 27, f"{lo + (hi-lo)*i/5:.9g}", 'text-anchor="middle"')
        text(left + width/2, top + graph + 60, source["axis"], 'text-anchor="middle" font-weight="600"')
        write(f'<svg x="{left}" y="{top}" width="{width}" height="{graph}" '
              f'viewBox="{lo} {-ceiling} {hi-lo} {span}" preserveAspectRatio="none" overflow="hidden">\n')
        for curve, color in group:
            role = curve["role"]
            weight = "2.1" if role in ("fit", "processed") or len(group) == 1 else "1.5"
            write(f'<polyline data-role="{role}" data-points="{meta["points"]}" stroke="{color}" '
                  f'stroke-width="{weight}" vector-effect="non-scaling-stroke" '
                  'transform="scale(1,-1)" stroke-linejoin="round" fill="none" points="')
            x, y = curve["x"], curve["y"]
            for i in range(0, len(x), 4096):
                job.ensure_active()
                write(" ".join(f"{a},{b}" for a, b in zip(x[i:i+4096], y[i:i+4096], strict=True)))
                write(" ")
            write('"/>\n')
        write('</svg>\n')
        if not index:
            previous = -200
            for pos in peaks:
                x = left + width * (pos - lo)/(hi - lo)
                write(f'<path d="M{x} {top}v8" stroke="#1758D1" stroke-width="1.5"/>')
                if x - previous > 104 and len(peaks) <= 25:
                    text(x, top + 22, f"{pos:.6g}", 'text-anchor="middle" fill="#1758D1" font-size="13"')
                    previous = x
    text(50, height - 30, f"SHA-256   {source['sha256']}", 'font-size="13" fill="#536880"')
    text(1150, height - 30, meta["result"] or source["parent"] or source["asset"],
         'font-size="13" text-anchor="end" fill="#536880"')
    write("</g></svg>")
    return stream.getvalue().encode("utf-8")


def export(db, job, result, body):
    fmt = body.get("format")
    if fmt not in ("csv", "svg"):
        raise ValueError("请选择 CSV 实测点或 SVG 矢量图。")
    limits = body.get("range")
    x = result["series"][0]["x"]
    a, b = window(x, limits, minimum=2 if fmt == "svg" else 1, domain=result["range"])
    curves = [dict(c, x=c["x"][a:b], y=c["y"][a:b]) for c in result["series"]]
    if any(c["x"] != curves[0]["x"] for c in curves):
        raise ValueError("导出信号的原始网格不同，请先确认选区。")
    source, key = result["source"], result.get("result")
    peaks = sorted(v for row in result.get("rows", []) if
                   (v := row.get("center", row.get("x"))) is not None and limits[0] <= v <= limits[1])
    info = dict(source=source, result=key, version=result.get("version"), output_sha256=result.get("output_sha256"),
                operation=result.get("operation"), params_sha256=result.get("params_sha256"),
                options_sha256=result.get("options_sha256"),
                range=limits, sampled_range=[x[a], x[b - 1]], points=b - a, peak_count=len(peaks),
                columns=[dict(role=c["role"], label=c["label"], unit=c["unit"]) for c in curves])
    if len(peaks) <= 100:
        info["peak_positions"] = peaks
    job.message = "正在生成选区数据" if fmt == "csv" else "正在生成完整矢量曲线"
    payload = _csv(job, info, curves) if fmt == "csv" else _svg(job, info, curves, peaks)
    links = [(k, None) for k in dict.fromkeys((key, source["parent"])) if k]
    filename = f"光谱选区_{key or source['parent'] or source['asset']}_ch{source['channel']+1}.{fmt}"
    job.committing()
    folder = job.root / "分析结果"
    folder.mkdir(parents=True, exist_ok=True)
    path, output = outputs.save_registered(db, source["project"], "spectrum_" + fmt, folder / filename, links, payload)
    return dict(info, path=str(path), output=output, sha256=sha256(payload).hexdigest(), bytes=len(payload))
