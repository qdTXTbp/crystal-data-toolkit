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
import os
import tempfile

import jws2csv as J

from .core import STATE, SPECTRUM_EXT, series, active_spectrum


def _paths(q):
    raw = q.get("paths", [""])[0]
    paths = [p for p in raw.split("|") if p]
    if not paths:
        paths = list(STATE["files"])
        # 当前打开的那条谱排在最前：否则会先撞上数据包里读不了的第一个文件，
        # 报"文件里没有找到可用的数值数据"，用户看到的就是"点了没反应"。
        act = STATE.get("active")
        if act and act in paths:
            paths.remove(act)
            paths.insert(0, act)
    paths = [p for p in paths if p.lower().endswith(SPECTRUM_EXT)]
    if not paths:
        raise ValueError("没有可用的光谱文件")
    return paths


def _active_spectrum():
    """取"当前这条谱"。

    持久化里的 active 可能是 PNG/CIF/report（用户点过别的文件），
    直接 series(active) 就会抛"第一列不是数字"。这里退一步：
    若 active 不是光谱，就从文件列表里挑第一条**真能读出来**的。
    """
    act = STATE.get("active")
    if act and str(act).lower().endswith(SPECTRUM_EXT):
        try:
            _x, ser = series(act)
            if ser and len(ser[0][1]) >= 3:
                return act
        except Exception:      # noqa: BLE001
            pass
    for p in STATE.get("files") or []:
        if not str(p).lower().endswith(SPECTRUM_EXT):
            continue
        try:
            _x, ser = series(p)
            if ser and len(ser[0][1]) >= 3:
                return p
        except Exception:      # noqa: BLE001
            continue
    raise ValueError("没有可用的光谱：先导入一条 .jws/.csv 谱")


def _loaded(paths, strict=False, with_skipped=False):
    """读一组光谱。

    默认跳过读不了的（数据包里常混着 PNG/索引 CSV/docx）。
    以前默认 strict=True，只要第一条读不了就整条命令失败 —— 用户看到的是
    "点了没反应"，其实后面几十条谱都是好的。
    strict=True 只留给"必须全部成功"的场合。
    """
    out = []
    skipped = []
    for p in paths:
        try:
            _xlabel, ser = series(p)
            lab, xs, ys, _c = ser[0]
            if len(xs) < 3:
                raise ValueError("点数太少")
            out.append((os.path.splitext(os.path.basename(p))[0], list(xs), list(ys)))
        except Exception as exc:      # noqa: BLE001
            if strict:
                raise
            skipped.append(os.path.basename(p))
    if not out:
        raise ValueError("选中的文件里没有可用的光谱")
    return (out, skipped) if with_skipped else out


def _load1(path):
    _x, ser = series(path)
    lab, xs, ys, _c = ser[0]
    return lab, list(xs), list(ys)


def xs_of(ser):
    return ser[0][1]


def _render(ser, title, xlabel):
    J.render_png(os.path.join(tempfile.gettempdir(), "_tool2.png"), ser,
                 title, xlabel or "Raman shift (cm-1)", "Intensity",
                 plot=dict(J._plot_opts(None)), width=1600, height=1000)
    return os.path.join(tempfile.gettempdir(), "_tool2.png")


def _b64(path):
    with open(path, "rb") as fh:
        return base64.b64encode(fh.read()).decode("ascii")


def tool(q):
    name = str(q.get("name", ["cluster"])[0]).lower()
    paths = _paths(q)
    out = os.path.join(J.data_root(), "分析结果")
    os.makedirs(out, exist_ok=True)
    tmp = os.path.join(tempfile.gettempdir(), "_tool.png")

    if name == "cluster":
        if len(paths) < 2:
            raise ValueError("聚类至少要 2 条光谱")
        res = J.cluster_spectra(_loaded(paths))
        if not res:
            raise ValueError("这些光谱没有共同的波数区间，无法聚类")
        J.render_dendrogram(tmp, res["names"], res["merges"], "层次聚类树状图",
                            cut=res["cut"], groups=res["labels"])
        groups = {"簇%d" % cid: [res["names"][i] for i in mem]
                  for cid, mem in sorted(res["groups"].items())}
        # 分组表也落一份，方便贴进报告
        csv_path = os.path.join(out, "聚类分析_分组_%s.csv"
                                % __import__("time").strftime("%Y%m%d-%H%M%S"))
        with io.open(csv_path, "w", encoding="utf-8-sig", newline="") as fh:
            w = _csv.writer(fh)
            w.writerow(["文件", "簇号", "PC1", "PC2", "PC3"])
            for i, nm in enumerate(res["names"]):
                sc = (res["scores"][i] if i < len(res["scores"]) else []) + [0, 0, 0]
                w.writerow([nm, res["labels"][i], round(sc[0], 4),
                            round(sc[1], 4), round(sc[2], 4)])
        return {"name": name, "cut": round(res["cut"], 4),
                "count": len(res["names"]), "groups": groups,
                "csv": csv_path, "png_b64": _b64(tmp)}

    if name == "overlay":
        # render_overlay 收 (标签, xs, ys) 三元组，颜色自己分配
        ser = [(lab, xs, ys) for lab, xs, ys in _loaded(paths)]
        J.render_overlay(tmp, ser, "多谱叠加（%d 条）" % len(ser), "", "Intensity",
                         plot=dict(J._plot_opts(None)))
        return {"name": name, "count": len(ser), "png_b64": _b64(tmp)}

    if name == "grid":
        import svgkit
        import svgpreview
        # plot_grid 收的是 [{series:[(标签,xs,ys,颜色)], title, xlabel, ylabel}, ...]
        panels = [{"series": [(lab, xs, ys, J.overlay_color(0))],
                   "title": lab, "xlabel": "", "ylabel": "Intensity"}
                  for lab, xs, ys in _loaded(paths)]
        svg, _info = svgkit.plot_grid(panels, cols=min(3, max(1, len(panels))))
        svgpreview.render(svg, tmp, scale=2)
        return {"name": name, "count": len(panels), "png_b64": _b64(tmp)}

    if name == "map":
        rows = int(q.get("rows", ["0"])[0] or 0)
        metric = str(q.get("metric", ["main_peak"])[0])
        data = _loaded(paths)
        n = len(data)
        if n < 2:
            raise ValueError("二维成像至少要 2 条点位光谱")
        if rows <= 0:
            rows = max(1, int(n ** 0.5))
        cols = (n + rows - 1) // rows
        vals = []
        for _lab, xs, ys in data:
            if metric == "intensity":
                vals.append(max(ys))
            elif metric == "total":
                vals.append(sum(ys))
            elif metric == "fwhm" or metric == "peaks":
                peaks = J.analyze_peaks(xs, ys, None)
                vals.append(len(peaks) if metric == "peaks"
                            else (peaks[0].get("fwhm", 0) if peaks else 0))
            else:
                peaks = J.analyze_peaks(xs, ys, None)
                vals.append(peaks[0].get("x", 0) if peaks else 0)
        grid_rows = []
        for r in range(rows):
            row = []
            for c in range(cols):
                k = r * cols + c
                row.append(vals[k] if k < len(vals) else float("nan"))
            grid_rows.append(row)
        J.render_heatmap(tmp, grid_rows, "二维成像 · %s" % metric,
                         {"main_peak": "主峰位", "intensity": "主峰强度",
                          "fwhm": "半高宽", "peaks": "峰数",
                          "total": "总强度"}.get(metric, metric))
        return {"name": name, "rows": rows, "cols": cols, "count": n,
                "png_b64": _b64(tmp)}

    if name == "identify":
        active = _active_spectrum()
        _x, ser = series(active)
        _l, xs, ys, _c = ser[0]
        res, total, verdict = J.identify_unknown((list(xs), list(ys)), None, top=8)
        keep = ("name", "chemistry", "rruffid", "kind", "wavelength", "filetype",
                "score", "f1", "corr", "angle", "matched", "peaks")
        cands = [{k: c.get(k) for k in keep if k in c} for c in res[:8]]
        return {"name": name, "total": total, "verdict": verdict, "candidates": cands}

    if name == "pair":
        active = _active_spectrum()
        refs = [os.path.join(J.ref_dir(), f) for f in sorted(os.listdir(J.ref_dir()))
                if f.lower().endswith((".csv", ".txt", ".dat", ".jws"))]             if os.path.isdir(J.ref_dir()) else []
        if not refs:
            raise ValueError("参考谱库里还没有谱（工具数据/参考谱库）")
        _x, ser = series(active)
        _l, xs, ys, _c = ser[0]
        try:
            tol = float(q.get("tol", ["5"])[0])
        except Exception:      # noqa: BLE001
            tol = 5.0
        res = J.pair_spectra((list(xs), list(ys)), refs, None, tol=tol, top=8)
        out_rows = [{"name": r.get("name"), "score": r.get("score"),
                     "peak_score": r.get("peak_score"),
                     "matched": r.get("peak_matched"), "left": r.get("peak_left"),
                     "right": r.get("peak_right")} for r in res[:8]]
        return {"name": name, "refs": len(refs), "rows": out_rows}

    if name == "subtract_k":
        if len(paths) < 2:
            raise ValueError("A − k·B 需要两条光谱（A 在前）")
        _la, axs, ays = _load1(paths[0])
        _lb, bxs, bys = _load1(paths[1])
        try:
            k = float(q.get("k", ["1"])[0])
        except Exception:      # noqa: BLE001
            k = 1.0
        norm = str(q.get("norm", ["1"])[0]) in ("1", "true", "yes")
        if norm:
            na = max(ays) or 1.0
            nb = max(bys) or 1.0
            ays = [v / na for v in ays]
            bys = [v / nb for v in bys]
        ys = []
        for x, ya in zip(axs, ays):
            yb = J._interp_at(bxs, bys, x)
            ys.append(ya - k * (yb if yb is not None else 0.0))
        ser = [("A − %.2f·B" % k, axs, ys, J.overlay_color(0))]
        return {"name": name, "k": k, "points": len(xs_of(ser)),
                "png_b64": _b64(_render(ser, "A − %.2f·B" % k, ""))}

    if name == "replace":
        if len(paths) < 2:
            raise ValueError("谱段替换需要两条光谱（第 1 条为目标谱）")
        _la, axs, ays = _load1(paths[0])
        _lb, bxs, bys = _load1(paths[1])
        lo = float(str(q.get("lo", [""])[0] or 0))
        hi = float(str(q.get("hi", [""])[0] or 0))
        if hi <= lo:
            raise ValueError("先给一个替换区间（lo, hi）")
        out = []
        for x, ya in zip(axs, ays):
            if lo <= x <= hi:
                yb = J._interp_at(bxs, bys, x)
                out.append(yb if yb is not None else ya)
            else:
                out.append(ya)
        ser = [("替换 %.0f–%.0f" % (lo, hi), axs, out, J.overlay_color(0))]
        return {"name": name, "lo": lo, "hi": hi, "points": len(axs),
                "png_b64": _b64(_render(ser, "谱段替换 %.0f–%.0f cm⁻¹" % (lo, hi), ""))}

    if name == "peak_search":
        active = _active_spectrum()
        table = str(q.get("table", [""])[0])
        if not table or not os.path.isfile(table):
            raise ValueError("先给一个参考峰位表（CSV：名称,峰位1,峰位2,…）")
        _x, ser = series(active)
        _l, xs, ys, _c = ser[0]
        positions = [pk["x"] for pk in J.analyze_peaks(list(xs), list(ys), None)]
        if not positions:
            raise ValueError("这条谱没有识别到峰，无法检索")
        rows = J.search_reference_table(positions, table, 5.0)
        out_rows = [{"rank": i, "name": r[1], "score": round(float(r[0]), 1),
                     "matched": r[2], "total": r[3]}
                    for i, r in enumerate(rows[:10], 1)]
        return {"name": name, "peaks": len(positions), "rows": out_rows}

    if name == "identify_batch":
        rows_out = []
        data, skipped = _loaded(paths, with_skipped=True)
        res = J.batch_identify(data, None, top=3)
        for r in res:
            best = (r.get("candidates") or [{}])[0]
            rows_out.append({"file": r.get("name"),
                             "peaks": r.get("n_peaks"),
                             "best": best.get("name"),
                             "chemistry": best.get("chemistry"),
                             "rruffid": best.get("rruffid"),
                             "total": r.get("total")})
        csv_path = os.path.join(out, "批量鉴定_%s.csv"
                                % __import__("time").strftime("%Y%m%d-%H%M%S"))
        try:
            J.write_batch_identify_csv(csv_path, res, total_entries=(res[0] or {}).get("total", 0), top=3)
        except Exception:      # noqa: BLE001
            pass
        hit = sum(1 for r in rows_out if r["best"])
        return {"name": name, "count": len(rows_out), "rows": rows_out,
                "csv": csv_path, "hit": hit}

    if name == "pair_batch":
        refs = []
        rd = J.ref_dir()
        if os.path.isdir(rd):
            refs = [os.path.join(rd, f) for f in sorted(os.listdir(rd))
                    if f.lower().endswith((".csv", ".txt", ".dat", ".jws"))]
        if not refs:
            raise ValueError("参考谱库是空的（工具数据/参考谱库）")
        try:
            ref_set = J.load_reference_set(refs)
        except Exception:      # noqa: BLE001
            ref_set = [(os.path.splitext(os.path.basename(p))[0], *J.load_reference_spectrum(p)[1:])
                       for p in refs]
        data, skipped = _loaded(paths, with_skipped=True)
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
        label, ser = series(cal_path)
        _l, cxs, cys, _c = ser[0]
        pts = [(float(cxs[i]), float(cys[i])) for i in range(min(len(cxs), len(cys)))]
        cal = speclib.linear_calibration(pts)
        out = {"name": name, "n": cal.get("n"),
               "slope": round(cal["slope"], 6), "slope_err": round(cal["slope_err"], 6),
               "intercept": round(cal["intercept"], 6),
               "intercept_err": round(cal["intercept_err"], 6),
               "r2": round(cal["r2"], 6), "s": round(cal["s"], 6),
               "lod": round(cal["lod"], 6), "loq": round(cal["loq"], 6)}
        yv = str(q.get("y", [""])[0])
        if yv:
            try:
                y0 = float(yv)
            except Exception:      # noqa: BLE001
                raise ValueError("响应值要为数字")
            pred = speclib.inverse_predict(y0, cal)
            out["predict"] = {"y": y0, "x": round(pred["x"], 6),
                              "x_err": round(pred["x_err"], 6)}
        # 标定线图
        import charts
        import svgpreview
        xs_line = [pts[0][0], pts[-1][0]]
        ys_line = [cal["intercept"] + cal["slope"] * v for v in xs_line]
        svg = charts.scatter_svg([(round(x, 4), round(y, 4)) for x, y in pts],
                                 title="标定曲线  R²=%.4f" % cal["r2"],
                                 xlabel="浓度", ylabel="响应")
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
