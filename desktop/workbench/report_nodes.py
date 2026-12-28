"""Declarative output branch. No file paths or execution permissions travel with a template."""
from . import workflow_nodes as ids

TYPES={"experiment":"实验记录","supplement":"论文附表","comparison":"样品对照"}
FORMATS=("html","pdf","docx","tex")
GEM_FIELDS=("折射率下限","折射率上限","双折射实测值","相对密度")


def formats(values):
    if (not isinstance(values,list) or not 1<=len(values)<=4 or "html" not in values
            or any(k not in FORMATS for k in values) or len(set(values))!=len(values)):
        raise ValueError("报告须含 HTML，可另选 PDF、Word 和 LaTeX，各格式仅一次。")
    return [k for k in FORMATS if k in values]


def window(op,pair):
    if pair is not None and (op not in ("peaks","fit") or not isinstance(pair,list)
            or len(pair)!=2 or any(type(x) not in (int,float) or not -1e100<x<1e100 for x in pair)
            or pair[0]>=pair[1]):
        raise ValueError("请按原件横轴单位给出递增的峰位统计窗口。")
    return pair


def layout_style(style,nodes):
    """Only portable item ordinals and declared analysis nodes may be stored in a plate."""
    from .publication import template_style
    from .figures import layout
    if not isinstance(style,dict) or "plate" not in style:
        return template_style(style)
    raw=style["plate"]
    if (not isinstance(raw,dict) or raw.keys()-{"width","height","font","dpi","shared","linked",
                                              "mono","eps","tiff","columns","panels"}
            or type(raw.get("columns",2)) is not int or raw.get("columns",2) not in (1,2,3)
            or type(raw.get("font",8)) is not int or not 6<=raw.get("font",8)<=12
            or type(raw.get("dpi",300)) is not int or raw.get("dpi",300) not in (300,600)
            or not isinstance(raw.get("panels"),list) or not 2<=len(raw["panels"])<=8):
        raise ValueError("多子图版式无效，请选择 2–8 张子图并核对样式。")
    choices=[ids.key(n) for n in nodes if n["op"]!="quality"]
    seen=set()
    boxes=[]
    for i,box in enumerate(raw["panels"]):
        if (not isinstance(box,dict) or set(box)!={"item","op","x","y","w","h"}
                or type(box["item"]) is not int or not 1<=box["item"]<=100
                or box["op"] not in choices or (box["item"],box["op"]) in seen):
            raise ValueError(f"子图 {chr(65+i)} 请指定任务内不重复的样品序号及分析节点。")
        seen.add((box["item"],box["op"]))
        boxes.append(dict(box,result=str(i)))
    checked=layout(dict(raw,panels=boxes))
    if any(ids.operation(p["op"]) == "series_trend" for p in raw["panels"]) and (checked["shared"] or checked["linked"]):
        raise ValueError("序列趋势使用各自的原始帧、坐标与平面，请取消共享坐标和共享图例。")
    if any(ids.operation(p["op"])=="colorimetry" for p in raw["panels"]) and (checked["shared"] or checked["linked"]):
        raise ValueError("透射色度包含 xy 色度图和透过谱，请取消拼版共享坐标和共享图例。")
    spec={k:checked.get(k,False) for k in ("width","height","dpi","shared","linked","mono","eps","tiff")}
    spec.update(columns=raw.get("columns",2),font=int(checked["font"]),panels=raw["panels"])
    return dict(template_style({k:v for k,v in style.items() if k!="plate"}),plate=spec)


def branch(nodes,output):
    if not isinstance(output,list) or len(output) not in (3,4):
        raise ValueError("请完整连接排版、报告和导出节点。")
    parents=[ids.key(n) for n in nodes if n["op"]!="quality"]
    chain=("layout","report","export")
    grouped=len(output)==4
    if grouped:
        chain=("statistics",*chain)
    for n,op in zip(output,chain,strict=True):
        if (not isinstance(n,dict) or set(n)!={"op","from","options"} or n["op"]!=op
                or n["from"] not in parents or not isinstance(n["options"],dict)):
            raise ValueError("输出节点缺少有效的上游分析或参数。")
        parents=[op]
    source=output[0]["from"]
    op=ids.operation(source)
    stats=[]
    if grouped:
        from .workflow_statistics import options
        stats=[{"op":"statistics","from":source,"options":options(op,output[0]["options"])}]
        output=output[1:]
    style=layout_style(output[0]["options"],nodes)
    opts=output[1]["options"]
    kind=opts.get("kind")
    if not isinstance(kind,str) or kind not in TYPES or opts.keys()-{"kind","field","window"}:
        raise ValueError("请选择有效的报告类型，不可在模板中预先确认统计。")
    report={"kind":kind}
    if grouped:
        if set(opts)!={"kind"}:
            raise ValueError("请在统计节点设置指标及窗口。")
    elif op=="gem":
        report["field"]=opts.get("field","相对密度")
        if report["field"] not in GEM_FIELDS:
            raise ValueError("该报告不支持所选读数。")
    elif "field" in opts:
        raise ValueError("只有宝石观察支持读数选择。")
    if opts.get("window") is not None:
        report["window"]=window(op,opts["window"])
    export=output[2]["options"]
    if set(export)!={"formats"}:
        raise ValueError("导出节点只能保存格式。")
    return stats+[{"op":"layout","from":output[0]["from"],"options":style},
            {"op":"report","from":"layout","options":report},
            {"op":"export","from":"report","options":{"formats":formats(export["formats"])}}]


def config(group,body):
    spec=group["flow"]["spec"]
    stats={}
    if "output" in spec:
        branch=spec["output"]
        layout,report,export=branch[-3:]
        if len(branch)==4:
            if group.get("single"):
                raise ValueError("请在多样品任务中执行统计节点。")
            stats=branch[0]["options"]
        fixed=dict(operation=branch[0]["from"],style=layout["options"],**stats,**report["options"],**export["options"])
        if any(k in body and body[k]!=fixed.get(k) for k in ("style","kind","formats","operation","window","field","group_by")):
            raise ValueError("输出设置与模板不一致，请先保存新版本。")
        body={**body,**fixed}
    if not stats and ("group_by" in body or "statistics_token" in body or body.get("action")=="statistics"):
        raise ValueError("请先为工作流连接多样品统计节点。")
    source=body.get("operation")
    if source=="quality" or source not in [ids.key(v) for v in spec["nodes"]]:
        raise ValueError("请从该模板选择一个分析节点。")
    op=ids.operation(source)
    if op == "series_trend" and stats:
        raise ValueError("序列趋势请使用逐件报告，不能将连续帧合并为多样品统计。")
    pair=window(op,body.get("window"))
    field=body.get("field","相对密度") if op=="gem" else None
    if op=="gem" and field not in GEM_FIELDS:
        raise ValueError("不支持该宝石读数。")
    measure=field or ("V_Å³" if op=="cell" else "峰位" if pair else None)
    confirmed=body.get("confirmed",False)
    if type(confirmed) is not bool or (confirmed and not measure):
        raise ValueError("请明确统计指标并确认可比条件。")
    kind=body.get("kind","comparison")
    if not isinstance(kind,str) or kind not in TYPES:
        raise ValueError("请选择报告类型。")
    style=layout_style(body.get("style",{}),spec["nodes"])
    plate=style.pop("plate",None)
    return dict(operation=op,window=pair,measure=measure,confirmed=confirmed,kind=kind,
                formats=formats(body.get("formats",["html"])),style=style,plate=plate,
                **({"node_id":source} if source!=op else {}),
                **({"group_by":stats["group_by"]} if stats else {}))
