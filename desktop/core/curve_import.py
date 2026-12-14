"""Shared text spectrum import. Never invent measurements or reorder source rows."""
import csv
import io
import math
import re
from dataclasses import dataclass
from itertools import chain

TEXT = {".csv", ".txt", ".dat", ".asc", ".xy", ".tsv"}
NOTES = {"备注", "说明", "注释", "note", "notes", "comment", "comments", "remark", "remarks"}
INDEX = {"序号", "索引", "编号", "id", "index", "no.", "no", "样品编号", "样品号", "sample id"}


class CurveError(ValueError):
    def __init__(self, code, line, column, message):
        self.code, self.line, self.column = code, line, column
        super().__init__(f"[{code}] 第 {line} 行第 {column} 列：{message}")


def decode(content):
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            pass
    raise CurveError("encoding", 1, 1, "编码无法识别，请另存为 UTF-8。")


def records(content):
    stream = io.StringIO(decode(content), newline="")
    separator = None
    for line in stream:
        if not line.strip() or line.lstrip().startswith(("#", "//")):
            continue
        # Only separators outside quoted fields count.
        match = re.search(r"[,;\t]", re.sub(r'"(?:[^"]|"")*"', "", line))
        separator = match.group() if match else None
        break
    stream.seek(0)
    if not separator:
        for number, line in enumerate(stream, 1):
            if line.strip() and not line.lstrip().startswith(("#", "//")):
                yield number, line.split()
        return
    reader = csv.reader(stream, delimiter=separator, strict=True, skipinitialspace=True)
    try:
        while True:
            number = reader.line_num + 1
            row = next(reader, None)
            if row is None:
                break
            if not row or (len(row) == 1 and not row[0].strip()) or row[0].lstrip().startswith(("#", "//")):
                continue
            yield number, row
    except csv.Error as exc:
        raise CurveError("quoting", number, 1, "请检查引号和分隔符。") from exc


@dataclass
class Curve:
    header: list
    x: int
    ys: list
    xs: list
    columns: list
    preview: list

    def values(self):
        return self.header[self.x], self.xs, [
            (self.header[i] or f"通道 {i + 1}", values)
            for i, values in zip(self.ys, self.columns)
        ]

    def metadata(self):
        return dict(header=self.header, x_column=self.x + 1,
                    channels=[dict(id=f"col-{i+1}", column=i+1, label=name)
                              for i, (name, _) in zip(self.ys, self.values()[2])],
                    direction="descending" if self.xs[0] > self.xs[-1] else "ascending",
                    points=len(self.xs), missing_policy="reject")


def parse(content, *, mapping=None, max_points=None, max_channels=None, monotonic=True):
    rows = records(content)
    first = next(rows, None)
    if not first:
        raise CurveError("empty", 1, 1, "文件中没有数据。")
    start, cells = first
    width = len(cells)
    if width < 2:
        raise CurveError("width", start, 1, "请指定横坐标和至少一列强度。")
    mapping = mapping or {}
    x = mapping.get("x_column", 1)
    if type(x) is not int or not 1 <= x <= width:
        raise CurveError("mapping", start, 1, "横坐标列号无效。")
    x -= 1
    try:
        float(cells[x])
    except ValueError:
        if not cells[x].strip() and all(_numeric(v) for i, v in enumerate(cells) if i != x):
            raise CurveError("missing", start, x+1, "首行横坐标为空，请检查表头或原始数据。")
        header = [v.strip() for v in cells]
    else:
        header = [""] * width
        rows = chain([first], rows)
    if "header" in mapping and header != mapping["header"]:
        raise CurveError("schema", start, x+1, "表头已变更，请重新选择列。")
    if monotonic and header[x].casefold() in INDEX:
        raise CurveError("index", start, x+1, "索引列不能作为谱轴，请选择物理量列或按数据表导入。")
    selected = mapping.get("y_columns")
    if selected is None:
        selected = [i+1 for i, name in enumerate(header) if i != x and name.casefold() not in NOTES]
    if (not isinstance(selected, list) or not selected or
            any(type(i) is not int or not 1 <= i <= width or i == x+1 for i in selected)
            or len(set(selected)) != len(selected)):
        raise CurveError("mapping", start, 1, "请指定不重复的强度列，排除横坐标。")
    if max_channels and len(selected) > max_channels:
        raise CurveError("limit", start, 1, f"最多支持 {max_channels} 个强度通道。")
    ys = [i-1 for i in selected]
    xs, columns, preview = [], [[] for _ in ys], []
    direction = None
    for number, row in rows:
        if len(row) != width:
            raise CurveError("width", number, min(width, len(row))+1, f"应有 {width} 列，实际 {len(row)} 列。")
        if max_points and len(xs) >= max_points:
            raise CurveError("limit", number, x+1, f"采样点超过 {max_points:,}。")
        value = _number(row[x], number, x)
        if monotonic and xs:
            if value == xs[-1]:
                raise CurveError("duplicate", number, x+1, "横坐标重复，请核对测次。")
            if direction is not None and direction != (value > xs[-1]):
                raise CurveError("order", number, x+1, "横坐标需严格递增或递减，请检查扫描方向。")
            direction = value > xs[-1]
        xs.append(value)
        for i, column in zip(ys, columns):
            column.append(_number(row[i], number, i))
        if len(preview) < 20:
            preview.append(row)
    if len(xs) < (3 if monotonic else 2):
        raise CurveError("short", start, x+1, "采样点不足，请核对数据类型。")
    return Curve(header, x, ys, xs, columns, preview)


def _numeric(value):
    try:
        float(value)
        return True
    except ValueError:
        return False


def _number(value, line, index):
    if not value.strip():
        raise CurveError("missing", line, index+1, "缺失测量值，请核对原文件或取消选择该通道。")
    try:
        number = float(value)
    except ValueError as exc:
        raise CurveError("numeric", line, index+1, "不是数值，请核对列映射或按数据表导入。") from exc
    if not math.isfinite(number):
        raise CurveError("finite", line, index+1, "数值必须有限，请检查原始数据。")
    return number
