"""Sheet plot annotations in physical coordinates. No changes to stored observations."""
import math

FIELDS = {"text":("x","y"), "line":("x",), "arrow":("x","y"), "band":("x","end"),
          "break":("x","end"), "inset":("x","end","y","top")}


def offset_note(data):
    """Keep plotted ordinates distinct from measurements even outside the UI."""
    if data.get("spectral_view", {}).get("stack"):
        from .spectral_views import stack_note
        return stack_note(data)
    notes = []
    for spec in data.get("display_offsets", []):
        axis = "右轴" if spec["side"] == "right" else "左轴"
        amount = f"{spec['offset']:+}".removesuffix(".0")
        notes.append(f"C{spec['column']} {axis} ΔY={amount} {spec['unit']}".rstrip())
    if not notes:
        return ""
    return "仅图形纵向偏移（显示值 = 原值 + ΔY） · " + "，".join(notes) + "。数据表和误差值未平移。"


def legend_label(curve):
    if curve.get("legendName"):
        offset = curve.get("yOffset")
        shift = f"{offset:+}".removesuffix(".0") if offset else ""
        return curve["legendName"] + (f" [ΔY={shift}]" if shift else "")
    # Never lose the shift when shortening a long sample name. Retain the
    # source column number even at single-column publication width.
    label = str(curve["label"])
    if not curve.get("yOffset"):
        return label if len(label) <= 16 else label[:15] + "…"
    base = label.rsplit(" [ΔY=", 1)[0]
    suffix = " [ΔY=" + f"{curve['yOffset']:+}".removesuffix(".0") + "]"
    if len(base + suffix) <= 16:
        return base + suffix
    return base.split(" ", 1)[0] + suffix


def ticks(spec, axes):
    if not isinstance(spec,dict) or spec.keys()-{"x","y","y2"}:
        raise ValueError("刻度轴无效。")
    for name,values in spec.items():
        if (not isinstance(values,list) or not 1<=len(values)<=24 or
                any(type(v) not in (float,int) or not -1e300<=v<=1e300 for v in values)
                or sorted(set(values))!=values):
            raise ValueError("每轴需 1–24 个严格递增的有限刻度。")
        if axes.get(name+"Log") and values[0]<=0:
            raise ValueError("对数轴刻度必须为正。")
    return spec


def apply_ticks(ax, right, data, gap):
    from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator
    for name,values in data.get("ticks",{}).items():
        if name=="y2" and right is None:
            continue
        axis = ax.xaxis if name=="x" else (right if name=="y2" else ax).yaxis
        low,high = sorted(axis.get_view_interval())
        mapping = {}
        for raw in values:
            pos = gap.position(raw) if name=="x" and gap else raw
            if pos is not None:
                mapping[pos]=raw
        # Shared panel limits can later expose ticks outside the initial frame.
        if not any(low<=pos<=high for pos in mapping):
            raise ValueError(f"{name} 轴范围内没有可见的自定义刻度。")
        axis.set_major_locator(FixedLocator(list(mapping)))
        axis.set_major_formatter(FuncFormatter(lambda v, i, m=mapping: f"{m[v]:.12g}" if v in m else ""))
        axis.set_minor_locator(NullLocator())


def parse(items):
    if not isinstance(items,list) or len(items)>12:
        raise ValueError("每张图最多 12 个标注。")
    seen = set()
    for item in items:
        if not isinstance(item,dict) or not isinstance(item.get("kind"),str) or item["kind"] not in FIELDS:
            raise ValueError("标注类型无效。")
        kind = item["kind"]
        keys = set(FIELDS[kind])
        if kind in ("break","inset") and kind in seen:
            raise ValueError("每张图最多一个断轴和一个局部放大图。")
        seen.add(kind)
        style = {"side","anchor","size","color"} if kind=="text" else set()
        if item.keys()-keys-{"kind","label","corner"}-style or any(
                type(item.get(k)) not in (float,int) or not -1e300<=item[k]<=1e300 for k in keys):
            raise ValueError("标注缺少坐标或含无效参数。")
        if "end" in keys and not item["x"]<item["end"] or "top" in keys and not item["y"]<item["top"]:
            raise ValueError("标注区间须按原始数值从小到大填写。")
        label = item.get("label","")
        if not isinstance(label,str) or len(label)>40 or not label.isprintable():
            raise ValueError("标注须为单行文本，最多 40 个字符。")
        if kind=="text":
            if not label.strip():
                raise ValueError("请填写文字标注内容。")
            if item.get("side","left") not in ("left","right") or item.get("anchor","center") not in ("left","center","right"):
                raise ValueError("文字标注轴或对齐方式无效。")
            for key,low,high in (("size",6,18),("color",0,5)):
                if key in item and (type(item[key]) is not int or not low<=item[key]<=high):
                    raise ValueError("文字标注字号须为 6–18 pt 整数，颜色编号须为 0–5 整数。")
        if "corner" in item and (kind!="inset" or item["corner"] not in ("tl","tr","bl","br")):
            raise ValueError("放大图位置无效。")
    return items


def validate(items, curves, axes):
    parse(items)
    points = [x for c in curves for x,y in zip(c["x"],c["y"]) if x is not None and y is not None]
    lo,hi = min(points),max(points)
    gap = next((p for p in items if p["kind"]=="break"),None)
    if gap and not lo<gap["x"]<gap["end"]<hi:
        raise ValueError("断轴两侧均需保留数据。")
    if gap:
        for curve in curves:
            if not any(a is not None and b is not None and not gap["x"]<a<gap["end"]
                       for a,b in zip(curve["x"],curve["y"])):
                raise ValueError("断轴导致整条曲线不可见，请缩小区间。")
    ranges = {}
    for m in items:
        x, end = m["x"], m.get("end",m["x"])
        if x<lo or end>hi:
            raise ValueError("标注横坐标超出有效数据范围。")
        side = m.get("side","left")
        name = "右" if side=="right" else "左"
        if axes.get("y2Log" if side=="right" else "yLog") and m.get("y",1)<=0:
            raise ValueError(f"{name} Y 对数轴标注必须为正。")
        if m["kind"]=="text":
            if side not in ranges:
                subset = [c for c in curves if c.get("side","left")==side]
                if not subset:
                    raise ValueError(f"文字标注需要{name} Y 轴曲线。")
                low,high = math.inf,-math.inf
                for c in subset:
                    for a,b in zip(c["x"],c["y"]):
                        if a is not None and b is not None and not (gap and gap["x"]<a<gap["end"]):
                            low, high = min(low,b),max(high,b)
                ranges[side] = low,high
            low,high = ranges[side]
            if not low<=m["y"]<=high:
                raise ValueError(f"文字标注超出可见的{name} Y 轴数据范围。")
        if m["kind"]=="arrow":
            for curve in curves:
                if curve.get("side")=="right":
                    continue
                values = [b for a,b in zip(curve["x"],curve["y"]) if a is not None and b is not None
                          and not (gap and gap["x"]<a<gap["end"])]
                if values and min(values)<=m["y"]<=max(values):
                    break
            else:
                raise ValueError("箭头超出可见的左 Y 轴数据范围。")
        if gap and m is not gap and x<gap["end"] and end>gap["x"]:
            raise ValueError("标注不能落入或跨越断轴隐藏区间。")
        if m["kind"]=="inset":
            if not any(len({a for a,b in zip(c["x"],c["y"]) if a is not None and b is not None
                            and x<=a<=end and m["y"]<=b<=m["top"]})>=2
                       for c in curves if c.get("side")!="right"):
                raise ValueError("放大图内至少需一条左轴曲线具有两个不同的有效横坐标。")
    return lo,hi


class Gap:
    def __init__(self, data):
        self.mark = next((p for p in data["marks"] if p["kind"]=="break"),None)
        self.scale = math.log10 if data["axes"].get("xLog") else float
        self.lo,self.hi = data.get("plot_limits",{}).get("x",data["mark_range"])
        if self.mark:
            a,b = self.mark["x"],self.mark["end"]
            span = (self.scale(a)-self.scale(self.lo))+(self.scale(self.hi)-self.scale(b))
            self.left = self.scale(a)
            self.right = self.left+span*.06
            if self.left>=self.right:
                raise ValueError("断轴跨度小于显示精度，请调整范围。")

    def position(self, x):
        if x is None or not self.mark:
            return x
        if x<=self.mark["x"]:
            return self.scale(x)
        if x>=self.mark["end"]:
            return self.right+(self.scale(x)-self.scale(self.mark["end"]))
        return None

    def decorate(self, ax):
        if not self.mark:
            return
        lo,hi = self.position(self.lo),self.position(self.hi)
        # Avoid adjacent labels on either side of the omitted interval.
        ticks = [lo,hi]
        for a,b in ((lo,self.left),(self.right,hi)):
            if b-a > (hi-lo)*.32:
                ticks.append((a+b)/2)
        def label(v):
            raw = v if v<=self.left else self.scale(self.mark["end"])+(v-self.right)
            return f"{10**raw if self.scale is math.log10 else raw:.5g}"
        ax.set_xticks(ticks,[label(t) for t in ticks])
        ax.set_xlim(lo,hi)
        for y in (0,1):
            ax.plot([(self.left+self.right)/2],[y],marker=[(-1,-1),(0,1),(0,-1),(1,1)],
                    markersize=7,color="#222",linestyle="none",clip_on=False,
                    transform=ax.get_xaxis_transform(),zorder=6)


PALETTE = ("#3182bd","#e37819","#009973","#b45a99","#9060ce","#8c8035")


def sheet_curve(ax, curve, cfg, i, label, gap=None, *, inset=False):
    ink = "#222" if cfg["mono"] else PALETTE[curve["color"]]
    xs,ys=curve["x"],curve["y"]
    if gap and gap.mark:
        xs,ys=[],[]
        for raw,y in zip(curve["x"],curve["y"]):
            x=gap.position(raw)
            # Insets retain physical coordinates but must not restore omitted
            # samples or bridge the gap when a segment enters the inset.
            if inset and x is not None:
                x=raw
            edge=gap.mark["x"] if inset else gap.left
            if xs and x is not None and xs[-1] is not None and (x<=edge)!=(xs[-1]<=edge):
                xs.append(None)
                ys.append(None)
            xs.append(x)
            ys.append(None if x is None else y)
    marker = {"circle":"o","triangle":"^","square":"s","diamond":"D","cross":"x"}[curve.get("marker","circle")]
    dash = {"solid":"-","dash":"--","dot":":","dashdot":"-."}[curve.get("dash","solid")]
    if cfg["mono"] and dash=="-":
        from .spectral_views import symbol
        pattern = symbol(i)["dash"]
        dash = (0,pattern) if pattern else "-"
    from .artwork import stroke
    ink, weight, dash, cap = stroke(cfg, i, i, ink, cfg["line"]*curve["line"]/1.35, dash)
    alpha=curve.get("opacity",1)
    ax.plot(xs,ys,color=ink,label=label,marker=marker if curve["markers"] else None,markersize=3,
            linestyle=dash,alpha=alpha,
            lw=weight)
    if not curve["markers"]:
        isolated=[(x,y) for j,(x,y) in enumerate(zip(xs,ys))
                  if x is not None and y is not None
                  and (j==0 or xs[j-1] is None or ys[j-1] is None)
                  and (j==len(xs)-1 or xs[j+1] is None or ys[j+1] is None)]
        if isolated:
            ax.plot(*zip(*isolated),color=ink,marker=marker,markersize=3,linestyle="none",alpha=alpha)
    if "errors" in curve:
        valid=[]
        for x,y,e in zip(curve["x"],curve["y"],curve["errors"]):
            if gap and (not inset or gap.position(x) is None):
                x=gap.position(x)
            if x is not None and y is not None and e is not None:
                valid.append((x,y,e))
        if valid:
            x,y,e=zip(*valid)
            ax.errorbar(x,y,yerr=e,fmt="none",ecolor=ink,elinewidth=.7,capsize=cap,alpha=alpha)


def peak_labels(ax, rows, size, mode="number", *, objects=None, placements=None, mono=False):
    """Annotate the actual centers or IDs in at most three bands of the final panel."""
    if mode == "none":
        return
    from matplotlib.artist import Artist
    from matplotlib.text import Text
    from matplotlib.transforms import IdentityTransform
    from .paper_objects import region, place_text
    placements = placements or {}

    peaks = []
    for row in rows:
        x = row.get("center", row.get("x"))
        if x is not None and math.isfinite(x):
            peaks.append((x, str(row["peak_id"])))
    if not peaks:
        return
    peaks.sort()
    ids = ["peak:" + label for _,label in peaks]
    if mode == "position":
        # Compact labels are display only. Distinct centers must not be
        # collapsed into the same number by the printable precision.
        xs = {x for x, _ in peaks}
        digits = next((d for d in range(6, 13) if len({f"{x:.{d}g}" for x in xs}) == len(xs)), 16)
        peaks = [(x, f"{x:.{digits}g}".replace("-", "−")) for x, _ in peaks]
    low, high = ax.get_ylim()
    # Keep the spectral values and the zero line intact. Only add headroom.
    ax.set_ylim(low, high + .22*(high-low))

    class PeakLabels(Artist):
        def draw(self, renderer):
            frame = ax.bbox
            pad = renderer.points_to_pixels(1.5)
            text = Text(0, 0, "0123456789", fontsize=size, ha="center", va="top",
                        transform=IdentityTransform(), parse_math=False)
            text.set_figure(ax.get_figure())
            text.axes = ax
            text.set_clip_box(frame)
            pitch = text.get_window_extent(renderer).height + pad
            data_top = max(ax.transData.transform((0,y))[1] for y in ax.dataLim.intervaly)
            # Allow for inward-facing top ticks. Their horizontal positions
            # vary with the final layout, particularly in multi-panel figures.
            inset = renderer.points_to_pixels(5)
            count = min(3, int((frame.y1-data_top-inset)/pitch))
            ends = [-math.inf]*max(0, count)
            key = ax.get_legend()
            legend = key.get_window_extent(renderer).padded(pad) if key is not None else None
            transform = ax.get_xaxis_transform()
            direction = -1 if ax.xaxis_inverted() else 1
            placed = []
            for (x, label), name in zip(peaks, ids):
                if name not in placements:
                    continue
                center = transform.transform((x,1))[0]
                if not frame.x0 <= center <= frame.x1:
                    continue
                text.set_text(label)
                box = place_text(renderer, text, (center, frame.y1-inset),
                                 placements[name], frame, mono)
                if ((legend is not None and legend.overlaps(box)) or
                        any(b.overlaps(box) for b in placed)):
                    raise ValueError("手动峰标注与图例或其他标注重叠，请撤销或调整位置。")
                placed.append(box.padded(pad))
                text.draw(renderer)
                region(objects, ax.get_figure().bbox, name, label, box, frame)
            if not ends:
                return
            text.set_verticalalignment("top")
            for (x,label), name in zip(peaks, ids):
                if name in placements:
                    continue
                center = transform.transform((x,1))[0]
                u = direction*center
                if u < min(ends) or not frame.x0<=center<=frame.x1:
                    continue
                text.set_text(label)
                half = text.get_window_extent(renderer).width/2
                if center-half<frame.x0 or center+half>frame.x1:
                    continue
                for i,end in enumerate(ends):
                    if u-half >= end:
                        text.set_position((center,frame.y1-inset-i*pitch))
                        box = text.get_window_extent(renderer)
                        if ((legend is not None and legend.overlaps(box)) or
                                any(b.overlaps(box) for b in placed)):
                            continue
                        text.draw(renderer)
                        region(objects, ax.get_figure().bbox, name, label, box, frame)
                        ends[i] = u+half+pad
                        break

    artist = PeakLabels()
    artist.set_zorder(5)
    artist.set_in_layout(False)
    ax.add_artist(artist)


def _note(layer, axis, x, mark, mono, *, key=None, objects=None, placement=None):
    from .paper_objects import region, place_text
    from matplotlib.text import Text
    from matplotlib.transforms import Affine2D

    class FrameText(Text):
        # Layout and panel limits can change between preview and vector export.
        # Keep the data anchor unchanged, nudging only the drawn glyphs inwards.
        def draw(self, renderer):
            frame = axis.bbox
            transform = self.get_transform()
            if not frame.contains(*transform.transform(self.get_position())):
                return
            box = self.get_window_extent(renderer)
            dx = max(frame.x0-box.x0, min(0, frame.x1-box.x1))
            dy = max(frame.y0-box.y0, min(0, frame.y1-box.y1))
            point, align = self.get_position(), self.get_horizontalalignment()
            try:
                if placement is not None:
                    box = place_text(renderer, self, transform.transform(point), placement, frame, mono)
                else:
                    self.set_transform(transform + Affine2D().translate(dx,dy))
                    box = self.get_window_extent(renderer)
                super().draw(renderer)
                region(objects, axis.get_figure().bbox, key, mark["label"], box, frame)
            finally:
                self.set_transform(transform)
                self.set_position(point)
                self.set_horizontalalignment(align)

    text = FrameText(x, mark["y"], mark["label"], transform=axis.transData,
                     ha=mark.get("anchor","center"), va="center", parse_math=False,
                     fontsize=mark.get("size",9), zorder=6, clip_on=True,
                     color="#222" if mono else PALETTE[mark.get("color",0)],
                     bbox=dict(facecolor="white",alpha=.9,edgecolor="none",pad=.6))
    text.set_in_layout(False)
    layer.add_artist(text)


def decorate(ax, data, cfg, gap, right=None, *, objects=None):
    from matplotlib.ticker import NullLocator
    ink = "#222" if cfg["mono"] else "#914127"
    size = max(6,cfg["font"]-1)
    for index, m in enumerate(data["marks"]):
        kind, label = m["kind"],m.get("label","")
        x = gap.position(m["x"])
        if kind=="break":
            continue
        if kind=="text":
            axis = right if m.get("side")=="right" else ax
            if axis is None:
                raise ValueError("文字标注需要右 Y 轴曲线。")
            key = f"text:{index}"
            _note(right if right is not None else ax, axis, x, m, cfg["mono"],
                  key=key, objects=objects,
                  placement=cfg.get("appearance", {}).get("placements", {}).get(key))
        if kind=="line":
            ax.axvline(x,color=ink,lw=.8,ls="--")
        if kind=="band":
            ax.axvspan(x,gap.position(m["end"]),color="#e5e5e5" if cfg["mono"] else "#fbe5cc",zorder=0)
        if kind in ("line","band") and label:
            ax.text(x,.97,label,va="top",ha="center",transform=ax.get_xaxis_transform(),
                    fontsize=size,color=ink,clip_on=True,zorder=4,
                    bbox=dict(facecolor="white",edgecolor="none",pad=.6))
        if kind=="arrow":
            pos=ax.transAxes.inverted().transform(ax.transData.transform((x,m["y"])))
            ax.annotate(label or f'{m["x"]:g}',(x,m["y"]),fontsize=size,color=ink,
                        xytext=(10 if pos[0]<.5 else -10, -16 if pos[1]>.5 else 16),
                        textcoords="offset points",ha="left" if pos[0]<.5 else "right",
                        bbox=dict(facecolor="white",edgecolor="none",pad=.6),zorder=4,
                        arrowprops=dict(arrowstyle="->",color=ink,lw=.8))
        if kind=="inset":
            corner=m.get("corner","tr")
            inset=ax.inset_axes([.12 if corner[1]=="l" else .56,.56 if corner[0]=="t" else .16,.39,.36],zorder=7)
            for i,curve in enumerate(data["series"]):
                if curve.get("side")!="right":
                    sheet_curve(inset,curve,cfg,i,None,gap,inset=True)
            for axis,low,high,key,reverse in ((inset.xaxis,m["x"],m["end"],"xLog",cfg["reverse"]),
                                               (inset.yaxis,m["y"],m["top"],"yLog",data["axes"].get("yReverse"))):
                if data["axes"].get(key):
                    (inset.set_xscale if axis is inset.xaxis else inset.set_yscale)("log")
                axis.set_ticks([low,high],labels=[f"{low:.4g}",f"{high:.4g}"])
                axis.set_minor_locator(NullLocator())
                (inset.set_xlim if axis is inset.xaxis else inset.set_ylim)(*[high,low] if reverse else [low,high])
            inset.tick_params(labelsize=6,direction="in",pad=1,length=2)
            if label:
                inset.text(.5,.95,label,ha="center",va="top",fontsize=6,transform=inset.transAxes,clip_on=True)
