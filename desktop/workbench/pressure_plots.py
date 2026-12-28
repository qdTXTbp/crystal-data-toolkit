"""Publication renderers for P-V observations, joint ellipses and strain surfaces."""
import math

import numpy as np

from .research_plot import colors

_STYLE = {"低压段":(1,"-.","o"), "高压段":(0,"--","^"), "全区间":(2,"-","s")}


def eos_height(data, width):
    view = data["eos"]["view"]
    if view=="fit":
        return max(104, .79*width)
    if view=="ellipse":
        return max(76, .64*width)
    return max(103, .65*width) if width>=162 else max(184, 1.52*width)


def _color(label, cfg):
    if label=="全区间":
        return "#1a2331" if not cfg["mono"] else "black"
    return colors(_STYLE[label][0],cfg)


def draw_eos(fig,data,cfg):
    from matplotlib.lines import Line2D
    from matplotlib.ticker import MaxNLocator
    info = data["eos"]
    fit_view, ellipse_view = info["view"]!="ellipse", info["view"]!="fit"
    wide = cfg["width"]>=162 and fit_view and ellipse_view
    if wide:
        grid = fig.add_gridspec(2,2,height_ratios=[2.,1.],width_ratios=[1.04,1])
    elif fit_view and ellipse_view:
        grid = fig.add_gridspec(3,1,height_ratios=[1.5,.8,1.55])
    else:
        grid = fig.add_gridspec(2,1,height_ratios=[1.8,1]) if fit_view else fig.add_gridspec(1,1)
    axes, handles = [], []
    size = cfg["font"]
    pane = cfg["width"]/(2 if wide else 1)
    markers = 3.7 if pane < 100 else 4.3
    if fit_view:
        curve = fig.add_subplot(grid[0,0])
        residual = fig.add_subplot(grid[1,0],sharex=curve)
        axes.extend((curve,residual))
        curve.tick_params(axis="x",labelbottom=False)
        curve.set_ylabel("V (Å³)")
        residual.set_ylabel("ΔP (GPa)")
        residual.set_xlabel("P (GPa)")
        residual.axhline(0,color=".56",lw=.6,zorder=0)
        if info["split"] is not None:
            for ax in (curve,residual):
                ax.axvline(info["split"],color=".64",lw=.6,linestyle=":",zorder=0)
        if cfg["reverse"]:
            curve.invert_xaxis()
    if ellipse_view:
        contour = fig.add_subplot(grid[:,1] if wide else grid[-1,0])
        axes.append(contour)
        contour.set_xlabel("K₀ (GPa)")
        contour.set_ylabel("K′")
        contour.set_title(f"{100*info['confidence']:g}% 联合置信椭圆",fontsize=size)
    p = np.asarray(info["pressure"])
    v = np.asarray(info["volume"])
    for result in info["fits"]:
        key, mask = result["label"], result["indices"]
        color = _color(key,cfg)
        _, style, marker = _STYLE[key]
        handles.append(Line2D([],[],ls=style,lw=cfg["line"],color=color,marker=marker,
                              mfc="white",ms=markers,label=key))
        full = key=="全区间" and len(info["fits"])>1
        if fit_view:
            xv, yv = np.asarray(result["curve"]).T
            curve.plot(xv,yv,c=color,ls=style,lw=cfg["line"],zorder=1 if full else 2)
            if not full:
                curve.errorbar(p[mask],v[mask],fmt=marker,color=color,ms=markers,mfc="white",
                               mew=.8,elinewidth=.6,capthick=.5,capsize=1.3,zorder=4,
                               xerr=None if info["sigma_p"] is None else np.asarray(info["sigma_p"])[mask],
                               yerr=None if info["sigma_v"] is None else np.asarray(info["sigma_v"])[mask])
            # Residuals belong to the individual observations. Do not connect
            # consecutive input rows, as the source may be out of pressure order.
            residual.plot(p[mask],result["residuals"],ls="none",marker=marker,c=color,
                          ms=markers*.76 if full else markers,mfc="none" if full else "white",
                          mew=.8,zorder=1 if full else 2)
        if ellipse_view and result["ellipse"]:
            x,y = np.asarray(result["ellipse"]["points"]).T
            contour.plot(x,y,c=color,ls=style,lw=cfg["line"])
            contour.plot(result["k0"],result["kp"],marker=marker,c=color,mfc="white",
                         ms=markers,ls="none")
    if ellipse_view and not any(r["ellipse"] for r in info["fits"]):
        contour.set_axis_off()
        contour.text(.5,.5,"协方差不可用\n未绘制置信椭圆",ha="center",va="center",
                     fontsize=size,transform=contour.transAxes)
    if cfg["legend"]:
        axes[0].legend(handles=handles, loc="best", frameon=False,fontsize=max(6,size-1),
                       borderpad=.16,handletextpad=.42,handlelength=2.,labelspacing=.3)
    for ax in axes:
        ax.tick_params(labelsize=max(6,size-1),pad=2)
        ax.xaxis.set_major_locator(MaxNLocator(nbins=4 if pane>95 else 3, min_n_ticks=2))
        ax.yaxis.set_major_locator(MaxNLocator(nbins=4,min_n_ticks=2))
        ax.margins(x=.06,y=.09)


def _layout(count,width):
    columns = count if width/count >= 54 else 1
    return columns, min(88 if count==3 else 124, width/columns + 19)


def tensor_height(data, width):
    count = sum(len(run["surfaces"]) for run in data["strain"]["series"])
    columns, cell_height = _layout(count,width)
    return math.ceil(count/columns)*cell_height


def _arrows(ax, surface, cfg):
    """Orthographic projection of the same 3D axes as the mesh.

    Place labels in projection space, independently of the camera angle.
    Use either end of each unoriented eigenaxis to avoid superposition.
    """
    from mpl_toolkits.mplot3d import proj3d
    proj = ax.get_proj()
    origin = np.asarray(proj3d.proj_transform(0.,0.,0.,proj)[:2])
    placed = []
    labels = []
    axes = [(letter,v,"#20242e",False) for letter,v in zip("XYZ",np.eye(3),strict=True)]
    for i,row in enumerate(surface["axes"]):
        if row["direction"] is None:
            continue
        axes.append(("e"+str(i+1),np.array(row["direction"]),
                     "#373737" if cfg["mono"] else colors((0,1,2)[i],cfg), True))
    for label, direction, color, principal in axes:
        tip = np.asarray(proj3d.proj_transform(*(1.35*direction),proj)[:2])-origin
        distance = float(np.linalg.norm(tip))
        if distance < .006:
            # A vector parallel to the viewing direction projects to a point.
            ax.plot([0],[0],[0],marker="o",ms=4,mec=color,mfc="white",zorder=6)
            labels.append((label,origin+.001, np.array([.56,.83]),color,principal))
            continue
        unit = tip/distance
        if principal and placed:
            if max(float(unit@p) for p in placed)>max(float(-unit@p) for p in placed):
                unit *= -1
        placed.append(unit)
        end = origin+unit*distance
        # Directly project the endpoint, keeping arrow and glyph registered.
        ax.annotate("",xy=end,xytext=origin,annotation_clip=False,zorder=5,
                    arrowprops={"arrowstyle":"-|>","color":color,"lw":1.05 if principal else .8,
                                "mutation_scale":9,"shrinkA":0,"shrinkB":0,
                                "ls":"--" if principal else "-"})
        labels.append((label,end,unit,color,principal))
    positions = []
    for label, tip, unit, color, principal in labels:
        tangent = np.array([-unit[1],unit[0]])
        candidates = [np.clip(tip+unit*gap+tangent*side,-.077,.073)
                      for gap in (.009,.018,.027,.036) for side in (0,.013,-.013,.026,-.026)]
        def clearance(q):
            return min([np.linalg.norm(q-p) for p in positions]+[.023])
        selected = next((q for q in candidates if clearance(q) >= .019), max(candidates,key=clearance))
        positions.append(selected)
        ax.text2D(*selected,label,ha="center",va="center",color=color,
                  fontweight="bold",fontsize=max(6,min(9,cfg["font"])),zorder=7,
                  bbox={"boxstyle":"round,pad=.05","fc":"white","ec":"none","alpha":.9})


def draw_tensor(fig,data,cfg):
    info = data["strain"]
    panels = [s for run in info["series"] for s in run["surfaces"]]
    columns, height = _layout(len(panels),cfg["width"])
    rows = math.ceil(len(panels)/columns)
    # The annotation band has its own space, even for a principal axis
    # projecting straight down or when the sign legend needs a third row.
    grid = fig.add_gridspec(rows*2,columns,height_ratios=[height-13,13]*rows)
    phi, theta = np.meshgrid(np.linspace(0,2*np.pi,73),np.linspace(0,np.pi,37))
    unit = np.stack([np.sin(theta)*np.cos(phi),np.sin(theta)*np.sin(phi),np.cos(theta)],axis=-1)
    for j,s in enumerate(panels):
        row,col = 2*(j//columns), j%columns
        ax = fig.add_subplot(grid[row,col],projection="3d",
                             proj_type="ortho",computed_zorder=False)
        ax.set_axis_off()
        ax.view_init(elev=info["elevation"],azim=info["azimuth"])
        for setter in (ax.set_xlim,ax.set_ylim,ax.set_zlim):
            setter(-1.22,1.22)
        ax.set_box_aspect((1,1,1),zoom=1.09)
        scale = max(abs(a["value"]) for p in panels if s["mode"]==p["mode"] for a in p["axes"])
        if max(abs(a["value"]) for a in s["axes"])>1e-13:
            signed = np.einsum("...i,ij,...j->...",unit,np.asarray(s["matrix"]),unit)
            coords = (np.abs(signed)/scale)[...,None]*unit
            from matplotlib.colors import to_rgba
            face = np.where((signed>=0)[...,None],to_rgba(".84" if cfg["mono"] else "#9cc9ef"),
                            to_rgba(".35" if cfg["mono"] else "#e99a59"))
            ax.plot_surface(*np.moveaxis(coords,-1,0),rstride=1,cstride=1,facecolors=face,
                            shade=True,linewidth=.2,antialiased=True,zorder=1)
        _arrows(ax,s,cfg)
        thermal = s["mode"]=="thermal"
        unit_label = "10⁻⁶ K⁻¹" if thermal else "TPa⁻¹"
        title = ("热膨胀" if thermal else "压缩性")+" · "+s["label"]
        if len(panels)>1:
            title=f"({chr(97+j)}) "+title
        ax.set_title(title,fontsize=min(cfg["font"],9 if cfg["width"]/columns<68 else 10),pad=1)
        radius = scale*(1e6 if thermal else 1e3)
        sign = ("浅正、深负" if cfg["mono"] else "蓝正、橙负") if min(
            a["value"] for a in s["axes"]) < -1e-13 else ""
        if max(abs(a["value"]) for a in s["axes"])<=1e-13:
            sign="系数接近零"
        lines = [f"半径 1 = {radius:.4g} {unit_label}"] if scale>1e-13 else []
        if cfg["legend"]:
            lines.append("XYZ 参考轴 · e 主轴" if not any(a["degenerate"] for a in s["axes"])
                         else "简并主轴已省略")
        if sign:
            lines.append(sign)
        footer = fig.add_subplot(grid[row+1,col])
        footer.set_axis_off()
        footer.text(.5,.5,"\n".join(lines),ha="center",va="center",transform=footer.transAxes,
                    fontsize=max(6,min(cfg["font"]-1,8)))
