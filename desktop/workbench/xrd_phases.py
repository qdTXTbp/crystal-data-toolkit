"""Qualitative multiphase overlays on a measured 2θ grid, with traceable assignments."""
from bisect import bisect_left, bisect_right
import hashlib
import json
import math

import numpy as np
import structurelib as sl
import xrdlib

from . import analysis, crystal_warnings
from .store import input_record, name, pack


def bounded(value,key,lo,hi):
    if type(value) not in (int,float) or not lo<=value<=hi:
        raise ValueError(f"{key} 需在 {lo}–{hi} 范围内。")
    return float(value)


def instrument(raw):
    if not isinstance(raw,dict) or not isinstance(raw.get("name"),str):
        raise ValueError("请声明仪器或模拟方案名称。")
    params={"name":name(raw["name"],"方案名称",80)}
    # Declared source only. Do not infer radiation from an assumed wavelength
    # or add a new key to legacy profiles when no declaration was provided.
    radiation = raw.get("radiation")
    if radiation not in (None, ""):
        if not isinstance(radiation, str):
            raise ValueError("辐射源名称必须为文字。")
        params["radiation"] = name(radiation, "辐射源", 60)
    for k,title,lo,hi in (("wavelength","波长 (Å)",.5,3),("zero","零点偏移 (°)",-2,2),
                          ("fwhm","半高全宽 (°)",.02,5),("eta","洛伦兹比例",0,1)):
        params[k]=bounded(raw.get(k),title,lo,hi)
    if raw.get("caglioti") is not None:
        uvw=raw["caglioti"]
        if not isinstance(uvw,list) or len(uvw)!=3:
            raise ValueError("请同时填写 Caglioti U、V、W。")
        params["caglioti"]=[bounded(v,"展宽系数",-1000,1000) for v in uvw]
    return params


def width_limits(profile,lo,hi):
    if "caglioti" not in profile:
        return profile["fwhm"],profile["fwhm"]
    u,v,w=profile["caglioti"]
    ends=[math.tan(math.radians(t/2)) for t in (lo,hi)]
    if u and ends[0] < -v/(2*u) < ends[1]:
        ends.append(-v/(2*u))
    sq=[u*t*t+v*t+w for t in ends]
    if min(sq)<.02**2 or max(sq)>25:
        raise ValueError("Caglioti 展宽在分析区间内超出 0.02–5°，请检查系数和角度范围。")
    return math.sqrt(min(sq)),math.sqrt(max(sq))


def maxima(x,y,threshold,separation):
    # Local maxima of the full corrected signal. Suppress by physical distance, not point count.
    positive=float(np.max(y))
    if positive<=0:
        raise ValueError("扣除背景后没有正强度信号。")
    lower=positive*threshold/100
    candidates=np.flatnonzero((y[1:-1]>=lower)&(y[1:-1]>y[:-2])&(y[1:-1]>=y[2:]))+1
    masked=np.zeros(len(x),dtype=bool)
    peaks=[]
    for i in candidates[np.argsort(-y[candidates],kind="stable")]:
        if masked[i]:
            continue
        j=i
        while j+1<len(y) and y[j+1]==y[i]:
            j+=1
        if j+1==len(y) or y[j+1]>y[i]:
            continue
        pos=float((x[i]+x[j])/2)
        if any(abs(p["x"]-pos)<separation for p in peaks):
            continue
        masked[np.searchsorted(x,pos-separation,side="right"):np.searchsorted(x,pos+separation)]=True
        peaks.append(dict(x=pos,y=float(y[i]),plateau=bool(j>i)))
        if len(peaks)>2000:
            raise ValueError("峰数超过 2000，请提高阈值或最小间距。")
    return sorted(peaks,key=lambda p:p["x"])


def sticks(sim,zero,cutoff,x):
    """Group only degenerate lines, never merge neighbours by a peak-matching tolerance."""
    groups=[]
    for r in sorted(sim["reflections"],key=lambda v:v["two_theta"]):
        tt=r["two_theta"]+zero
        if tt<x[0] or tt>x[-1]:
            continue
        if not groups or abs(tt-groups[-1]["x"])>1e-7:
            groups.append(dict(x=tt,d=r["d"],hkl=[],strength=0.))
        g=groups[-1]
        g["hkl"].append([r["h"],r["k"],r["l"]])
        g["strength"]+=r["i"]
    top=max((g["strength"] for g in groups),default=0)
    if top<=0:
        raise ValueError("当前区间没有可供标注的反射。")
    for g in groups:
        g["rel"]=g.pop("strength")*100/top
    return [g for g in groups if g["rel"]>=cutoff]


def assign(phases,observed,tolerance):
    rows=[]
    obs_x=[v["x"] for v in observed]
    matched=[[] for _ in obs_x]
    for index,phase in enumerate(phases,1):
        for g in phase["ticks"]:
            t=g["x"]
            left=bisect_left(obs_x,t-tolerance-1e-10)
            right=bisect_right(obs_x,t+tolerance+1e-10)
            if right-left>20 or len(rows)+max(1,right-left)>30000:
                raise ValueError("候选对应过多，请收窄匹配容差或提高反射阈值。")
            for o in (range(left,right) if left<right else [None]):
                obs=obs_x[o] if o is not None else None
                row={"相号":index,"反射号":g["id"],"hkl":" / ".join(" ".join(map(str,v)) for v in g["hkl"]),
                     "d (Å)":g["d"],"预测 2θ (°)":t,"相内强度 (%)":g["rel"],
                     "实测峰号":None if o is None else o+1,"实测 2θ (°)":obs,
                     "实测 − 预测 (°)":None if obs is None else obs-t,
                     "状态":"参考未检出" if o is None else ("多解" if right-left>1 else "候选")}
                if o is not None:
                    matched[o].append(row)
                rows.append(row)
    for i,refs in enumerate(matched):
        peak=observed[i]
        if not refs:
            rows.append({"相号":None,"反射号":None,"实测峰号":i+1,"实测 2θ (°)":peak["x"],"状态":"实测未解释"})
            peak["status"]="实测未解释"
            continue
        if len(refs)>1 or peak["plateau"]:
            for r in refs:
                r["状态"]="多解" if len(refs)>1 else "平顶"
        peak["status"]=refs[0]["状态"]
    return rows


def phase_pattern(asset,profile,x,cutoff):
    st=analysis.read_structure(asset)
    zero=profile["zero"]
    lo,hi=float(x[0]-zero),float(x[-1]-zero)
    if lo<=0 or hi>=180:
        raise ValueError("零点修正后的角度必须在 0° 和 180° 之间。")
    narrow,wide=width_limits(profile,lo,hi)
    steps=math.ceil((hi-lo)/min(.02,narrow/7))
    step=(hi-lo)/steps
    model=analysis.powder_model(st,profile["wavelength"],hi+step*.01)
    # One extra sample eliminates floating-point truncation at the last observed position.
    sim=sl.powder_pattern(model,wavelength=profile["wavelength"],two_theta=(lo,hi+step*.01),
           fwhm=profile["fwhm"],eta=profile["eta"],step=step,caglioti=profile.get("caglioti"))
    sx=np.asarray(sim["two_theta"])+zero
    if sx[0]>x[0]+1e-8 or sx[-1]<x[-1]-1e-8:
        raise ValueError("模拟范围未覆盖实测数据。")
    return (np.interp(x,sx,sim["intensity"]),sticks(sim,zero,cutoff,x),st)


def calculate(db,asset,options,inputs):
    profile=instrument(options.get("instrument"))
    meta=json.loads(asset["metadata"])
    wavelength=meta.get("conditions",{}).get("wavelength_angstrom")
    if wavelength and not math.isclose(profile["wavelength"],wavelength,rel_tol=1e-6):
        raise ValueError("方案波长与原件记录不符，请复核辐射源。")
    phases=options.get("phases")
    if not isinstance(phases,list) or not 1<=len(phases)<=6:
        raise ValueError("请选择 1–6 份参考 CIF。")
    raw,values,_,channel=analysis.selected_series(asset,options)
    lo=bounded(options.get("lo",max(raw[0],1)),"角度下限",1,175)
    hi=bounded(options.get("hi",min(raw[-1],175)),"角度上限",1,175)
    if hi-lo<2 or lo<raw[0]-1e-9 or hi>raw[-1]+1e-9:
        raise ValueError("请选择实测范围内至少 2° 的区间。")
    first,end=bisect_left(raw,lo),bisect_right(raw,hi)
    x,y=np.array(raw[first:end]),np.array(values[first:end])
    if len(x)<30 or x[-1]-x[0]<1.99:
        raise ValueError("分析区间至少需要 30 个实测点及约 2° 的实测跨度。")
    params=dict(instrument=profile,channel=channel,lo=lo,hi=hi,phases=[])
    for key,title,default,mn,mx in (("tolerance","匹配容差 (°)",.15,.001,2),
           ("cutoff","参考刻线阈值 (%)",1,.001,100),("threshold","实测峰高阈值 (%)",5,.01,100),
           ("distance","最小峰距 (°)",.1,.001,10)):
        params[key]=bounded(options.get(key,default),title,mn,mx)
    bg=params["background"]=options.get("background","none")
    if bg=="none":
        background=np.zeros_like(y)
    elif bg=="linear":
        background=np.interp(x,[x[0],x[-1]],[y[0],y[-1]])
    elif bg=="snip":
        background=np.array(xrdlib.snip_background(y.tolist()))
    else:
        raise ValueError("背景仅支持不扣除、端点直线或 SNIP。")
    corrected=y-background
    observed=maxima(x,corrected,params["threshold"],params["distance"])
    refs=[]
    cif_codes=[]
    seen=set()
    warnings=["模拟强度逐相归一后按显示权重叠加。权重和命中数不能用于物相定量或鉴定。"]
    if not observed:
        warnings.append("当前峰高和峰距阈值下未检出实测峰。")
    total=np.zeros_like(x,dtype=float)
    serial=0
    for i,p in enumerate(phases,1):
        if not isinstance(p,dict) or not all(isinstance(p.get(k),str) for k in ("project","id")):
            raise ValueError("请指定参考 CIF 的样品和原件。")
        source=db.asset(p["project"],p["id"])
        if source["kind"]!="structure" or source["sha256"] in seen:
            raise ValueError("参考项须为内容不重复的 CIF。")
        seen.add(source["sha256"])
        trace=input_record(source)
        trace.update(project=p["project"])
        inputs.append(trace)
        weight=bounded(p.get("weight",1),"显示权重",.001,1000)
        params["phases"].append(dict(id=p["id"],project=p["project"],weight=weight))
        try:
            curve,ticks,st=phase_pattern(source,profile,x,params["cutoff"])
        except (ValueError,sl.StructureError) as exc:
            raise ValueError(f"相 {i} · {source['name']} · {exc}") from exc
        for t in ticks:
            serial+=1
            t["id"]=serial
        if serial>20000:
            raise ValueError("刻线超过 20000 条，请提高相内强度阈值。")
        cif_codes.append(list(st["warnings"]))
        warnings.extend(f"相 {i} · {s}" for s in crystal_warnings.messages(st))
        total+=weight*curve
        refs.append(dict(name=source["name"],cell=list(st["cell"]),ticks=ticks,curve=(weight*curve).tolist()))
    if total.max()<=0:
        raise ValueError("实测网格未覆盖任何模拟峰，请检查采样间隔。")
    scale=float(corrected.max()/total.max())
    params["display_scale"]=scale
    for ref in refs:
        ref["curve"]=[v*scale for v in ref["curve"]]
    calculated=total*scale+background
    rows=assign(refs,observed,params["tolerance"])
    if any(v["status"] in ("多解","平顶") for v in observed):
        warnings.append("存在重叠候选或平顶峰，未指定唯一归属。")
    width,_=width_limits(profile,x[0]-profile["zero"],x[-1]-profile["zero"])
    if np.max(np.diff(x))>width/2:
        warnings.append("部分实测间距超过最小模拟半高全宽的一半，窄峰可能采样不足。")
    n=sum(o["status"]=="实测未解释" for o in observed)
    unit=meta.get("conditions",{}).get("intensity_unit") or "原始单位"
    params["labels"]=[]
    return params,dict(rows=rows,axis=analysis.AXIS["xrd"],ylabel=unit,warnings=warnings,
        cif_warning_codes=cif_codes,
        summary=f"{len(refs)} 相 · {len(observed)} 个实测峰 · {n} 个未解释 · 实验性定性对照",
        multiphase=dict(x=x.tolist(),measured=y.tolist(),background=background.tolist(),
          calculated=calculated.tolist(),residual=(y-calculated).tolist(),phases=refs,peaks=observed,labels=[]))


def repeat_labels(previous,params,data,inputs):
    if not previous or previous["operation"]!="multiphase":
        raise ValueError("请从已标注的多相记录复算。")
    old=previous["params"]
    proof=old["provenance"]
    def ticks(d):
        return [[(t["id"],t["hkl"],t["x"]) for t in phase["ticks"]]
                for phase in d["multiphase"]["phases"]]
    if (proof["inputs"]!=inputs or hashlib.sha256(pack(previous["data"]).encode()).hexdigest()!=proof["output_sha256"]
            or ticks(previous["data"])!=ticks(data)):
        raise ValueError("参考刻线或原件已变化，请重新计算并标注。")
    params["labels"]=data["multiphase"]["labels"]=previous["data"]["multiphase"]["labels"]


def annotate(db,previous,options,inputs):
    if not previous or previous["operation"]!="multiphase":
        raise ValueError("请从多物相对照记录标注。")
    params=previous["params"].copy()
    proof=params.pop("provenance")
    data=previous["data"]
    if hashlib.sha256(pack(data).encode()).hexdigest()!=proof["output_sha256"]:
        raise ValueError("源对照结果校验失败。")
    for p in params["phases"]:
        inputs.append(dict(input_record(db.asset(p["project"],p["id"])),project=p["project"]))
    if inputs!=proof["inputs"]:
        raise ValueError("原件信息已改变。")
    labels=options["labels"]
    view=data["multiphase"]
    ids={t["id"] for p in view["phases"] for t in p["ticks"]}
    if (not isinstance(labels,list) or len(labels)>12 or any(type(i) is not int or i not in ids for i in labels)
            or len(set(labels))!=len(labels)):
        raise ValueError("请标注不超过 12 条不同的参考刻线。")
    params["labels"]=view["labels"]=labels
    return params,data


def _label_positions(angles, left, right, width, font):
    """Leave isolated hkl labels above their own reflection, spreading clusters only."""
    n = len(angles)
    if not n:
        return []
    span = right - left
    # Reserve a text line and padding along the horizontal axis for each
    # rotated label. The figure also contains the axes and vertical title.
    gap = min(span / n, span * 1.35 * font * 25.4 / (72 * max(width - 26, 20)))
    result = []
    for i, x in enumerate(angles):
        low = result[-1] + gap if i else left + gap / 2
        high = right - (n - i - .5) * gap
        result.append(min(high, max(low, x)))
    return result


def draw(fig,data,cfg):
    view=data["multiphase"]
    phases=view["phases"]
    x=view["x"]
    main,marks,resid=fig.subplots(3,1,sharex=True,gridspec_kw={"height_ratios":[4,.35*len(phases)+.35,1.2]})
    mono=cfg["mono"]
    width=cfg["line"]
    main.plot(x,view["measured"],color="black",lw=width,label="实测")
    main.plot(x,view["calculated"],color="black" if mono else "#D55E00",ls="--",lw=width,label="模拟含背景")
    main.plot(x,view["background"],color="gray",ls=":",lw=width,label="背景")
    chosen=[]
    for i,p in enumerate(phases):
        color="black" if mono else ("#0072B2","#009E73","#CC79A7","#E69F00","#56B4E9","#6B5B95")[i]
        main.plot(x,p["curve"],lw=.75*width,color=color,label=f"相 {i+1}",
                  ls=["-.",":","--","-",(0,(1,1,4,1)),(0,(5,2))][i] if mono else "-")
        marks.vlines([g["x"] for g in p["ticks"]],i-.32,i+.32,color=color,lw=.8*width)
        for g in p["ticks"]:
            if g["id"] in view["labels"]:
                extra = len(g["hkl"]) - 1
                suffix = f" +{extra}" if extra else ""
                chosen.append((g["x"],f"{i+1} ("+" ".join(map(str,g["hkl"][0]))+")"+suffix))
    if chosen:
        ymax=max(max(view["measured"]),max(view["calculated"]))
        ymin=min(min(view["measured"]),min(view["background"]))
        span=max(ymax-ymin,1e-9)
        chosen.sort()
        positions = _label_positions([t for t, _ in chosen], x[0], x[-1], cfg["width"], cfg["font"])
        for (t,label),loc in zip(chosen,positions):
            main.annotate(label,xy=(t,float(np.interp(t,x,view["calculated"]))),
                xytext=(loc,ymax+.10*span),va="bottom",ha="center",rotation=90,fontsize=cfg["font"]*.9,
                arrowprops={"arrowstyle":"-","lw":.5,"color":"gray"})
        main.set_ylim(ymin-.06*span,ymax+span*(.25+cfg["font"]*.05))
    rest=[p for p in view["peaks"] if p["status"]=="实测未解释"]
    if rest:
        main.scatter([p["x"] for p in rest],[p["y"]+np.interp(p["x"],x,view["background"]) for p in rest],
                     marker="x",s=15,color="k",label="未解释")
    if cfg["legend"]:
        main.legend(loc="lower center",bbox_to_anchor=(.5,1.01),ncol=3 if cfg["width"]<110 else 5,fontsize=cfg["font"]*.9)
    main.set_ylabel(data["ylabel"])
    marks.set_yticks(range(len(phases)),[f"相 {i+1}" for i in range(len(phases))])
    marks.set_ylim(len(phases)-.5,-.5)
    resid.axhline(0,color=".55",lw=.5)
    resid.plot(x,view["residual"],color="black" if mono else "#0072B2",lw=width)
    resid.set_ylabel("差值")
    resid.set_xlabel(data["axis"])
    resid.set_xlim((x[-1],x[0]) if cfg["reverse"] else (x[0],x[-1]))


def attachments(data,outputs):
    import csv
    import io
    view=data["multiphase"]
    text=io.StringIO(newline="")
    writer=csv.writer(text)
    writer.writerow(["2θ (°)","实测","背景","模拟含背景","实测 − 模拟",*[f"相 {i+1}" for i in range(len(view["phases"]))]])
    writer.writerows(zip(view["x"],view["measured"],view["background"],view["calculated"],view["residual"],
                         *(p["curve"] for p in view["phases"])))
    outputs["xrd-profile.csv"]=text.getvalue().encode("utf-8-sig")
    text=io.StringIO(newline="")
    writer=csv.writer(text)
    writer.writerow(["实测峰号","2θ (°)","扣背景强度","状态"])
    writer.writerows([i,p["x"],p["y"],p["status"]] for i,p in enumerate(view["peaks"],1))
    outputs["xrd-observed.csv"]=text.getvalue().encode("utf-8-sig")
