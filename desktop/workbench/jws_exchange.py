"""Archive every JWS signal on its native acquisition grid."""
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
import struct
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


def _matches_grid(header, xs):
    if header.get("grid") == "X-Data":
        return sha256(struct.pack(f"<{len(xs)}f", *xs)).hexdigest() == header["x_sha256"]
    return all(x == header["start"] + i * header["step"] for i, x in enumerate(xs))


def reread(store, body):
    """Create a linked reading of the immutable original. Never update historical proofs."""
    from pathlib import PureWindowsPath

    project = body["project"]
    asset = store.asset(project, body["asset"])
    source = input_record(asset)
    meta = json.loads(asset["metadata"])
    if asset["suffix"] != ".jws" or asset["kind"] not in analysis.AXIS or not jws_metadata.needs_review(meta):
        raise ValueError("请选择尚未按原件重读的旧 JWS 记录。")
    if body.get("confirm") is not True or source["sha256"] != body.get("sha256"):
        raise ValueError("请核对旧 JWS 的原件摘要并确认创建独立版本。")
    name = PureWindowsPath(asset["name"]).stem[:150] + f" [重读 {asset['id'][:12]}].jws"
    origin = dict(method="jasco_reread", source=asset["id"], source_sha256=source["sha256"],
                  version=1, previous=meta.get("jws"))
    added = store.import_file(project, name, asset["kind"], asset["content"],
                              conditions=source["conditions"] or None, jws_reading=origin)
    return dict(asset=added["id"], source=asset["id"], sha256=source["sha256"])


def export(store, project, asset_id, folder):
    asset = store.asset(project, asset_id)
    if asset["suffix"] not in analysis.jasco.SUFFIXES or asset["kind"] not in analysis.AXIS:
        raise ValueError("请选择已归档的 JWS 光谱原件。")
    proof = input_record(asset)
    metadata = json.loads(asset["metadata"])
    if jws_metadata.needs_review(metadata):
        raise ValueError("旧 JWS 的轴或信号标记需复核，请先按原件重读。")
    header = jws_metadata.inspect(asset["content"], asset["kind"], analysis.MAX_CHANNELS, analysis.MAX_POINTS, asset["suffix"])
    if "jws" in metadata and header != metadata["jws"]:
        raise ValueError("JWS 通道代码、轴或点数与原归档不一致。")
    # Use the native reader before normalization. Validation may reverse copies for analysis.
    label, xs, channels = instruments.spectrum(asset, None)
    analysis.normalize_series(asset["kind"], label, xs, channels)
    if (len(xs) != header["points"] or len(channels) != len(header["signals"])
            or not _matches_grid(header, xs)
            or metadata.get("points") != len(xs)
            or metadata.get("channels") != [name for name, _ in channels]):
        raise ValueError("JWS 原始网格或通道顺序无法与归档核对。")
    warnings = []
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
    if header.get("grid") == "X-Data":
        manifest.update(grid=header["grid"], x_sha256=header["x_sha256"])
    if "container" in header:
        manifest.update({k: header[k] for k in ("container", "version", "instrument")})
    dtype, unit_x = analysis.jasco.exchange_axis(header["axis_code"])
    stream = BytesIO()
    with ZipFile(stream, "w", compression=ZIP_DEFLATED) as archive:
        manifest["sha256"]["points.csv"] = _points(archive, xs, channels)
        for number, ((_, ys), signal) in enumerate(zip(channels, header["signals"], strict=True), 1):
            name = f"channel_{number}.jdx"
            unit = signal["signal"] or "?"
            data = jcamp_codec.encode(xs, ys, title=f"JWS channel {number}", dtype=dtype,
                                      xunits=unit_x, yunits=unit).encode("utf-8")
            archive.writestr(name, data)
            manifest["channels"].append(dict(number=number, code=signal["code"], signal=unit, file=name))
            manifest["sha256"][name] = sha256(data).hexdigest()
        archive.writestr("signals.json", pack(manifest).encode("utf-8"))
    folder.mkdir(parents=True, exist_ok=True)
    path, output = outputs.save_registered(store, project, "jws_signals",
        folder / f"JWS_{proof['sha256'][:16]}.zip", [], stream.getvalue())
    return dict(path=str(path), output=output, points=len(xs), channels=len(channels), warnings=warnings)
