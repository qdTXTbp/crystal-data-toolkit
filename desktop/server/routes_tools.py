# -*- coding: utf-8 -*-
"""/api/tool —— 把原版「分析工具」菜单里的能力包成接口。

对应关系（原版 Tk 菜单 → 这里）：
  聚类分析 + 主成分   → name=cluster
  二维成像热图        → name=map
  多数据图叠加        → name=overlay
  拼版导出 A/B/C      → name=grid
每个都返回 png_b64（图）+ 少量文字指标，前端直接显示。
"""
import base64
import csv as _csv
import io
import math
import os
import tempfile

import jws2csv as J

from .core import STATE, _is_spectrum, series, active_spectrum
from .curve_query import axis_key, clip, explicit_paths, figure_options, number, options, window
from .export_destination import export_target


def _paths(q):
    paths = explicit_paths(q)
    if paths is None:
        paths = list(STATE["files"])
        # 当前打开的那条谱排在最前：否则会先撞上数据包里读不了的第一个文件，
        # 报"文件里没有找到可用的数值数据"，用户看到的就是"点了没反应"。
        act = STATE.get("active")
        if act and act in paths:
            paths.remove(act)
            paths.insert(0, act)
    paths = [p for p in paths if _is_spectrum(p)]
    if not paths:
        raise ValueError("没有可用的光谱文件")
    return paths


def _loaded(paths, strict, limits):
    """Reject individual failures in an explicit list instead of changing its membership."""
    axis, out, skipped = None, [], []
    for path in paths:
        try:
            label, ser = series(path, strict=True)
            if strict and len(ser) != 1:
                raise ValueError("多通道文件须先指定单一通道。")
            if strict and out and axis_key(axis) != axis_key(label):
                raise ValueError("横轴或单位不一致，请先统一所选谱的坐标与单位。")
            _, xs, ys, _ = ser[0]
            xs, ys = clip(xs, ys, limits, 3)
            if not out:
                axis = label
            out.append((os.path.splitext(os.path.basename(path))[0], list(xs), list(ys)))
        except (OSError, ValueError, IndexError, J.JwsError) as exc:
            if strict:
                raise ValueError(f"{os.path.basename(path)}：{exc}") from exc
            skipped.append(os.path.basename(path))
    if not out:
        raise ValueError("选中的文件里没有可用的光谱")
    return axis or "X", out, skipped


def _render(ser, title, xlabel, tmp):
    J.render_png(tmp, ser, title, xlabel or "X", "Intensity",
                 plot=dict(J._plot_opts(None)), width=1600, height=1000)
    return tmp


def _b64(path):
    with open(path, "rb") as fh:
        return base64.b64encode(fh.read()).decode("ascii")


def tool(q):
    with tempfile.TemporaryDirectory(prefix="crystal-tool-") as directory:
        return _tool(q, os.path.join(directory, "preview.png"))


def _tool(q, tmp):
    name = str(q.get("name", ["cluster"])[0]).lower()
    limits = window(q)
    style = options(q)
    save = q.get("save", ["0"])[0] in ("1", "true", "yes")
    if name in {"cluster", "overlay", "grid", "map", "subtract_k", "replace",
                "identify_batch", "pair_batch"}:
        paths = _paths(q)
        strict = "paths" in q
        if strict and name in ("replace", "subtract_k") and len(paths) != 2:
            raise ValueError("请只勾选两条光谱，第一条为目标谱。")
        axis, data, skipped = _loaded(paths, strict, None if name == "replace" else limits)
        if name in ("cluster", "overlay", "map", "subtract_k", "replace") and len(data) < 2:
            raise ValueError("此操作至少需要 2 条有效光谱。")
    elif "paths" in q:
        raise ValueError("此操作只使用当前文件，请清除多选。")

    if name == "cluster":
        res = J.cluster_spectra(data)
        if not res:
            raise ValueError("这些光谱没有共同的波数区间，无法聚类")
        J.render_dendrogram(tmp, res["names"], res["merges"], "层次聚类树状图",
                            cut=res["cut"], groups=res["labels"])
        groups = {"簇%d" % cid: [res["names"][i] for i in mem]
                  for cid, mem in sorted(res["groups"].items())}
        csv_path = None
        if save:
            root = os.path.join(J.data_root(create=False), "分析结果")
            with export_target(root, "聚类分析_分组.csv") as (tmp_csv, final):
                with io.open(tmp_csv, "w", encoding="utf-8-sig", newline="") as fh:
                    writer = _csv.writer(fh)
                    writer.writerow(["文件", "簇号", "PC1", "PC2", "PC3"])
                    for i, nm in enumerate(res["names"]):
                        sc = (res["scores"][i] if i < len(res["scores"]) else []) + [0, 0, 0]
                        writer.writerow([nm, res["labels"][i], *(round(v, 4) for v in sc[:3])])
            csv_path = str(final)
        return {"name": name, "cut": round(res["cut"], 4),
                "count": len(res["names"]), "groups": groups,
                "csv": csv_path, "png_b64": _b64(tmp)}

    if name == "overlay":
        J.render_overlay(tmp, data, "多谱叠加（%d 条）" % len(data), axis, "Intensity",
                         plot=figure_options(style, limits))
        return {"name": name, "count": len(data), "png_b64": _b64(tmp),
                "files": [row[0] for row in data], "skipped": skipped}

    if name == "grid":
        import svgkit
        import svgpreview
        # plot_grid 收的是 [{series:[(标签,xs,ys,颜色)], title, xlabel, ylabel}, ...]
        panels = [{"series": [(lab, xs, ys, J.overlay_color(0))],
                   "title": lab, "xlabel": axis, "ylabel": "Intensity", "x_range": limits}
                  for lab, xs, ys in data]
        svg, _info = svgkit.plot_grid(panels, cols=min(3, max(1, len(panels))))
        svgpreview.render(svg, tmp, scale=2)
        return {"name": name, "count": len(panels), "png_b64": _b64(tmp)}

    if name == "map":
        try:
            rows = int(q.get("rows", ["0"])[0])
        except (ValueError, TypeError):
            raise ValueError("成像行数必须是整数。") from None
        n = len(data)
        if rows < 0 or rows > n:
            raise ValueError("成像行数应为 1 到样品数之间的整数，或使用 0 自动分行。")
        if rows == 0:
            rows = max(1, int(n ** 0.5))
        cols = (n + rows - 1) // rows
        labels = {"main_peak": "主峰位", "intensity": "主峰强度",
                  "fwhm": "主峰半高全宽", "peaks": "峰数", "total": "总强度"}
        metric = str(q.get("metric", ["main_peak"])[0])
        if metric not in labels:
            raise ValueError("请选择有效的成像指标。")
        vals = []
        for _lab, xs, ys in data:
            if metric in ("intensity", "total"):
                signal = J._process_signal(ys, style, xs)
                vals.append(max(signal) if metric == "intensity" else sum(signal))
                continue
            peaks = J.analyze_peaks(xs, ys, style)
            strongest = max(peaks, key=lambda p: p["prominence"], default=None)
            if metric == "peaks":
                vals.append(len(peaks))
            elif strongest:
                vals.append(strongest.get("x" if metric == "main_peak" else "fwhm"))
            else:
                vals.append(None)
        if not any(v is not None for v in vals):
            raise ValueError("所选区间没有可用的主峰，请更换指标或调整寻峰参数。")
        # Keep all point positions: an unmeasured cell or absent peak is not zero.
        cells = vals + [None] * (rows * cols - n)
        matrix = [cells[i:i + cols] for i in range(0, len(cells), cols)]
        J.render_heatmap(tmp, matrix, "二维成像 · " + labels[metric], labels[metric])
        return {"name": name, "rows": rows, "cols": cols, "count": n,
                "metric": metric, "values": vals, "missing": vals.count(None),
                "files": [row[0] for row in data], "skipped": skipped, "png_b64": _b64(tmp)}

    if name == "identify":
        active = active_spectrum(q)
        _x, ser = series(active)
        _l, xs, ys, _c = ser[0]
        xs, ys = clip(xs, ys, limits, 3)
        res, total, verdict = J.identify_unknown((list(xs), list(ys)), style, top=8)
        keep = ("name", "chemistry", "rruffid", "kind", "wavelength", "filetype",
                "score", "f1", "corr", "angle", "matched", "peaks")
        cands = [{k: c.get(k) for k in keep if k in c} for c in res[:8]]
        return {"name": name, "total": total, "verdict": verdict, "candidates": cands}

    if name == "pair":
        active = active_spectrum(q)
        refs = [os.path.join(J.ref_dir(), f) for f in sorted(os.listdir(J.ref_dir()))
                if f.lower().endswith((".csv", ".txt", ".dat", ".jws", ".jrs"))]             if os.path.isdir(J.ref_dir()) else []
        if not refs:
            raise ValueError("参考谱库里还没有谱（工具数据/参考谱库）")
        _x, ser = series(active)
        _l, xs, ys, _c = ser[0]
        xs, ys = clip(xs, ys, limits, 3)
        tol = number(q, "tol", "匹配容差", 5.0)
        if tol <= 0:
            raise ValueError("匹配容差必须大于零。")
        res = J.pair_spectra((list(xs), list(ys)), refs, style, tol=tol, top=8)
        out_rows = [{"name": r.get("name"), "score": r.get("score"),
                     "peak_score": r.get("peak_score"),
                     "matched": r.get("peak_matched"), "left": r.get("peak_left"),
                     "right": r.get("peak_right")} for r in res[:8]]
        return {"name": name, "refs": len(refs), "rows": out_rows}

    if name in ("subtract_k", "replace"):
        (_, axs, ays), (_, bxs, bys) = data[:2]
        if bxs[0] > bxs[-1]:
            bxs, bys = bxs[::-1], bys[::-1]
        if name == "subtract_k":
            k = number(q, "k", "扣除系数", 1.0)
            if min(axs) < bxs[0] or max(axs) > bxs[-1]:
                raise ValueError("参比谱未覆盖目标坐标，请将区间限制到共同范围。")
            if str(q.get("norm", ["1"])[0]) in ("1", "true", "yes"):
                na, nb = max(ays) or 1.0, max(bys) or 1.0
                ays, bys = [v / na for v in ays], [v / nb for v in bys]
            ys = [ya - k * J._interp_at(bxs, bys, x) for x, ya in zip(axs, ays)]
            title, params = f"A − {k:.6g}·B", {"k": k}
        else:
            if not limits:
                raise ValueError("先给一个替换区间（lo, hi）")
            lo, hi = limits
            if not any(lo <= x <= hi for x in axs):
                raise ValueError("目标谱在替换区间内没有数据。")
            if lo < bxs[0] or hi > bxs[-1]:
                raise ValueError("参比谱未覆盖整个替换区间。")
            ys = [J._interp_at(bxs, bys, x) if lo <= x <= hi else ya for x, ya in zip(axs, ays)]
            title, params = f"替换 {lo:.6g}–{hi:.6g}", {"lo": lo, "hi": hi}
        traces = [(title, axs, ys, J.overlay_color(0))]
        return {"name": name, **params, "points": len(axs),
                "png_b64": _b64(_render(traces, title, axis, tmp))}

    if name == "peak_search":
        active = active_spectrum(q)
        table = str(q.get("table", [""])[0])
        if not table or not os.path.isfile(table):
            raise ValueError("先给一个参考峰位表（CSV：名称,峰位1,峰位2,…）")
        _x, ser = series(active)
        _l, xs, ys, _c = ser[0]
        xs, ys = clip(xs, ys, limits, 3)
        positions = [pk["x"] for pk in J.analyze_peaks(list(xs), list(ys), style)]
        if not positions:
            raise ValueError("这条谱没有识别到峰，无法检索")
        rows = J.search_reference_table(positions, table, 5.0)
        out_rows = [{"rank": i, "name": r[1], "score": round(float(r[0]), 1),
                     "matched": r[2], "total": r[3]}
                    for i, r in enumerate(rows[:10], 1)]
        return {"name": name, "peaks": len(positions), "rows": out_rows}

    if name == "identify_batch":
        rows_out = []
        res = J.batch_identify(data, style, top=3)
        for r in res:
            best = (r.get("candidates") or [{}])[0]
            rows_out.append({"file": r.get("name"),
                             "peaks": r.get("n_peaks"),
                             "best": best.get("name"),
                             "chemistry": best.get("chemistry"),
                             "rruffid": best.get("rruffid"),
                             "total": r.get("total")})
        csv_path = None
        if save:
            root = os.path.join(J.data_root(create=False), "分析结果")
            with export_target(root, "批量鉴定.csv") as (tmp_csv, final):
                J.write_batch_identify_csv(str(tmp_csv), res, total_entries=(res[0] or {}).get("total", 0), top=3)
            csv_path = str(final)
        hit = sum(1 for r in rows_out if r["best"])
        return {"name": name, "count": len(rows_out), "rows": rows_out,
                "csv": csv_path, "hit": hit}

    if name == "pair_batch":
        refs = []
        rd = J.ref_dir()
        if os.path.isdir(rd):
            refs = [os.path.join(rd, f) for f in sorted(os.listdir(rd))
                    if f.lower().endswith((".csv", ".txt", ".dat", ".jws", ".jrs"))]
        if not refs:
            raise ValueError("参考谱库是空的（工具数据/参考谱库）")
        try:
            ref_set = J.load_reference_set(refs)
        except Exception:      # noqa: BLE001
            ref_set = [(os.path.splitext(os.path.basename(p))[0], *J.load_reference_spectrum(p)[1:])
                       for p in refs]
        res = J.batch_pair(data, ref_set, tol=5.0)
        rows_out = []
        for r in res:
            best = r.get("best") or {}
            rows_out.append({"file": r.get("name"),
                             "best": best.get("name"),
                             "score": best.get("score"),
                             "margin": r.get("margin"),
                             "error": r.get("error")})
        return {"name": name, "refs": len(ref_set), "count": len(rows_out),
                "rows": rows_out}

    if name == "quant":
        import speclib
        cal_path = str(q.get("cal", [""])[0])
        if not cal_path or not os.path.isfile(cal_path):
            raise ValueError("先给一条标定曲线（两列：浓度, 响应）")
        if "expected" in q:
            source = active_spectrum(q)
            if os.path.samefile(source, cal_path):
                raise ValueError("标定表不能与当前待测文件相同，请选择独立标定表。")
        label, ser = series(cal_path, calibration=True)
        if len(ser) != 1:
            raise ValueError("标定表应只包含两列数值，请指定唯一浓度和响应列。")
        response, cxs, cys, _c = ser[0]
        pts = [(float(x), float(y)) for x, y in zip(cxs, cys, strict=True)]
        if any(not math.isfinite(v) for pair in pts for v in pair):
            raise ValueError("标定表包含非有限浓度或响应。")
        cal = speclib.linear_calibration(pts)
        keys = ("slope", "slope_err", "intercept", "intercept_err", "r2", "s", "lod", "loq")
        if not all(math.isfinite(cal[k]) for k in keys) or abs(cal["slope"]) < 1e-12:
            raise ValueError("标定斜率接近零或拟合无效，无法估算浓度和检出限。")
        out = {"name": name, "n": cal["n"], "reportable": False,
               "calibration": os.path.basename(cal_path), "response_column": response,
               "concentration_column": label, "concentration_range": [min(cxs), max(cxs)],
               "response_range": [min(cys), max(cys)], **{k: cal[k] for k in keys},
               "warning": "仅预览标定拟合，未核验响应来源、单位和质控，不可作为定量结论。"}
        if str(q.get("y", [""])[0]).strip():
            y0 = number(q, "y", "响应值")
            if min(cys) <= y0 <= max(cys):
                pred = speclib.inverse_predict(y0, cal)
                out["predict"] = {"y": y0, "x": pred["x"], "x_err": pred["x_err"],
                                  "source": "explicit", "reportable": False}
            else:
                out["warning"] = "响应超出标定范围，不提供外推结果。"
        import charts
        import svgpreview
        with charts.native_svg():
            svg = charts.scatter_svg(pts, title="标定预览  R²=%.4f" % cal["r2"],
                                     xlabel=label or "浓度", ylabel=response or "响应")
        svgpreview.render(svg, tmp, scale=2)
        out["png_b64"] = _b64(tmp)
        return out

    raise ValueError("不认识的分析工具：%s" % name)


def elements(q):
    """元素表：符号 / 中文名 / 周期族 / 分类 / 预置颜色（118 种）。"""
    import elements as E
    cat = {}
    for e in E.ELEMENTS:
        cat[e["category"]] = cat.get(e["category"], 0) + 1
    return {"count": len(E.ELEMENTS), "categories": cat, "elements": E.ELEMENTS}


ROUTES = {
    ("GET", "/api/tool"): tool,
    ("GET", "/api/elements"): elements,
}
