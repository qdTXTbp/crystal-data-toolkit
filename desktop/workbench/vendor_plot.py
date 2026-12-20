"""Publish a saved, experimental vendor comparison without rerunning either method."""
from html import escape

_VENDOR = {"jasco": "JASCO", "bruker": "Bruker", "other": "其他厂商"}
_METHOD = {"pls": "PLS1", "quantitation": "单变量标定"}
_FIELDS = ("sample", "name", "role", "analyte", "external", "unit", "local", "delta",
           "relative_pct", "limit", "status", "source_status", "local_status", "raw_value",
           "source_row", "asset", "sample_sha256", "reported_sha256")
_CONTEXT = ("vendor", "software", "title", "filename", "sha256", "unit", "analyte",
            "absolute", "relative_pct", "source_result", "source_version", "source_sha256",
            "model_sha256", "operation", "method_record", "mapping")


def _number(value):
    return "—" if value is None else f"{value:.8g}"


def status(data):
    m = data["metrics"]
    coverage = f"有效配对 {m['paired']}/{m['total']}，容差内 {m['within']} 对"
    return f"厂商读数对照（实验性） · {coverage}。逐样差值仅供复核，不证明方法等效。"


def method(data, *, figure=True):
    """Explain direction, coverage and the saved decision rule for every export."""
    q, m = data["vendor_comparison"], data["metrics"]
    unit = q["unit"]
    source = " · ".join(filter(None, (_VENDOR.get(q["vendor"], "其他厂商"), q.get("software"),
                                      q.get("title"), q["filename"])))
    lines = [
        status(data),
        f"{source}。本地方法为{_METHOD[q['operation']]}，目标组分为 {q['analyte']}，单位为 {unit}。",
        f"差值为本地预测减厂商读数。逐样容差取 {_number(q['absolute'])} {unit} 与厂商读数绝对值的 "
        f"{_number(q['relative_pct'])}% 中的较大值。",
    ]
    if m["paired"]:
        lines += [
            f"有效配对的平均偏差 {_number(m['bias'])} {unit}，均方根误差 {_number(m['rmse'])} {unit}，"
            f"平均绝对误差 {_number(m['mae'])} {unit}，最大绝对差 {_number(m['max_abs'])} {unit}。",
        ]
        if figure:
            lines.append("上图虚线表示两种读数相同。下图以零为基准，短横线标出有效配对的正负容差限。")
        if m["paired"] == 1:
            lines.append("仅有一对有效读数，不能判断跨样品的偏差趋势。")
    else:
        lines.append("没有可比读数，无法汇总差值。请检查样品标识、组分、单位及双方记录状态。")
    for role, label in (("unknown", "未知样"), ("qc", "质控样"), ("test", "独立测试样")):
        group = data["by_role"][role]
        if group["total"]:
            lines.append(f"{label} · {group['paired']}/{group['total']} 对，偏差 {_number(group['bias'])} {unit}，"
                         f"RMSE {_number(group['rmse'])} {unit}。")
    if q.get("method_record"):
        ref = q["method_record"]
        lines.append(f"人工关联方法 {ref['title']} v{ref['version']} · SHA-256 {ref['sha256']}")
    lines += [
        "未配对记录保留在表中，不参与图示或差值统计。空白项和破折号不代表零。未执行厂商方法。",
        f"厂商文件 SHA-256 {q['sha256']}",
        f"本地结果 {q['source_result']} · 模型 SHA-256 {q['model_sha256']}",
    ]
    return lines


def report(data):
    lines = method(data)
    return ("<aside><strong>" + escape(lines[0]) + "</strong>" +
            "".join("<p>" + escape(line) + "</p>" for line in lines[1:]) + "</aside>")


def _cell(value):
    if isinstance(value, str) and value.lstrip().lstrip("\ufeff").lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def csv_rows(data):
    """Preserve both the original vendor component and the requested target."""
    q = data["vendor_comparison"]
    context = dict(vendor=q["vendor"], software=q["software"], target_analyte=q["analyte"],
                   target_unit=q["unit"], absolute_tolerance=q["absolute"],
                   relative_tolerance_pct=q["relative_pct"], source_result=q["source_result"],
                   model_sha256=q["model_sha256"], vendor_sha256=q["sha256"], experimental=True)
    safe_context = {k: _cell(v) for k, v in context.items()}
    return [{key: _cell(row.get(key)) for key in _FIELDS} | safe_context for row in data["rows"]]


def attachment(record):
    """Export the comparison only. Do not include raw attachments, paths or sample spectra."""
    data = record["data"]
    q = data["vendor_comparison"]
    return dict(method=record["operation"], experimental=True, result=record["id"],
                version=record["params"].get("provenance", {}).get("version"),
                engine=record["engine"], vendor_comparison={k: q[k] for k in _CONTEXT if k in q},
                by_role=data["by_role"],
                metrics=data["metrics"], summary=data["summary"], warnings=data.get("warnings", []),
                rows=[{key: row.get(key) for key in _FIELDS} for row in data["rows"]],
                description=method(data))


def draw(fig, data, cfg):
    """Use the saved pair flag and per-row limits. Never impute an unavailable result."""
    from matplotlib.ticker import MaxNLocator

    q, m = data["vendor_comparison"], data["metrics"]
    pairs = [r for r in data["rows"] if r.get("delta") is not None]
    font = min(cfg["font"], cfg["width"] / 8.5)
    ink, blue, accent = (("black", ".35", "black") if cfg["mono"]
                         else ("#163d68", "#0072B2", "#B54800"))
    unit = q["unit"]
    limit = int(cfg["width"] * 2.25 / font) - 9
    label = q["analyte"]
    if len(label) > limit:
        label = label[:limit - 1] + "…"
    title = (f"实验性对照 · {label}\n有效配对 {m['paired']}/{m['total']} · 容差内 {m['within']}"
             f"\n平均偏差 {_number(m['bias'])} {unit}")
    fig.suptitle(title, fontsize=font, color=ink)
    if not pairs:
        ax = fig.subplots()
        ax.set_axis_off()
        ax.text(.5, .55, "无有效配对\n请核对样品、组分、单位及状态", ha="center", va="center",
                transform=ax.transAxes, fontsize=font, color=accent)
        return

    main, diff = fig.subplots(2, 1, sharex=True, gridspec_kw={"height_ratios": [2, 1]})
    values = [r[k] for r in pairs for k in ("external", "local")]
    lo, hi = min(values), max(values)
    if lo == hi:
        pad = abs(lo) * .05 or max((r.get("limit") or 0 for r in pairs), default=0) or 1.
        lo, hi = lo - pad, hi + pad
    main.plot([lo, hi], [lo, hi], color=".45", ls="--", lw=cfg["line"], zorder=1)
    diff.axhline(0, color=".45", lw=.7, zorder=1)
    bounds = [(r["external"], r["limit"]) for r in pairs if r.get("limit") is not None]
    if bounds:
        for sign in (-1, 1):
            diff.plot([x for x, _ in bounds], [sign * tol for _, tol in bounds], "_",
                      color=accent, ms=font * 1.25, markeredgewidth=cfg["line"],
                      label="±容差" if sign == 1 else None)
    size = max(3, font * .58)
    groups = {key: [] for key in ("unknown", "test", "qc", "other")}
    for row in pairs:
        groups.get(row.get("role"), groups["other"]).append(row)
    for role, name, marker, color in (("unknown", "未知", "o", ink), ("test", "测试", "^", blue),
                                      ("qc", "质控", "D", accent), ("other", "其他", "s", ink)):
        group = groups[role]
        if not group:
            continue
        points = [r["external"] for r in group]
        style = dict(marker=marker, ms=size, markeredgewidth=.9, linestyle="none", color=color,
                     markerfacecolor=ink if role == "unknown" else "none")
        main.plot(points, [r["local"] for r in group], label=name, **style)
        diff.plot(points, [r["delta"] for r in group], **style)
    main.set_ylabel(f"本地预测 ({unit})", fontsize=font)
    diff.set_ylabel(f"差值 ({unit})", fontsize=font)
    diff.set_xlabel(f"厂商读数 ({unit})", fontsize=font)
    for ax in (main, diff):
        ax.yaxis.set_major_locator(MaxNLocator(4 if ax is main else 3))
        ax.tick_params(direction="in", labelsize=font)
        ax.xaxis.get_offset_text().set_fontsize(font)
        ax.yaxis.get_offset_text().set_fontsize(font)
    diff.xaxis.set_major_locator(MaxNLocator(4 if cfg["width"] < 105 else 6))
    if cfg["legend"]:
        handles, names = main.get_legend_handles_labels()
        bars, limits = diff.get_legend_handles_labels()
        main.legend(handles + bars, names + limits, loc="lower center", bbox_to_anchor=(.5, 1),
                    frameon=False, fontsize=font, ncol=4, handlelength=1, handletextpad=.3, columnspacing=.6)
    if cfg["reverse"]:
        main.invert_xaxis()
