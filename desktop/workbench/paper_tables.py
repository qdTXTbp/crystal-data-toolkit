"""Versioned, project-scoped three-line tables derived from saved results."""
from hashlib import sha256
import csv
import io
import json
import re
from decimal import Decimal

from tablekit import format_uncertainty
from .result_tables import coordinate_columns, headers, matrix, display
from .store import input_record, pack


def text(value, limit, name, optional=False):
    if not isinstance(value,str) or len(value)>limit or not value.isprintable() or (not optional and not value.strip()):
        raise ValueError(f"{name}请填写单行文本，最多 {limit} 个字符。")
    return value.strip()


_UNIT_END = re.compile(r"(\s*(?:\[(?P<bracket>[^\[\]]+)\]|（(?P<wide>[^（）]+)）|\((?P<plain>[^()]+)\)))$")
# Aliases may rename columns, never change the scale of their numerical
# values. Include concentration, density and inverse-length spellings.
_UNIT_ATOM = (r"(?:[kcdmnμµupfMG]?(?:m|g|V|A|Pa|Hz|s|W|L|l|mol|rad|K|eV)|Å|"
              r"°[CF]?|(?:wt\.?|mol|at\.?)?\s*%|‰|ppm|ppb|a\.?u\.?|无量纲)"
              r"(?:[⁻⁺]?[¹²³⁴⁵⁶⁷⁸⁹⁰]+|\^?[−-]?[123])?")
_COMMON_UNIT = re.compile(_UNIT_ATOM + r"(?:(?:\s*[/·⋅]\s*|\s+)" + _UNIT_ATOM + r"){0,3}")


def unit_suffix(heading, column_unit=""):
    """Keep the original unit spelling, including nested parentheses in saved units."""
    unit = column_unit.strip()
    if unit and heading.endswith(f" ({unit})"):
        return f" ({unit})"
    match = _UNIT_END.search(heading)
    if not match or not heading[:match.start()].strip():
        return ""
    candidate = next(v for v in match.groupdict().values() if v is not None).strip()
    # Existing exports use ' (unit)'. Preserve this convention for compound
    # units, but don't misinterpret descriptions such as 原谱（同网格）.
    if match[1].startswith(" (") or _COMMON_UNIT.fullmatch(candidate):
        return match[1]
    return ""


def paper_heading(field, alias):
    if not alias:
        return field["heading"]
    suffix = field.get("unit_suffix", "").strip()
    if not suffix:
        return alias
    if alias.endswith(suffix):
        return alias
    typed = unit_suffix(alias).strip()
    if typed and typed[1:-1].strip() == suffix[1:-1].strip():
        return alias
    if typed and _COMMON_UNIT.fullmatch(typed[1:-1].strip()):
        raise ValueError(f"列名「{alias}」的单位与原列 {suffix} 不一致。请只修改名称，换算须在源表完成。")
    return f"{alias} {suffix}"


def fields_for(record):
    data=record["data"]
    keys=list(dict.fromkeys(k for row in data.get("rows",[]) for k in row))
    if not keys or record["operation"]=="paper_table":
        raise ValueError("请选择包含表格行的原始分析结果。")
    pairs={}
    if record["operation"]=="quantitation" and {"predicted","uncertainty"} <= set(keys):
        pairs["predicted"]="uncertainty"
    if record["operation"]=="fit":
        pairs={k:k+"_err" for k in keys if k+"_err" in keys}
    if "raw_y" in keys and "raw_y_error" in keys:
        pairs["raw_y"]="raw_y_error"
    columns=record["params"].get("columns",[])
    if record["operation"].startswith("sheet_") and len(columns)==len(keys):
        for i,col in enumerate(columns):
            if i and col.get("role")=="误差" and columns[i-1]["role"] in ("Y","右Y","Z"):
                if col.get("unit","").strip() in ("",columns[i-1].get("unit","").strip()):
                    pairs[keys[i-1]]=keys[i]
    schema={k:dict(key=k,heading=h,error=pairs.get(k)) for k,h in zip(keys,headers(data,keys))}
    for i, field in enumerate(schema.values()):
        explicit = columns[i].get("unit", "") if len(columns) == len(keys) and record["operation"].startswith("sheet_") else ""
        suffix = unit_suffix(field["heading"], explicit)
        if suffix:
            field["unit_suffix"] = suffix.strip()
    if record["operation"] in ("sheet_table","sheet_plot","sheet_grid") and data.get("sheet_uncertainty"):
        from .tables import uncertainty_pairs
        rules=uncertainty_pairs(columns)
        if len(columns)!=len(keys) or {keys[i]:r for i,r in rules.items()}!=data["sheet_uncertainty"]:
            raise ValueError("结果版本与不确定度列定义不一致。")
        for i,rule in rules.items():
            schema[keys[i]]["uncertainty"]=rule
    return schema


def sheet_rows(source, record):
    # The verified CSV keeps decimal ties and trailing zeros lost in binary floats.
    sheet=json.loads(source["metadata"]).get("sheet",{})
    if (sheet.get("columns")!=record["params"].get("columns") or
            sheet.get("header")!=record["params"].get("header")):
        raise ValueError("数据表版本与结果列定义不一致。")
    reader=csv.reader(io.StringIO(source["content"].decode("utf-8-sig"),newline=""),strict=True)
    if sheet["header"]:
        next(reader,None)
    count=0
    for count,row in enumerate(reader,1):
        if len(row)!=len(sheet["columns"]):
            raise ValueError("数据表列数与结果不符。")
        yield row
    if count!=len(record["data"]["rows"]):
        raise ValueError("数据表行数与结果不符。")


def validate_fields(spec, available):
    if spec is None:
        spec=[dict(key=k) for k in available]
    if not isinstance(spec,list) or not spec or len(spec)>len(available):
        raise ValueError("请至少选择一列结果。")
    seen=set()
    clean=[]
    for field in spec:
        if not isinstance(field,dict) or not isinstance(field.get("key"),str):
            raise ValueError("列设置无效。")
        key=field["key"]
        if key in seen or key not in available:
            raise ValueError("结果中不存在指定列或重复选择了列。")
        seen.add(key)
        alias=text(field.get("alias",""),60,"列名",True)
        places=field.get("decimals")
        if places is not None and (type(places) is not int or not 0<=places<=12):
            raise ValueError("小数位须为 0–12 或保留原值。")
        clean.append(dict(key=key,alias=alias,decimals=places))
    return clean


def printed(value, places):
    if value is None or isinstance(value,str) and not value.strip():
        return "—"
    if places is not None and type(value) in (float,int):
        return display(float(value),places)
    return str(value)


def compose(db, project, asset, options, inputs, *, preview=False):
    ids=options.get("sources")
    if (not isinstance(ids,list) or not 1<=len(ids)<=32 or
            any(not isinstance(k,str) for k in ids) or len(set(ids))!=len(ids)):
        raise ValueError("请选择 1–32 个不同的结果版本。")
    from . import paper_sources
    owners=paper_sources.owners(project,ids,options)
    first=db.result(project,ids[0])
    models=set()
    qualified=bool(owners) or first["operation"] in ("quantitation","pls")
    samples={}
    if qualified:
        with db.connect() as conn:
            samples=dict(conn.execute("SELECT id,name FROM projects"))
    if first["asset"]!=asset["id"]:
        raise ValueError("首个结果必须属于当前数据文件。")
    schema=fields_for(first)
    mode=options.get("mode","separate")
    digits=options.get("digits",2)
    if mode not in ("separate","bracket","plusminus","sheet") or type(digits) is not int or digits not in (1,2):
        raise ValueError("无效的不确定度设置。")
    title=text(options.get("title","样品分析结果"),100,"表题")
    note=text(options.get("note",""),240,"表注",True)
    fields=validate_fields(options.get("fields"),schema)
    combine={s["key"]:schema[s["key"]]["error"] for s in fields
             if mode!="separate" and schema[s["key"]]["error"]
             and (mode!="sheet" or "uncertainty" in schema[s["key"]])}
    if mode=="sheet" and not combine:
        raise ValueError("请选择至少一列已设置不确定度显示的估计值。")
    visible=[s for s in fields if s["key"] not in combine.values()]
    headings=["来源记录" if any(v["heading"]=="样品" for v in schema.values()) else "样品"]
    for f in visible:
        headings.append(paper_heading(schema[f["key"]], f["alias"]))
    if len(set(headings))!=len(headings):
        raise ValueError("显示表头重复，请修改列名。")
    given=options.get("labels",{})
    if not isinstance(given,dict) or given.keys()-set(ids):
        raise ValueError("样品名称与选中的结果不符。")
    labels={}
    warnings=[]
    shown,raw,sources=[],[],[]
    total=0
    required=list(dict.fromkeys(k for s in visible for k in (s["key"],combine.get(s["key"])) if k))
    verified_inputs={v["id"]:v for v in inputs}
    def verify(item, fallback):
        key=item["id"]
        owner=item.get("project",fallback)
        if key not in verified_inputs:
            verified_inputs[key]=input_record(db.asset(owner,key))
            verified_inputs[key]["project"]=owner
            inputs.append(verified_inputs[key])
        if (owner!=verified_inputs[key].get("project",project)
                or item["sha256"]!=verified_inputs[key]["sha256"]):
            raise ValueError("来源文件与结果记录不一致。")
    for index,source_id in enumerate(ids,1):
        owner=owners.get(source_id,project)
        record=first if index==1 else db.result(owner,source_id)
        data=record["data"]
        trace=record["params"].get("provenance",{})
        checksum=sha256(pack(data).encode()).hexdigest()
        if trace.get("output_sha256") and trace["output_sha256"]!=checksum:
            raise ValueError(f"第 {index} 个结果的校验值不一致。")
        if record["operation"]!=first["operation"] or data.get("axis")!=first["data"].get("axis"):
            raise ValueError("只可合并同一分析方法、相同横轴物理量与单位的结果。")
        if qualified and (trace.get("output_sha256")!=checksum or not trace.get("version")):
            raise ValueError("跨样品或定量合并须使用可追溯的结果版本。")
        calibration=paper_sources.calibration(db,record,first)
        if calibration:
            models.add(calibration["model_sha256"])
        available=fields_for(record)
        for k in required:
            if k not in available or schema[k]["heading"]!=available[k]["heading"] or (
                    k in combine and available[k]["error"]!=combine[k]):
                raise ValueError(f"第 {index} 个结果缺少匹配的列、单位或误差关系，{schema[k]['heading']}。")
        if mode=="sheet" and any(schema[k].get("uncertainty")!=available[k].get("uncertainty")
                                  for k in required):
            raise ValueError(f"第 {index} 个结果的不确定度显示规则不一致，请统一列设置或指定合并格式。")
        if any(data.get(k)!=first["data"].get(k) for k in ("ylabel","ylabel_right","normalization")):
            raise ValueError("纵轴单位或归一化条件不同，不能直接合并。")
        source=asset if record["asset"]==asset["id"] else db.asset(owner,record["asset"])
        source_info=input_record(source)
        verify(source_info,owner)
        for item in trace.get("inputs",[]):
            verify(item,owner)
        ancestor=source
        lineage=[]
        visited={source["id"]}
        while True:
            sheet=json.loads(ancestor["metadata"]).get("sheet")
            if not sheet or not sheet.get("parent"):
                break
            parent=sheet["parent"]
            if parent in visited:
                raise ValueError("表格版本链存在重复来源。")
            visited.add(parent)
            verify({"id":parent,"sha256":sheet["source_sha256"]},owner)
            lineage.append(dict(id=parent,sha256=sheet["source_sha256"]))
            ancestor=db.asset(owner,parent)
        version=trace.get("version")
        default=f"{index} · {source['name'][:54]} v{version or '?'}"
        if owners:
            default=f"{index} · {samples[owner][:28]} · {source['name'][:32]} v{version}"
        label=text(given.get(source_id,default),80,"样品名称")
        if label in labels.values():
            raise ValueError("样品名称重复，请区分文件或版本。")
        labels[source_id]=label
        count=len(data["rows"])
        sources.append(dict(result=source_id,version=version,method=record["operation"],
                            asset=record["asset"],name=source["name"],sha256=source_info["sha256"],
                            output_sha256=checksum,ancestors=lineage,label=label,first=total+1,count=count))
        if qualified:
            sources[-1].update(project=owner,sample=samples[owner])
        if calibration:
            sources[-1]["calibration"]=calibration
        total+=count
        if total*(len(required)+3)>3000000 or total>1000000:
            raise ValueError("合并结果过大，请减少样品或列数。")
        warnings.extend(f"{label} · {w}" for w in data.get("warnings",[]))
        absent=0
        _,values=matrix(data)
        positions={k:i for i,k in enumerate(available)}
        exact=sheet_rows(source,record) if mode=="sheet" else None
        for n,row in enumerate(values,1):
            original=next(exact,None) if exact is not None else None
            if exact is not None and original is None:
                raise ValueError("数据表行数与结果不符。")
            line=[label]
            for f in visible:
                key=f["key"]
                v=row[positions[key]]
                value=printed(v,f["decimals"])
                if key in combine:
                    sigma=row[positions[combine[key]]]
                    if original is not None:
                        v=original[positions[key]].strip()
                        sigma=original[positions[combine[key]]].strip()
                        value=v or "—"
                    if sigma is None or isinstance(sigma,str) and not sigma.strip():
                        if value!="—":
                            absent+=1
                    elif value!="—":
                        try:
                            if mode=="sheet":
                                rule=schema[key]["uncertainty"]
                                value=(format_uncertainty(v,sigma,rule["digits"],rule["mode"])
                                       if Decimal(sigma) else f"{v} ± 0")
                            else:
                                value=format_uncertainty(v,sigma,digits,mode)
                        except ValueError as exc:
                            raise ValueError(f"{label} 第 {n} 行 {key}，{exc}") from exc
                line.append(value)
            if not preview or len(shown)<30:
                shown.append(dict(zip(headings,line)))
            if not preview:
                raw.append([label,source_id,n,*[original[positions[k]] if original is not None
                                                else data["rows"][n-1].get(k) for k in required]])
        if exact is not None and next(exact,None) is not None:
            raise ValueError("数据表行数与结果不符。")
        if absent:
            warnings.append(f"{label} · {absent} 个估计值缺少不确定度，仅显示估计值。")
    if owners:
        warnings.append("此表引用其他项目。导出项目包将同时带出关联项目，请先核对共享范围。")
    if models:
        q=first["data"][first["operation"]]
        warnings.append(f"定量组分 {q['analyte']}，单位 {q['unit']}。各行保留原始质控判定，未报告的浓度不补零。")
        if len(models)>1:
            warnings.append("此表包含不同的标定模型，仅逐项列示，不能据此合并估计或推断可比性。")
        if "predicted" in combine:
            warnings.append("反算浓度的配对误差仅为单次响应标准误估计，未涵盖配标、空白及系统误差。")
    elif len(ids)>1:
        warnings.append("按选择顺序逐行合并，行号不代表峰配对。比较前请核对实验条件和处理参数。")
    if mode!="separate" and not combine:
        warnings.append("未找到可配对的误差列，保留独立列。")
    spec=dict(sources=ids,labels=labels,fields=fields,mode=mode,digits=digits,title=title,note=note)
    if owners:
        spec["source_projects"]=owners
    if preview:
        return dict(fields=list(schema.values()),headings=headings,rows=list(shown),count=total,
                    warnings=warnings,labels=labels,combined=combine)
    info=dict(title=title,note=note,sources=sources,headings=headings,combined=combine,
              raw_head=[headings[0],"结果 ID","源行号",*[schema[k]["heading"] for k in required]],raw_rows=raw)
    if qualified:
        info["qualified_sources"]=True
    if mode=="sheet":
        info["sheet_uncertainty"]={k:schema[k]["uncertainty"] for k in combine}
    return spec,dict(summary=f"{title} · {len(ids)} 个结果 · {total} 行",rows=shown,
                     paper_table=info,warnings=warnings)


def _column_groups(head, groups):
    """Validate opt-in bands. Each band must retain the leading row key."""
    if groups is None:
        # A derived paper table may prepend a sample or a source identifier.
        # Infer only exact headings. Renamed, generic and partial tables keep
        # the regular layout unless their producer explicitly opted in.
        for suffix, split in (
                (["位点", "U¹¹ (Å²)", "U²² (Å²)", "U³³ (Å²)", "U¹² (Å²)", "U¹³ (Å²)", "U²³ (Å²)"], 4),
                (["位点", "配位数", "平均键长 (Å)", "键价和 (v.u.)", "体积 (Å³)", "体积畸变", "非球形度", "偏心率"], 5)):
            if list(head[-len(suffix):]) == suffix:
                first = len(head) - len(suffix)
                return [list(range(first + split)),
                        list(range(first + 1)) + list(range(first + split, len(head)))]
        return None
    if (not isinstance(groups, list) or not 1 <= len(groups) <= 8 or
            any(not isinstance(g, list) or not 2 <= len(g) <= len(head) or
                not all(type(k) is int and 0 <= k < len(head) for k in g) or
                g[0] != 0 or len(g) != len(set(g)) for g in groups) or
            set().union(*groups) != set(range(len(head)))):
        raise ValueError("每段表格须保留首列标识，所有段合计须覆盖全部列。")
    coord = coordinate_columns(head)
    if coord is not None:
        xyz = list(range(coord, coord+3))
        for g in groups:
            if set(g).intersection(xyz) and (coord not in g or g[g.index(coord):g.index(coord)+3] != xyz):
                raise ValueError("同一位点的分数坐标 x、y、z 须在一段内依次列出。")
    return groups


def page_layout(paper, head, rows, cfg, max_height=350, *, total_rows=None, groups=None):
    """Keep complete column sets for related measurements on a narrow page.

    An optional list of zero-based column groups controls the fallback. Try
    the whole table first. If it is too wide, repeat the key next to each
    group and display exactly the same row range in every band. The workbook
    and machine-readable exports always retain their original full matrix.
    """
    groups = _column_groups(head, groups if groups is not None else paper.get("table_groups"))
    if not groups:
        return _single_layout(paper, head, rows, cfg, max_height, total_rows=total_rows)
    visible = rows[:64]
    total = len(rows) if total_rows is None else total_rows
    if any(len(row) != len(head) for row in visible):
        raise ValueError("表格行与表头列数不一致，请先核对来源数据。")

    def make_part(indices, first, last, size):
        info = {"title": paper["title"] if first else "", "note": paper["note"] if last else ""}
        style = dict(cfg, font=size, footnote=cfg.get("footnote", "") if last else "")
        return _single_layout(info, [head[i] for i in indices],
                              [[row[i] for i in indices] for row in visible],
                              style, 1e6, row_limit=64, keep_units=True)

    whole = make_part(range(len(head)), True, True, cfg["font"])
    if len(whole["widths"]) == len(head):
        parts = [whole]
    else:
        def split(size):
            return [make_part(g, i == 0, i == len(groups)-1, size) for i,g in enumerate(groups)]
        parts = split(cfg["font"])
        size = min(part["size"] for part in parts)
        if any(part["size"] != size for part in parts):
            parts = split(size)
        if any(len(p["widths"]) != len(g) for p,g in zip(parts, groups)):
            raise ValueError("分段后仍无法完整显示各列，请改用双栏或减少小数位。")
    for part in parts:
        if any(cell[-1:] == ["…"] for cells,_ in part["lines"] for cell in cells):
            raise ValueError("表中有过长的标识或数值，请增大版宽或缩短标签。")
    # All parts initially have all visible rows. Remove a row from every
    # part together, accounting for a single continuation note on the last.
    from matplotlib.backends.backend_agg import RendererAgg
    from matplotlib.font_manager import FontProperties
    from .sc_fonts import wrap_measured
    renderer = RendererAgg(1, 1, 144)
    font = FontProperties(size=parts[-1]["size"])
    def measure(text):
        return renderer.get_text_width_height_descent(text, font, False)[0]*25.4/144
    for count in range(len(visible), 0, -1):
        more = []
        if count < total:
            more = wrap_measured(f"图示前 {count}/{total} 行，完整数据见工作簿。", measure,
                                 (cfg["width"]-6)/1.03)
        height = sum(p["height"] for p in parts) + len(more)*parts[-1]["pitch"]
        if height <= max_height:
            parts[-1]["footer"].extend(more)
            parts[-1]["height"] += len(more)*parts[-1]["pitch"]
            break
        for p in parts:
            p["height"] -= p["lines"].pop()[1]
    else:
        raise ValueError("当前版面无法同时显示完整分组，请增大图框或改用双栏。")
    if len(parts) == 1:
        return parts[0]
    return dict(parts[0], parts=parts, height=height, column_count=len(head), groups=groups)


def _single_layout(paper, head, rows, cfg, max_height=350, *, total_rows=None,
                   row_limit=16, keep_units=False):
    """Size table rows and columns in mm. Keep unabridged text in the data exports."""
    from matplotlib.backends.backend_agg import RendererAgg
    from matplotlib.font_manager import FontProperties
    renderer=RendererAgg(1,1,144)
    width=cfg["width"]-6
    size=cfg["font"]
    total_rows = len(rows) if total_rows is None else total_rows
    if not head or not rows:
        raise ValueError("没有可以排版的数据行。")
    coord = coordinate_columns(head)
    labels = list(head)
    if coord is not None:
        labels[coord:coord+3] = list("xyz")
    values=[labels,*rows[:row_limit]]
    padding=1.4
    while True:
        font=FontProperties(size=size)
        def measure(s):
            return renderer.get_text_width_height_descent(s,font,False)[0]*25.4/144
        widths=[max(measure(str(v)[:96]) for v in column)*1.06+2 for column in zip(*values)]
        if coord is not None:
            block = widths[coord:coord+3]
            # The spanner must fit even when the data are short integers.
            minimum = (measure("分数坐标") * 1.06 + 3) / 3
            widths[coord:coord+3] = [max(minimum, w) for w in block]
        if sum(widths) > width:
            # Numeric cells keep their digits. Wrap the headings before
            # reducing point size or omitting any trailing column.
            natural = widths
            min_header = measure("数据列") * 1.06 + 2
            widths = [min(natural[i], max(min_header, max(measure(str(v)[:96]) for v in column)*1.06+2))
                      for i, column in enumerate(zip(*values[1:]))]
            if keep_units:
                # Move units to their own line before breaking scientific
                # names or splitting an expression such as "(v.u.)".
                for i, label in enumerate(labels):
                    parts = re.split(r" (?=\([^()]*\)$)", str(label)[:96])
                    widths[i] = max(widths[i], max(map(measure, parts))*1.06 + 2)
            if coord is not None:
                widths[coord:coord+3] = [max(minimum, w) for w in widths[coord:coord+3]]
            if sum(widths) <= width:
                available = width - sum(widths)
                demand = sum(natural) - sum(widths)
                if demand:
                    widths = [w + available * (n - w) / demand for n, w in zip(natural, widths)]
        if coord is not None and sum(widths)>width and size<=6.5:
            # Preserve all seven site columns on a 70 mm page with six
            # decimal places. Trim gutters only after trying wider layouts.
            compact=[max(measure(str(v)[:96]) for v in column)*1.04+1 for column in zip(*values)]
            compact[coord:coord+3] = [max(minimum, w) for w in compact[coord:coord+3]]
            if sum(compact)<=width + 1e-6:
                widths, padding = compact, 1.
        if sum(widths)<=width + 1e-6 or size<=6:
            break
        size=max(6,size-.5)
    # Constrain very long labels and allow a wide table to continue in the workbook.
    widths=[min(v,width*.48) for v in widths]
    while len(widths)>2 and sum(widths)>width + 1e-6:
        widths.pop()
    if coord is not None and len(widths) < len(head):
        # Do not publish two of the three coordinates as though complete.
        raise ValueError("分数坐标表超过版宽。请改用双栏、减少小数位或精简附加列。")
    extra=(width-sum(widths))/len(widths)
    widths=[w+extra for w in widths]

    from .sc_fonts import wrap_measured
    def wrap(text, limit):
        return wrap_measured(text, measure, limit / 1.03, max_lines=8)

    pitch=size*25.4/72*1.45
    title=wrap(paper["title"],width*.95) if paper["title"] else []
    footer=[]
    for text in [paper["note"],cfg.get("footnote","")]:
        if text:
            footer.extend(wrap(text,width))
    lines=[]
    height=7+(len(title)+len(footer))*pitch
    for idx, row in enumerate(values):
        cells=[]
        for v, w in zip(row, widths):
            text = str(v)
            if idx == 0 and keep_units and measure(text)*1.03 > w-padding:
                text = re.sub(r" (?=\([^()]*\)$)", "\n", text)
            if idx == 0 and text in {"分数坐标 x", "分数坐标 y", "分数坐标 z"} and measure(text)*1.03 > w-1.4:
                text = "分数坐标\n" + text[-1] if measure("分数坐标")*1.03 <= w-1.4 else "分数\n坐标 " + text[-1]
            cells.append(wrap(text,w-padding))
        h=max(map(len,cells))*pitch+1.8
        if idx == 0 and coord is not None:
            h=max(h, 2*pitch+2.2)
        if height+h+pitch>max_height:
            break
        height+=h
        lines.append((cells,h))
    if len(lines)<2:
        raise ValueError("三线表版面过小，请增大子图或缩短表题与表注。")
    if len(lines)-1<total_rows or len(widths)<len(head):
        notice=f"图示前 {len(lines)-1}/{total_rows} 行、{len(widths)}/{len(head)} 列，完整数据见工作簿。"
        more=wrap(notice,width)
        footer.extend(more)
        height+=pitch*len(more)
    if height>max_height:
        raise ValueError("子图容纳不下续表提示，请增加子图高度。")
    return dict(size=size,pitch=pitch,lines=lines,height=height,widths=widths,title=title,footer=footer,coord=coord)


def draw_page(fig, layout, width, height):
    ax=fig.add_axes([0,0,1,1])
    ax.set_axis_off()
    ax.set_xlim(0,width)
    ax.set_ylim(height,0)
    top = 0.
    for part in layout.get("parts", (layout,)):
        _draw_part(ax, part, width, top)
        top += part["height"]


def _draw_part(ax, layout, width, top):
    size,pitch=layout["size"],layout["pitch"]
    y=top+2
    for title in layout["title"]:
        ax.text(width/2,y+pitch*.5,title,ha="center",va="center",fontsize=size,weight="bold")
        y+=pitch
    y+=1
    ax.hlines(y,3,width-3,lw=1,color="black")
    coord = layout.get("coord")
    for i,(cells,h) in enumerate(layout["lines"]):
        x=3
        for j,(cell,w) in enumerate(zip(cells,layout["widths"])):
            if coord is not None:
                if i == 0 and j == coord:
                    span = sum(layout["widths"][coord:coord+3])
                    ax.text(x+span/2, y+h*.25, "分数坐标", ha="center", va="center", fontsize=size)
                    ax.hlines(y+h*.5, x+.8, x+span-.8, lw=.4, color="black")
                axis_label = i == 0 and coord <= j < coord+3
                ax.text(x+w/2, y+h*(.75 if axis_label else .5), "\n".join(cell),
                        ha="center", va="center", fontsize=size, parse_math=False)
            else:
                ax.text(x+.7 if not j else x+w-.7,y+h/2,"\n".join(cell),parse_math=False,
                        ha="left" if not j else "right",va="center",fontsize=size)
            x+=w
        y+=h
        if i==0:
            ax.hlines(y,3,width-3,lw=.5,color="black")
    ax.hlines(y,3,width-3,lw=1,color="black")
    y+=1
    for line in layout["footer"]:
        ax.text(3,y+pitch*.5,line,ha="left",va="center",fontsize=size,parse_math=False)
        y+=pitch
