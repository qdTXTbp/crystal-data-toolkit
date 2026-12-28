"""Geoscience publication methods. All coordinate operations are offline."""
from __future__ import annotations

import math
import re

import numpy as np

from . import geostatistics, rock_fields
from .research_plot import colors, wrap


def methods():
    from .research import Method, field
    sample = field("sample","采样点编号",aliases=("编号","采样点","采样编号","样品编号","id","sample"))
    return {
        "sample_map": Method("采样位置图",(15,),(
            sample,
            field("east","经度或东坐标列",aliases=("经度","lon","longitude","x_3857")),
            field("north","纬度或北坐标列",aliases=("纬度","lat","latitude","y_3857")),
            field("input_crs","原始坐标系","choice",choices={
                "4326":"WGS 84 · 经度、纬度 (°)","3857":"Web Mercator · 东、北 (m)"}),
            field("output_crs","制图坐标系","choice","3857",choices={
                "4326":"WGS 84 · 经纬网 (°)","3857":"Web Mercator (m)"}),
            field("group","分组或层位列",optional=True,aliases=("层位","group","分组")),
            field("keep","仅显示指定组","text",optional=True,help="留空保留全部。同位置的测点合并标号，保留每条记录。"),
            dict(field("base","离线底图表","source",optional=True,group="底图",
                       help="与采样表同一项目。表头依次为 地物、序号、经度、纬度。使用 WGS 84 十进制度。"),kind="table"),
            field("credit","底图来源与使用许可","text",optional=True,group="底图",
                  help="使用自备底图时必填。例如「实习区示意 · 自绘」。"),
            field("label","测点标注","choice","id",choices={"id":"编号","index":"顺序号","none":"隐藏标注"},group="版面"),
            field("dx","标注水平偏移列 (pt)",optional=True,group="版面"),
            field("dy","标注垂直偏移列 (pt)",optional=True,group="版面")
        ),map_data,draw_map,"先确认坐标系。可叠加地物折线或地名，底图和采样点各自按坐标换算。",template=False,
            height=lambda d,w:max(93,w*.87)+12),
        "kriging": Method("分层普通克里金插值",(116,),(
            sample,
            field("east","东坐标列",aliases=("e_m","东坐标","x","easting")),
            field("north","北坐标列",aliases=("n_m","北坐标","y","northing")),
            field("layer","层位列",aliases=("层位","layer","深度","分层"),optional=True),
            field("quantity","观测量列",aliases=("浓度_ppm","浓度","浓度 (ppm)","value")),
            field("unit","观测量单位","text",help="各层使用同一单位。变程按坐标单位，基台值与块金值按观测量单位的平方。"),
            field("plane","平面坐标系名称","text",help="例如「局部独立坐标」或已投影坐标系的 EPSG 编号。"),
            field("coordinate_unit","平面坐标单位","choice",choices={"m":"m","km":"km","cm":"cm","mm":"mm"}),
            field("model","半变异函数","choice","spherical",choices={
                "spherical":"球状","exponential":"指数","gaussian":"高斯"},group="空间结构"),
            field("range","变程","number",low=1e-10,high=1e12,group="空间结构"),
            field("sill","基台值（含块金）","number",low=1e-20,high=1e20,group="空间结构"),
            field("nugget","块金值","number",0,low=0,high=1e20,group="空间结构"),
            field("grid","长边网格点数","integer",51,low=5,high=151,group="网格"),
            field("extrapolate","允许在各层凸包外预测","bool",False,group="网格",
                  help="默认留空。选中后斜线标明外推区。每个观测点另作留一验证。"),
        ),geostatistics.run,geostatistics.draw,"使用平面直角坐标。各层独立求解，按同一色标比较预测、标准误差和留一残差。",
            height=geostatistics.height,attachments=geostatistics.files,manual=True),
        "tas": Method("全碱–硅岩石分类图",(174,),(
            field("sample","样品编号",aliases=("编号","样品编号","sample","id")),
            field("si","SiO₂ 质量分数 (%)",aliases=("SiO2","SiO₂","SiO2_wt%")),
            field("na","Na₂O 质量分数 (%)",aliases=("Na2O","Na₂O","Na2O_wt%")),
            field("k","K₂O 质量分数 (%)",aliases=("K2O","K₂O","K2O_wt%")),
            field("rock","岩类与方案","choice",choices={"intrusive":"侵入岩 · Middlemost (1994)",
                                                        "volcanic":"火山岩 · Middlemost (1994)"}),
            field("basis","归一化方法","choice",choices={
                "dry":"已换算为无水基准 (wt%)","total":"按无水主量氧化物合计换算"}),
            field("total","无水主量氧化物合计列 (%)",optional=True,
                  help="合计须包含 SiO₂、Na₂O、K₂O 及其他全部无水主量氧化物。不能只用这三项闭合。"),
            field("labels","标出样品顺序号","bool",True,group="版面"),
        ),rock_fields.run,rock_fields.draw,"区界点和图外样品单列。图区仅供化学分类参考，岩石定名须结合矿物组成和产状。",
            height=rock_fields.height, attachments=rock_fields.files),
    }


_A = 6378137.
_MAX_LAT = math.degrees(math.atan(math.sinh(math.pi)))


def transform(east,north,src,dst):
    from .research import numeric
    x,y=numeric(east,"经度或东坐标"),numeric(north,"纬度或北坐标")
    if src not in ("4326","3857") or dst not in ("4326","3857"):
        raise ValueError("不支持该坐标系，请先核对原始坐标。")
    if src=="4326":
        if abs(x)>180 or abs(y)>90:
            raise ValueError("经度须在 ±180°、纬度须在 ±90° 内。请检查列顺序。")
        lon,lat=x,y
    else:
        if max(abs(x),abs(y))>math.pi*_A+1e-7:
            raise ValueError("超出 Web Mercator 可用范围。")
        lon,lat=math.degrees(x/_A),math.degrees(math.atan(math.sinh(y/_A)))
    if src==dst:
        return x,y
    if dst=="4326":
        return lon,lat
    if abs(lat)>_MAX_LAT:
        raise ValueError("纬度超过 Web Mercator 图幅上限，请使用经纬网。")
    return _A*math.radians(lon),_A*math.asinh(math.tan(math.radians(lat)))


def _basemap(ctx,params):
    from .research import table, string, numeric
    if "base" not in params:
        if params.get("credit"):
            raise ValueError("填写了来源但未选择底图，请关联对应的离线表。")
        return []
    if not params.get("credit"):
        raise ValueError("请填写底图来源和使用许可，随图保存。")
    if len(params["credit"])>68:
        raise ValueError("底图来源请简写到 68 字以内。")
    base=ctx.source(params["base"],"table")
    head,rows=table(base)
    allowed = (["地物","序号","经度","纬度"], ["feature","sequence","longitude","latitude"])
    if [h.casefold() for h in head] not in allowed or len(rows)>50000:
        raise ValueError("底图表应为「地物、序号、经度、纬度」四列，最多 5 万行。")
    feature,sequence,longitude,latitude=head
    lines={}
    for row in rows:
        key=string(str(row[feature] or ""),"地物名",24)
        index=numeric(row[sequence],"底图序号",low=0)
        line=lines.setdefault(key,{})
        if not index.is_integer() or index in line:
            raise ValueError(f"地物 {key} 的序号必须是唯一非负整数。")
        line[index]=transform(row[longitude],row[latitude],"4326",params["output_crs"])
    if len(lines)>100:
        raise ValueError("单版地物多于 100 组，请按区域拆分底图。")
    return [dict(name=name,xy=[line[k] for k in sorted(line)]) for name,line in lines.items()]


def map_data(ctx,p):
    from .research import numeric, string, missing
    if p.get("keep") and not p.get("group"):
        raise ValueError("指定保留组别时还需选择分组列。")
    if p["input_crs"]=="3857" and any(re.search("经度|纬度|longitude|latitude|°",p[k],re.I) for k in ("east","north")):
        raise ValueError("米制坐标与所选经纬度列不符。")
    target=p["output_crs"]
    unit="°" if target=="4326" else "m"
    features=_basemap(ctx,p)
    stations,rows,ids,notes={},[],set(),[]
    for i,r in enumerate(ctx.rows,2):
        group=string(str(r[p["group"]] or ""),"组别",32) if p.get("group") else "采样点"
        if p.get("keep") and group!=p["keep"]:
            continue
        identifier=r[p["sample"]]
        if missing(identifier):
            raise ValueError(f"第 {i} 行缺少采样点编号。")
        sample=string(str(identifier),"采样点编号",42)
        if (sample,group) in ids:
            raise ValueError(f"组内采样点编号重复（{sample}）。请明确测点或分组。")
        ids.add((sample,group))
        xy=transform(r[p["east"]],r[p["north"]],p["input_crs"],target)
        shift=tuple(numeric(r[p[k]],"标注偏移",optional=True,low=-80,high=80) or 0. if k in p else 0. for k in ("dx","dy"))
        s=stations.setdefault(xy,dict(xy=xy,ids=[],number=len(stations)+1,shift=shift))
        if s["shift"]!=shift:
            raise ValueError("同坐标点请使用相同的标注偏移量。")
        s["ids"].append(sample)
        rows.append({"图号":s["number"],"原表行":i,"采样点":sample,"组别":group,"原横坐标":r[p["east"]],
                     "原纵坐标":r[p["north"]],f"东坐标 ({unit})":xy[0],f"北坐标 ({unit})":xy[1]})
    if not stations or len(stations)>2500:
        raise ValueError("当前筛选应包含 1 至 2500 处采样位置。")
    if len(stations)!=len(rows):
        notes.append("同一坐标的测点共用图号，记录逐条见表。")
    if len(stations)>90 and p["label"]!="none":
        raise ValueError("超过 90 处位置，请隐藏标注或选择单个分组。")
    if any(len(" / ".join(s["ids"]))>20 for s in stations.values()) and p["label"]=="id":
        raise ValueError("测点编号较长，请改用顺序号。")
    positions=[*stations,*(xy for f in features for xy in f["xy"])]
    a=np.ptp(np.array(positions),axis=0)[0]
    if a>(180 if unit=="°" else math.pi*_A):
        raise ValueError("图幅跨越 180° 或横跨范围过大，请按区域分组。")
    if target=="3857":
        notes.append("Web Mercator 坐标用于定位，图上长度受纬度影响。")
    else:
        notes.append("经纬网以度为单位，平面图距不能代替实地距离。")
    credit=p.get("credit") or "无底图 · 采样坐标"
    info=dict(features=features,stations=list(stations.values()),unit=unit,crs=target,credit=credit,label=p["label"])
    return dict(rows=rows,location_map=info,warnings=notes,
                summary=f"{len(rows)} 个测点 · {len(stations)} 处位置 · EPSG:{target}",
                axis=f"原始坐标 EPSG:{p['input_crs']}，制图 EPSG:{target}（{unit}）。{credit}")


def _label_positions(fig,ax,labels,points,font):
    """Resolve labels in actual physical points. Never move data positions."""
    from matplotlib.transforms import Bbox
    fig.canvas.draw()
    bounds=ax.get_window_extent()
    units=fig.dpi/72
    occupied=[Bbox.from_bounds(x-3*units,y-3*units,6*units,6*units) for x,y in ax.transData.transform(points)]
    renderer=fig.canvas.get_renderer()
    for xy,text,offset,is_site in labels:
        x,y=ax.transData.transform(xy)
        candidates=[(0,0)] if offset!=(0.,0.) else [
            (u*r,v*r) for r in (5,12,20,29,39,53) for u,v in
            ((1,1),(-1,1),(1,-1),(-1,-1),(0,1),(0,-1),(1,0),(-1,0))]
        for u,v in candidates:
            u+=offset[0]
            v+=offset[1]
            align="left" if u>0 else "right" if u<0 else "center"
            va="bottom" if v>0 else "top" if v<0 else "center"
            item=ax.annotate(text,xy,xytext=(u,v),textcoords="offset points",fontsize=font,
                             bbox=dict(boxstyle="round,pad=.06",fc="white",ec="none",alpha=.88),
                             ha=align,va=va,parse_math=False,color="#15243e" if is_site else ".33",zorder=4)
            box=item.get_window_extent(renderer).padded(units)
            if (bounds.contains(*box.p0) and bounds.contains(*box.p1) and
                    not any(rect.overlaps(box) for rect in occupied)):
                occupied.append(box)
                if max(abs(u),abs(v))>=12:
                    ax.annotate("",xy,xytext=(u,v),textcoords="offset points",
                                arrowprops=dict(arrowstyle="-",color=".42",lw=.45,shrinkB=2),zorder=2)
                break
            item.remove()
        else:
            raise ValueError(f"标注「{text}」与邻点重叠。请改用顺序号、调整偏移或增大版宽。")


def draw_map(fig,data,cfg):
    from matplotlib.ticker import MaxNLocator, ScalarFormatter
    info=data["location_map"]
    ax=fig.add_subplot()
    labels=[]
    font=min(cfg["font"],7.5) if cfg["width"]<110 else cfg["font"]
    for f in info["features"]:
        coords=f["xy"]
        ax.plot(*zip(*coords),color=".55" if cfg["mono"] else "#5b8baa",lw=1.,
                marker="s" if len(coords)==1 else None,ms=3,zorder=1)
        labels.append((coords[len(coords)//2],wrap(f["name"],9),(0.,0.),False))
    points=[]
    for s in info["stations"]:
        points.append(s["xy"])
        if info["label"]!="none":
            label=str(s["number"]) if info["label"]=="index" else " / ".join(s["ids"])
            labels.append((s["xy"],wrap(label,11),tuple(s["shift"]),True))
    ax.scatter(*zip(*points),color=colors(0,cfg),s=17,edgecolors="white",lw=.45,zorder=3)
    extent=np.array(points+[xy for f in info["features"] for xy in f["xy"]])
    avg=extent.min(axis=0)+np.ptp(extent,axis=0)*.5
    radius=max(np.ptp(extent,axis=0))*.69 or (.001 if info["unit"]=="°" else 100.)
    ax.set(xlim=(avg[0]-radius,avg[0]+radius),ylim=(avg[1]-radius,avg[1]+radius),aspect="equal")
    for axis in (ax.xaxis,ax.yaxis):
        axis.set_major_locator(MaxNLocator(nbins=3 if cfg["width"]<=120 else 5))
        axis.set_major_formatter(ScalarFormatter(useOffset=False))
        axis.set_tick_params(labelsize=font*.92)
    ax.grid(alpha=.25,linewidth=.55)
    ax.set_title(wrap(f"EPSG:{info['crs']} · {info['credit']}",max(20,int(cfg["width"]*.28))),fontsize=font,parse_math=False)
    if info["crs"]=="4326":
        ax.set(xlabel="经度 (°)",ylabel="纬度 (°)")
    else:
        ax.set(xlabel="东坐标 (m)",ylabel="北坐标 (m)")
    if labels:
        _label_positions(fig,ax,labels,points,font)
