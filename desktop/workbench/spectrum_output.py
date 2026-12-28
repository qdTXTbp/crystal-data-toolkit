"""Keep desktop payloads small without using display envelopes for scientific output."""
from .fit_diagnostics import termination_metrics


def _source_points(source):
    for field in ("quality", "jws", "jcamp", "opus"):
        info = source.get(field)
        if not isinstance(info, dict):
            continue
        count = info.get("points")
        if isinstance(count, int):
            return count
    spc = source.get("spc")
    selected = spc.get("selected") if isinstance(spc, dict) else None
    if isinstance(selected, list) and selected and isinstance(selected[0], dict):
        return selected[0].get("points")
    return None


def _legacy_warning(record):
    """Only declare a reduced legacy trace when the matching input count proves it."""
    data, operation = record["data"], record.get("operation")
    if operation not in ("peaks", "baselines", "contrast", "compare") or data.get("prepared_signal"):
        return None
    params = record.get("params", {})
    inputs = params.get("provenance", {}).get("inputs", [])
    for i, curve in enumerate(data.get("series", [])):
        if "native_points" in curve:
            continue
        if operation == "compare":
            # The measured trace may be a deliberate subrange. Never compare its
            # length to the original file. The two simulated traces share N.
            expected = params.get("simulated_points") if i in (1, 2) else None
        else:
            number = curve.get("number") if operation == "contrast" else 1
            if not isinstance(number, int) or not 1 <= number <= len(inputs):
                continue
            expected = (data.get("workspace") or {}).get("points") or _source_points(inputs[number - 1])
        n = len(curve.get("x", []))
        if isinstance(expected, int) and expected > 3000 and 0 < n <= 3000:
            label = curve["number"] if operation == "contrast" else i + 1
            return (f"旧版结果仅保留抽稀曲线（曲线 {label} 为 {n}/{expected} 点）。"
                    "请从原件重算为新版本后再用于正式出版。")
    return None


def _annotated(record):
    data = record["data"]
    if record.get("operation") == "joint_fit" and data.get("termination"):
        metrics = {**termination_metrics(data["termination"]), **data.get("metrics", {})}
        if metrics != data.get("metrics"):
            data = dict(data, metrics=metrics)
            if metrics["收敛"] != "是" and "联合拟合未确认收敛。" not in data.get("warnings", []):
                note = f"旧版联合拟合未确认收敛。{metrics['终止原因']}，请复核参数和不确定度。"
                data = dict(data, warnings=[*data.get("warnings", []), note])
    warning = _legacy_warning(record)
    if warning and warning not in data.get("warnings", []):
        data = dict(data, warnings=[*data.get("warnings", []), warning])
    return data


def desktop_view(record):
    """Only omit the native copy from transient responses, never the saved record."""
    data = _annotated(record)
    if data.get("research"):
        # Display labels belong to this desktop response, never the archived
        # record: an axis title or choice translation must not change its hash.
        from .research import METHODS
        spec = METHODS.get(record.get("operation"))
        if spec:
            record = dict(record, parameter_display={
                f["key"]: {"title": f["title"],
                           **({"choices": f["choices"]} if f["type"] == "choice" else {})}
                for f in spec.fields if f["key"] in record.get("params", {})})
        # The editor rebuilds previews by ID. Keep actual images and voxel arrays
        # in the archived record, never in a JSON list or across the UI bridge.
        data = {k: data[k] for k in ("research", "summary", "axis", "rows", "warnings", "series",
                                     "metrics", "table_groups") if k in data}
    curves = data.get("series") or []
    if any("native" in curve for curve in curves):
        display = [{k: v for k, v in curve.items() if k != "native"} for curve in curves]
        # The XRD inspector reports the measured (or simulated) first profile.
        # A min/max envelope preserves peaks but not the original step size.
        if record.get("operation") in ("simulate", "compare"):
            native = curves[0].get("native")
            x = native.get("x") if isinstance(native, dict) else None
            if isinstance(x, (list, tuple)) and len(x) == curves[0].get("native_points") and len(x) > 1:
                from itertools import pairwise
                low = min(b - a for a, b in pairwise(x))
                high = max(b - a for a, b in pairwise(x))
                if low > 0:
                    display[0]["native_step"] = [low, high]
        data = dict(data, series=display)
    return record if data is record["data"] else dict(record, data=data)


def publication_data(record):
    """A fresh plot view. Never rewrite a result, its provenance, or its table."""
    data = _annotated(record)
    curves = data.get("series") or []
    if not curves:
        return data
    full_grid = False
    restored = []
    for curve in curves:
        if "native_points" not in curve:
            restored.append(curve)
            continue
        native = curve.get("native")
        n = curve["native_points"]
        if (not isinstance(native, dict) or type(n) is not int or n <= len(curve.get("x", []))
                or any(not isinstance(native.get(k), (tuple, list)) or len(native[k]) != n for k in ("x", "y"))):
            raise ValueError("原网格曲线缺失或点数不一致，请从保存的结果重新导出。")
        full_grid = True
        restored.append(dict(curve, x=native["x"], y=native["y"]))
    rows = data.get("rows") or []
    if record.get("operation") == "absorption" and len(restored) == 1 and len(rows) > len(restored[0]["x"]):
        # Absorption has always stored every measured point in its result table.
        full_grid = True
        restored[0] = dict(restored[0], x=[r["x"] for r in rows], y=[r["absorbance"] for r in rows])
    return dict(data, series=restored, _full_spectrum=full_grid, _legacy_envelope=bool(_legacy_warning(record)))


def caption_lines(record):
    data = record["data"]
    if scope := data.get("workspace"):
        lo, hi = scope["range"]
        source = scope["source"]
        unit = scope["output_unit"] or "单位未标明"
        return [f"分析选区 {lo}–{hi} {source['x_unit']}。计算网格 {scope['points']} 点，输出信号 {unit}。"]
    if record.get("operation") == "absorption" and len(data.get("series", [])) == 1:
        n = len(data.get("rows", []))
        if n > len(data["series"][0]["x"]):
            return [f"吸光度曲线由结果表的全部 {n} 点绘制。"]
    curves = data.get("series") or []
    if any("native_points" in c for c in curves):
        counts = "、".join(str(c.get("native_points", len(c["x"]))) for c in curves)
        return [f"出版曲线依次使用各自完整计算网格（点数 {counts}）。工作台预览可抽稀。"]
    return []
