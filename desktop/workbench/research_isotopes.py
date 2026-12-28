"""Traceable Tera–Wasserburg and Lu–Hf table methods."""
import csv
from io import StringIO
import json
import math
import re

import numpy as np

from . import isotope_ages, isotope_line, isotope_plots

_U = {"lambda238":1.55125, "lambda235":9.8485, "u_ratio":137.818}
_LU = {"lambda176":1.867}
_RATIOS = {
    "tw": ("²³⁸U/²⁰⁶Pb","²⁰⁷Pb/²⁰⁶Pb"),
    "normal": ("¹⁷⁶Lu/¹⁷⁷Hf","¹⁷⁶Hf/¹⁷⁷Hf"),
    "inverse": ("¹⁷⁶Lu/¹⁷⁶Hf","¹⁷⁷Hf/¹⁷⁶Hf"),
}
_HEADERS = {"tw":("U238_Pb206","Pb207_Pb206"),"normal":("Lu176_Hf177","Hf176_Hf177"),
            "inverse":("Lu176_Hf176","Hf177_Hf176")}
_ELLIPSES = {"one":1.,"two":2.,"joint":math.sqrt(-2*math.log(.05))}
_GROUP = "测点与筛选"
_CORRECTION = "校正与约束"
_CONSTANTS = "衰变常数与年龄"
_PLOT = "图件与误差"


def fields(tw):
    from .research import field
    ratios = _RATIOS["tw" if tw else "normal"]
    heads = _HEADERS["tw" if tw else "normal"]
    params = []
    if not tw:
        params.append(field("coordinates","比值坐标","choice","normal",choices={
            "normal":"正等时线 · 分母 ¹⁷⁷Hf", "inverse":"反等时线 · 分母 ¹⁷⁶Hf"}))
    for j,tag in enumerate(("x","y")):
        aliases = [heads[j],ratios[j],tag]
        if not tw:
            aliases.extend([_HEADERS["inverse"][j],_RATIOS["inverse"][j]])
        params.append(field(tag,f"{tag.upper()} 比值"+(" · "+ratios[j] if tw else ""),aliases=aliases,
                            help="" if tw else f"正等时线 {ratios[j]}，反等时线 {_RATIOS['inverse'][j]}。"))
        params.append(field("sigma_"+tag,f"{tag.upper()} 不确定度",aliases=("sigma_"+tag,"s"+tag,"σ"+tag)))
    params.extend([
        field("rho","相关系数 ρ",optional=True,aliases=("rho","r_xy","ρ","相关系数"),
              help="两项比值的测量误差相关系数，严格在 −1 和 1 之间。"),
        field("correlation","误差相关性","choice","provided",
              choices={"provided":"使用测点的 ρ","zero":"明确假设 ρ = 0"}),
        field("uncertainty","输入不确定度","choice","abs1",choices={
            "abs1":"绝对值 · 1σ","abs2":"绝对值 · 2σ","pct1":"百分数 · 1σ","pct2":"百分数 · 2σ"}),
        field("spot","测点编号",optional=True,aliases=("spot","测点","测点编号","id"),group=_GROUP),
        field("group","分组列",optional=True,aliases=("group","分组","部位"),group=_GROUP),
        field("select_group","仅拟合此组","text",optional=True,group=_GROUP,
              help="填入原表中的一个组名。留空时对全部入选测点拟合一条线。"),
        field("include","纳入列",optional=True,aliases=("use","include","纳入","纳入拟合"),group=_GROUP,
              help="1 或是表示纳入，0 或否表示排除。排除时须给出理由。"),
        field("reason","排除理由列",optional=True,aliases=("reason","排除理由","剔除理由"),group=_GROUP),
        field("exclude_ids","另排除测点","text",optional=True,group=_GROUP,help="填唯一测点编号，多个用逗号分隔。"),
        field("exclude_note","另排除的理由","text",optional=True,group=_GROUP),
    ])
    if tw:
        params.extend([
            field("correction","普通铅处理","choice","free",group=_CORRECTION,choices={
                "free":"原始比值，自由拟合","common":"指定普通铅初始比值","upstream":"已在上游校正，保留记录"}),
            field("common_pb","普通铅 ²⁰⁷Pb/²⁰⁶Pb","number",optional=True,low=.001,high=5.,group=_CORRECTION),
            field("sigma_common","普通铅比值 1σ","number",optional=True,low=0,high=1.,group=_CORRECTION,
                  help="绝对标准不确定度。固定并视作无误差时显式填 0。"),
        ])
    else:
        params.append(field("correction","仪器与干扰校正","choice","ratios",group=_CORRECTION,choices={
            "ratios":"直接用输入比值","upstream":"采用上游校正比值并登记方法"}))
    params.append(field("correction_note","端元来源或校正说明","text",optional=True,group=_CORRECTION,
                        help="选择上游校正时必填。这里不对原始计数执行仪器校正。"))
    descriptions = {
        "lambda238":("λ₂₃₈ (10⁻¹⁰ a⁻¹)",.5,3.),
        "lambda235":("λ₂₃₅ (10⁻¹⁰ a⁻¹)",5.,14.),
        "u_ratio":("²³⁸U/²³⁵U",50.,300.),
        "lambda176":("λ₁₇₆ (10⁻¹¹ a⁻¹)",.5,5.)}
    for k,default in (_U if tw else _LU).items():
        label,lo,hi = descriptions[k]
        params.append(field(k,label,"number",default,group=_CONSTANTS,low=lo,high=hi))
        params.append(field("sigma_"+k,label+" 的 1σ","number",optional=True,group=_CONSTANTS,
                            low=0,high=hi,help="绝对值，与上项同单位。留空不计此项系统误差。"))
    params.extend([
        field("constants_note","常数与误差来源","text",optional=True,group=_CONSTANTS,
              help="变更常数或提供其误差时请登记来源。"),
        field("maximum","年龄上限 (Ma)","number",4600,group=_CONSTANTS,low=.001,high=5000),
        field("ellipse","测点误差椭圆","choice","one",group=_PLOT,
              choices={"one":"1σ 半轴","two":"2σ 半轴","joint":"95% 联合区域"}),
        field("dispersion","回归不确定度","choice","analytical",group=_PLOT,
              choices={"analytical":"按测量误差","inflate":"MSWD > 1 时放大拟合误差"}),
        field("show_excluded","标出排除点","bool",True,group=_PLOT),
    ])
    if tw:
        params.append(field("scope","谐和图范围","choice","focused",group=_PLOT,
                            choices={"focused":"聚焦测点与近端交点","all":"包含全部有效交点"}))
    return tuple(params)


def methods():
    from .research import Method
    base = "同源测点。核对两比值、误差与 ρ，分组着色共用一次回归。年龄显示 ±2σ。"
    return {
        "tw_concordia":Method("Tera–Wasserburg 铀铅谐和图",(160,),fields(True),tw_run,
                              isotope_plots.draw,base+"可指定普通铅初始比值。",
                              height=isotope_plots.height,attachments=attachments),
        "luhf_isochron":Method("石榴子石 Lu–Hf 等时线",(161,),fields(False),lu_run,
                               isotope_plots.draw,base+"请使用已完成必要校正的同位素比值。",
                               height=isotope_plots.height,attachments=attachments),
    }


def _constants(params,tw):
    default = _U if tw else _LU
    constants = {}
    custom = False
    for k, base in default.items():
        value, sigma = params[k], params.get("sigma_"+k,0.)
        if value<=sigma:
            raise ValueError("常数的标准不确定度不能大于或等于常数本身。")
        mult = 1 if k=="u_ratio" else (1e-5 if k=="lambda176" else 1e-4)
        constants[k],constants["sigma_"+k] = value*mult,sigma*mult
        custom |= value!=base or sigma>0
    if custom and not params.get("constants_note"):
        raise ValueError("更改常数或增加常数不确定度后，请填写常数与误差来源。")
    constants["source"] = params.get("constants_note") or (
        "Jaffey et al. (1971) · Hiess et al. (2012)" if tw else "Söderlund et al. (2004)")
    constants["time_unit"] = "Ma"
    return constants


def _correction(params,tw,notes):
    strategy = params["correction"]
    if strategy=="upstream" and not params.get("correction_note"):
        raise ValueError("请说明上游校正方法及误差传播，避免重复校正。")
    if strategy=="common":
        if "common_pb" not in params or "sigma_common" not in params:
            raise ValueError("指定普通铅初始比值时须提供该比值与 1σ。")
        if not params.get("correction_note"):
            notes.append("普通铅端元由用户指定，尚未登记来源，请在出版前补充。")
        if not params["sigma_common"]:
            notes.append("普通铅初始比值视为无误差，未计入端元不确定度。")
        return params["common_pb"],params["sigma_common"]
    if "common_pb" in params or "sigma_common" in params:
        raise ValueError("请先选择“指定普通铅初始比值”，或清空端元参数。")
    if not tw and strategy=="ratios":
        notes.append("使用输入的 Lu–Hf 比值，请核对质量歧视、同量异位素干扰和基体校正。")
    return None,0.


def _check_columns(params,coordinates):
    for j,k in enumerate(("x","y")):
        name = params[k]
        normalized = re.sub(r"[\s_/-]","",name.casefold())
        for known in _HEADERS:
            for idx in range(2):
                for token in (_HEADERS[known][idx],_RATIOS[known][idx]):
                    if normalized==re.sub(r"[\s_/-]","",token.casefold()) and (known,idx)!=(coordinates,j):
                        raise ValueError(f"列“{name}”与{_RATIOS[coordinates][j]}不符，请检查正反坐标和分母。")
    if params["correlation"]=="provided" and "rho" not in params:
        raise ValueError("请选择测点误差相关系数列。确定忽略相关性时请显式选择 ρ = 0。")
    if "select_group" in params and "group" not in params:
        raise ValueError("按组筛选前请先选择分组列。")
    if "exclude_ids" in params and ("spot" not in params or "exclude_note" not in params):
        raise ValueError("另排除测点需指定编号列并填写排除理由。")
    if "exclude_note" in params and "exclude_ids" not in params:
        raise ValueError("请指定需另排除的测点编号，或清空另排除的理由。")


def _points(ctx, params, notes):
    from .research import missing, numeric, string
    if len(ctx.rows)>2000:
        raise ValueError("一次回归最多 2,000 个测点。请按矿物、期次或样品筛选原表后重试。")
    extra = {v.strip() for v in re.split(r"[,，]",params.get("exclude_ids","")) if v.strip()}
    if "exclude_ids" in params and not extra:
        raise ValueError("未识别需排除的测点编号。")
    selected = params.get("select_group")
    pct = params["uncertainty"].startswith("pct")
    divisor = 2 if params["uncertainty"].endswith("2") else 1
    assumed = params["correlation"]=="zero"
    if assumed:
        notes.append("明确按 ρ = 0 处理，忽略相关误差可能改变斜率和年龄误差。")
    points, seen = [],set()
    flags = {"是":True,"1":True,"1.0":True,"true":True,"yes":True,"纳入":True,
             "否":False,"0":False,"0.0":False,"false":False,"no":False,"排除":False}
    blank = 0
    for i,row in enumerate(ctx.rows,2):
        def label(key,default=""):
            if key not in params or missing(row[params[key]]):
                return default
            return string(str(row[params[key]]),f"第 {i} 行文字")
        spot = label("spot",str(i) if "spot" not in params else "")
        group = label("group","未分组")
        if not spot or spot in seen:
            raise ValueError(f"第 {i} 行测点编号为空或重复。可取消选择编号列，改用原表行号。")
        seen.add(spot)
        reasons = []
        if "include" in params:
            flag = label("include").casefold()
            if flag not in flags:
                raise ValueError(f"第 {i} 行的纳入标记无效，请明确填 1 或 0。")
            if not flags[flag]:
                reason = label("reason")
                if not reason:
                    raise ValueError(f"第 {i} 行未纳入，须在原表中填写并选择排除理由列。")
                reasons.append(reason)
        if selected and group!=selected:
            reasons.append("仅拟合组 "+selected)
        if spot in extra:
            reasons.append(params["exclude_note"])
        item = dict(row=i,spot=spot,group=group,included=not reasons,reason=" / ".join(reasons))
        try:
            values = {k:numeric(row[params[k]],f"第 {i} 行 {k}",low=0 if k=="x" else 1e-15,high=1e10)
                      for k in ("x","y","sigma_x","sigma_y")}
            x,y = values["x"],values["y"]
            if x<=0 and "lambda238" in params:
                raise ValueError(f"第 {i} 行 ²³⁸U/²⁰⁶Pb 必须为正。")
            sx = values["sigma_x"]*(x/100 if pct else 1)/divisor
            sy = values["sigma_y"]*(y/100 if pct else 1)/divisor
            if min(sx,sy)<1e-15 or max(sx,sy)>1e10:
                raise ValueError(f"第 {i} 行折算的 1σ 无效，请核对百分数及误差单位。")
            rho = 0. if assumed else numeric(row[params["rho"]],f"第 {i} 行 ρ")
            if abs(rho)>=1:
                raise ValueError(f"第 {i} 行要求 −1 < ρ < 1，不能使用退化的误差椭圆。")
        except ValueError as ex:
            if item["included"]:
                raise
            blank += 1
            item["unplottable"] = str(ex)
        else:
            item.update(x=x,y=y,sx=sx,sy=sy,rho=rho)
        points.append(item)
    if extra-seen:
        raise ValueError("未找到待排除测点 "+", ".join(sorted(extra-seen)))
    if blank:
        notes.append(f"{blank} 个已排除测点缺少有效的比值或误差，仅在附表保留原因。")
    return points


def _run(ctx,params,tw):
    coord = "tw" if tw else params["coordinates"]
    _check_columns(params,coord)
    notes = []
    constants = _constants(params,tw)
    anchor,sigma = _correction(params,tw,notes)
    points = _points(ctx,params,notes)
    keep = [row for row in points if row["included"]]
    if len(keep)<3:
        raise ValueError("纳入测点少于 3 个，无法检验回归质量。请核对分组与排除理由。")
    values = [np.array([q[k] for q in keep]) for k in ("x","y","sx","sy","rho")]
    with np.errstate(over="raise",invalid="raise",divide="raise"):
        try:
            line = isotope_line.fit(*values,anchor=anchor,sigma_anchor=sigma,
                                    inflate=params["dispersion"]=="inflate")
        except (ArithmeticError,np.linalg.LinAlgError) as ex:
            raise ValueError("比值、误差或相关性导致数值退化，请检查输入。") from ex
    if tw:
        ages,issues = isotope_ages.intersections(line,constants,params["maximum"])
    else:
        ages,issues = isotope_ages.luhf(line,constants,params["maximum"],coord=="inverse")
    notes.extend(issues)
    if line["p"] < .05:
        notes.append(f"拟合检验 p = {line['p']:.3g}，单线模型与所给误差不一致，请复查混合期次或额外离散。")
    if line["dispersion_factor"]>1.:
        notes.append(f"回归方差已乘 MSWD = {line['mswd']:.4g}，外部常数与端元的误差保留原值。")
    for j,q in enumerate(keep):
        q.update(x_fit=line["adjusted_x"][j],
                 y_fit=line["intercept"]+line["slope"]*line["adjusted_x"][j],
                 residual=line["residuals"][j],standardized=line["standardized"][j])
    scale = _ELLIPSES[params["ellipse"]]
    show = [q for q in points if "x" in q and (q["included"] or params["show_excluded"])]
    groups = list(dict.fromkeys(q["group"] for q in keep))
    if len(groups)>6:
        raise ValueError("一次绘图最多区分 6 个组。请筛选后重试，或取消分组列。")
    info = dict(coordinates=coord,ratios=list(_RATIOS[coord]),constants=constants,points=points,
                correction=params["correction"],correction_note=params.get("correction_note",""),
                maximum=params["maximum"],line=line,ages=ages,groups=groups,ellipse_scale=scale,
                ellipse=params["ellipse"],show_excluded=params["show_excluded"],
                uncertainty=params["uncertainty"],correlation=params["correlation"],
                dispersion=params["dispersion"],scope=params.get("scope"))
    isotope_plots.prepare(info,show,notes)
    text = {"free":"自由截距，未扣普通铅","common":f"普通铅截距约束 {anchor} ± {sigma:g} (1σ)",
            "ratios":"输入比值直接拟合","upstream":"上游已校正"}[params["correction"]]
    ellipse_label = {"one":"1σ 半轴","two":"2σ 半轴","joint":"95% 联合区域"}[params["ellipse"]]
    axis = (f"X = {info['ratios'][0]}，Y = {info['ratios'][1]}。{text}。"
            f"双变量相关误差回归，测点椭圆为{ellipse_label}，灰带为拟合均值 ±2σ。"
            "年龄误差为一阶传播的 ±2σ，未提供的常数误差不计入。")
    if params.get("correction_note"):
        axis += " 端元或校正记录见方法参数。"
    summary = f"{len(keep)}/{len(points)} 点 · MSWD {line['mswd']:.4g} · "
    summary += (" · ".join(isotope_plots.age_label(q) for q in ages)+" (2σ)") if ages else "无有效年龄"
    rows = []
    for age in ages or [None]:
        row = {"结果":age["kind"] if age else "无有效年龄",
               "年龄 (Ma)":age["age_ma"] if age else None,
               "2σ (Ma)":2*age["sigma_ma"] if age else None,
               "截距":line["intercept"],"截距 1σ":line["sigma_intercept"],
               "斜率":line["slope"],"斜率 1σ":line["sigma_slope"],
               "MSWD":line["mswd"],"p":line["p"],"自由度":line["dof"],"纳入数":len(keep)}
        if not tw:
            row.update({"初始 ¹⁷⁶Hf/¹⁷⁷Hf":age["initial"] if age else None,
                        "初始比值 1σ":age["sigma_initial"] if age else None})
        rows.append(row)
    return dict(summary=summary,rows=rows,axis=axis,warnings=notes,isotopes=info)


def tw_run(ctx,params):
    return _run(ctx,params,True)


def lu_run(ctx,params):
    return _run(ctx,params,False)


def _csv(rows):
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    for row in rows:
        writer.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")) else v
                         for v in row])
    return stream.getvalue().encode("utf-8-sig")


def attachments(data):
    info = data["isotopes"]
    header = ["原表行","测点","组","纳入","排除理由",info["ratios"][0],"sigma_x",info["ratios"][1],
              "sigma_y","rho","x_fit","y_fit","Y_obs_minus_line","standardized_residual","无法绘制原因"]
    columns = ("x","sx","y","sy","rho","x_fit","y_fit","residual","standardized","unplottable")
    records,contours = [header],[["原表行","测点","纳入","半轴倍数","X","Y"]]
    for q in info["points"]:
        records.append([q["row"],q["spot"],q["group"],int(q["included"]),q["reason"],*(q.get(k) for k in columns)])
        if "x" in q:
            k = info["ellipse_scale"]
            contours.extend([q["row"],q["spot"],int(q["included"]),k,x,y]
                            for x,y in isotope_line.ellipse(q["x"],q["y"],q["sx"],q["sy"],q["rho"],k))
    out = {"isotope-fit.json":json.dumps(info,ensure_ascii=False,allow_nan=False).encode("utf-8"),
           "isotope-spots.csv":_csv(records),"isotope-ellipses.csv":_csv(contours),
           "isotope-line.csv":_csv([["x","y","lower_2sigma","upper_2sigma"],*info["prediction"]])}
    if info.get("concordia"):
        out["tw-concordia.csv"] = _csv([["t_Ma","U238_Pb206","Pb207_Pb206"],*info["concordia"]])
    return out
