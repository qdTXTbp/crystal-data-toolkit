"""Compare complete, archived processing chains without treating them as replicates."""
from hashlib import sha256
import json
import math

from . import analysis, preprocessing
from .store import pack

COLUMNS = ("x", "grid_raw", "background", "corrected", "removed", "processed")
BASELINES = {"none": "未扣底", "linear": "端点直线", "asls": "AsLS", "snip": "SNIP",
             "poly": "多项式", "adaptive": "迭代削峰多项式", "anchors": "手动折线锚点"}
NORMALIZATION = {"none": "无", "max": "最大绝对值", "area": "绝对面积", "l2": "L2"}


def digest(obj):
    return sha256(pack(obj).encode("utf-8")).hexdigest()


def load(db, asset, channel, ref):
    if not isinstance(ref, dict) or not isinstance(ref.get("id"), str) or type(ref.get("version")) is not int:
        raise ValueError("请从预处理历史中选择有效版本。")
    try:
        saved = db.result(asset["project"], ref["id"])
    except LookupError:
        raise ValueError("预处理版本已不存在或不属于当前样品。") from None
    data = saved["data"]
    params = {k: v for k, v in saved["params"].items() if k != "provenance"}
    proof = saved["params"].get("provenance") or {}
    origins = proof.get("inputs") or []
    if (saved["operation"] != "preprocess" or saved["asset"] != asset["id"]
            or params.get("channel") != channel or proof.get("method") != "preprocess"
            or not origins or origins[0].get("id") != asset["id"]
            or origins[0].get("sha256") != asset["sha256"]):
        raise ValueError("预处理来源与原件或通道不符，不可混用不同测量。")
    checked = dict(id=saved["id"], version=proof.get("version"),
                   output_sha256=proof.get("output_sha256"), settings_sha256=digest(params))
    if (ref.get("output_sha256") != checked["output_sha256"] or digest(data) != checked["output_sha256"]
            or checked["version"] != ref["version"]
            or "settings_sha256" in ref and ref["settings_sha256"] != checked["settings_sha256"]):
        raise ValueError("预处理版本、参数或结果摘要已变化，请重新核对来源。")
    rows = data.get("rows")
    if not rows or not data.get("preprocessing") or not all(k in rows[0] for k in COLUMNS):
        raise ValueError("缺少预处理逐点记录，请先重算并保存该版本。")
    values = {key: [row[key] for row in rows] for key in COLUMNS}
    return checked, dict(**checked, settings=params, **values), data.get("warnings", [])


def description(params):
    repair = {"none": "未检测", "mark": "仅标记", "repair": "自动修复"}[params["spikes"]]
    if params.get("spike_review"):
        repair = f"人工修复 {len(params['spike_review']['repair'])} 点"
    if params["spikes"] != "none":
        repair += f" · {params['sigma']:g}σ"
    smooth = preprocessing.SMOOTH[params["smooth"]]
    if params["smooth"] not in ("none", "haar"):
        smooth += f" · {params['window']} 点"
    base = BASELINES[params["baseline"]]
    if params["baseline"] in ("poly", "adaptive"):
        base += f" · {params['degree']} 阶"
    return {"尖峰": repair, "步长": params["step"] or "原坐标", "平滑": smooth, "背景": base,
            "归一化": NORMALIZATION[params["normalize"]], "导数阶数": params["derivative"]}


def calculate(db, asset, options, inputs):
    refs, channel = options.get("versions"), options.get("channel")
    display = options.get("display", "native")
    if (asset["kind"] not in ("raman", "ir", "uvvis") or type(channel) is not int
            or display not in ("native", "shape") or not isinstance(refs, list) or not 2 <= len(refs) <= 4):
        raise ValueError("请从同一原谱和通道选择 2–4 个已保存的光谱预处理版本。")
    xs, ys, label, _ = analysis.selected_series(asset, dict(channel=channel))
    unit = (json.loads(asset["metadata"]).get("conditions") or {}).get("intensity_unit") or "原始强度"
    params = dict(mode="methods", group="method", channel=channel, display=display, versions=[])
    profiles, rows, warnings = [], [], []
    for ref in refs:
        checked, chain, issues = load(db, asset, channel, ref)
        if any(checked["id"] == prev["id"] or checked["version"] == prev["version"]
               for prev in params["versions"]):
            raise ValueError("请勿重复选择同一预处理版本。")
        params["versions"].append(checked)
        version = checked["version"]
        tag = f"v{version}"
        p = chain["settings"]
        scale = max(map(abs, chain["processed"])) if display == "shape" else 1.
        if not math.isfinite(scale) or scale <= 0:
            raise ValueError(f"{tag} 处理谱无法作峰值缩放，请改用原数值或排除该版本。")
        chain["divisor"] = scale
        profiles.append(chain)
        rows.append({"方案": tag, "通道": channel+1, **description(p),
                     "点数": len(chain["x"]), "显示除数": scale,
                     "结果 ID": checked["id"], "输出 SHA-256": checked["output_sha256"]})
        warnings.extend(f"{tag} · {s}" for s in issues)
    if len({c["settings"]["derivative"] for c in profiles}) > 1:
        raise ValueError("导数阶数不同，不能把原强度、一阶和二阶导数画在同一处理轴。")
    norm = {c["settings"]["normalize"] for c in profiles}
    if len(norm) > 1 and display == "native":
        raise ValueError("归一化方式不一致，请改选仅比较形状或选择相同归一化方式。")
    if display == "shape":
        warnings.append("处理谱仅作形状比较，按各自最大绝对值缩放显示。原谱、背景、差值与逐点导出保留原数值。")
    if any(c["x"] != xs for c in profiles):
        warnings.append("各方案保留自己的采样网格，原谱保留实测坐标。未跨网格逐点相减。")
    if any(c["settings"].get("compare", "off") != "off" for c in profiles):
        warnings.append("每条方案只取该版本主处理谱，未纳入版本内另选的平滑对照线。")
    warnings.append("差值为各自网格原谱减扣底后谱，计算在归一化和求导之前。仅显示处理影响，不代表物理差谱或拟合残差。")
    info = dict(mode="methods", profiles=profiles, raw_x=xs, raw_y=ys, display=display,
                unit=unit, derivative=profiles[0]["settings"]["derivative"],
                source_sha256=asset["sha256"], axis=analysis.AXIS[asset["kind"]], channel=channel)
    inputs[0]["prepared_versions"] = params["versions"]
    summary = f"处理方案对照 · {label} · " + " / ".join(r["方案"] for r in rows)
    return params, dict(summary=summary, spectral_stats=info, rows=rows,
                        warnings=warnings, axis=analysis.AXIS[asset["kind"]])


def draw(fig, data, cfg):
    info = data["spectral_stats"]
    axes = fig.subplots(4, 1, sharex=True, height_ratios=[1.1, 1, 1, 1.55])
    raw, base, removed, processed = axes
    raw.plot(info["raw_x"], info["raw_y"], color=".25", lw=cfg["line"])
    overlays = (info["display"] == "native" and not info["derivative"]
                and info["profiles"][0]["settings"]["normalize"] == "none")
    if overlays:
        processed.plot(info["raw_x"], info["raw_y"], color=".67", lw=cfg["line"], label="原谱")
    for index, chain in enumerate(info["profiles"]):
        color = "black" if cfg["mono"] else ("#0072B2", "#D55E00", "#009E73", "#9B4B91")[index]
        style = ("-", "--", "-.", ":")[index]
        for ax, key in ((base, "background"), (removed, "removed"), (processed, "processed")):
            y = chain[key]
            if key == "processed" and info["display"] == "shape":
                y = [v / chain["divisor"] for v in y]
            ax.plot(chain["x"], y, color=color, ls=style, lw=cfg["line"], label=f"v{chain['version']}")
    removed.axhline(0, color=".7", ls=":", lw=.5, zorder=0)
    unit = info["unit"]
    suffix = f" ({unit})" if len(unit) <= 10 and "$" not in unit and unit != "原始强度" else ""
    raw.set_ylabel("原谱" + suffix)
    base.set_ylabel("背景")
    removed.set_ylabel("处理差值")
    norm = info["profiles"][0]["settings"]["normalize"]
    label = "形状" if info["display"] == "shape" else "处理谱"
    if info["display"] == "native" and norm != "none":
        label += f" · {NORMALIZATION[norm]}"
    if info["derivative"]:
        label += f" · {info['derivative']} 阶"
    processed.set_ylabel(label)
    processed.set_xlabel(data["axis"])
    if cfg["legend"]:
        handles, names = processed.get_legend_handles_labels()
        raw.legend(handles, names, loc="lower left", bbox_to_anchor=(0, 1),
                   fontsize=6, frameon=False, ncol=3 if cfg["width"] < 105 else len(handles))
    if cfg["reverse"]:
        raw.invert_xaxis()


def attachments(info, save, outputs):
    save("spectrum-original", ["x", "intensity"], zip(info["raw_x"], info["raw_y"]))
    for chain in info["profiles"]:
        save(f"preprocess-v{chain['version']}", COLUMNS, zip(*(chain[k] for k in COLUMNS)))
    outputs["preprocess-methods.json"] = pack({
        "display": info["display"], "intensity_unit": info["unit"],
        "source_sha256": info["source_sha256"], "axis": info["axis"], "channel": info["channel"],
        "methods": [{k: c[k] for k in ("id", "version", "output_sha256", "settings_sha256",
                                       "settings", "divisor")} for c in info["profiles"]]
    }).encode("utf-8")
