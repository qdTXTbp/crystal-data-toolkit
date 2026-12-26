"""Planar microscopy on immutable gem observations. Pixel coordinates use oriented image edges."""
import base64
from datetime import datetime
from hashlib import sha256
from io import BytesIO
import json
import math

from PIL import Image, ImageOps

from .store import input_record, name

OP = "microscopy"
LABELS = {"length": "长度", "angle": "夹角", "area": "投影面积"}


def photo(asset, *, full=False):
    if asset["kind"] != "gem":
        raise ValueError("请选择有照片的宝石观察记录。")
    input_record(asset)
    return _display(json.loads(asset["content"]), full=full)


def inspect_photo(path):
    """Read before choosing a sample. Keep the input and its metadata local."""
    from .gemology import snapshot
    source = json.loads(snapshot({}, path))
    return dict(_display(source, full=False), photo_name=source["photo_name"])


def document(asset, expected):
    if asset["kind"] != "gem" or asset["sha256"] != expected:
        raise ValueError("记录与所选原件不符，请重新打开宝石观察记录。")
    input_record(asset)
    source = json.loads(asset["content"])
    details = dict(project=asset["project"], asset=asset["id"], asset_sha256=expected,
                   fields=source["fields"], photo_name=source.get("photo_name"),
                   has_photo=bool(source.get("photo")))
    if source.get("related"):
        details["related"] = source["related"]
    if details["has_photo"]:
        details.update(_display(source, full=True))
    return details


def _display(source, *, full):
    if not source.get("photo"):
        raise ValueError("该观察未保存照片。")
    raw = base64.b64decode(source["photo"], validate=True)
    digest = sha256(raw).hexdigest()
    if digest != source.get("photo_sha256"):
        raise ValueError("照片 SHA-256 与归档记录不一致。")
    with Image.open(BytesIO(raw)) as original:
        if (original.format not in ("JPEG", "PNG") or original.width*original.height > 40_000_000
                or getattr(original, "n_frames", 1) != 1):
            raise ValueError("显微测量仅接受单帧 JPEG 或 PNG，最多 4000 万像素。")
        image = ImageOps.exif_transpose(original)
        w,h = image.size
        if not full:
            image.thumbnail((2400,2400), Image.Resampling.LANCZOS)
        if "A" in image.getbands() or "transparency" in image.info:
            rgba = image.convert("RGBA")
            image = Image.new("RGB", image.size, "white")
            image.paste(rgba, mask=rgba.getchannel("A"))
        elif image.mode != "RGB":
            image = image.convert("RGB")
        out = BytesIO()
        # Do not propagate EXIF, GPS, names or file paths into the display copy.
        image.save(out, "JPEG", quality=96, subsampling=0, exif=b"")
    return dict(width=w, height=h, photo_sha256=digest,
                image=base64.b64encode(out.getvalue()).decode("ascii"))


def finite(value, low, high, title):
    if type(value) not in (int,float) or not low <= value <= high:
        raise ValueError(f"请检查{title}。")
    return float(value)


def vertices(points, w, h, kind):
    counts = {"length":(2,2), "angle":(3,3), "area":(3,128)}
    lo,hi = counts[kind]
    if not isinstance(points,list) or not lo <= len(points) <= hi:
        raise ValueError("长度取两点，角度取三点，面积需要 3–128 个顶点。")
    result = []
    for p in points:
        if not isinstance(p,list) or len(p)!=2:
            raise ValueError("请提供像素坐标对。")
        result.append([finite(p[0],0,w,"横坐标范围"),finite(p[1],0,h,"纵坐标范围")])
    if len(set(map(tuple,result))) != len(result):
        raise ValueError("请勿重复选点，面积轮廓会自动闭合。")
    return result


def cross(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def dot(a,b,c):
    return (b[0]-a[0])*(c[0]-a[0])+(b[1]-a[1])*(c[1]-a[1])


def area(points):
    # Test non-adjacent edges including collinear overlap and touches.
    edges = list(zip(points,points[1:]+points[:1]))
    for i,(a,b) in enumerate(edges):
        c = points[i-1]
        if abs(cross(a,b,c))<1e-9 and dot(a,b,c)>0:
            raise ValueError("多边形相邻边重叠。")
        for j in range(i+2,len(edges)):
            if i==0 and j==len(edges)-1:
                continue
            c,d=edges[j]
            if any(max(a[k],b[k])<min(c[k],d[k]) or max(c[k],d[k])<min(a[k],b[k])
                   for k in (0,1)):
                continue
            if cross(a,b,c)*cross(a,b,d)<=0 and cross(c,d,a)*cross(c,d,b)<=0:
                raise ValueError("面积轮廓自交或接触，请沿边界依次选点。")
    return abs(math.fsum(cross(points[0],a,b) for a,b in edges))/2


def geometry(kind, points):
    if kind=="area":
        size=area(points)
        if size<1:
            raise ValueError("投影面积不足一个平方像素，无法可靠分辨。")
        return size
    if any(math.dist(a,b)<1 for a,b in zip(points,points[1:])):
        raise ValueError("线段长度不足一个像素，请重选端点。")
    if kind=="length":
        return math.dist(*points)
    a,b,c=points
    return math.degrees(math.atan2(abs(cross(b,a,c)),dot(b,a,c)))


def calculate(asset,options):
    if not isinstance(options,dict) or options.get("confirmed") is not True:
        raise ValueError("请核对标尺与目标在同一平面，且图像像素等距、未变形。")
    calibration=options.get("calibration")
    if not isinstance(calibration,dict) or calibration.get("unit") not in ("μm","mm","nm"):
        raise ValueError("标尺必须有真实长度和明确单位。")
    length=finite(calibration.get("length"),1e-9,1e12,"标尺长度")
    if not isinstance(calibration.get("source"),str):
        raise ValueError("请记录标尺来源和成像条件。")
    source=name(calibration["source"],"标尺来源和成像条件",200)
    items=options.get("items")
    if not isinstance(items,list) or not 1<=len(items)<=64:
        raise ValueError("每个版本请测量 1–64 个对象。")
    view=photo(asset)
    if options.get("photo_sha256")!=view["photo_sha256"]:
        raise ValueError("标尺与当前照片不匹配，请重新打开记录。")
    w,h=view["width"],view["height"]
    points=vertices(calibration.get("points"),w,h,"length")
    span=math.dist(*points)
    if span<2:
        raise ValueError("标尺两端至少相隔两个原图像素。")
    scale=length/span
    unit=calibration["unit"]
    cal=dict(points=points,length=length,unit=unit,source=source)
    # Earlier records contain just the scale endpoints and source. Do not
    # infer acquisition conditions from zoom, filenames or another photo.
    for key, label in (("magnification", "适用倍率"), ("direction", "拍摄方向")):
        if key in calibration:
            if not isinstance(calibration[key], str):
                raise ValueError(f"请检查{label}。")
            cal[key] = name(calibration[key], label, 80)
    if "recorded_at" in calibration:
        stamp = calibration["recorded_at"]
        try:
            instant = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            if instant.tzinfo is None or len(stamp) > 40:
                raise ValueError
        except (AttributeError, TypeError, ValueError) as exc:
            raise ValueError("标尺确认时间须包含日期、时间和时区。") from exc
        cal["recorded_at"] = stamp
    params=dict(confirmed=True,calibration=cal,items=[],photo_sha256=view["photo_sha256"])
    if "asset_sha256" in options:
        if options["asset_sha256"] != asset["sha256"]:
            raise ValueError("观察记录版本已变化，请从当前照片重新校准。")
        params["asset_sha256"] = asset["sha256"]
    rows=[]
    warnings=["实验性平面测量。标尺和测量对象须共面、等比例。照片上的夹角和投影面积不能推断三维形态。"]
    if span<30:
        warnings.append("标尺短于 30 像素，端点误差影响较大，建议选择更长的同倍率标尺。")
    for i,item in enumerate(items,1):
        if not isinstance(item,dict) or not isinstance(item.get("kind"),str) or item["kind"] not in LABELS:
            raise ValueError(f"第 {i} 项测量类型无效。")
        kind=item["kind"]
        label=item.get("label","")
        if not isinstance(label,str):
            raise ValueError("测量名称应为文本。")
        label=name(label.strip() or f"{LABELS[kind]} {i}","测量名称",60)
        pts=vertices(item.get("points"),w,h,kind)
        raw=geometry(kind,pts)
        if kind=="angle":
            value,u=raw,"°"
        elif kind=="area":
            value,u=raw*scale**2,unit+"²"
        else:
            value,u=raw*scale,unit
        rows.append({"编号":i,"对象":label,"测量":LABELS[kind],"数值":value,"单位":u,
                     "像素读数":None if kind=="angle" else raw,
                     "像素单位":{"length":"px","area":"px²","angle":None}[kind]})
        params["items"].append(dict(kind=kind,label=label,points=pts))
    view.update(calibration=cal,items=params["items"],scale=scale,
                coordinates="EXIF-oriented, top-left edge origin, x right, y down, px")
    return params,dict(summary=f"显微测量 · {len(rows)} 项 · {scale:.6g} {unit}/px",
        rows=rows,metrics={"标尺 (px)":span,f"比例 ({unit}/px)":scale},
        warnings=warnings,microscopy=view)


def draw(fig,data,cfg):
    import matplotlib.patheffects as pe
    view=data["microscopy"]
    w,h=view["width"],view["height"]
    ax=fig.add_subplot(111)
    with Image.open(BytesIO(base64.b64decode(view["image"]))) as im:
        ax.imshow(im.convert("L" if cfg["mono"] else "RGB"),extent=(0,w,h,0),
                  cmap="gray",vmin=0,vmax=255)
    ax.set_xlim(0,w)
    ax.set_ylim(h,0)
    ax.set_axis_off()
    cal=view["calibration"]
    for i,item in enumerate([cal,*view["items"]]):
        pts=item["points"]
        if item.get("kind")=="area":
            pts=pts+[pts[0]]
        color="white" if cfg["mono"] or not i else "#65D9FF"
        line,=ax.plot(*zip(*pts),color=color,lw=cfg["line"],marker="o",markersize=2)
        line.set_path_effects([pe.Stroke(linewidth=cfg["line"]+1.25,foreground="black"),pe.Normal()])
        x,y=pts[0]
        title=str(i) if i else f"{cal['length']:g} {cal['unit']}"
        ax.annotate(title,(x,y),xytext=(3 if x<w/2 else -3,3 if y>h/2 else -3),
            textcoords="offset points",ha="left" if x<w/2 else "right",va="bottom" if y>h/2 else "top",
            color=color,fontsize=cfg["font"],bbox=dict(facecolor="black",alpha=.75,pad=1,edgecolor="none"))
