"""Table adapters, traceable exports and controls for pressure research."""
import csv
from io import StringIO
import json
import re

import numpy as np

from . import pressure_eos, pressure_tensor, pressure_plots

_P = {"GPa":1., "MPa":.001, "kbar":.1}
_VOL = {"A3":1., "nm3":1000.}
_CELL = ("a", "b", "c", "alpha", "beta", "gamma")


def methods():
    from .research import Method, field
    p_column = ("P_GPa", "P_MPa", "pressure", "P", "压力", "压力 (GPa)")
    p_unit = field("p_unit", "压力单位", "choice", "GPa", choices={k:k for k in _P})
    pressure = (
        field("pressure", "压力列", aliases=p_column),
        field("volume", "晶胞体积列", aliases=("V_A3","V","volume","体积","体积 (Å³)")),
        p_unit,
        field("v_unit", "体积单位", "choice", "A3", choices={"A3":"Å³", "nm3":"nm³"}),
        field("weighting", "误差模型", "choice", "auto", group="权重与分段", choices={
            "auto":"按所选不确定度，未选时等权", "absolute":"已知绝对标准不确定度",
            "relative":"相对权重，残差估计方差", "equal":"等权，残差估计方差"}),
        field("sigma_p", "压力标准不确定度", optional=True, aliases=("sigma_P_GPa","sigma_P","u(P)"),
              group="权重与分段", help="与压力同单位，输入正的 1σ。"),
        field("sigma_v", "体积标准不确定度", optional=True, aliases=("sigma_V_A3","sigma_V","u(V)"),
              group="权重与分段", help="与体积同单位，按独立误差传播到压力。"),
        field("split", "分界压力", "number", optional=True, group="权重与分段",
              help="使用上方压力单位。留空仅拟合全区间，分段后每组至少 4 个不同测点。"),
        field("boundary", "分界点归属", "choice", "lower",
              choices={"lower":"低压段含分界点","upper":"高压段含分界点"}, group="权重与分段"),
        field("confidence", "联合置信水平", "choice", "95", group="绘图",
              choices={q:q+"%" for q in ("68.27","90","95","99")}),
        field("view", "图件", "choice", "both", group="绘图",
              choices={"both":"拟合、残差与椭圆","fit":"状态方程与残差","ellipse":"K₀–K′ 联合置信椭圆"}),
    )
    strain = (
        field("mode", "张量", "choice", "auto", choices={
            "auto":"按温压序列识别",
            "pressure":"等温压缩性","thermal":"等压热膨胀","both":"热膨胀和压缩性对照"}),
        field("temperature","温度列",optional=True,aliases=("T_K","T","temperature","温度","温度 (K)")),
        field("pressure","压力列",optional=True,aliases=p_column),
        field("t_unit","温度单位","choice","K",choices={"K":"K", "C":"°C"}),
        p_unit,
        *(field(key, title, group="晶胞参数", aliases=(key,title,alias))
          for key,title,alias in zip(_CELL,("a","b","c","α","β","γ"),
                                     ("a_A","b_A","c_A","alpha_deg","beta_deg","gamma_deg"),strict=True)),
        field("length_unit","边长单位","choice","A",choices={"A":"Å", "nm":"nm"},group="晶胞参数"),
        field("model","参数对温度或压力的拟合","choice","linear",group="取值条件",choices={
            "linear":"六参数线性", "ab2":"a、b 二次，其余线性","quadratic":"六参数二次"}),
        field("t_ref","参考温度","number",optional=True,group="取值条件",
              help="按输入温度单位。对照模式下也是等温压缩的固定温度。"),
        field("p_ref","参考压力","number",optional=True,group="取值条件",
              help="按输入压力单位。对照模式下也是热膨胀的固定压力。"),
        field("p_second","对照压力","number",optional=True,group="取值条件",
              help="按输入压力单位。对照时可增加第二个压缩性曲面。"),
        field("azimuth","方位角 (°)","number",-55,low=-360,high=360,group="视图"),
        field("elevation","仰角 (°)","number",26,low=-89,high=89,group="视图"),
    )
    return {
        "eos_fit":Method("压力–体积状态方程与置信椭圆", (61,62), pressure, eos, pressure_plots.draw_eos,
            "同一温度下的 P、V 列。三阶 Birch–Murnaghan 拟合 P(V)，可分段比较。"
            "输入 1σ，未提供误差时按残差估计。",height=pressure_plots.eos_height,attachments=eos_files),
        "strain_tensor":Method("热膨胀与压缩性张量", (65,), strain, strain_run, pressure_plots.draw_tensor,
            "选择温度或压力与同一晶胞设置的六参数，角度用度。多条等温或等压线请指定固定温压。"
            "线性至少 3 个条件，二次至少 4 个。",height=pressure_plots.tensor_height,attachments=tensor_files),
    }


def _column(ctx, key, what, factor=1., offset=0., *, low=None, high=None):
    from .research import numeric
    return np.array([numeric(row[key], f"第 {n} 行{what}",low=low,high=high)*factor+offset
                     for n,row in enumerate(ctx.rows,2)])


def _unit(title, family, expected):
    if not title:
        return
    tokens = {"p":{"mpa":"MPa","gpa":"GPa","kbar":"kbar","pa":"Pa","bar":"bar","kpa":"kPa","mbar":"mbar"},
              "v":{"a3":"A3","å3":"A3","nm3":"nm3","pm3":"pm3","cm3":"cm3"},
              "t":{"k":"K","°c":"C","celsius":"C","c":"C","℃":"C"},
              "a":{"å":"A","nm":"nm","pm":"pm"},
              "angle":{"deg":"deg","°":"deg","rad":"radian","弧度":"radian"}}[family]
    norm = title.casefold().replace("^","").replace("³","3")
    if family=="a" and expected!="A" and re.search(r"[\s_(\[]a[\s)\]]*$",norm):
        raise ValueError(f"列“{title}”的标注为 Å，请检查边长单位。")
    for token, unit in tokens.items():
        if re.search(r"(?<![a-z])"+re.escape(token)+r"(?![a-z0-9])", norm) and unit!=expected:
            raise ValueError(f"列“{title}”与选择的单位不符，请检查后再计算。")


def eos(ctx, params):
    p_multiplier, v_multiplier = _P[params["p_unit"]], _VOL[params["v_unit"]]
    for tag in ("pressure","sigma_p"):
        _unit(params.get(tag),"p",params["p_unit"])
    for tag in ("volume","sigma_v"):
        _unit(params.get(tag),"v",params["v_unit"])
    p = _column(ctx,params["pressure"],"压力",p_multiplier,low=-1e6,high=1e9)
    v = _column(ctx,params["volume"],"体积",v_multiplier,low=1e-9,high=1e12)
    weighting = params["weighting"]
    supplied = any(params.get(key) for key in ("sigma_p","sigma_v"))
    if weighting=="auto":
        weighting = "absolute" if supplied else "equal"
    notes = []
    sp = sv = None
    if weighting=="equal":
        if supplied:
            notes.append("已选等权，标准不确定度列不参与拟合。")
    elif not supplied:
        raise ValueError("加权拟合需要至少一列压力或体积的标准不确定度。")
    else:
        if "sigma_p" in params:
            sp = _column(ctx,params["sigma_p"],"压力标准不确定度",p_multiplier,low=1e-15,high=1e10)
        if "sigma_v" in params:
            sv = _column(ctx,params["sigma_v"],"体积标准不确定度",v_multiplier,low=1e-15,high=1e10)
    split = params.get("split")
    groups = []
    lower = np.ones(len(p),dtype=bool)
    if split is not None:
        split *= p_multiplier
        if not min(p)<split<max(p):
            raise ValueError("分界压力须在实测最小值和最大值之间。")
        lower = p<=split if params["boundary"]=="lower" else p<split
        groups.extend([("低压段",lower),("高压段",~lower)])
    groups.append(("全区间",np.ones(len(p),dtype=bool)))
    level = float(params["confidence"])/100
    rows, fits = [], []
    for label, mask in groups:
        try:
            result = pressure_eos.fit(v[mask],p[mask],None if sp is None else sp[mask],
                                      None if sv is None else sv[mask],
                                      absolute=weighting=="absolute",confidence=level)
        except (ValueError,np.linalg.LinAlgError,ArithmeticError) as exc:
            raise ValueError(f"{label}拟合失败。{exc}") from exc
        if not result["ellipse"] and params["view"]=="ellipse":
            raise ValueError(f"{label}协方差不可用，不能绘制置信椭圆。请检查测量误差，或仅绘制状态方程与残差。")
        notes.extend(f"{label} · {msg}" for msg in result.pop("warnings"))
        result.update(label=label, indices=np.flatnonzero(mask).tolist())
        rows.append({"区间":label,"点数":result["n"],"V₀ (Å³)":result["v0"],"u(V₀) (Å³)":result["esd"][0],
                     "K₀ (GPa)":result["k0"],"u(K₀) (GPa)":result["esd"][1],
                     "K′":result["kp"],"u(K′)":result["esd"][2],"ρ(K₀,K′)":result["correlation"],
                     "压力 RMSE (GPa)":result["rms"]})
        fits.append(result)
    method = {"absolute":"已知绝对误差","relative":"相对权重","equal":"等权"}[weighting]
    if sv is not None:
        method += "，体积误差按有效方差迭代"
    info = dict(pressure=p.tolist(), volume=v.tolist(), fits=fits, weighting=weighting, confidence=level,
                split=split, boundary=params["boundary"], view=params["view"],
                sigma_p=None if sp is None else sp.tolist(),sigma_v=None if sv is None else sv.tolist())
    note = f"三阶 Birch–Murnaghan P(V) · {method}。ΔP 为观测减拟合。K₀ 与 K′ 采用 {100*level:g}% 线性化联合置信区间。"
    if split is not None:
        note += f" {split:g} GPa 归入{'低' if params['boundary']=='lower' else '高'}压段。"
    return dict(rows=rows, summary=f"{len(p)} 点 · {len(fits)} 组 · 全区间 K₀ = {fits[-1]['k0']:.6g} GPa",
                axis=note,warnings=notes,eos=info)


def _fixed(values, target, unit, control, notes, minimum):
    distinct = np.unique(values)
    if target is None and len(distinct)>1:
        # Repeated trials at a single setting do not make an isotherm or an
        # isobar. A crossed series is identifiable only with one valid level.
        pairs = np.unique(np.column_stack([values,control]), axis=0)
        levels, counts = np.unique(pairs[:,0], return_counts=True)
        valid = levels[counts>=minimum]
        if len(valid)!=1:
            raise ValueError(f"同表含多个{unit}。请指定固定{unit}，避免跨条件拟合。")
        target = float(valid[0])
        suffix = "GPa" if unit=="压力" else "K"
        notes.append(f"仅有一组满足测点数，自动固定{unit}为 {target:g} {suffix}。")
    ref = target if target is not None else float(values[0])
    keep = np.isclose(values,ref,rtol=1e-10,atol=1e-12)
    if not keep.any():
        raise ValueError(f"没有对应固定{unit}的观测记录。")
    return keep,ref


def strain_run(ctx, params):
    mode, m = params["mode"], params["model"]
    _unit(params.get("temperature"),"t",params["t_unit"])
    _unit(params.get("pressure"),"p",params["p_unit"])
    offset = 273.15 if params["t_unit"]=="C" else 0
    fp = _P[params["p_unit"]]
    t = (_column(ctx,params["temperature"],"温度",offset=offset,low=-offset,high=1e6)
         if "temperature" in params else None)
    p = (_column(ctx,params["pressure"],"压力",fp,low=-1e6,high=1e9)
         if "pressure" in params else None)
    if mode=="auto":
        want_t = t is not None and np.ptp(t)>0
        want_p = p is not None and np.ptp(p)>0
        if not (want_t or want_p):
            raise ValueError("请选择变化的温度列或压力列。")
    else:
        want_t, want_p = mode!="pressure", mode!="thermal"
        if (want_t and t is None) or (want_p and p is None):
            raise ValueError("热膨胀需要温度列，压缩性需要压力列。对照模式请同时指定两列。")
    if not want_p and "p_second" in params:
        raise ValueError("对照压力只适用于压缩性计算。")
    t0 = params["t_ref"]+offset if "t_ref" in params else None
    p0 = params["p_ref"]*fp if "p_ref" in params else None
    if t is None and t0 is not None or p is None and p0 is not None:
        raise ValueError("参考温压要与对应的原表列核对，请选择该列或清空参考值。")
    for key in _CELL[:3]:
        _unit(params[key],"a",params["length_unit"])
    for key in _CELL[3:]:
        _unit(params[key],"angle","deg")
    fa = 10 if params["length_unit"]=="nm" else 1
    cells = np.column_stack([_column(ctx,params[k],k,fa if i<3 else 1,low=0,high=1e6)
                             for i,k in enumerate(_CELL)])
    count = len(cells)
    tmask, pmask = np.ones(count,dtype=bool),np.ones(count,dtype=bool)
    groups, notes, rows = [], [], []
    minimum = 3 if m=="linear" else 4
    if want_t and p is not None:
        tmask,p0 = _fixed(p,p0,"压力",t,notes,minimum)
    if want_p and t is not None:
        pmask,t0 = _fixed(t,t0,"温度",p,notes,minimum)
    if want_t:
        target = float(np.median(t[tmask])) if t0 is None else t0
        groups.append(("thermal",t,tmask,[target],"热膨胀",p0))
    if want_p:
        targets = [float(min(p[pmask])) if p0 is None else p0]
        if "p_second" in params:
            targets.append(params["p_second"]*fp)
        groups.append(("pressure",p,pmask,targets,"压缩性",t0))
    selected, runs = np.zeros(count,dtype=bool),[]
    for kind,x,mask,targets,title,fixed in groups:
        selected |= mask
        try:
            result = pressure_tensor.series(x[mask],cells[mask],targets,kind,m)
        except (ValueError,ArithmeticError,np.linalg.LinAlgError) as exc:
            raise ValueError(f"{title}计算失败。{exc}") from exc
        result.update(indices=np.flatnonzero(mask).tolist(),fixed=fixed)
        runs.append(result)
        for s in result["surfaces"]:
            condition = f"{s['target']:.8g} " + ("K" if kind=="thermal" else "GPa")
            s["label"] = condition
            factor = 1e6 if kind=="thermal" else 1e3
            unit = "10⁻⁶ K⁻¹" if kind=="thermal" else "TPa⁻¹"
            if any(a["degenerate"] for a in s["axes"]):
                notes.append(f"{condition} 主值相同或近简并，省略相应的非唯一主轴。")
            if not max(abs(a["value"]) for a in s["axes"])>1e-13:
                notes.append(f"{condition} 系数接近零，不绘制虚假的方向曲面。")
            for i,axis in enumerate(s["axes"],1):
                vx,vy,vz = axis["direction"] or (None,)*3
                rows.append({"类型":title,"条件":condition,"主轴":f"e{i}","主值":axis["value"]*factor,
                             "单位":unit,"方向 X":vx,"方向 Y":vy,"方向 Z":vz,
                             "体积系数":s["trace"]*factor,"说明":"简并" if axis["degenerate"] else ""})
    skipped = int((~selected).sum())
    if skipped:
        notes.append(f"{skipped} 行不在所选恒温或恒压条件内，未参与拟合。")
    info = dict(series=runs, azimuth=params["azimuth"], elevation=params["elevation"],
                cells=cells.tolist(), temperatures=None if t is None else t.tolist(),
                pressures=None if p is None else p.tolist())
    return dict(rows=rows,warnings=notes,strain=info,
                summary=f"{int(selected.sum())}/{count} 行 · {len(rows)//3} 个张量 · 正交参考系",
                axis="等权拟合六个晶胞参数。X ∥ a*，Z ∥ c，Y = Z × X。取主值由大到小，压缩为正。"
                     "曲面半径为方向系数绝对值。负值另标明，简并主轴不唯一。")


def _csv(rows):
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    for row in rows:
        writer.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")) else v
                         for v in row])
    return stream.getvalue().encode("utf-8-sig")


def eos_files(data):
    info = data["eos"]
    points = [["区间","原表行","P_GPa","V_A3","sigma_P_GPa","sigma_V_A3","P_fit_GPa","P_obs_minus_fit_GPa",
               "sigma_effective_or_relative","weight"]]
    cov = [["区间","参数顺序","V0_A3","K0_GPa","Kprime"]]
    ellipses = [["区间","联合水平","分布","K0_GPa","Kprime"]]
    curves = [["区间","P_fit_GPa","V_fit_A3"]]
    for fit in info["fits"]:
        label = fit["label"]
        for j,i in enumerate(fit["indices"]):
            sigma = fit["sigma"][j]
            points.append([label,i+2,info["pressure"][i],info["volume"][i],
                           *(info[k][i] if info[k] is not None else None for k in ("sigma_p","sigma_v")),
                           fit["predicted"][j],fit["residuals"][j],sigma,1/sigma**2])
        if fit["covariance"] is not None:
            cov.extend([label,k,*r] for k,r in zip(("V0_A3","K0_GPa","Kprime"),fit["covariance"],strict=True))
        if fit["ellipse"]:
            ellipses.extend([label,info["confidence"],fit["ellipse"]["distribution"],*q]
                            for q in fit["ellipse"]["points"])
        curves.extend([label,*q] for q in fit["curve"])
    out = {"eos-observations.csv":_csv(points),"eos-curves.csv":_csv(curves),
           "eos-fit.json":json.dumps(info, ensure_ascii=False, allow_nan=False).encode("utf-8")}
    if len(cov)>1:
        out.update({"eos-covariance.csv":_csv(cov),"eos-ellipses.csv":_csv(ellipses)})
    return out


def tensor_files(data):
    info = data["strain"]
    cells = [["系列","原表行","T_K","P_GPa",*(_CELL),*(k+"_fit" for k in _CELL)]]
    axes = [["系列","条件","主轴","主值","单位","X","Y","Z","u","v","w","简并"]]
    matrices = [["系列","条件","单位","分量","X","Y","Z"]]
    for run in info["series"]:
        key = run["mode"]
        for j,i in enumerate(run["indices"]):
            cells.append([key,i+2, *(info[k][i] if info[k] is not None else None
                                      for k in ("temperatures","pressures")),
                          *info["cells"][i],*run["predicted"][j]])
        for s in run["surfaces"]:
            matrices.extend([key,s["label"],s["unit"],k,*r] for k,r in zip("XYZ",s["matrix"],strict=True))
            for i,axis in enumerate(s["axes"],1):
                axes.append([key,s["label"],i,axis["value"],s["unit"],*(axis["direction"] or [None]*3),
                             *(axis["fractional"] or [None]*3),int(axis["degenerate"])])
    return {"strain-input-fit.csv":_csv(cells),"strain-tensors.csv":_csv(matrices),"strain-axes.csv":_csv(axes),
            "strain-series.json":json.dumps(info,ensure_ascii=False,allow_nan=False).encode("utf-8")}
