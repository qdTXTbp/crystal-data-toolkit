"""Physical XY sampling grids. Missing measurements stay missing in every view."""
import math

MODES = {"heatmap":"热力图", "contour":"等高线图", "surface":"三维曲面", "waterfall":"三维瀑布图"}
PALETTES = ("viridis","cividis","magma","coolwarm","gray")


def options(values):
    cfg = {"mode":values.get("mode","heatmap"),"palette":values.get("palette","viridis")}
    if not isinstance(cfg["mode"],str) or cfg["mode"] not in MODES or cfg["palette"] not in PALETTES:
        raise ValueError("网格图类型或配色无效。")
    for k,default,lo,hi in (("levels",8,2,24),("azimuth",-60,-180,180),("elevation",30,5,85)):
        n=values.get(k,default)
        if type(n) is not int or not lo<=n<=hi:
            raise ValueError(f"参数 {k} 须在 {lo}–{hi} 之间。")
        cfg[k]=n
    for k in ("xReverse","yReverse"):
        if type(values.get(k,False)) is not bool:
            raise ValueError("坐标反向开关需要布尔值。")
        cfg[k]=values.get(k,False)
    return cfg


def calculate(asset, values):
    from .tables import sheet_result
    params,data = sheet_result(asset,False)
    cfg=options(values)
    params.update(cfg)
    names=list(data["rows"][0])
    labels=[]
    for role in ("X","Y","Z"):
        chosen=[name for name,col in zip(names,params["columns"]) if col["role"]==role]
        if len(chosen)!=1:
            raise ValueError("请在数据表中分别指定一列 X、Y、Z，保存派生版本后制图。")
        labels.append(chosen[0])
    points={}
    for n,row in enumerate(data["rows"],1+int(params["header"])):
        x,y,z=(row[k] for k in labels)
        if not all(isinstance(v,(float,int)) and math.isfinite(v) for v in (x,y)):
            raise ValueError(f"第 {n} 行 X、Y 坐标须为有限数。")
        if (x,y) in points:
            raise ValueError(f"第 {n} 行坐标重复，请先按实验条件分组或合并测点。")
        if isinstance(z,str):
            if z.strip():
                raise ValueError(f"第 {n} 行 Z 需要数值或留空。")
            z=None
        points[x,y]=z
    attach(data,points,labels,cfg)
    return params,data


def attach(data,points,labels,cfg):
    """Add one grid without filling missing measurements."""
    xs=sorted({x for x,_ in points})
    ys=sorted({y for _,y in points})
    total=len(xs)*len(ys)
    if min(len(xs),len(ys))<2 or total>300000:
        raise ValueError("X、Y 各需至少两个不同位置，规则网格展开不得超过 30 万格。请检查是否为散点。")
    if any(not math.isfinite(a[-1]-a[0]) for a in (xs,ys)):
        raise ValueError("坐标跨度过大，请先调整单位。")
    matrix=[[points.get((x,y)) for x in xs] for y in ys]
    valid=[v for v in points.values() if v is not None]
    if not valid or not math.isfinite(max(valid)-min(valid)):
        raise ValueError("Z 没有可用数值或跨度过大。")
    mode=cfg["mode"]
    if mode in ("contour","surface"):
        if mode=="surface" and (len(xs)-1)*(len(ys)-1)>50000:
            raise ValueError("曲面超过 5 万个面片，请缩小测区或用热力图。")
        complete=False
        for a,b in zip(matrix,matrix[1:]):
            for i in range(len(xs)-1):
                block=(a[i],a[i+1],b[i],b[i+1])
                if None not in block and (mode=="surface" or min(block)<max(block)):
                    complete=True
                    break
            if complete:
                break
        if not complete:
            raise ValueError("缺少可绘制的完整 2×2 网格或等高线区域没有起伏，请改用热力图。")
    if mode=="waterfall" and len(ys)>256:
        raise ValueError("瀑布图最多显示 256 条曲线，请缩小测区。")
    missing=total-len(valid)
    if missing:
        data["warnings"].append(f"{total-len(points)} 个未采样位置，{len(points)-len(valid)} 个空读数。缺测不插值或补零。")
    if mode=="contour":
        data["warnings"].append("等高线在相邻有效测点间绘制，不代表新增实测点。")
    data.update(summary=f"{MODES[mode]} · {len(xs)} × {len(ys)} · 有效测点 {len(valid)}",
                axis=labels[0],ylabel=labels[1],axes={k:cfg[k] for k in ("xReverse","yReverse")},
                grid_plot=dict(**cfg,x=xs,y=ys,matrix=matrix,labels=labels,missing=missing,
                               minimum=min(valid),maximum=max(valid)))


def edges(coords):
    inner=[a+(b-a)/2 for a,b in zip(coords,coords[1:])]
    out=[coords[0]-(inner[0]-coords[0]),*inner,coords[-1]+(coords[-1]-inner[-1])]
    if not all(math.isfinite(v) for v in out) or any(a>=b for a,b in zip(out,out[1:])):
        raise ValueError("坐标间距超出显示精度，请调整单位。")
    return out


def _fit_3d_axes(fig, ax, cfg):
    """Fit projected labels in the printable area before adding the grid faces."""
    from matplotlib.figure import Figure
    from matplotlib.transforms import Bbox

    if not isinstance(fig, Figure):
        return  # A composite page fits its SubFigures in figures.fit_axes.
    width, height = fig.bbox.size
    # A publication footnote is allocated extra space below the grid.
    floor = max(0, height - max(75, cfg["width"] * .84) * fig.dpi / 25.4) if cfg.get("footnote") else 0
    pad = 4 * fig.dpi / 72
    ax.set_position([0, floor / height, 1, 1 - floor / height])
    for _ in range(5):
        # Axes3D positions the labels during a draw. Its tight bounding box
        # can omit those labels, notably the rotated Z title at single-column width.
        fig.draw_without_rendering()
        renderer = fig.canvas.get_renderer()
        boxes = [ax.get_tightbbox(renderer)]
        for axis in (ax.xaxis, ax.yaxis, ax.zaxis):
            for text in (axis.label, axis.get_offset_text()):
                if text.get_visible() and text.get_text():
                    boxes.append(text.get_window_extent(renderer))
        bounds = Bbox.union(boxes)
        if min(bounds.x0, width - bounds.x1, bounds.y0 - floor, height - bounds.y1) >= pad / 2:
            return
        left = pad + ax.bbox.x0 - bounds.x0
        right = pad + bounds.x1 - ax.bbox.x1
        bottom = floor + pad + ax.bbox.y0 - bounds.y0
        top = pad + bounds.y1 - ax.bbox.y1
        if min(width - left - right, height - bottom - top) < 10 * pad:
            break
        ax.set_position([left / width, bottom / height,
                         1 - (left + right) / width, 1 - (bottom + top) / height])
    raise ValueError("三维坐标标题或刻度超出版面，请增大版宽、减小字号或缩短列名。")


def _spaced_labels(boxes):
    """Show the two outer coordinates first and keep non-overlapping labels."""
    chosen = []
    for i in (0, len(boxes) - 1, *range(1, len(boxes) - 1)):
        if not any(boxes[i].overlaps(boxes[j]) for j in chosen):
            chosen.append(i)
    return set(chosen)


def _space_sample_ticks(fig, axes):
    if not axes or not hasattr(fig, "draw_without_rendering"):
        return
    fig.draw_without_rendering()
    renderer = fig.canvas.get_renderer()
    pad = renderer.points_to_pixels(1.5)
    for axis in axes:
        ticks = axis.get_major_ticks()
        boxes = [tick.label1.get_window_extent(renderer).padded(pad) for tick in ticks]
        show = _spaced_labels(boxes)
        for i, tick in enumerate(ticks):
            if i not in show:
                # Keep the original tick and data point, hiding only the label.
                tick.label1.set_visible(False)
                tick.label2.set_visible(False)


def draw(fig, grid, cfg):
    import matplotlib as mpl
    import numpy as np
    from matplotlib.ticker import FixedLocator, MaxNLocator
    mode=grid["mode"]
    three=mode in ("surface","waterfall")
    x,y=grid["x"],grid["y"]
    values=np.array(grid["matrix"],dtype=float)
    low,high=grid["minimum"],grid["maximum"]
    if low==high:
        delta=max(1,abs(low)*.01)
        low,high=low-delta,high+delta
    norm=mpl.colors.Normalize(low,high)
    cmap=mpl.colormaps["gray" if cfg["mono"] else grid["palette"]].with_extremes(bad="#dedede")
    ax=fig.add_subplot(111,projection="3d" if three else None)
    xlabel,ylabel,zlabel=grid["labels"]
    sampled = []

    def configure_axes():
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        for axis, positions in ((ax.xaxis, x), (ax.yaxis, y)):
            if len(positions) < 6:
                axis.set_major_locator(FixedLocator(positions))
                sampled.append(axis)
            else:
                axis.set_major_locator(MaxNLocator(4 if cfg["width"] < 120 or three else 6))
        if cfg["reverse"]:
            ax.invert_xaxis()
        if grid["yReverse"]:
            ax.invert_yaxis()

    if three:
        from mpl_toolkits.mplot3d.art3d import Poly3DCollection
        ax.view_init(elev=grid["elevation"],azim=grid["azimuth"])
        ax.set_zlabel(zlabel,labelpad=1)
        ax.zaxis.set_major_locator(MaxNLocator(4))
        ax.set_zlim(low,high)
        ax.set_xlim(x[0],x[-1])
        ax.set_ylim(y[0],y[-1])
        ax.tick_params(pad=1,labelsize=max(6,cfg["font"]-1))
        configure_axes()
        _fit_3d_axes(fig, ax, cfg)
        _space_sample_ticks(fig, sampled)
        if mode=="surface":
            # Each face requires all four real samples. Never span missing sites.
            faces,colors=[],[]
            for i in range(len(y)-1):
                for j in range(len(x)-1):
                    corners=[(x[c],y[r],values[r,c]) for r,c in
                             ((i,j),(i,j+1),(i+1,j+1),(i+1,j))]
                    if any(not math.isfinite(v) for _,_,v in corners):
                        continue
                    for face in (corners[:3],corners[2:]+corners[:1]):
                        faces.append(face)
                        colors.append(cmap(norm(sum(v/3 for _,_,v in face))))
            ax.add_collection3d(Poly3DCollection(faces,facecolors=colors,edgecolors="none"))
        else:
            for i,(level,row) in enumerate(zip(y,values)):
                ax.plot(x,np.full(len(x),level),row,linewidth=cfg["line"],
                        marker=".",markersize=2,color="#222" if cfg["mono"] else cmap(i/(len(y)-1)))
    else:
        masked=np.ma.masked_invalid(values)
        if mode=="heatmap":
            image=ax.pcolormesh(edges(x),edges(y),masked,cmap=cmap,norm=norm,shading="flat",
                                rasterized=values.size>20000)
        else:
            levels=np.linspace(low,high,grid["levels"]+1)
            if np.any(np.diff(levels)<=0):
                raise ValueError("等高线间距小于数值精度，请减小分级数。")
            ax.set_facecolor("#dedede")
            image=ax.contourf(x,y,masked,levels=levels,cmap=cmap,corner_mask=False)
            ax.contour(x,y,masked,levels=levels[1:-1],colors="#333",linewidths=.45,
                       corner_mask=False)
        bar=ax.inset_axes([1.04,0,.045,1])
        colorbar=fig.colorbar(image,cax=bar)
        colorbar.set_label(zlabel)
        colorbar.ax.tick_params(labelsize=max(6,cfg["font"]-1))
        if grid["missing"]:
            row,col=np.where(masked.mask)
            ax.scatter(np.asarray(x)[col],np.asarray(y)[row],marker="x",color="#222222",
                       s=10,linewidths=.7,clip_on=False,rasterized=len(row)>10000)
            ax.set_title("× 缺测点",loc="left",fontsize=max(6,cfg["font"]-1))
        configure_axes()
        _space_sample_ticks(fig, sampled)
