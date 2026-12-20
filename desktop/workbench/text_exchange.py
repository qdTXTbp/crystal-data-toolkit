"""Export only mapped signals from one archived text spectrum, in scan order."""
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
from zipfile import ZipFile, ZIP_DEFLATED

from core import curve_import
from . import analysis, jcamp_codec, outputs
from .store import input_record, pack


def export(store, project, asset_id, folder):
    asset = store.asset(project, asset_id)
    proof = input_record(asset)
    meta = json.loads(asset["metadata"])
    info = meta.get("instrument_text")
    if (asset["kind"] not in analysis.AXIS or asset["suffix"] not in analysis.TEXT
            or not (info or asset["suffix"] == ".dpt")):
        raise ValueError("请选择归档的 XYDATA 仪器文本或 DPT 数据点表。")
    if meta.get("large"):
        raise ValueError("此交换包适用于单谱最多 150,000 点。大谱请使用区间导出。")
    curve = analysis.parse_curve(asset["content"], asset.get("mapping"))
    if curve.metadata() != meta.get("quality") or curve.instrument_text != info:
        raise ValueError("原始列、仪器记录或缺失值处理与归档不一致，请核对原件。")
    if info:
        analysis.validate_instrument(info, asset["kind"])
    warnings = list(info["warnings"]) if info else ["DPT 未声明仪器信号类型，未将列名推断为物理单位。"]
    if curve.corrections:
        warnings.append("交换谱含已确认的缺失值处理，请核对清单中的策略和原始行号。")
    dtype = (info or {}).get("data_type") or "SPECTRUM"
    axis = (info or {}).get("axis") or "?"
    stream = BytesIO()
    digests, channels = {}, []
    with ZipFile(stream, "w", compression=ZIP_DEFLATED) as archive:
        def write(name, payload):
            archive.writestr(name, payload)
            digests[name] = sha256(payload).hexdigest()

        for i, col in enumerate(curve.ys):
            name = f"column_{col+1}.jdx"
            signal = analysis.text_signal(meta, i) or "?"
            payload = jcamp_codec.encode(curve.xs, curve.columns[i], title=f"Source column {col+1}",
                                         dtype=dtype, xunits=axis, yunits=signal)
            write(name, payload.encode("utf-8"))
            channels.append(dict(file=name, source_column=col+1, signal=signal, label=curve.header[col]))

        table = StringIO(newline="")
        writer = csv.writer(table)
        writer.writerow(["source_line", "x", *[f"column_{i+1}" for i in curve.ys], "interpolated_columns"])
        changed = {}
        for item in curve.corrections:
            changed.setdefault(item["line"], []).append(str(item["column"]))
        records = curve_import.records(asset["content"])
        if info or any(curve.header):
            next(records)
        lines = (line for line, _ in records if curve.policy != "mask" or line not in changed)
        for n, x, *ys in zip(lines, curve.xs, *curve.columns, strict=True):
            writer.writerow([n, x, *ys, " ".join(changed.get(n, []))])
        write("points.csv", table.getvalue().encode("utf-8-sig"))
        manifest = dict(schema="crystal.text-signals/1", source=proof, channels=channels,
                        order="native", index_base=1, points=len(curve.xs), sha256=digests, warnings=warnings)
        archive.writestr("signals.json", pack(manifest).encode("utf-8"))
    folder.mkdir(parents=True, exist_ok=True)
    path, output = outputs.save_registered(store, project, "text_signals",
        folder / f"Signals_{proof['sha256'][:16]}.zip", [], stream.getvalue())
    return dict(path=str(path), output=output, points=len(curve.xs), channels=len(channels), warnings=warnings)
