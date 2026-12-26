"""Editable scientific sheets. Every save creates a separate archived CSV."""
import ast
import csv
import hashlib
import graphlib
import io
import json
import math
import re
from decimal import Decimal, InvalidOperation
import sqlite3
import unicodedata
from contextlib import closing
from uuid import uuid4

from core.curve_import import records
from . import plot_marks, sheet_pages, sheet_limits
from .formula_engine import _formula, OPS, FUNCTIONS, STATS


def validate(rows):
    if not isinstance(rows,list) or not 1 <= len(rows) <= 150001:
        raise ValueError("数据表需要 1–150001 行。")
    width = len(rows[0]) if isinstance(rows[0],list) else 0
    if not 1 <= width <= 128 or width*len(rows)>3000000:
        raise ValueError("最多 128 列、300 万个单元格。")
    for row in rows:
        if not isinstance(row,list) or len(row)!=width or any(
                not isinstance(v,str) or len(v)>32768 or "\x00" in v for v in row):
            raise ValueError("列数不一致或单元格无效。")
    return width


def uncertainty_pairs(columns):
    """Map value indices to explicit display rules. Never infer a sigma from the role alone."""
    pairs = {}
    for i, col in enumerate(columns):
        if "uncertainty" not in col:
            continue
        rule = col["uncertainty"]
        if (not isinstance(rule, dict) or set(rule) != {"mode", "digits"} or
                rule["mode"] not in ("bracket", "plusminus") or
                type(rule["digits"]) is not int or rule["digits"] not in (1, 2)):
            raise ValueError(f"C{i+1} 不确定度需选择括号或 ± 格式，保留 1 或 2 位有效数字。")
        if (col["role"] not in ("Y", "右Y", "Z") or i+1 >= len(columns) or
                columns[i+1]["role"] != "误差" or
                columns[i+1]["unit"].strip() not in ("", col["unit"].strip())):
            raise ValueError(f"C{i+1} 需为 Y、右Y 或 Z，右邻为误差列，单位一致或误差单位留空。")
        pairs[i] = rule
    return pairs


_DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,4})?")


def validate_measurements(rows, columns, header):
    pairs = uncertainty_pairs(columns)
    if not pairs:
        return
    for n, row in enumerate(rows, 1):
        if header and n == 1:
            continue
        for i in pairs:
            for j in (i, i+1):
                raw = row[j].strip()
                if not raw:
                    continue
                try:
                    if len(raw) > 128 or not _DECIMAL.fullmatch(raw):
                        raise ValueError
                    x = Decimal(raw)
                    if (j != i and x < 0 or abs(x.adjusted()) > 324 or
                            not math.isfinite(float(x)) or (x and not float(x))):
                        raise ValueError
                except (InvalidOperation, ValueError, OverflowError) as exc:
                    kind = "非负不确定度" if j != i else "估计值"
                    raise ValueError(f"第 {n} 行 C{j+1} 需要有效的{kind}，缺失请留空。") from exc


def formula(rows, expression, header):
    return _formula(rows, expression, header, validate(rows))


def recalculate(rows, columns, header):
    """Rebuild live values in dependency order. Historical snapshots remain literal."""
    live = {i: col["formula"] for i, col in enumerate(columns) if col.get("live")}
    if not live:
        return {}, {}
    names = {f"C{i+1}": i for i in live}
    start = int(header)
    issues = {}
    updates = {}
    graph = graphlib.TopologicalSorter()
    for i, expr in live.items():
        try:
            tree = ast.parse(expr.strip(), mode="eval")
            deps = {names[n.id] for n in ast.walk(tree)
                    if isinstance(n, ast.Name) and n.id in names}
        except (SyntaxError, ValueError):
            deps = set()
        graph.add(i, *deps)
    try:
        graph.prepare()
    except graphlib.CycleError:
        # Independent columns can still be evaluated.
        pass
    while graph.is_active():
        for i in graph.get_ready():
            try:
                values = _formula(rows,live[i],header,len(columns))
            except (ValueError, ArithmeticError) as exc:
                issues[str(i)] = str(exc)
                values = [""] * (len(rows)-start)
            for row, value in zip(rows[start:], values):
                row[i] = value
            updates[str(i)] = values
            graph.done(i)
    for i in live:
        if str(i) not in updates:
            issues[str(i)] = "存在循环引用或依赖循环列。"
            updates[str(i)] = [""] * (len(rows)-start)
            for row in rows[start:]:
                row[i] = ""
    return updates, issues


def _quantity(column):
    value=column.get("quantity","")
    if not isinstance(value,str):
        raise ValueError("列物理量必须是字符串。")
    text=value.strip()
    if len(text)>48 or any(unicodedata.category(c) in ("Cc","Cf","Cs","Zl","Zp") for c in value):
        raise ValueError("列物理量最多 48 个字符，不能包含换行或控制字符。")
    return text


def _read_quantities(columns):
    # Only normalize the copy just decoded from a saved sheet or draft.
    if not isinstance(columns,list) or any(not isinstance(c,dict) for c in columns):
        raise ValueError("列定义无效。")
    for column in columns:
        if "quantity" in column:
            text=_quantity(column)
            if text:
                column["quantity"]=text
            else:
                del column["quantity"]


def draft(db, asset, action, state=None, *, expected=None, versioned=False):
    path = db.path.with_suffix(db.path.suffix+".drafts")
    if not path.exists() and action != "draft" and expected is None:
        return (None,"") if versioned else None
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS sheets(
            project TEXT, asset TEXT, sha TEXT, data TEXT, PRIMARY KEY(project,asset,sha))""")
        key = asset["project"],asset["id"],asset["sha256"]
        where = " WHERE project=? AND asset=? AND sha=?"
        if expected is not None or action=="open":
            if action!="open":
                conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT data FROM sheets"+where,key).fetchone()
            token = hashlib.sha256(row[0].encode()).hexdigest() if row else ""
            if expected is not None and token!=expected:
                raise ValueError("草稿已在其他窗口更新，请重新打开，避免覆盖。")
            if action=="open":
                value=json.loads(row[0]) if row else None
                if value is not None:
                    _read_quantities(value.get("columns"))
                return (value,token) if versioned else value
        if action == "discard":
            conn.execute("DELETE FROM sheets"+where,key)
        elif action == "draft":
            content=json.dumps(state,ensure_ascii=False,separators=(",",":"))
            conn.execute("INSERT OR REPLACE INTO sheets VALUES(?,?,?,?)",(*key,content))
            return hashlib.sha256(content.encode()).hexdigest()


def original(asset, meta):
    if asset.get("suffix") == ".xlsx":
        from .excel_tables import extract
        return extract(asset)[0]
    if "sheet" in meta:
        return list(csv.reader(io.StringIO(asset["content"].decode("utf-8-sig"),newline=""),strict=True))
    return [row for _,row in records(asset["content"])]


def _legend_name(column):
    """Optional display text, never a record key or physical quantity."""
    name = column.get("legendName", "")
    if not isinstance(name, str):
        raise ValueError("图例显示名必须是文字。")
    name = name.strip()
    if not name:
        return ""
    if column["role"] not in ("Y", "右Y"):
        raise ValueError("仅 Y 或右Y 列可设置图例显示名。")
    # Matplotlib suppresses handles whose label starts with an underscore.
    if len(name) > 16 or not name.isprintable() or name.startswith("_"):
        raise ValueError("图例显示名仅支持 16 个以内的可见字符，不能以下划线开头。")
    return name


def _y_offset(column):
    """A display translation in the selected Y column's own units."""
    value = column.get("yOffset", 0)
    try:
        valid = type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        valid = False
    if not valid:
        raise ValueError("曲线纵向偏移须为有限数值。")
    if value and column["role"] not in ("Y", "右Y"):
        raise ValueError("只有 Y 或右Y 列可以设置非零纵向偏移。")
    return value


def handle(db,body):
    if body.get("action") in ("page","stage"):
        return sheet_pages.exchange(db,body,validate)
    project = body["project"]
    asset = db.asset(project,body["asset"])
    if asset["kind"]!="table":
        raise ValueError("当前编辑器仅支持普通数据表。")
    if hashlib.sha256(asset["content"]).hexdigest()!=asset["sha256"]:
        raise ValueError("原件校验失败。")
    action = body.get("action","open")
    if action=="open":
        meta = json.loads(asset["metadata"])
        rows=original(asset,meta)
        validate(rows)
        if "sheet" in meta:
            _read_quantities(meta["sheet"].get("columns"))
        current,revision=draft(db,asset,"open",versioned=True)
        source_layout = (meta.get("mapping") or {}).get("table")
        reply=dict(rows=rows,sha256=asset["sha256"],sheet=meta.get("sheet", source_layout),draft=current)
        origin = meta.get("derivation") or {}
        if origin.get("method") == "series_trend":
            from .series_trend import table_columns
            reply["sheet"] = table_columns(db, asset, origin, rows[0])
        if body.get("paged") is True:
            source=dict(body,sha256=asset["sha256"])
            reply.update(pageSize=sheet_pages.PAGE,revision=revision)
            sheet_pages.split(db,source,reply,"rows")
            if current:
                sheet_pages.split(db,source,current,"rows")
        return reply
    rows = body.get("rows")
    if action=="formula":
        return {"values":formula(rows,body.get("expression"),body.get("header",False))}
    if action not in ("save","draft","discard") or body.get("sha256")!=asset["sha256"]:
        raise ValueError("请重新打开原件并确认保存版本。")
    expected=body.get("revision")
    if expected is not None and not isinstance(expected,str):
        raise ValueError("无效的草稿版本。")
    if action=="discard":
        try:
            draft(db,asset,action,expected=expected)
        except ValueError:
            if body.get("closing") is True:
                return {"discarded":False}
            raise
        return {"discarded":True}
    if expected is not None and "changes" not in body and action=="save":
        draft(db,asset,"open",expected=expected)
    if "changes" in body:
        if expected is None or rows is not None:
            raise ValueError("请指定草稿版本和分块清单。")
        current=draft(db,asset,"open",expected=expected)
        base=current["rows"] if current else original(asset,json.loads(asset["metadata"]))
        rows=sheet_pages.merge(db,body,base)
    width = validate(rows)
    header = body.get("header",False)
    columns = body.get("columns")
    if type(header) is not bool or not isinstance(columns,list) or len(columns)!=width:
        raise ValueError("列定义无效。")
    clean = []
    for column in columns:
        if not isinstance(column,dict) or column.get("role") not in ("X","Y","右Y","Z","误差","标签","分组","备注","普通"):
            raise ValueError("列角色无效。")
        unit = column.get("unit","")
        expr = column.get("formula","")
        if not isinstance(unit,str) or len(unit)>48 or not isinstance(expr,str) or len(expr)>256:
            raise ValueError("列单位或公式无效。")
        live = column.get("live",False)
        digits = column.get("digits")
        if type(live) is not bool or (live and not expr.strip()):
            raise ValueError("联动公式不能为空。")
        if digits is not None and (type(digits) is not int or not 1 <= digits <= 15):
            raise ValueError("有效数字应为 1–15 位。")
        line, markers = column.get("line",1.35), column.get("markers",False)
        color = column.get("color")
        if type(line) not in (int,float) or not .5 <= line <= 4 or type(markers) is not bool:
            raise ValueError("曲线样式无效。")
        if color is not None and (type(color) is not int or not 0 <= color < 6):
            raise ValueError("曲线颜色无效。")
        axes=column.get("axes",{})
        if not isinstance(axes,dict) or any(k not in ("xLog","yLog","xReverse","yReverse","y2Log","y2Reverse")
                                            or type(v) is not bool for k,v in axes.items()):
            raise ValueError("坐标轴配置无效。")
        clean.append(dict(role=column["role"],unit=unit,formula=expr,live=live,digits=digits,axes=axes,
                          line=line,markers=markers,color=color))
        dash = column.get("dash","solid")
        opacity = column.get("opacity",1)
        marker = column.get("marker","circle")
        if (dash not in ("solid","dash","dot","dashdot") or
                marker not in ("circle","square","triangle","diamond","cross") or
                type(opacity) not in (int,float) or not .1<=opacity<=1):
            raise ValueError("线型、标记或透明度无效。")
        clean[-1].update(dash=dash,opacity=opacity,marker=marker)
        quantity = _quantity(column)
        if quantity:
            clean[-1]["quantity"] = quantity
        alias = _legend_name(column)
        if alias:
            clean[-1]["legendName"] = alias
        offset = _y_offset(column)
        if offset:
            clean[-1]["yOffset"] = offset
        if "limits" in column:
            clean[-1]["limits"] = sheet_limits.parse(column["limits"], axes)
        if "ticks" in column:
            clean[-1]["ticks"]=plot_marks.ticks(column["ticks"],axes)
        if column.get("marks") is not None:
            clean[-1]["marks"] = plot_marks.parse(column["marks"])
        if "uncertainty" in column:
            clean[-1]["uncertainty"] = column["uncertainty"]
    uncertainty_pairs(clean)
    updates,issues = recalculate(rows,clean,header)
    if issues and action=="save":
        key = next(iter(issues))
        raise ValueError(f"C{int(key)+1} 待重算，{issues[key]}")
    if action == "save":
        validate_measurements(rows, clean, header)
    buf=io.StringIO(newline="")
    csv.writer(buf,quoting=csv.QUOTE_ALL).writerows(rows)
    payload=buf.getvalue().encode("utf-8-sig")
    if len(payload)>32*1024*1024:
        raise ValueError("保存的表格不能超过 32 MiB。")
    sheet=dict(parent=asset["id"],source_sha256=asset["sha256"],header=header,columns=clean)
    if action=="draft":
        reply={"saved":True,"updates":updates,"issues":issues}
        if "changes" in body and updates and len(rows)>sheet_pages.PAGE:
            reply["updates"]={}
            part={"keys":list(updates),"rows":list(zip(*updates.values()))}
            sheet_pages.split(db,body,part,"rows")
            reply["computed"]=part
        revision=draft(db,asset,action,dict(rows=rows,columns=clean,header=header,issues=issues),
                       expected=expected)
        if expected is not None:
            reply["revision"]=revision
        return reply
    name=asset["name"].rsplit(".",1)[0][:70]+"_派生_"+uuid4().hex[:10]+".csv"
    saved = db.import_file(project,name,"table",payload,
                           conditions=json.loads(asset["metadata"]).get("conditions"),sheet=sheet)
    try:
        draft(db,asset,"discard",expected=expected)
    except (sqlite3.Error,ValueError):
        saved["draft_warning"] = "派生表已保存，旧草稿清理失败。"
    return saved


def sheet_result(asset, plot):
    """Publish only a saved revision. Keep blanks and original row order."""
    meta = json.loads(asset["metadata"])
    sheet = meta.get("sheet")
    if not sheet:
        raise ValueError("请先编辑并保存派生表。")
    content = asset["content"]
    if hashlib.sha256(content).hexdigest()!=asset["sha256"]:
        raise ValueError("派生表校验失败。")
    rows = list(csv.reader(io.StringIO(content.decode("utf-8-sig"),newline=""),strict=True))
    width = validate(rows)
    columns = sheet["columns"]
    _read_quantities(columns)
    if width != len(columns):
        raise ValueError("列定义与数据不符。")
    # Restored sheets also need validation, independent of the editor's save path.
    offsets = [_y_offset(col) for col in columns]
    aliases = [_legend_name(col) for col in columns]
    titles = rows.pop(0) if sheet["header"] else [""]*width
    if not rows:
        raise ValueError("表头下没有可用记录。")

    def label(i):
        unit = columns[i]["unit"]
        return f"C{i+1} {titles[i]}".strip() + (f" ({unit})" if unit else "")

    def number(raw):
        try:
            value = float(raw)
            if math.isfinite(value):
                return value
        except ValueError:
            pass
        return None

    names = [label(i) for i in range(width)]
    numeric = {i for i,col in enumerate(columns) if col["role"] in ("X","Y","右Y","Z","误差") or col.get("live")}
    records = []
    for row in rows:
        record = {}
        for i,s in enumerate(row):
            v = number(s) if i in numeric else None
            record[names[i]] = v if v is not None else s
        records.append(record)
    params = dict(columns=columns,header=sheet["header"],source_asset=sheet["parent"],
                  source_sha256=sheet["source_sha256"])
    data = dict(rows=records,warnings=[],summary=f"派生数据表 · {len(rows)} 行 × {width} 列")
    pairs = uncertainty_pairs(columns)
    if pairs:
        validate_measurements(rows, columns, False)
        data["sheet_uncertainty"] = {names[i]: rule for i, rule in pairs.items()}
    if not plot:
        return params,data
    xs = [i for i,col in enumerate(columns) if col["role"]=="X"]
    ys = [i for i,col in enumerate(columns) if col["role"] in ("Y","右Y")]
    units = {}
    for i in ys:
        role, value = columns[i]["role"], columns[i]["unit"].strip()
        if units.setdefault(role, value) != value:
            raise ValueError(f"{role} 列单位不一致，无法共轴出图。请用右Y分配第二种单位。")
    if len(xs)!=1 or "Y" not in units:
        raise ValueError("请指定一列 X 和至少一列左轴 Y。")
    unit = units["Y"]
    errors = {i for i,col in enumerate(columns) if col["role"]=="误差"}
    if any(i-1 not in ys or columns[i]["unit"].strip() not in ("",columns[i-1]["unit"].strip()) for i in errors):
        raise ValueError("误差列应紧跟对应 Y 列，单位应一致。")
    x = [number(row[xs[0]]) for row in rows]
    axes=columns[xs[0]].get("axes",{})
    if axes.get("xLog") and any(v is not None and v<=0 for v in x):
        raise ValueError("对数 X 轴要求横坐标为正数。")
    curves = []
    for index,i in enumerate(ys):
        col = columns[i]
        y = [number(row[i]) for row in rows]
        valid = [a for a,b in zip(x,y) if a is not None and b is not None]
        if len(set(valid))<2:
            raise ValueError(f"C{i+1} 至少需要两个不同的有效横坐标。")
        if len(valid)!=len(x):
            data["warnings"].append(f"C{i+1} 有 {len(x)-len(valid)} 个无效点，按断线显示。")
        curve = dict(x=x,y=y,label=names[i],line=col.get("line",1.35),
                     color=col.get("color") if col.get("color") is not None else index%6,
                     markers=col.get("markers",False),marker=col.get("marker","circle"),
                     dash=col.get("dash","solid"),opacity=col.get("opacity",1))
        if aliases[i]:
            curve["legendName"] = aliases[i]
        if i+1 in errors:
            err = []
            for n,row in enumerate(rows,1+int(sheet["header"])):
                value = number(row[i+1])
                if row[i+1].strip() and (value is None or value<0):
                    raise ValueError(f"第 {n} 行 C{i+2} 误差需要非负有限数。")
                err.append(value)
            curve["errors"] = err
            if None in err:
                data["warnings"].append(f"C{i+2} 缺失 {err.count(None)} 项误差，对应点不画误差棒。")
        side = "right" if col["role"]=="右Y" else "left"
        if "右Y" in units:
            curve["side"] = side
        offset = offsets[i]
        if offset:
            # Only curve.y is translated. Rows and absolute errors retain their
            # original measurements, even for plots with fixed or broken axes.
            for n, value in enumerate(y):
                if value is None:
                    continue
                shifted = value + offset
                error = (curve["errors"][n] or 0) if "errors" in curve else 0
                if not math.isfinite(shifted-error) or not math.isfinite(shifted+error):
                    raise ValueError(f"C{i+1} 纵向偏移后数值或误差棒超出有限范围，请调整偏移或单位。")
                y[n] = shifted
            curve["yOffset"] = offset
            signed = f"{offset:+}".removesuffix(".0")
            curve["label"] += f" [ΔY={signed}]"
            data.setdefault("display_offsets", []).append(
                dict(column=i+1, offset=offset, unit=col["unit"], side=side))
        if axes.get("y2Log" if col["role"]=="右Y" else "yLog"):
            for n,v in enumerate(y):
                error = curve["errors"][n] if "errors" in curve else 0
                if v is not None and v-(error or 0)<=0:
                    raise ValueError(f"C{i+1} 对数 Y 轴要求数值及误差下界为正。")
        curves.append(curve)
    if "右Y" in units:
        data["ylabel_right"] = units["右Y"] or "右Y"
    # Physical quantity is explicit metadata. Do not derive it from the
    # legend, which may include a display offset, units and a column number.
    data["axis_columns"] = {
        axis: [dict(column=i+1,title=titles[i],quantity=col.get("quantity",""),unit=col["unit"].strip())
               for i,col in enumerate(columns) if col["role"]==role]
        for axis,role in (("x","X"),("y","Y"),("y2","右Y"))
    }
    data["ticks"]=columns[xs[0]].get("ticks",{})
    data["xunit"]=columns[xs[0]]["unit"].strip()
    data["yunit"]=unit
    marks=columns[xs[0]].get("marks")
    if marks:
        data["marks"] = marks
        data["mark_range"] = list(plot_marks.validate(marks,curves,axes))
        if any(m["kind"]=="inset" for m in marks) and "右Y" in units:
            data["warnings"].append("局部放大图仅绘制左 Y 轴曲线。")
        for m in marks:
            if m["kind"]=="break":
                data["warnings"].append(f"断轴隐藏 X 开区间 ({m['x']}, {m['end']})，数据表仍含全部记录。")
    data.update(series=curves,sheet_plot=True,axes=axes,axis=names[xs[0]],ylabel=unit or "Y",
                summary=f"数据表联动图 · {len(ys)} 条曲线 · {len(rows)} 行")
    if data.get("display_offsets"):
        data["summary"] += "（图形含纵向偏移，读数见原表）"
    limits = columns[xs[0]].get("limits", {})
    data["plot_limits"] = sheet_limits.resolve(data, limits)
    if limits:
        data["warnings"].append("图件使用固定出图范围，逐点表仍保留全部数据。")
    return params,data
