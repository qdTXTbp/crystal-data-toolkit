"""Export native SPC traces or one OPUS series without resampling or stacking grids."""
import csv
import json
import os
from io import TextIOWrapper
from itertools import count
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from core.output import discard_created
from . import outputs
from .store import input_record, pack

_COLUMNS = ("trace_index", "point_index", "x", "y", "axis", "signal",
            "z", "z_unit", "w", "w_unit", "selected_channel")
_OPUS_FIELDS = ("run", "srt", "ert", "csf")
_CHUNK = 4096


def _safe(value):
    """Escape text only. Preserve negative readings and scientific notation as numbers."""
    if isinstance(value, str):
        prefix = value.lstrip().lstrip("\ufeff").lstrip()
        if prefix.startswith(("=", "+", "-", "@")):
            return "'" + value
    return value


def _selection(meta, traces):
    """Map native trace indices to archived channels, not vice versa."""
    saved = meta.get("spc", {}).get("selected")
    if saved is None:
        # Legacy single spectra are unambiguous. Do not guess a legacy multi-trace selection.
        return ({0: 0}, "legacy_single") if len(traces) == 1 else ({}, "unknown")
    if not isinstance(saved, list):
        raise ValueError("SPC 子谱选择记录格式不正确。")
    channels = {}
    for channel, entry in enumerate(saved):
        index = entry.get("index") if isinstance(entry, dict) else None
        if (type(index) is not int or not 0 <= index < len(traces) or index in channels
                or entry.get("points", traces[index]["points"]) != traces[index]["points"]):
            raise ValueError("SPC 已选子谱与原始序列不一致，请复核归档。")
        channels[index] = channel
    return channels, "archived"


def _write_table(stream, reader, info):
    writer = csv.writer(stream)
    writer.writerow(info["columns"])
    axis, signal = _safe(info["axis"]), _safe(info["signal"])
    for trace in info["traces"]:
        index, n = trace["index"], trace["points"]
        x, y = reader.xy(index)
        if x.shape != (n,) or y.shape != (n,) or x.dtype.kind not in "fiu" or y.dtype.kind not in "fiu":
            raise ValueError(f"子谱 {index} 的原始坐标或强度与点数不一致。")
        context = (axis, signal, *(_safe(trace.get(key)) for key in info["columns"][6:]))
        for start in range(0, n, _CHUNK):
            stop = min(n, start + _CHUNK)
            # Python numeric values avoid truncation by NumPy's array display precision.
            pairs = zip(x[start:stop].tolist(), y[start:stop].tolist(), strict=True)
            writer.writerows((index, i, xv, yv, *context)
                             for i, (xv, yv) in enumerate(pairs, start))
        del x, y


def _write_zip(folder, reader, info, prefix):
    folder.mkdir(parents=True, exist_ok=True)
    stem = prefix + "_" + info["source"]["sha256"][:16]
    for version in count(1):
        path = folder / (stem + ("" if version == 1 else f"_v{version}") + ".zip")
        try:
            handle = path.open("xb")
        except FileExistsError:
            continue
        owner = None
        try:
            with handle:
                owner = os.fstat(handle.fileno())
                with ZipFile(handle, "w", ZIP_DEFLATED, compresslevel=3) as archive:
                    with archive.open("traces.csv", "w", force_zip64=True) as member:
                        with TextIOWrapper(member, encoding="utf-8-sig", newline="") as text:
                            _write_table(text, reader, info)
                    archive.writestr("series.json", pack(info).encode("utf-8"))
        except Exception:
            discard_created(path, owner)
            raise
        return path, owner


def export_series(store, project_id, asset_id, output_dir):
    from .spc import Reader

    asset = store.asset(project_id, asset_id)
    if asset["suffix"].lower() != ".spc":
        raise ValueError("请选择已归档的 SPC 原件。")
    source = input_record(asset)  # Verifies the complete archived byte stream against SHA-256.
    reader = Reader(asset["content"])
    preview = reader.preview()
    channels, selection = spc_channels(asset, source, preview)
    warnings = list(preview["warnings"])
    if selection == "unknown":
        warnings.append("旧版多谱记录缺少已选通道信息。已导出所有子谱，不推断选中关系。")
    return _export(store, project_id, output_dir, reader, source, preview, channels, warnings,
                   prefix="SPC", selection=selection, columns=_COLUMNS, history=preview["history"])


def spc_channels(asset, source, preview):
    traces = preview["traces"]
    if not traces or any(t["index"] != i or t["points"] <= 0 for i, t in enumerate(traces)):
        raise ValueError("SPC 子谱序号或点数不完整。")
    meta = json.loads(asset["metadata"])
    channels, selection = _selection(meta, traces)
    if selection == "archived":
        expected = [traces[i] for i in channels]
        if (not channels or meta["spc"]["selected"] != expected or
                meta["spc"].get("count") != len(traces) or meta["spc"].get("sha256") != source["sha256"] or
                list(channels) != (meta.get("mapping") or {}).get("spc_indices", [0] if len(traces) == 1 else None)):
            raise ValueError("SPC 子谱映射与归档原件不一致。")
    return channels, selection


def _export(store, project_id, output_dir, reader, source, preview, channels, warnings,
            *, prefix, selection, columns, **extra):
    traces = preview["traces"]
    total = sum(t["points"] for t in traces)
    info = dict(schema=f"crystal.{prefix.lower()}-series/1", project=project_id, source=source,
                axis=preview["axis"], signal=preview["signal"], warnings=warnings,
                selection=selection, selected=list(channels), points=total,
                table="traces.csv", columns=list(columns), index_base=0, order="native",
                traces=[dict(t, selected_channel=channels.get(t["index"])) for t in traces],
                **extra)
    path, owner = _write_zip(Path(output_dir), reader, info, prefix)
    key = outputs.register_created(store, project_id, prefix.lower() + "_series", path, [], owner)
    return dict(path=str(path), output=key, traces=len(traces), points=total,
                selected=len(channels) if selection != "unknown" else None, warnings=warnings)


def opus_channels(saved, mapping, block, preview):
    """Verify both physical block identity and ordered frame-to-channel membership."""
    traces = preview["traces"]
    if (not traces or preview["count"] != len(traces)
            or any(t["index"] != i or t["points"] <= 0 for i, t in enumerate(traces))):
        raise ValueError("OPUS 帧序号或点数不完整。")
    if (not isinstance(saved, dict) or not isinstance(mapping, dict)
            or mapping.get("opus_block") != block["id"]
            or any(saved.get(k) != block[k] for k in ("id", "tag", "offset", "parameters"))):
        raise ValueError("OPUS 谱块标识、目录位置或参数与归档不一致。")
    series = saved.get("series")
    indices = mapping.get("opus_indices")
    if (not isinstance(series, dict) or not isinstance(indices, list) or not indices
            or any(type(i) is not int or not 0 <= i < len(traces) for i in indices)
            or len(set(indices)) != len(indices)):
        raise ValueError("OPUS 归档缺少有效的选帧记录。")
    # Normalise tuple-valued fields in the reader to their stored JSON representation.
    expected = json.loads(pack(dict(count=preview["count"], declared=preview["declared"],
                                    store_table=preview["store_table"],
                                    selected=[traces[i] for i in indices])))
    if (any(series.get(key) != value for key, value in expected.items())
            or json.loads(pack(block["series"]["selected"])) != expected["selected"]):
        raise ValueError("OPUS 已选帧或存储分组与原始序列不一致，请复核归档。")
    return {index: channel for channel, index in enumerate(indices)}


def export_opus(store, project_id, asset_id, output_dir):
    """Export all frames of exactly the archived block, including unselected frames."""
    from . import opus

    asset = store.asset(project_id, asset_id)
    if not opus.is_opus(asset["suffix"]):
        raise ValueError("请选择已归档的 OPUS 序列原件。")
    source = input_record(asset)
    reader = opus.series_reader(asset)
    preview = reader.preview()
    channels = opus_channels(source.get("opus"), asset.get("mapping"), reader.block, preview)
    warnings = list(preview["warnings"])
    if history := source["opus"].get("history"):
        if opus.file_history(asset["content"]) != history:
            raise ValueError("OPUS 文件历史与原件不符。")
        warnings.extend(opus.opus_history.warnings(history))
    warnings.append("SRT、ERT 分别为帧的起始和结束时间，单位为秒。保留原始读数，不推断绝对时刻。")
    return _export(store, project_id, output_dir, reader, source, preview, channels, warnings,
                   prefix="OPUS", selection="archived", columns=_COLUMNS + _OPUS_FIELDS,
                   opus_block=reader.block["id"], count=preview["count"],
                   time_units={"srt": "s", "ert": "s"},
                   declared=preview["declared"], store_table=preview["store_table"])
