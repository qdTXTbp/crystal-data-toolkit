"""Numerical part of the workspace. Called inside the existing cancellable spectrum worker."""
import json
import math

from . import analysis, preprocessing
from .store import pack

OPTIONS = {
    "preprocess": {"smooth", "window", "baseline", "anchors", "normalize", "degree", "step",
                   "derivative", "spikes", "sigma", "spike_review", "compare"},
    "peaks": {"baseline", "distance", "threshold"},
    "fit": {"max_peaks", "distance", "threshold", "shape", "background", "initial_peaks",
            "share_width", "share_eta"},
}


def checked_options(operation, options, channel, kind, limits, prepared):
    if not isinstance(operation, str) or operation not in OPTIONS:
        raise ValueError("请选择预处理、找峰或分峰拟合。")
    if not isinstance(options, dict) or options.keys() - OPTIONS[operation] - {"channel"}:
        raise ValueError("参数与当前方法不符，请重新检查参数、通道和选区。")
    if "channel" in options and (type(options["channel"]) is not int or options["channel"] != channel):
        raise ValueError("参数与当前通道不一致，请重新读取。")
    for key in ("distance", "threshold", "max_peaks", "degree", "window", "sigma", "step", "derivative"):
        if key in options and (type(options[key]) not in (int, float) or not math.isfinite(options[key])):
            raise ValueError(f"{key} 必须是有限数值。")
    for key in ("baseline", "normalize", "smooth", "spikes", "compare", "background", "shape"):
        if key in options and not isinstance(options[key], str):
            raise ValueError(f"{key} 方法无效。")
    if operation == "preprocess":
        if kind == "xrd":
            raise ValueError("XRD 请在找峰中选择背景或使用专用工具。")
        if options.get("baseline") == "anchors":
            anchors = options.get("anchors")
            if not isinstance(anchors, list) or not 2 <= len(anchors) <= 128:
                raise ValueError("请在选区内设置 2–128 个基线锚点。")
            for pt in anchors:
                if (not isinstance(pt, list) or len(pt) != 2 or
                        any(type(v) not in (int, float) or not math.isfinite(v) for v in pt)
                        or not limits[0] <= pt[0] <= limits[1]):
                    raise ValueError("每个锚点须有选区内的横坐标和有限信号值。")
        elif "anchors" in options and options["anchors"] != []:
            raise ValueError("选择手动基线后才能提交锚点。")
    if operation == "peaks" and prepared and options.get("baseline", "none") != "none":
        raise ValueError("请调整预处理基线，已处理信号不可在找峰时再次扣底。")
    if operation == "fit":
        seeds = options.get("initial_peaks", [])
        fields = {"center", "height", "fwhm", "fixed", "bounds", "shape", "area_ratio"}
        if not isinstance(seeds, list) or len(seeds) > 8 or any(
                not isinstance(v, dict) or v.keys() - fields for v in seeds):
            raise ValueError("初始峰条目或参数无效，最多 8 个。")
    return dict(options, channel=channel)


def run(kind, content, spec):
    """The server selected and verified this interval; no files or database access here."""
    operation = spec["operation"]
    settings = spec["options"]
    xs, ys = json.loads(content)
    channel = settings["channel"]
    prepared = xs, ys, spec["name"], channel
    # Only the flags needed for QC travel to the worker. No acquisition receipts.
    metadata = dict(warnings=spec["warnings"])
    asset = dict(kind=kind, metadata=pack(metadata), sha256=spec["source_sha256"])
    if operation == "preprocess":
        params, data = preprocessing._calculate(asset, settings, prepared)
    else:
        if operation == "fit":
            settings = dict(settings, lo=spec["range"][0], hi=spec["range"][1])
        step = xs[1] - xs[0]
        uniform = all(math.isclose(b - a, step, rel_tol=1e-5) for a, b in zip(xs, xs[1:]))
        if operation == "peaks" and not uniform and settings.get("baseline", "none") != "none":
            raise ValueError("按点窗扣背景需要等间距坐标，请先明确设置重采样步长或使用预处理的端点基线。")
        try:
            params, data = analysis.spectrum_operation(asset, operation, settings, prepared=prepared)
        except analysis.legacy.JwsError as exc:
            raise ValueError(str(exc)) from exc
        if not uniform and not settings.get("initial_peaks"):
            data.setdefault("warnings", []).append(
                "当前采样间距不均，平滑按点数开窗，最小峰距按实际横坐标核对。请复核局部采样和峰形。")
        if operation == "peaks":
            data["normalization"]["method"] = "选区处理强度的最大绝对值"
            data["summary"] = data["summary"].replace("全谱处理", "选区处理")
            warnings = data.setdefault("warnings", [])
            if not data["rows"]:
                warnings.append("选区未检出峰，请核对信号、阈值和峰距。")
            if settings.get("baseline") == "snip" and min(ys) < 0:
                warnings.append("SNIP 估计背景时按零处理负值，扣除时保留原始强度。")
    return pack([params, data]).encode("utf-8")
