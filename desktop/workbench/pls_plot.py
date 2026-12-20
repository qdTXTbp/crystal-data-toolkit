"""Render saved PLS1 diagnostics and export the same immutable calibration."""
from html import escape

_TEST = {"pass": "独立测试通过", "fail": "独立测试未通过", "missing": "缺少独立测试"}
_QC = {"pass": "质控通过", "fail": "质控未通过", "missing": "缺少质控"}
_SIGNAL = {"absorbance": "吸光度", "counts": "计数", "intensity": "强度",
           "fraction": "比例透过率转吸光度", "percent": "百分透过率转吸光度"}
_TRANSFORM = {"none": "无单谱变换", "snv": "标准正态变量变换（SNV）", "linear": "端点连线扣底"}


def _number(value):
    return "—" if value is None else f"{value:.8g}"


def _verdict(q):
    status = f"{_TEST[q['test_status']]} · {_QC[q['qc_status']]}"
    if q.get("gates") and q["test_status"] == q["qc_status"] == "pass":
        return "交叉验证未通过 · 停止预测"
    return status


def status(data):
    q = data["pls"]
    lo, hi = q["range"]
    return (f"PLS1 实验性定量 · {_verdict(q)} · 校准范围 {_number(lo)}–{_number(hi)} {q['unit']}。"
            "归一化距离大于 1 表示超出模型适用域。空白项和破折号不代表零。")


def method(data, *, figure=True):
    q, m = data["pls"], data["metrics"]
    scaling = "启用" if q["scale"] else "关闭"
    return [
        status(data),
        (f"沿用已保存的模型版本 {q['source']['version']}，未重新拟合。来源结果 {q['source']['result']}。"
         if q.get("source") else "本次从标准样建立标定模型。"),
        *([f"由本地标准样重建，核对独立测试预测。来源结果 {q['reconstruction']['result']}，"
           f"版本 {q['reconstruction']['version']}，附件 SHA-256 {q['reconstruction']['sha256']}。"]
          if q.get("reconstruction") else []),
        f"{q['analyte']} · 通道 {q['channel'] + 1} · {_SIGNAL[q['signal']]} · "
        f"{data['axis']} {_number(q['lo'])}–{_number(q['hi'])} · {q['points']} 点 · "
        f"{_TRANSFORM[q['transform']]} · 变量缩放{scaling}。",
        f"校准集 {m['n']} 份，{m['groups']} 组，{q['components']} 个潜变量，"
        f"以各组均值拟合，按组进行 {q['folds']} 折交叉验证，同组扫描均在同一折。"
        "每条标准谱保留一次折外预测。独立测试与质控样不参与建模。",
        f"校准 R² = {_number(m['r2'])}，交叉验证 Q² = {_number(m['q2'])}。"
        f"以下误差均以 {q['unit']} 表示。校准 RMSEC = {_number(m['rmsec'])}，"
        f"交叉验证 RMSECV = {_number(m['rmsecv'])}，独立测试 RMSEP = {_number(m['rmsep'])}，"
        f"独立测试偏差（预测值减参考值）= {_number(m['bias'])}。"
        "各项指标按组等权汇总，组内扫描次数不增加组权重。",
        f"独立测试 RMSEP 上限 {_number(q['max_rmsep'])} {q['unit']}，"
        f"质控回收率允许偏差 ±{_number(q['tolerance_pct'])}%。"
        "归一化距离为光谱重构均方根误差除以折外标准谱残差估计的参考上限。",
        *(["上图按参考浓度对照校准拟合值、折外预测值与独立测试预测值。虚线表示预测值与参考值相等。"
           "下图为校准和独立测试的预测值减参考值。标准样残差使用校准拟合值。质控与未知样见表。"]
          if figure else []),
        "本地 PLS1 模型与厂商专有方法文件不兼容。模型 SHA-256 " + q["model_sha256"],
    ]


def report(data):
    lines = method(data)
    return ("<aside><strong>" + escape(lines[0]) + "</strong>" +
            "".join("<p>" + escape(line) + "</p>" for line in lines[1:]) + "</aside>")


def csv_rows(data):
    q = data["pls"]
    context = dict(analyte=q["analyte"], concentration_unit=q["unit"], components=q["components"],
                   folds=q["folds"], test_status=q["test_status"], qc_status=q["qc_status"],
                   model_sha256=q["model_sha256"], experimental=True)
    return [{k: "'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v
             for k, v in {**row, **context}.items()} for row in data["rows"]]


def attachment(record):
    """Include coefficients and references, without copying any source spectra."""
    data, params = record["data"], record["params"]
    q = data["pls"]
    trace = params["provenance"]
    return dict(method="pls", algorithm="PLS1", experimental=True, vendor_compatible=False,
                result=record["id"], version=trace.get("version"), engine=record["engine"],
                axis=data["axis"], model=q["model"], model_sha256=q["model_sha256"],
                pls={k: v for k, v in q.items() if k != "model"},
                params={k: v for k, v in params.items() if k not in ("provenance", "samples")},
                samples=params["samples"], inputs=trace["inputs"], metrics=data["metrics"],
                rows=data["rows"], warnings=data.get("warnings", []), description=method(data))


def draw(fig, data, cfg):
    """Display stored observations only. The diagonal is an identity guide, not a fit."""
    from matplotlib.ticker import MaxNLocator

    q = data["pls"]
    main, errors = fig.subplots(2, 1, sharex=True, gridspec_kw={"height_ratios": [2, 1]})
    font = min(cfg["font"], cfg["width"] / 8.5)
    size = max(3, font * .58)
    ink, blue, orange = (("black", ".35", "black") if cfg["mono"]
                         else ("#163d68", "#0072B2", "#B54800"))
    limit = int(cfg["width"] * 2.3 / font) - 5
    label = q["analyte"]
    if len(label) > limit:
        label = label[:limit - 1] + "…"
    passed = not q.get("gates") and q["test_status"] == q["qc_status"] == "pass"
    fig.suptitle(f"PLS1 实验性 · {label}\n{_verdict(q)}", fontsize=font, color=ink if passed else orange)
    errors.axhline(0, color=".45", lw=.7, ls="--")
    extent = list(q["range"])
    for role, field, name, marker, color in (
            ("standard", "predicted", "校准", "o", ink),
            ("standard", "cv_predicted", "折外", "+", blue),
            ("test", "predicted", "独立测试", "D", orange)):
        group = [r for r in data["rows"] if r["role"] == role and r["reference"] is not None]
        style = dict(marker=marker, color=color, linestyle="none", ms=size if marker == "o" else size + 1,
                     markerfacecolor=ink if marker == "o" else "none", markeredgewidth=.9)
        points = [(r["reference"], r[field]) for r in group if r[field] is not None]
        if points:
            x, y = zip(*points)
            main.plot(x, y, label=name, **style)
            extent.extend(x)
            extent.extend(y)
        if field == "predicted":
            residuals = [(r["reference"], r["residual"]) for r in group if r["residual"] is not None]
            if residuals:
                errors.plot(*zip(*residuals), **style)
    span = min(extent), max(extent)
    main.plot(span, span, color=".45", lw=cfg["line"], ls="--", zorder=1)
    main.set_ylabel(f"预测浓度 ({q['unit']})", fontsize=font)
    errors.set_ylabel(f"残差 ({q['unit']})", fontsize=font)
    errors.set_xlabel(f"参考浓度 ({q['unit']})", fontsize=font)
    for ax in (main, errors):
        ax.yaxis.set_major_locator(MaxNLocator(4 if ax is main else 3))
        ax.tick_params(direction="in", labelsize=font)
        ax.xaxis.get_offset_text().set_fontsize(font)
        ax.yaxis.get_offset_text().set_fontsize(font)
    errors.xaxis.set_major_locator(MaxNLocator(4 if cfg["width"] < 105 else 6))
    if cfg["legend"] and main.get_legend_handles_labels()[0]:
        main.legend(loc="lower center", bbox_to_anchor=(.5, 1), frameon=False,
                    fontsize=font, ncol=3, handlelength=1, handletextpad=.4, columnspacing=.8)
    if cfg["reverse"]:
        main.invert_xaxis()
