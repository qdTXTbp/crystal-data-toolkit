"""Concordia and Lu-Hf charts built from the exact archived regression."""
import math

import numpy as np

from . import isotope_ages, isotope_line
from .research_plot import colors


def prepare(info,show,notes):
    k = info["ellipse_scale"]
    low = min(q["x"]-k*q["sx"] for q in show)
    high = max(q["x"]+k*q["sx"] for q in show)
    span = max(high-low,high*1e-5)
    if info["coordinates"]=="tw":
        for age in info["ages"]:
            if info["scope"]=="all" or low-2*span<=age["x"]<=high+2*span:
                low,high = min(low,age["x"]),max(high,age["x"])
            else:
                notes.append(f"{age['kind']}在聚焦图之外，数值保留。可选择包含全部有效交点。")
    pad = .09*max(high-low,span)
    low,high = low-pad,high+pad
    info["prediction"] = isotope_line.prediction(info["line"],np.linspace(low,high,201),2.)
    if info["coordinates"]=="tw":
        constants = info["constants"]
        l8 = constants["lambda238"]
        start = math.log1p(1/high)/l8
        end = min(info["maximum"],math.log1p(1/low)/l8) if low>0 else info["maximum"]
        if end>start:
            # Sample in log age so a young lower and old upper intersection
            # both resolve properly, even on one panel.
            t = np.geomspace(start,end,601)
            x,y = isotope_ages.concordia(t,constants)
            info["concordia"] = np.column_stack((t,x,y)).tolist()
        else:
            notes.append("测点的横轴范围与给定年龄内的谐和曲线不重叠。请核对比值和年龄上限。")


def _footer(info,cfg_width):
    n = len(info["groups"])+int(any(not q["included"] and "x" in q for q in info["points"])
                                  and info["show_excluded"])
    n += 1 + int(bool(info.get("concordia")))
    columns = max(2,min(n,int(cfg_width//30)))
    return columns,math.ceil(n/columns)*5.+3.


def height(data,width):
    info = data["isotopes"]
    h = _footer(info,width)[1]
    return max(67.,width*.72)+h+_header_height(info,width)


def _header_height(info,width):
    return 6*max(1,len(info["ages"]))+(15 if width<95 else 11)


def age_label(q):
    """Round age and quoted uncertainty to the same decimal position."""
    age,error = q["age_ma"],2*q["sigma_ma"]
    if error<=0 or error<1e-5 or error>1e4:
        return f"{q['kind']} {age:.5g} ± {error:.2g} Ma"
    places = 1-int(math.floor(math.log10(error)))
    if age < .5*10**(-places):
        return f"{q['kind']} {age:.4g} ± {error:.2g} Ma"
    digits = max(0,places)
    return f"{q['kind']} {round(age,places):.{digits}f} ± {round(error,places):.{digits}f} Ma"


def _mark_ages(ax,info,fontsize):
    """Label a sparse set of concordia ages; do not annotate over a spot."""
    from matplotlib.ticker import MaxNLocator
    t,x,y = np.asarray(info["concordia"]).T
    lo,hi = ax.get_xlim()
    ymin,ymax = ax.get_ylim()
    label_size = max(6,min(fontsize-1,8))
    unit = (hi-lo,ymax-ymin)
    taken = []
    for q in info["points"]:
        if "x" in q and (q["included"] or info["show_excluded"]):
            taken.append(((q["x"]-lo)/unit[0],(q["y"]-ymin)/unit[1]))
    for age in info["ages"]:
        taken.append(((age["x"]-lo)/unit[0],(age["y"]-ymin)/unit[1]))
    chosen = []
    for age in MaxNLocator(5).tick_values(t[0],t[-1]):
        if not t[0]<age<t[-1]:
            continue
        cx,cy = isotope_ages.concordia(age,info["constants"])
        nx,ny = (cx-lo)/unit[0],(cy-ymin)/unit[1]
        if not .115<nx<.885 or any(abs(nx-prev)<.23 for prev in chosen):
            continue
        for sign in (1,-1):
            ylabel = ny+.065*sign
            if (.05<ylabel<.95 and
                    all(abs(nx-tx)>.10 or abs(ylabel-ty)>.08 for tx,ty in taken)):
                ax.plot([cx],[cy],marker="|",ms=5,color=".3",mew=.7)
                ax.text(nx,ylabel,f"{age:.5g}",ha="center",va="center",fontsize=label_size,
                        transform=ax.transAxes,color=".25",clip_on=True,parse_math=False)
                chosen.append(nx)
                break


def draw(fig,data,cfg):
    from matplotlib.collections import LineCollection
    from matplotlib.lines import Line2D
    from matplotlib.ticker import MaxNLocator,ScalarFormatter
    info = data["isotopes"]
    columns,footer_h = _footer(info,cfg["width"])
    title_h = _header_height(info,cfg["width"])
    grid = fig.add_gridspec(3,1,height_ratios=[title_h,max(67,cfg["width"]*.72),footer_h])
    ax = fig.add_subplot(grid[1,0])
    header = fig.add_subplot(grid[0,0])
    footer = fig.add_subplot(grid[2,0])
    header.set_axis_off()
    footer.set_axis_off()
    fontsize = min(cfg["font"],9 if cfg["width"]<100 else 11)
    lines = [age_label(a)+" (2σ)" for a in info["ages"]]
    if not lines:
        lines = ["无可辨识的有效年龄"]
    line = info["line"]
    p = "p < 0.001" if line["p"]<.001 else f"p = {line['p']:.3g}"
    lines.append(f"n = {line['n']}    MSWD = {line['mswd']:.4g}"+("\n" if cfg["width"]<95 else "    ")+p)
    title = header.text(.5,.5,"\n".join(lines),ha="center",va="center",transform=header.transAxes,
                        fontsize=fontsize,linespacing=1.15)
    # Physical width matters before constrained layout sizes the axes: a
    # large scientific-notation label can force it outside the whole column.
    if hasattr(fig.canvas,"get_renderer"):
        limit = .86*fig.bbox.width
        tw = title.get_window_extent(fig.canvas.get_renderer()).width
        if tw>limit:
            title.set_fontsize(max(6,fontsize*limit/tw))
    handles = []
    x,y,lower,upper = np.asarray(info["prediction"]).T
    ax.fill_between(x,lower,upper,color=".89",edgecolor="none",zorder=0)
    ax.plot(x,y,color=".24",lw=cfg["line"],zorder=2)
    handles.append(Line2D([],[],color=".24",lw=cfg["line"],label="回归 ±2σ"))
    if info.get("concordia"):
        t,cx,cy = np.asarray(info["concordia"]).T
        color = "black" if cfg["mono"] else "#14765e"
        ax.plot(cx,cy,color=color,lw=cfg["line"]*1.15,ls="--",zorder=1)
        handles.append(Line2D([],[],color=color,lw=cfg["line"],ls="--",label="谐和线 (Ma)"))
        for age in info["ages"]:
            if min(x)<=age["x"]<=max(x):
                ax.plot(age["x"],age["y"],"D",ms=4.3,mfc="white",mec=color,zorder=6)
    scale = info["ellipse_scale"]
    length = 7 if cfg["width"]<140 else 9
    for i,group in enumerate([*info["groups"],None]):
        excluded = group is None
        if excluded and not info["show_excluded"]:
            continue
        pts = [q for q in info["points"] if "x" in q and
               ((q["included"] and q["group"]==group) if not excluded else not q["included"])]
        if not pts:
            continue
        color = ".54" if excluded else colors(i,cfg)
        linestyle = ":" if excluded else (["-","--","-.",":","--","-."][i] if cfg["mono"] else "-")
        marker = "x" if excluded else ["o","^","s","D","v","P"][i]
        segments = [isotope_line.ellipse(q["x"],q["y"],q["sx"],q["sy"],q["rho"],scale) for q in pts]
        ax.add_collection(LineCollection(segments,colors=color,linewidths=.8*cfg["line"],
                                         linestyles=linestyle,zorder=3 if excluded else 4))
        ax.plot([q["x"] for q in pts],[q["y"] for q in pts],marker=marker,ms=2.4,color=color,
                ls="none",mew=.6,zorder=5)
        title = "已排除" if excluded else ("测点" if group=="未分组" else group)
        if len(title)>length:
            title = f"{i+1} · "+title[:length-4]+"…"
        handles.append(Line2D([],[],ls=linestyle,color=color,marker=marker,ms=3,
                              lw=.9,label=title))
    ax.autoscale_view()
    ax.set_xlim(x[0],x[-1])
    ax.margins(y=.13)
    for axis in (ax.xaxis,ax.yaxis):
        axis.set_major_locator(MaxNLocator(nbins=3 if cfg["width"]<100 else 5,min_n_ticks=2))
        fmt = ScalarFormatter(useOffset=True)
        fmt.set_powerlimits((-3,5))
        axis.set_major_formatter(fmt)
    ax.set_xlabel(info["ratios"][0],fontsize=fontsize)
    ax.set_ylabel(info["ratios"][1],fontsize=fontsize)
    ax.tick_params(labelsize=max(6,fontsize-1),pad=2)
    if cfg["reverse"]:
        ax.invert_xaxis()
    if info.get("concordia"):
        _mark_ages(ax,info,fontsize)
    if cfg["legend"]:
        legend = footer.legend(handles=handles,loc="center",ncol=columns,frameon=False,
                               handlelength=1.45,handletextpad=.36,columnspacing=.9,
                               fontsize=max(6,min(fontsize-1,8)),labelspacing=.32)
        for text in legend.get_texts():
            text.set_parse_math(False)
