"""Stable, full-precision desktop traces derived from native records, not display envelopes."""
import math

from . import preprocessing, spectrum_output
from .spectrum_workspace_engine import OPTIONS
from .spectrum_workspace_source import ALGORITHM, digest, frozen, processed_unit, read_scan, verify


def line(role, label, xs, ys, unit):
    if len(xs) != len(ys) or not xs:
        raise ValueError("归档曲线的横纵坐标数量不一致。")
    return dict(role=role, label=label, x=xs, y=ys, unit=unit)


def raw_view(scan):
    identity = scan.source
    unit = identity["y_unit"]
    name = f"预处理 v{identity['parent_version']}" if scan.parent else identity["channel_name"]
    return dict(source=identity, channels=scan.channels, range=[scan.x[0], scan.x[-1]], points=len(scan.x),
                input_unit=unit, series=[line("input", name, scan.x, scan.y, unit)],
                summary=f"{name} · {len(scan.x):,} 点", warnings=scan.warnings)


def options_for(operation, params):
    return {k: v for k, v in params.items() if k in OPTIONS[operation]}


def _fit_base(xs, model):
    if "decay" in model:
        return [model["amplitude"] * math.exp(-model["decay"] * (v - model["origin"])) for v in xs]
    c0, c1 = model.get("c0", 0) or 0, model.get("c1", 0) or 0
    return [c0 + c1 * v for v in xs]


def _curves(operation, data, unit, output_unit):
    source = "预处理谱" if data.get("prepared_signal") else "原始谱"
    if operation == "preprocess":
        rows = data["rows"]
        x = [v["x"] for v in rows]
        columns = [("input", "输入谱", "grid_raw", unit), ("processed", "处理谱", "processed", output_unit),
                   ("baseline", "基线", "background", unit), ("difference", "输入 − 校正", "removed", unit)]
        if "alternative" in rows[0]:
            columns.append(("alternative", "对照谱", "alternative", output_unit))
        return [line(role, title, x, [v[key] for v in rows], u) for role, title, key, u in columns]
    curves = data["series"]
    native = [v.get("native", v) for v in curves]
    x, y = native[0]["x"], native[0]["y"]
    if operation == "peaks" and data.get("_legacy_envelope"):
        lines = [line("input", source, x, y, unit)]
        if len(native) > 1:
            lines.append(line("processed", "扣背景后", native[1]["x"], native[1]["y"], unit))
        return lines
    if any(c["x"] != x for c in native[1:]):
        raise ValueError("已存结果各条曲线不在同一采样网格，无法对照。")
    lines = [line("input", source, x, y, unit)]
    if operation == "peaks":
        if len(native) > 1:
            corrected = native[1]["y"]
            lines.append(line("processed", "扣背景后", x, corrected, unit))
            lines.append(line("baseline", "基线", x, [a - b for a, b in zip(y, corrected, strict=True)], unit))
        return lines
    model = native[1]["y"]
    lines.append(line("fit", "总拟合", x, model, unit))
    lines.append(line("baseline", "拟合背景", x, _fit_base(x, data["background"]), unit))
    for index, component in enumerate(native[2:], 1):
        lines.append(line("component", f"分量 {index}", x, component["y"], unit))
    if data["residual"]["x"] != x:
        raise ValueError("拟合残差网格与原信号不一致。")
    lines.append(line("residual", "残差", x, data["residual"]["y"], unit))
    return lines


def view(scan, operation, limits, params, data, *, input_unit=None):
    unit = scan.source["y_unit"] if input_unit is None else input_unit
    out = processed_unit(scan.source, params) if operation == "preprocess" else unit
    curves = _curves(operation, data, unit, out)
    points = len(curves[0]["x"])
    result = dict(source=scan.source, channels=scan.channels, operation=operation, range=limits, points=points,
                  input_unit=unit, output_unit=out, options=options_for(operation, params),
                  rows=[] if operation == "preprocess" else data["rows"], series=curves,
                  metrics=data.get("metrics", {}), fit_diagnostics=data.get("fit_diagnostics", {}),
                  boundary=data.get("boundary", []), summary=data["summary"],
                  warnings=list(dict.fromkeys([*scan.warnings, *data.get("warnings", [])])))
    if operation == "preprocess":
        prep = data["preprocessing"]
        result.update(source_points=prep["source_points"], scales=prep["scales"],
                      spikes=prep["spikes"][:100], spike_count=len(prep["spikes"]))
    if operation == "fit":
        result.update(termination=data["termination"], background=data["background"])
    return result


def restore(db, asset, record):
    params, data = record["params"], record["data"]
    operation = record["operation"]
    scan = read_scan(db, asset, params.get("channel", 0))
    verify(record, asset, scan.proof)
    trace = params["provenance"]
    scope = params.get("workspace")
    read_only, envelope = False, False
    warnings = []
    if scope:
        identity = scope["source"]
        if identity["parent"]:
            scan = frozen(db, scan, identity["parent"])
        if identity["algorithm"] != ALGORITHM or identity["engine"] != scan.source["engine"]:
            warnings.append("当前引擎或算法与原记录不同，已读取冻结结果。请重新选择来源后再预览。")
            read_only = True
            scan.source = dict(scan.source, algorithm=identity["algorithm"], engine=identity["engine"])
        scan.check(identity)
        limits, unit = scope["range"], identity["y_unit"]
    else:
        # A v5.1 result can have an immediate frozen parent, a whole-scan inline
        # preparation, or just an unprocessed scan. Never substitute raw Y for a draft.
        if trace.get("parent_method") == "preprocess" and trace.get("parent") and operation != "preprocess":
            scan = frozen(db, scan, trace["parent"])
            if trace.get("parent_version") != scan.source["parent_version"]:
                raise ValueError("历史记录的预处理父版本已变化。")
        unit = scan.source["y_unit"]
        if operation != "preprocess" and not scan.parent and (params.get("preparation") or data.get("prepared_signal")):
            read_only = True
            warnings.append("旧记录未单独归档预处理父版本，保留原有结果；请先核实预处理方法。")
            unit = processed_unit(scan.source, params.get("preparation", {}))
        if operation == "fit":
            limits = [params["lo"], params["hi"]]
        elif operation == "preprocess":
            limits = [scan.x[0], scan.x[-1]]
        else:
            native = data["series"][0].get("native", data["series"][0])
            limits = [native["x"][0], native["x"][-1]]
            expected = scan.x
            if data.get("prepared_signal") and not scan.parent:
                step = params.get("preparation", {}).get("step")
                if step:
                    import numpy as np
                    # Recover only the expected X grid, never regenerate a Y measurement.
                    expected = preprocessing.grid_for(np.asarray(scan.x, dtype=float), step).tolist()
            envelope = any(curve.get("native", curve)["x"] != expected for curve in data["series"])
            if envelope:
                read_only = True
                warnings.append("旧版仅存抽稀曲线，禁止按完整数据导出；请重新从原件计算。")
        warnings.append("旧版记录按其已存网格和参数读取，未重新执行任何算法。")
        if envelope:
            data = dict(spectrum_output.desktop_view(record)["data"], _legacy_envelope=True)
    result = view(scan, operation, limits, params, data, input_unit=unit)
    if scope and (scope["points"] != result["points"] or scope["output_unit"] != result["output_unit"]):
        raise ValueError("归档点数或单位与冻结结果不符。")
    if scope and scope.get("method"):
        result["method"] = {k: scope["method"][k] for k in ("project", "result", "method_sha256")}
    if read_only:
        # Prevent replay as an ordinary raw signal even in an older client.
        result["source"] = dict(result["source"], frozen_result=record["id"])
    # The reviewed inputs include channel, bounds and a full frozen preparation. UI options
    # are a safe subset of these parameters, so their digest must have a distinct name.
    params_sha = scope["params_sha256"] if scope else digest({k: v for k, v in params.items() if k != "provenance"})
    result.update(params_sha256=params_sha, options_sha256=digest(result["options"]))
    result.update(result=record["id"], version=trace["version"], output_sha256=trace["output_sha256"],
                  legacy=not bool(scope), read_only=read_only, exportable=not envelope,
                  warnings=list(dict.fromkeys(result["warnings"] + warnings)))
    return result
