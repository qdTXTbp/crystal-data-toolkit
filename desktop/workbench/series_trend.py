"""Measure complete instrument frames in acquisition order, independently of display sampling."""
from hashlib import sha256
import math

from . import opus, spc, spc_export, spectral_bands
from .store import input_record, pack

OP = "series_trend"
_METRICS = {"height": "峰高", "area": "有符号积分面积", "position": "峰位", "width": "半高全宽",
            "height_ratio": "峰高比", "area_ratio": "面积比"}
_COORDS = {"frame": "原始帧号", "z": "Z", "srt": "采集起始时间 (s)", "mid": "采集中点时间 (s)"}


def _options(raw):
    if (not isinstance(raw, dict)
            or set(raw) - {"lo", "hi", "polarity", "baseline", "coordinate", "metric", "scope", "reference"}):
        raise ValueError("请核对序列特征窗参数。")
    try:
        p = spectral_bands.settings(raw)
        reference = raw.get("reference")
        if reference is not None:
            if not isinstance(reference, dict) or set(reference) != {"lo", "hi"}:
                raise ValueError("请同时指定参考窗的两个端点。")
            ref = spectral_bands.settings(reference)
            if ref["lo"] < p["hi"] and p["lo"] < ref["hi"]:
                raise ValueError("主窗和参考窗不能重叠，可共用一个端点。")
            p["reference"] = dict(lo=ref["lo"], hi=ref["hi"])
    except OverflowError:
        raise ValueError("窗口坐标超出数值范围。") from None
    for key, choices in (("scope", ("selected", "all")), ("coordinate", _COORDS), ("metric", _METRICS)):
        if not isinstance(raw.get(key), str) or raw[key] not in choices:
            raise ValueError("请选择帧范围、趋势横轴和指标。")
        p[key] = raw[key]
    if p["metric"].endswith("_ratio") and "reference" not in p:
        raise ValueError("比值分析需要独立的参考窗。")
    return p


def _sequence(asset, source):
    if asset["kind"] not in ("ir", "uvvis", "raman"):
        raise ValueError("请选择已归档的红外、拉曼或 UV–Vis–NIR 序列。")
    if asset["suffix"] == ".spc":
        spc.check_kind(asset["content"], asset["kind"])
        reader = spc.Reader(asset["content"])
        preview = reader.preview()
        channels, selection = spc_export.spc_channels(asset, source, preview)
        if selection != "archived":
            raise ValueError("旧版 SPC 未记录选谱关系，请从原件重新选择子谱。")
        return "SPC", "", reader, preview, channels
    if opus.is_opus(asset["suffix"]):
        reader = opus.series_reader(asset)
        preview = reader.preview()
        channels = spc_export.opus_channels(source.get("opus"), asset.get("mapping"), reader.block, preview)
        return "OPUS", reader.block["id"], reader, preview, channels
    raise ValueError("请选择已归档的 SPC 多子谱或 OPUS 序列块。")


def _measure(x, y, p, window, notes, title):
    # Ascending native order. The common band engine interpolates boundaries only.
    try:
        band = spectral_bands.measure(x, y, window["lo"], window["hi"], p["baseline"], p["polarity"])
        if any(v is not None and not math.isfinite(v) for k, v in band.items() if k != "note"):
            raise ValueError("特征值超出范围")
    except (ValueError, ArithmeticError) as exc:
        notes.append(title + ("计算超出数值范围" if isinstance(exc, ArithmeticError) else str(exc)))
        return dict(count=None, height=None, position=None, area=None, width=None)
    if band["note"]:
        notes.append(title + band["note"])
    return {key: band[key] for key in ("count", "height", "position", "area", "width")}


def _coordinate(trace, mode):
    if mode == "frame":
        return trace["index"] + 1
    if mode == "mid":
        return trace["srt"] * .5 + trace["ert"] * .5
    return trace[mode]


def _row(reader, t, channels, p):
    i = t["index"]
    value = _coordinate(t, p["coordinate"])
    row = dict(frame=i + 1, channel=channels[i] + 1 if i in channels else None, run=t.get("run"),
               z=t["z"], z_unit=t["z_unit"], w=t["w"], w_unit=t["w_unit"],
               plane=None if t.get("plane") is None else t["plane"] + 1,
               srt=t.get("srt"), ert=t.get("ert"), coordinate=value)
    notes = []
    if value is None:
        notes.append("横轴坐标缺失")
    x, y = reader.xy(i)
    if x[0] > x[-1]:
        x, y = x[::-1], y[::-1]
    if not (x[1:] > x[:-1]).all():
        raise ValueError(f"第 {i + 1} 帧光谱横轴有重复或无效坐标，请复核原件。")
    # Reuse the identical calculations and scalar types used by quantitative calibration.
    x, y = x.tolist(), y.tolist()
    row.update(_measure(x, y, p, p, notes, "主窗"))
    if "reference" in p:
        ref = _measure(x, y, p, p["reference"], notes, "参考窗")
        row.update({"ref_" + k: v for k, v in ref.items()})
        for key in ("height", "area"):
            denominator = ref[key]
            ratio = spectral_bands.quotient(row[key], denominator) if denominator is not None and denominator > 0 else None
            row[key + "_ratio"] = ratio
            if ratio is None:
                notes.append(_METRICS[key + "_ratio"] + "不可用，请核对响应及参考窗正分母")
    else:
        row.update(ref_count=None, ref_position=None, ref_height=None, ref_width=None, ref_area=None,
                   height_ratio=None, area_ratio=None)
    row.update(segment=None, status=" · ".join(notes) or "正常")
    return row


def _segments(rows, metric, *, time_axis):
    """Never bridge missing frames, skipped runs, W planes or coordinate resets."""
    last = None
    segment = direction = 0
    values = []
    for row in rows:
        x, y = row["coordinate"], row[metric]
        if x is None or y is None:
            last = None
            continue
        values.append(y)
        split = (last is None or row["frame"] != last["frame"] + 1 or row["plane"] != last["plane"]
                 or (row["run"] is not None and row["run"] != last["run"] + 1))
        if not split:
            sign = (x > last["coordinate"]) - (x < last["coordinate"])
            split = sign == 0 or (time_axis and sign < 0) or (direction != 0 and sign != direction)
            direction = sign
        if split:
            segment += 1
            direction = 0
        row["segment"] = segment
        last = row
    return values, segment


def calculate(asset, raw, source):
    p = _options(raw)
    fmt, block, reader, preview, channels = _sequence(asset, source)
    mode, metric = p["coordinate"], p["metric"]
    if fmt != "OPUS" and mode in ("mid", "srt"):
        raise ValueError("起始与中点时间仅适用于 OPUS 序列。")
    frames = [t for t in preview["traces"] if p["scope"] == "all" or t["index"] in channels]
    if len(frames) < 2:
        raise ValueError("趋势分析至少需要两帧，请重选或明确指定全部实存帧。")
    warnings = list(preview["warnings"])
    coord_label = _COORDS[mode]
    if mode == "z":
        unit = frames[0]["z_unit"]
        coord_label = "采集结束时间 (s)" if fmt == "OPUS" else f"Z ({unit or '单位未声明'})"
        if not unit:
            warnings.append("SPC 未标明 Z 单位，请按采集记录解释，不可直接视为秒。")
    if p["scope"] == "all" and len(frames) > len(channels):
        warnings.append(f"包含导入时未选的 {len(frames) - len(channels)} 帧，通道一栏留空。")
    if len({t["grid"] for t in frames}) > 1:
        warnings.append("帧间网格不同。各帧独立测量，请核对分辨率和覆盖范围。")
    if p["baseline"] == "none":
        warnings.append("未扣背景，峰高和面积均含背景。")
    if p["polarity"] == "negative":
        warnings.append("负谷按翻转后的信号测量，不作吸光度换算。")
    rows = [_row(reader, t, channels, p) for t in frames]
    values, segments = _segments(rows, metric, time_axis=fmt == "OPUS" and mode != "frame")
    n, total = len(values), len(rows)
    flagged = sum(r["status"] != "正常" for r in rows)
    if n < total:
        warnings.append(f"有 {total - n} 帧缺少坐标或当前指标，保留原行，不补零、不插值。")
    if n < 2:
        warnings.append("当前横轴与指标不足两个有效点，请复核窗口、极性和坐标后再保存。")
    if segments > 1:
        warnings.append(f"图中共 {segments} 段。跨平面、跳采、缺值、坐标重复或换向处不连线。")
    if values and len({row["coordinate"] for row in rows if row["segment"] is not None}) == 1:
        warnings.append("所有有效帧的横坐标相同，只能对照读数，不表示随时间或位置的变化。")
    if flagged:
        warnings.append(f"{flagged} 帧有测量提示，详见逐帧状态。")
    if metric.endswith("_ratio"):
        warnings.append("比值仅取有效正分母，未设信噪比或定量限。请核对接近零的参考响应。")
    signal = preview["signal"] or source.get("conditions", {}).get("intensity_unit") or "信号单位未声明"
    axis = preview["axis"]
    unit = {"height": signal, "area": f"{signal} · {axis}", "position": axis, "width": axis}.get(metric)
    label = _METRICS[metric] + (f" ({unit})" if unit else "")
    detail = dict(format=fmt, block=block, axis=axis, signal=signal, coordinate_label=coord_label,
                  metric_label=label, metric=metric, scope=p["scope"], coordinate=mode,
                  valid=n, total=total, options=dict(p))
    metrics = {"有效帧数": n, "总帧数": total, "分段数": segments, "提示帧数": flagged}
    if values:
        metrics.update({"最小值": min(values), "最大值": max(values)})
    summary = f"{fmt} {block} · {label}随{coord_label}变化 · {n}/{total} 帧有效".replace("  ·", " ·")
    return p, dict(series_trend=detail, summary=summary, metrics=metrics, warnings=warnings, rows=rows)


def _digest(obj):
    return sha256(pack(obj).encode()).hexdigest()


def review(asset, parent, params, data, source):
    return _digest([OP, asset["project"], asset["id"], parent, source, params, _digest(data)])


def verified(db, project, key):
    record = db.result(project, key)
    if record["operation"] != OP:
        raise ValueError("请选择本样品的序列趋势结果。")
    proof = record["params"]["provenance"]
    data = record["data"]
    source = input_record(db.asset(project, record["asset"]))
    if (proof.get("method") != OP or proof.get("inputs") != [source]
            or proof.get("output_sha256") != _digest(data)
            or data[OP]["options"] != {k: v for k, v in record["params"].items() if k != "provenance"}):
        raise ValueError("趋势参数、结果或输入原件与记录不符。")
    return record


def _table(record):
    from .app import csv_result
    params = record["params"]
    trace = params["provenance"]
    origin = dict(method=OP, source=record["asset"], source_sha256=trace["inputs"][0]["sha256"],
                  result=record["id"], output_sha256=trace["output_sha256"], version=trace["version"],
                  metric=params["metric"], scope=params["scope"])
    return csv_result(record["data"]), origin


def table_columns(db, asset, origin, names):
    record = verified(db, asset["project"], origin["result"])
    payload, expected = _table(record)
    if payload != asset["content"] or expected != origin:
        raise ValueError("逐帧表与原始测量结果不一致，请重新生成。")
    # A general-purpose sheet has no automatic segment breaks. Leave segmented Y
    # unassigned so quick plots cannot silently connect skipped acquisitions.
    roles = dict(coordinate="X", segment="分组", status="备注")
    if record["data"]["metrics"]["分段数"] == 1:
        roles[origin["metric"]] = "Y"
    return dict(header=True, columns=[dict(role=roles.get(name, "普通"), unit="", markers=True)
                                      for name in names])


def _derive(db, project, key):
    payload, origin = _table(verified(db, project, key))
    saved = db.import_file(project, f"序列趋势-{key}.csv", "table", payload, derivation=origin)
    return dict(asset=saved["id"], result=key)


def handle(db, body):
    project, action = body.get("project"), body.get("action")
    if action == "derive":
        return _derive(db, project, body.get("result"))
    asset_id, parent = body.get("asset"), body.get("parent")
    if action == "save":
        return db.calculate(project, asset_id, OP, body.get("options"), parent,
                            review_sha256=body.get("review_sha256"))
    if action != "preview":
        raise ValueError("请选择预览、保存或生成逐帧表。")
    asset = db.asset(project, asset_id)
    if parent and verified(db, project, parent)["asset"] != asset_id:
        raise ValueError("请从同一序列原件重新计算。")
    source = input_record(asset)
    params, data = calculate(asset, body.get("options"), source)
    return dict(data, review_sha256=review(asset, parent, params, data, source))
