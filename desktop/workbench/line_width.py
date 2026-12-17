"""Audited FWHM correction and apparent coherent-domain sizes. No phase identification."""
from hashlib import sha256
import json
import math
import re
import unicodedata

import numpy as np
import xrdlib

from . import analysis
from .store import input_record, name, pack
from .xrd_phases import bounded

CALIBRATE="width_standard"
MEASURE="crystallite"
SHAPES={"gaussian":"quadrature","lorentzian":"linear"}


def text(value,title):
    if not isinstance(value,str) or not value.strip():
        raise ValueError(f"请填写{title}。")
    return name(value,title,150)


def common(asset,options):
    if not isinstance(options,dict):
        raise ValueError("请提供仪器和峰宽信息。")
    shape=options.get("shape")
    if not isinstance(shape,str) or shape not in SHAPES:
        raise ValueError("只支持高斯或洛伦兹 FWHM 近似，不可将积分宽度、σ 或混合峰直接代入。")
    wave=bounded(options.get("wavelength"),"波长 (Å)",.01,10)
    instrument=text(options.get("instrument"),"仪器及光路标识")
    conditions=json.loads(asset["metadata"]).get("conditions",{})
    if conditions.get("instrument") and conditions["instrument"]!=instrument:
        raise ValueError("仪器标识与原件记录不符。")
    if conditions.get("wavelength_angstrom") and not math.isclose(
            conditions["wavelength_angstrom"],wave,rel_tol=1e-6):
        raise ValueError("波长与实测 XRD 原件记录不符。")
    return dict(shape=shape,wavelength=wave,instrument=instrument)


def check_headings(headings, unit):
    """Reject explicit physical conflicts, without inferring units from magnitudes."""
    for i, raw in enumerate(headings):
        label = unicodedata.normalize("NFKC", raw).casefold().replace("−", "-")
        label = label.replace("_", " ").replace("θ", "theta").replace("ϑ", "theta")
        def matches(pattern):
            return bool(re.search(pattern, label))
        rad = matches(r"(?<![a-z])rad(?:ians?)?(?![a-z])|弧度")
        deg = matches(r"°|(?<![a-z])deg(?:rees?)?(?![a-z])|角度|(?:^|[\s\[(])度\s*[\])]?$")
        length = matches(r"(?<![a-z])(?:nm|mm|[μu]m|å|angstroms?|pm|ev|kev|mrad|arcmin|arcsec)(?![a-z])"
                         r"|毫弧度|埃|纳米|角分|角秒|晶面间距|波长|倒易|d[\s-]*spacing|cm\s*\^?-1")
        other = matches(r"(?<![a-z])(?:hwhm|sigma|variance|counts?|intensity|area|amplitude|height|"
                        r"integral\s*(?:breadth|width)|stddev)(?![a-z])|σ|积分宽|积分展宽|积分峰宽|"
                        r"半高半宽|标准差|方差|强度|面积|峰高|计数|(?:fwhm|deg|rad|°)\s*\^?2(?!\s*theta)")
        theta = matches(r"(?<![a-z])theta(?![a-z])") and not matches(r"2[\s*-]*theta|two[\s-]*theta")
        if i == 0:
            if (rad or length or other or theta or
                    matches(r"fwhm|峰宽|半高宽|(?<![a-z])(?:q|d|width)(?![a-z])")):
                raise ValueError("峰位列与 2θ 度冲突，请核对坐标、单位及列号。")
        else:
            if (other or length or theta or
                    (matches(r"2[\s*-]*theta|two[\s-]*theta|峰位|衍射角") and
                     not matches(r"fwhm|半高宽|峰宽|width|展宽|β"))):
                raise ValueError("峰宽列须为 2θ 的 FWHM，不能代入峰位、σ、半高半宽或积分宽度。")
            if (rad and unit != "rad") or (deg and unit != "deg"):
                raise ValueError("峰宽列表头与声明的 FWHM 单位冲突，实测宽和仪器宽须使用同一单位。")


def width_table(asset,options,params,per_peak=False):
    n=3 if per_peak else 2
    columns=options.get("columns",list(range(1,n+1)))
    header=options.get("header",True)
    unit=options.get("unit")
    if unit not in ("deg","rad"):
        raise ValueError("必须声明 FWHM 的单位是度还是弧度。横坐标固定为 2θ 度。")
    if (not isinstance(columns,list) or len(columns)!=n or type(header) is not bool or
            any(type(k) is not int or not 1<=k<=4096 for k in columns) or len(set(columns))!=n):
        raise ValueError(f"应指定 {n} 个不同的列号，从 1 开始。")
    params.update(columns=columns,header=header,unit=unit)
    it=iter(analysis.tabular(asset["content"],asset["suffix"]))
    if header:
        labels = next(it, [])
        if max(columns) > len(labels):
            raise ValueError("表头没有所选列，请核对列号。")
        headings = [labels[k-1] for k in columns]
        check_headings(headings, unit)
        params["column_labels"] = headings
    rows=[]
    for i,row in enumerate(it,1+int(header)):
        if len(rows)>=2000:
            raise ValueError("每批最多支持 2000 个峰，请分组处理。")
        try:
            angle,*widths=[analysis.finite(row[k-1]) for k in columns]
            if unit=="rad":
                widths=[math.degrees(w) for w in widths]
            if not 0<angle<180 or not all(0<w<180 for w in widths):
                raise ValueError
        except (IndexError,ValueError,OverflowError):
            raise ValueError(f"第 {i} 条记录无效，请检查 2θ (0–180°)、正的 FWHM、单位和列号。") from None
        rows.append((angle,widths[0],widths[1] if per_peak else None,str(i),None))
    if not rows:
        raise ValueError("未读到峰宽，请核对数据和表头。")
    if len({r[0] for r in rows})!=len(rows):
        raise ValueError("峰位重复，请勿把重复测量当作独立衍射线。")
    return sorted(rows)


def calibrate(asset,options):
    if asset["kind"]!="table":
        raise ValueError("请使用标准样峰宽表。")
    params=common(asset,options)
    params["standard"]=text(options.get("standard"),"标准样编号和校准条件")
    rows=width_table(asset,options,params)
    if len(rows)<4:
        raise ValueError("三系数拟合至少需 4 个独立标准峰以保留残差自由度。")
    lo,hi=rows[0][0],rows[-1][0]
    t=np.tan(np.radians([r[0] for r in rows])/2)
    matrix=np.column_stack([t*t,t,np.ones_like(t)])
    condition=float(np.linalg.cond(matrix/np.linalg.norm(matrix,axis=0)))
    if not math.isfinite(condition) or condition>1e5:
        raise ValueError("标准峰角度过于集中，请扩大标准样的测量范围。")
    fit=xrdlib.checked_instrument([(a,w) for a,w,*_ in rows])
    uvw=[fit[k] for k in "uvw"]
    out=[]
    for angle,observed,_,idx,_ in rows:
        fitted=xrdlib.caglioti_fwhm(angle,*uvw)
        out.append({"记录号":idx,"2θ (°)":angle,"标准样 FWHM (°)":observed,
                    "仪器拟合 (°)":fitted,"残差 (°)":observed-fitted})
    metrics=dict(zip(("U (°²)","V (°²)","W (°²)"),uvw))
    metrics.update({"峰宽 RMSE (°)":fit["rmse"],"自由度":len(rows)-3,"缩放条件数":condition})
    warnings=["实验性校准。需使用本征展宽可忽略或已修正的标准样，同仪器、波长和光路下仅在实测角度范围内使用。"]
    worst=fit["max_relative_error"]
    metrics["最大相对峰宽偏差 (%)"] = 100 * worst
    if worst>.1:
        warnings.append("最大相对峰宽偏差超过 10%，当前校准仅可供复查，不参与尺寸估计。")
    result=dict(mode="standard",uvw=uvw,lo=lo,hi=hi,rmse=fit["rmse"],usable=worst<=.1,
                max_relative_error=worst)
    summary=f"标准样 · {len(rows)} 峰 · {lo:g}–{hi:g}° · Caglioti 峰宽 RMSE {fit['rmse']:.5g}°"
    return params,dict(summary=summary,rows=out,metrics=metrics,warnings=warnings,line_width=result)


def standards(db):
    items=[]
    with db.connect() as conn:
        rows=conn.execute("""SELECT r.id,r.project,p.name sample,a.name,r.params,r.data
            FROM results r JOIN projects p ON p.id=r.project JOIN assets a ON a.id=r.asset
            WHERE r.operation=? ORDER BY r.rowid DESC""",(CALIBRATE,))
        for r in rows:
            params=json.loads(r["params"])
            profile=json.loads(r["data"])["line_width"]
            if profile["usable"]:
                items.append(dict(project=r["project"],id=r["id"],sample=r["sample"],name=r["name"],
                                  version=params["provenance"]["version"],lo=profile["lo"],hi=profile["hi"],
                                  **{k:params[k] for k in ("standard","instrument","shape","wavelength")}))
    return dict(items=items)


def check_source(record,asset):
    proof=record["params"]["provenance"]
    if (asset["id"]!=record["asset"] or proof["inputs"][0]!=input_record(asset) or
            sha256(pack(record["data"]).encode()).hexdigest()!=proof["output_sha256"]):
        raise ValueError("原件或来源结果校验失败，请从样品库重新打开。")
    return dict(project=record["project"],result=record["id"],version=proof["version"],
                output_sha256=proof["output_sha256"])


def correction(db,asset,options,params,inputs):
    mode=options.get("mode")
    if mode=="reference":
        ref=options.get("reference")
        if not isinstance(ref,dict) or any(not isinstance(ref.get(k),str) for k in ("id","project")):
            raise ValueError("请选择已归档的标准样校准。")
        rec=db.result(ref["project"],ref["id"])
        if rec["operation"]!=CALIBRATE:
            raise ValueError("需使用标准样校准结果，不能用模拟仪器参数代替。")
        source=db.asset(rec["project"],rec["asset"])
        proof=check_source(rec,source)
        if source["sha256"]==asset["sha256"]:
            raise ValueError("不能用同一份峰表同时作为标准样和待测样。")
        old=rec["params"]
        # Re-check legacy calibration inputs before using stored coefficients.
        if old.get("header"):
            width_table(source, old, {})
        if (old["shape"]!=params["shape"] or old["instrument"]!=params["instrument"]
                or not math.isclose(old["wavelength"],params["wavelength"],rel_tol=1e-6)):
            raise ValueError("标准样和待测样的仪器、峰形或波长不一致。")
        inputs.append(dict(input_record(source),**proof))
        model=rec["data"]["line_width"]
        if not model["usable"]:
            raise ValueError("标准样残差未通过检查，请重新校准。")
        params.update(reference=dict(project=ref["project"],id=ref["id"]),standard=old["standard"],
                      lo=model["lo"],hi=model["hi"],uvw=model["uvw"],rmse=model["rmse"])
    elif mode in ("fixed","column"):
        params["standard"]=text(options.get("standard"),"仪器展宽来源和校准条件")
        if mode=="fixed":
            params["instrument_deg"]=bounded(options.get("instrument_deg"),"仪器 FWHM (°)",1e-8,179.99)
            params["lo"]=bounded(options.get("lo"),"校准下限 (°)",0,180)
            params["hi"]=bounded(options.get("hi"),"校准上限 (°)",0,180)
            if params["hi"]<=params["lo"]:
                raise ValueError("仪器校准角度上限须大于下限。")
        elif asset["kind"]!="table":
            raise ValueError("逐峰仪器峰宽需要三列数据表。")
    else:
        raise ValueError("须提供标准样校准、逐峰仪器 FWHM 或已校准的固定峰宽。")
    params["mode"]=mode


def from_fit(db,asset,parent,options,params):
    if not parent or parent["operation"] not in ("fit",MEASURE) or parent["asset"]!=asset["id"]:
        raise ValueError("请从已归档的 XRD 分峰拟合结果进入。")
    anchor=parent["id"] if parent["operation"]=="fit" else parent["params"]["fits"][0]
    ids=options.get("fits",[anchor])
    if (not isinstance(ids,list) or not 1<=len(ids)<=64 or any(not isinstance(i,str) for i in ids)
            or ids[0]!=anchor or len(set(ids))!=len(ids)):
        raise ValueError("需选择 1–64 个不同的拟合结果，首项为原拟合。")
    rows=[]
    ranges=[]
    params.update(fits=ids,sources=[],unit="deg")
    for rid in ids:
        record=db.result(asset["project"],rid)
        if record["operation"]!="fit" or record["asset"]!=asset["id"]:
            raise ValueError("只能使用同一实测谱中的分区拟合版本。")
        trace=check_source(record,asset)
        old=record["params"]
        data=record["data"]
        if old["channel"]!=params.setdefault("channel",old["channel"]):
            raise ValueError("各拟合区间须使用相同通道。")
        if any(min(hi,old["hi"])>max(lo,old["lo"]) for lo,hi in ranges):
            raise ValueError("来源拟合区间重叠，请勿重复计入峰。")
        ranges.append((old["lo"],old["hi"]))
        if (data["metrics"].get("收敛")!="是" or data.get("warnings") or old.get("share_width")
                or any(s.get("fixed") for s in old.get("initial_peaks",[]))):
            raise ValueError(f"v{trace['version']} 拟合有警告、未收敛或参数受限，不能用于展宽估计。")
        params["sources"].append(trace)
        xs=data["series"][0]["x"]
        for row in data["rows"]:
            if row.get("shape",old["shape"])!=params["shape"]:
                raise ValueError("拟合峰形与展宽模型不符。须使用一致的纯高斯或纯洛伦兹拟合。")
            angle=row["center"]
            obs=row["fwhm"]
            if not (0<angle<180 and 0<obs<180):
                raise ValueError("峰位或 FWHM 超出角度范围。")
            issue=None
            if angle-obs/2<xs[0] or angle+obs/2>xs[-1]:
                issue="半高区超出拟合范围"
            elif sum(abs(x-angle)<=obs/2 for x in xs)<3:
                issue="半高宽内采样不足 3 点"
            rows.append((angle,obs,None,f"v{trace['version']} / {row['peak_id']}",issue))
    return sorted(rows)


def wh_regression(usable,params,warnings):
    """Ordinary LS. Cauchy widths add, independent Gaussian variances add."""
    if len(usable)<3:
        warnings.append("Williamson–Hall 至少需要三个可分辨且角度不同的峰。")
        return None
    square=params["wh_model"]=="quadratic"
    x=np.array([r["W–H x"] for r in usable])
    y=np.array([r["W–H y"] for r in usable])
    dx=x-x.mean()
    sxx=float(dx@dx)
    condition=float(np.linalg.cond(np.column_stack([np.ones(len(x)),x])))
    if not math.isfinite(condition) or condition>1e5 or sxx<=0:
        warnings.append("峰位集中，W–H 斜率与截距无法分离。")
        return None
    slope=float(dx@(y-y.mean())/sxx)
    intercept=float(y.mean()-slope*x.mean())
    if not square:
        legacy=xrdlib.williamson_hall([(r["2θ (°)"],r["校正 FWHM (°)"]) for r in usable],
                                      params["wavelength"],params["k"])
        slope=legacy["strain"]
        intercept=float(y.mean()-slope*x.mean())
    prediction=intercept+x*slope
    residual=y-prediction
    for r,p,e in zip(usable,prediction,residual):
        r["W–H 预测"]=float(p)
        r["W–H 残差"]=float(e)
    rss=float(residual@residual)
    var=rss/(len(x)-2)
    se_b=math.sqrt(var*(1/len(x)+float(x.mean())**2/sxx))
    se_m=math.sqrt(var/sxx)
    tss=float((y-y.mean())@(y-y.mean()))
    r2=1-rss/tss if tss>np.finfo(float).eps*float(y@y) else None
    wh=dict(slope=slope,intercept=intercept,intercept_se=se_b,slope_se=se_m,
            r2=r2,dof=len(x)-2,condition=condition,size_nm=None,strain=None,
            power=2 if square else 1)
    tol=float(np.max(np.abs(y)))*1e-11
    if intercept<=max(2*se_b,tol):
        warnings.append("W–H 截距非正或未超过两倍标准误，不报告联合尺寸。")
    elif slope < -tol/max(float(x.max()),1e-12):
        warnings.append("W–H 斜率为负，模型不适用。不将其解释为压应变，不报告联合尺寸或应变。")
    else:
        wh["size_nm"]=params["k"]*params["wavelength"]/(10*intercept**(1/wh["power"]))
        if slope>max(2*se_m,tol/max(float(x.max()),1e-12)):
            wh["strain"]=slope**(1/wh["power"])
        else:
            warnings.append("应变项未超出误差判据，不报告微应变。")
    return wh


def corrected(obs,inst,shape,margin):
    if obs<=inst+max(margin,1e-12):
        return None
    return xrdlib.correct_instrument(obs,inst,SHAPES[shape])


def measure(db,asset,parent,options,inputs):
    params=common(asset,options)
    if options.get("confirmed") is not True:
        raise ValueError("请先确认仪器校准条件、单一物相、孤立峰和 FWHM 定义。")
    params.update(confirmed=True,k=bounded(options.get("k"),"形状因子 K",.01,5),
                  margin=bounded(options.get("margin",0),"最小可分辨峰宽差 (°)",0,90))
    correction(db,asset,options,params,inputs)
    mode=params["mode"]
    if asset["kind"]=="table":
        rows=width_table(asset,options,params,mode=="column")
    elif asset["kind"]=="xrd":
        rows=from_fit(db,asset,parent,options,params)
    else:
        raise ValueError("请选择 XRD 拟合结果或峰宽表。")
    margin=max(params["margin"],2*params.get("rmse",0))
    warnings=["实验性 FWHM 近似。Scherrer 假设仅尺寸导致样品展宽，结果为表观相干衍射畴尺寸，不能代替颗粒粒径。",
              "W–H 采用等权、各向同性近似。斜率和截距标准误只反映回归散布，不含仪器和波长系统误差。"]
    if mode=="fixed":
        warnings.append("固定仪器宽度仅适用于已确认近似恒定的校准角度范围。")
    if margin==0:
        warnings.append("未给出最小可分辨峰宽差，请结合仪器分辨能力复核接近仪器宽度的读数。")
    out=[]
    usable=[]
    model=params["wh_model"]=options.get("wh_model","quadratic" if params["shape"]=="gaussian" else "linear")
    if model not in ("linear","quadratic"):
        raise ValueError("请选择 W–H 展宽相加模型。")
    power=2 if model=="quadratic" else 1
    for angle,obs,inst,idx,issue in rows:
        if mode!="column":
            if not params["lo"]<=angle<=params["hi"]:
                issue="超出校准范围"
            elif mode=="reference":
                inst=xrdlib.caglioti_fwhm(angle,*params["uvw"])
            else:
                inst=params["instrument_deg"]
        if not issue and (inst is None or inst<=0):
            raise ValueError("缺少有效仪器展宽。")
        if not issue and (obs>=2*min(angle,180-angle) or inst>=2*min(angle,180-angle)):
            issue="半高区超出衍射角范围"
        beta=None if issue else corrected(obs,inst,params["shape"],margin)
        if beta is None and not issue:
            issue="仪器展宽内不可分辨"
        if beta and min(beta,angle,180-angle)<1e-8:
            issue="超出数值范围"
            beta=None
        r={"来源":idx,"2θ (°)":angle,"实测 FWHM (°)":obs,"仪器 FWHM (°)":inst,
           "校正 FWHM (°)":beta,"β (rad)":None,"Scherrer D (nm)":None,"状态":issue or "采用",
           "W–H x":None,"W–H y":None,"W–H 预测":None,"W–H 残差":None}
        if beta is not None:
            theta=math.radians(angle/2)
            r["β (rad)"]=math.radians(beta)
            r["Scherrer D (nm)"]=xrdlib.scherrer_size_nm(beta,angle,params["wavelength"],params["k"])
            r["W–H x"]=(4*math.sin(theta))**power
            r["W–H y"]=(r["β (rad)"]*math.cos(theta))**power
            usable.append(r)
        out.append(r)
    if len(out)!=len(usable):
        warnings.append(f"{len(out)-len(usable)} 个峰未参与计算，详见逐峰状态。")
    wh=wh_regression(usable,params,warnings)
    metrics={"有效峰":len(usable),"排除峰":len(out)-len(usable),"实际判别峰宽差 (°)":margin}
    if wh:
        if wh["size_nm"] is not None:
            metrics["W–H D (nm)"]=wh["size_nm"]
        if wh["strain"] is not None:
            metrics["W–H ε"]=wh["strain"]
    model=("高斯扣除" if params["shape"]=="gaussian" else "洛伦兹扣除")+(" · W–H 平方模型" if power==2 else " · W–H 线性模型")
    summary=f"{model} · 采用 {len(usable)}/{len(out)} 峰"
    if not usable:
        summary+=" · 无可分辨的样品展宽"
    elif wh and wh["size_nm"] is not None:
        summary+=f" · W–H D = {wh['size_nm']:.6g} nm"
    return params,dict(summary=summary,rows=out,metrics=metrics,warnings=warnings,
            line_width=dict(mode="sample",power=power,wh=wh,margin=margin))


def calculate(db,asset,parent,options,inputs,operation):
    if operation==CALIBRATE:
        return calibrate(asset,options)
    if operation==MEASURE:
        return measure(db,asset,parent,options,inputs)
    raise ValueError("未知峰宽分析类型。")


def draw(fig,data,cfg):
    info=data["line_width"]
    rows=data["rows"]
    color="black" if cfg["mono"] else "#0072B2"
    accent=".4" if cfg["mono"] else "#D55E00"
    width=cfg["line"]
    if info["mode"]=="standard":
        main,lower=fig.subplots(2,1,sharex=True,gridspec_kw={"height_ratios":[3,1]})
        x=[r["2θ (°)"] for r in rows]
        grid=np.linspace(info["lo"],info["hi"],300)
        main.plot(x,[r["标准样 FWHM (°)"] for r in rows],"o",ms=3,color=color,label="标准样")
        main.plot(grid,[xrdlib.caglioti_fwhm(t,*info["uvw"]) for t in grid],color=accent,lw=width,label="Caglioti")
        main.set_ylabel("FWHM (°)")
        lower.axhline(0,color=".5",lw=.6)
        lower.plot(x,[r["残差 (°)"] for r in rows],"o",ms=3,color=color)
        lower.set_ylabel("残差 (°)")
        lower.set_xlabel("2θ (°)")
        if cfg["legend"]:
            main.legend()
        if cfg["reverse"]:
            main.invert_xaxis()
        return
    peaks=[r for r in rows if r["状态"]=="采用"]
    if not peaks:
        ax=fig.add_subplot(111)
        ax.set_axis_off()
        ax.text(.5,.5,"无可分辨的样品展宽",ha="center",va="center",transform=ax.transAxes)
        return
    main,lower=fig.subplots(2,1)
    main.plot([r["2θ (°)"] for r in peaks],[r["Scherrer D (nm)"] for r in peaks],"o",ms=3,color=color)
    main.set_xlabel("2θ (°)")
    main.set_ylabel("Scherrer D (nm)")
    if cfg["reverse"]:
        main.invert_xaxis()
    x=[r["W–H x"] for r in peaks]
    lower.plot(x,[r["W–H y"] for r in peaks],"o",ms=3,color=color)
    wh=info["wh"]
    if wh:
        lower.plot(x,[wh["intercept"]+wh["slope"]*t for t in x],lw=width,color=accent)
    lower.set_xlabel("(4 sin θ)²" if info["power"]==2 else "4 sin θ")
    lower.set_ylabel("(β cos θ)²" if info["power"]==2 else "β cos θ")
