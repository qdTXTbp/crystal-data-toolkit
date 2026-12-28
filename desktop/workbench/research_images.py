"""Explicit pairings and calibrated annotation layers on archived observations."""
from __future__ import annotations

import base64
import io
import json
import math
import numpy as np

from . import microscopy
from .research_plot import wrap, colors


def methods():
    from .research import Method, field
    identification = (
        field("sample","样品编号列",aliases=("编号","样品编号","sample","id")),
        field("point","测点列",aliases=("测点","point"),optional=True),
    )
    measurements = tuple(
        field(k+v, name+u, aliases=(name+u,), group=name+"测量值")
        for k,name in [("a_","仪器"), ("b_","视觉")] for v,u in [("L","L*"),("a","a*"),("b","b*")])
    annotations = (
        field("scale","标定值（μm/像素）","number",optional=True,low=1e-9,high=1e9,
              help="使用原始图像的标定值。留空只显示像素，不推算物理长度。"),
        field("layers","标注图层","shapes",[],group="绘图"),
    )
    return {
        "pearl_images": Method("珍珠多模态影像表",(8,),identification+(
            field("position","生长位置列",aliases=("生长位置","位置","position")),
            dict(field("pairs","配对影像","images",[],group="X 射线与微米 CT"),slots={"xray":"X 射线","ct":"微米 CT"})),
            pair_pearl,draw_pearl,"按样品编号关联已导入的照片，缺图单独标示。",template=False,
            extra=lambda db,a: pair_fields(db,a,12),height=lambda d,w: min(350, 14+len(d["rows"])*min(36,w*.27))),
        "lab_pairs": Method("CIELAB 颜色与样照",(27,),identification+measurements+(
            field("illuminant","测色光源","text",group="测量条件",help="两组颜色必须使用相同的白点和观察条件。"),
            field("observer","标准观察者","choice",choices={"2":"CIE 1931 · 2°","10":"CIE 1964 · 10°"},group="测量条件"),
            field("matched","已核对两组白点与观察条件","bool",False,group="测量条件"),
            dict(field("pairs","样照","images",[],group="按样品与测点配对"),slots={"photo":"样照"})),
            pair_color,draw_lab,"核对两组实测的 L*、a*、b*。样照仅用于外观对照。",template=False,extra=pair_fields,
            height=lambda d,w:min(348, max(72,w*.62)+40+math.ceil(len(d["rows"])/max(2,int(w/34)))*28)),
        "habit_sketch": Method("晶习与聚晶素描",(92,),annotations,annotate(False),draw_annotation,
            "在观察底图上依次点选轮廓、孔洞、薄片和附生晶体。可移动顶点和调整图层顺序。",
            kind="gem",template=False,extra=annotation_fields,height=annotation_height,attachments=layers_file),
        "micro_insets": Method("跨尺度显微示意图",(96,),annotations,annotate(True),draw_annotation,
            "可直接标出测点和箭头，或框选局部添加条带、晶面与 c 轴。整图和局部共用原图坐标。",
            kind="gem",template=False,extra=annotation_fields,height=annotation_height,attachments=layers_file),
    }


def pair_fields(store, asset, limit=24):
    from .research import table
    _, rows = table(asset)
    if len(rows)>limit:
        raise ValueError(f"影像对照单版最多 {limit} 个样品或测点，请先选出本版记录。")
    choices = []
    with store.connect() as db:
        for row in db.execute("SELECT id, name, content FROM assets WHERE project=? AND kind='gem' ORDER BY rowid",
                              (asset["project"],)):
            content = json.loads(row["content"])
            if content.get("photo"):
                choices.append(dict(id=row["id"],name=content.get("photo_name") or row["name"],
                                    sample=content.get("fields",{}).get("样品编号"),
                                    point=content.get("fields",{}).get("测点"),
                                    modality=content.get("fields",{}).get("影像类别"),
                                    digest=content.get("photo_sha256")))
    return dict(records=rows,photos=choices)


def _image(asset, size=None):
    # Read the original only once. The retained drawing never passes through
    # the JPEG editor thumbnail, even when the selection spans only a few px.
    return microscopy.photo(asset, full=True, lossless=True, maximum=size)


def _id(row, p):
    from .research import string, missing
    key = [row[p["sample"]]]+([row[p["point"]]] if p.get("point") else [])
    if any(missing(x) for x in key):
        raise ValueError("样品编号和已选测点不得缺失。")
    return tuple(string(str(x),"样品或测点编号",32) for x in key)


def _paired(ctx, p, slots):
    unique = {}
    for row in ctx.rows:
        k = _id(row,p)
        if k in unique:
            raise ValueError(f"编号与测点重复 {' · '.join(k)}，请补充测点或区分重复测量。")
        unique[k] = row
    if len(unique)>24 or len(p["pairs"])>len(unique)*len(slots):
        raise ValueError("请分组制作影像对照，每版最多 24 行。")
    claimed, images, warnings = set(), {}, []
    image_size = 0
    for pair in p["pairs"]:
        if (not isinstance(pair,dict) or set(pair)!={"key","slot","asset"} or
                not isinstance(pair["key"],list) or not all(isinstance(x,str) for x in pair["key"])
                or not isinstance(pair["slot"],str) or pair["slot"] not in slots):
            raise ValueError("影像关联字段不完整，请重新配对。")
        position = (tuple(pair["key"]),pair["slot"])
        if position[0] not in unique or position in images:
            raise ValueError("影像存在重复关联或编号已变化，请检查样品编号和测点。")
        asset=ctx.source(pair["asset"],"gem")
        raw=json.loads(asset["content"])
        sample=(raw["fields"].get("样品编号") or "").strip()
        point=(raw["fields"].get("测点") or "").strip()
        modality = raw["fields"].get("影像类别")
        if modality and modality != slots[pair["slot"]]:
            raise ValueError(f"归档影像为{modality}，请检查 {slots[pair['slot']]} 列。")
        if sample and sample != position[0][0]:
            raise ValueError(f"照片样品编号 {sample} 与 {' · '.join(position[0])} 不符。")
        if len(position[0])==2 and point and point!=position[0][1]:
            raise ValueError(f"照片测点 {point} 与 {' · '.join(position[0])} 不符。")
        view=_image(asset,1600)
        if view["photo_sha256"] in claimed:
            raise ValueError("同一张照片不能重复匹配给不同样品、测点或成像方式。")
        image_size += len(view["image"])
        if image_size > 48_000_000:
            raise ValueError("本版图片过多，请拆分后排版。")
        claimed.add(view["photo_sha256"])
        view.update(filename=raw.get("photo_name") or asset["name"],asset=asset["id"])
        images[position]=view
    if not images:
        raise ValueError("请先向当前样品导入照片，并按编号至少关联一张。")
    panels=[]
    for key,row in unique.items():
        label=" · ".join(key)
        group={"id":label}
        for slot,name in slots.items():
            image=images.get((key,slot))
            group[slot]=image
            if not image:
                warnings.append(label+" 缺少"+name+"，已留空。")
        panels.append(group)
    return panels, warnings


def pair_pearl(ctx,p):
    if len(ctx.rows)>12:
        raise ValueError("珍珠影像表单版最多 12 行，请按样品分版。")
    panels,notes=_paired(ctx,p,{"xray":"X 射线","ct":"微米 CT"})
    rows=[]
    for panel,line in zip(panels,ctx.rows,strict=True):
        position=str(line[p["position"]] or "").strip() or "未记录"
        if len(position)>42:
            raise ValueError("生长位置说明过长，请在表中保留位置短名。")
        row={"编号与测点":panel["id"],"生长位置":position}
        for k,name in (("xray","X 射线"),("ct","微米 CT")):
            image=panel[k]
            row[name]=image["filename"] if image else "缺图"
            row[f"{name} SHA-256"]=image["photo_sha256"] if image else None
        rows.append(row)
    return dict(rows=rows,image_pairs=panels,summary=f"{len(rows)} 条珍珠观察 · 缺图 {len(notes)} 张",
                warnings=notes,axis="按编号与测点逐项确认。影像按各自原始比例显示，未统一放大倍数。")


def pair_color(ctx,p):
    from .research import numeric
    if p["matched"] is not True:
        raise ValueError("请核对两组色值的光源、白点和观察条件。")
    panels,notes=_paired(ctx,p,{"photo":"样照"})
    rows=[]
    for panel,line in zip(panels,ctx.rows,strict=True):
        row={"编号与测点":panel["id"]}
        for k,name in (("a_","仪器"),("b_","视觉")):
            for component in "Lab":
                label=name+component+"*"
                row[label]=numeric(line[p[k+component]],label,low=0 if component=="L" else -500,high=100 if component=="L" else 500)
        row["ΔE*ab"]=math.dist([row["仪器"+c+"*"] for c in "Lab"],[row["视觉"+c+"*"] for c in "Lab"])
        row["样照"]=panel["photo"]["filename"] if panel["photo"] else "缺图"
        row["样照 SHA-256"]=panel["photo"]["photo_sha256"] if panel["photo"] else None
        rows.append(row)
    notes.append("照片仅展示外观，不读取照片像素作为测色结果。")
    return dict(rows=rows,image_pairs=panels,warnings=notes,
                axis=f"CIELAB · {p['illuminant']} · {p['observer']}° · ΔE*ab (CIE 1976)",
                summary=f"{len(rows)} 对实测值 · 平均 ΔE*ab {np.mean([r['ΔE*ab'] for r in rows]):.3f}")


def _show(ax, image, cfg):
    from PIL import Image
    if image is None:
        ax.text(.5,.5,"缺图",ha="center",va="center",transform=ax.transAxes,color=".45")
    else:
        with Image.open(io.BytesIO(base64.b64decode(image["image"]))) as im:
            ax.imshow(np.array(im.convert("L" if cfg["mono"] else "RGB")),cmap="gray",vmin=0,vmax=255)
    ax.set_axis_off()


def draw_pearl(fig,data,cfg):
    rows=data["rows"]
    if cfg["width"]<108 and any(len(wrap(r["生长位置"],4).splitlines())>5 or len(r["编号与测点"])>12 for r in rows):
        raise ValueError("编号或生长位置过长。请切换至双栏或精简位置短名。")
    grid=fig.add_gridspec(len(rows)+1,4,width_ratios=[1,1,1.55,1.55],
                          height_ratios=[.35]+[1]*len(rows),hspace=.015,wspace=.01)
    for col,label in enumerate(("编号 / 测点","生长位置","X 射线","微米 CT")):
        ax=fig.add_subplot(grid[0,col])
        ax.text(.5,.5,label,ha="center",va="center",fontsize=max(6,min(cfg["font"],cfg["width"]*.078)))
        ax.set_axis_off()
    for i,(panel,row) in enumerate(zip(data["image_pairs"],rows,strict=True),1):
        for col,name in enumerate(("编号与测点","生长位置","xray","ct")):
            ax=fig.add_subplot(grid[i,col])
            if col>=2:
                _show(ax,panel[name],cfg)
            else:
                ax.text(.5,.5,wrap(row[name],max(4,int(cfg["width"]/15))),ha="center",va="center",
                        fontsize=max(6,min(cfg["font"],cfg["width"]*.085)),parse_math=False)
                ax.set_axis_off()


def draw_lab(fig,data,cfg):
    rows=data["rows"]
    cols=max(2,int(cfg["width"]/34))
    count=math.ceil(len(rows)/cols)
    if count>8 or any(len(r["编号与测点"])>22 for r in rows):
        raise ValueError("样品或长编号较多，请改用双栏或分批制图。")
    outer=fig.add_gridspec(2+count,cols,height_ratios=[3,1.25]+[1]*count)
    ax=fig.add_subplot(outer[0,:])
    bright=fig.add_subplot(outer[1,:])
    for i,r in enumerate(rows):
        ax.plot([r["仪器a*"],r["视觉a*"]],[r["仪器b*"],r["视觉b*"]],color=".62",lw=.55)
        ax.annotate(str(i+1),(r["仪器a*"],r["仪器b*"]),xytext=(3,4),textcoords="offset points",fontsize=7)
    for i,(method,sym) in enumerate((("仪器","o"),("视觉","^"))):
        ax.scatter([r[method+"a*"] for r in rows],[r[method+"b*"] for r in rows],
                   color=colors(i,cfg),marker=sym,label=method)
        bright.scatter(range(1,len(rows)+1),[r[method+"L*"] for r in rows],color=colors(i,cfg),marker=sym,s=14)
    ax.set(xlabel="a*",ylabel="b*")
    ax.margins(.18)
    if cfg["legend"]:
        ax.legend(frameon=False,ncol=2,loc="lower center",bbox_to_anchor=(.5,1))
    bright.set(xticks=list(range(1,len(rows)+1)),ylabel="L*")
    for i,panel in enumerate(data["image_pairs"]):
        tile=fig.add_subplot(outer[2+i//cols,i%cols])
        _show(tile,panel["photo"],cfg)
        tile.set_title(wrap(f"{i+1}  "+panel["id"],14),fontsize=min(cfg["font"],7),parse_math=False)


_TYPES = {"outline":"轮廓", "hole":"孔洞", "plate":"薄片", "attached":"附生晶体",
          "band":"条带", "axis":"晶向", "pointer":"指示箭头", "spot":"测点", "face":"晶面", "frame":"取景框"}
_POLYGONS = {"outline","hole","plate","attached"}


def annotation_fields(store,asset):
    return {"photo":microscopy.photo(asset,full=False)}


def _inside(hole, outer):
    """All vertices inside and no edge crossing, including concave outlines."""
    from matplotlib.path import Path
    path = Path([*outer,outer[0]],closed=True)
    ring = Path([*hole,hole[0]],closed=True)
    return all(path.contains_points(hole)) and not path.intersects_path(ring,filled=False)


def annotate(insets):
    def run(ctx,params):
        view=_image(ctx.asset)
        w,h=view["width"],view["height"]
        annotations, rows=[],[]
        if not 1<=len(params["layers"])<=96:
            raise ValueError("请先绘制标注，单幅最多 96 个图层。")
        for index,raw in enumerate(params["layers"],1):
            if (not isinstance(raw,dict) or set(raw)-{"type","points","label"} or not isinstance(raw.get("type"),str)
                    or raw["type"] not in _TYPES):
                raise ValueError("未知的显微标注类型。")
            kind=raw["type"]
            label=raw.get("label","")
            if not isinstance(label,str) or len(label)>18 or any(ord(x)<32 for x in label):
                raise ValueError("短标注应为 18 字以内的单行文字。")
            if kind=="axis" and not label.strip():
                label="c"
            if kind == "spot":
                vertices = raw.get("points")
                if (not isinstance(vertices,list) or len(vertices) != 1 or not isinstance(vertices[0], list)
                        or len(vertices[0]) != 2):
                    raise ValueError("请只选择一个测点中心。")
                points = [[microscopy.finite(v,0,limit,"测点坐标") for v,limit in zip(vertices[0],(w,h))]]
            else:
                measure = "area" if kind in _POLYGONS else "length"
                points=microscopy.vertices(raw.get("points"),w,h,measure)
                microscopy.geometry(measure,points)
            if kind=="hole" and not any(a["type"]=="outline" and _inside(points,a["points"]) for a in annotations):
                raise ValueError(f"第 {index} 层孔洞必须完全位于已绘制的晶体轮廓内部。")
            if kind=="frame" and min(abs(x-y) for x,y in zip(*points))<3:
                raise ValueError("取景框的宽和高均须至少 3 像素。")
            annotations.append(dict(type=kind,points=points,label=label))
            rows.append({"图层":index,"类型":_TYPES[kind],"标注":label,
                         "顶点数":len(points),"像素坐标":json.dumps(points,separators=(",",":"))})
        frames=[a for a in annotations if a["type"]=="frame"]
        if len(frames)>4:
            raise ValueError("同一版最多四幅局部，请精简取景框或分版。")
        if insets and not frames and not any(a["type"] in ("spot","pointer") for a in annotations):
            raise ValueError("请添加测点、指示箭头，或在整体图上点选两个对角建立局部取景框。")
        if not insets and not any(x["type"]=="outline" for x in annotations):
            raise ValueError("请先点选至少三个顶点，完成一条晶体轮廓。")
        unit=params.get("scale")
        notes=[] if unit else ["未提供物理标定，各图使用原始像素刻度。"]
        if any(a["type"] == "spot" for a in annotations):
            notes.append("圆圈仅表示测点中心，不能据此推断实际束斑直径。")
        return dict(rows=rows,summary=f"观察示意 · {len(rows)} 个图层 · {len(frames)} 幅局部",
                    axis=(f"1 px = {unit:g} μm，标定来自用户输入。" if unit else "原图像素坐标，原点位于左上。"),
                    sketch=dict(source=view, layers=annotations,scale=unit,insets=insets),warnings=notes)
    return run


def annotation_height(data,width):
    sketch=data["sketch"]
    count=sum(a["type"]=="frame" for a in sketch["layers"])+(not sketch["insets"])
    cols=2 if width>=120 and count else 1
    return min(344,max(72,width/cols*.82+12)*math.ceil((count+1)/cols))


def layers_file(data):
    view=data["sketch"]
    item={k:v for k,v in view.items() if k!="source"}
    item.update({k:view["source"][k] for k in ("photo_sha256","width","height")})
    item["units"]="px; origin top-left; x right; y down"
    return {"annotation-layers.json":json.dumps(item,ensure_ascii=False,allow_nan=False,indent=2).encode()}


def draw_annotation(fig,data,cfg):
    from matplotlib.patches import Polygon,Rectangle
    from .annotation_layout import place_image_labels
    from PIL import Image
    info=data["sketch"]
    source=info["source"]
    w,h=source["width"],source["height"]
    with Image.open(io.BytesIO(base64.b64decode(source["image"]))) as im:
        pixels=im.convert("L" if cfg["mono"] else "RGB")
    layers=info["layers"]
    frames=[a for a in layers if a["type"]=="frame"]
    panels=[("整体",(0,0,w,h),True)]
    if not info["insets"]:
        panels.append(("晶习素描",(0,0,w,h),False))
    for i,f in enumerate(frames):
        (x,y),(u,v)=f["points"]
        panels.append((f["label"] or f"局部 {i+1}",(min(x,u),min(y,v),max(x,u),max(y,v)),info["insets"]))
    cols=2 if cfg["width"]>=120 and len(panels)>1 else 1
    if len(panels)>4 and cols==1:
        raise ValueError("局部图较多，请选用双栏版宽。")
    for j,(label,box,background) in enumerate(panels):
        ax=fig.add_subplot(math.ceil(len(panels)/cols),cols,j+1)
        x0,y0,x1,y1=box
        if background:
            # Crop from the full-resolution source in oriented pixel-edge
            # coordinates. Keep fractional viewport bounds to align vectors.
            sx, sy = pixels.width / w, pixels.height / h
            l, t = math.floor(x0*sx), math.floor(y0*sy)
            r, b = math.ceil(x1*sx), math.ceil(y1*sy)
            tile = pixels.crop((l,t,r,b))
            ax.imshow(np.asarray(tile),extent=(l/sx,r/sx,b/sy,t/sy),cmap="gray",vmin=0,vmax=255)
        dx,dy=x1-x0,y1-y0
        # Preserve pixel aspect and the exact crop for calibrated layers.
        ax.set(xlim=(x0,x1),ylim=(y1,y0),aspect="equal",xticks=[],yticks=[])
        labels=[]
        ax.set_title(wrap(f"({chr(65+j)}) {label} · 观察示意",20),fontsize=cfg["font"],parse_math=False)
        frame=0
        for n,a in enumerate(layers,2):
            kind=a["type"]
            p=a["points"]
            text=a["label"]
            x,y=p[0]
            tone=colors({"outline":0,"hole":0,"band":1,"plate":2,"attached":3,"axis":4,"pointer":6,"spot":7,"face":5,"frame":1}[kind],cfg)
            if kind=="frame":
                if j:
                    continue
                frame+=1
                x,y=min(x,p[1][0]),min(y,p[1][1])
                ax.add_patch(Rectangle((x,y),abs(p[1][0]-p[0][0]),abs(p[1][1]-p[0][1]),
                             color=tone,fill=False,linewidth=1.1,zorder=n))
                text=text or f"局部 {frame}"
            elif kind in _POLYGONS:
                ax.add_patch(Polygon(p,closed=True,edgecolor=tone,linewidth=.8,fill=not background,
                    facecolor="white" if kind=="hole" else (*_rgb(tone),.18),
                    hatch="///" if kind=="plate" else (".." if kind=="attached" else None),zorder=n))
            elif kind=="spot":
                for lw,c in ((2.25, "black"), (1.15, "white")):
                    ax.plot(x,y,marker="o",mfc="none",mec=c,mew=lw,ms=7,zorder=n)
            elif kind in ("axis","pointer"):
                arrow=ax.annotate("",p[1],p[0],arrowprops=dict(arrowstyle="-|>",lw=1.25,color=tone),
                                  annotation_clip=False,zorder=n,clip_on=True)
                arrow.arrow_patch.set_clip_path(ax.patch)
                x,y=p[1]
            else:
                ax.plot(*zip(*p),color=tone,linestyle="--" if kind=="face" else "-",lw=1.2,zorder=n)
            if text and x0<=x<=x1 and y0<=y<=y1:
                caption=ax.annotate(wrap(text,10),(x,y),xytext=(0,0),textcoords="offset points",
                    ha="left",va="bottom",annotation_clip=False,
                    bbox=dict(fc="white",alpha=.9,ec="none",pad=.7),fontsize=max(6,cfg["font"]*.86),
                    color="black",parse_math=False,clip_on=True)
                labels.append((caption,kind))
        scale=info["scale"] or 1.
        target=.25*dx*scale
        factor=10.**math.floor(math.log10(target))
        length=max(k*factor for k in (1,2,5) if k*factor<=target*(1+1e-12))
        x,y=x0+.06*dx,y1-.06*dy
        for line_width,color in ((3.5,"white"),(1.75,"black")):
            ax.plot([x,x+length/scale],[y,y],lw=line_width,solid_capstyle="butt",color=color,zorder=150)
        scale_label=ax.annotate(f"{length:g} "+("μm" if info["scale"] else "px"),(x,y),xytext=(0,3),textcoords="offset points",
                    va="bottom",fontsize=max(6,cfg["font"]*.85),bbox=dict(fc="white",alpha=.86,ec="none",pad=.5),zorder=151)
        place_image_labels(ax, labels, scale_label, length/scale)


def _rgb(value):
    from matplotlib.colors import to_rgb
    return to_rgb(value)
