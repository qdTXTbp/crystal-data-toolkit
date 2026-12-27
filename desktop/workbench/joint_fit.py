"""Shared-parameter and disjoint-window fits from archived single-fit records."""
from hashlib import sha256
import json
import math

import numpy as np

from . import analysis, bounded_fit, fit_diagnostics, preprocessing
from .store import input_record,pack


def catalog(db,project,asset):
    kind=db.asset(project,asset)["kind"]
    items=[]
    with db.connect() as conn:
        records=conn.execute("""SELECT r.id,r.project,r.asset,p.name sample,a.name,r.params
            FROM results r JOIN assets a ON r.asset=a.id AND r.project=a.project
            JOIN projects p ON p.id=r.project WHERE r.operation='fit' AND a.kind=?
            ORDER BY r.rowid DESC""",(kind,))
        for item in records:
            row=dict(item)
            params=json.loads(row.pop("params"))
            row.update(lo=params["lo"],hi=params["hi"],channel=params.get("channel",0),
                       version=params.get("provenance",{}).get("version"),shape=params["shape"])
            items.append(row)
    return {"items":items}


def load(db,ref,kind):
    if not isinstance(ref,dict) or not all(isinstance(ref.get(k),str) for k in ("project","id")):
        raise ValueError("联合拟合需要完整的项目和来源结果 ID。")
    project=ref["project"]
    record=db.result(project,ref["id"])
    if record["operation"]!="fit":
        raise ValueError("请选择单次分峰拟合结果。")
    asset=db.asset(project,record["asset"])
    source=input_record(asset)
    if asset["kind"]!=kind:
        raise ValueError("请使用同一种光谱与横坐标。")
    data,params=record["data"],record["params"]
    trace=params["provenance"]
    if (sha256(pack(data).encode()).hexdigest()!=trace["output_sha256"] or
            trace["inputs"][0]["sha256"]!=asset["sha256"]):
        raise ValueError("单次拟合的结果或原件哈希不一致。")
    source.update(project=project,result=ref["id"],version=trace["version"],output_sha256=trace["output_sha256"])
    with db.connect() as conn:
        sample=conn.execute("SELECT name FROM projects WHERE id=?",(project,)).fetchone()[0]
    prep=params.get("preparation")
    if params.get("workspace") or (prep or {}).get("workspace"):
        # This exact segment may depend on a manually anchored, frozen parent.
        # Reapplying preprocessing to the whole scan would change the inputs.
        signal = data["series"][0]
        xs, ys, channel = signal["x"], signal["y"], params["channel"]
        if prep and "workspace" in prep:
            # Compare numerical processing settings across samples without
            # treating the two independent source IDs as numerical parameters.
            stage = prep["workspace"]
            prep = dict(prep)
            prep["workspace"] = dict(range=stage["range"], algorithm=stage["source"]["algorithm"],
                                     input_unit=stage["source"]["y_unit"], parent=stage["source"]["parent"])
    elif prep is not None:
        xs,ys,_,channel=preprocessing.spectrum(preprocessing.calculate(asset,prep)[1],prep)
    else:
        xs,ys,_,channel=analysis.selected_series(asset,params)
    lo,hi=params["lo"],params["hi"]
    picks=[i for i,x in enumerate(xs) if lo<=x<=hi]
    if not 10<=len(picks)<=5000:
        raise ValueError("来源区间需包含 10–5,000 点。")
    x=np.asarray([xs[i] for i in picks],float)
    y=np.asarray([ys[i] for i in picks],float)
    settings=fit_diagnostics.constraints(params,lo,hi,8,params["shape"])
    seeds=settings["initial_peaks"]
    if not seeds:
        seeds=[dict(center=p["center"],height=p["height"],fwhm=p["fwhm"],fixed=False)
               for p in data["rows"]]
    if not seeds or any(not lo<=s["center"]<=hi or s["height"]<=0 or not 0<s["fwhm"]<=hi-lo for s in seeds):
        raise ValueError("缺少有效峰参数，请先调整单次拟合。")
    model=bounded_fit.Model(x,y,seeds,params["shape"],params["background"],settings,lo,hi)
    label=dict(sample=sample,name=asset["name"],project=project,result=ref["id"],asset=asset["id"],
               lo=lo,hi=hi,channel=channel,version=trace["version"])
    unit=(params.get("workspace") or {}).get("source", {}).get("y_unit", source["conditions"].get("intensity_unit") or "")
    return dict(source=source,model=model,y=y,label=label,seeds=seeds,settings=settings,
                unit=unit,prep=prep,warnings=[w for w in data.get("warnings",[])
                    if w!=data.get("fit_diagnostics",{}).get("overlap_note")])


def link(blocks,center,width):
    # Each local parameter maps to one global variable. Tied widths remain
    # a single parameter even when both local and inter-record ties apply.
    if center or width:
        if len({len(b["seeds"]) for b in blocks})!=1:
            raise ValueError("共享对应峰参数时，各区段的初始峰数量必须相同。")
        for matches in zip(*(b["seeds"] for b in blocks)):
            if center and any(p["fixed"] for p in matches) and not (
                    all(p["fixed"] for p in matches) and len({p["center"] for p in matches})==1):
                raise ValueError("共享峰位要求对应峰均自由，或全部固定在相同位置。")
        if width and len({b["settings"]["share_width"] for b in blocks})!=1:
            raise ValueError("请先统一各来源内部的共享半高全宽设置。")
    lookup={}
    params,keys,lower,upper,scales,labels=[],[],[],[],[],[]
    for number,b in enumerate(blocks,1):
        model=b["model"]
        indices=[]
        for j,(idx,key) in enumerate(model.keys):
            shared=(center and key=="center") or (width and key=="fwhm")
            ref=(None if shared else number,idx,key)
            if ref not in lookup:
                lookup[ref]=len(params)
                keys.append((idx,key))
                params.append([])
                lower.append(model.low[j])
                upper.append(model.high[j])
                scales.append(model.typical[j])
                prefix="跨区共享" if shared else f"区段{number}"
                if idx=="bg":
                    label="背景"
                elif ((key=="fwhm" and b["settings"]["share_width"]) or
                      (key=="eta" and b["settings"]["share_eta"])):
                    label="区内共享"
                else:
                    label=f"初始峰{idx+1}"
                labels.append(f"{prefix} {label}")
            pos=lookup[ref]
            indices.append(pos)
            params[pos].append(model.values[j])
            lower[pos]=max(lower[pos],model.low[j])
            upper[pos]=min(upper[pos],model.high[j])
            if lower[pos]>=upper[pos]:
                raise ValueError("共享参数的允许范围没有交集，分离区间请取消共享峰位。")
        b["indices"]=indices
    initial=[min(hi,max(lo,float(np.median(group)))) for group,lo,hi in zip(params,lower,upper)]
    return initial,lower,upper,scales,keys,labels


def calculate(db,asset,options,inputs):
    refs=options.get("sources")
    center=options.get("link_center",False)
    width=options.get("link_width",False)
    if not isinstance(refs,list) or not 2<=len(refs)<=6 or type(center) is not bool or type(width) is not bool:
        raise ValueError("请选择 2–6 个拟合区段并设置共享参数。")
    blocks=[]
    for ref in refs:
        b=load(db,ref,asset["kind"])
        meta=b["label"]
        if not blocks and (meta["asset"]!=asset["id"] or meta["project"]!=asset["project"]):
            raise ValueError("首个区段必须来自当前样品。")
        if blocks and (b["unit"]!=blocks[0]["unit"] or b["prep"]!=blocks[0]["prep"]):
            raise ValueError("请统一强度单位、预处理通道与处理链。")
        for prev in blocks:
            m=prev["label"]
            if (b["source"]["sha256"]==prev["source"]["sha256"] and m["channel"]==meta["channel"]
                    and max(m["lo"],meta["lo"])<=min(m["hi"],meta["hi"])):
                raise ValueError("同一原件和通道的区间重叠，不能重复计入测点。")
        blocks.append(b)
    if asset["kind"]=="xrd" and (center or width):
        wavelength={b["source"]["conditions"].get("wavelength_angstrom") for b in blocks}
        if None in wavelength or len(wavelength)>1:
            raise ValueError("跨区共享 XRD 峰参数需要相同且明确的测量波长。")
    initial,low,high,scale,keys,labels=link(blocks,center,width)
    n=sum(len(b["y"]) for b in blocks)
    p=len(keys)
    if n<=p or p>64 or n>15000:
        raise ValueError("需有正自由度，最多支持 64 个自由参数与 15,000 个采样点。")
    def residual(values):
        return np.concatenate([b["model"](values[b["indices"]])-b["y"] for b in blocks])
    try:
        with np.errstate(over="raise",invalid="raise",divide="raise"):
            theta,r,cov,status,it,hits=bounded_fit.minimize(residual,initial,low,high,scale)
    except (np.linalg.LinAlgError,FloatingPointError,OverflowError) as exc:
        raise ValueError("联合拟合不稳定，请调整单次拟合初值和边界。") from exc
    warnings=[]
    termination = fit_diagnostics.termination_metrics(status)
    if termination["收敛"] != "是":
        warnings.append(f"联合拟合未确认收敛。{termination['终止原因']}，请核对初值和参数边界。")
    if cov is None:
        warnings.append("联合拟合参数不可辨识，无法计算协方差。")
    for j in hits:
        warnings.append(f"{labels[j]} · {keys[j][1]} 触及边界。")
    rows,parts=[],[]
    advisories=[]
    origins=[]
    for number,b in enumerate(blocks,1):
        idx=b["indices"]
        model=b["model"]
        local=theta[idx]
        peaks,bg=model.propagated(local,None if cov is None else cov[np.ix_(idx,idx)])
        pred=model(local)
        diff=b["y"]-pred
        meta=b["label"]
        if b["warnings"]:
            warnings.extend(f"区段{number} 来源 · {w}" for w in b["warnings"])
        ordered=sorted(peaks,key=lambda q:q["center"])
        if any(q["center"]-a["center"]<(a["fwhm"]+q["fwhm"])/2 for a,q in zip(ordered,ordered[1:])):
            warnings.append(f"区段{number} 存在重叠峰。")
        else:
            note=fit_diagnostics.tail_overlap(ordered,None)
            if note:
                advisories.append(f"区段{number} · {note}")
        if "decay" in bg:
            origins.append(f"区段{number} 的 x₀ = {bg['origin']:.9g}")
        if ordered!=peaks:
            warnings.append(f"区段{number} 峰位顺序发生变化，请复核共享峰对应关系。")
        for i,pk in enumerate(ordered,1):
            rows.append(dict(segment=number,sample=meta["sample"],file=meta["name"],peak_id=i,**pk))
        parts.append(dict(**meta,x=model.x.tolist(),y=b["y"].tolist(),prediction=pred.tolist(),
                          residual=diff.tolist(),background=bg,rmse=math.sqrt(float(diff@diff)/len(diff))))
    fit=dict(n=n,p=p,keys=keys,labels=labels,values=theta.tolist(),cov=cov.tolist() if cov is not None else [])
    diag,criteria=fit_diagnostics.describe(fit,r.tolist(),{},warnings)
    if diag.get("risk"):
        warnings.append(diag["risk"])
    if warnings:
        for row in rows:
            for key in row:
                if key.endswith("_err"):
                    row[key]=None
    if origins:
        diag["background_note"]="实验性指数背景 A exp[−k(x−x₀)]，x₀ 为区间内最小采样坐标。"+"，".join(origins)+"。"
    warnings.extend(advisories)
    if not blocks[0]["unit"]:
        warnings.append("未记录强度单位，联合拟合按各点等权处理，请核对量纲与噪声。")
    inputs[:]=[b["source"] for b in blocks]
    params=dict(sources=[dict(project=b["label"]["project"],id=b["label"]["result"]) for b in blocks],
                link_center=center,link_width=width)
    return params,dict(axis=analysis.AXIS[asset["kind"]],joint_fit=parts,rows=rows,
        ylabel=blocks[0]["unit"] or "强度",normalization=(blocks[0]["prep"] or {}).get("normalize","none"),
        warnings=warnings,fit_diagnostics=diag,termination=status,
        metrics={**criteria,"RMSE":math.sqrt(float(r@r)/n),"自由度":n-p,"迭代次数":it,**termination},
        summary=f"等权联合拟合 · {len(parts)} 个区段 · {n} 点 · {p} 个自由参数")


def draw(fig,data,cfg):
    parts=data["joint_fit"]
    axes=fig.subplots(2*len(parts),1,height_ratios=[3,1]*len(parts))
    for i,b in enumerate(parts):
        ax,lower=axes[2*i:2*i+2]
        lower.sharex(ax)
        ax.plot(b["x"],b["y"],color="#333333",lw=cfg["line"],label="输入")
        ax.plot(b["x"],b["prediction"],color="#111111" if cfg["mono"] else "#D55E00",
                ls="--",lw=cfg["line"],label="拟合")
        ax.set_title(f'{i+1} · {b["sample"][:10]} · {b["name"][:15]}',fontsize=cfg["font"],loc="left")
        if cfg["legend"]:
            ax.legend(fontsize=max(6,cfg["font"]-1),frameon=False,ncol=2)
        ax.tick_params(labelbottom=False)
        lower.axhline(0,color="gray",ls=":",lw=.6)
        lower.plot(b["x"],b["residual"],color="black" if cfg["mono"] else "#0072B2",lw=cfg["line"])
        lower.set_ylabel("残差",fontsize=cfg["font"])
        lower.set_xlabel(data["axis"])
        if cfg["reverse"]:
            ax.invert_xaxis()
