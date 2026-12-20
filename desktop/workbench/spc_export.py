"""Export every native SPC trace without normalising, resampling or stacking grids."""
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
    writer.writerow(_COLUMNS)
    axis, signal = _safe(info["axis"]), _safe(info["signal"])
    for trace in info["traces"]:
        index, n = trace["index"], trace["points"]
        x, y = reader.xy(index)
        if x.shape != (n,) or y.shape != (n,) or x.dtype.kind not in "fiu" or y.dtype.kind not in "fiu":
            raise ValueError(f"SPC 子谱 {index} 的原始坐标或强度与点数不一致。")
        context = (axis, signal, *(_safe(trace.get(key)) for key in ("z", "z_unit", "w", "w_unit")),
                   trace["selected_channel"])
        for start in range(0, n, _CHUNK):
            stop = min(n, start + _CHUNK)
            # Python numeric values avoid truncation by NumPy's array display precision.
            pairs = zip(x[start:stop].tolist(), y[start:stop].tolist(), strict=True)
            writer.writerows((index, i, xv, yv, *context)
                             for i, (xv, yv) in enumerate(pairs, start))
        del x, y


def _write_zip(folder, reader, info):
    folder.mkdir(parents=True, exist_ok=True)
    stem = "SPC_" + info["source"]["sha256"][:16]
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
    traces = preview["traces"]
    if not traces or any(t["index"] != i or t["points"] <= 0 for i, t in enumerate(traces)):
        raise ValueError("SPC 子谱序号或点数不完整。")
    meta = json.loads(asset["metadata"])
    channels, selection = _selection(meta, traces)
    if selection == "archived":
        expected = [traces[i] for i in channels]
        if (not channels or meta["spc"]["selected"] != expected or
                meta["spc"]["sha256"] != source["sha256"] or
                list(channels) != (meta.get("mapping") or {}).get("spc_indices", [0])):
            raise ValueError("SPC 子谱映射与归档原件不一致。")
    warnings = list(preview["warnings"])
    if selection == "unknown":
        warnings.append("旧版多谱记录缺少已选通道信息。已导出所有子谱，不推断选中关系。")
    total = sum(t["points"] for t in traces)
    info = dict(schema="crystal.spc-series/1", project=project_id, source=source,
                axis=preview["axis"], signal=preview["signal"], history=preview["history"],
                warnings=warnings, selection=selection, selected=list(channels),
                points=total, table="traces.csv", columns=list(_COLUMNS),
                index_base=0, order="native",
                traces=[dict(t, selected_channel=channels.get(t["index"])) for t in traces])
    path, owner = _write_zip(Path(output_dir), reader, info)
    key = outputs.register_created(store, project_id, "spc_series", path, [], owner)
    return dict(path=str(path), output=key, traces=len(traces), points=total,
                selected=len(channels) if selection != "unknown" else None, warnings=warnings)
