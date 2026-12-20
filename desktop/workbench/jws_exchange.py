"""Archive every JWS signal on its native acquisition grid."""
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
from zipfile import ZIP_DEFLATED, ZipFile

from . import analysis, instruments, jcamp_codec, jws_metadata, outputs
from .store import input_record, pack


def _points(archive, xs, channels):
    digest = sha256()
    page = StringIO(newline="")
    writer = csv.writer(page)
    writer.writerow(["point_index", "x", *(f"channel_{i+1}" for i in range(len(channels)))])
    with archive.open("points.csv", "w") as file:
        for index, values in enumerate(zip(xs, *[ys for _, ys in channels], strict=True), 1):
            writer.writerow((index, *values))
            if index % 2048 == 0 or index == len(xs):
                chunk = page.getvalue().encode("utf-8-sig" if index <= 2048 else "utf-8")
                file.write(chunk)
                digest.update(chunk)
                page.seek(0)
                page.truncate()
    return digest.hexdigest()


def export(store, project, asset_id, folder):
    asset = store.asset(project, asset_id)
    if asset["suffix"] != ".jws" or asset["kind"] not in analysis.AXIS:
        raise ValueError("请选择已归档的 JWS 光谱原件。")
    proof = input_record(asset)
    metadata = json.loads(asset["metadata"])
    header = jws_metadata.inspect(asset["content"], asset["kind"], analysis.MAX_CHANNELS, analysis.MAX_POINTS)
    if "jws" in metadata and header != metadata["jws"]:
        raise ValueError("JWS 通道代码、轴或点数与原归档不一致。")
    # Use the native reader before normalization. Validation may reverse copies for analysis.
    label, xs, channels = instruments.spectrum(asset, None)
    analysis.normalize_series(asset["kind"], label, xs, channels)
    if (len(xs) != header["points"] or len(channels) != len(header["signals"])
            or any(x != header["start"] + i * header["step"] for i, x in enumerate(xs))
            or metadata.get("points") != len(xs)
            or metadata.get("channels") != [name for name, _ in channels]):
        raise ValueError("JWS 原始网格或通道顺序无法与归档核对。")
    warnings = []
    if "jws" not in metadata:
        warnings.append("旧归档未保存通道代码，已从原始文件重新读取。")
    if header["derived_step"]:
        warnings.append("原始步长缺失或为零，已用首末坐标和点数恢复。")
    if not header["axis"]:
        warnings.append("原件横轴代码未知，交换文件不推断单位。")
    unknown = [str(i) for i, row in enumerate(header["signals"], 1) if not row["signal"]]
    if unknown:
        warnings.append("信号代码未知或未记录，保留读数并标为 ? · 通道 " + "、".join(unknown))
    manifest = dict(schema="crystal.jws-signals/1", source=proof, order="native", index_base=1,
                    points=len(xs), channels=[], axis=header["axis"] or "?", axis_code=header["axis_code"],
                    start=xs[0], end=xs[-1], step=header["step"], derived_step=header["derived_step"],
                    warnings=warnings, sha256={})
    stream = BytesIO()
    with ZipFile(stream, "w", compression=ZIP_DEFLATED) as archive:
        manifest["sha256"]["points.csv"] = _points(archive, xs, channels)
        for number, ((_, ys), signal) in enumerate(zip(channels, header["signals"], strict=True), 1):
            name = f"channel_{number}.jdx"
            unit = signal["signal"] or "?"
            data = jcamp_codec.encode(xs, ys, title=f"JWS channel {number}", dtype="SPECTRUM",
                                      xunits=manifest["axis"], yunits=unit).encode("utf-8")
            archive.writestr(name, data)
            manifest["channels"].append(dict(number=number, code=signal["code"], signal=unit, file=name))
            manifest["sha256"][name] = sha256(data).hexdigest()
        archive.writestr("signals.json", pack(manifest).encode("utf-8"))
    folder.mkdir(parents=True, exist_ok=True)
    path, output = outputs.save_registered(store, project, "jws_signals",
        folder / f"JWS_{proof['sha256'][:16]}.zip", [], stream.getvalue())
    return dict(path=str(path), output=output, points=len(xs), channels=len(channels), warnings=warnings)
