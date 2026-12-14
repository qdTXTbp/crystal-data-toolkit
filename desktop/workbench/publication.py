"""Generate a publication package exclusively from one saved result."""
from hashlib import sha256
from io import BytesIO
from threading import Lock
from zipfile import ZipFile, ZIP_DEFLATED

from tablekit import latex_escape
from .app import LABELS, csv_result
from .store import pack

_RENDER = Lock()
HEADERS = {
    "peak_id":"峰号", "center":"峰位", "center_err":"峰位 σ", "height":"峰高",
    "height_err":"峰高 σ", "area":"积分面积", "area_err":"面积 σ", "fwhm":"半高宽",
    "fwhm_err":"半高宽 σ", "eta":"η", "prominence":"突出度", "raw_y":"原始强度",
    "two_theta":"2θ (°)", "d":"d (Å)", "rel":"相对强度", "sim":"模拟 2θ (°)",
    "pred":"校正 2θ (°)", "obs":"实测 2θ (°)", "delta":"Δ2θ (°)", "status":"匹配",
    "site_id":"位点号", "label":"标签", "element":"元素", "occupancy":"占位率",
    "space_group":"空间群", "IT_number":"国际表编号", "V_Å³":"V (Å³)",
}


def style(options):
    out = {}
    for key, default, low, high in (("width",85,70,220), ("font",8,6,12), ("line",1,0.4,3),
                                    ("decimals",4,0,9), ("dpi",300,300,600)):
        v = float(options.get(key, default))
        if not low <= v <= high or (key in ("decimals","dpi") and not v.is_integer()):
            raise ValueError(f"{key} 超出允许范围。")
        out[key] = int(v) if key in ("decimals","dpi") else v
    if out["dpi"] not in (300,600):
        raise ValueError("分辨率请选择 300 或 600 dpi。")
    for key in ("reverse","mono","legend"):
        out[key] = bool(options.get(key, key == "legend"))
    return out


def headers(data, keys):
    names = dict(HEADERS)
    if "absorbance" in keys:
        names.update(x=data["axis"],input="原始读数",absorbance="吸光度 A")
    if "peak_id" in keys:
        unit = "°" if "2θ" in data.get("axis","") else ("nm" if "nm" in data.get("axis","") else "cm⁻¹")
        names.update(x="峰位", y="处理强度")
        for key in ("x","center","center_err","fwhm","fwhm_err"):
            names[key] += " ("+unit+")"
    return [names.get(k,k.replace("_Å"," (Å)").replace("_deg"," (°)")) for k in keys]


def display(value, decimals):
    if value is None:
        return "—"
    if isinstance(value,float):
        if value and abs(value) < 0.5*10**-decimals:
            return f"{value:.{decimals}e}"
        return f"{value:.{decimals}f}"
    return str(value)


def latex(head, rows, title, digits):
    slash = chr(92)
    lines = ["% XeLaTeX + ctex + booktabs + graphicx", slash+"begin{table}[htbp]",
             slash+"centering", slash+"caption{"+latex_escape(title)+"}",
             slash+"resizebox{"+slash+"linewidth}{!}{%",
             slash+"begin{tabular}{l"+"r"*(len(head)-1)+"}", slash+"toprule"]
    for index,row in enumerate([head]+rows):
        lines.append(" & ".join(latex_escape(display(v,digits)) for v in row)+" "+slash*2)
        if index == 0:
            lines.append(slash+"midrule")
    lines.extend([slash+"bottomrule",slash+"end{tabular}}",slash+"end{table}"])
    return "\n".join(lines).encode()


def workbook(head, rows, title, digits, caption):
    from openpyxl import Workbook
    from openpyxl.styles import Font, Border, Side, Alignment
    from openpyxl.utils import get_column_letter
    book = Workbook()
    sheet = book.active
    sheet.title = "分析结果"
    sheet.freeze_panes = "B2"
    edge = Side(style="medium",color="223954")
    for r,values in enumerate([head]+rows,1):
        for c,value in enumerate(values,1):
            if isinstance(value,str) and value.strip().replace(".","",1).lstrip("-").isdigit() and head[c-1] not in ("标签","元素","空间群"):
                value = float(value)
            cell = sheet.cell(r,c,value)
            if isinstance(value,str):
                cell.data_type = "s"
            if r==1:
                cell.font=Font(name="Microsoft YaHei",bold=True,color="153555")
                cell.border=Border(top=edge,bottom=Side(style="thin"))
                sheet.column_dimensions[get_column_letter(c)].width=max(16,len(str(value))*2+4)
            elif r==len(rows)+1:
                cell.border=Border(bottom=edge)
            if isinstance(value,float):
                cell.number_format = ("0"+("."+"0"*digits if digits else "")+
                                      ("E+00" if value and abs(value)<0.5*10**-digits else ""))
    sheet.auto_filter.ref = sheet.dimensions
    info = book.create_sheet("方法与来源")
    info.column_dimensions["A"].width = 95
    for n,line in enumerate([title]+caption.splitlines(),1):
        cell=info.cell(n,1,line)
        cell.data_type="s"
        cell.alignment=Alignment(wrap_text=True)
        info.row_dimensions[n].height=40
    stream=BytesIO()
    book.save(stream)
    return stream.getvalue()


def render(data, head, rows, cfg, preview=False):
    import matplotlib as mpl
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    width = cfg["width"]
    curves = data.get("series", [])
    residual = data.get("residual")
    reflections = bool(data.get("rows") and "h" in data["rows"][0])
    height = max(66, width*.63) + (24 if residual else 0)
    if not curves:
        height = max(55, (min(len(rows),16)+3)*5.5)
    with _RENDER, mpl.rc_context({"font.family":["DejaVu Sans","Microsoft YaHei"],
            "font.size":cfg["font"], "svg.fonttype":"path", "pdf.fonttype":42,
            "axes.linewidth":.7, "text.parse_math":False, "savefig.bbox":None}):
        fig=Figure(figsize=(width/25.4,height/25.4),facecolor="white",layout="constrained")
        FigureCanvasAgg(fig)
        if curves:
            if residual or reflections:
                ax,lower=fig.subplots(2,1,sharex=True,gridspec_kw={"height_ratios":[4,1 if residual else .4]})
            else:
                ax=fig.subplots()
            for i,curve in enumerate(curves):
                color = ["#163d68","#cc502a","#008073","#8050a1"][i%4]
                label = str(curve["label"])
                if len(label)>16:
                    label=label[:15]+"…"
                ax.plot(curve["x"],curve["y"],color="#222" if cfg["mono"] else color,
                        linestyle=["-","--",":","-."][i%4],lw=cfg["line"]*(.7 if i>1 else 1),
                        label=label if i<2 or reflections else ("分量" if i==2 else "_"))
            if cfg["legend"]:
                ax.legend(loc="lower center",bbox_to_anchor=(.5,1.01),frameon=False,
                          fontsize=max(6,cfg["font"]-1),ncol=2 if width<120 else 3)
                ax.margins(y=.08)
            ax.set_ylabel(data.get("ylabel","相对强度" if reflections else "强度"))
            if residual:
                lower.axhline(0,lw=.5,color="#999")
                lower.plot(residual["x"],residual["y"],color="#183850" if not cfg["mono"] else "black",lw=.7)
                lower.set_ylabel("残差")
                lower.yaxis.set_major_locator(mpl.ticker.MaxNLocator(3))
            elif reflections:
                positions=[row.get("pred",row.get("two_theta")) for row in data["rows"]]
                lower.vlines(positions,0,1,color="#222",lw=.55)
                lower.set_yticks([])
                lower.set_ylabel("hkl",rotation=0,labelpad=12)
            else:
                lower=ax
            lower.set_xlabel(data.get("axis","X"))
            lower.xaxis.set_major_locator(mpl.ticker.MaxNLocator(5 if width<120 else 8))
            for panel in fig.axes:
                panel.tick_params(direction="in",top=True,right=True)
            if cfg["reverse"]:
                ax.invert_xaxis()
        else:
            ax=fig.subplots()
            ax.axis("off")
            values=[[display(v,cfg["decimals"]) for v in row] for row in rows[:16]]
            if len(values)==1:
                values=[[k,v] for k,v in zip(head,values[0])]
                labels=["参数","数值"]
            else:
                labels=head
            table=ax.table(cellText=values,colLabels=labels,cellLoc="center",bbox=[0,.07,1,.9],edges="open")
            table.auto_set_font_size(False)
            table.set_fontsize(cfg["font"])
            for (r,c),cell in table.get_celld().items():
                cell.visible_edges="TB" if r==0 else ("B" if r==len(values) else "")
            if len(rows)>16:
                ax.text(0,0,f"前 16 行 / 共 {len(rows)} 行，完整数据见工作簿",fontsize=7)
        outputs={}
        for fmt in (["png"] if preview else ["png","svg","pdf"]):
            buf=BytesIO()
            fig.savefig(buf,format=fmt,dpi=150 if preview else cfg["dpi"])
            outputs["figure."+fmt]=buf.getvalue()
        fig.clear()
        return outputs


def build(record, project_name, options, preview=False):
    cfg=style(options)
    data=record["data"]
    params=record["params"]
    trace=params.get("provenance",{})
    source=trace.get("inputs",[])
    title=project_name+" · "+LABELS[record["operation"]]
    keys=list(dict.fromkeys(k for row in data["rows"] for k in row))
    if not keys and not data.get("series"):
        raise ValueError("当前结果没有可导出数据。")
    head=headers(data,keys) or ["结果"]
    rows=[[row.get(k) for k in keys] for row in data["rows"]]
    outputs=render(data,head,rows,cfg,preview)
    if preview:
        return outputs["figure.png"]
    caption="\n".join([title,data["summary"],data.get("axis",""),
        f"结果 {record['id']} · 版本 {trace.get('version','未知')} · 引擎 {record['engine']}",
        "参数 "+pack({k:v for k,v in params.items() if k!="provenance"}),
        *[f"{v['name']} · SHA-256 {v['sha256']} · {pack(v['conditions'])}" for v in source],
        *["需复核 · "+w for w in data.get("warnings",[])]])
    outputs.update({"caption.txt":caption.encode(),"record.json":pack(record).encode(),
                    "table.csv":csv_result(data),"table.tex":latex(head,rows,title,cfg["decimals"]),
                    "table.xlsx":workbook(head,rows,title,cfg["decimals"],caption)})
    if data.get("photo_preview"):
        import base64
        outputs["inclusion-preview.jpg"]=base64.b64decode(data["photo_preview"])
    manifest={"project":record["project"],"result":record["id"],"inputs":source,
              "style":cfg,"sha256":{k:sha256(v).hexdigest() for k,v in outputs.items()}}
    outputs["manifest.json"]=pack(manifest).encode()
    stream=BytesIO()
    with ZipFile(stream,"w",ZIP_DEFLATED) as archive:
        for key,value in outputs.items():
            archive.writestr(key,value)
    return stream.getvalue()
