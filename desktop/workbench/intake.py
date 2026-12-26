"""Local, read-only intake. User declarations stay separate from source bytes."""
from __future__ import annotations

import hashlib
from itertools import islice
import io
import math
from pathlib import Path

from core import curve_import


ROLES = ("普通", "X", "Y", "右Y", "Z", "误差", "标签", "分组", "备注")


def text_snapshot(content: bytes, *, limit=8):
    """Cap both lines and characters sent to the UI. Never guess a unit."""
    if content.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = content.decode("utf-16")
        encoding = "UTF-16 BOM"
    else:
        try:
            text = content.decode("utf-8-sig")
            encoding = "UTF-8 BOM" if content.startswith(b"\xef\xbb\xbf") else "UTF-8"
        except UnicodeDecodeError:
            text = curve_import.decode(content)
            encoding = "GB18030"
    if "\0" in text:
        raise ValueError("文本含空字节，无法按分隔数据读取。")
    values = []
    with io.StringIO(text[:65536], newline=None) as stream:
        for number, line in enumerate(islice(stream, limit), 1):
            line = line.rstrip("\n")
            values.append([number, line[:300] + ("…" if len(line) > 300 else "")])
    return {"encoding": encoding, "source_lines": values}


def inspect_table(content: bytes):
    """Use the editor's quoted-record reader. Report physical source rows."""
    info = text_snapshot(content)
    rows, labels, columns = [], [], []
    width = size = blanks = nonfinite = 0
    problems = []
    for line, row in curve_import.records(content):
        if not size:
            width = len(row)
            labels = [s[:80] for s in row[:128]]
            columns = [dict(numeric=0, blank=0, text=0) for _ in row[:128]]
        size += 1
        if size > 150001 or width > 128 or size * width > 3000000:
            raise ValueError("工作表支持 1–150001 行、1–128 列且不超过 300 万格。请分表导入。")
        if len(row) != width:
            if len(problems) < 5:
                problems.append(dict(line=line, columns=len(row)))
        if size <= 10:
            rows.append([line, [value[:100] for value in row[:128]]])
        for i, value in enumerate(row):
            if len(value) > 32768 or "\x00" in value:
                raise ValueError(f"第 {line} 行 C{i + 1} 含无效字符或超过 32768 个字符。")
            if i >= width:
                continue
            if not value.strip():
                blanks += 1
                columns[i]["blank"] += 1
                continue
            try:
                number = float(value)
            except (ValueError, OverflowError):
                columns[i]["text"] += 1
            else:
                if math.isfinite(number):
                    columns[i]["numeric"] += 1
                else:
                    nonfinite += 1
                    columns[i]["text"] += 1
    if size == 0:
        raise ValueError("没有可解析的非空行。")
    return dict(info, sha256=hashlib.sha256(content).hexdigest(), rows=rows, labels=labels,
                count=size, width=width, blanks=blanks, nonfinite=nonfinite,
                columns=columns, irregular=problems)


def inspect(path: Path, content: bytes, mode):
    if path.suffix.lower() not in curve_import.TEXT:
        raise ValueError("请从专用文件入口核对工作表、谱块或晶体结构。")
    if mode == "table":
        details = inspect_table(content)
    elif mode == "text":
        details = text_snapshot(content)
        details["sha256"] = hashlib.sha256(content).hexdigest()
        details["rows"] = [[n, [x[:100] for x in row[:16]]]
                           for n, row in islice(curve_import.records(content), 6)]
    else:
        raise ValueError("未知的导入检查类型。")
    return dict(details, name=path.name, size=len(content))


def mapping(content, choice):
    if (not isinstance(choice, dict) or set(choice) != {"sha256", "columns", "header"}
            or choice.get("sha256") != hashlib.sha256(content).hexdigest()):
        raise ValueError("表格内容已变化或缺少预览凭据，请重新核对。")
    header, columns = choice["header"], choice["columns"]
    if type(header) is not bool or not isinstance(columns, list) or not 1 <= len(columns) <= 128:
        raise ValueError("表头或列定义无效。")
    clean = []
    for i, col in enumerate(columns, 1):
        if (not isinstance(col, dict) or set(col) != {"role", "unit"} or col["role"] not in ROLES
                or not isinstance(col["unit"], str) or len(col["unit"]) > 48
                or not col["unit"].replace(" ", "").isprintable()):
            raise ValueError(f"C{i} 列角色或单位无效。")
        clean.append({"role": col["role"], "unit": col["unit"].strip()})
    if sum(c["role"] == "X" for c in clean) > 1:
        raise ValueError("请选择至多一个公共 X 列。")
    # Recheck the complete data at application time, never trust a UI row count.
    from .tables import validate
    rows = [r for _, r in curve_import.records(content)]
    if validate(rows) != len(columns) or (header and len(rows) < 2):
        raise ValueError("列数或表头与解析结果不符，请重新预览。")
    if not header and all(c == {"role": "普通", "unit": ""} for c in clean):
        return None
    return {"table": {"columns": clean, "header": header}}
