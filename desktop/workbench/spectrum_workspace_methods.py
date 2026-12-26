"""Copy a verified workspace method, never the original result values, onto another scan."""
import numpy as np

from . import preprocessing
from .spectrum_workspace_source import ALGORITHM, digest, window
from .spectrum_workspace_view import restore


def recipe(db, origin, *, batch=False):
    if (not isinstance(origin, dict) or set(origin) != {"project", "result"} or
            not all(isinstance(v, str) and v for v in origin.values())):
        raise ValueError("复用方法需要明确指定来源项目和结果版本。")
    record = db.result(origin["project"], origin["result"])
    asset = db.asset(record["project"], record["asset"])
    result = restore(db, asset, record)
    identity = result["source"]
    if result["read_only"] or record["params"].get("reviewed_peaks"):
        raise ValueError("该历史记录缺少完整处理链或含人工复核峰表，请核实原件后重新预览。")
    method = dict(origin=origin, version=result["version"], output_sha256=result["output_sha256"],
                  source_asset=asset["id"], source_sha256=asset["sha256"], channel=identity["channel"],
                  channel_name=identity["channel_name"], channels=len(result["channels"]),
                  kind=identity["kind"], axis=identity["axis"], x_unit=identity["x_unit"],
                  y_unit=identity["raw_unit"], signal=identity["signal"], direction=identity["direction"],
                  algorithm=ALGORITHM, engine=identity["engine"], operation=result["operation"],
                  range=result["range"], options=result["options"])
    if identity["parent"]:
        parent = restore(db, asset, db.result(record["project"], identity["parent"]))
        if parent["source"]["parent"] or result["operation"] == "preprocess" or parent["read_only"]:
            raise ValueError("请逐段核对多层预处理，不能省略中间版本直接套用。")
        method["preparation"] = dict(range=parent["range"], options=parent["options"])
        method["parent_sha256"] = parent["output_sha256"]
    for node in (method, method.get("preparation", {})):
        options = node.get("options", {})
        if options.get("spike_review"):
            raise ValueError("人工修复的尖峰只适用于原谱，不能自动复制到其他测次。")
        if batch and options.get("anchors"):
            raise ValueError("手动基线锚点需要逐谱确认，请在光谱工作区单独复用并核对。")
    return method


def _interval(xs, operation, limits):
    minimum = {"fit": 10, "peaks": 11, "preprocess": 3}[operation]
    a, b = window(xs, limits, minimum)
    if b - a > (5000 if operation == "fit" else 150000):
        raise ValueError("目标采样过密，已超出该方法允许的选区点数。")
    return xs[a:b]


def check_target(scan, method):
    target = scan.source
    if target["parent"]:
        raise ValueError("复用完整方法时，请选择原件，以免重复预处理。")
    if any(target[k] != method[k] for k in ("algorithm", "engine", "kind", "axis", "x_unit")):
        raise ValueError("来源方法的算法、测量技术或横轴单位与目标原件不一致。")
    if target["channel"] != method["channel"]:
        raise ValueError("请先切换到与来源方法对应的同一测量通道。")
    same = method["source_asset"] == target["asset"] and method["source_sha256"] == target["sha256"]
    if (target["y_unit"] != method["y_unit"] or target["signal"] != method["signal"]
            or not same and not target["y_unit"]):
        raise ValueError("两份原件的信号类型或强度单位未知或不一致，请先核对单位。")
    if max(len(scan.channels), method["channels"]) > 1 and target["channel_name"] != method["channel_name"]:
        raise ValueError("多通道光谱的通道名称或选择顺序与方法来源不一致。")
    warnings = []
    if target["direction"] != method["direction"]:
        warnings.append("原始扫描方向不同，本次按相同物理坐标升序选择，未改变采样位置。")
    if target["channel_name"] != method["channel_name"]:
        warnings.append(f"请核对单通道标签：{method['channel_name']} → {target['channel_name']}。")
    xs = scan.x
    preparation = method.get("preparation")
    for stage in ([preparation, method] if preparation else [method]):
        operation = stage.get("operation", "preprocess")
        options = stage["options"]
        xs = _interval(xs, operation, stage["range"])
        if operation == "preprocess":
            xs = preprocessing.grid_for(np.asarray(xs, dtype=float), options.get("step", 0)).tolist()
            if options.get("anchors"):
                anchors = options["anchors"]
                if anchors[0][0] > xs[0] or anchors[-1][0] < xs[-1]:
                    raise ValueError("原方法的基线锚点不能覆盖目标测量网格，请重新设置。")
                warnings.append("方法包含手动基线锚点，横坐标和信号值均按原值带入，请逐点确认。")
            smooth = options.get("smooth", "none")
            if smooth not in ("none", "haar") and len(xs) < options["window"]:
                raise ValueError("目标选区点数不足以使用原平滑窗口。")
    return warnings


def describe(db, scan, origin):
    method = recipe(db, origin)
    warnings = check_target(scan, method)
    options = {k: method[k] for k in ("origin", "operation", "options", "range", "preparation") if k in method}
    lo, hi = method["range"]
    name = {"preprocess": "预处理", "peaks": "找峰", "fit": "分峰拟合"}[method["operation"]]
    label = ("预处理 → " if "preparation" in method else "") + name
    return dict(options, source=scan.source, method_sha256=digest([scan.source, method]),
                summary=f"v{method['version']} · {label} · {lo:g}–{hi:g} {method['x_unit']} · "
                        f"通道 {method['channel']+1} · {method['y_unit'] or '信号单位未注明'}",
                warnings=warnings, origin_sha256=method["output_sha256"])


def display_options(method):
    """Lead with scope in the existing batch preview, even when the panel truncates long methods."""
    options = dict(range=method["range"], x_unit=method["x_unit"], y_unit=method["y_unit"],
                   channel=method["channel"])
    if "preparation" in method:
        options["preparation"] = method["preparation"]
    if method["operation"] == "fit":
        options["lo"], options["hi"] = method["range"]
    return {**options, **method["options"]}
