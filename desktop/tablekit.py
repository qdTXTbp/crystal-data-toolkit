# -*- coding: utf-8 -*-
"""科研制表（v3.1）：同一份数据导出为 LaTeX / Markdown / HTML / CSV。

为什么单独一个模块：期刊要 booktabs 三线表，内部记录要 Markdown，
网页/报告要 HTML。三者的转义规则完全不同（LaTeX 怕 & % _ #，HTML 怕 < > &），
散落在各处写必然有一个漏转义——那时表格会静默错位，而不是报错。
"""

import math

__all__ = ["Table", "GroupedTable", "latex_escape", "html_escape",
           "format_number", "format_uncertainty", "sig_mark", "pivot", "pivot_to_table",
           "long_to_wide", "wide_to_long", "table_to_series"]

_LATEX_MAP = {
    "\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$",
    "#": r"\#", "_": r"\_", "{": r"\{", "}": r"\}",
    "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
}


def latex_escape(text):
    """LaTeX 正文转义。先处理反斜杠，否则后面插入的 \\& 会被二次转义。"""
    out = []
    for ch in str(text):
        out.append(_LATEX_MAP.get(ch, ch))
    return "".join(out)


def html_escape(text):
    return (str(text).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


class Table(object):
    """一张表：表头 + 行 + 每列的对齐方式（l / c / r）。

    数字默认按列的小数位数对齐（在 LaTeX 里用 siunitx 的 S 列，没装就退回 r）；
    这样"3.1 / 12.35 / 0.004"不会参差不齐。
    """

    def __init__(self, headers, rows, align=None, caption="", label=""):
        self.headers = [str(h) for h in headers]
        self.rows = [[str(c) for c in row] for row in rows]
        width = len(self.headers)
        for i, row in enumerate(self.rows):
            if len(row) != width:
                raise ValueError("第 %d 行有 %d 列，表头有 %d 列"
                                 % (i + 1, len(row), width))
        if align is None:
            align = ["l"] + ["r"] * (width - 1) if width > 1 else ["l"]
        if len(align) != width:
            raise ValueError("对齐规格 %d 个，列数 %d" % (len(align), width))
        for a in align:
            if a not in ("l", "c", "r"):
                raise ValueError("对齐只能是 l/c/r，收到 %s" % a)
        self.align = list(align)
        self.caption = caption
        self.label = label

    def to_latex(self, booktabs=True, float_format="%.4g", use_siunitx=False):
        """导出 LaTeX 表格。booktabs=True 时用三线表（顶/中/底三条横线）。

        use_siunitx=True 时数字列用 S 列（需要 \\usepackage{siunitx}），
        这样小数点能真正对齐；否则用 r 列。
        """
        cols = []
        for i, a in enumerate(self.align):
            is_num = all(_looks_number(r[i]) for r in self.rows) if self.rows else False
            cols.append("S" if (use_siunitx and is_num) else a)
        lines = []
        lines.append(r"\begin{table}[htbp]")
        lines.append(r"  \centering")
        if self.caption:
            lines.append(r"  \caption{%s}" % latex_escape(self.caption))
        if self.label:
            lines.append(r"  \label{%s}" % latex_escape(self.label))
        lines.append(r"  \begin{tabular}{%s}" % "".join(cols))
        if booktabs:
            lines.append(r"    \toprule")
        else:
            lines.append(r"    \hline")
        lines.append("    " + " & ".join(latex_escape(h) for h in self.headers)
                     + r" \\")
        if booktabs:
            lines.append(r"    \midrule")
        else:
            lines.append(r"    \hline")
        for row in self.rows:
            cells = []
            for i, c in enumerate(row):
                if _looks_number(c):
                    cells.append(_fmt_num(c))
                else:
                    cells.append(latex_escape(c))
            lines.append("    " + " & ".join(cells) + r" \\")
        if booktabs:
            lines.append(r"    \bottomrule")
        else:
            lines.append(r"    \hline")
        lines.append(r"  \end{tabular}")
        lines.append(r"\end{table}")
        return "\n".join(lines)

    def to_markdown(self):
        """Markdown 表（GitHub 风格）：第二行是 |:---| 对齐行。"""
        def cell(s):
            return str(s).replace("|", r"\|")
        lines = ["| " + " | ".join(cell(h) for h in self.headers) + " |"]
        sep = {"l": ":---", "c": ":---:", "r": "---:"}
        lines.append("| " + " | ".join(sep[a] for a in self.align) + " |")
        for row in self.rows:
            lines.append("| " + " | ".join(cell(c) for c in row) + " |")
        return "\n".join(lines)

    def to_html(self, classes="data-table"):
        def cell(s):
            return html_escape(s)
        style = {"l": "left", "c": "center", "r": "right"}
        out = ['<table class="%s">' % html_escape(classes)]
        if self.caption:
            out.append("<caption>%s</caption>" % html_escape(self.caption))
        out.append("<thead><tr>" + "".join(
            '<th style="text-align:%s">%s</th>' % (style[self.align[i]], cell(h))
            for i, h in enumerate(self.headers)) + "</tr></thead>")
        out.append("<tbody>")
        for row in self.rows:
            out.append("<tr>" + "".join(
                '<td style="text-align:%s">%s</td>' % (style[self.align[i]], cell(c))
                for i, c in enumerate(row)) + "</tr>")
        out.append("</tbody></table>")
        return "\n".join(out)

    def to_csv(self, delimiter=","):
        import io
        buf = io.StringIO()
        import csv
        w = csv.writer(buf, delimiter=delimiter, lineterminator="\n")
        w.writerow(self.headers)
        for row in self.rows:
            w.writerow(row)
        return buf.getvalue()


def _looks_number(text):
    try:
        float(str(text).replace(",", ""))
        return True
    except (TypeError, ValueError):
        return False


def _fmt_num(text):
    """保留原样但去掉多余尾零形式：3.10 → 3.1；1e-3 保留。"""
    s = str(text)
    if "e" in s.lower():
        return s
    v = float(s.replace(",", ""))
    if abs(v - round(v)) < 1e-12 and abs(v) < 1e15:
        return "%d" % int(round(v))
    return ("%.10g" % v)

# ---------------------------------------------------------------- M8 表格补全
def format_number(value, sig=4, sigma=None, style="auto"):
    """数值格式化：有效数字 / 带不确定度 / 百分比。

    sigma 给了就写成 "1.234(5)" 这种括号不确定度——晶体学表格的标准写法，
    比 "1.234 ± 0.005" 短一半，审稿人也认。
    """
    try:
        v = float(value)
    except (TypeError, ValueError):
        return str(value)
    if style == "percent":
        return "%.1f%%" % (v * 100.0)
    if sigma is not None:
        try:
            e = abs(float(sigma))
        except (TypeError, ValueError):
            e = 0.0
        if e <= 0:
            return ("%%.%dg" % int(sig)) % v
        exp = math.floor(math.log10(e))
        digits = max(0, -exp)
        if digits:
            return ("%%.%df(%%.0f)" % digits) % (v, e * (10 ** digits))
        return "%.0f(%.0f)" % (v, e)
    if v == 0:
        return "0"
    return ("%%.%dg" % int(sig)) % v


def format_uncertainty(value, sigma, digits=2, style="bracket"):
    """Format a measured value to the same decimal place as its uncertainty."""
    from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
    if type(digits) is not int or digits not in (1,2) or style not in ("bracket","plusminus"):
        raise ValueError("不确定度需选择括号或 ± 格式，保留 1 或 2 位有效数字。")
    try:
        v,s=Decimal(str(value)),Decimal(str(sigma))
    except InvalidOperation as exc:
        raise ValueError("估计值与不确定度必须是数值。") from exc
    if (not v.is_finite() or not s.is_finite() or s<0 or
            any(n and abs(n.adjusted())>324 for n in (v,s))):
        raise ValueError("需要有限估计值和非负有限不确定度。")
    if not s:
        return f"{v} ± 0"
    with localcontext() as ctx:
        ctx.prec=700
        ctx.rounding=ROUND_HALF_UP
        place=s.adjusted()-digits+1
        rounded=s.quantize(Decimal(1).scaleb(place))
        # A carry across a decade also changes the last significant place.
        place=rounded.adjusted()-digits+1
        unit=Decimal(1).scaleb(place)
        err=rounded.quantize(unit)
        estimate=v.quantize(unit)
        if not estimate:
            estimate=abs(estimate)
        if style=="plusminus":
            return f"{estimate:f} ± {err:f}"
        power=0
        if place>0 or place< -9:
            power=max(estimate.adjusted() if estimate else err.adjusted(),err.adjusted())
        scaled=estimate.scaleb(-power)
        label=f"{scaled:.{power-place}f}({int(err.scaleb(-place))})"
        return f"{label}e{power}" if power else label


def sig_mark(cell, letters, style="latex"):
    """给单元格加显著性标记（a / b / c…）。"""
    marks = str(letters).strip()
    if not marks:
        return str(cell)
    if style == "latex":
        return "%s$^{%s}$" % (cell, marks)
    if style in ("html", "markdown", "md"):
        return "%s<sup>%s</sup>" % (cell, marks)
    return "%s%s" % (cell, marks)


def _agg(values, how="mean"):
    vals = [float(v) for v in values]
    if not vals:
        return 0.0
    if how == "sum":
        return sum(vals)
    if how == "count":
        return float(len(vals))
    if how == "min":
        return min(vals)
    if how == "max":
        return max(vals)
    return sum(vals) / len(vals)


def pivot(rows, index, columns, values, how="mean"):
    """透视表：按 (index, columns) 分组聚合 values。

    rows: 字典列表；返回 {"index": [...], "columns": [...], "cells": {(i, c): 值}}。
    缺的组合留空（None），不要填 0——0 和"没有数据"是两回事。
    """
    idx_keys = []
    col_keys = []
    buckets = {}
    for row in rows:
        i = row.get(index)
        c = row.get(columns)
        if i not in idx_keys:
            idx_keys.append(i)
        if c not in col_keys:
            col_keys.append(c)
        buckets.setdefault((i, c), []).append(row.get(values, 0.0))
    cells = {}
    for key, vals in buckets.items():
        cells[key] = _agg(vals, how)
    return {"index": idx_keys, "columns": col_keys, "cells": cells,
            "how": how, "value_field": values}


def pivot_to_table(piv, index_name="", value_name=""):
    """把 pivot() 的结果变成 Table（行=index，列=columns）。"""
    heads = [index_name or ""] + [str(c) for c in piv["columns"]]
    rows = []
    for i in piv["index"]:
        row = [str(i)]
        for c in piv["columns"]:
            v = piv["cells"].get((i, c))
            row.append("" if v is None else format_number(v, 4))
        rows.append(row)
    return Table(heads, rows, caption="%s（%s）" % (value_name or "值", piv["how"]))


def long_to_wide(rows, id_field, var_field, value_field):
    """长表 → 宽表：一列变量名拆成多列。"""
    ids = []
    vars_ = []
    data = {}
    for row in rows:
        i = row.get(id_field)
        v = row.get(var_field)
        if i not in ids:
            ids.append(i)
        if v not in vars_:
            vars_.append(v)
        data[(i, v)] = row.get(value_field)
    out = []
    for i in ids:
        item = {id_field: i}
        for v in vars_:
            item[str(v)] = data.get((i, v), "")
        out.append(item)
    return out, vars_


def wide_to_long(rows, id_field, value_fields=None):
    """宽表 → 长表：多列数值摊回 (变量, 值) 两列。"""
    if not rows:
        return []
    if value_fields is None:
        value_fields = [k for k in rows[0] if k != id_field]
    out = []
    for row in rows:
        for f in value_fields:
            out.append({id_field: row.get(id_field), "variable": f,
                        "value": row.get(f)})
    return out


def table_to_series(tbl, x_col=0, y_cols=None):
    """把表格转成绘图用的 series：[(列名, xs, ys, ...)]。"""
    if not tbl.rows:
        raise ValueError("表格没有数据行")
    try:
        xs = [float(r[x_col]) for r in tbl.rows]
    except (TypeError, ValueError):
        raise ValueError("第 %d 列不是数值，不能当 x 轴" % (x_col + 1))
    if y_cols is None:
        y_cols = list(range(len(tbl.headers)))
        y_cols.remove(x_col)
    series = []
    for c in y_cols:
        ys = []
        for r in tbl.rows:
            try:
                ys.append(float(r[c]))
            except (TypeError, ValueError):
                raise ValueError("第 %d 列不是数值" % (c + 1))
        series.append((tbl.headers[c], xs, ys))
    return series


class GroupedTable(Table):
    """多级表头：表头分两层（上层是组名 + 跨列数，下层是具体列）。"""

    def __init__(self, groups, sub_headers, rows, align=None, caption="", label=""):
        super(GroupedTable, self).__init__(sub_headers, rows, align=align,
                                           caption=caption, label=label)
        total = sum(int(g[1]) for g in groups)
        if total != len(sub_headers):
            raise ValueError("分组跨列合计 %d，与列数 %d 不符" % (total, len(sub_headers)))
        self.groups = [(str(g[0]), int(g[1])) for g in groups]

    def to_latex(self, booktabs=True, float_format="%.4g", use_siunitx=False):
        base = Table.to_latex(self, booktabs=booktabs,
                              use_siunitx=use_siunitx)
        lines = base.splitlines()
        head = []
        for name, span in self.groups:
            head.append("\\multicolumn{%d}{c}{%s}" % (span, latex_escape(name)))
        header_line = "    " + " & ".join(head) + " \\\\"
        out = []
        for ln in lines:
            out.append(ln)
            if ln.strip().startswith("\\toprule") or ln.strip().startswith("\\hline"):
                if not header_line in out:
                    out.append(header_line)
        return "\n".join(out)
