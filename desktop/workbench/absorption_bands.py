"""Absorbance windows. Only measured values enter detection and integration."""
from bisect import bisect_left, bisect_right
from hashlib import sha256
import math

from . import analysis, spectral_bands
from .store import input_record, name, pack

OP="absorption_bands"


def workflow_options(kind, options):
    """Reject non-portable parameters before saving a reusable template."""
    auto = options.get("auto", True)
    windows = options.get("windows", [])
    if (type(auto) is not bool or options.get("baseline", "linear") not in ("linear", "none")
            or not isinstance(windows, list) or len(windows) > 24 or not (auto or windows)):
        raise ValueError("请核对基线，启用自动识别或指定 1–24 个窗口。")
    seen = set()
    for w in windows:
        if (not isinstance(w, dict) or w.keys() - {"label", "lo", "hi"}
                or not isinstance(w.get("label", ""), str)):
            raise ValueError("请只提供名称、起点和终点。")
        if w.get("label"):
            name(w["label"], "窗口名称", 60)
        lo, hi = (spectral_bands.numeric(w.get(k), "窗口边界") for k in ("lo", "hi"))
        if not lo < hi or (kind == "uvvis" and lo <= 0) or (lo, hi) in seen:
            raise ValueError("请检查吸收窗顺序、重复区间或非正波长。")
        seen.add((lo, hi))


def workflow_input(asset, meta, channel, unit):
    """Block incompatible declarations and altered values before batch conversion."""
    import re
    import unicodedata
    from .colorimetry import check_units
    from .gem_windows import check_axis
    if meta.get("large"):
        raise ValueError("大谱图请先派生覆盖吸收窗的完整实测区间。")
    check_axis(asset)
    label = meta["channels"][channel]
    declared = meta.get("conditions", {}).get("intensity_unit")
    if unit != "absorbance":
        check_units("", label, declared, unit)
    for raw in (label, declared):
        text = unicodedata.normalize("NFKC", str(raw or "")).lower()
        if re.search(r"(?<![a-z])(?:reflectance|%r|r%|counts?)(?![a-z])|反射率|计数", text):
            raise ValueError("吸光度换算不能使用反射率或计数。")
        if "%" in text and unit != "percent":
            raise ValueError("检测到百分号，请核对透过率单位。")
        if unit == "absorbance" and re.search(
                r"(?<![a-z])(?:t|transmission|transmittance|percent|fraction)(?![a-z])|%|透过|0\s*[-–]\s*(?:100|1)\b", text):
            raise ValueError("所选通道已标记透过率，不能作为吸光度直接读取。")
    quality = meta.get("quality") or {}
    if quality.get("corrections"):
        column = quality["channels"][channel]["column"]
        if quality.get("missing_policy") == "mask" or any(
                row["column"] == column for row in quality["corrections"]):
            raise ValueError("该通道存在补值或掩蔽点，请使用完整实测谱进行批量吸收分析。")


def source(db,asset,parent):
    if (not parent or parent["asset"]!=asset["id"] or parent["project"]!=asset["project"]
            or asset["kind"] not in ("uvvis","ir") or parent["operation"] not in ("absorption",OP)):
        raise ValueError("请从同一原件的吸光度换算结果进入。")
    original=parent if parent["operation"]=="absorption" else db.result(
        asset["project"],parent["params"]["source_result"])
    trace=original["params"]["provenance"]
    checksum=sha256(pack(original["data"]).encode()).hexdigest()
    if (original["operation"]!="absorption" or original["asset"]!=asset["id"] or
            trace["inputs"][0]!=input_record(asset) or checksum!=trace["output_sha256"] or
            parent["operation"]==OP and parent["params"]["source_sha256"]!=checksum):
        raise ValueError("吸光度版本或原件校验失败，请检查数据。")
    return original


def minima(values, indices):
    """For each sample find the minimum back to the nearest strictly higher sample."""
    best=[0]*len(values)
    stack=[]
    for i in indices:
        k=i
        while stack and values[stack[-1]]<=values[i]:
            j=best[stack.pop()]
            if values[j]<values[k]:
                k=j
        best[i]=k
        stack.append(i)
    return best


def candidates(x,y,pct,distance):
    left=minima(y,range(len(y)))
    right=minima(y,reversed(range(len(y))))
    limit=(max(y)-min(y))*pct/100
    ranked=[]
    i=1
    while i<len(y)-1:
        if y[i]<=y[i-1]:
            i+=1
            continue
        end=i
        while end<len(y)-1 and y[end+1]==y[i]:
            end+=1
        if end<len(y)-1 and y[end+1]<y[i]:
            prom=y[i]-max(y[left[i]],y[right[end]])
            if prom>=limit and prom>0:
                ranked.append((prom,i,end))
        i=end+1
    kept=[]
    for prom,i,end in sorted(ranked,key=lambda r:-r[0]):
        if all(abs(x[i]-x[j])>=distance for j,_,_ in kept):
            kept.append((i,end,prom))
            if len(kept)>40:
                raise ValueError("超过 40 个候选带，请提高突出度阈值或最小间距。")
    kept.sort()
    result=[]
    for n,(i,end,prom) in enumerate(kept):
        before=kept[n-1][1] if n else 0
        after=kept[n+1][0] if n+1<len(kept) else len(x)-1
        # Stop at the closest valley in either direction, including a flat valley.
        a=min(range(i-1,before-1,-1),key=y.__getitem__)
        b=min(range(end+1,after+1),key=y.__getitem__)
        result.append(dict(lo=x[a],hi=x[b],label=f"候选 {n+1}",prominence=prom,
                           flat=end!=i,maximum=x[i]))
    return result


def calculate(db,asset,parent,options):
    original=source(db,asset,parent)
    rows=original["data"]["rows"]
    x=[r["x"] for r in rows]
    y=[r["absorbance"] for r in rows]
    if not isinstance(options,dict):
        raise ValueError("请配置吸收窗口。")
    auto=options.get("auto",True)
    baseline=options.get("baseline","linear")
    windows=options.get("windows",[])
    if (type(auto) is not bool or baseline not in ("linear","none")
            or not isinstance(windows,list) or len(windows)>24):
        raise ValueError("请核对自动识别、基线及手动窗口（最多 24 个）。")
    threshold=spectral_bands.numeric(options.get("threshold",5),"突出度阈值")
    distance=spectral_bands.numeric(options.get("distance",0),"最小间距")
    if not 0<=threshold<=100 or not 0<=distance<=x[-1]-x[0]:
        raise ValueError("突出度须在 0–100%，最小间距不得超过当前谱段。")
    params=dict(source_result=original["id"],source_sha256=original["params"]["provenance"]["output_sha256"],
        channel=original["params"]["channel"],unit=original["params"]["unit"],baseline=baseline,
        threshold=threshold,distance=distance,auto=auto,windows=[])
    selected=candidates(x,y,threshold,distance) if auto else []
    count=len(selected)
    warnings=["实验性吸收带分析。候选及窗口面积不代表物质含量、产地、天然性或处理方式。"]
    if auto:
        warnings.append("候选按原吸光度突出度筛查，到相邻保留峰之间的谷底为止。未做去噪或分峰，边界和重叠需要复核。")
    if min(y)<0:
        warnings.append("存在负吸光度，建议检查参比与漂移。积分保留负贡献。")
    for j,r in enumerate(windows,1):
        if not isinstance(r,dict) or not isinstance(r.get("label",""),str):
            raise ValueError("窗口必须包含名称和数值边界。")
        entry=dict(lo=spectral_bands.numeric(r.get("lo"),"左边界"),
                   hi=spectral_bands.numeric(r.get("hi"),"右边界"),
                   label=name(r.get("label") or f"窗口 {j}","窗口名称",60))
        if any((a["lo"],a["hi"])==(entry["lo"],entry["hi"]) for a in params["windows"]):
            raise ValueError("请删除重复的手动窗口。")
        params["windows"].append(entry)
        selected.append(entry)
    if not selected:
        raise ValueError("未找到候选吸收带。请复核单位、阈值或指定手动窗口。" if auto else "请至少添加一个手动窗口。")
    unit="nm" if asset["kind"]=="uvvis" else "cm⁻¹"
    if any(max(a["lo"],b["lo"])<min(a["hi"],b["hi"]) for i,a in enumerate(selected) for b in selected[:i]):
        warnings.append("存在重叠区间，含相同数据的面积不可相加。")
    out=[]
    for i,cfg in enumerate(selected,1):
        lo,hi=cfg["lo"],cfg["hi"]
        try:
            measured=spectral_bands.measure(x,y,lo,hi,baseline,"positive")
        except ValueError as e:
            raise ValueError(f"{cfg['label']} · {e}") from None
        notes=[measured["note"]] if measured["note"] else []
        if cfg.get("flat"):
            notes.append("原谱平顶，复核饱和或分辨率")
            measured.update(position=None,width=None)
        if measured["count"]<5:
            notes.append("采样偏少")
        if "maximum" in cfg and measured["position"] is not None and measured["position"]!=cfg["maximum"]:
            notes.append("扣底后峰位改变")
        if measured["area"]<=0:
            notes.append("非正面积，复核基线")
        out.append({"编号":i,"窗口":cfg["label"],"来源":"自动" if i<=count else "指定",
            f"起点 ({unit})":lo,f"终点 ({unit})":hi,"实测点":measured["count"],
            f"峰位 ({unit})":measured["position"],"峰高 (A)":measured["height"],
            f"半高宽 ({unit})":measured["width"],f"积分面积 (A · {unit})":measured["area"],
            "原谱突出度 (A)":cfg.get("prominence"),"复核":"；".join(notes)})
    summary=f"吸收带 · {count} 个候选 · {len(windows)} 个指定窗口 · "+("端点连线扣底" if baseline=="linear" else "未扣底")
    return params,dict(axis=analysis.AXIS[asset["kind"]],summary=summary,warnings=warnings,rows=out,
        absorption_bands=dict(x=x,y=y,unit=unit,windows=selected,baseline=baseline))


def draw(fig,data,cfg):
    from numpy import interp
    info=data["absorption_bands"]
    x,y=info["x"],info["y"]
    main,lower=fig.subplots(2,1,sharex=True,gridspec_kw={"height_ratios":[3,2]})
    main.plot(x,y,lw=cfg["line"],color="black" if cfg["mono"] else "#164DAA")
    for n,b in enumerate(info["windows"],1):
        lo,hi=b["lo"],b["hi"]
        i,j=bisect_right(x,lo),bisect_left(x,hi)
        section=[lo,*x[i:j],hi]
        values=[float(interp(lo,x,y)),*y[i:j],float(interp(hi,x,y))]
        base=[values[0],values[-1]] if info["baseline"]=="linear" else [0,0]
        net=[v-(base[0]+(base[1]-base[0])*(t-lo)/(hi-lo)) for t,v in zip(section,values)]
        color=("black" if n%2 else ".45") if cfg["mono"] else ("#0072B2" if "prominence" in b else "#D55E00")
        main.plot([lo,hi],base,color=color,ls="--",lw=cfg["line"])
        lower.plot(section,net,color=color,lw=cfg["line"])
        lower.fill_between(section,0,net,color=color,alpha=.14)
        if len(info["windows"])<=12:
            k=net.index(max(net))
            lower.annotate(str(n),(section[k],net[k]),ha="center",xytext=(0,3),textcoords="offset points")
    lower.axhline(0,color=".4",lw=.5)
    lower.margins(y=.22)
    main.set_ylabel("吸光度 A")
    lower.set_ylabel("积分信号 A")
    lower.set_xlabel(data["axis"])
    if cfg["reverse"]:
        lower.invert_xaxis()
