"""Publication-only styling. No edit here can replace coordinates, units or errors."""

import re

from .plot_marks import legend_label

# Curves on drawers with independent semantics have their own renderer. Never
# present a control for a series that is only a thumbnail of the real plot.
_SPECIAL = frozenset("""
paper_table projection grid_plot gem_report colorimetry absorption_bands microscopy
gsas_profile series_trend beam_correction vendor_comparison pls quantitation
line_width cell_refinement multiphase section evidence spectral_stats joint_fit
spectral_view extension_chart
""".split())
_PALETTE = ("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#564C8F", "#8D5B00", "#343E48")
DASHES = {"solid": "-", "dash": "--", "dot": ":", "dashdot": "-."}


def layers(data):
    """IDs are stable inside a frozen record, even with repeated legend labels."""
    if any(data.get(k) for k in _SPECIAL):
        return []
    if prep := data.get("preprocessing"):
        view = [("grid_raw", "原谱（同网格）", 0), ("filtered", "滤波后", 0)]
        if prep["baseline"] != "none":
            view.append(("background", "背景", 0))
        view.extend([("removed", "原谱 − 扣底后", 1), ("processed", prep["methods"][0], 2)])
        if len(prep["methods"]) > 1:
            view.append(("alternative", prep["methods"][1], 2))
        return [dict(key=k, label=name, panel=i, points=len(data["rows"])) for k, name, i in view]
    curves = data.get("series", [])
    if data.get("facets") and len(curves) > 1:
        return []
    items = [dict(key=str(i), label=legend_label(curve), panel=0, side=curve.get("side", "left"),
                  errors="errors" in curve, points=curve.get("native_points", len(curve["x"])))
             for i, curve in enumerate(curves)]
    if items and data.get("residual"):
        items.append(dict(key="residual", label=data["residual"].get("axis_label", "残差"),
                          panel=1, points=len(data["residual"]["x"])))
    return items


def plain(value, maximum, label):
    if not isinstance(value, str) or len(value) > maximum or (value and not value.isprintable()):
        raise ValueError(f"{label}最多 {maximum} 个可打印字符，请使用单行文字。")
    return value.strip()


def validate(data, options):
    if not isinstance(options, dict) or options.keys() - {"series", "x", "y", "legend", "palette", "peakLabels", "placements"}:
        raise ValueError("不支持的图层属性，请重新选择归档结果。")
    out = {}
    schema = {item["key"]: item for item in layers(data)}
    if options and not schema:
        raise ValueError("该专业图型有独立图层约束，请使用版面选项。")
    if "placements" in options:
        from .paper_objects import validate as placements
        positions = placements(data, options["placements"])
        if positions:
            out["placements"] = positions
    for key in ("x", "y"):
        title = plain(options.get(key, ""), 42, "轴标题")
        if title:
            if key == "y" and data.get("preprocessing"):
                raise ValueError("预处理三层纵轴含义不同，请保留原标签。")
            out[key] = title
    for key, choices in (("legend", ("above", "left", "right")), ("palette", ("original", "accessible"))):
        value = options.get(key, choices[0])
        if value not in choices or (key == "legend" and value != "above" and data.get("preprocessing")):
            raise ValueError("图例或色板不适用于当前图型。")
        if value != choices[0]:
            out[key] = value
    if "peakLabels" in options:
        mode = options["peakLabels"]
        if (mode not in ("number", "position", "none") or not data.get("rows")
                or "peak_id" not in data["rows"][0] or data.get("baseline_counts")):
            raise ValueError("只有带峰表的谱图才能切换峰标注。")
        if mode != "number":
            out["peakLabels"] = mode
    edits = options.get("series", {})
    if not isinstance(edits, dict) or edits.keys() - schema.keys():
        raise ValueError("图层不属于当前结果，请重新选择。")
    for key, layer in edits.items():
        if not isinstance(layer, dict) or layer.keys() - {"color", "width", "dash", "cap"}:
            raise ValueError("仅允许编辑颜色、线宽、线型及误差棒端帽。")
        if "color" in layer and not re.fullmatch("#[a-fA-F0-9]{6}", str(layer["color"])):
            raise ValueError("请使用六位 RGB 颜色值。")
        if "dash" in layer and layer["dash"] not in tuple(DASHES):
            raise ValueError("不支持的线型。")
        for k, lo, hi in (("width", .4, 3), ("cap", 1, 6)):
            if k in layer and (type(layer[k]) not in (int, float) or not lo <= layer[k] <= hi):
                raise ValueError(f"图层 {k} 须在 {lo}–{hi} pt 范围内。")
        if "cap" in layer and not schema[key].get("errors"):
            raise ValueError("此图层没有已归档误差，不能生成误差棒。")
        if layer:
            out.setdefault("series", {})[key] = dict(layer)
    return out


def stroke(cfg, key, index, color, width, dash="-"):
    view = cfg.get("appearance", {})
    layer = view.get("series", {}).get(str(key), {})
    if view.get("palette") == "accessible":
        color = _PALETTE[index % len(_PALETTE)]
    if not cfg["mono"]:
        color = layer.get("color", color)
    else:
        color = "#222"
    return color, layer.get("width", width), DASHES.get(layer.get("dash"), dash), layer.get("cap", 2)


def label(original, cfg, name):
    prefix = cfg.get("appearance", {}).get(name)
    return f"{prefix} · {original}" if prefix else original


def rendering(files):
    """Report observed output, not the filename extension alone."""
    png, svg, pdf = (files["figure." + ext] for ext in ("png", "svg", "pdf"))
    info = {
        "png_pixels": [int.from_bytes(png[i:i + 4], "big") for i in (16, 20)],
        "color": "RGB", "color_management": "unprofiled",
        "svg": "mixed" if b"<image" in svg else "vector",
        "svg_text": "outlines",
        "pdf": "mixed" if re.search(rb"/Subtype\s*/Image\b", pdf) else "vector",
        "pdf_font_embedded": bool(re.search(rb"/FontFile[23]?\b", pdf)),
    }
    if "figure.eps" in files:
        info["eps_transparency"] = False
    return info
