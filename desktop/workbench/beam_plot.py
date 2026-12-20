"""Publication views of one saved sample/reference correction, on its full grid."""
import csv
from html import escape
from io import StringIO

_ROLES = {"sample": "样品", "reference": "参考", "dark": "暗信号"}
_MODES = {"fraction": "透过率比例", "absorbance": "吸光度", "subtract": "拉曼差谱"}
_COLUMNS = ("x", "sample", "reference", "dark", "value", "reason", "interpolated")


def _grid(data):
    """Never truncate unequal arrays or substitute a display series for a saved grid."""
    points = data["beam_points"]
    n = len(points["x"])
    if n != data["rows"][0]["points"] or any(
            len(points[key]) != n for key in _COLUMNS
            if key != "dark" or points["dark"] is not None):
        raise ValueError("校正记录的逐点数组与采样点数不一致，请核对来源版本。")
    return points


def _safe(text):
    if isinstance(text, str) and text.lstrip().lstrip("\ufeff").lstrip().startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def csv_bytes(data):
    """Export unrounded full-resolution points. Missing dark data and invalid values stay blank."""
    p = _grid(data)
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(_COLUMNS)
    dark = p["dark"]
    for i, x in enumerate(p["x"]):
        writer.writerow((x, p["sample"][i], p["reference"][i],
                         None if dark is None else dark[i], p["value"][i],
                         _safe(p["reason"][i]), int(p["interpolated"][i])))
    return stream.getvalue().encode("utf-8-sig")


def method(data):
    """Disclose the correction and the source of every plotted trace."""
    q, stats = data["beam_correction"], data["rows"][0]
    mode = q["mode"]
    lines = [
        f"{_MODES[mode]}校正（实验性） · {q['axis']} {q['lo']:.10g}–{q['hi']:.10g} · "
        f"{stats['points']} 点，插值 {stats['interpolated']} 点，无效 {stats['invalid']} 点。",
        "上图为样品、参考及可选暗信号，下图为校正结果。"
        if mode != "subtract" else "上图为样品和参考，下图为拉曼差谱。",
    ]
    if mode == "subtract":
        lines.append("逐点计算样品信号 S 减参考信号 R，保留负值。")
    else:
        dark = ("D 为实测暗信号。" if data["beam_points"]["dark"] is not None
                else "未提供暗信号，计算时取 D = 0。")
        output = "输出比例 T，未换算成百分数。" if mode == "fraction" else "吸光度 A = −log₁₀(T)。"
        lines.append("透过率 T = (S − D)/(R − D)，S 为样品，R 为参考。" + dark +
                     "仅接受 0 < T ≤ 1。" + output)
    if q["align"] == "linear":
        lines.append("以样品实测横坐标为准，参考或暗信号按需线性插值，不外推。")
    else:
        lines.append("输入在样品网格上直接配对，未插值。")
    lines.append(f"校正结果单位为 {q['unit']}。逐点表 beam-points.csv 按样品横坐标升序保存，"
                 "interpolated 为 1 表示该点的参考或暗信号经过插值。")
    if stats["invalid"]:
        lines.append("无效点在下图断开，底部短线标记其横坐标。逐点表保留原因，校正值留空，不补零。")
    if not q["can_derive"]:
        lines.append("本次结果不可直接生成派生谱，请先复核输入和警告。")
    for item in q["sources"]:
        block = f" · 谱块 {item['block']}" if item.get("block") else ""
        lines.append(f"{_ROLES[item['role']]} · {item['name']}{block} · 通道 {item['channel'] + 1} "
                     f"{item['label']} · SHA-256 {item['sha256']}")
        if beam := item.get("jasco_beam"):
            lines.append(f"JASCO {beam['instrument']} · {beam['container']} {beam['version']} · "
                         f"代码 {beam['code']} · {_ROLES[beam['role']]}光束")
        if item.get("settings"):
            lines.append("OPUS · " + " · ".join(f"{k}={v}" for k, v in item["settings"].items()))
    return lines


def report(data):
    lines = method(data)
    return ("<aside><strong>" + escape(lines[0]) + "</strong>" +
            "".join("<p>" + escape(line) + "</p>" for line in lines[1:]) + "</aside>")


def attachment(record):
    """Keep the point arrays in the paired CSV and the method metadata in JSON."""
    data, params = record["data"], record["params"]
    trace = params.get("provenance", {})
    return dict(method=record["operation"], experimental=True, result=record["id"],
                engine=record["engine"], version=trace.get("version"), parent=trace.get("parent"),
                inputs=trace.get("inputs", []), output_sha256=trace.get("output_sha256"),
                beam_correction=data["beam_correction"], rows=data["rows"], summary=data["summary"],
                warnings=data.get("warnings", []), description=method(data),
                points_file="beam-points.csv", columns=list(_COLUMNS))


def draw(fig, data, cfg):
    """Use native sample coordinates for both panels. Invalid points are gaps, not zeros."""
    from matplotlib.ticker import MaxNLocator

    p = _grid(data)
    q, stats = data["beam_correction"], data["rows"][0]
    x = p["x"]
    upper, lower = fig.subplots(2, 1, sharex=True)
    font = min(cfg["font"], cfg["width"] / 8.5)
    ink, blue, orange = (("black", ".35", ".15") if cfg["mono"]
                         else ("#163d68", "#0072B2", "#B54800"))
    title = (f"{_MODES[q['mode']]} · 实验性\n"
             f"插值 {stats['interpolated']} · 无效 {stats['invalid']} / {stats['points']}")
    fig.suptitle(title, fontsize=font, color=orange if stats["invalid"] else ink)
    for role, color, style in (("sample", ink, "-"), ("reference", blue, "--"), ("dark", orange, ":")):
        if p[role] is not None:
            upper.plot(x, p[role], color=color, lw=cfg["line"], ls=style, label=_ROLES[role])
    if cfg["legend"]:
        upper.legend(loc="lower center", bbox_to_anchor=(.5, 1), frameon=False,
                     fontsize=font, ncol=3, handlelength=1.6, handletextpad=.4, columnspacing=.8)
    upper.set_ylabel("输入信号", fontsize=font)
    missing = [v is None for v in p["value"]]
    if not all(missing):
        lower.plot(x, p["value"], color=blue, lw=cfg["line"])
        # A valid point between two gaps would be invisible in a line-only plot.
        isolated = [i for i, invalid in enumerate(missing) if not invalid and
                    (i == 0 or missing[i-1]) and (i + 1 == len(x) or missing[i+1])]
        if isolated:
            lower.plot([x[i] for i in isolated], [p["value"][i] for i in isolated],
                       "o", color=blue, ms=2.5)
        if q["mode"] == "subtract":
            lower.axhline(0, lw=.6, ls="--", color=".5", zorder=1)
    else:
        lower.set_yticks([])
        lower.text(.5, .5, "无有效校正值", transform=lower.transAxes,
                   ha="center", va="center", fontsize=font, color=orange)
    if any(missing):
        gaps = [v for v, flag in zip(x, missing) if flag]
        lower.plot(gaps, [.04] * len(gaps), "|", color=orange, ms=font * .7,
                   transform=lower.get_xaxis_transform(), markeredgewidth=.8)
    lower.set_ylabel(q["unit"], fontsize=font)
    lower.set_xlabel(q["axis"], fontsize=font)
    for ax in (upper, lower):
        if ax is upper or not all(missing):
            ax.yaxis.set_major_locator(MaxNLocator(4))
        ax.tick_params(direction="in", labelsize=font)
        ax.xaxis.get_offset_text().set_fontsize(font)
        ax.yaxis.get_offset_text().set_fontsize(font)
    lower.xaxis.set_major_locator(MaxNLocator(4 if cfg["width"] < 105 else 6))
    if cfg.get("reverse", q["kind"] == "ir"):
        lower.invert_xaxis()
