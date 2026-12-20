"""Read explicitly selected spectra and series from immutable OPUS bytes."""
from . import opus_series, opus_history
from collections import defaultdict
import hashlib
import math
import re
import struct

SUFFIXES = {".opus", ".0", ".1", ".0000"}
_SIGNALS = {
    4: ("吸光度", "ABSORBANCE"),
    5: ("透过率（需核实量纲）", "TRANSMITTANCE"),
    10: ("拉曼强度", "RAMAN"),
    12: ("反射率", "REFLECTANCE"),
}
_TYPES = {b"NPT": 0, b"DPF": 0, b"FXV": 1, b"LXV": 1, b"CSF": 1, b"DXU": 3}


def is_opus(suffix):
    return re.fullmatch(r"\.(?:opus|[0-9]{1,6})", suffix.lower()) is not None


def _directory(raw):
    if len(raw) < 24 or raw[:4] != b"\n\n\xfe\xfe":
        raise ValueError("文件头与 Bruker OPUS 不符，请检查原件。")
    version, ptr, capacity, count = struct.unpack_from("<dIII", raw, 4)
    if (not math.isfinite(version) or version <= 0 or not 1 <= count <= capacity <= 8192
            or ptr < 24 or ptr + capacity * 12 > len(raw)):
        raise ValueError("OPUS 目录长度或位置异常。")
    table = [struct.unpack_from("<III", raw, ptr + 12*i) for i in range(count)]
    spans = [(ptr, ptr + capacity*12)]
    for tag, words, offset in table:
        end = offset + words*4
        if tag == 13312 and offset == ptr and words == 3*capacity:
            continue
        if not words or offset < 24 or end > len(raw):
            raise ValueError("OPUS 数据块越界或不完整。")
        spans.append((offset, end))
    spans.sort()
    if any(b[0] < a[1] for a, b in zip(spans, spans[1:])):
        raise ValueError("OPUS 数据块重叠，无法安全读取。")
    return version, table


def _parameters(raw, entry, types=_TYPES, required=True):
    _, words, pos = entry
    end = pos + 4*words
    values = {}
    for _ in range(512):
        if pos + 8 > end:
            break
        key, dtype, size = struct.unpack_from("<3sxHH", raw, pos)
        pos += 8
        if key == b"END":
            if size or (required and len(values) != len(types)):
                raise ValueError("OPUS 缺少点数、数据类型、比例或坐标参数。")
            return values
        stop = pos + size*2
        if stop > end:
            raise ValueError("OPUS 参数超出数据状态块。")
        if key in types:
            name = key.decode("ascii")
            if name in values or dtype != types[key]:
                raise ValueError(f"OPUS {name} 重复或类型不符。")
            if dtype == 3 and 1 <= size <= 16:
                value = raw[pos:stop].rstrip(b"\x00").decode("ascii", "replace")
            elif (dtype, size) in ((0, 2), (1, 4)):
                value = struct.unpack_from("<i" if dtype == 0 else "<d", raw, pos)[0]
                if not math.isfinite(value):
                    raise ValueError(f"OPUS {name} 不是有限数。")
            else:
                raise ValueError(f"OPUS {name} 宽度错误。")
            values[name] = value
        pos = stop
    raise ValueError("OPUS 参数过多或缺少 END。")


def _settings(raw, by_tag, source, family):
    """Keep sample/reference method codes separate. Skip free text and operator fields."""
    settings = {}
    for name, flag, scans in (("sample", 0, b"NSS"), ("reference", 8, b"NSR")):
        if (source == 2 and not flag) or (source == 1 and flag):
            continue
        record = {}
        for tag, types in ((48, {scans: 0, b"RES": 1}), (64, {b"APF": 3, b"ZFF": 3})):
            entries = by_tag.get(family | tag | flag, ())
            if len(entries) != 1:
                continue
            try:
                fields = _parameters(raw, entries[0], types, required=False)
            except ValueError:
                continue  # Optional instrument settings are never used to scale spectra.
            for key, value in fields.items():
                if (isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.+-]{1,16}", value)
                        or isinstance(value, (float, int)) and value > 0):
                    record[key] = value
        if record:
            settings[name] = record
    return settings


def _blocks(raw, kind, target=None):
    if kind not in ("ir", "uvvis", "raman"):
        raise ValueError("OPUS 请选择红外、拉曼或 UV–Vis–NIR。")
    version, table = _directory(raw)
    by_tag = defaultdict(list)
    for entry in table:
        by_tag[entry[0]].append(entry)
    for index, (tag, words, offset) in enumerate(table):
        if target is not None and target != f"b{index}":
            continue
        code, source = tag >> 10 & 127, tag >> 2 & 3
        if tag >> 4 & 63 or not code or code == 13:
            continue
        label, signal = _SIGNALS.get(code, ({2: "干涉图", 3: "相位"}.get(code, f"数据类型 {code}"), ""))
        if code == 1 and source in (1, 2):
            label = "样品单通道" if source == 1 else "参考单通道"
            signal = "SINGLE BEAM"
        block = dict(id=f"b{index}", label=label, unit=signal, points=0, start=None, end=None,
                     axis="", available=False, reason="", version=version, tag=tag, offset=offset)
        reader = None
        try:
            # Preserve the full tag for matching. Some assembled files set extra high flags.
            series = (tag >> 19 & 7) == 2
            if (tag & 3 != 3 or tag >> 17 & 3 or (tag >> 19 & 7) not in (0, 2)
                    or tag & 0xffc00000 not in (0, 0x40000000, 0x40400000)):
                raise ValueError("暂不展开复数、导数或其他特殊编码的数据块。")
            if not signal or (code in (4, 5, 12) and source != 3):
                raise ValueError("此块不能作为强度谱导入。")
            if len(by_tag[tag]) != 1 or len(by_tag[tag | 16]) != 1:
                raise ValueError("光谱与状态块无法唯一配对。")
            p = _parameters(raw, by_tag[tag | 16][0])
            n, x0, x1 = p["NPT"], p["FXV"], p["LXV"]
            if not 3 <= n <= min(words, 150000) or p["CSF"] <= 0 or p["DPF"] not in (1, 2):
                raise ValueError("点数、强度比例或编码不受支持。")
            if min(x0, x1) < 0 or x0 == x1:
                raise ValueError("坐标端点需非负且不相同。")
            block.update(points=n, start=x0, end=x1, parameters=p, axis=p["DXU"])
            if (kind == "raman") != (code == 10):
                raise ValueError("拉曼谱类型与所选技术不一致。")
            if kind == "uvvis":
                if p["DXU"] != "NM" or min(x0, x1) <= 0:
                    raise ValueError("UV–Vis–NIR 需要明确的正波长（NM）。")
                block["axis"] = "nm"
            elif p["DXU"] == "WN":
                block["axis"] = "Raman shift (cm⁻¹)" if code == 10 else "cm⁻¹"
            else:
                raise ValueError("要求明确的波数单位 WN。")
            block["settings"] = _settings(raw, by_tag, source, tag & 0xff800000)
            if series:
                reader = opus_series.Series(raw, block, words * 4, kind)
                block["series"] = reader.preview()
            block["available"] = True
        except ValueError as exc:
            block["reason"] = str(exc)
        yield block, reader


def preview(raw, kind):
    blocks = [block for block, _ in _blocks(raw, kind)]
    if not blocks:
        raise ValueError("未找到可识别的 OPUS 光谱数据块。")
    warnings = ["仅导入所选谱块，保留完整原件。不同谱块的横轴可能不同。"]
    if any(b["unit"] in ("TRANSMITTANCE", "REFLECTANCE") for b in blocks):
        warnings.append("请核实透过率或反射率采用百分数还是比例，导入保留原值。")
    result = dict(sha256=hashlib.sha256(raw).hexdigest(), blocks=blocks, warnings=warnings)
    history = file_history(raw)
    if history:
        result["history"] = history
        warnings.extend(opus_history.warnings(history))
    return result


def file_history(raw):
    return opus_history.extract(raw, _directory(raw)[1])


def mapping_for(choice):
    mapping = {"opus_block": choice.get("block")}
    if "indices" in choice:
        mapping["opus_indices"] = choice["indices"]
    return mapping


def _open(asset):
    mapping = asset.get("mapping")
    if (not isinstance(mapping, dict) or not isinstance(mapping.get("opus_block"), str)
            or set(mapping) - {"opus_block", "opus_indices"}):
        raise ValueError("请先预览并选择一个 OPUS 光谱块。")
    for block, reader in _blocks(asset["content"], asset["kind"], mapping["opus_block"]):
        if not block["available"]:
            raise ValueError(block["reason"])
        if reader is not None:
            reader.select(mapping.get("opus_indices"))
        elif "opus_indices" in mapping:
            raise ValueError("一维 OPUS 谱块不支持按序列帧选取。")
        return block, reader
    raise ValueError("所选 OPUS 谱块不存在，请重新预览。")


def selected(asset):
    return _open(asset)[0]


def series_reader(asset):
    reader = _open(asset)[1]
    if reader is None:
        raise ValueError("请先选择一个 OPUS 序列块。")
    return reader


def read(asset, curve=None):
    return inspect_selection(asset)[1]


def inspect_selection(asset):
    block, reader = _open(asset)
    if reader is not None:
        return block, reader.channels()
    p = block["parameters"]
    n, x0, x1 = p["NPT"], p["FXV"], p["LXV"]
    fmt = "f" if p["DPF"] == 1 else "i"
    values = struct.unpack_from(f"<{n}{fmt}", asset["content"], block["offset"])
    # Allocation may include padding. CSF applies only to the first NPT values.
    ys = [y * p["CSF"] for y in values]
    xs = [x0 + (x1 - x0) * (i / (n - 1)) for i in range(n)]
    xs[-1] = x1
    return block, (block["axis"], xs, [(block["label"], ys)])
