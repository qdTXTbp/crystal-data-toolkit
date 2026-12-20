"""One immutable file may back several independently selected JCAMP data blocks."""
from hashlib import sha256
import json
import re

from . import jcamp_codec as codec

SUFFIXES = {".jdx", ".dx"}


def _nodes(raw):
    if not raw or len(raw) > 32 * 1024 * 1024:
        raise ValueError("请选择 32 MiB 以内的非空 JCAMP-DX 文件。")
    for encoding in ("utf-8-sig", "gb18030", "latin1"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    return codec.blocks(text)


def _index(nodes, mapping):
    if len(nodes) == 1 and mapping is None:
        return 0
    if not isinstance(mapping, dict) or set(mapping) != {"jcamp_block"}:
        raise ValueError("请选择一个 JCAMP-DX 数据块，不能合并多条谱。")
    key = mapping["jcamp_block"]
    if not isinstance(key, str) or not re.fullmatch("b[1-9][0-9]{0,3}", key) or int(key[1:]) > len(nodes):
        raise ValueError("请选择原件中存在的 JCAMP-DX 谱块。")
    return int(key[1:])-1


def mapping_for(raw, choice):
    nodes = _nodes(raw)
    if choice is None and len(nodes) == 1:
        return None
    if not isinstance(choice, dict) or choice.get("sha256") != sha256(raw).hexdigest():
        raise ValueError("请先预览并选择 JCAMP-DX 谱块。文件改变后须重新预览。")
    mapping = dict(jcamp_block=choice.get("block"))
    _index(nodes, mapping)
    return mapping if len(nodes) > 1 else None


def _summary(node, index):
    meta = node.headers
    return dict(id=f"b{index+1}", title=meta.get("TITLE", "")[:240],
                data_type=meta.get("DATA TYPE", "")[:160], axis=meta.get("XUNITS", "")[:160],
                signal=meta.get("YUNITS", "")[:160], format=node.table, encoding="", points=0,
                first=None, last=None, available=False, reason="", warnings=[])


def _check(info, kind):
    from .analysis import AXIS, validate_axis
    if kind not in AXIS:
        raise ValueError("请选择红外、拉曼、UV–Vis–NIR 或粉末 XRD。")
    if info["format"] == "PEAK TABLE":
        raise ValueError("峰表不是连续采样曲线，请导出 XY 数据或按表格处理。")
    datatype = re.sub(r"[\s_-]", "", info["data_type"].upper())
    for expected, prefixes in (("raman", ("RAMAN",)), ("ir", ("INFRARED", "IRSPECTRUM", "FTIR")),
                               ("uvvis", ("UV", "VISIBLESPECTRUM", "ULTRAVIOLET")),
                               ("xrd", ("XRD", "XRAYDIFFRACTION"))):
        if datatype.startswith(prefixes) and expected != kind:
            raise ValueError("谱块声明的测量技术与所选类型不符。")
    if any(tag in datatype for tag in ("INTERFEROGRAM", "NMR", "MASSSPECTRUM", "CHROMATOGRAM")):
        raise ValueError("此数据类型不能直接用作所选光谱。")
    unit = info["axis"]
    validate_axis(kind, unit, 1)
    key = re.sub(r"[\s_]", "", unit.casefold())
    accepted = {
        "xrd": {"deg", "degrees", "degree", "°", "2theta", "2θ", "2-theta", "2theta(deg)", "2θ(°)", "2theta(degrees)"},
        "uvvis": {"nm", "nanometer", "nanometers", "nanometre", "nanometres", "纳米"},
        "ir": {"1/cm", "cm-1", "cm^-1", "cm⁻¹", "wavenumber", "wavenumbers", "波数"},
    }
    accepted["raman"] = accepted["ir"] | {"ramanshift", "ramanshift(cm-1)", "ramanshift(cm⁻¹)", "拉曼位移"}
    if key and key not in accepted[kind]:
        raise ValueError(f"无法按 {AXIS[kind]} 解释该横轴，请先转换坐标与单位。")


def _decode(node, info, kind):
    from .analysis import MAX_POINTS, normalize_series
    _check(info, kind)
    xs, ys, mode, notes = codec.decode(node, MAX_POINTS)
    if not info["axis"]:
        notes.append("原谱未声明横轴单位，请核对所选技术及坐标。")
    if not info["signal"]:
        notes.append("原谱未声明信号单位，请按原始测量记录核对。")
    info.update(points=len(xs), first=xs[0], last=xs[-1], encoding=mode, warnings=notes)
    arrays = info["axis"], xs, [("JCAMP-DX", ys)]
    normalize_series(kind, *arrays)
    info["available"] = True
    return arrays


def preview(raw, kind):
    nodes = _nodes(raw)
    entries = []
    # Account for invalid as well as valid compressed data in the preview workload.
    remaining = 8_000_000
    for index, node in enumerate(nodes):
        info = _summary(node, index)
        if remaining <= 0:
            raise ValueError("JCAMP-DX 复合预览的解压点数过多，请分组导出。")
        try:
            _decode(node, info, kind)
        except ValueError as exc:
            info["reason"] = str(exc)
        remaining -= info["points"] or 150000
        entries.append(info)
    warnings = ["多谱文件每次仅归档一个数据块，保留完整原件。"] if len(nodes) > 1 else []
    return dict(sha256=sha256(raw).hexdigest(), blocks=entries, warnings=warnings)


def _selected(asset):
    raw = asset["content"]
    nodes = _nodes(raw)
    index = _index(nodes, asset.get("mapping"))
    info = _summary(nodes[index], index)
    info.update(count=len(nodes), sha256=sha256(raw).hexdigest())
    if asset.get("metadata"):
        meta = json.loads(asset["metadata"])
        block = meta.get("jcamp")
        if block and (any(block.get(k) != info[k] for k in ("id", "count", "sha256", "data_type", "axis", "signal"))
                      or meta.get("mapping") != asset.get("mapping")):
            raise ValueError("JCAMP-DX 选块、信号或原件与归档记录不符。")
    if nodes[index].errors:
        raise ValueError(nodes[index].errors[0])
    return nodes[index], info


def fields(asset):
    return _selected(asset)[0].headers


def inspect_selection(asset):
    node, info = _selected(asset)
    arrays = _decode(node, info, asset["kind"])
    if asset.get("metadata"):
        saved = json.loads(asset["metadata"]).get("jcamp")
        if saved and any(saved[k] != info[k] for k in ("first", "last", "points")):
            raise ValueError("JCAMP-DX 归档点数或原始坐标不一致。")
    return info, arrays


def read(asset, curve=None):
    return inspect_selection(asset)[1]


def export_block(store, project, asset_id, folder):
    """Export only the selected data. Never include other blocks or the full original."""
    import csv
    from io import BytesIO, StringIO
    from zipfile import ZIP_DEFLATED, ZipFile
    from . import outputs
    from .store import input_record, pack

    asset = store.asset(project, asset_id)
    if asset["suffix"] not in SUFFIXES:
        raise ValueError("请选择已归档的 JCAMP-DX 原件。")
    proof = input_record(asset)
    info, (_, xs, series) = inspect_selection(asset)
    key = info["id"]
    ys = series[0][1]
    spectrum = codec.encode(xs, ys, title=info["title"] or key, dtype=info["data_type"] or "SPECTRUM",
                            xunits=info["axis"], yunits=info["signal"]).encode("utf-8")
    table = StringIO(newline="")
    writer = csv.writer(table)
    writer.writerow(("point_index", "x", "y"))
    writer.writerows((i, x, y) for i, (x, y) in enumerate(zip(xs, ys, strict=True)))
    payloads = {"spectrum.jdx": spectrum, "points.csv": table.getvalue().encode("utf-8-sig")}
    manifest = dict(schema="crystal.jcamp-block/1", source=proof, selected=info, order="native",
                    index_base=0, sha256={k: sha256(v).hexdigest() for k, v in payloads.items()})
    stream = BytesIO()
    with ZipFile(stream, "w", compression=ZIP_DEFLATED) as archive:
        for name, payload in payloads.items():
            archive.writestr(name, payload)
        archive.writestr("block.json", pack(manifest).encode())
    folder.mkdir(parents=True, exist_ok=True)
    path, output = outputs.save_registered(store, project, "jcamp_block",
        folder / f"JCAMP_{proof['sha256'][:16]}_{key}.zip", [], stream.getvalue())
    return dict(path=str(path), output=output, block=key, points=len(xs), warnings=info["warnings"])
