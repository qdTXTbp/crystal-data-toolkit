# -*- coding: utf-8 -*-
"""光谱文件读取：CSV / 通用文本。纯标准库。"""
from .errors import JwsError
from .i18n import T

_DEFAULT_X_HEADER = "Raman shift (cm-1)"

def _table_to_series(xs, cols, names, default_x):
    """把 (第一列数值, 其余列) 组装成 (xlabel, series)。

    容忍末尾的文本列（如峰列表的“来源/归属”）：全空列直接丢弃，
    个别空值用前一个有效值补齐，保证绘图与处理不出现 NaN。
    """
    if not xs:
        raise JwsError(T("文件里没有找到可用的数值数据（需第一列为数字）"))
    kept = [ys for ys in cols if any(v == v for v in ys)]
    if not kept:
        raise JwsError(T("文件里没有找到可用的数值数据"))
    fixed = []
    for ys in kept:
        out = []
        last = 0.0
        for v in ys:
            if v == v:
                last = v
            out.append(last)
        fixed.append(out)
    series = []
    for i, ys in enumerate(fixed):
        label = names[i + 1] if i + 1 < len(names) else "Y%d" % (i + 1)
        series.append((label, list(xs), ys))
    xlabel = names[0] if names else default_x
    return xlabel, series

def load_csv_series(path):
    xs = []
    cols = []
    names = []
    with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.replace(";", ",").split(",")
            if not parts:
                continue
            try:
                x = float(parts[0])
            except ValueError:
                if not xs and not names and any(p.strip() for p in parts):
                    names = [p.strip() for p in parts]
                continue
            vals = [x]
            for p in parts[1:]:
                try:
                    vals.append(float(p))
                except ValueError:
                    vals.append(float("nan"))
            if not xs:
                cols = [[] for _ in range(max(1, len(vals) - 1))]
            xs.append(x)
            for i in range(len(cols)):
                cols[i].append(vals[i + 1] if i + 1 < len(vals) else float("nan"))
    return _table_to_series(xs, cols, names, _DEFAULT_X_HEADER)

def _rows_to_series(rows, default_x="X"):
    """把二维单元格表转成 (xlabel, [(label, xs, ys)])，自动跳过表头行。

    与 CSV 读取一致：只要求第一列是数字，其余列允许出现文本（按空值处理）。
    """
    names = []
    xs = []
    cols = []
    for row in rows:
        if row is None:
            continue
        cells = list(row)
        if not cells:
            continue
        try:
            x = float(cells[0])
        except (TypeError, ValueError):
            if not xs and not names:
                names = [str(c).strip() for c in cells
                         if c is not None and str(c).strip()]
            continue
        vals = []
        for cell in cells[1:]:
            if cell is None or (isinstance(cell, str) and not cell.strip()):
                vals.append(float("nan"))
                continue
            if isinstance(cell, (int, float)):
                vals.append(float(cell))
                continue
            text = str(cell).strip().replace(",", "")
            try:
                vals.append(float(text))
            except ValueError:
                vals.append(float("nan"))
        if not xs:
            cols = [[] for _ in range(max(1, len(vals)))]
        xs.append(x)
        for i in range(len(cols)):
            cols[i].append(vals[i] if i < len(vals) else float("nan"))
    return _table_to_series(xs, cols, names, default_x)

def load_txt_series(path):
    """通用两列/多列数值文本：自动识别制表符 / 逗号 / 分号 / 空白分隔。"""
    with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
        text = f.read()
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    rows = []
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("//") or line.startswith(";"):
            continue
        if "\t" in line:
            parts = line.split("\t")
        elif "," in line:
            parts = line.split(",")
        elif ";" in line:
            parts = line.split(";")
        else:
            parts = line.split()
        if parts:
            rows.append([p.strip() for p in parts])
    return _rows_to_series(rows, default_x=_DEFAULT_X_HEADER)
