"""Vector multi-panel plates assembled from immutable saved results (millimetres)."""
from hashlib import sha256
from io import BytesIO
from math import isfinite
from zipfile import ZipFile, ZIP_DEFLATED

from . import artwork, publication as pub, sheet_limits, spectrum_output
from .axis_quantities import normalize, sheet_axis
from .app import LABELS, csv_result
from .result_tables import matrix
from .store import pack


def number(obj, key):
    value = obj.get(key)
    if type(value) not in (int, float) or not -1000 <= value <= 1000 or not isfinite(value):
        raise ValueError(f"无效版面参数 {key}")
    return value


def layout(body):
    width, height = number(body, "width"), number(body, "height")
    if not 70 <= width <= 220 or not 70 <= height <= 420:
        raise ValueError("版宽须为 70–220 mm，高度须为 70–420 mm。")
    shared = body.get("shared", False)
    if any(type(body.get(k, False)) is not bool for k in ("shared", "mono", "eps", "tiff")):
        raise ValueError("版式开关必须为布尔值。")
    panels = body.get("panels")
    if not isinstance(panels, list) or not 2 <= len(panels) <= 8:
        raise ValueError("请选择 2–8 个结果。")
    boxes = []
    for i, p in enumerate(panels):
        letter = chr(65+i)
        if not isinstance(p, dict) or not isinstance(p.get("result"), str) or not p["result"]:
            raise ValueError(f"{letter} 未选择结果。")
        x, y, w, h = (number(p, k) for k in "xywh")
        if min(x,y) < 0 or w < 60 or h < 50 or x+w > width+1e-7 or y+h > height-(14 if shared else 0)+1e-7:
            raise ValueError(f"{letter} 超出版面或小于 60 × 50 mm，请调整布局。")
        for b in boxes:
            if min(x+w-b["x"], b["x"]+b["w"]-x, y+h-b["y"], b["y"]+b["h"]-y) > 1e-7:
                raise ValueError(f"{letter} 与 {b['letter']} 重叠，请移动或重新排列。")
        boxes.append(dict(letter=letter, result=p["result"], x=x, y=y, w=w, h=h))
    cfg = pub.style({k:body[k] for k in ("width","font","line","dpi","mono","tiff","eps","family") if k in body})
    linked=body.get("linked",{})
    if not isinstance(linked,dict) or linked.keys()-{"x","y"}:
        raise ValueError("共享坐标设置无效。")
    for limits in linked.values():
        if limits is not None and (not isinstance(limits,list) or len(limits)!=2 or
                any(type(v) not in (int,float) or not -1e300<=v<=1e300 for v in limits)
                or limits[0]>=limits[1]):
            raise ValueError("同步范围请填写两个递增的数值。")
    return dict(cfg, height=height, shared=shared, legend=not shared, panels=boxes, linked=linked)


def fit_axes(sub, renderer, box, data):
    """Reserve physical margins for tick labels, legends and inter-axis titles."""
    from matplotlib.transforms import Bbox
    if data.get("projection") or data.get("paper_table"):
        return  # These views place their own axes in physical units.
    bounds = sub.bbox
    # twinx shares the plotting rectangle with its primary Y axis.
    twins = bool(data.get("ylabel_right"))
    axes = sub.axes[:1] if twins else sub.axes
    pad = renderer.points_to_pixels(4)
    weights = [ax.get_position().height for ax in axes]
    for _ in range(3):
        tight = [ax.get_tightbbox(renderer) for ax in axes]
        if twins:
            tight[0] = Bbox.union([tight[0],sub.axes[1].get_tightbbox(renderer)])
        left = max(ax.bbox.x0-b.x0 for ax,b in zip(axes,tight)) + pad
        if sub.texts:
            left += max(t.get_window_extent(renderer).width for t in sub.texts) + pad
        right = max(b.x1-ax.bbox.x1 for ax,b in zip(axes,tight)) + pad
        above = [b.y1-ax.bbox.y1+pad for ax,b in zip(axes,tight)]
        below = [ax.bbox.y0-b.y0+pad for ax,b in zip(axes,tight)]
        available = bounds.height - sum(above) - sum(below)
        width = bounds.width - left - right
        if width < pad*14 or available < len(axes)*pad*5:
            raise ValueError(f"{box['letter']} 坐标或图例空间不足，请增大子图或减小字号。")
        top = bounds.height
        for ax, weight, a, b in zip(axes, weights, above, below):
            h = available * weight / sum(weights)
            top -= a+h
            ax.set_position(Bbox.from_bounds(left/bounds.width, top/bounds.height,
                                             width/bounds.width, h/bounds.height))
            top -= b
    for ax in sub.axes:
        bb = ax.get_tightbbox(renderer)
        if min(bb.x0-bounds.x0, bounds.x1-bb.x1, bb.y0-bounds.y0, bounds.y1-bb.y1) < -1:
            raise ValueError(f"{box['letter']} 标签越界，请放大子图或调整图例。")


def legend_info(sub, data, method):
    if not data.get("series") or data.get("facets") or data.get("projection") or data.get("preprocessing"):
        raise ValueError("共享图例仅适用于具有一致图例的单面曲线图。")
    handles, labels = sub.axes[0].get_legend_handles_labels()
    if data.get("ylabel_right"):
        extra, names = sub.axes[1].get_legend_handles_labels()
        handles.extend(extra)
        labels.extend(names)
    if any(not hasattr(line, "get_marker") for line in handles):
        raise ValueError("散点、棒线或填充图层不支持共享图例，请保留各图图例。")
    signature = [(line.get_color(), line.get_linestyle(), line.get_marker(),
                  line.get_linewidth(), line.get_alpha()) for line in handles]
    full = [(c.get("label"), c.get("sample"), c.get("polarization"), c.get("style"),
             c.get("side"), "errors" in c) for c in data["series"]]
    if not labels or len(set(labels)) != len(labels):
        raise ValueError("共享图例需要非空且不重复的曲线名称。")
    return handles, labels, (method, data.get("extension_chart"), full, labels, signature)


def axis_key(record, name, evidence=None):
    data = record["data"]
    if not data.get("series") or data.get("projection") or data.get("grid_plot"):
        raise ValueError("只有曲线结果可以共享坐标。")
    if name=="y" and data.get("preprocessing"):
        raise ValueError("预处理图各面板量纲不同，不支持共享 Y 轴。")
    if name=="x" and any(m["kind"]=="break" for m in data.get("marks",[])):
        raise ValueError("断轴图使用分段坐标，无法共享 X 范围。")
    axes = data.get("axes",{})
    if data.get("sheet_plot"):
        quantity, details = sheet_axis(record, name)
        if evidence is not None:
            evidence.append(details)
    elif name=="x":
        quantity=("spectrum",data.get("axis"))
        if not quantity[1]:
            raise ValueError("横坐标缺少物理量说明。")
    else:
        operation = record["operation"]
        if operation in ("peaks", "fit"):
            # Peak table normalization is not applied to the plotted signal.
            params = record.get("params", {})
            prep = params.get("preparation", {})
            mode = prep.get("normalize", "none")
            inputs = params.get("provenance", {}).get("inputs", [])
            conditions = (inputs[0].get("conditions") or {}) if inputs else {}
            workspace = params.get("workspace", {})
            unit = normalize(workspace.get("source", {}).get("y_unit") or
                             conditions.get("intensity_unit") or "") if mode == "none" else ""
            if not unit and mode == "none":
                if not inputs or not inputs[0].get("sha256"):
                    raise ValueError("请先明确原谱的强度单位再共享 Y 轴。")
                # Missing units cannot authorize comparison of distinct inputs.
                unit = (inputs[0]["sha256"], params.get("channel"))
            quantity = ("signal", data.get("axis"), unit, mode, prep.get("derivative", 0))
        else:
            quantity=(operation,data.get("axis"),data.get("ylabel"),pack(data.get("normalization")))
    return quantity,axes.get(name+"Log",False),axes.get(name+"Reverse",False)


def link_axes(cfg, records, subfigures):
    for name, requested in cfg.get("linked",{}).items():
        evidence = []
        keys = [axis_key(record, name, evidence) for record in records]
        if any(k!=keys[0] for k in keys):
            hint = "请在数据表设置列物理量和单位，再保存联动图。" if evidence else "请核对实验条件与处理方式。"
            raise ValueError(f"{name.upper()} 轴单位、物理量、刻度或方向不一致。{hint}")
        axes = [sub.axes[0] for sub in subfigures]
        spans = [sorted(ax.get_xlim() if name=="x" else ax.get_ylim()) for ax in axes]
        full = [min(v[0] for v in spans),max(v[1] for v in spans)]
        low,high = full if requested is None else requested
        if low<full[0] or high>full[1] or (keys[0][1] and low<=0):
            raise ValueError("同步区间超出总范围。")
        if any(low>=b or high<=a for a,b in spans):
            raise ValueError("同步区间会隐藏整张子图，请扩大范围。")
        for ax,record in zip(axes,records):
            if requested is not None and not record["data"].get("sheet_plot"):
                usable=[c for c in record["data"]["series"] if name=="x" or c.get("side")!="right"]
                if not any(min(v for v in c[name] if v is not None)<=high and
                           max(v for v in c[name] if v is not None)>=low for c in usable
                           if any(v is not None for v in c[name])):
                    raise ValueError("同步区间与子图的数据范围不相交。")
            limits = (high,low) if keys[0][2] else (low,high)
            ticks = record["data"].get("ticks", {}).get(name)
            if keys[0][1] and not ticks:
                # Reset any locator installed for a narrower pre-link range.
                (ax.set_xscale if name == "x" else ax.set_yscale)("log")
                pub.narrow_log_ticks(ax.xaxis if name == "x" else ax.yaxis, limits)
            if name=="x":
                ax.set_xlim(*limits)
            else:
                ax.set_ylim(*limits)
            if ticks and not any(low<=v<=high for v in ticks):
                raise ValueError("所选同步范围内没有可见的自定义刻度。")
        span = dict(full=full, view=[low, high], log=keys[0][1])
        if evidence:
            span.update(evidence[0])
            if any(e["basis"] != span["basis"] for e in evidence):
                span["basis"] = "mixed"
        cfg.setdefault("ranges", {})[name] = span

    # Separate min/max checks can accept a rectangle containing no data at
    # all. Re-check the actual pairs, annotations and the independent right Y.
    if cfg.get("linked"):
        for i, record in enumerate(records):
            data = record["data"]
            if not data.get("sheet_plot"):
                continue
            limits = dict(data.get("plot_limits") or {})
            limits.update({k: cfg["ranges"][k]["view"] for k in cfg["linked"]})
            try:
                sheet_limits.resolve(data, limits)
            except ValueError as exc:
                raise ValueError(f"子图 {chr(65+i)} 共享范围无效。{exc}") from exc


def draw(cfg, records, preview):
    import matplotlib as mpl
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    width, height = cfg["width"], cfg["height"]
    with pub._RENDER, mpl.rc_context(pub.print_settings(cfg)):
        fig = Figure(figsize=(width/25.4,height/25.4), dpi=150, facecolor="white", layout="none")
        renderer = FigureCanvasAgg(fig).get_renderer()
        legend = None
        subfigures = []
        for box, record in zip(cfg["panels"], records, strict=True):
            data = spectrum_output.publication_data(record)
            x, y, w, h = (box[k] for k in "xywh")
            grid = fig.add_gridspec(3,3, width_ratios=[x,w,max(0,width-x-w)],
                                    height_ratios=[y+6,h-6,max(0,height-y-h)], wspace=0,hspace=0)
            sub = fig.add_subfigure(grid[1,1])
            fig.text((x+1.5)/width, 1-(y+3)/height, box["letter"], weight="bold",
                     va="center", fontsize=cfg["font"]+1)
            head, rows = matrix(data)
            if data.get("statistics") and not data.get("series"):
                head, rows = matrix({"rows":data["statistics"]})
            if not (rows or data.get("series") or data.get("projection")):
                raise ValueError(f"{box['letter']} 没有可绘制的数据。")
            local = dict(cfg, width=w, reverse=data.get("axes",{}).get("xReverse",False))
            pub.render(data, head, rows, local, preview, target=sub)
            subfigures.append(sub)
            if cfg["shared"]:
                candidate = legend_info(sub, data, record["operation"])
                if legend and candidate[2] != legend[2]:
                    raise ValueError("曲线名称、方法或样式不一致，请取消共享图例。")
                legend = candidate
        link_axes(cfg, records, subfigures)
        for box,record,sub in zip(cfg["panels"],records,subfigures,strict=True):
            fit_axes(sub,renderer,box,record["data"])
        if legend:
            handles, labels, _ = legend
            for n in range(len(labels), 0, -1):
                key = fig.legend(handles, labels, loc="center", bbox_to_anchor=(.5,7/height),
                                 ncol=n, frameon=False, fontsize=cfg["font"])
                b = key.get_window_extent(renderer)
                if b.width <= fig.bbox.width and b.height <= fig.bbox.height*14/height:
                    break
                key.remove()
            else:
                raise ValueError("页脚容纳不下共享图例，请减小字号或取消共享。")
        return pub.encode_figure(fig, cfg, preview)


def build(db, body, preview, ranges=None):
    cfg = layout(body)
    project = body["project"]
    records = [db.result(project, p["result"]) for p in cfg["panels"]]
    from .app import verify_calibration
    for record in records:
        verify_calibration(db, record)
    title = db.overview(project)["name"] if not preview else ""
    return package(cfg, records, project, [title]*len(records), preview, ranges)


def package(cfg, records, project, titles, preview, ranges=None):
    """Use resolved, verified records so a workflow may span more than one project."""
    if any(r.get("operation") in ("instrument_method", "vendor_comparison", "beam_correction") for r in records):
        raise ValueError("仪器记录请使用单独导出或项目报告。")
    if (cfg.get("shared") or cfg.get("linked")) and any(r["data"].get("series_trend") for r in records):
        raise ValueError("序列趋势保留各自的坐标、平面和图例，请关闭共享图例和坐标。")
    files = draw(cfg, records, preview)
    if preview:
        if ranges is not None:
            ranges.update(cfg.get("ranges",{}))
        return files["figure.png"]
    captions = []
    for name, item in cfg.get("ranges", {}).items():
        lo, hi = (str(v).removesuffix(".0") for v in item["view"])
        desc = f"共享 {name.upper()} 轴 · {lo} 至 {hi}"
        if "basis" in item:
            quantity = item["quantity"] or "同一来源的相同列，物理量未注明"
            desc += f" · {quantity} ({item['unit']})"
        captions.append(desc)
    for box, record, title in zip(cfg["panels"], records, titles, strict=True):
        data = record["data"]
        letter = box["letter"]
        name = f"{letter} · {title} · {LABELS[record['operation']]}"
        box["version"] = record["params"].get("provenance",{}).get("version")
        if data.get("display_offsets"):
            box["display_offsets"] = data["display_offsets"]
        entries = {"record.json":pack(record).encode(), "table.csv":csv_result(data)}
        caption = pub.describe(record, name, cfg, entries)
        captions.append(caption)
        head, rows = matrix(data)
        entries["table.xlsx"] = pub.workbook(head or ["结果"], rows, name, cfg["decimals"],
                                              caption, data.get("statistics"), data.get("paper_table"))
        files.update({letter+"/"+key:content for key, content in entries.items()})
    files["caption.txt"] = "\n\n".join(captions).encode()
    files["layout.json"] = pack(cfg).encode()
    files["manifest.json"] = pack({"project":project, "panels":cfg["panels"], "rendering":artwork.rendering(files),
        "sha256":{k:sha256(v).hexdigest() for k,v in files.items()}}).encode()
    stream = BytesIO()
    with ZipFile(stream,"w",ZIP_DEFLATED) as archive:
        for key, content in files.items():
            archive.writestr(key,content)
    return stream.getvalue()
