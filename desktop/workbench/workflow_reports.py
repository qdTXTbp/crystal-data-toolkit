"""Shared, local report model. Figures come from each numbered publication package."""
import base64
from html import escape
from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED
from PIL import Image

from .report_nodes import TYPES
from . import sc_fonts
from .workflow_groups import LABELS
from . import research, workflow_nodes as ids


def image(raw):
    with Image.open(BytesIO(raw)) as pic:
        pic.thumbnail((1250,940),Image.Resampling.LANCZOS)
        out=BytesIO()
        pic.save(out,format="PNG")
    return out.getvalue()


def fmt(value):
    if value is None or value=="":
        return "—"
    return f"{value:.9g}" if isinstance(value,float) else str(value)


def cie_fields(result):
    """Read the saved sample and reference white, without re-integrating a preview."""
    from .colorimetry import RANGES
    p=result["params"]
    view=result["data"]["colorimetry"]
    grid=view["grid"]
    if (p.get("confirmed") is not True or not grid or
            RANGES.get(p["range"])!=(grid[0],grid[-1]) or
            (p["observer"],p["illuminant"])!=(view["observer"],view["illuminant"]) or
            p["references"]!=p["provenance"]["reference_library"]):
        raise ValueError("透射色度的确认记录、积分范围、光源、观察者或参考表不一致，请复核归档。")
    unit={"percent":"%T（0–100）","fraction":"T（0–1）"}[p["unit"]]
    fields={"光源":view["illuminant"],"观察者":view["observer"]+"°","光程 (mm)":p["path_mm"],
            "透过率单位":unit,"积分范围 (nm)":f"{grid[0]}–{grid[-1]}",
            "积分说明":"截断估算" if p["range"]=="visible" else "全波段"}
    for key,names in (("xyz",("X","Y","Z")),("xy",("x","y")),("lab",("L*","a*","b*")),
                      ("white",("Xn","Yn","Zn")),("white_xy",("xn","yn"))):
        fields.update(zip(names,view[key],strict=True))
    return fields


def series_fields(result):
    """One reporting row per archived spectrum series, with no pooled observations."""
    data = result["data"]
    trend = data["series_trend"]
    metrics = data["metrics"]
    scope = ("所选帧" if trend["scope"] == "selected" else
             "序列块全部实存帧" if trend["format"] == "OPUS" else "全部实存子谱")
    return {
        "通道": scope, "强度单位": trend["signal"], "格式": trend["format"],
        "谱块": trend.get("block"), "原谱横轴": trend["axis"],
        "趋势坐标": trend["coordinate_label"], "趋势指标": trend["metric_label"],
        "总帧数": trend["total"], "有效帧数": trend["valid"],
        "提示帧数": metrics["提示帧数"], "分段数": metrics["分段数"],
        "最小值": metrics.get("最小值"), "最大值": metrics.get("最大值"),
        "统计": "仅逐件列示，不合并帧或样品读数",
    }


def effective_method(result, *, shared_axes=()):
    from .preprocessing import SMOOTH
    op=result["operation"]
    p=result["params"]
    if op in research.TEMPLATES:
        # Only describe the archived settings. A newly added default must
        # never be retroactively attributed to an older result.
        parts=[]
        for field in research.METHODS[op].fields:
            key,kind=field["key"],field["type"]
            if key not in p or kind in ("source","sources","text"):
                continue
            value=p[key]
            if kind=="choice":
                value=field["choices"].get(value,value)
            elif kind=="bool":
                value="是" if value else "否"
            elif kind=="columns" and len(value)<=6:
                value="、".join(value)
            elif isinstance(value,list):
                value=f"{len(value)} 项（详见编号子包）"
            parts.append(f'{field["title"]} {fmt(value)}')
        return "，".join(parts)
    if op == "series_trend":
        from .series_plot import method
        # Reuse the publication method. Its last line describes the standalone table.
        return "".join(method(result["data"])[:-1])
    preparation=p if op=="preprocess" else p.get("preparation")
    parts=[]
    if preparation:
        smooth=preparation["smooth"]
        baseline={"none":"无","linear":"线性","asls":"AsLS","snip":"SNIP","adaptive":"自适应",
                  "poly":"多项式"}[preparation["baseline"]]
        norm={"none":"无","max":"最大值","area":"面积","l2":"L2 范数"}[preparation["normalize"]]
        spikes={"none":"不处理","mark":"标记","repair":"修复"}[preparation["spikes"]]
        parts.append(SMOOTH[smooth]+(f"（{preparation['window']} 点）" if smooth in ("mean","sg","median") else ""))
        parts.append("基线 "+baseline)
        parts.append("归一化 "+norm)
        parts.append("尖峰 "+spikes)
        if preparation["spikes"]!="none" and "sigma" in preparation:
            parts.append(f"阈值 {fmt(preparation['sigma'])} σ")
        if preparation.get("baseline")=="poly":
            parts.append(f"{preparation.get('degree',2)} 阶多项式")
        if preparation.get("compare","off")!="off":
            parts.append("平滑对照 "+SMOOTH[preparation["compare"]])
        if preparation.get("step"):
            parts.append(f"重采样步长 {fmt(preparation['step'])}（横轴单位）")
        if preparation.get("derivative"):
            parts.append(f"{preparation['derivative']} 阶导数")
    if op in ("peaks","fit") and not p.get("initial_peaks"):
        parts.extend([f"阈值 {fmt(p['threshold'])}%",f"最小峰距 {fmt(p['distance'])}（横轴单位）"])
    if op=="fit":
        parts.extend([f"峰型 {p['shape']}",f"背景 {p['background']}",f"最多 {p['max_peaks']} 峰"])
        if p["background"]=="exponential":
            parts.append(result["data"]["fit_diagnostics"]["background_note"])
        if p.get("share_width"):
            parts.append("共享半高全宽")
        if p.get("share_eta"):
            parts.append("共享伪 Voigt 混合系数")
        if p.get("initial_peaks"):
            if p.get("reviewed_peaks"):
                ref=p["reviewed_peaks"]
                ids="、".join(map(str,ref["ids"]))
                width="所选半高全宽中位数" if ref["width"]=="median" else "各峰半高全宽"
                parts.append(f"人工复核峰表 v{ref['version']}，峰号 {ids}，峰高初值取突出度，峰宽取{width}")
            else:
                parts.append("手动初始峰按峰位升序，面积比相对首峰")
            for i,seed in enumerate(p["initial_peaks"],1):
                notes=[f"初始峰 {i} · {seed.get('shape',p['shape'])}",
                       f"峰位 {fmt(seed['center'])}", f"峰高 {fmt(seed['height'])}",
                       f"半高全宽 {fmt(seed['fwhm'])}"]
                if seed.get("fixed"):
                    notes.append("峰位固定")
                if "area_ratio" in seed:
                    notes.append("面积比 "+fmt(seed["area_ratio"]))
                for k,bounds in seed.get("bounds",{}).items():
                    label={"center":"峰位","height":"峰高","fwhm":"半高全宽"}[k]
                    notes.append(f"{label}范围 [{fmt(bounds[0])}, {fmt(bounds[1])}]")
                parts.append(" ".join(notes))
    if op in ("fit","simulate"):
        scope="分析范围" if shared_axes else "范围"
        parts.append(f"{scope} [{fmt(p['lo'])}, {fmt(p['hi'])}]")
    if op=="simulate":
        parts.extend([f"波长 {fmt(p['wavelength'])} Å",f"半高全宽 {fmt(p['fwhm'])}°"])
    if op in ("sheet_table","sheet_plot","sheet_grid"):
        parts.append("派生表版本 "+result["asset"])
        if op=="sheet_grid":
            parts.append(f"网格 {p['mode']} · {p['palette']}")
        if op=="sheet_plot":
            from .plot_marks import offset_note
            if note := offset_note(result["data"]):
                parts.append(note)
            for axis,pair in result["data"].get("plot_limits",{}).items():
                if axis in shared_axes:
                    continue  # The final plate caption carries the rendered range.
                parts.append(f"{axis} [{fmt(pair[0])}, {fmt(pair[1])}]")
    if op=="paper_table":
        modes={"sheet":"沿用数据表","bracket":"括号","separate":"分列","plusminus":"±"}
        parts.append("不确定度"+modes[p["mode"]])
        if p["mode"] in ("bracket","plusminus"):
            parts.append(f"误差 {p['digits']} 位有效数字")
        parts.append("来源结果 "+"、".join(p["sources"]))
    if op=="colorimetry":
        c=cie_fields(result)
        parts.extend([f'原谱通道 {p["channel"]+1} · 输入 {c["透过率单位"]}',
                      f'光程 {fmt(c["光程 (mm)"])} mm',
                      f'CIE 光源 {c["光源"]} · 标准观察者 {c["观察者"]}',
                      f'{c["积分范围 (nm)"]} nm {c["积分说明"]} · 1 nm 等间隔求和',
                      "参考表 DOI "+"、".join(ref["doi"] for ref in p["references"])])
    if op in ("absorption","absorption_bands"):
        parts.append({"absorbance":"直接读取吸光度 A","percent":"A = −log₁₀(%T / 100)",
                      "fraction":"A = −log₁₀(T)"}[p["unit"]])
        if op=="absorption_bands":
            parts.append("端点连线扣底" if p["baseline"]=="linear" else "零基线")
            if p["auto"]:
                parts.append(f"突出度 ≥ {fmt(p['threshold'])}% · 最小间距 {fmt(p['distance'])}")
            parts.extend(f"{v['label']} [{fmt(v['lo'])}, {fmt(v['hi'])}]" for v in p["windows"])
            parts.append("吸光度版本 "+p["source_result"])
    if op=="cell":
        parts.append("按 CIF 晶胞参数计算体积")
    if op=="sites":
        parts.append("按 CIF 原始顺序列出独立位点、分数坐标和占位，保留括号不确定度及缺失标记，未做对称展开")
    if op=="gem":
        parts.append("读取实测观察字段，缺失项不补值")
    return "，".join(parts)


def plate_caption(panels, ranges):
    """Report the rendered view, including automatic unions, not the slider extent."""
    labels=[f'{s["letter"]} · 第 {s["item"]} 项 {ids.label(s["op"],LABELS)} v{s["version"]}' for s in panels]
    caption="图 1　多子图对照　"+"，".join(labels)
    if not ranges:
        return caption
    views=[]
    for axis,name in (("x","共享 X 轴"),("y","共享左 Y 轴")):
        if axis not in ranges:
            continue
        spec=ranges[axis]
        lo,hi=(str(v).removesuffix(".0") for v in spec["view"])
        notes=[v for v in (spec.get("quantity"),spec.get("unit")) if v]
        if spec["log"]:
            notes.append("对数轴")
        basis={"header":"按表头匹配","mixed":"按物理量与表头匹配",
               "same_columns":"同一来源的相同列，物理量待核对"}.get(spec.get("basis"))
        if basis:
            notes.append(basis)
        suffix="（"+"，".join(notes)+"）" if notes else ""
        views.append(f"{name} [{lo}, {hi}]{suffix}")
    return caption+"。拼版显示范围　"+"，".join(views)+"。编号单图保留原出图范围。"


def details(result,index):
    """Tabulate archived values without re-detecting or refitting peaks."""
    op=result["operation"]
    data=result["data"]
    raw=data.get("rows",[])
    if op == "series_trend":
        from .series_plot import excerpt
        headings, rows = excerpt(data)
        scope = (f"首尾各 {len(rows)//2} 行，共 {len(raw)} 行" if len(rows) < len(raw)
                 else f"共 {len(raw)} 行")
        label = f"第 {index} 项　序列趋势主要字段（{scope}，完整数据见 {index:04d}.zip）"
        yield label, headings, [[fmt(v) for v in row] for row in rows]
        return
    axis=data.get("axis","")
    unit="nm" if "nm" in axis else "°" if "2θ" in axis else "cm⁻¹"
    p=result["params"]
    cond=p["provenance"]["inputs"][0].get("conditions",{})
    y=cond.get("intensity_unit") or "单位未记"
    norm=p.get("preparation",{}).get("normalize","none")
    if norm!="none":
        y="1/("+unit+")" if norm=="area" else "归一值"
    tag=f"第 {index} 项"
    def series(label,fields,limit):
        if not raw:
            return
        if len(raw)>limit:
            label+=f"（共 {len(raw)} 行，列前 {limit} 行，完整数据见 {index:04d}.zip）"
        yield tag+"　"+label,list(fields.values()),[[fmt(r.get(k)) for k in fields] for r in raw[:limit]]
    if (op in ("sheet_table","sheet_plot","sheet_grid","paper_table") or op in research.TEMPLATES) and raw:
        keys=list(raw[0])
        label=LABELS[op]
        if len(keys)>6:
            label+=f"（共 {len(keys)} 列，仅列前 6 列，完整数据见 {index:04d}.zip）"
        yield from series(label,{k:k for k in keys[:6]},12)
    if op=="absorption":
        yield from series("吸光度读数",{"x":axis,"input":"原始读数","absorbance":"吸光度 A"},12)
    if op=="absorption_bands":
        unit=data["absorption_bands"]["unit"]
        fields=["窗口","来源",f"峰位 ({unit})",f"半高宽 ({unit})",f"积分面积 (A · {unit})","复核"]
        # The stored absorption rows keep their historical column keys.
        yield from series("吸收窗口明细",{f:f.replace("半高宽", "半高全宽") for f in fields},64)
    if op=="peaks":
        yield from series("寻峰明细",{"peak_id":"峰号","x":"峰位 "+unit,"fwhm":"半高全宽 "+unit,
                        "y":"强度 "+y,"prominence":"突出度 "+y},32)
    if op=="fit":
        yield from series("拟合参数",{"peak_id":"峰号","center":"峰位 "+unit,"fwhm":"半高全宽 "+unit,
                          "height":"峰高 "+y,"area":"积分面积 "+y+" × "+unit},8)
        yield from series("拟合标准误差（与对应参数同单位）",{"peak_id":"峰号","center_err":"峰位",
                          "fwhm_err":"半高全宽","height_err":"峰高","area_err":"积分面积"},8)
    if op=="sites":
        yield from series("独立位点与占位率", {"site_id":"序号","label":"位点","element":"元素",
                                           "x":"x","y":"y","z":"z","occupancy":"占位率"},32)
    if op=="simulate":
        yield from series("模拟反射",{"h":"h","k":"k","l":"l","two_theta":"2θ (°)",
                                      "d":"d (Å)","rel":"相对强度"},24)
    if op=="gem":
        names=["折射率下限","折射率上限","双折射实测值","相对密度","多色性","长波荧光","短波荧光","包裹体类别"]
        obs={r["项目"]:r["观察值"] for r in raw}
        yield tag+"　宝石观察",["项目","观察值"],[[k,fmt(obs.get(k))] for k in names]
    if op=="preprocess" and raw:
        info=data["preprocessing"]
        yield tag+"　预处理结果",["原始点数","处理点数","横轴起点","横轴终点","归一化除数"],[
            list(map(fmt,[info["source_points"],len(raw),raw[0]["x"],raw[-1]["x"],info["scales"][0]]))]


def compose(group,cfg,summary,detail_tables=()):
    flow=group["flow"]
    op=cfg["operation"]
    kind=cfg["kind"]
    title=f'{flow["title"]} · {TYPES[kind]}'
    nid=cfg.get("node_id",op)
    subtitle=f'{ids.label(nid,LABELS)}　/　模板 v{flow["version"]}　/　完成 {summary["completed"]} 份，共 {len(summary["rows"])} 份'
    sections=[]
    blocks=[]
    def section(text):
        heading=f"{len(sections)+1}　{text}"
        sections.append(heading)
        blocks.append(("heading",heading))
    def para(text):
        blocks.append(("text",text))
    rows=summary["rows"]
    measure=summary["measure"]
    axis=summary["axis"]
    def method():
        section("实验方法与条件")
        para("原件按 SHA-256 核验。以下列出生成所选结果的步骤。完整参数和归档结果见编号子包。")
        nodes={ids.key(n):n for n in flow["spec"]["nodes"]}
        chain=[]
        key=nid
        while key!="source":
            node=nodes[key]
            chain.append("质量检查" if key=="quality" else ids.label(key,LABELS))
            key=node["from"]
        para(" → ".join(reversed(chain)))
        variants={}
        for r in rows:
            if r.get("实际参数"):
                variants.setdefault(r["实际参数"],[]).append(str(r["序号"]))
        for text,indices in variants.items():
            scope="全部完成项" if len(variants)==1 else "第 "+"、".join(indices)+" 项"
            para(scope+"　"+text)
        if op == "series_trend":
            para("每份原件单独分析。序列范围由所选帧或全部实存帧决定，OPUS 仅处理当前谱块。"
                 "各帧按自身的光谱网格独立测量。横轴、信号与趋势指标均按各原件记录。")
        elif axis:
            para(f'横轴为{axis}，分析通道序号为 {flow["spec"]["channel"]+1}。各原件的通道名和单位见下表。')
        if summary["window"]:
            lo,hi=summary["window"]
            para(f"统计闭区间为 [{lo}, {hi}]。仅纳入完整覆盖区间、检出唯一峰且无复核提示的原件。")
            if op=="fit":
                para("固定峰位或未确认收敛的拟合仅列示读数，不计入峰位统计。")
        if measure:
            para("已人工确认可比条件。仅作描述性统计，按原件计数，重复测次不代表独立样品。样本标准差采用 n − 1 分母。"
                 if cfg["confirmed"] else "未确认可比条件，仅列出单份读数，不计算合并均值。")
        fields=["序号","原件","测点","实验条件"]
        if axis and op != "series_trend":
            fields[2:2]=["通道","强度单位"]
        if op=="gem":
            fields.append("测法或条件")
        table("原件及实验条件",fields)
        if any(r.get("采集测次") for r in rows):
            para("外部回执按测次关联原件。时间采用回执中的时区，空项表示未留存完成回执。")
            table("外部采集回执", ["序号", "采集测次", "采集开始", "回执观测"])
        if op == "series_trend":
            table("逐件来源与范围", ["序号","格式","谱块","通道","原谱横轴","强度单位"])
    def results():
        nonlocal number
        section("结果与复核" if kind!="supplement" else "论文附表")
        if "groups" in summary:
            from .workflow_statistics import COLUMNS
            unit=f'（{axis}）' if summary["window"] else ""
            para(f'{measure}{unit}　按{summary["group_label"]}统计，计入 {summary["n"]} 份。'
                 '缺分组条件或组内测法不一致的读数不计入。各组单独计算，不推断组间差异。')
            table("分组描述统计",COLUMNS,summary["groups"])
        elif measure:
            para(f'{measure}　有效 n = {summary["n"]}　均值 {fmt(summary["mean"])}　样本标准差 {fmt(summary["sd"])}'
                 +(f"　{axis}" if summary["window"] else ""))
        fields=["序号","样品","状态"]
        if "groups" in summary:
            fields.insert(2,"分组")
        if measure:
            fields.extend([measure,"统计"])
        elif op in ("peaks","fit"):
            fields.append("峰数")
        if op=="absorption_bands":
            fields.extend(["吸收窗数","待复核窗口数"])
        if op=="fit":
            fields.append("RMSE")
        fields.append("版本")
        table("样品与结果版本",fields)
        if op == "series_trend":
            para("逐件列出有效帧的指标范围。各帧属于同一原件的序列观测，不能作为独立样品。"
                 "不同指标、单位、平面和原件之间不合并计算均值或标准差。提示帧与有效帧可以重叠。")
            table("逐件趋势与范围", ["序号","趋势坐标","趋势指标","最小值","最大值"])
            table("逐件覆盖与复核", ["序号","总帧数","有效帧数","提示帧数","分段数"])
        if op=="colorimetry":
            table("逐样品透射条件",["序号","光源","观察者","光程 (mm)","透过率单位","积分范围 (nm)","积分说明"])
            table("三刺激值与色度坐标",["序号","X","Y","Z","x","y"])
            table("CIELAB",["序号","L*","a*","b*"])
            table("参比白（相同积分范围）",["序号","Xn","Yn","Zn","xn","yn"])
            para("逐件列示，不合并色度读数。完全透射体的 Yn = 100。光程仅作记录，未折算厚度。"
                 "零透过时 x、y 无定义。图中透过率统一以 %T 显示，逐点积分表用 0–1 比例。")
        if op=="cell":
            table("晶胞参数",["序号","a_Å","b_Å","c_Å","α_deg","β_deg","γ_deg","V_Å³"])
        if op=="sites":
            table("独立位点与占位标记",["序号","独立位点数","默认占位","未知占位","不适用占位"])
            para("计数按各 CIF 的独立位点行。未给出占位列时标记为 1 (默认)，? 表示未知，. 表示不适用。"
                 "不把默认值当作实测值。坐标系、原点与对称设置需逐份核对，不按同名标签合并。")
        if summary["window"]:
            table("统计窗口内的峰",["序号","窗内峰数","峰位","半高全宽","拟合峰面积" if op=="fit" else "突出度"])
        for label,head,values in detail_tables:
            number+=1
            blocks.append(("table",f"表 {number}　{label}",head,values))
        for r in rows:
            if r.get("复核提示") or r.get("错误"):
                para(f'第 {r["序号"]} 项　'+ " · ".join(v for v in (r["复核提示"],r["错误"]) if v))
        para("横线表示缺失或不适用。未完成项不进入统计。实验性功能，发表前请结合原始记录独立复核。")
    def table(label,fields,records=None):
        nonlocal number
        number+=1
        blocks.append(("table",f"表 {number}　{label}",fields,[[fmt(r.get(k)) for k in fields] for r in (rows if records is None else records)]))
    number=0
    if kind=="experiment":
        method()
        results()
    else:
        results()
        method()
    entries = summary.get("quantitations", [])
    if entries:
        from . import workflow_quant_report
        workflow_quant_report.chapter(entries, section, para, table, fmt)
    panels=summary.get("plate",[])
    if kind!="supplement" or panels:
        section("结果图与图注")
    if panels:
        blocks.append(("figure",summary["plate_caption"],0))
        for s in panels:
            if s["op"]!=op and s["method"]:
                para(f'子图 {s["letter"]}　{s["method"]}')
                if s["op"]=="colorimetry":
                    c=s["colorimetry"]
                    para("，".join(f"{k} = {fmt(c[k])}" for k in ("X","Y","Z","x","y","L*","a*","b*")))
    if kind!="supplement":
        for figure,r in enumerate((r for r in rows if r.get("结果")),2 if panels else 1):
            caption=f'图 {figure}　{r["样品"]} · {r["原件"]} · {r["摘要"]}（第 {r["序号"]} 项，结果 v{r["版本"]}）'
            blocks.append(("figure",caption,r["序号"]))
        for figure, entry in enumerate(entries, summary["completed"]+1+int(bool(panels))):
            subject = "校准与独立测试" if entry["operation"] == "pls" else "标定与残差"
            caption = (f'图 {figure}　{entry["label"]} · {entry["analyte"]} · {subject}'
                       f'（{entry["package"]}，结果 v{entry["version"]}，实验性）')
            blocks.append(("figure", caption, entry["index"]))
    section("版本与原件追踪")
    para(f'工作流 {flow["id"]}　任务 {group["id"]}')
    if panels:
        para("0000.zip 收录多子图、毫米布局、各子图的数据与参数。")
        for s in panels:
            para(f'子图 {s["letter"]}　第 {s["item"]} 项　结果 {s["result"]}\n结果 SHA-256　{s["output_sha256"]}')
    if op == "series_trend" or any(s["op"] == "series_trend" for s in panels):
        para("序列趋势图使用全部有效帧。编号子包或拼版的对应子图目录中，table.csv 和 table.xlsx "
             "保留全部逐帧字段和缺失记录，series-method.json 保存测量参数、原件来源和结果摘要。"
             "多子图按各自坐标和图例展示，不对齐不同序列的帧号或时间。")
    if op=="colorimetry" or any(s["op"]=="colorimetry" for s in panels):
        para("CIE 数据与光谱轨迹采用 CC BY-SA 4.0 许可。色度子包内 cie-conditions.json 记录条件与参考表摘要，"
             "cie-integration.csv 收录逐波长贡献，cie-references.md 列出来源与许可。")
    if entries:
        para("样品子包的编号对应任务序号。其后的定量子包按归档顺序编号，含独立模型记录、诊断图、数据表及分析参数。")
        workflow_quant_report.lineage(entries, para)
    else:
        para("从 0001.zip 开始，子包编号对应表中序号。每份子包收录未缩小的出版图、数据表和分析参数。")
    for r in rows:
        if r.get("结果"):
            para(f'{r["序号"]:04d}.zip　结果 {r["结果"]}\n原件 SHA-256　{r["原件 SHA-256"]}\n结果 SHA-256　{r["结果 SHA-256"]}')
            if r.get("采集测次"):
                para(f'采集测次 {r["采集测次"]}　回执 SHA-256　{r["回执 SHA-256"]}')
                if r.get("采集方法 SHA-256"):
                    para(f'采集方法 SHA-256　{r["采集方法 SHA-256"]}　'
                         f'关联方法记录 {r.get("关联方法结果") or "未唯一匹配"}')
    return dict(title=title,subtitle=subtitle,sections=sections,blocks=blocks,mono=cfg["style"]["mono"])


def html(model,images):
    accent="#222" if model["mono"] else "#1657ab"
    out=['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>'+escape(model["title"])+'</title>',
         '<style>body{font:15px/1.7 '+sc_fonts.PAPER_STACK+';color:#202c39;max-width:1000px;margin:3% auto;padding:0 3%;overflow-wrap:anywhere}'
         'h1,h2,a,caption{color:'+accent+'}nav{border-block:1px solid #ccd5df;padding:.8em 0}nav a{display:inline-block;margin-right:2em}'
         'table{width:100%;border-collapse:collapse;border-block:2px solid #53606e}caption{text-align:left;font-weight:bold}'
         'th,td{padding:.45em;text-align:left;border-bottom:1px solid #cad3dc}th{background:#f0f4f7}'
         'p{white-space:pre-wrap}figure{margin:2em 0;break-inside:avoid}img{display:block;max-width:100%;max-height:145mm;margin:auto}'
         'figcaption{font-size:95%;text-align:center}tr{break-inside:avoid}h2,caption{break-after:avoid}@page{size:A4;margin:18mm}</style>',
         '<h1>'+escape(model["title"])+'</h1><p>'+escape(model["subtitle"])+'</p><nav>',
         *(f'<a href="#sec{i}">'+escape(v)+'</a>' for i,v in enumerate(model["sections"],1)),'</nav>']
    for typ,value,*args in model["blocks"]:
        text=escape(value)
        if typ=="heading":
            out.append(f'<h2 id="sec{value.split()[0]}">{text}</h2>')
        elif typ=="table":
            out.append('<table><caption>'+text+'</caption><thead><tr>'+''.join('<th>'+escape(k)+'</th>' for k in args[0])+'</tr></thead><tbody>')
            for row in args[1]:
                out.append('<tr>'+''.join('<td>'+escape(k)+'</td>' for k in row)+'</tr>')
            out.append('</tbody></table>')
        elif typ=="figure":
            src=base64.b64encode(images[args[0]]).decode("ascii")
            out.append(f'<figure><img alt="{text}" src="data:image/png;base64,{src}"><figcaption>{text}</figcaption></figure>')
        else:
            out.append('<p>'+text+'</p>')
    return ("".join(out)+"</html>").encode()


def tex(model):
    from .tex_report import workflow
    return workflow(model)


def word(model,images):
    from .word_table import _TYPES,_RELS,paragraph
    color="202020" if model["mono"] else "1657AB"
    ns="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    wordns="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    body=[f'<w:document xmlns:w="{wordns}" xmlns:r="{ns}" xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
          'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><w:body>']
    styles=[f'<w:styles xmlns:w="{wordns}">']
    for k,label,size in (("Normal","Normal",21),("Title","Title",36),("Heading1","heading 1",28),("Caption","Caption",19)):
        heading=k in ("Title","Heading1")
        styles.append(f'<w:style w:type="paragraph" w:styleId="{k}"><w:name w:val="{label}"/><w:pPr>'
                      +('<w:keepNext/>' if heading else '')+'<w:spacing w:before="70" w:after="90" w:line="280" w:lineRule="auto"/>'
                      +('<w:outlineLvl w:val="0"/>' if k=="Heading1" else '')+'</w:pPr>'
                      f'<w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="{sc_fonts.OFFICE_SERIF}"/>'
                      +('<w:b/>'+f'<w:color w:val="{color}"/>' if heading else '')+f'<w:sz w:val="{size}"/><w:lang w:eastAsia="zh-CN"/></w:rPr></w:style>')
    styles.append('</w:styles>')
    def p(text,style="Normal",keep=False):
        props=f'<w:pPr><w:pStyle w:val="{style}"/>'+('<w:keepNext/>' if keep else '')+'</w:pPr>'
        return paragraph(text).replace("<w:p>","<w:p>"+props).replace('<w:sz w:val="18"/>','')
    body.extend([p(model["title"],"Title"),p(model["subtitle"]),p("目录　"+"　 /　".join(model["sections"]),"Caption")])
    rels=['<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">',
          f'<Relationship Id="styles" Type="{ns}/styles" Target="styles.xml"/>']
    for typ,value,*args in model["blocks"]:
        if typ=="heading":
            body.append(p(value,"Heading1"))
        elif typ=="table":
            head,rows=args
            w=9600//len(head)
            body.extend([p(value,"Caption",True),'<w:tbl><w:tblPr><w:tblW w:w="9600" w:type="dxa"/>'
                         '<w:tblBorders><w:top w:val="single" w:sz="10"/><w:bottom w:val="single" w:sz="10"/></w:tblBorders>'
                         '<w:tblLayout w:type="fixed"/></w:tblPr><w:tblGrid>',f'<w:gridCol w:w="{w}"/>'*len(head),'</w:tblGrid>'])
            for i,row in enumerate([head,*rows]):
                body.append('<w:tr>'+('<w:trPr><w:tblHeader/></w:trPr>' if not i else ''))
                for v in row:
                    border='<w:tcBorders><w:bottom w:val="single" w:sz="6"/></w:tcBorders>' if not i else ''
                    body.append(f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/>{border}</w:tcPr>'+paragraph(v,not i)+'</w:tc>')
                body.append('</w:tr>')
            body.append('</w:tbl><w:p/>')
        elif typ=="figure":
            i=args[0]
            with Image.open(BytesIO(images[i])) as pic:
                scale=min(5_850_000/pic.width,4_200_000/pic.height)
                cx,cy=round(pic.width*scale),round(pic.height*scale)
            rels.append(f'<Relationship Id="img{i}" Type="{ns}/image" Target="media/{i}.png"/>')
            body.append(f'<w:p><w:pPr><w:keepNext/><w:jc w:val="center"/></w:pPr><w:r><w:drawing><wp:inline>'
                        f'<wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="{i}" name="Figure {i}"/>'
                        '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
                        f'<pic:pic><pic:nvPicPr><pic:cNvPr id="{i}" name="{i}.png"/><pic:cNvPicPr/></pic:nvPicPr>'
                        f'<pic:blipFill><a:blip r:embed="img{i}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
                        f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
                        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic>'
                        '</wp:inline></w:drawing></w:r></w:p>')
            body.append(p(value,"Caption"))
        else:
            body.append(p(value))
    body.append('<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1100" w:right="1100" w:bottom="1100" w:left="1100"/></w:sectPr></w:body></w:document>')
    stream=BytesIO()
    with ZipFile(stream,"w",ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",_TYPES.replace('</Types>','<Default Extension="png" ContentType="image/png"/>'
            '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>'))
        z.writestr("_rels/.rels",_RELS)
        z.writestr("word/document.xml","".join(body))
        z.writestr("word/styles.xml","".join(styles))
        z.writestr("word/_rels/document.xml.rels","".join(rels)+"</Relationships>")
        for i,img in images.items():
            z.writestr(f"word/media/{i}.png",img)
    return stream.getvalue()


def pdf(model,images,progress):
    import matplotlib as mpl
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.backends.backend_agg import RendererAgg
    from matplotlib.figure import Figure
    from matplotlib.font_manager import FontProperties
    from .publication import _RENDER
    from functools import lru_cache

    stream=BytesIO()
    accent="#222222" if model["mono"] else "#1455A0"
    ink="#222222" if model["mono"] else "#172D48"
    w,h=210*72/25.4,297*72/25.4
    margin=52
    width=w-2*margin
    limit=h-56
    with _RENDER, mpl.rc_context({**sc_fonts.print_fonts(), "savefig.bbox": None}), \
            PdfPages(stream, metadata={"Title": model["title"]}) as doc:
        renderer=RendererAgg(1,1,72)
        @lru_cache(maxsize=8192)
        def advance(ch,size,bold):
            return renderer.get_text_width_height_descent(ch,FontProperties(size=size,weight="bold" if bold else "normal"),False)[0]
        def wrap(text,size,span=width,bold=False):
            lines=[]
            for part in text.split("\n"):
                line=""
                length=0
                for ch in part:
                    step=advance(ch,size,bold)
                    if line and length+step>span-5 and ch not in "，。；、）]】！？":
                        lines.append(line)
                        line=""
                        length=0
                    line+=ch
                    length+=step
                lines.append(line)
            return lines
        fig=None
        page=0
        def write(text,x,top,size,color=ink,bold=False):
            fig.text(x/w,1-top/h,text,fontsize=size,color=color,weight="bold" if bold else "normal",va="top")
        def rule(top,thick=.6):
            fig.add_artist(mpl.lines.Line2D([margin/w,1-margin/w],[1-top/h]*2,transform=fig.transFigure,
                color=accent,linewidth=thick))
        def new_page():
            nonlocal fig,page,y
            if fig is not None:
                doc.savefig(fig,dpi=160)
                fig.clear()
            page+=1
            if progress:
                progress(f"生成 PDF 第 {page} 页")
            fig=Figure(figsize=(w/72,h/72),dpi=72)
            write("晶体数据处理工具　 /　科研报告",margin,27,8.5,accent)
            rule(43,1.25)
            write("实验性功能　·　请独立复核",margin,h-34,8,accent)
            write(str(page),w-margin-20,h-34,9,accent)
            y=59
        def space(d):
            if y+d>limit:
                new_page()
        def paragraph(text,size=10.3,color=ink,bold=False,keep=0):
            nonlocal y
            lines=wrap(text,size,width,bold)
            line=size*1.57
            if len(lines)*line+keep<limit-59:
                space(len(lines)*line+keep)
            for s in lines:
                space(line)
                write(s,margin,y,size,color,bold)
                y+=line
            y+=7
        def table(label,head,rows):
            nonlocal y
            weights={"序号":.58,"版本":.58,"状态":.93,"样品":1.9,"实验条件":2.4,"原件":1.7,"测点":.8}
            factors=[weights.get(k,1) for k in head]
            widths=[width*f/sum(factors) for f in factors]
            def header(cont=False):
                nonlocal y
                write(label+("（续）" if cont else ""),margin,y,10,accent,True)
                y+=18
                rule(y,1)
                lines=[wrap(v,8.2,col-5,True) for v,col in zip(head,widths)]
                draw(lines,True)
            def draw(lines,bold=False):
                nonlocal y
                x=margin+3
                for cells,col in zip(lines,widths):
                    for j,s in enumerate(cells):
                        write(s,x,y+5+j*12,8.2,ink,bold)
                    x+=col
                y+=max(map(len,lines))*12+10
                rule(y,.65 if bold else .25)
            space(90)
            header()
            for row in rows:
                cells=[wrap(v,8.2,col-5) for v,col in zip(row,widths)]
                while any(cells):
                    needed=max(map(len,cells))
                    if y+min(needed,44)*12+10>limit:
                        new_page()
                        header(True)
                    size=min(needed,int((limit-y-11)/12))
                    draw([c[:size] for c in cells])
                    cells=[c[size:] for c in cells]
            y+=16
        y=0
        new_page()
        paragraph(model["title"],19,ink,True)
        paragraph(model["subtitle"],11,accent)
        paragraph("目录　"+"　 /　".join(model["sections"]),9)
        for typ,value,*args in model["blocks"]:
            if typ=="heading":
                space(386 if value.endswith("结果图与图注") else 128)
                y+=6
                paragraph(value,14,accent,True,80)
            elif typ=="table":
                table(value,*args)
            elif typ=="figure":
                with Image.open(BytesIO(images[args[0]])) as pic:
                    scale=min(width/pic.width,262/pic.height)
                    iw,ih=scale*pic.width,scale*pic.height
                    space(ih+len(wrap(value,9))*15+20)
                    ax=fig.add_axes([(w-iw)/2/w,1-(y+ih)/h,iw/w,ih/h])
                    ax.imshow(pic)
                    ax.set_axis_off()
                    y+=ih+6
                paragraph(value,9)
            else:
                paragraph(value)
        doc.savefig(fig,dpi=160)
        fig.clear()
    return stream.getvalue()


def render(model,fmt,images,progress=None):
    if fmt=="html":
        return html(model,images)
    if fmt=="tex":
        return tex(model)
    if fmt=="docx":
        return word(model,images)
    if fmt=="pdf":
        return pdf(model,images,progress)
    raise ValueError("不支持该报告格式。")
