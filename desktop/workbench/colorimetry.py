"""Offline transmittance colorimetry with byte-verified CIE tables; no chromatic adaptation."""
from hashlib import sha256
from io import BytesIO
import json
import math
import re
import unicodedata
from pathlib import Path

import numpy as np

from . import analysis
from .store import input_record
from .xrd_phases import bounded

OP="colorimetry"
DATA=Path(__file__).resolve().parents[1]/"assets"/"cie"
TABLES={
    "2":("CIE_xyz_1931_2deg","xvudnb9b","fa663e3535a7e0763a745993a1f0a192eb0275ac46ad2d1befd7626841e713c1"),
    "10":("CIE_xyz_1964_10deg","sqksu2n5","1b27fd4e8ca1167b47c3a6aee3aafe56abc57eae51fa20032cb83704224a27dc"),
    "D65":("CIE_std_illum_D65","hjfjmt59","e76f210bffff3d552ef7113025da5f325d5dfec200dd4b878b1a2f3a507032cb"),
    "D50":("CIE_std_illum_D50","etgmuqt5","b23049c6f7b266c1c1fbe147aa271e8930ca02d6e569c5ae1804c036faea4193"),
    "A":("CIE_std_illum_A_1nm","8jsxjrsn","61ef23fe146b8b665c74706717ab28cec7db6c9022993490bdc71991f43cb59b")
}
RANGES={"full":(360,830),"visible":(380,780)}


def reference(key):
    stem,doi,digest=TABLES[key]
    path=DATA/(stem+".csv")
    try:
        raw=path.read_bytes()
    except OSError:
        raise ValueError(f"本机缺少 {path.name}，请检查离线组件。") from None
    if sha256(raw).hexdigest()!=digest:
        raise ValueError(f"CIE 参考表 {path.name} 校验失败，已停止计算。")
    arr=np.loadtxt(BytesIO(raw),delimiter=",")
    if key=="10":
        # Metadata: zbar_10 wavelength_last=559, extrapolationMethod=zero.
        arr[arr[:,0]>=560,3]=0.
    arr=arr[(arr[:,0]>=360)&(arr[:,0]<=830)]
    if not np.array_equal(arr[:,0],np.arange(360,831)) or not np.all(np.isfinite(arr)):
        raise ValueError("CIE 参考表的波长或数据不完整。")
    return arr[:,1:],dict(file=path.name,doi="10.25039/CIE.DS."+doi,sha256=digest)


def lab(xyz,white):
    d=6/29
    def f(t):
        return t**(1/3) if t>d**3 else t/(3*d*d)+4/29
    a,b,c=(f(s/w) for s,w in zip(xyz,white))
    return [116*b-16,500*(a-b),200*(b-c)]


def xy(xyz):
    total=math.fsum(xyz)
    return [xyz[0]/total,xyz[1]/total] if total>0 else [None,None]


def check_units(axis,channel,declared,unit):
    """Reject explicit conflicts without assuming bare channel IDs are units."""
    def normalize(text):
        return unicodedata.normalize("NFKC",str(text or "")).lower().replace("–","-").replace("−","-")
    axis=normalize(axis)
    if re.search(r"(?<![a-z])(?:wavenumbers?|μm|um|mm|å|angstroms?|ev|thz|hz|cm\s*\^?\s*-1)(?![a-z])|微米|毫米|波数",axis):
        raise ValueError("色度积分要求波长为 nm，请先转换横坐标单位。")
    for raw,is_unit in ((declared,True),(channel,False)):
        text=normalize(raw).strip()
        compact="".join(text.split())
        if ((is_unit and text=="a") or
                re.search(r"(?<![a-z])(?:abs(?:orbance)?|o\.?d\.?|reflectance|%r|r%|counts?)(?![a-z])"
                          r"|吸光度|反射率|光密度|计数",text)):
            raise ValueError("所选通道或记录的纵轴单位不是透过率。")
        transmission=re.search(r"(?<![a-z])t(?![a-z])|透过|transmittance",text)
        percent=(compact in ("%","percent","透过率百分数","0-100") or
                 (transmission and ("%" in text or "0-100" in compact)))
        fraction=(compact in ("fraction","0-1") or
                  (transmission and re.search(r"(?<![0-9])0-1(?![0-9])",compact)))
        if (percent and unit!="percent") or (fraction and unit!="fraction"):
            raise ValueError("所选通道或记录的透过率单位与选项不符。")


def measured_series(asset,options,meta,unit):
    """Check coverage on measured points, excluding import-time gap fills."""
    curve=large=None
    if asset["suffix"] in analysis.TEXT:
        from .large_spectrum import read
        large=read(asset["content"],asset["kind"],asset.get("mapping"))
        curve=large.curve if large else analysis.parse_curve(asset["content"],asset.get("mapping"))
    if large:
        channel=options.get("channel",0)
        xs,ys,label=large.select(channel)
    else:
        xs,ys,label,channel=analysis.selected_series(asset,options,curve)
    axis=curve.header[curve.x] if curve else meta.get("source_axis")
    check_units(axis,label,meta.get("conditions",{}).get("intensity_unit"),unit)
    missing=set()
    if curve and curve.policy=="interpolate":
        missing={c["x"] for c in curve.corrections if c["column"]==curve.ys[channel]+1}
        if missing:
            keep=np.array([x not in missing for x in xs],dtype=bool)
            xs,ys=np.asarray(xs)[keep],np.asarray(ys)[keep]
    return xs,ys,channel,missing


def check_settings(options):
    observer=options.get("observer")
    lamp=options.get("illuminant")
    unit=options.get("unit")
    mode=options.get("range")
    if observer not in ("2","10") or lamp not in ("A","D50","D65"):
        raise ValueError("请明确指定标准光源和 2° 或 10° 标准观察者。")
    if unit not in ("percent","fraction") or mode not in ("full","visible"):
        raise ValueError("请明确指定透过率单位及积分波段。")
    return observer,lamp,unit,mode


def optical_path(value,recorded):
    path=bounded(value,"光程 (mm)",1e-6,1e5)
    if recorded is not None:
        actual=bounded(recorded,"原件光程 (mm)",1e-6,1e5)
        if not math.isclose(actual,path,rel_tol=1e-6):
            raise ValueError("光程与原件记录不一致。")
    return path


def calculate(asset,options):
    if asset["kind"]!="uvvis" or not isinstance(options,dict):
        raise ValueError("请选择 UV–Vis–NIR 透过率原件。")
    input_record(asset)
    observer,lamp,unit,mode=check_settings(options)
    meta=json.loads(asset["metadata"])
    path=optical_path(options.get("path_mm"),meta.get("conditions",{}).get("path_mm"))
    if options.get("confirmed") is not True:
        raise ValueError("请核对参比、透过率、波长单位与成像条件，排除发光贡献。")
    xs,ys,channel,missing=measured_series(asset,options,meta,unit)
    lo,hi=RANGES[mode]
    if xs[0]>lo or xs[-1]<hi:
        raise ValueError(f"透过谱需覆盖 {lo}–{hi} nm，不外推未测波段。")
    a=max(0,int(np.searchsorted(xs,lo,side="right"))-1)
    b=int(np.searchsorted(xs,hi))+1
    xx=np.asarray(xs[a:b],dtype=float)
    yy=np.asarray(ys[a:b],dtype=float)/(100 if unit=="percent" else 1)
    if np.min(yy)<0 or np.max(yy)>1:
        raise ValueError("所需采样点的透过率超出物理范围，请核对暗电流、参比和单位。")
    gap=float(np.max(np.diff(xx)))
    if gap>5.000001:
        raise ValueError("积分区内采样间距超过 5 nm，请补测缺口或提供更密的透过谱。")
    cmf,observer_ref=reference(observer)
    spd,lamp_ref=reference(lamp)
    refs=[observer_ref,lamp_ref]
    if "references" in options and options["references"]!=refs:
        raise ValueError("参考表版本与原记录不同，请新建分析。")
    grid=np.arange(lo,hi+1)
    inds=grid-360
    transmission=np.interp(grid,xx,yy)
    weights=cmf[inds,:]*spd[inds,:]
    weights*=100/math.fsum(weights[:,1])
    parts=weights*transmission[:,None]
    xyz=list(map(math.fsum,parts.T))
    white=list(map(math.fsum,weights.T))
    chroma=xy(xyz)
    white_xy=xy(white)
    values=lab(xyz,white)
    warnings=["实验性透射色。以同光源和观察者的完全透射体为白点，Yₙ = 100。光程仅作条件记录，不外推厚度或实物外观。",
              "假定样品无发光贡献。荧光、散射、方向和切工可能影响外观，不据此鉴定。"]
    if mode=="visible":
        warnings.append("仅积分 380–780 nm，白点也按该区间归一。属于截断估算，勿与全波段结果混用。")
    if any(xx[0]<=x<=xx[-1] for x in missing):
        warnings.append("所选通道含导入时的插值点。积分和间距检查仅使用原始实测点，按波长线性插值。")
    if gap>1.000001:
        warnings.append("实测间隔大于 1 nm，线性插值不能恢复窄带结构。")
    if chroma[0] is None:
        warnings.append("透射三刺激值均为零，色度坐标无定义。")
    if unit=="percent" and np.max(yy)<=.01:
        warnings.append("透过率不超过 1%，请复核比例与百分数是否混淆。")
    if observer=="10":
        warnings.append("按 CIE 元数据将 1964 观察者的 z̄ 在 559 nm 以上置零。")
    params=dict(observer=observer,illuminant=lamp,unit=unit,path_mm=path,channel=channel,
                range=mode,confirmed=True,references=refs)
    locus=cmf[:,:2]/cmf.sum(axis=1)[:,None]
    view=dict(xyz=xyz,xy=chroma,white=white,white_xy=white_xy,lab=values,
              locus=locus.tolist(),illuminant=lamp,observer=observer,
              grid=grid.tolist(),transmission=transmission.tolist(),contributions=parts.tolist())
    columns=("对象","X","Y","Z","x","y","L*","a*","b*")
    rows=[dict(zip(columns,["样品",*xyz,*chroma,*values])),
          dict(zip(columns,["参比白",*white,*white_xy,100.,0.,0.]))]
    summary=f"{lamp} · {observer}° · {path:g} mm · {lo}–{hi} nm · L* {values[0]:.4f}"
    if mode=="visible":
        summary+=" · 截断估算"
    return params,dict(summary=summary,rows=rows,warnings=warnings,colorimetry=view,
                       metrics={"积分点数":len(grid),"原谱最大间隔 (nm)":gap})


def draw(fig,data,cfg):
    v=data["colorimetry"]
    locus=np.array(v["locus"])
    color="black" if cfg["mono"] else "#1758D1"
    accent="black" if cfg["mono"] else "#B44813"
    ax,curve=fig.subplots(2,1,gridspec_kw={"height_ratios":[3,1]})
    ax.plot(*locus.T,color=color,lw=cfg["line"])
    ax.plot(*locus[[0,-1]].T,ls="--",color=".4",lw=cfg["line"])
    ax.set(xlim=(-.025,.85),ylim=(-.05,.96),xlabel="x",ylabel="y",aspect="equal")
    for wl in (450,480,500,520,540,560,580,600,630):
        pt=locus[wl-360]
        left=wl in (450,520)
        offset=(-6,-2) if wl==450 else (-3,3) if left else (5,0) if wl in (480,500) else (3,1)
        ax.annotate(str(wl),pt,xytext=offset,textcoords="offset points",
                    ha="right" if left else "left",fontsize=max(5,cfg["font"]-2))
    ax.plot(*v["white_xy"],marker="o",mfc="none",mec=color,ms=8,label=v["illuminant"]+" 白点")
    if v["xy"][0] is not None:
        ax.plot(*v["xy"],marker="+",color=accent,ms=7,label="样品")
    ax.grid(alpha=.22)
    if cfg["legend"]:
        ax.legend(loc="upper right",fontsize=max(5,cfg["font"]-1))
    ax.set_title(f"CIE {v['observer']}° · {v['illuminant']}")
    curve.plot(v["grid"],np.array(v["transmission"])*100,color=color,lw=cfg["line"])
    curve.set(xlabel="波长 (nm)",ylabel="T (%)",ylim=(-2,102))
    if cfg["reverse"]:
        curve.invert_xaxis()
