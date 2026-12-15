"""Generate a publication package exclusively from one saved result."""
from hashlib import sha256
from io import BytesIO
from threading import Lock
from zipfile import ZipFile, ZIP_DEFLATED

from tablekit import latex_escape
from .app import LABELS, csv_result
from .store import pack
from .result_tables import display, matrix, report_tables

_RENDER = Lock()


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
    family = options.get("family", "sans")
    if family not in ("sans", "serif"):
        raise ValueError("版式字体仅支持 sans 或 serif。")
    if family == "serif":
        out["family"] = family
    note = options.get("footnote", "")
    if not isinstance(note, str) or len(note) > 160 or (note and not note.isprintable()):
        raise ValueError("版式脚注须为单行可打印文本，最多 160 个字符。")
    if note.strip():
        out["footnote"] = note.strip()
    return out


def template_style(values):
    """Accept exactly the choices supported by the desktop publication dialog."""
    choices = {"width": range(70, 221), "dpi": (300, 600), "decimals": (2, 3, 4, 5, 6),
               "font": (7, 8, 9, 10), "line": (.6, 1, 1.5, 2)}
    if not isinstance(values, dict):
        raise ValueError("模板版式需要键值对象。")
    for key, value in values.items():
        if key in ("footnote", "family"):
            continue  # Validated by style() for both templates and individual exports.
        if key in choices:
            valid = type(value) in (int, float) and value in choices[key]
        else:
            valid = key in ("mono", "reverse", "legend") and type(value) is bool
        if not valid:
            raise ValueError(f"模板版式参数无效 · {key}")
    normalized = style(values)
    for key in ("width", "font"):
        normalized[key] = int(normalized[key])
    return normalized


def latex(head, rows, title, digits, footnote=""):
    slash = chr(92)
    lines = ["% XeLaTeX + ctex + booktabs + graphicx", slash+"begin{table}[htbp]",
             slash+"centering", slash+"caption{"+latex_escape(title)+"}",
             slash+"resizebox{"+slash+"linewidth}{!}{%",
             slash+"begin{tabular}{l"+"r"*(len(head)-1)+"}", slash+"toprule"]
    for index,row in enumerate([head]+rows):
        lines.append(" & ".join(latex_escape(display(v,digits)) for v in row)+" "+slash*2)
        if index == 0:
            lines.append(slash+"midrule")
    lines.extend([slash+"bottomrule",slash+"end{tabular}}"])
    if footnote:
        lines.append(slash+"par "+slash+"footnotesize "+latex_escape(footnote))
    lines.append(slash+"end{table}")
    return "\n".join(lines).encode()


def workbook(head, rows, title, digits, caption, stats):
    from openpyxl import Workbook
    from openpyxl.styles import Font, Border, Side, Alignment
    from openpyxl.utils import get_column_letter
    book = Workbook()
    sheet = book.active
    def write_sheet(sheet, head, rows):
        sheet.freeze_panes = "B2"
        edge = Side(style="medium",color="223954")
        for r,values in enumerate([head]+rows,1):
            for c,value in enumerate(values,1):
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

    sheet.title = "分析结果"
    write_sheet(sheet, head, rows)
    info = book.create_sheet("方法与来源")
    info.column_dimensions["A"].width = 95
    for n,line in enumerate([title]+caption.splitlines(),1):
        cell=info.cell(n,1,line)
        cell.data_type="s"
        cell.alignment=Alignment(wrap_text=True)
        info.row_dimensions[n].height=40
    if stats:
        write_sheet(book.create_sheet("分组统计"), *matrix({"rows": stats}))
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
    height = max(66, width*.63) + (24 if residual else 0) + (10 if residual and reflections else 0)
    if not curves:
        height = max(55, (min(len(rows),16)+3)*5.5)
    facets=data.get("facets") and len(curves)>1
    spectral = data.get("spectral_view")
    if spectral:
        from . import spectral_views
        height = spectral_views.height(spectral, cfg)
    elif facets:
        if len(curves)>8:
            raise ValueError("分面图最多 8 条曲线，请分批导出。")
        height=32*len(curves)+20
    view = data.get("projection")
    if view:
        import math
        from . import crystal_views
        columns = 2 if width >= 105 else 1
        size = width / columns
        legend_cols = max(1, int(width*2.83/(cfg["font"]*6)))
        footer = 5 + .65*cfg["font"]*math.ceil(len(view["legend"])/legend_cols)
        height = size*math.ceil(len(view["panels"])/columns) + footer
    families = ["DejaVu Sans", "Microsoft YaHei"]
    if cfg.get("family") == "serif":
        families = ["DejaVu Serif", "SimSun", *families]
    with _RENDER, mpl.rc_context({"font.family":families,
            "font.size":cfg["font"], "svg.fonttype":"path", "pdf.fonttype":42,
            "axes.linewidth":.7, "text.parse_math":False, "savefig.bbox":None}):
        note = cfg.get("footnote", "")
        note_mm = 0
        if note:
            from matplotlib.backends.backend_agg import RendererAgg
            from matplotlib.font_manager import FontProperties
            renderer = RendererAgg(1, 1, 144)
            font = FontProperties(size=cfg["font"])
            lines = [""]
            for char in note:
                candidate = lines[-1] + char
                if renderer.get_text_width_height_descent(candidate, font, False)[0] > width*.89*144/25.4:
                    lines.append(char)
                else:
                    lines[-1] = candidate
            note_mm = 4 + len(lines)*cfg["font"]*1.6*25.4/72
            height += note_mm
        fig=Figure(figsize=(width/25.4,height/25.4),facecolor="white",layout="none" if view else "constrained")
        FigureCanvasAgg(fig)
        if view:
            crystal_views.draw(fig, view, cfg, columns, size, footer + note_mm)
            if note:
                for legend in fig.legends:
                    legend.set_bbox_to_anchor((.5, note_mm/height))
        elif spectral:
            spectral_views.draw(fig, data, cfg)
        elif facets:
            axes=fig.subplots(len(curves),1,sharex=True,sharey=True)
            for i,(ax,curve) in enumerate(zip(axes,curves)):
                ax.plot(curve["x"],curve["y"],lw=cfg["line"],color="black" if cfg["mono"] else "#163d68")
                ax.set_title(curve["label"][:24],loc="left",fontsize=cfg["font"])
                ax.tick_params(direction="in")
            axes[-1].set_xlabel(data["axis"])
            fig.supylabel(data["ylabel"],fontsize=cfg["font"])
            if cfg["reverse"]:
                axes[-1].invert_xaxis()
        elif curves:
            hkl_axis = None
            lower = None
            if residual and reflections:
                ax,hkl_axis,lower=fig.subplots(3,1,sharex=True,
                                               gridspec_kw={"height_ratios":[4,.45,1]})
            elif residual:
                ax,lower=fig.subplots(2,1,sharex=True,gridspec_kw={"height_ratios":[4,1]})
            elif reflections:
                ax,hkl_axis=fig.subplots(2,1,sharex=True,gridspec_kw={"height_ratios":[4,.4]})
            else:
                ax=fig.subplots()
            for i,curve in enumerate(curves):
                color = ["#163d68","#cc502a","#008073","#8050a1"][i%4]
                label = str(curve["label"])
                if len(label)>16:
                    label=label[:15]+"…"
                ax.plot(curve["x"],curve["y"],color="#222" if cfg["mono"] else color,
                        linestyle=["-","--",":","-."][i%4],lw=cfg["line"]*(.7 if i>1 else 1),
                        label=label if i<2 or reflections or data.get("comparison") else ("分量" if i==2 else "_"))
            if data.get("rows") and "peak_id" in data["rows"][0]:
                # Keep the recorded IDs even when a dense peak cluster cannot fit all labels.
                xmin, xmax = ax.get_xlim()
                last = -1.0
                for peak in data["rows"]:
                    x = peak.get("center", peak.get("x"))
                    if x is None:
                        continue
                    fraction = (x-xmin) / (xmax-xmin)
                    if fraction-last < (len(str(peak["peak_id"]))+1)*cfg["font"]/(width*2):
                        continue
                    last = fraction
                    ax.text(x, .98, str(peak["peak_id"]), transform=ax.get_xaxis_transform(),
                            ha="center", va="top", fontsize=max(6, cfg["font"]-1))
                low, high = ax.get_ylim()
                ax.set_ylim(low, high + .15*(high-low))
            if cfg["legend"]:
                ax.legend(loc="lower center",bbox_to_anchor=(.5,1.01),frameon=False,
                          fontsize=max(6,cfg["font"]-1),ncol=2 if width<120 else 3)
                ax.margins(y=.08)
            ax.set_ylabel(data.get("ylabel","相对强度" if reflections else "强度"))
            if reflections:
                positions=[row.get("pred",row.get("two_theta")) for row in data["rows"]]
                hkl_axis.vlines(positions,0,1,color="#222",lw=.55)
                hkl_axis.set_yticks([])
                hkl_axis.set_ylabel("hkl",rotation=0,labelpad=12)
            if residual:
                lower.axhline(0,lw=.5,color="#999")
                lower.plot(residual["x"],residual["y"],color="#183850" if not cfg["mono"] else "black",lw=.7)
                lower.set_ylabel(residual.get("axis_label","残差"))
                lower.yaxis.set_major_locator(mpl.ticker.MaxNLocator(3))
                lower.set_xlabel(data.get("axis","X"))
                lower.xaxis.set_major_locator(mpl.ticker.MaxNLocator(5 if width<120 else 8))
            elif reflections:
                hkl_axis.set_xlabel(data.get("axis","X"))
                hkl_axis.xaxis.set_major_locator(mpl.ticker.MaxNLocator(5 if width<120 else 8))
            else:
                ax.set_xlabel(data.get("axis","X"))
                ax.xaxis.set_major_locator(mpl.ticker.MaxNLocator(5 if width<120 else 8))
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
        if note:
            bottom = note_mm/height
            if not view:
                fig.get_layout_engine().set(rect=(0, bottom, 1, 1-bottom))
            fig.text(.045, bottom/2, "\n".join(lines), ha="left", va="center", fontsize=cfg["font"])
        outputs={}
        for fmt in (["png"] if preview else ["png","svg","pdf"]):
            buf=BytesIO()
            fig.savefig(buf,format=fmt,dpi=150 if preview else cfg["dpi"])
            outputs["figure."+fmt]=buf.getvalue()
        fig.clear()
        return outputs


def build(record, project_name, options, preview=False):
    batch = record["params"].get("provenance", {}).get("batch", {})
    cfg = style({**batch.get("publication", {}), **options})
    data=record["data"]
    if "mono" not in options and data.get("spectral_view"):
        cfg["mono"] = data["spectral_view"]["palette"] == "mono"
    params=record["params"]
    trace=params.get("provenance",{})
    source=trace.get("inputs",[])
    title=project_name+" · "+LABELS[record["operation"]]
    head, rows = matrix(data)
    if not head and not data.get("series"):
        raise ValueError("当前结果没有可导出数据。")
    head = head or ["结果"]
    stats=data.get("statistics") or []
    stats_head, stats_rows = matrix({"rows": stats})
    if stats and not data.get("series"):
        outputs=render(data,stats_head,stats_rows,cfg,preview)
    else:
        outputs=render(data,head,rows,cfg,preview)
    if preview:
        return outputs["figure.png"]
    caption="\n".join([title,data["summary"],data.get("axis",""),
        *(["指标 "+pack(data["metrics"])] if data.get("metrics") else []),
        *(["脚注 "+cfg["footnote"]] if "footnote" in cfg else []),
        f"结果 {record['id']} · 版本 {trace.get('version','未知')} · 引擎 {record['engine']}",
        "参数 "+pack({k:v for k,v in params.items() if k!="provenance"}),
        *(["归一化 "+pack(data["normalization"])] if data.get("normalization") else []),
        *(["图中数字对应峰号，密集处省略部分标记，完整峰号见表。"]
          if data.get("rows") and "peak_id" in data["rows"][0] and not data.get("baseline_counts") else []),
        *[f"{v['name']} · SHA-256 {v['sha256']} · {pack(v['conditions'])}" for v in source],
        *["需复核 · "+w for w in data.get("warnings",[])]])
    from html import escape
    outputs["report.html"] = (
        '<!doctype html><html lang="zh"><meta charset="utf-8"><title>' + escape(title)
        + '</title><style>body{font-family:sans-serif;margin:2em}table{border-collapse:collapse;'
          'border-block:2px solid}th,td{padding:.45em;text-align:left}th{border-bottom:1px solid}'
          'pre{white-space:pre-wrap;overflow-wrap:anywhere}img{max-width:100%}</style>'
        + '<h1>' + escape(title) + '</h1><img src="figure.svg" alt="结果图">'
        + report_tables(data, cfg["decimals"]) + '<pre>' + escape(caption) + '</pre></html>'
    ).encode()
    outputs.update({"caption.txt":caption.encode(),"record.json":pack(record).encode(),
                    "table.csv":csv_result(data),"table.tex":latex(head,rows,title,cfg["decimals"],cfg.get("footnote","")),
                    "table.xlsx":workbook(head,rows,title,cfg["decimals"],caption,stats)})
    if stats:
        outputs["statistics.csv"]=csv_result({"rows":stats})
        outputs["statistics.tex"]=latex(stats_head,stats_rows,title,cfg["decimals"])
    if data.get("photo_preview"):
        import base64
        outputs["inclusion-preview.jpg"]=base64.b64decode(data["photo_preview"])
    manifest={"project":record["project"],"result":record["id"],"inputs":source,
              "parent":trace.get("parent"),"version":trace.get("version"),
              "method":record["operation"],"engine":record["engine"],"batch":trace.get("batch"),
              "style":cfg,"sha256":{k:sha256(v).hexdigest() for k,v in outputs.items()}}
    outputs["manifest.json"]=pack(manifest).encode()
    stream=BytesIO()
    with ZipFile(stream,"w",ZIP_DEFLATED) as archive:
        for key,value in outputs.items():
            archive.writestr(key,value)
    return stream.getvalue()
