"""Ordinary kriging on a planar metric grid with exact data and LOO checks."""
from __future__ import annotations

import csv
from io import StringIO
import re

import numpy as np


def covariance(distance,model,r,nugget_fraction):
    """Stationary covariance scaled by full sill. Range convention as in PyKrige."""
    t=np.asarray(distance)/r
    if model=="spherical":
        u=np.minimum(t,1.)
        c=1.-1.5*u+.5*u**3
    elif model=="exponential":
        c=np.exp(-3*t)
    elif model=="gaussian":
        c=np.exp(-(t*1.75)**2)
    else:
        raise ValueError("请选择球状、指数或高斯模型。")
    return np.where(t==0.,1.,(1-nugget_fraction)*c)


def hull(points):
    def half(seq):
        out=[]
        for p in seq:
            while len(out)>1:
                a,b=out[-2:]
                if (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])>0:
                    break
                out.pop()
            out.append(p)
        return out[:-1]
    xy=sorted(map(tuple,points))
    return np.asarray(half(xy)+half(reversed(xy)))


def inside(outline,targets):
    valid=np.ones(len(targets),dtype=bool)
    tol=np.max(np.ptp(outline,axis=0))**2 * 1e-13
    for a,b in zip(outline,np.roll(outline,-1,axis=0)):
        valid &= ((b[0]-a[0])*(targets[:,1]-a[1])-(b[1]-a[1])*(targets[:,0]-a[0]))>=-tol
    return valid


def _covar(xy,points,options):
    d=np.hypot(xy[:,0,None]-points[None,:,0],xy[:,1,None]-points[None,:,1])
    return covariance(d,options["model"],options["range"],options["nugget"]/options["sill"])


def predict(xy,values,grid,p):
    """Return estimates, prediction SE, LOO observed-minus-estimated errors and SE."""
    n=len(values)
    if p["nugget"]>=p["sill"]:
        raise ValueError("块金必须小于含块金的基台值。")
    if n<4 or n>384:
        raise ValueError("每层须有 4 至 384 个不同测点。大区域请先分区。")
    if len(set(map(tuple,xy)))!=n:
        raise ValueError("同一层存在重复坐标，请标记重复测量并先合并。")
    if np.linalg.matrix_rank(xy-np.mean(xy,axis=0))<2:
        raise ValueError("测点共线，无法做平面插值。")
    matrix=np.ones((n+1,n+1))
    matrix[:-1,:-1]=_covar(xy,xy,p)
    matrix[-1,-1]=0.
    try:
        if np.linalg.cond(matrix)>1e11:
            raise ValueError("克里金方程病态，请核对坐标间距、变程与块金。")
        inverse=np.linalg.solve(matrix,np.eye(n+1))
    except np.linalg.LinAlgError as exc:
        raise ValueError("克里金方程无法求解，请检查测点与变异函数。") from exc
    diagonal=np.diag(inverse)[:-1]
    if np.min(diagonal)<=0:
        raise ValueError("留一验证的预测方差无效。")
    # In a bordered covariance system the Schur complement after deleting
    # point i is 1/Qii, and its withheld residual is (Q z)i/Qii.
    center=values.mean()
    loo=(inverse[:-1,:-1]@(values-center))/diagonal
    withheld_se=np.sqrt(p["sill"]/diagonal)
    estimate=np.empty(len(grid))
    se=np.empty(len(grid))
    for start in range(0,len(grid),512):
        target=grid[start:start+512]
        rhs=np.vstack((_covar(xy,target,p),np.ones((1,len(target)))))
        w=inverse@rhs
        if np.max(abs(w[:-1].sum(axis=0)-1))>1e-6:
            raise ValueError("权重和偏离 1，当前变异函数与测站配置不稳定。")
        variance=1.-np.sum(rhs*w,axis=0)
        if variance.min() < -1e-7:
            raise ValueError("得到无效的负预测方差，请检查空间模型。")
        sl=slice(start,start+len(target))
        estimate[sl]=center+(values-center)@w[:-1]
        se[sl]=np.sqrt(np.maximum(variance,0.)*p["sill"])
        matches=np.nonzero(rhs[:-1]==1.)
        if len(matches[0]):
            estimate[start+matches[1]]=values[matches[0]]
            se[start+matches[1]]=0.
    if not all(np.isfinite(a).all() for a in (estimate,se,loo,withheld_se)):
        raise ValueError("预测出现无效数值，请检查量纲和模型参数。")
    return estimate,se,loo,withheld_se


def run(ctx,p):
    from .research import numeric, string, missing
    if len(p["unit"])>18 or len(p["plane"])>48:
        raise ValueError("观测量单位限 18 字，平面坐标系名称限 48 字。")
    if re.search(r"经度|纬度|longitude|latitude|°|\b(?:lat|lon|lng|4326|4490)\b",
                 " ".join(p[k] for k in ("east","north","plane")),re.I):
        raise ValueError("普通克里金需要等距量纲的平面坐标，请先将经纬度转换为适用的本地投影。")
    for k in ("east","north"):
        unit=re.search(r"(?:_|\(|（|\s)(km|m|cm|mm)[)）]?$",p[k].lower())
        if unit and unit[1]!=p["coordinate_unit"]:
            raise ValueError("坐标单位与列名不符，请先统一单位。")
    groups={}
    known=set()
    allxy=[]
    for index,row in enumerate(ctx.rows,2):
        layer=row.get(p.get("layer"),"全区")
        name=row[p["sample"]]
        if missing(layer) or missing(name):
            raise ValueError(f"第 {index} 行缺少层位或测点编号。")
        layer=string(str(layer),"层位",16)
        name=string(str(name),"测点编号",42)
        if (layer,name) in known:
            raise ValueError(f"{layer} 中的测点编号 {name} 重复。")
        known.add((layer,name))
        x,y,z=(numeric(row[p[k]],f"第 {index} 行 {p[k]}",low=-1e12,high=1e12) for k in ("east","north","quantity"))
        groups.setdefault(layer,[]).append((index,name,x,y,z))
        allxy.append([x,y])
    if len(groups)>4:
        raise ValueError("单版最多比较四层，请按层位筛选。")
    low,high=np.min(allxy,axis=0),np.max(allxy,axis=0)
    span=high-low
    if not allxy or np.min(span)<=0 or max(span)>min(span)*40:
        raise ValueError("测点范围为一维或过于狭长，请检查坐标、单位或分区。")
    nx,ny=np.maximum(np.rint((p["grid"]-1)*span/span.max()).astype(int)+1,3)
    xs,ys=np.linspace(low[0],high[0],nx),np.linspace(low[1],high[1],ny)
    grid=np.stack(np.meshgrid(xs,ys),axis=-1).reshape(-1,2)
    rows,layers,notes=[],[],[]
    unit=p["coordinate_unit"]
    for layer,records in groups.items():
        xy=np.array([[r[2],r[3]] for r in records])
        values=np.array([r[4] for r in records])
        outline=hull(xy)
        mask=inside(outline,grid) if len(outline)>=3 else np.zeros(len(grid),bool)
        try:
            estimates,errors,loo,held=predict(xy,values,grid,p)
        except ValueError as exc:
            raise ValueError(layer+" · "+str(exc)) from exc
        if mask.sum()<3:
            raise ValueError(f"{layer} 凸包内的网格点太少。请增加网格密度或缩小区域。")
        if not mask.all():
            notes.append(f"{layer} 有 {int((~mask).sum())} 个网格点在测点凸包外，"+
                         ("已外推并标明。" if p["extrapolate"] else "已留空。"))
        if np.ptp(values)==0:
            notes.append(layer+" 观测值恒定，模型参数仅来自输入。")
        for (index,name,x,y,z),err,sd in zip(records,loo.tolist(),held.tolist(),strict=True):
            rows.append({"层位":layer,"测点":name,"原表行":index,"东坐标":x,"北坐标":y,
                         "观测值":z,"留一预测":z-err,"观测减预测":err,"标准误差":sd,"标准化残差":err/sd})
        def series(seq):
            return [value if valid or p["extrapolate"] else None for value,valid in zip(seq.tolist(),mask)]
        layers.append(dict(name=layer,points=xy.tolist(),prediction=series(estimates),se=series(errors),
                           inside=mask.tolist(),rmse=float(np.sqrt(np.mean(loo**2))),outline=outline.tolist()))
    grid_info=dict(x=xs.tolist(),y=ys.tolist(),layers=layers,unit=p["unit"],coordinate_unit=unit,extrapolate=p["extrapolate"])
    model={"spherical":"球状","exponential":"指数","gaussian":"高斯"}[p["model"]]
    notes.append("标准误差来自指定的各向同性模型，未包含模型参数估计的不确定度。留一验证移除被预测的测点。")
    return dict(rows=rows,kriging=grid_info,summary=f"{len(layers)} 层 · {len(rows)} 个测点 · {nx} × {ny} 网格",
                warnings=notes,axis=f"{p['plane']}（{unit}），{p['quantity']}（{p['unit']}），普通克里金，{model}半变异函数。"
                     f"变程 {p['range']:g} {unit}，基台 {p['sill']:g}，块金 {p['nugget']:g}，观测点精确插值。")


def height(data,width):
    count=len(data["kriging"]["layers"])
    columns=1 if width<105 else 2
    if columns==1 and count>2:
        raise ValueError("三至四层的比较图请使用双栏宽度。")
    return min(346,max(74,width/columns*.90)*count*2/columns)


def draw(fig,data,cfg):
    from matplotlib.ticker import MaxNLocator
    from matplotlib.patches import Polygon
    info=data["kriging"]
    layers=info["layers"]
    xs,ys=info["x"],info["y"]
    columns=1 if cfg["width"]<105 else 2
    unit=info["coordinate_unit"]
    font=min(cfg["font"],7.5)
    for j,key in enumerate(("prediction","se")):
        valid=[z for layer in layers for z in layer[key] if z is not None]
        low,high=min(valid),max(valid)
        if high-low<1e-11*max(abs(high),1):
            margin=max(.01*abs(high),1e-8)
            low-=margin
            high+=margin
        for i,layer in enumerate(layers):
            ax=fig.add_subplot(len(layers)*2//columns,columns,2*i+j+1)
            matrix=np.array(layer[key],dtype=float).reshape(len(ys),len(xs))
            image=ax.pcolormesh(xs,ys,matrix,cmap="Greys" if cfg["mono"] else ("viridis" if not j else "Blues"),
                                shading="nearest",vmin=low,vmax=high)
            if info["extrapolate"] and not all(layer["inside"]):
                outside=1.-np.asarray(layer["inside"]).reshape(matrix.shape)
                ax.contourf(xs,ys,outside,levels=[.5,1.5],colors="none",hatches=["///"])
            ax.add_patch(Polygon(layer["outline"],fill=False,linewidth=.55,ls="--",color=".35"))
            ax.scatter(*zip(*layer["points"]),color=".15",edgecolor="white",lw=.45,s=10,zorder=3)
            xpad,ypad=(xs[-1]-xs[0])*.025,(ys[-1]-ys[0])*.025
            ax.set(xlim=(xs[0]-xpad,xs[-1]+xpad),ylim=(ys[0]-ypad,ys[-1]+ypad),aspect="equal",
                   xlabel=f"东坐标 ({unit})",ylabel=f"北坐标 ({unit})")
            title="预测标准误差" if j else "预测值"
            ax.set_title(f"{layer['name']} · {title}\n留一 RMSE = {layer['rmse']:.4g}",fontsize=font,parse_math=False)
            ax.xaxis.set_major_locator(MaxNLocator(nbins=4))
            ax.yaxis.set_major_locator(MaxNLocator(nbins=4))
            ax.tick_params(labelsize=font*.86)
            bar=fig.colorbar(image,ax=ax,orientation="horizontal",fraction=.055,pad=.045,aspect=22)
            bar.locator=MaxNLocator(nbins=4)
            bar.update_ticks()
            bar.ax.tick_params(labelsize=font*.87)
            bar.set_label(info["unit"],fontsize=font,parse_math=False)


def files(data):
    info=data["kriging"]
    out=StringIO(newline="")
    writer=csv.writer(out)
    writer.writerow(["层位","东坐标","北坐标","预测值","预测标准误差","区域","坐标单位","观测单位"])
    def clean(s):
        return "'"+s if s.strip().startswith(("=","+","-","@")) else s
    for layer in info["layers"]:
        for j,y in enumerate(info["y"]):
            for i,x in enumerate(info["x"]):
                k=j*len(info["x"])+i
                status="凸包内及边界" if layer["inside"][k] else ("外推" if info["extrapolate"] else "掩膜")
                writer.writerow([clean(layer["name"]),x,y,layer["prediction"][k],layer["se"][k],status,
                                 info["coordinate_unit"],clean(info["unit"])])
    return {"kriging-grid.csv":out.getvalue().encode("utf-8-sig")}
