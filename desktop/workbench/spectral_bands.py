"""Band measurements in physical coordinates, shared by maps and sample comparisons."""
import math
from bisect import bisect_left, bisect_right
from statistics import fmean,stdev


def numeric(value,label):
    if type(value) not in (float,int) or not math.isfinite(value):
        raise ValueError(f"{label}需要有限数值。")
    return float(value)


def settings(options):
    lo=numeric(options.get("lo"),"积分起点")
    hi=numeric(options.get("hi"),"积分终点")
    if hi<=lo:
        raise ValueError("积分终点必须大于起点。")
    baseline=options.get("baseline","linear")
    polarity=options.get("polarity","positive")
    if baseline not in ("none","linear") or polarity not in ("positive","negative"):
        raise ValueError("请指定背景和正负峰方向。")
    return dict(lo=lo,hi=hi,baseline=baseline,polarity=polarity)


def measure(xs,ys,lo,hi,baseline,polarity):
    # X is strictly increasing and finite. Only interpolate the two boundaries.
    i,j=bisect_left(xs,lo),bisect_right(xs,hi)
    if lo<xs[0] or hi>xs[-1] or j-i<3:
        raise ValueError("窗口须在实测范围内，且包含至少 3 个实测点。")
    x=list(xs[i:j])
    y=list(ys[i:j])
    def value(k,t):
        return ys[k]+(ys[k+1]-ys[k])*((t-xs[k])/(xs[k+1]-xs[k]))
    if x[0]!=lo:
        x.insert(0,lo)
        y.insert(0,value(i-1,lo))
    if x[-1]!=hi:
        x.append(hi)
        y.append(value(j-1,hi))
    if baseline=="linear":
        slope=(y[-1]-y[0])/(hi-lo)
        y=[(v-y[0])-slope*(t-lo) for t,v in zip(x,y)]
        y[0]=y[-1]=0.
    if polarity=="negative":
        y=[-v for v in y]
    area=math.fsum((y[k]+y[k+1])*(x[k+1]-x[k])*.5 for k in range(len(x)-1))
    height=max(y)
    if not math.isfinite(area) or not math.isfinite(height):
        raise ValueError("积分溢出，请检查输入单位。")
    result=dict(count=j-i,position=None,height=None,width=None,area=area,note="")
    if height<=0:
        result["note"]="未见选定方向的峰"
        return result
    k=y.index(height)
    if k==0 or k==len(y)-1:
        result["note"]="峰顶在窗口边界，无法确定峰位"
        return result
    result["height"]=height
    if y.count(height)!=1:
        result["note"]="存在等高峰顶或平顶，请缩小窗口"
        return result
    result["position"]=x[k]
    half=height/2
    def crossing(step):
        a=k
        while 0<=a+step<len(y):
            b=a+step
            if y[b]<=half:
                return x[a]+(x[b]-x[a])*((half-y[a])/(y[b]-y[a]))
            a=b
        return None
    left,right=crossing(-1),crossing(1)
    if left is None or right is None:
        result["note"]="缺少半高交点"
    else:
        result["width"]=right-left
        if sum(a<half<=b for a,b in zip(y,y[1:]))>1:
            result["note"]="窗口中存在多个半高区段，面积为全窗积分"
    return result


def quotient(v,denominator):
    if v is None or denominator in (0,None):
        return None
    q=v/denominator
    return q if math.isfinite(q) else None


def difference(a,b):
    return None if a is None or b is None else a-b


def evaluate(selected,params,rows,kind,warnings,*,conditions_ok=True):
    cfg=settings(params)
    other=params.get("secondary")
    if other is not None:
        if not isinstance(other,dict):
            raise ValueError("对照窗参数无效。")
        other=settings({**cfg,"lo":other.get("lo"),"hi":other.get("hi")})
    polar=params["mode"]=="polar"
    if polar and kind!="raman":
        raise ValueError("偏振角分析仅适用于拉曼光谱。")
    metric=params.get("metric","height")
    if metric not in ("height","area","height_ratio","area_ratio") or (metric.endswith("_ratio") and not other):
        raise ValueError("计算强度比或面积比需要第二个窗口。")
    params.update(cfg,metric=metric,secondary=other)
    units={a["unit"] for a in selected}
    same_units=len(units)==1 and "未知" not in units
    comparable=conditions_ok and same_units
    normalized=metric.endswith("_ratio")
    if not comparable:
        if polar and not normalized:
            raise ValueError("偏振强度对照需要一致且已记录的强度单位，或改用双窗比值。")
        if not same_units:
            warnings.append("强度单位不同或未知，不计算跨谱峰高比与面积比。")
    points=[]
    ref=None
    grouped={}
    for a in selected:
        row=rows[a["row"]]
        def band(config):
            try:
                return measure(a["x"],a["y"],**config)
            except ValueError as exc:
                raise ValueError(f"{row['来源']} · {exc}") from exc
        m=band(cfg)
        if ref is None:
            ref=m
            if comparable and (not ref["height"] or not ref["area"]):
                warnings.append("首谱峰高或面积为零或缺失，对应比值留空。")
        heights=quotient(m["height"],ref["height"]) if comparable else None
        areas=quotient(m["area"],ref["area"]) if comparable else None
        row.update({"实测点数":m["count"],"峰位":m["position"],"半高宽":m["width"],"峰高":m["height"],
                    "窗口面积":m["area"],"峰位漂移":difference(m["position"],ref["position"]),
                    "峰宽变化":difference(m["width"],ref["width"]),"峰高比（对首谱）":heights,
                    "面积比（对首谱）":areas,"窗口提示":m["note"]})
        if m["note"]:
            warnings.append(f"记录 {a['row']+1} · {m['note']}")
        if other:
            b=band(other)
            m.update(height_ratio=quotient(m["height"],b["height"]),area_ratio=quotient(m["area"],b["area"]))
            row.update({"对照窗峰位":b["position"],"对照窗峰高":b["height"],"对照窗面积":b["area"],
                        "双窗峰高比":m["height_ratio"],"双窗面积比":m["area_ratio"],"对照窗提示":b["note"]})
            if b["note"] or m["height_ratio"] is None or m["area_ratio"] is None:
                warnings.append(f"记录 {a['row']+1} · 对照窗 {b['note'] or '分母为零或缺测，缺失比值留空'}")
        if polar:
            angle=numeric(a.get("angle"),"偏振角")
            if not 0<=angle<=360:
                raise ValueError("偏振角需在 0–360° 范围内。")
            row["偏振角 (°)"]=angle
            if m[metric] is None or m[metric]<0:
                raise ValueError("极坐标半径需要非负有效读数，请检查窗口、背景和峰方向。")
            points.append([angle%360,m[metric],a["row"]+1])
        key=(a["group"],row["分组"])
        grouped.setdefault(key,[]).append(row)
    if polar and len({p[0] for p in points})<3:
        raise ValueError("偏振拉曼至少需要三个不同方向（0° 与 360° 为同一方向）。")
    stats=[]
    keys=["峰位","半高宽","峰位漂移","峰宽变化"]
    if comparable:
        keys+=["峰高","窗口面积"]
    if other and conditions_ok:
        keys+=["双窗峰高比","双窗面积比"]
    for (_,group),members in grouped.items():
        for k in keys:
            vals=[r[k] for r in members if r.get(k) is not None]
            stats.append({"分组":group,"指标":k,"有效 n":len(vals),
                          "均值":fmean(vals) if vals else None,"样本标准差":stdev(vals) if len(vals)>1 else None})
    return dict(reference=selected[0]["row"]+1,points=sorted(points),metric=metric,
                unit=selected[0]["unit"] if comparable else "各谱原单位"),stats
