"""Bounded, non-executable result-table exchange. Never guess a unit from numeric values."""
import csv
from io import StringIO
import json
import re
from xml.etree import ElementTree as ET

from . import method_fields as fields

# Accept generic tabular exports. Vendor binary methods and report PDFs are not tables.
_ALIASES = {
    "sample": ("sample", "sample id", "sample name", "filename", "file name", "样品", "样品名", "样品编号", "原件", "文件名"),
    "value": ("value", "result", "predicted", "concentration", "结果", "浓度", "测量值", "预测值", "预测浓度"),
    "unit": ("unit", "units", "concentration unit", "单位", "浓度单位"),
    "analyte": ("analyte", "component", "compound", "组分", "组分名", "待测组分", "成分"),
    "sha256": ("sha256", "sha-256", "sample sha256", "原件摘要", "原件sha256"),
    "status": ("status", "flag", "qc status", "状态", "标记", "质控状态"),
}
_REQUIRED = ("sample", "value", "unit", "analyte")
_LIMIT = 2000


def _objects(items):
    if not isinstance(items, list) or not 1 <= len(items) <= _LIMIT:
        raise ValueError("结果数组应含 1–2000 条记录。")
    columns = {}
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("每条结果需为单层字段对象。")
        columns.update(dict.fromkeys(item))
        if len(columns) > 64:
            raise ValueError("请将单表限制为 64 列。")
    yield list(columns)
    for item in items:
        yield [item.get(k) for k in columns]


def _documents(raw, suffix):
    if len(raw) > 4 * 1024 * 1024:
        raise ValueError("文本结果表最多 4 MiB，请分批导出。")
    text = fields._decode(raw)
    if suffix == ".json":
        payload = json.loads(text, object_pairs_hook=fields._unique, parse_float=str,
                             parse_int=str, parse_constant=str)
        if isinstance(payload, dict) and set(payload) == {"results"}:
            payload = payload["results"]
        return _objects(payload)
    if suffix == ".xml":
        if re.search(r"<!\s*(DOCTYPE|ENTITY)", text, re.I):
            raise ValueError("请使用无 DTD、无实体声明的结果表。")
        root = ET.fromstring(text)
        if root.tag != "results" or (root.text or "").strip() or root.attrib:
            raise ValueError("XML 结果表根节点应为 results。")
        items = []
        for node in root:
            if (node.tag != "result" or (node.text or "").strip() or (node.tail or "").strip()
                    or len(items) >= _LIMIT):
                raise ValueError("仅支持不超过 2000 条独立的 result 节点。")
            pairs = list(node.attrib.items())
            for cell in node:
                if len(cell) or cell.attrib or (cell.tail or "").strip():
                    raise ValueError("请将 XML 结果导出为单层字段。")
                pairs.append((cell.tag, cell.text))
            items.append(fields._unique(pairs))
        return _objects(items)
    delimiter = {".csv": ",", ".tsv": "\t"}.get(suffix)
    if not delimiter:
        header = text.splitlines()[0] if text else ""
        options = [d for d in ("\t", ",", ";") if d in header]
        if len(options) != 1:
            raise ValueError("请将 TXT 文件另存为明确分隔的 CSV 或 TSV。")
        delimiter = options[0]
    return csv.reader(StringIO(text), delimiter=delimiter, strict=True)


def _table(source):
    it = iter(source)
    columns = [fields._text(c, 96) for c in next(it, ())]
    keys = [fields._normalize(c).replace("_", " ") for c in columns]
    if (not 4 <= len(columns) <= 64 or "" in keys or len(set(keys)) != len(keys)):
        raise ValueError("请提供 4–64 个非空、唯一的结果表列名。")
    rows = []
    for row in it:
        if not any(v not in (None, "") for v in row):
            continue
        if len(rows) >= _LIMIT or len(row) != len(columns):
            raise ValueError("表格须与表头等宽，最多 2000 行数据。")
        rows.append([fields._text(v) for v in row])
    if not rows:
        raise ValueError("结果表没有数据行。")
    defaults = {}
    for field, aliases in _ALIASES.items():
        hits = [columns[i] for i, key in enumerate(keys) if key in aliases]
        if len(hits) == 1:
            defaults[field] = hits[0]
        elif len(hits) > 1 and field in ("status", "sha256"):
            raise ValueError("有多列状态或原件摘要，请先整理为唯一一列。")
    return columns, rows, defaults


def read(raw, suffix):
    try:
        if suffix == ".xlsx":
            return fields.worksheet(raw, _table, columns=64, limit=_LIMIT + 1)
        return _table(_documents(raw, suffix))
    except (csv.Error, ET.ParseError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("无法读取结果表，请核对转义、分隔符和文件结构。") from exc


def mapped(table, mapping):
    columns, rows, defaults = table
    if (not isinstance(mapping, dict) or not set(_REQUIRED) <= mapping.keys() <= _ALIASES.keys()
            or any(not isinstance(v, str) or v not in columns for v in mapping.values())
            or len(set(mapping.values())) != len(mapping)):
        raise ValueError("请分别指定样品、组分、浓度、单位，每列只能用一次。")
    for key in ("sha256", "status"):
        if key in defaults and mapping.get(key) != defaults[key]:
            raise ValueError("不得忽略或替换已识别的原件摘要或状态列。")
    indices = {k: columns.index(v) for k, v in mapping.items()}
    return [{k: row[i] for k, i in indices.items()} for row in rows]
