"""Present a saved quantitative spectrum result without refitting or predicting."""
from html import escape

_QC = {"pass": "质控通过", "fail": "质控未通过", "missing": "未设质控"}
_SIGNALS = {"absorbance": "吸光度", "intensity": "强度", "counts": "计数",
            "percent": "百分透过率转吸光度", "fraction": "比例透过率转吸光度"}


def lineage(data):
    """References for the local report and export manifest, never the optional AI request."""
    q = data["quantitation"]
    return dict(model_sha256=q["model_sha256"], source=q.get("source"),
                tolerance_pct=q["tolerance_pct"], qc_status=q["qc_status"])


def status(data):
    q = data["quantitation"]
    lo, hi = q["range"]
    source = q.get("source")
    mode = f"沿用 v{source['version']}，未重新拟合" if source else "本次标定"
    return (f"实验性定量 · {mode} · 本批{_QC[q['qc_status']]} · 校准范围 {lo:g}–{hi:g} {q['unit']}。"
            "缺少质控、质控未通过或超范围时不报告未知样浓度。空白单元格不代表零。")


def method(data, *, figure=True):
    """Human-readable methods shared by the sample report and publication attachments."""
    q, m = data["quantitation"], data["metrics"]
    baseline = "端点连线扣底" if q["baseline"] == "linear" else "不扣底"
    feature = "有符号梯形积分" if q["feature"] == "area" else "区间最大峰高"
    blanks = sum(r["role"] == "blank" for r in data["rows"])
    blank = (f"减去 {blanks} 份空白的平均响应 {q['blank_mean']:.8g} {q['response_unit']}"
             if blanks else "未扣除空白响应")
    source = q.get("source")
    lines = [status(data)]
    if source:
        lines.extend([
            f"来源结果 {source['result']}（v{source['version']}），初始标定结果 {source['origin']}。"
            "原标准样、空白设置、测量方法、斜率、截距及回收率容差均锁定。"
            "仅用本批独立质控样判定是否报告未知样浓度，不沿用上批质控结论。",
            "来源结果 SHA-256 " + source["output_sha256"],
        ])
    else:
        lines.append("仅以本次标准样进行普通最小二乘拟合。质控与未知样不参与标定。")
    lines.extend([
        f"{q['analyte']} · 通道 {q['channel'] + 1} · {_SIGNALS[q['signal']]} · "
        f"{data['axis']} {q['lo']:g}–{q['hi']:g} · {baseline} · {feature} · {blank}。",
        f"标准曲线中 x 为参考浓度（{q['unit']}），y 为响应（{q['response_unit']}）。"
        f"y = {m['slope']:.8g} x {m['intercept']:+.8g}，标定 R² = {m['r2']:.6g}，"
        f"残差标准差 {m['s']:.8g} {q['response_unit']}。",
    ])
    inverse = q.get("inverse_stats")
    if inverse:
        lines.append(f"标准样平均响应 {inverse['mean_y']:.8g} {q['response_unit']}，"
                     f"标准浓度离差平方和 Sxx = {inverse['sxx']:.8g} ({q['unit']})²。"
                     "反算标准误仅估计单次响应的模型误差，未合并配标、空白和仪器系统误差。")
    if figure:
        lines.append("上图仅展示标准样及校准范围内的质控样，下图为标准样实测响应减去拟合响应。")
    controls = sum(r["role"] == "qc" for r in data["rows"])
    lines.extend([
        f"本批独立质控样 {controls} 份，回收率允许偏差 ±{q['tolerance_pct']:g}%。"
        "回收率仅用于本批质控，不代表独立方法验证。",
        "模型 SHA-256 " + q["model_sha256"],
    ])
    return lines


def attachment(record):
    """Preserve the original schema and archive the reviewed predictions without raw spectra."""
    data, params = record["data"], record["params"]
    q = data["quantitation"]
    trace = params.get("provenance", {})
    return dict(method="quantitation", algorithm=q.get("algorithm"), experimental=True,
                result=record["id"], version=trace.get("version"), engine=record["engine"],
                output_sha256=trace.get("output_sha256"), axis=data["axis"],
                quantitation=q, metrics=data["metrics"], rows=data["rows"], **lineage(data),
                params={k: v for k, v in params.items() if k not in ("provenance", "samples")},
                samples=params["samples"], inputs=trace.get("inputs", []),
                warnings=data.get("warnings", []), description=method(data))


def report(data):
    lines = method(data)
    return ("<aside><strong>" + escape(lines[0]) + "</strong>" +
            "".join("<p>" + escape(line) + "</p>" for line in lines[1:]) + "</aside>")


def csv_rows(data):
    """Keep exported numbers numeric and identify model, units and QC in a standalone CSV."""
    q = data["quantitation"]
    context = dict(analyte=q["analyte"], concentration_unit=q["unit"],
                   response_unit=q["response_unit"], qc_status=q["qc_status"],
                   model_sha256=q["model_sha256"], experimental=True,
                   tolerance_pct=q["tolerance_pct"])
    source = q.get("source")
    if source:
        context.update(source_result=source["result"], source_version=source["version"],
                       source_sha256=source["output_sha256"], origin_result=source["origin"])
    return [{k: "'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v
             for k, v in {**row, **context}.items()} for row in data["rows"]]


def draw(fig, data, cfg):
    """The line stops at the outer standards. No inverse predictions appear as evidence."""
    from matplotlib.ticker import MaxNLocator

    q, m = data["quantitation"], data["metrics"]
    lo, hi = q["range"]
    standards = [r for r in data["rows"] if r["role"] == "standard"]
    checks = [r for r in data["rows"] if r["role"] == "qc"
              and r["reference"] is not None and lo <= r["reference"] <= hi]
    main, residual = fig.subplots(2, 1, sharex=True, gridspec_kw={"height_ratios": [2.4, 1]})
    ink = "black" if cfg["mono"] else "#163d68"
    blue = "black" if cfg["mono"] else "#0072B2"
    accent = "black" if cfg["mono"] else "#B54800"
    font = min(cfg["font"], cfg["width"] / 8)
    marker = max(3, font * .55)
    limit = int(cfg["width"] * 2.35 / font)
    analyte = q["analyte"]
    if len(analyte) > limit:
        analyte = analyte[:limit - 1] + "…"
    source = q.get("source")
    mode = f"沿用 v{source['version']}" if source else "本次标定"
    title = f"{analyte}\n实验性 · {mode} · {_QC[q['qc_status']]} · R² {m['r2']:.5g}"
    fig.suptitle(title, fontsize=font, color=ink if q["qc_status"] == "pass" else accent)
    x = [r["reference"] for r in standards]
    main.plot([lo, hi], [m["intercept"] + m["slope"] * v for v in (lo, hi)],
              color=ink, lw=cfg["line"], label="校准线")
    main.plot(x, [r["response"] for r in standards], "o", ms=marker, color=blue,
              markeredgecolor="white", markeredgewidth=.4, label="原标准" if source else "标准")
    if checks:
        main.plot([r["reference"] for r in checks], [r["response"] for r in checks],
                  "D", color=accent, markerfacecolor="none", ms=marker + 1, label="本批质控" if source else "质控")
    residual.axhline(0, lw=.7, ls="--", color=".4")
    residual.plot(x, [r["residual"] for r in standards], "o", ms=marker, color=blue)
    main.set_ylabel(f"响应 ({q['response_unit']})", fontsize=font)
    residual.set_ylabel(f"残差 ({q['response_unit']})", fontsize=font)
    residual.set_xlabel(f"参考浓度 ({q['unit']})", fontsize=font)
    for ax in (main, residual):
        ax.yaxis.set_major_locator(MaxNLocator(4 if ax is main else 3))
        ax.tick_params(direction="in", labelsize=font)
        ax.xaxis.get_offset_text().set_fontsize(font)
        ax.yaxis.get_offset_text().set_fontsize(font)
    residual.xaxis.set_major_locator(MaxNLocator(4 if cfg["width"] < 105 else 6))
    if cfg["legend"]:
        main.legend(loc="lower center", bbox_to_anchor=(.5, 1), frameon=False,
                    fontsize=font, ncol=3, handlelength=1.4, handletextpad=.4, columnspacing=.9)
    if cfg["reverse"]:
        main.invert_xaxis()
