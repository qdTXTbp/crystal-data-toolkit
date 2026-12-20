"""Publication and provenance for a saved SPC or OPUS frame trend."""
from html import escape

_EDGE_ROWS = 8


def _excerpt_keys(data):
    trend = data["series_trend"]
    keys = ["frame"]
    if any(row.get("plane") is not None for row in data["rows"]):
        keys.append("plane")
    if trend["coordinate"] != "frame":
        keys.append("coordinate")
    return keys + [trend["metric"], "status"]


def excerpt(data):
    """Restrict only the printable summary. Keep all rows in the archive and workbook."""
    from .result_tables import headers
    keys = _excerpt_keys(data)
    rows = data["rows"]
    if len(rows) > 2 * _EDGE_ROWS:
        rows = rows[:_EDGE_ROWS] + rows[-_EDGE_ROWS:]
    return headers(data, keys), [[row.get(key) for key in keys] for row in rows]


def excerpt_note(data):
    count = len(data["rows"])
    rows = (f"节选前 {_EDGE_ROWS} 行和后 {_EDGE_ROWS} 行，共 {count} 行"
            if count > 2 * _EDGE_ROWS else f"列出全部 {count} 行")
    return f"摘要表仅列主要字段，{rows}。完整逐帧数据见出版包 table.csv 或 table.xlsx。"


def method(data):
    q = data["series_trend"]
    opts = q["options"]
    block = f" · 谱块 {q['block']}" if q.get("block") else ""
    scope = ("所选帧" if q["scope"] == "selected" else
             "当前序列块全部帧" if q["format"] == "OPUS" else "原件全部子谱")
    baseline = "端点连线扣底" if opts["baseline"] == "linear" else "不扣底"
    polarity = "负谷翻转后取正峰高" if opts["polarity"] == "negative" else "正峰"
    lines = [
        f"{q['format']}{block} · {scope} · {q['metric_label']} 有效 {q['valid']}/{q['total']} 帧（实验性）。",
        f"{q['axis']} · 主窗 {opts['lo']:.10g}–{opts['hi']:.10g} · {q['signal']} · {baseline} · {polarity}。",
        "峰位取唯一实测极值点，峰宽为半高全宽（FWHM）。每窗至少 3 个实测点，"
        "仅在端点需要时线性插值，面积按带符号梯形积分计算。",
    ]
    if opts.get("reference"):
        ref = opts["reference"]
        lines.append(f"参比窗 {ref['lo']:.10g}–{ref['hi']:.10g}，基线和方向与主窗相同。"
                     "峰高比和面积比均为主窗指标除以对应参比窗指标，分母无效或非正时留空。")
    if q["format"] == "OPUS":
        lines.append("SRT 与 ERT 分别为帧起始与结束时间（秒），Z 取 ERT。帧中点取两者平均，不推断绝对时刻。")
    else:
        lines.append("Z 和 W 按 SPC 原生坐标与各自单位记录，不推断为采集时间。")
    if len({row.get("plane") for row in data["rows"]}) > 4:
        lines.append("超过四个平面时采用统一线型并保留平面间的断点，逐帧归属见表格。")
    lines += [
        f"横轴为{q['coordinate_label']}。按原始帧序绘制全部有效点，仅连接同一平面同一连续段内的相邻记录。"
        "缺失坐标或指标处断开，空白与破折号均不代表零。",
        "帧号、通道号和平面号均从 1 起算。未归档为分析通道的帧不分配通道号。",
        excerpt_note(data),
    ]
    return lines


def report(data):
    lines = method(data)
    metrics = " · ".join(f"{key} {value}" for key, value in data.get("metrics", {}).items()
                         if value is not None)
    return ("<aside><strong>" + escape(lines[0]) + "</strong>" +
            "".join("<p>" + escape(line) + "</p>" for line in [*lines[1:-1], metrics] if line) + "</aside>")


def attachment(record):
    data = record["data"]
    trace = record["params"].get("provenance", {})
    return dict(method=record["operation"], experimental=True, result=record["id"],
                version=trace.get("version"), engine=record["engine"],
                inputs=trace.get("inputs", []), output_sha256=trace.get("output_sha256"),
                series_trend=data["series_trend"], metrics=data.get("metrics", {}),
                table="table.csv", rows=len(data["rows"]), index_base=1,
                warnings=data.get("warnings", []), description=method(data))


def csv_rows(data):
    q = data["series_trend"]
    context = dict(format=q["format"], block=q.get("block"), signal=q["signal"], axis=q["axis"],
                   coordinate_label=q["coordinate_label"], metric=q["metric"], metric_label=q["metric_label"])

    def safe(value):
        if isinstance(value, str) and value.lstrip().lstrip("\ufeff").lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value

    return [{k: safe(v) for k, v in {**row, **context}.items()} for row in data["rows"]]


def _paths(data):
    """Insert gaps before regrouping by plane, so returning to a plane never joins runs."""
    trend = data["series_trend"]
    metric = trend["metric"]
    panels = len({row.get("plane") for row in data["rows"]}) <= 4
    paths = {}
    previous = None
    for row in data["rows"]:
        x, y = row["coordinate"], row[metric]
        if x is None or y is None:
            previous = None
            continue
        plane = row.get("plane")
        segment = row.get("segment")
        key = (plane, segment)
        xs, ys = paths.setdefault(plane if panels else None, ([], []))
        if xs and (segment is None or key != previous):
            xs.append(None)
            ys.append(None)
        xs.append(x)
        ys.append(y)
        previous = key
    return paths


def draw(fig, data, cfg):
    """Plot every valid stored pair. Markers retain isolated frames and coincident segments."""
    from matplotlib.ticker import MaxNLocator

    q = data["series_trend"]
    paths = _paths(data)
    ax = fig.subplots()
    font = min(cfg["font"], cfg["width"] / 8.5)
    palette = ("#163d68", "#D55E00", "#007C64", "#875199")
    for i, (plane, (xs, ys)) in enumerate(paths.items()):
        line, = ax.plot(xs, ys, color="black" if cfg["mono"] else palette[i],
                        ls=("-", "--", "-.", ":")[i], lw=cfg["line"],
                        marker=("o", "^", "s", "D")[i], markeredgewidth=0,
                        ms=max(1.6, font * (.24 if q["valid"] > 150 else .42)),
                        label=f"平面 {plane}" if plane is not None else "序列")
        line.get_path().should_simplify = False
    if not paths:
        ax.set_xticks([])
        ax.set_yticks([])
        ax.text(.5, .5, "没有可绘制的有效帧", ha="center", va="center",
                transform=ax.transAxes, fontsize=font)
    else:
        ax.xaxis.set_major_locator(MaxNLocator(4 if cfg["width"] < 100 else 6,
                                              integer=q["coordinate"] == "frame"))
        ax.yaxis.set_major_locator(MaxNLocator(5))
        if cfg["legend"] and len(paths) > 1:
            ax.legend(fontsize=font, frameon=False, ncol=2, handlelength=1.6, columnspacing=.8)
        if cfg["reverse"]:
            ax.invert_xaxis()
    ax.tick_params(direction="in", labelsize=font)
    ax.set_xlabel(q["coordinate_label"], fontsize=font)
    ax.set_ylabel(q["metric_label"], fontsize=font)
    ax.set_title(f"{q['format']} · 有效帧 {q['valid']}/{q['total']}", loc="left", fontsize=font)
