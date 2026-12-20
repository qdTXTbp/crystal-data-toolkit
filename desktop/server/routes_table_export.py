# -*- coding: utf-8 -*-
"""/api/table/export —— 把数据表导成 LaTeX / Markdown / CSV 文本。"""

import csv as _csv
import io
import os
from itertools import islice

from .curve_query import table_path

__all__ = ["table_export", "ROUTES"]

TEXT_EXT = (".csv", ".txt", ".dat", ".tsv", ".xy", ".asc", ".dpt")


def _read(path, rows):
    if str(path).lower().endswith(".dpt"):
        from core.curve_import import records
        from pathlib import Path
        data = records(Path(path).read_bytes())
        first = next(data, None)
        if not first:
            raise ValueError("数据点表为空。")
        head = first[1]
        body = []
        try:
            float(head[0])
        except ValueError:
            pass
        else:
            body.append(head)
            head = ["X", *[f"Y{i}" for i in range(1, len(head))]]
        body.extend(row for _, row in islice(data, None if rows is None else rows-len(body)))
        if any(len(row) != len(head) for row in body):
            raise ValueError("数据点表列数不一致。")
        return head, body
    # The preview and every table transformation must see identical records.
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            with io.open(path, "r", encoding=encoding, newline="") as fh:
                first = fh.readline()
                fh.seek(0)
                delimiter = "\t" if str(path).lower().endswith(".tsv") else ","
                if "\t" in first and "," not in first:
                    delimiter = "\t"
                elif ";" in first and "," not in first and "\t" not in first:
                    delimiter = ";"
                reader = _csv.reader(fh, delimiter=delimiter)
                head = next(reader, None)
                if not head:
                    raise ValueError("这个文件是空的")
                return head, list(islice(reader, rows))
        except UnicodeDecodeError:
            continue
    raise ValueError("编码无法识别，请将表格另存为 UTF-8。")


def _all_rows(path):
    head, rows = _read(path, None)
    return [head, *rows]


def table_export(q):
    path = table_path(q)
    if not path or not os.path.isfile(path):
        raise ValueError("没有可导出的表格文件")
    if not path.lower().endswith(TEXT_EXT):
        raise ValueError("只支持文本表（CSV/TXT），当前是 %s"
                         % os.path.splitext(path)[1])
    try:
        n = max(1, min(5000, int(q.get("rows", ["200"])[0])))
    except Exception:      # noqa: BLE001
        n = 200
    head, body = _read(path, n)
    fmt = str(q.get("fmt", ["latex"])[0]).lower()

    if fmt in ("latex", "tex"):
        colspec = "l" + "r" * max(0, len(head) - 1)
        lines = ["\\begin{tabular}{%s}" % colspec, "\\hline"]
        lines.append(" & ".join(head) + " \\\\")
        lines.append("\\hline")
        for r in body:
            cells = [(r[i] if i < len(r) else "") for i in range(len(head))]
            lines.append(" & ".join(cells) + " \\\\")
        lines += ["\\hline", "\\end{tabular}"]
        return {"fmt": "latex", "rows": len(body), "text": "\n".join(lines)}

    if fmt in ("markdown", "md"):
        lines = ["| " + " | ".join(head) + " |",
                 "|" + "|".join(["---"] * len(head)) + "|"]
        for r in body:
            cells = [(r[i] if i < len(r) else "") for i in range(len(head))]
            lines.append("| " + " | ".join(cells) + " |")
        return {"fmt": "markdown", "rows": len(body), "text": "\n".join(lines)}

    if fmt in ("html", "htm"):
        # 三线表：贴进报告/网页直接用，样式内联，不依赖外部 CSS
        esc = lambda t: (str(t).replace("&", "&amp;").replace("<", "&lt;")
                         .replace(">", "&gt;"))
        head_html = "".join("<th>%s</th>" % esc(c) for c in head)
        body_html = []
        for r in body:
            cells = [(r[i] if i < len(r) else "") for i in range(len(head))]
            body_html.append("<tr>" + "".join("<td>%s</td>" % esc(c) for c in cells) + "</tr>")
        html = (
            '<table class="data">\n<thead><tr>' + head_html + "</tr></thead>\n"
            "<tbody>\n" + "\n".join(body_html) + "\n</tbody>\n</table>\n"
            "<style>\n"
            "table.data{border-collapse:collapse;font-size:12.5px;}\n"
            "table.data th,table.data td{padding:4px 10px;border-bottom:1px solid #e3e8f0;"
            "text-align:right;}\n"
            "table.data th{font-weight:600;border-top:2px solid #333;"
            "border-bottom:1px solid #333;}\n"
            "table.data tr:last-child td{border-bottom:2px solid #333;}\n"
            "table.data th:first-child,table.data td:first-child{text-align:left;}\n"
            "</style>")
        return {"fmt": "html", "rows": len(body), "text": html}

    if fmt == "csv":
        out = io.StringIO()
        w = _csv.writer(out)
        w.writerow(head)
        w.writerows(body)
        return {"fmt": "csv", "rows": len(body), "text": out.getvalue()}

    raise ValueError("不支持的表格格式：%s" % fmt)




def table_pivot(q):
    """透视表：把长表按"分组列 × 类别列"聚合成宽表。

    参数：
      path    文件（缺省用当前文件）
      index   分组列名（缺省第 1 列）
      columns 类别列名（缺省第 2 列）
      values  数值列名（缺省第 3 列）
      how     mean / sum / count / min / max（缺省 mean）
      fmt     markdown / html（缺省 markdown）
    """
    import jws2csv as _J  # noqa: F401  (保持与其它路由一致的导入时机)
    import tablekit

    path = table_path(q)
    if not path or not os.path.isfile(path):
        raise ValueError("没有可透视的表格文件")
    if not path.lower().endswith(TEXT_EXT):
        raise ValueError("只支持文本表（CSV/TXT）")

    reader = _all_rows(path)
    if len(reader) < 2:
        raise ValueError("表格至少要有表头和一行数据")
    head = [c.strip() for c in reader[0]]
    rows = []
    for r in reader[1:]:
        rows.append({head[i]: (r[i] if i < len(r) else "") for i in range(len(head))})
    if len(head) < 3:
        raise ValueError("透视至少需要三列：分组列 / 类别列 / 数值列")

    index = str(q.get("index", [head[0]])[0])
    columns = str(q.get("columns", [head[1]])[0])
    values = str(q.get("values", [head[2]])[0])
    for name in (index, columns, values):
        if name not in head:
            raise ValueError("表格里没有这一列：%s（可用的有 %s）"
                             % (name, "、".join(head[:8])))
    how = str(q.get("how", ["mean"])[0]).lower()
    if how not in ("mean", "sum", "count", "min", "max"):
        raise ValueError("不支持的聚合方式：%s" % how)

    piv = tablekit.pivot(rows, index, columns, values, how=how)
    table = tablekit.pivot_to_table(piv, index_name=index, value_name=values)
    fmt = str(q.get("fmt", ["markdown"])[0]).lower()
    if fmt == "html":
        body = table.to_html()
    else:
        body = table.to_markdown()
    return {"index": index, "columns": columns, "values": values, "how": how,
            "shape": [len(piv["index"]), len(piv["columns"])],
            "fmt": fmt, "text": body}




def table_reshape(q):
    """长表 ↔ 宽表。

      mode=long2wide：一列变量名拆成多列（id / var / value 三列指定）
      mode=wide2long：多列数值摊回 (变量, 值) 两列（id 列 + 其余列）

    两种都返回 markdown / csv 文本，界面直接显示或贴进报告。
    """
    import tablekit

    path = table_path(q)
    if not path or not os.path.isfile(path):
        raise ValueError("没有可转换的表格文件")
    if not path.lower().endswith(TEXT_EXT):
        raise ValueError("只支持文本表（CSV/TXT）")

    reader = _all_rows(path)
    if len(reader) < 2:
        raise ValueError("表格至少要有表头和一行数据")
    head = [c.strip() for c in reader[0]]
    rows = [{head[i]: (r[i] if i < len(r) else "") for i in range(len(head))}
            for r in reader[1:]]

    mode = str(q.get("mode", ["long2wide"])[0]).lower()
    fmt = str(q.get("fmt", ["markdown"])[0]).lower()

    if mode in ("long2wide", "l2w"):
        if len(head) < 3:
            raise ValueError("长→宽至少需要三列：标识列 / 变量列 / 数值列")
        idf = str(q.get("id", [head[0]])[0])
        varf = str(q.get("var", [head[1]])[0])
        valf = str(q.get("value", [head[2]])[0])
        for name in (idf, varf, valf):
            if name not in head:
                raise ValueError("表格里没有这一列：%s" % name)
        wide, vars_ = tablekit.long_to_wide(rows, idf, varf, valf)
        cols = [idf] + [str(v) for v in vars_]
        out_rows = [[("" if r.get(c) is None else str(r.get(c))) for c in cols]
                    for r in wide]
        if fmt == "csv":
            buf = io.StringIO()
            w = _csv.writer(buf)
            w.writerow(cols)
            w.writerows(out_rows)
            text = buf.getvalue()
        else:
            lines = ["| " + " | ".join(cols) + " |",
                     "|" + "|".join(["---"] * len(cols)) + "|"]
            for r in out_rows:
                lines.append("| " + " | ".join(r) + " |")
            text = "\n".join(lines)
        return {"mode": "long2wide", "rows": len(wide), "cols": len(cols),
                "fmt": fmt, "text": text}

    if mode in ("wide2long", "w2l"):
        if len(head) < 2:
            raise ValueError("宽→长至少需要两列")
        idf = str(q.get("id", [head[0]])[0])
        if idf not in head:
            raise ValueError("表格里没有这一列：%s" % idf)
        # 默认只展开"真的是数值"的列：把文本列当数值摊开会得到一堆垃圾行
        def _numeric(col):
            seen = 0
            for r in rows:
                v = str(r.get(col, "")).strip()
                if not v:
                    continue
                seen += 1
                try:
                    float(v)
                except ValueError:
                    return False
            return seen > 0

        fields = [c for c in head if c != idf and _numeric(c)]
        if not fields:
            raise ValueError("没有可展开的数值列（宽→长需要至少一列数字）")
        if q.get("value"):
            fields = [f.strip() for f in str(q.get("value", [""])[0]).split(",") if f.strip()]
            for f in fields:
                if f not in head:
                    raise ValueError("表格里没有这一列：%s" % f)
        longs = tablekit.wide_to_long(rows, idf, fields)
        keys = list(longs[0].keys()) if longs else [idf, "变量", "值"]
        if fmt == "csv":
            buf = io.StringIO()
            w = _csv.writer(buf)
            w.writerow(keys)
            for r in longs:
                w.writerow([r.get(k, "") for k in keys])
            text = buf.getvalue()
        else:
            lines = ["| " + " | ".join(keys) + " |",
                     "|" + "|".join(["---"] * len(keys)) + "|"]
            for r in longs:
                lines.append("| " + " | ".join(str(r.get(k, "")) for k in keys) + " |")
            text = "\n".join(lines)
        return {"mode": "wide2long", "rows": len(longs), "cols": len(keys),
                "fmt": fmt, "text": text}

    raise ValueError("不支持的转换：%s" % mode)




def table_grouped(q):
    """多级表头（两层）：上层组名跨列，下层具体列名。

    参数：
      path    CSV/TXT
      groups  形如 "Si:2,Al:2" —— 组名:跨列数，合计须等于列数
      caption 表题（可空）

    返回 LaTeX（booktabs 三线表），贴进论文直接用。
    """
    import tablekit

    path = table_path(q)
    if not path or not os.path.isfile(path):
        raise ValueError("没有可导出的表格文件")
    if not path.lower().endswith(TEXT_EXT):
        raise ValueError("只支持文本表（CSV/TXT），当前是 %s"
                         % os.path.splitext(path)[1])

    reader = _all_rows(path)
    if len(reader) < 2:
        raise ValueError("表格至少要有表头和一行数据")
    head = [c.strip() for c in reader[0]]
    body = [[c.strip() for c in r] for r in reader[1:]]

    raw = str(q.get("groups", [""])[0]).strip()
    if raw:
        groups = []
        for part in raw.split(","):
            if ":" not in part:
                raise ValueError("分组要写成 组名:列数，例如 Si:2,Al:2")
            name, span = part.split(":", 1)
            groups.append((name.strip(), int(span)))
    else:
        # 没给分组：按"前两列一组、其余每列一组"自动分层，够看
        if len(head) < 2:
            raise ValueError("至少两列才能做多级表头")
        groups = [(head[0], 1), ("数值", len(head) - 1)]

    if sum(sp for _n, sp in groups) != len(head):
        raise ValueError("分组跨列合计 %d，与列数 %d 不符"
                         % (sum(sp for _n, sp in groups), len(head)))

    tbl = tablekit.GroupedTable(groups, head, body,
                                caption=str(q.get("caption", [""])[0]))
    return {"groups": [[g[0], g[1]] for g in groups],
            "cols": len(head), "rows": len(body),
            "fmt": "latex", "text": tbl.to_latex()}


ROUTES = {
    ("GET", "/api/table/export"): table_export,
    ("GET", "/api/table/pivot"): table_pivot,
    ("GET", "/api/table/reshape"): table_reshape,
    ("GET", "/api/table/grouped"): table_grouped,
}
