"""Optional raw-spectrum peak-height screening. No inference about detection limits."""
from bisect import bisect_left, bisect_right
import math

import numpy as np

from . import spectral_bands


def settings(options):
    raw=options.get("noise_window")
    if raw is None:
        return None
    if (options["mode"] not in ("bands","polar") or not isinstance(raw,dict) or
            set(raw)!={"lo","hi","minimum"}):
        raise ValueError("信噪筛查仅用于积分窗或偏振拉曼，请填写无峰窗起止和最低信噪比。")
    lo=spectral_bands.numeric(raw["lo"],"无峰窗起点")
    hi=spectral_bands.numeric(raw["hi"],"无峰窗终点")
    minimum=spectral_bands.numeric(raw["minimum"],"最低信噪比")
    if hi<=lo or minimum<=0:
        raise ValueError("无峰窗终点须高于起点，最低信噪比须为正。")
    for _,band in windows(options):
        if not (hi<band["lo"] or lo>band["hi"]):
            raise ValueError("无峰窗不能与主窗或对照窗重叠或共用端点。")
    return dict(lo=lo,hi=hi,minimum=minimum)


def windows(options):
    cfg=spectral_bands.settings(options)
    cfg["baseline"]="linear"
    yield "主窗",cfg
    extra=options.get("secondary")
    if extra is not None:
        if not isinstance(extra,dict):
            raise ValueError("对照窗参数无效。")
        yield "对照窗",spectral_bands.settings({**cfg,"lo":extra.get("lo"),"hi":extra.get("hi")})


def noise_sd(x,y):
    # Linear regression with intercept. Residual standard deviation uses n-p,
    # p=2. https://www.itl.nist.gov/div898/handbook/pmd/section4/pmd431.htm
    with np.errstate(over="raise",invalid="raise",divide="raise"):
        t=np.asarray(x,dtype=float)
        v=np.asarray(y,dtype=float)
        t=(t-t[0])/(t[-1]-t[0])
        t-=t.mean()
        centered=v-v.mean()
        residual=centered-t*((t@centered)/(t@t))
        sd=math.sqrt(float(residual@residual)/(len(x)-2))
        if not math.isfinite(sd) or sd<=64*np.finfo(float).eps*float(np.max(abs(v))):
            raise ValueError("无峰窗残差为零或低于数值分辨率，无法估计噪声")
        return sd


def screen(xs,ys,meta,channel,options,row):
    """Return reason to omit this record from statistics. Preserve row evidence."""
    noise=options["noise_window"]
    lo,hi=noise["lo"],noise["hi"]
    quality=meta.get("quality") or {}
    filled=set()
    if quality.get("missing_policy")=="interpolate":
        col=quality["channels"][channel]["column"]
        filled={c["x"] for c in quality.get("corrections",[]) if c["column"]==col}
    if filled:
        keep=np.array([x not in filled for x in xs],dtype=bool)
        xs,ys=np.asarray(xs)[keep],np.asarray(ys)[keep]
        row["筛查忽略插值点数"]=len(filled)
    i,j=bisect_left(xs,lo),bisect_right(xs,hi)
    row.update({"无峰窗起点":lo,"无峰窗终点":hi,"无峰窗实测点数":j-i,"最低 S/N":noise["minimum"],
                "原谱单位":(meta.get("conditions") or {}).get("intensity_unit") or "未知"})
    if lo<xs[0] or hi>xs[-1] or j-i<8:
        return "无峰窗未被实测范围完整覆盖或不足 8 个实测点"
    try:
        sd=noise_sd(xs[i:j],ys[i:j])
        row["原谱噪声 σ"]=sd
        reasons=[]
        for label,band in windows(options):
            reading=spectral_bands.measure(xs,ys,**band)
            height=reading["height"]
            ratio=spectral_bands.quotient(height,sd)
            row["原谱"+label+"峰高"]=height
            row[label+" S/N"]=ratio
            if reading["note"]:
                reasons.append(label+reading["note"])
            elif ratio is None or ratio<noise["minimum"]:
                reasons.append(label+" S/N 不可用或低于阈值")
        return "、".join(reasons)
    except (FloatingPointError,OverflowError):
        return "原谱筛查数值溢出，请核对单位"
    except ValueError as exc:
        return str(exc)


def processing(p):
    """Compare only settings that change the selected signal."""
    values=[]
    if p.get("spikes")=="repair":
        values.extend(["repair",p["sigma"]])
        if p.get("spike_review"):
            values.append(("manual", tuple(item["x"] for item in p["spike_review"]["repair"])))
    if p.get("step"):
        values.extend(["step",p["step"]])
    if p["smooth"]!="none":
        values.append(p["smooth"])
        if p["smooth"]!="haar":
            values.append(p["window"])
    if p["baseline"]!="none":
        values.append(p["baseline"])
        if p["baseline"] in ("poly","adaptive"):
            values.append(p["degree"])
    if p["normalize"]!="none":
        values.append(p["normalize"])
    return tuple(values) or None


def comparability(selected,kind,warnings,*,polar):
    fields={"instrument":"仪器"}
    if kind=="raman":
        fields.update(laser_nm="激发波长",power_mw="激光功率",integration_s="积分时间")
    if kind in ("ir","uvvis"):
        fields["path_mm"]="光程"
    missing=[]
    conflicts=[]
    for key,label in fields.items():
        values={entry.get("conditions",{}).get(key) for entry in selected}
        if None in values:
            missing.append(label)
        if len(values-{None})>1:
            conflicts.append(label)
    if missing:
        warnings.append("部分记录缺少"+"、".join(missing)+"，请复核原始测量条件。")
    if len({entry.get("processing") for entry in selected})>1:
        conflicts.append("预处理方法或参数")
    if conflicts:
        issue="、".join(conflicts)+"不一致"
        if polar:
            raise ValueError(issue+"，请统一条件后再绘制偏振强度图。")
        warnings.append(issue+"，停用跨谱峰高比、面积比与强度汇总。双窗比值仅供逐谱复核。")
    return not conflicts
