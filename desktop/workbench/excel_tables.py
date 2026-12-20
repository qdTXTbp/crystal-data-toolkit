"""Read one named sheet as a scientific table. Keep the original XLSX untouched."""
from contextlib import contextmanager
from datetime import date, time, timedelta
from hashlib import sha256
from io import BytesIO
import json
import math
import re
from zipfile import ZipFile

MIB = 1024 * 1024


@contextmanager
def _open(content):
    from openpyxl import load_workbook
    try:
        with ZipFile(BytesIO(content)) as archive:
            names = [m.filename.lower() for m in archive.infolist()]
            if (len(names) > 2048 or len(set(names)) != len(names) or
                    sum(m.file_size for m in archive.infolist()) > 96 * MIB):
                raise ValueError("XLSX 内部文件重复、过多或展开后超过 96 MiB。")
            if any(n.endswith("vbaproject.bin") or n.startswith(("xl/externallinks/", "xl/macrosheets/"))
                   for n in names) or b"macroenabled" in archive.read("[Content_Types].xml").lower():
                raise ValueError("请移除工作簿中的宏和外部工作簿链接，再另存为 XLSX。")
            for member in archive.infolist():
                if member.filename.lower().endswith((".xml", ".rels")):
                    raw = archive.read(member)
                    if b"<!DOCTYPE" in raw or b"\x00" in raw:
                        raise ValueError("请使用不含 DTD 的 UTF-8 XLSX。")
                    del raw
            book = load_workbook(BytesIO(content), read_only=True, data_only=False, keep_links=False)
            try:
                sheets = book.worksheets
                if not 1 <= len(sheets) <= 256:
                    raise ValueError("XLSX 需含 1–256 张数据工作表。")
                items = [dict(sheet=s.title, index=i, state=s.sheet_state)
                         for i, s in enumerate(sheets, 1)]
                yield archive, sheets, items
            finally:
                book.close()
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("无法读取 XLSX，请检查工作簿是否损坏、加密或使用不支持的格式。") from exc


def preview(content):
    with _open(content) as (_, _, items):
        return dict(sha256=sha256(content).hexdigest(), items=items)


def selections(content, choice):
    if not isinstance(choice, dict) or choice.get("sha256") != sha256(content).hexdigest():
        raise ValueError("请先选择工作表，原件变更后须重新预览。")
    names = choice.get("sheets")
    if (not isinstance(names, list) or not 1 <= len(names) <= 32 or
            not all(isinstance(n, str) for n in names) or len(set(names)) != len(names)):
        raise ValueError("每份工作簿请选择 1–32 张不重复的工作表。")
    if len(content) * len(names) > 128 * MIB:
        raise ValueError("所选工作表归档原件合计超过 128 MiB，请分次选择。")
    if not set(names).issubset(item["sheet"] for item in preview(content)["items"]):
        raise ValueError("所选工作表不存在，请重新预览。")
    return names


def _text(cell):
    value = cell.value
    if cell.data_type in ("f", "e"):
        raise ValueError(f"{cell.coordinate} 含公式或错误值，请核对后另存为值。")
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value, timedelta):
        raise ValueError(f"{cell.coordinate} 为时长，请先换算为带单位的数值列。")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"{cell.coordinate} 含非有限数值。")
    return str(value)


def extract(asset):
    from .tables import validate
    mapping = asset.get("mapping")
    if not isinstance(mapping, dict) or not isinstance(mapping.get("xlsx_sheet"), str):
        raise ValueError("请选择 XLSX 原件中的数据工作表。")
    name = mapping["xlsx_sheet"]
    with _open(asset["content"]) as (archive, sheets, items):
        info = next((item for item in items if item["sheet"] == name), None)
        if info is None:
            raise ValueError("找不到原件中的所选工作表。")
        sheet = sheets[info["index"]-1]
        # Read-only worksheets do not expose merge ranges. Check the selected XML
        # before streaming, including namespaced elements and array formulas.
        xml = archive.read(sheet._worksheet_path)
        if re.search(rb"<(?:[\w.-]+:)?mergeCell[\s/>]", xml):
            raise ValueError("所选表含合并单元格，请先拆分并明确每行数据。")
        del xml
        sheet.reset_dimensions()
        rows, width, size = [], 0, 0
        for i, cells in enumerate(sheet.iter_rows(), 1):
            if i > 150001 or len(cells) > 128:
                raise ValueError(f"第 {i} 行超出 150001 行或 128 列范围。")
            row = [_text(c) for c in cells]
            width = max(width, len(row))
            size += sum(len(s.encode("utf-8")) for s in row)
            if i * width > 3000000 or size > 32 * MIB:
                raise ValueError("工作表超过 300 万个单元格或单元格内容超过 32 MiB。")
            rows.append(row)
        if not any(s.strip() for row in rows for s in row):
            raise ValueError("工作表为空。")
        for row in rows:
            row.extend([""] * (width - len(row)))
        validate(rows)
        info.update(count=len(items), rows=len(rows), columns=width)
        if "metadata" in asset:
            stored = json.loads(asset["metadata"]).get("xlsx")
            if not isinstance(stored, dict) or any(stored.get(k) != v for k, v in info.items()):
                raise ValueError("工作表与归档记录的名称、序号、可见性或行列数不符。")
        return rows, info


def inspect(asset):
    rows, info = extract(asset)
    return dict(mapping={"xlsx_sheet": info["sheet"]}, xlsx=info,
                rows=[[s[:512] for s in r[:64]] for r in rows[:100]],
                truncated=len(rows)>100 or info["columns"]>64 or
                          any(len(s)>512 for r in rows[:100] for s in r[:64]),
                warnings=["读取底层值，保留隐藏行列和内部空行。日期时间转 ISO 文本，百分数与格式化编号不保留显示格式。"])


def extension_text(asset):
    import csv
    from io import StringIO
    rows, _ = extract(asset)
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    for row in rows:
        writer.writerow(row)
        if stream.tell() > 4 * MIB:
            raise ValueError("所选工作表转 CSV 后超过扩展的 4 MiB 上限。")
    text = stream.getvalue()
    if len(text.encode("utf-8")) > 4 * MIB:
        raise ValueError("所选工作表转 CSV 后超过扩展的 4 MiB 上限。")
    return text
