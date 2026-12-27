"""Present a saved quantitative spectrum result without refitting or predicting."""
from html import escape

_QC = {"pass": "质控通过", "fail": "质控未通过", "missing": "未设质控"}
_SIGNALS = {"absorbance": "吸光度", "intensity": "强度", "counts": "计数",
            "percent": "百分透过率转吸光度", "fraction": "比例透过率转吸光度"}


def lineage(data):
    """References for the local report and export manifest, never the optional AI request."""
    q = data["quantitation"]
    trace = dict(model_sha256=q["model_sha256"], source=q.get("source"),
                 tolerance_pct=q["tolerance_pct"], qc_status=q["qc_status"])
    if q.get("reconstruction"):
        trace["reconstruction"] = q["reconstruction"]
    return trace


def reconstruction_lines(ref):
    """Show archived, signed concentration differences independently of the current QC."""
    unit = ref["unit"]
    vendor = f" · {ref['vendor']}" if ref.get("vendor") else ""
    verdict = ("偏差在限值内" if ref["status"] == "pass" else "偏差超限，停止报告未知样浓度")
    return [
        f"本地重建 · {ref['title']}{vendor}。交换方法记录 {ref['method_result']}，"
        f"关联原件 {ref['asset']}。未执行厂商方法，曲线核对不能证明方法等效。",
        "交换文件 SHA-256 " + ref["sha256"],
        f"参考曲线扣空白后的响应 y = {ref['slope']:.10g} x {ref['intercept']:+.10g}，"
        f"参考空白扣除量 {ref['blank_mean']:.10g}。"
        "将本地拟合响应加回本地空白再减去参考空白，按参考曲线反算浓度后减去原标准浓度。",
        f"低端 {ref['low']:.10g} {unit} 的浓度差 {ref['delta_low']:+.10g} {unit}，"
        f"高端 {ref['high']:.10g} {unit} 的浓度差 {ref['delta_high']:+.10g} {unit}。"
        f"最大绝对差 {ref['worst_delta']:.10g} {unit}，限值 {ref['max_delta']:.10g} {unit}。{verdict}。",
    ]


def status(data):
    q = data["quantitation"]
    lo, hi = q["range"]
    source = q.get("source")
    mode = f"沿用 v{source['version']}，未重新拟合" if source else "本次标定"
    ref = q.get("reconstruction")
    if ref:
        mode += " · 本地重建曲线偏差在限值内" if ref["status"] == "pass" else " · 重建超限，不报告未知样浓度"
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
    ref = q.get("reconstruction")
    if ref:
        lines.extend(reconstruction_lines(ref))
    inverse = q.get("inverse_stats")
    if inverse:
        lines.append(f"标准样平均响应 {inverse['mean_y']:.8g} {q['response_unit']}，"
                     f"标准浓度离差平方和 Sxx = {inverse['sxx']:.8g} ({q['unit']})²。"
                     "反算标准误仅估计单次响应的模型误差，未合并配标、空白和仪器系统误差。")
    if figure:
        if ref:
            lines.append("上图实线为本地校准线，虚线为参考曲线加回参考空白再扣本地空白后的响应。"
                         "散点为标准样及范围内的质控样，下图残差以本地拟合为准。")
        else:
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
    ref = q.get("reconstruction")
    if ref:
        context.update(method_result=ref["method_result"], method_sha256=ref["sha256"],
                       method_title=ref["title"], method_vendor=ref.get("vendor"),
                       local_slope=data["metrics"]["slope"], local_intercept=data["metrics"]["intercept"],
                       local_blank_mean=q["blank_mean"])
        context.update({"reconstruction_" + k: ref[k] for k in (
            "status", "low", "high", "delta_low", "delta_high", "worst_delta", "max_delta",
            "slope", "intercept", "blank_mean")})
    return [{k: "'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v
             for k, v in {**row, **context}.items()} for row in data["rows"]]


def draw(fig, data, cfg):
    """The line stops at the outer standards. No inverse predictions appear as evidence."""
    from math import isfinite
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
    # Use the saved coefficients, including for locked or rebuilt calibrations.
    sign = "−" if m["intercept"] < 0 else "+"
    title += f"\ny = {m['slope']:.6g} x {sign} {abs(m['intercept']):.6g}"
    ref = q.get("reconstruction")
    ok = q["qc_status"] == "pass"
    if ref:
        ok = ok and ref["status"] == "pass"
        title += "\n本地重建 · " + ("偏差在限值内" if ref["status"] == "pass" else "偏差超限，停止报告")
    fig.suptitle(title, fontsize=font, color=ink if ok else accent)
    x = [r["reference"] for r in standards]
    main.plot([lo, hi], [m["intercept"] + m["slope"] * v for v in (lo, hi)],
              color=ink, lw=cfg["line"], label="校准线")
    if ref:
        # Both lines share the local blank convention. Neither extends beyond the standards.
        shift = ref["blank_mean"] - q["blank_mean"]
        main.plot([lo, hi], [ref["intercept"] + ref["slope"] * v + shift for v in (lo, hi)],
                  color=accent, ls="--", lw=cfg["line"], label="参考线")
    main.plot(x, [r["response"] for r in standards], "o", ms=marker, color=blue,
              markeredgecolor="white", markeredgewidth=.4, label="原标准" if source else "标准")
    if checks:
        main.plot([r["reference"] for r in checks], [r["response"] for r in checks],
                  "D", color=accent, markerfacecolor="none", ms=marker + 1, label="本批质控" if source else "质控")
    residual.axhline(0, lw=.7, ls="--", color=".4")
    errors = [r["residual"] for r in standards]
    residual.plot(x, errors, "o", ms=marker, color=blue,
                  markeredgecolor="white", markeredgewidth=.4)
    main.margins(y=.08)
    # Keep both extremes clear of the frame in the shorter residual panel.
    extent = 1.25 * max((abs(value) for value in errors), default=0)
    if extent > 0 and isfinite(extent):
        residual.set_ylim(-extent, extent)
    main.set_ylabel(f"响应 ({q['response_unit']})", fontsize=font)
    residual.set_ylabel(f"残差 ({q['response_unit']})", fontsize=font)
    residual.set_xlabel(f"参考浓度 ({q['unit']})", fontsize=font)
    for ax in (main, residual):
        ax.yaxis.set_major_locator(MaxNLocator(4))
        ax.tick_params(direction="in", labelsize=font)
        ax.xaxis.get_offset_text().set_fontsize(font)
        ax.yaxis.get_offset_text().set_fontsize(font)
    # Use a denser reference scale only while tick labels fit a narrow column.
    locator = MaxNLocator(6)
    longest = max(len(f"{v:.6g}") for v in locator.tick_values(*main.get_xlim()))
    if cfg["width"] < 105 and (longest + 2) * font > cfg["width"] * .55:
        locator = MaxNLocator(4)
    residual.xaxis.set_major_locator(locator)
    if cfg["legend"]:
        main.legend(loc="lower center", bbox_to_anchor=(.5, 1), frameon=False,
                    fontsize=font, ncol=2 if ref and cfg["width"] < 115 else 4 if ref else 3,
                    handlelength=1.4, handletextpad=.4, columnspacing=.9)
    if cfg["reverse"]:
        main.invert_xaxis()
