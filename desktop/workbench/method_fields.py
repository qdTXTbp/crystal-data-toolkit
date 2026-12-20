"""Bounded method records. Parse public exchange fields only, never execute a method."""
import csv
from io import BytesIO, StringIO
from itertools import islice
import json
import math
import re
import unicodedata
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

OPAQUE = {".xpm", ".q1", ".q2", ".jwm", ".jwp"}
EXCHANGE = {".json", ".csv", ".tsv", ".txt", ".xml", ".xlsx"}
_LIMIT = 500
_ALIASES = {
    "section": ("section", "group", "category", "分区", "分组", "类别"),
    "parameter": ("parameter", "name", "key", "field", "参数", "名称", "参数名", "项目"),
    "value": ("value", "result", "setting", "值", "取值", "数值", "结果", "参数值"),
    "unit": ("unit", "units", "单位"),
}


def _text(value, limit=512):
    if value is None:
        return ""
    if not isinstance(value, (bool, int, float, str)) or isinstance(value, float) and not math.isfinite(value):
        raise ValueError("参数值必须为单个有限数、布尔值或文本。")
    text = str(value).strip()
    if len(text) > limit or any(ord(c) < 32 for c in text):
        raise ValueError(f"字段过长或含控制符，最多 {limit} 字符。")
    return text


def _normalize(key):
    return unicodedata.normalize("NFKC", key).strip().casefold()


def _collect(records):
    entries = {}
    for section, key, value, unit in records:
        field = dict(section=_text(section, 96) or "参数", parameter=_text(key, 128),
                     value=_text(value), unit=_text(unit, 64))
        pair = (field["section"], field["parameter"])
        if not pair[1] or pair in entries:
            raise ValueError("参数名称为空或同一分区内重名，请为重复项目设置不同分区。")
        entries[pair] = field
        if len(entries) > _LIMIT:
            raise ValueError("方法表超过 500 项，请拆分后导入。")
    if not entries:
        raise ValueError("未找到可读取的仪器方法参数。")
    return list(entries.values())


def _decode(raw):
    encodings = ("utf-16",) if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else ("utf-8-sig", "gb18030")
    for encoding in encodings:
        try:
            text = raw.decode(encoding)
            if "\x00" not in text:
                return text
        except UnicodeError:
            pass
    raise ValueError("请将方法参数导出为 UTF-8、带 BOM 的 UTF-16 或 GB18030 文本。")


def _columns(header):
    cols = {}
    for i, raw in enumerate(header):
        key = _normalize(_text(raw, 128))
        if not key:
            continue
        field = next((k for k, aliases in _ALIASES.items() if key in aliases), None)
        if not field or field in cols:
            raise ValueError("方法表请使用唯一的 section、parameter、value、unit 列。")
        cols[field] = i
    if not {"parameter", "value"} <= cols.keys():
        raise ValueError("方法表至少需要参数名和参数值两列。")
    return cols


def _table(rows):
    rows = iter(rows)
    header = next(rows, ())
    columns = _columns(header)
    for i, row in enumerate(rows):
        if i > 1024:
            raise ValueError("表格记录过多，请去除空行后再试。")
        if not any(v is not None and v != "" for v in row):
            continue
        if len(row) != len(header) or any(v not in ("", None) and k not in columns.values()
                                          for k, v in enumerate(row)):
            raise ValueError("方法表行长度与表头不符，或存在无列名的内容。")
        yield tuple(row[columns[k]] if k in columns else "" for k in _ALIASES)


def worksheet(raw, consume, *, columns=8, limit=1026):
    from openpyxl import load_workbook
    try:
        with ZipFile(BytesIO(raw)) as book:
            files = book.infolist()
            if (len(files) > 512 or sum(f.file_size for f in files) > 16 * 1024 * 1024
                    or any("vbaproject" in f.filename.lower() or "externallinks" in f.filename.lower()
                           for f in files)):
                raise ValueError("请导出无宏、无外部链接的单页数值表。")
        book = load_workbook(BytesIO(raw), read_only=True, data_only=False, keep_links=False)
        try:
            if len(book.worksheets) != 1:
                raise ValueError("请使用单工作表的方法文件。")
            sheet = book.worksheets[0]
            if (sheet.max_column or 0) > columns or (sheet.max_row or 0) > limit:
                raise ValueError("方法表应为单张短表，请先去除多余行列。")
            def values():
                for i, row in enumerate(islice(sheet.iter_rows(), limit + 1)):
                    if i >= limit or len(row) > columns:
                        raise ValueError(f"工作表限 {columns} 列，含表头最多 {limit} 行。")
                    if any(cell.data_type in ("e", "f") for cell in row):
                        raise ValueError("方法表不能含公式或错误值。")
                    yield [cell.value for cell in row]
            return consume(values())
        finally:
            book.close()
    except (BadZipFile, KeyError, OSError, ET.ParseError) as exc:
        raise ValueError("无法读取此 XLSX 方法表，请核对文件。") from exc


def _unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("JSON 参数存在重复键。")
        result[k] = v
    return result


def _json_rows(data):
    # A saved public record may be exchanged as fields. Never import its IDs,
    # provenance, past comparisons or a purported attachment as authoritative.
    if isinstance(data, dict) and data.get("operation") == "instrument_method" and "data" in data:
        inner = data["data"]
        method = inner.get("method") if isinstance(inner, dict) else None
        if not isinstance(method, dict) or not isinstance(method.get("fields"), list) or not method["fields"]:
            raise ValueError("此方法记录没有可复用的参数。")
        data = method["fields"]
    if isinstance(data, dict) and set(data) == {"parameters"}:
        data = data["parameters"]
    if isinstance(data, list):
        for item in data:
            if not isinstance(item, dict):
                raise ValueError("请使用方法参数对象列表。")
            yield from _table((list(item), list(item.values())))
    elif isinstance(data, dict):
        for section, obj in data.items():
            if isinstance(obj, dict):
                if set(obj) <= {"value", "unit"} and "value" in obj:
                    yield "", section, obj["value"], obj.get("unit", "")
                else:
                    for key, value in obj.items():
                        if isinstance(value, dict) and set(value) <= {"value", "unit"} and "value" in value:
                            yield section, key, value["value"], value.get("unit", "")
                        else:
                            yield section, key, value, ""
            else:
                yield "", section, obj, ""
    else:
        raise ValueError("JSON 方法记录应为参数表或分组对象。")


def _xml_rows(text):
    if re.search(r"<!\s*(DOCTYPE|ENTITY)", text, re.I):
        raise ValueError("方法 XML 不支持 DTD 或外部实体。")
    root = ET.fromstring(text)
    if root.tag not in ("method", "parameters", "results"):
        raise ValueError("XML 根元素应为 method、parameters 或 results。")
    for elem in root:
        if (elem.tag not in ("parameter", "result") or len(elem)
                or set(elem.attrib) - {"section", "name", "unit", "value"}
                or ("value" in elem.attrib and (elem.text or "").strip())):
            raise ValueError("XML 请使用单层 parameter 或 result 元素。")
        yield elem.get("section"), elem.get("name"), elem.get("value", elem.text), elem.get("unit")


def _pairs(text):
    section = ""
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
            continue
        key, separator, value = line.partition("=")
        if not separator:
            raise ValueError("TXT 请按每行 参数名=参数值 排列。")
        yield section, key, value, ""


def exchange(raw, suffix):
    if suffix == ".xlsx":
        return worksheet(raw, lambda rows: _collect(_table(rows)))
    if len(raw) > 1024 * 1024:
        raise ValueError("文本方法表最多 1 MiB。")
    text = _decode(raw)
    try:
        if suffix == ".xml":
            return _collect(_xml_rows(text))
        if suffix == ".json":
            return _collect(_json_rows(json.loads(text, object_pairs_hook=_unique)))
        if suffix == ".txt" and "\t" not in text:
            return _collect(_pairs(text))
        delimiter = "\t" if suffix in (".tsv", ".txt") else ","
        return _collect(_table(csv.reader(StringIO(text), delimiter=delimiter, strict=True)))
    except (csv.Error, ET.ParseError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("参数交换文件结构错误，请使用分区、参数、值、单位格式。") from exc


def embedded(asset):
    meta = json.loads(asset["metadata"])
    fields = []
    for key in ("source_axis", "points"):
        if meta.get(key) is not None:
            fields.append(("原谱", key, meta[key], ""))
    for index, channel in enumerate(meta.get("channels", []), 1):
        fields.append(("原谱", f"通道 {index}", channel, ""))
    for key, value in meta.get("conditions", {}).items():
        if value is not None:
            fields.append(("归档条件", key, value, ""))
    series = meta.get("spc")
    if series:
        fields.append(("SPC 原件", "信号", series["signal"], ""))
        fields.append(("SPC 原件", "子谱总数", series["count"], ""))
        for key, value in series["history"].items():
            if value is not None:
                fields.append(("SPC 文件头", key, value, ""))
        for channel, trace in enumerate(series["selected"], 1):
            section = f"SPC 通道 {channel}"
            fields.append((section, "原始子谱编号", trace["index"] + 1, ""))
            for key in ("first", "last", "scans", "exponent", "encoding", "subflags", "grid", "z", "w"):
                if trace[key] is not None:
                    unit = series["axis"] if key in ("first", "last") else trace.get(key + "_unit", "")
                    fields.append((section, key, trace[key], unit))
    opus = meta.get("opus")
    if opus:
        for key in ("id", "tag", "label", "unit"):
            fields.append(("OPUS 谱块", key, opus[key], ""))
        for key, value in opus["parameters"].items():
            fields.append(("OPUS 状态", key, value, ""))
        if "series" in opus:
            for key in ("count", "declared"):
                fields.append(("OPUS 序列", key, opus["series"][key], ""))
            for channel, trace in enumerate(opus["series"]["selected"], 1):
                section = f"OPUS 通道 {channel}"
                fields.append((section, "原始帧编号", trace["index"] + 1, ""))
                for key in ("run", "srt", "ert", "nss", "nsr", "nsn", "csf", "points", "first", "last", "grid"):
                    if trace[key] is not None:
                        unit = "s" if key in ("srt", "ert") else opus["axis"] if key in ("first", "last") else ""
                        fields.append((section, key, trace[key], unit))
        if opus.get("history"):
            from .opus_history import fields as history_fields
            fields.extend(history_fields(opus["history"]))
        for origin, settings in opus.get("settings", {}).items():
            for key, value in settings.items():
                fields.append(("OPUS " + origin, key, value, ""))
    if info := meta.get("instrument_text"):
        for key in ("format", "data_type", "axis", "first", "last", "points"):
            if info[key] != "":
                fields.append(("XYDATA", key, info[key], info["axis"] if key in ("first", "last") else ""))
        for index, signal in enumerate(info["signals"], 2):
            fields.append(("XYDATA 信号", f"原始列 {index}", signal or "未声明", ""))
        occurrences = {}
        for item in info["fields"]:
            section = "XYDATA 文件头" if item["section"] == "header" else "XYDATA 扩展信息"
            pair = section, item["label"]
            occurrences[pair] = index = occurrences.get(pair, 0) + 1
            if index > 1:
                section += f" ({index})"
            fields.append((section, item["label"], item["value"], ""))
    jws = meta.get("jws")
    if jws:
        if jws.get("container"):
            for key in ("container", "version", "instrument"):
                fields.append(("JASCO", key, jws[key], ""))
        for key in ("start", "end", "step", "derived_step", "axis_code"):
            if jws[key] is not None:
                fields.append(("JWS DataInfo", key, jws[key], ""))
        if jws.get("grid") == "X-Data":
            fields.append(("JWS X-Data", "SHA-256", jws["x_sha256"], ""))
        for item in jws["signals"]:
            fields.append(("JWS DataInfo", f"通道 {item['channel'] + 1}",
                           item["code"], item["signal"]))
    if asset["suffix"] in (".jdx", ".dx"):
        from . import jcamp
        block = meta.get("jcamp")
        if block:
            for key in ("id", "count", "format", "encoding", "points", "first", "last"):
                if block.get(key) is not None:
                    unit = block["axis"] if key in ("first", "last") else ""
                    fields.append(("JCAMP-DX 谱块", key, block[key], unit))
        keep = {"JCAMP-DX", "DATA TYPE", "XUNITS", "YUNITS", "XFACTOR", "YFACTOR",
                "NPOINTS", "FIRSTX", "LASTX", "DELTAX", "RESOLUTION", "SPECTROMETER/DATA SYSTEM",
                "INSTRUMENT PARAMETERS", "SAMPLING PROCEDURE", "DATA PROCESSING"}
        # A LINK may contain contradictory units or settings in its other blocks.
        for key, value in jcamp.fields(asset).items():
            if key in keep:
                fields.append(("JCAMP-DX", key, " ".join(value.splitlines()), ""))
    return _collect(fields)
