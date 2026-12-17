"""Load XY spectral scans from a table and map one physical band."""
from collections import defaultdict
import math

from . import analysis,grid_plots,spectral_bands

METRICS={"position":"峰位","height":"峰高","area":"积分面积","width":"半高宽"}


def read(asset,params):
    it=iter(analysis.tabular(asset["content"],asset["suffix"]))
    layout=params["layout"]
    header=next(it,None) if params["header"] else None
    cols=[n-1 for n in params["columns"]]
    if layout=="wide":
        if not header or len(header)<5:
            raise ValueError("宽表需有表头，前两列为 X、Y，其后至少三个光谱坐标。")
        try:
            axis=[analysis.finite(s) for s in header[2:]]
        except ValueError:
            raise ValueError("宽表第 3 列起的表头需为光谱横坐标数值。") from None
    scans=defaultdict(list)
    count=0
    for n,row in enumerate(it,start=1+int(params["header"])):
        try:
            if layout=="wide":
                if len(row)!=len(header):
                    raise ValueError
                x,y=map(analysis.finite,row[:2])
                if (x,y) in scans:
                    raise ValueError(f"第 {n} 行重复位置。")
                readings=list(zip(axis,map(analysis.finite,row[2:])))
            else:
                x,y,s,v=[analysis.finite(row[k]) for k in cols]
                readings=[(s,v)]
        except (IndexError,ValueError,OverflowError):
            raise ValueError(f"第 {n} 条表格记录缺值、重复位置或列映射错误，请核对输入。") from None
        count+=len(readings)
        if count>1500000 or ((x,y) not in scans and len(scans)>=100000):
            raise ValueError("单张图最多 150 万个读数和 10 万个测点，请拆分扫描区域。")
        scans[x,y].extend(readings)
    if not scans:
        raise ValueError("没有可用的扫描读数。")
    return scans,count


def calculate(asset,options):
    kind=options.get("technique")
    space=options.get("space")
    unit=options.get("unit")
    metric=options.get("metric","position")
    layout=options.get("layout","long")
    header=options.get("header",True)
    if kind not in ("raman","ir","uvvis") or space not in ("μm","mm","nm","px"):
        raise ValueError("请明确光谱技术和测点坐标单位。")
    if not isinstance(unit,str) or not 1<=len(unit.strip())<=32 or not unit.isprintable():
        raise ValueError("请填入强度单位，例如 counts、a.u. 或 %T。")
    if metric not in METRICS or layout not in ("long","wide") or type(header) is not bool:
        raise ValueError("面扫描模式或指标无效。")
    cols=options.get("columns",[1,2,3,4]) if layout=="long" else [1,2]
    if (not isinstance(cols,list) or len(cols)!=(4 if layout=="long" else 2)
        or any(type(n) is not int or not 1<=n<=4096 for n in cols) or len(set(cols))!=len(cols)):
        raise ValueError("请给 X、Y、光谱坐标和强度分别指定不同的列号，从 1 起。")
    config=grid_plots.options(options)
    window=spectral_bands.settings(options)
    params=dict(technique=kind,space=space,unit=unit.strip(),metric=metric,
                layout=layout,header=header,columns=cols,**config,**window)
    scans,count=read(asset,params)
    points={}
    rows=[]
    missing=0
    for (x,y),values in sorted(scans.items(),key=lambda e:e[0][::-1]):
        values.sort()
        xs,ys=zip(*values)
        if any(a==b for a,b in zip(xs,xs[1:])):
            raise ValueError(f"测点 ({x:g}, {y:g}) 有重复的光谱横坐标。")
        if kind=="uvvis" and xs[0]<=0:
            raise ValueError("波长必须为正。")
        try:
            band=spectral_bands.measure(xs,ys,**window)
        except ValueError as exc:
            band=dict(position=None,width=None,height=None,area=None,note=str(exc),count=0)
        if band["note"]:
            missing+=1
        points[x,y]=band[metric]
        rows.append({"X":x,"Y":y,"峰位":band["position"],"峰高":band["height"],"积分面积":band["area"],
                     "半高宽":band["width"],"窗内点数":band["count"],"窗口提示":band["note"]})
    warnings=[f"{missing} 处窗口需复核，具体原因见逐点表。"] if missing else []
    spec="nm" if kind=="uvvis" else "cm⁻¹"
    units=dict(position=spec,width=spec,height=unit,area=unit+" · "+spec)
    labels=[f"X ({space})",f"Y ({space})",f"{METRICS[metric]} ({units[metric]})"]
    data=dict(rows=rows,warnings=warnings,scan=dict(technique=kind,axis=analysis.AXIS[kind],
              unit=unit,spectral_unit=spec,space=space,readings=count,metric=metric))
    grid_plots.attach(data,points,labels,config)
    data["summary"]=f'{METRICS[metric]}面扫描 · {count} 个读数 · '+data["summary"]
    return params,data
