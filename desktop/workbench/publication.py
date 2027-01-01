"""Generate a publication package exclusively from one saved result."""
from hashlib import sha256
from io import BytesIO
from threading import RLock
from zipfile import ZipFile, ZIP_DEFLATED

from .tex_report import standalone, text as latex_escape
from .app import LABELS, csv_result
from .store import pack
from . import artwork, plot_marks, spectrum_output, sc_fonts
from .result_tables import coordinate_columns, display, matrix, report_tables

_RENDER = RLock()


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
    for key in ("tiff","eps","docx","transparent"):
        if type(options.get(key,False)) is not bool:
            raise ValueError("版式附件开关必须为布尔值。")
        if options.get(key):
            out[key] = True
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
            valid = key in ("mono", "reverse", "legend","tiff","eps","docx","transparent") and type(value) is bool
        if not valid:
            raise ValueError(f"模板版式参数无效 · {key}")
    normalized = style(values)
    for key in ("width", "font"):
        normalized[key] = int(normalized[key])
    return normalized


def latex(head, rows, title, digits, footnote=""):
    slash = chr(92)
    coord = coordinate_columns(head)
    spec = "l"+"r"*(len(head)-1) if coord is None else "c"*len(head)
    lines = ["% XeLaTeX + ctex + booktabs + graphicx", slash+"begin{table}[htbp]",
             slash+"centering", slash+"caption{"+latex_escape(title)+"}",
             slash+"resizebox{"+slash+"linewidth}{!}{%",
             slash+"begin{tabular}{"+spec+"}", slash+"toprule"]
    if coord is not None:
        band = [""]*len(head)
        band[coord:coord+3] = [slash+"multicolumn{3}{c}{分数坐标}"]
        lines.extend([" & ".join(band)+" "+slash*2, slash+f"cmidrule(lr){{{coord+1}-{coord+3}}}"])
        head=list(head)
        head[coord:coord+3] = list("xyz")
    for index,row in enumerate([head]+rows):
        lines.append(" & ".join(latex_escape(display(v,digits)) for v in row)+" "+slash*2)
        if index == 0:
            lines.append(slash+"midrule")
    lines.extend([slash+"bottomrule",slash+"end{tabular}}"])
    if footnote:
        lines.append(slash+"par "+slash+"footnotesize "+latex_escape(footnote))
    lines.append(slash+"end{table}")
    return "\n".join(lines).encode()


def workbook(head, rows, title, digits, caption, stats, paper=None):
    from openpyxl import Workbook
    from openpyxl.cell.rich_text import CellRichText, TextBlock
    from openpyxl.cell.text import InlineFont
    from openpyxl.styles import Font, Border, Side, Alignment
    from openpyxl.utils import get_column_letter
    book = Workbook()
    sheet = book.active
    header_font = Font(name=sc_fonts.OFFICE_SERIF, charset=134, bold=True, color="153555")
    text_font = Font(name=sc_fonts.OFFICE_SERIF, charset=134)

    def write_text(cell, heading=False):
        cell.data_type = "s"
        cell.font = header_font if heading else text_font
        if sc_fonts.OFFICE_SPECIAL.search(cell.value):
            # Inline formatting keeps the original Unicode, spaces and literal
            # formula-like input. Never convert a numeric cell into text.
            cell.value = CellRichText([
                TextBlock(InlineFont(rFont=font, b=heading, color="153555" if heading else None), part)
                if font else part for part, font in sc_fonts.office_runs(cell.value)
            ])

    def write_sheet(sheet, head, rows, *, raw=False):
        sheet.freeze_panes = "B2"
        edge = Side(style="medium",color="223954")
        for r,values in enumerate([head]+rows,1):
            for c,value in enumerate(values,1):
                cell = sheet.cell(r,c,value)
                if isinstance(value,str):
                    write_text(cell, r == 1)
                elif r==1:
                    cell.font=header_font
                if r==1:
                    cell.border=Border(top=edge,bottom=Side(style="thin"))
                    sheet.column_dimensions[get_column_letter(c)].width=max(16,len(str(value))*2+4)
                elif r==len(rows)+1:
                    cell.border=Border(bottom=edge)
                if isinstance(value,float) and not raw:
                    cell.number_format = ("0"+("."+"0"*digits if digits else "")+
                                          ("E+00" if value and abs(value)<0.5*10**-digits else ""))
        sheet.auto_filter.ref = sheet.dimensions

    sheet.title = "分析结果"
    write_sheet(sheet, head, rows)
    info = book.create_sheet("方法与来源")
    info.column_dimensions["A"].width = 95
    for n,line in enumerate([title]+caption.splitlines(),1):
        cell=info.cell(n,1,line)
        write_text(cell)
        cell.alignment=Alignment(wrap_text=True)
        info.row_dimensions[n].height=40
    if paper:
        write_sheet(book.create_sheet("原始数值"),paper["raw_head"],paper["raw_rows"],raw=True)
        fields=["label","result","version","method","name","asset","sha256","output_sha256","first","count"]
        labels=["样品","结果 ID","版本","方法","文件","原件 ID","原件 SHA-256","结果 SHA-256","起始行","行数"]
        if paper.get("qualified_sources"):
            fields.extend(["project","sample"])
            labels.extend(["来源项目 ID","来源样品"])
        values=[[item[k] for k in fields] for item in paper["sources"]]
        if paper["sources"] and paper["sources"][0].get("calibration"):
            labels.extend(["待测组分","浓度单位","模型 SHA-256","质控"])
            for row, item in zip(values, paper["sources"], strict=True):
                row.extend(item["calibration"][k] for k in ("analyte","unit","model_sha256","qc_status"))
        write_sheet(book.create_sheet("行来源"),labels,values)
    if stats:
        write_sheet(book.create_sheet("分组统计"), *matrix({"rows": stats}))
    stream=BytesIO()
    book.save(stream)
    return stream.getvalue()


def print_settings(cfg):
    """Make standalone and composite output independent of ambient plotting styles."""
    return {
        **sc_fonts.print_fonts(cfg.get("family", "sans") == "serif"),
        "font.size": cfg["font"], "font.weight": "normal",
        "axes.labelsize": cfg["font"], "xtick.labelsize": cfg["font"], "ytick.labelsize": cfg["font"],
        "axes.linewidth": .7, "axes.unicode_minus": True, "axes.grid": False,
        "axes.edgecolor": "black", "axes.facecolor": "white", "axes.labelcolor": "black",
        "xtick.color": "black", "ytick.color": "black", "text.color": "black",
        "xtick.labelcolor": "inherit", "ytick.labelcolor": "inherit", "legend.labelcolor": "black",
        "figure.facecolor": "white", "savefig.facecolor": "auto", "savefig.bbox": None,
        "svg.fonttype": "path", "ps.fonttype": 3, "ps.useafm": False,
    }


def narrow_log_ticks(axis, limits):
    """A narrow logarithmic interval may not contain a decade tick."""
    import math
    import matplotlib.ticker as ticker
    lo, hi = sorted(limits)
    if hi/lo < 10:
        ticks = [math.exp(math.log(lo)+(math.log(hi)-math.log(lo))*f)
                 for f in (.08, .36, .64, .92)]
        axis.set_major_locator(ticker.FixedLocator(ticks))
        for digits in range(5, 18):
            if len({format(value, f".{digits}g") for value in ticks}) == len(ticks):
                axis.set_major_formatter(ticker.FormatStrFormatter(f"%.{digits}g"))
                break
        else:
            raise ValueError("对数范围过窄，刻度无法区分，请扩大范围。")
        axis.set_minor_locator(ticker.NullLocator())


def render(data, head, rows, cfg, preview=False, *, target=None, table_info=None, objects=None):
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
    if data.get("spectral_stats"):
        mode=data["spectral_stats"]["mode"]
        height=max(175,width*1.15) if mode=="pca" else max(92,width*.95)
        if mode=="methods":
            height=max(166,width*1.1)
    if data.get("joint_fit"):
        height=70*len(data["joint_fit"])
    if data.get("preprocessing"):
        height = max(158,width*.95) + (32 if width<105 else 0)
    if data.get("multiphase"):
        height=max(115,width*.84)+6*len(data["multiphase"]["phases"])
    if data.get("cell_refinement"):
        height=max(70,width*.62)
    if data.get("gem_report"):
        traces=data["gem_report"]["traces"]
        height=(max(86, 54*len({t["kind"] for t in traces})+10*len(traces))
                if traces else max(58, 9*len(data["rows"])+20))
    if data.get("colorimetry"):
        height=max(147,width*1.15)
    if data.get("microscopy"):
        micro=data["microscopy"]
        height=max(60,min(270,width*micro["height"]/micro["width"]))
    if data.get("quantitation"):
        height=max(117,width*.9)
        if data["quantitation"].get("reconstruction"):
            height += 16
    if data.get("pls"):
        height=max(127,width*.94)
    if data.get("vendor_comparison"):
        height=max(130,width*.94)
    if data.get("beam_correction"):
        height=max(128,width*.96)
    if data.get("series_trend"):
        height=max(72,width*.68)
    if data.get("line_width") or data.get("gsas_profile") or data.get("absorption_bands"):
        height=max(115,width*.85)
    if data.get("section"):
        height=max(85,width*.88)*(1.8 if data["section"].get("hull") else 1)
        if saved := data["section"].get("studio", {}).get("render"):
            vw, vh = saved["viewport"]
            height = max(65., min(width*1.35, width*vh/vw) + 17.)
    grid = data.get("grid_plot")
    if grid:
        height = max(75,width*.84)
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
        columns = 2 if width >= 105 and len(view["panels"]) > 1 else 1
        size = width / columns
        legend_cols = max(1, int(width*2.83/(cfg["font"]*6)))
        footer = (5 + .65*cfg["font"]*math.ceil(len(view["legend"])/legend_cols)) if cfg["legend"] else 0
        height = size*math.ceil(len(view["panels"])/columns) + footer
    method = None
    if data.get("research", {}).get("figure"):
        from .research import METHODS
        method = METHODS.get(data["research"]["operation"])
        if method is None or not method.draw:
            raise ValueError("当前版本无法绘制这一科研方法，请更新后再打开。")
        height = method.height(data, width) if method.height else max(78, .84*width)
    settings = print_settings(cfg)
    if data.get("_full_spectrum") or data.get("workspace"):
        settings["path.simplify"] = False
    with _RENDER, mpl.rc_context(settings):
        paper=data.get("paper_table")
        layout=None
        if paper:
            from .paper_tables import page_layout, draw_page
            limit=target.bbox.height*25.4/target.dpi if target is not None else 350
            layout=page_layout(paper,head,rows,cfg,limit,groups=data.get("table_groups"))
            height=limit if target is not None else layout["height"]
        note = "" if paper else cfg.get("footnote", "")
        note_mm = 0
        if note:
            from matplotlib.backends.backend_agg import RendererAgg
            from matplotlib.font_manager import FontProperties
            renderer = RendererAgg(1, 1, 144)
            font = FontProperties(size=cfg["font"])
            def note_width(value):
                return renderer.get_text_width_height_descent(value, font, False)[0]
            lines = sc_fonts.wrap_measured(note, note_width, width*.89*144/25.4)
            note_mm = 4 + len(lines)*cfg["font"]*1.6*25.4/72
            height += note_mm
        if target is None:
            fig=Figure(figsize=(width/25.4,height/25.4),facecolor="white",layout="none" if view or paper else "constrained")
            FigureCanvasAgg(fig)
        else:
            fig=target
        if method:
            # The preview canvas is always 150 dpi. Do not rasterize a 600
            # dpi volume or crystal just to resize it for the same viewport.
            # Copy the style so the proof and export retain the requested dpi.
            method.draw(fig, data, {**cfg, "dpi":150} if preview else cfg)
        elif paper:
            draw_page(fig,layout,width,height)
        elif view:
            crystal_views.draw(fig, view, cfg, columns, size, footer + note_mm)
            if note:
                for legend in fig.legends:
                    legend.set_bbox_to_anchor((.5, note_mm/height))
        elif grid:
            from .grid_plots import draw as draw_grid
            draw_grid(fig, grid, cfg)
        elif data.get("gem_report"):
            from .gem_report import draw
            draw(fig,data,cfg)
        elif data.get("colorimetry"):
            from .colorimetry import draw
            draw(fig,data,cfg)
        elif data.get("absorption_bands"):
            from .absorption_bands import draw
            draw(fig,data,cfg)
        elif data.get("microscopy"):
            from .microscopy import draw
            draw(fig,data,cfg)
        elif data.get("gsas_profile"):
            from .gsas_exchange import draw
            draw(fig,data,cfg)
        elif data.get("series_trend"):
            from .series_plot import draw
            draw(fig,data,cfg)
        elif data.get("beam_correction"):
            from .beam_plot import draw
            draw(fig,data,cfg)
        elif data.get("vendor_comparison"):
            from .vendor_plot import draw
            draw(fig,data,cfg)
        elif data.get("pls"):
            from .pls_plot import draw
            draw(fig,data,cfg)
        elif data.get("quantitation"):
            from .quantitation_plot import draw
            draw(fig,data,cfg)
        elif data.get("line_width"):
            from .line_width import draw
            draw(fig,data,cfg)
        elif data.get("cell_refinement"):
            from .cell_refinement import draw
            draw(fig,data,cfg)
        elif data.get("multiphase"):
            from .xrd_phases import draw
            draw(fig,data,cfg)
        elif data.get("section"):
            if data["section"].get("studio", {}).get("render"):
                from . import crystal_studio_render
                crystal_studio_render.draw(fig, data, cfg, preview=preview)
            else:
                from .crystal_section import draw
                draw(fig,data,cfg)
        elif data.get("evidence"):
            from .peak_library import draw
            draw(fig, data, cfg)
        elif data.get("spectral_stats"):
            from .spectral_statistics import draw
            draw(fig,data,cfg)
        elif data.get("joint_fit"):
            from .joint_fit import draw
            draw(fig,data,cfg)
        elif data.get("preprocessing"):
            from .preprocessing import draw
            draw(fig,data,cfg)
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
            gap = plot_marks.Gap(data) if data.get("marks") else None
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
            right = ax.twinx() if data.get("ylabel_right") else None
            if right is not None:
                right.set_ylabel(data["ylabel_right"])
            from .spectral_views import symbol
            for i,curve in enumerate(curves):
                style = symbol(i)
                color = style["color"]
                label = plot_marks.legend_label(curve)
                variant=data.get("extension_chart")
                if variant in ("scatter","step","area","sticks"):
                    ink="#222" if cfg["mono"] else "#1758bd"
                    x,y=curve["x"],curve["y"]
                    if variant=="scatter":
                        ax.scatter(x,y,s=5,color=ink,label=label)
                    elif variant=="sticks":
                        ax.vlines(x,0,y,color=ink,linewidths=cfg["line"],label=label)
                    elif variant=="area":
                        ax.fill_between(x,0,y,color=ink,alpha=.2)
                        ax.plot(x,y,color=ink,lw=cfg["line"],label=label)
                    else:
                        ax.step(x,y,where="mid",color=ink,lw=cfg["line"],label=label)
                    continue
                if data.get("sheet_plot"):
                    target_axis = right if curve.get("side")=="right" else ax
                    if right is not None:
                        label = ("右 · " if target_axis is right else "左 · ") + label
                    plot_marks.sheet_curve(target_axis, curve, cfg, i, label, gap)
                    continue
                # Only fitted components get a lighter stroke. Comparison series
                # and background curves retain the chosen physical line width.
                component = i >= 2 and residual and not reflections and not data.get("comparison")
                dash = (0, style["dash"]) if style["dash"] else "-"
                ink, weight, dash, _ = artwork.stroke(cfg, i, i, color, cfg["line"]*(.7 if component else 1), dash)
                line, = ax.plot(curve["x"], curve["y"], color=ink, lw=weight, linestyle=dash,
                                label=("_" if component and len(curves) > 8 else label))
                if i >= 8:
                    line.set_marker(style["marker"])
                    line.set_markersize(3)
                    line.set_markevery(max(1, len(curve["x"])//12))
            placements = cfg.get("appearance", {}).get("placements", {})
            if data.get("rows") and "peak_id" in data["rows"][0]:
                plot_marks.peak_labels(ax, data["rows"], max(6,cfg["font"]-1),
                                       cfg.get("appearance", {}).get("peakLabels", "number"),
                                       objects=objects if not data.get("baseline_counts") else None,
                                       placements=placements, mono=cfg["mono"])
            if cfg["legend"]:
                handles, labels = ax.get_legend_handles_labels()
                if right is not None:
                    extra, names = right.get_legend_handles_labels()
                    handles.extend(extra)
                    labels.extend(names)
                    right.margins(y=.08)
                corner = cfg.get("appearance", {}).get("legend", "above")
                position = (dict(loc="lower center", bbox_to_anchor=(.5, 1.01)) if corner == "above" else
                            dict(loc="upper " + corner))
                columns = 1 if corner != "above" or (data.get("sheet_plot") and width<120) else (2 if width<120 else 3)
                manual = placements.get("legend")
                if manual is not None:
                    position = dict(loc="center", bbox_to_anchor=(manual[0], 1-manual[1]),
                                    bbox_transform=fig.transFigure, borderaxespad=0)
                legend = ax.legend(handles, labels, **position, frameon=False,
                                   fontsize=max(6,cfg["font"]-1), ncol=columns)
                if manual is not None:
                    legend.set_in_layout(False)
                if labels and target is None and (objects is not None or manual is not None):
                    from .paper_objects import region
                    def legend_box(event):
                        rect = legend.get_window_extent(event.renderer)
                        if manual is not None and (rect.x0 < -0.5 or rect.y0 < -0.5 or
                                rect.x1 > fig.bbox.x1+.5 or rect.y1 > fig.bbox.y1+.5):
                            raise ValueError("图例超出版面，请移回图内或恢复图例位置。")
                        region(objects, fig.bbox, "legend", "legend", rect)
                    fig.canvas.mpl_connect("draw_event", legend_box)
                ax.margins(y=.08)
            ax.set_ylabel(artwork.label(data.get("ylabel","相对强度" if reflections else "强度"), cfg, "y"))
            if data.get("display_offsets") and not cfg["legend"]:
                for side, axis in (("left", ax), ("right", right)):
                    if axis is not None and any(v["side"] == side for v in data["display_offsets"]):
                        axis.set_ylabel(axis.get_ylabel() + "（显示偏移）")
            if reflections:
                positions=[row.get("pred",row.get("two_theta")) for row in data["rows"]]
                if data.get("difference"):
                    bounds = data["difference"]
                    positions = [x for x in positions if bounds["lo"] <= x <= bounds["hi"]]
                hkl_axis.vlines(positions,0,1,color="#222",lw=.55)
                hkl_axis.set_yticks([])
                hkl_axis.set_ylabel("hkl",rotation=0,labelpad=12)
            if residual:
                lower.axhline(0,lw=.5,color="#999")
                ink, weight, dash, _ = artwork.stroke(cfg, "residual", len(curves), "#183850", cfg["line"]*.7)
                lower.plot(residual["x"],residual["y"],color=ink,lw=weight,linestyle=dash)
                lower.set_ylabel(residual.get("axis_label","残差"))
                lower.yaxis.set_major_locator(mpl.ticker.MaxNLocator(3))
                lower.set_xlabel(artwork.label(data.get("axis","X"), cfg, "x"))
                lower.xaxis.set_major_locator(mpl.ticker.MaxNLocator(5 if width<120 else 8))
            elif reflections:
                hkl_axis.set_xlabel(artwork.label(data.get("axis","X"), cfg, "x"))
                hkl_axis.xaxis.set_major_locator(mpl.ticker.MaxNLocator(5 if width<120 else 8))
            else:
                ax.set_xlabel(artwork.label(data.get("axis","X"), cfg, "x"))
                ax.xaxis.set_major_locator(mpl.ticker.MaxNLocator(5 if width<120 else 8))
            axes_config=data.get("axes",{})
            if gap and gap.mark:
                gap.decorate(ax)
            elif axes_config.get("xLog"):
                ax.set_xscale("log")
            if axes_config.get("yLog"):
                ax.set_yscale("log")
            if data.get("workspace"):
                ax.set_xlim(*data["workspace"]["range"])
            frame = data.get("plot_limits") if data.get("sheet_plot") else None
            if frame:
                if not (gap and gap.mark):
                    ax.set_xlim(*frame["x"])
                ax.set_ylim(*frame["y"])
            scales = [(ax.xaxis,ax.get_xlim(),axes_config.get("xLog") and not (gap and gap.mark)),
                      (ax.yaxis,ax.get_ylim(),axes_config.get("yLog"))]
            if right is not None:
                if axes_config.get("y2Log"):
                    right.set_yscale("log")
                if frame:
                    right.set_ylim(*frame["y2"])
                if axes_config.get("y2Reverse"):
                    right.invert_yaxis()
                scales.append((right.yaxis,right.get_ylim(),axes_config.get("y2Log")))
            for axis, limits, enabled in scales:
                if enabled:
                    narrow_log_ticks(axis, limits)
            if axes_config.get("yReverse"):
                ax.invert_yaxis()
            for panel in fig.axes:
                panel.tick_params(direction="in",top=True,right=right is None or panel is right)
            if cfg["reverse"]:
                ax.invert_xaxis()
            if data.get("ticks"):
                plot_marks.apply_ticks(ax, right, data, gap)
            if gap:
                plot_marks.decorate(ax, data, cfg, gap, right=right, objects=objects)
        else:
            # Reuse the publication table layout. Equal-width matplotlib cells
            # can overlap even for a seven-column list of fractional coordinates.
            from .paper_tables import page_layout, draw_page
            groups = data.get("table_groups")
            values = [[display(v,cfg["decimals"]) for v in row] for row in rows[:64 if groups else 16]]
            if len(values) == 1 and groups is None:
                values = [[k, v] for k, v in zip(head, values[0])]
                labels, total = ["参数", "数值"], len(values)
            else:
                labels, total = head, len(rows)
            limit = target.bbox.height * 25.4 / target.dpi if target is not None else 350
            layout = page_layout({"title":"", "note":""}, labels, values, cfg, limit,
                                 total_rows=total, groups=groups)
            if target is None:
                height = layout["height"]
                fig.set_layout_engine("none")
                fig.set_size_inches(width/25.4, height/25.4, forward=False)
            else:
                height = limit
            draw_page(fig, layout, width, height)
            note = ""  # Already in the table footer, including on multi-panel pages.
        if data.get("_legacy_envelope") and fig.axes:
            ax = fig.axes[0]
            ax.text(.015, .02, "旧版抽稀曲线 · 请重算", transform=ax.transAxes,
                    fontsize=min(cfg["font"], 8), color="black" if cfg["mono"] else "#994400",
                    bbox={"facecolor": "white", "edgecolor": "none", "pad": 1}, zorder=10)
        if note:
            bottom = note_mm/height
            if not view:
                fig.get_layout_engine().set(rect=(0, bottom, 1, 1-bottom))
            fig.text(.045, bottom/2, "\n".join(lines), ha="left", va="center", fontsize=cfg["font"], parse_math=False)
        if table_info is not None and layout is not None:
            table_info.update(font=layout["size"], columns=layout.get("column_count", len(layout["widths"])),
                              shown=len(layout["lines"])-1, coordinate_group=layout.get("coord"))
            if "groups" in layout:
                table_info["groups"] = layout["groups"]
        if target is not None:
            return height
        return encode_figure(fig, cfg, preview)


def encode_figure(fig, cfg, preview):
    outputs={}
    formats = ["png"] if preview else ["png","svg","pdf"]
    if not preview and cfg.get("eps"):
        formats.append("eps")
    for fmt in formats:
        buf=BytesIO()
        fig.savefig(buf,format=fmt,dpi=150 if preview else cfg["dpi"],
                    transparent=bool(not preview and cfg.get("transparent") and fmt!="eps"))
        outputs["figure."+fmt]=buf.getvalue()
    if not preview and cfg.get("tiff"):
        from PIL import Image
        with Image.open(BytesIO(outputs["figure.png"])) as png:
            buf = BytesIO()
            png.convert("RGBA" if cfg.get("transparent") else "RGB").save(buf,format="TIFF",compression="tiff_lzw",
                                    dpi=(cfg["dpi"],cfg["dpi"]))
            outputs["figure.tiff"] = buf.getvalue()
    fig.clear()
    return outputs


def difference_csv(data):
    """Only combine complete columns on the same grid, including for old records."""
    import csv
    from io import StringIO
    measured, simulated = data["series"]
    residual = data["residual"]
    x = measured["x"]
    if not (len(x) == data["difference"]["points"] and x == simulated["x"] == residual["x"]
            and all(len(series["y"]) == len(x) for series in (measured, simulated, residual))):
        return None
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(["2θ (°)", "实测处理强度", "模拟处理强度", "差值 (实测−模拟)"])
    writer.writerows(zip(x, measured["y"], simulated["y"], residual["y"]))
    return stream.getvalue().encode("utf-8-sig")


def describe(record, title, cfg, outputs):
    data, params = spectrum_output.desktop_view(record)["data"], record["params"]
    trace = params.get("provenance", {})
    source = trace.get("inputs", [])
    peak_mode = cfg.get("appearance", {}).get("peakLabels", "number")
    peak_note = {"number":"图中数字对应峰号，密集处省略部分标记，完整峰号见表。",
                 "position":"图中数字为峰位，单位同横轴。密集处省略部分标记，完整数值见峰表。",
                 "none":"图中未标注峰，完整数值见峰表。"}[peak_mode]
    caption="\n".join([title,data["summary"],data.get("axis",""),
        *spectrum_output.caption_lines(record),
        *(["指标 "+pack(data["metrics"])] if data.get("metrics") else []),
        *(["脚注 "+cfg["footnote"]] if "footnote" in cfg else []),
        *(["图层版式（仅绘制） "+pack(cfg["appearance"])] if cfg.get("appearance") else []),
        f"结果 {record['id']} · 版本 {trace.get('version','未知')} · 引擎 {record['engine']}",
        "参数 "+pack({k:v for k,v in params.items() if k!="provenance"}),
        *(["归一化 "+pack(data["normalization"])] if data.get("normalization") else []),
        *([peak_note]
          if data.get("rows") and "peak_id" in data["rows"][0] and not data.get("baseline_counts") else []),
        *[f"{v['name']} · SHA-256 {v['sha256']} · {pack(v['conditions'])}" for v in source],
        *(["EPS 不支持部分透明，透明线条按不透明输出。"] if cfg.get("eps") and
          any(c.get("opacity",1)<1 for c in data.get("series",[])) else []),
        *["需复核 · "+w for w in data.get("warnings",[])]])
    if data.get("series_trend"):
        from .series_plot import method, attachment
        caption += "\n" + "\n".join(method(data))
        outputs["series-method.json"] = pack(attachment(record)).encode()
    if data.get("beam_correction"):
        from .beam_plot import method, attachment, csv_bytes
        caption += "\n" + "\n".join(method(data))
        outputs["beam-correction.json"] = pack(attachment(record)).encode()
        outputs["beam-points.csv"] = csv_bytes(data)
    if data.get("vendor_comparison"):
        from .vendor_plot import method, attachment
        caption += "\n" + "\n".join(method(data))
        outputs["vendor-comparison.json"] = pack(attachment(record)).encode()
    if data.get("pls"):
        from .pls_plot import method, attachment
        caption += "\n" + "\n".join(method(data))
        outputs["pls-model.json"] = pack(attachment(record)).encode()
    if data.get("quantitation"):
        from .quantitation_plot import method, attachment
        caption += "\n" + "\n".join(method(data))
        outputs["quantitation-model.json"] = pack(attachment(record)).encode()
    if data.get("display_offsets"):
        caption += "\n" + plot_marks.offset_note(data)
    if data.get("plot_limits") and data.get("sheet_plot"):
        frame = dict(data["plot_limits"])
        for key,linked in cfg.get("ranges",{}).items():
            if key in frame:
                frame[key] = linked["view"]
        names = {"x": "X", "y": "Y", "y2": "右 Y"}
        caption += "\n主图出图范围（原始单位） · " + " · ".join(
            f"{names[k]} [{frame[k][0]}, {frame[k][1]}]" for k in names if k in frame)
    if data.get("projection"):
        from .crystal_views import projected_sites
        outputs["projected-sites.csv"] = csv_result({"rows":list(projected_sites(data["projection"]))})
        if data.get("site_differences"):
            from .site_differences import csv_bytes
            outputs["site-differences.csv"] = csv_bytes(data["site_differences"])
            caption += ("\n逐位点差异见 site-differences.csv。以图 1 晶胞为度量，"
                        "对照图加整数平移后减首图。仅匹配同标签、同元素的独立位点。"
                        "等距像不报告方向。占位缺失或无效不补值。")
        caption += "\n投影坐标以晶胞中心为原点，X 向右、Y 向上、正深度指向观察者。原投影序号对应记录中各图的原子数组，从 1 开始。"
    if data.get("multiphase"):
        from .xrd_phases import attachments
        attachments(data,outputs)
        for i,p in enumerate(data["multiphase"]["phases"],1):
            caption+=f"\n相 {i} · {p['name']} · 显示权重 {params['phases'][i-1]['weight']:g}"
        caption+="\n仪器方案 "+pack(params["instrument"])+" · 零点为预测 2θ 加上的偏移（°）。刻线按相内相对强度筛选。"
    if data.get("section"):
        outputs["section-geometry.json"]=pack(data["section"]).encode("utf-8")
        studio = data["section"].get("studio", {})
        if studio and (studio.get("measurements") or len(data["section"].get("selected", [])) >= 2):
            from .crystal_studio_render import measurement_rows
            outputs["measurement-paths.csv"] = csv_result(
                {"rows": list(measurement_rows(data)), "method": "crystal_measurements"})
            caption += ("\n当前及保留的测量见 measurement-paths.csv。序号按本版坐标表从 1 起算。"
                        "独立位点与对称操作编号、沿 a、b、c 的整数平移共同标识所选晶胞像。"
                        "距离取显式周期像的三维坐标（Å），不自动改选最近像。夹角顶点为中间原子，"
                        "有向二面角按 A–B–C–D 顺序绕 B–C 轴计算（°）。")
        if studio.get("render"):
            from .crystal_studio_render import describe
            caption += "\n" + describe(studio)
            caption += "\n测量取显式周期像的三维笛卡尔坐标。图中原子半径为显示符号，表中投影 X、Y 指晶面法向坐标。"
        elif studio and studio["state"]["mode"] not in ("projection", "atoms"):
            caption += "\n旧版归档未固定绘图几何，此图仍为晶面法向投影。请在三维视图重新归档以导出当前视角。"
    if data.get("cell_refinement"):
        fit=data["cell_refinement"]
        outputs["cell-parameters.csv"]=csv_result({"rows":fit["parameters"]})
        if fit["covariance"] is not None:
            names=[r["参数"] for r in fit["parameters"]]
            outputs["cell-covariance.csv"]=csv_result({"rows":[{"参数":key,**dict(zip(names,row))}
                for key,row in zip(names,fit["covariance"])]})
        caption+="\n残差为实测减计算 2θ（°）。"+("误差棒为输入的 u(2θ)。" if fit["weighted"] else "等权拟合。")
        caption+="\n晶胞参数 "+pack(fit["parameters"])
    if data.get("gem_report"):
        from .gem_report import export
        caption+=export(data, params, outputs)
    if data.get("colorimetry"):
        import csv
        from io import StringIO
        from .colorimetry import DATA
        v=data["colorimetry"]
        stream=StringIO(newline="")
        writer=csv.writer(stream)
        writer.writerow(["nm","T_fraction","X_contribution","Y_contribution","Z_contribution"])
        for t,y,part in zip(v["grid"],v["transmission"],v["contributions"]):
            writer.writerow([t,y,*part])
        outputs["cie-integration.csv"]=stream.getvalue().encode("utf-8-sig")
        outputs["cie-references.md"]=(DATA/"README.md").read_bytes()
        outputs["cie-conditions.json"]=pack(params).encode("utf-8")
        caption+="\nCIE 等波长间隔求和，步长 1 nm。光谱轨迹按 CIE 标准观察者函数归一，图中连线不模拟显示器颜色。"
        caption+="\nCIE 数据及其光谱轨迹 · CC BY-SA 4.0 · https://creativecommons.org/licenses/by-sa/4.0/"
        caption+="\n"+" · ".join("https://doi.org/"+r["doi"] for r in params["references"])
    if data.get("absorption_bands"):
        band=data["absorption_bands"]
        outputs["absorption-windows.json"]=pack(band["windows"]).encode("utf-8")
        import csv
        from io import StringIO
        stream=StringIO(newline="")
        writer=csv.writer(stream)
        writer.writerow([data["axis"],"吸光度 A"])
        writer.writerows(zip(band["x"],band["y"]))
        outputs["absorbance.csv"]=stream.getvalue().encode("utf-8-sig")
        caption+="\n上图为原始吸光度及积分基线，下图为积分信号。面积按实测横坐标梯形积分，单位 A · "+band["unit"]+"。"
    if data.get("microscopy"):
        coordinates={k:v for k,v in data["microscopy"].items() if k!="image"}
        outputs["microscopy.json"]=pack(coordinates).encode("utf-8")
        caption+="\n数字与表中编号对应。标尺来源 "+coordinates["calibration"]["source"]
        caption+=" · 原照片 SHA-256 "+coordinates["photo_sha256"]
    if data.get("gsas_profile") and data.get("refinement"):
        from .gsas_refine import add_publication
        caption += add_publication(outputs, params, data)
    elif data.get("gsas_profile"):
        from .gsas_exchange import profile_csv
        outputs["gsas-profile.csv"]=profile_csv(data["gsas_profile"], data.get("gsas_contributions"))
        if data.get("gsas_contributions"):
            caption += (f"\n{params['instrument']['Type']} · GSAS STD，按贡献数 n 与计数 I 得到 σ = √(I/n)。"
                        f"未扣背景的逐点 Rwp 为 {data['metrics']['STD 逐点 Rwp (%)']:.5g}%，"
                        "仅使用未排除的正计数点。计算强度来自外部导出表。")
        if params.get("excluded_ranges"):
            span = "、".join(f"{lo}–{hi}°" for lo,hi in params["excluded_ranges"])
            caption += (f"\nGSAS-II 排除区 2θ {span}，共 {data['metrics']['排除点数']} 点。"
                        "空心点按原件行序定位，未参与 RMSE，计算曲线、背景与差值在此处断开。")
        if data.get("gsas_reflections"):
            from .gsas_exchange import reflections_csv
            outputs["gsas-reflections.csv"]=reflections_csv(data["gsas_reflections"])
            caption+=f"\nGSAS-II 反射明细见 gsas-reflections.csv，共 {len(data['gsas_reflections'])} 条。"
        if data.get("gsas_phases"):
            outputs["gsas-phases.csv"] = csv_result({"rows": data["gsas_phases"]})
            outputs["gsas-sites.csv"] = csv_result({"rows": data["gsas_sites"]})
            unit = {"fraction": "质量分数由 0–1 换算为 %", "percent": "质量分数原单位 %",
                    "none": "仅结构，无质量分数"}[params["mass_unit"]]
            caption += (f"\n外部精修 pdCIF · {params['refinement_block']} · {unit}。"
                        "晶胞与位点见 gsas-phases.csv、gsas-sites.csv。缺失的标准不确定度留空。"
                        "精修模型及定量结论待独立复核。")
        caption+=f"\nGSAS-II 单谱 Powder CSV · λ = {params['wavelength']:g} Å · 2θ (°) · 差值为实测减计算。"
    if data.get("line_width"):
        detail=data["line_width"]
        outputs["line-width.json"]=pack(detail).encode("utf-8")
        caption+="\n仪器 "+params["instrument"]+" · 标准样或展宽来源 "+params["standard"]
        if detail["mode"]=="sample":
            caption+="\nW–H 坐标 (4 sin θ)^p 与 (β cos θ)^p，β 为弧度，p = "+str(detail["power"])
            if detail["wh"]:
                outputs["williamson-hall.csv"]=csv_result({"rows":[detail["wh"]]})
        else:
            caption+="\nFWHM² = U tan²θ + V tanθ + W，角宽及残差为 2θ 度。"
    if data.get("evidence"):
        item = params["library"]
        caption += "\n参考来源 " + item["entry"]["citation"] + "\n参考实验条件 " + item["entry"]["conditions"]
        outputs["peak-reference.json"] = pack(item).encode("utf-8")
    if data.get("spectral_stats"):
        from .spectral_statistics import attachments
        attachments(data,outputs)
    if data.get("joint_fit"):
        for index,part in enumerate(data["joint_fit"],1):
            values=zip(part["x"],part["y"],part["prediction"],part["residual"])
            outputs[f"segment-{index}.csv"]=csv_result({"rows":[
                dict(x=x,y=y,fit=f,residual=r) for x,y,f,r in values]})
    stats=data.get("fit_diagnostics")
    if stats:
        if stats.get("background_note"):
            caption+="\n"+stats["background_note"]
        if stats.get("criteria_note"):
            caption+="\n"+stats["criteria_note"]
        if stats.get("unavailable"):
            caption+="\n"+stats["unavailable"]
        if stats["parameters"]:
            caption+="\n"+stats["method"]+"。仅列自由参数。信息准则仅用于相同数据与误差假设下的模型比较。"
            outputs["fit-parameters.csv"]=csv_result({"rows":stats["parameters"]})
            names=[p["name"] for p in stats["parameters"]]
            for key in ("covariance","correlation"):
                matrix_rows=[{"parameter":name,**dict(zip(names,line))} for name,line in zip(names,stats[key])]
                outputs[f"fit-{key}.csv"]=csv_result({"rows":matrix_rows})
    if data.get("paper_table"):
        import csv
        from io import StringIO
        paper=data["paper_table"]
        stream=StringIO(newline="")
        writer=csv.writer(stream)
        writer.writerow(paper["raw_head"])
        writer.writerows(paper["raw_rows"])
        outputs["source_rows.csv"]=stream.getvalue().encode("utf-8-sig")
        outputs["sources.json"]=pack(paper["sources"]).encode()
        caption+="\n"+paper["title"]
        if paper["note"]:
            caption+="\n表注 "+paper["note"]
        for s in paper["sources"]:
            caption+=f"\n{s['label']} · 第 {s['first']}–{s['first']+s['count']-1} 行 · 结果 {s['result']} v{s['version']}"
            if s.get("project"):
                caption+=f" · 来源样品 {s['sample']}（{s['project']}）"
            if s.get("calibration"):
                cal=s["calibration"]
                caption+=f" · {cal['analyte']}（{cal['unit']}） · 质控 {cal['qc_status']} · 模型 {cal['model_sha256']}"
    if data.get("difference"):
        profile = difference_csv(data)
        if profile is None:
            caption += "\n原记录未保存完整公共网格，无法导出逐点差值。请从父比对记录重新生成。"
        else:
            outputs["difference.csv"] = profile
            caption += "\n逐点差值见 difference.csv，仅包含实测与对齐后模拟的重合区间。"
    return caption


def build(record, project_name, options, preview=False, *, table_info=None, objects=None):
    if record.get("operation") == "vendor_comparison":
        from .instrument_methods import view as public_record
        record = public_record(record)
    if record.get("operation") == "instrument_method":
        raise ValueError("请从仪器方法导出参数记录或选择项目报告。")
    batch = record["params"].get("provenance", {}).get("batch", {})
    cfg = style({**batch.get("publication", {}), **options})
    data=spectrum_output.publication_data(record)
    if "appearance" in options:
        view = artwork.validate(data, options["appearance"])
        if view:
            cfg["appearance"] = view
    if "reverse" not in options and data.get("axes",{}).get("xReverse"):
        cfg["reverse"]=True
    if "mono" not in options and data.get("spectral_view"):
        cfg["mono"] = data["spectral_view"]["palette"] == "mono"
    params=record["params"]
    trace=params.get("provenance",{})
    source=trace.get("inputs",[])
    paper=data.get("paper_table")
    title=paper["title"] if paper else project_name+" · "+LABELS[record["operation"]]
    if paper and "docx" not in options and len(paper["headings"])<=63:
        cfg["docx"]=True
    head, rows = matrix(data)
    if not head and not data.get("series"):
        raise ValueError("当前结果没有可导出数据。")
    head = head or ["结果"]
    stats=data.get("statistics") or []
    stats_head, stats_rows = matrix({"rows": stats})
    if table_info is None:
        table_info = {}
    if stats and not data.get("series"):
        outputs=render(data,stats_head,stats_rows,cfg,preview,table_info=table_info)
    else:
        outputs=render(data,head,rows,cfg,preview,table_info=table_info,objects=objects)
    if preview:
        return outputs["figure.png"]
    caption = describe(record, title, cfg, outputs)
    from html import escape
    quant_note = ""
    quant_report = ""
    full_head, full_rows = head, rows
    if data.get("series_trend"):
        from .series_plot import excerpt, excerpt_note, report
        head, rows = excerpt(data)
        quant_note = excerpt_note(data)
        quant_report = report(data)
    elif data.get("beam_correction"):
        from .beam_plot import report
        quant_note = data["summary"]
        quant_report = report(data)
    elif data.get("vendor_comparison"):
        from .vendor_plot import report, status
        quant_note = status(data)
        quant_report = report(data)
    elif data.get("quantitation"):
        from .quantitation_plot import report, status
        quant_note = status(data)
        quant_report = report(data)
    elif data.get("pls"):
        from .pls_plot import report, status
        quant_note = status(data)
        quant_report = report(data)
    outputs["report.html"] = (
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>' + escape(title)
        + '</title><style>body{font-family:' + sc_fonts.PAPER_STACK + ';margin:2em}pre{font-family:inherit}table{border-collapse:collapse;'
          'border-block:2px solid}th,td{padding:.45em;text-align:left}th{border-bottom:1px solid}'
          'pre{white-space:pre-wrap;overflow-wrap:anywhere}img{max-width:100%}</style>'
        + '<h1>' + escape(title) + '</h1><img src="figure.svg" alt="结果图">'
        + quant_report + report_tables(data, cfg["decimals"]) + '<pre>' + escape(caption) + '</pre></html>'
    ).encode()
    note=" ".join(filter(None,[quant_note,(paper or {}).get("note",""),cfg.get("footnote","")]))
    outputs.update({"caption.txt":caption.encode(),"record.json":pack(record).encode(),
                    "table.csv":csv_result({"rows":data["rows"]}) if data.get("beam_correction") else csv_result(data),"table.tex":latex(head,rows,title,cfg["decimals"],note),
                    "tables.tex":standalone(title,head,rows,stats_head,stats_rows,cfg["decimals"],note),
                    "table.xlsx":workbook(full_head,full_rows,title,cfg["decimals"],caption,stats,paper)})
    if stats:
        outputs["statistics.csv"]=csv_result({"rows":stats})
        outputs["statistics.tex"]=latex(stats_head,stats_rows,title,cfg["decimals"])
    if cfg.get("docx"):
        from .word_table import document
        outputs["table.docx"] = document(title, [(head,rows),(stats_head,stats_rows)],caption,cfg)
    if data.get("photo_preview"):
        import base64
        outputs["inclusion-preview.jpg"]=base64.b64decode(data["photo_preview"])
    if data.get("research"):
        from .research import METHODS
        import re
        spec = METHODS.get(record["operation"])
        if spec and spec.attachments:
            for filename, content in spec.attachments(data).items():
                if (not re.fullmatch(r"[\w-]{1,90}\.(csv|json|txt|svg|png)", filename)
                        or filename.casefold() in {f.casefold() for f in outputs} | {"manifest.json"}
                        or not isinstance(content, bytes)):
                    raise ValueError("附表文件名或内容不符合出版格式，请重新选择方法。")
                outputs[filename] = content
    manifest={"project":record["project"],"result":record["id"],"inputs":source,
              "parent":trace.get("parent"),"version":trace.get("version"),
              "method":record["operation"],"engine":record["engine"],"batch":trace.get("batch"),
              "style":cfg,"rendering":{**artwork.rendering(outputs), **({"table_layout":table_info} if table_info else {})},"sha256":{k:sha256(v).hexdigest() for k,v in outputs.items()}}
    if data.get("workspace"):
        manifest["workspace"] = data["workspace"]
    if data.get("sheet_plot") and data.get("plot_limits"):
        manifest["plot_limits"] = data["plot_limits"]
    if data.get("display_offsets"):
        manifest["display_offsets"] = data["display_offsets"]
    if data.get("quantitation"):
        from .quantitation_plot import lineage
        manifest["quantitation"] = lineage(data)
    if data.get("vendor_comparison"):
        comparison = data["vendor_comparison"]
        manifest["comparison"] = {k: comparison[k] for k in (
            "source_result", "source_version", "source_sha256", "model_sha256",
            "sha256", "method_record") if k in comparison}
    if paper:
        manifest["sources"]=paper["sources"]
    outputs["manifest.json"]=pack(manifest).encode()
    stream=BytesIO()
    with ZipFile(stream,"w",ZIP_DEFLATED) as archive:
        for key,value in outputs.items():
            archive.writestr(key,value)
    return stream.getvalue()
