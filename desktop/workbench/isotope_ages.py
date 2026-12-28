"""Concordia intersections and Lu-Hf ages, in Ma.

The external constants use inverse Ma here. The UI displays the historically
common year-based mantissae and the service records both conventions.
"""
import math

import numpy as np


def concordia(t, constants):
    u = np.asarray(t)*constants["lambda238"]
    v = np.asarray(t)*constants["lambda235"]
    x = 1/np.expm1(u)
    return x, np.expm1(v)*x/constants["u_ratio"]


def _variance(gradient, line):
    g = np.array(gradient)
    return max(float(g @ np.array(line["covariance"]) @ g), 0.)


def _measurement(kind, age, line_var, external_var):
    return dict(kind=kind, age_ma=age, sigma_ma=math.sqrt(line_var+external_var),
                sigma_fit_ma=math.sqrt(line_var),sigma_constants_ma=math.sqrt(external_var))


def intersections(line, constants, maximum):
    """Find every positive intersection up to maximum, including close pairs.

    Multiplying y−a−b x by expm1(λ238 t) yields a function with at most one
    stationary point. Splitting there prevents both roots being missed by a
    coarse time grid. The multiplied equation at t=0 is never a finite point.
    """
    a,b = line["intercept"],line["slope"]
    l8, l5, ratio = (constants[k] for k in ("lambda238","lambda235","u_ratio"))
    if not (0<l8<l5 and ratio>0 and maximum>0):
        raise ValueError("请核对铀的衰变常数、同位素比值和年龄上限。")

    def distance(t):
        return math.expm1(l5*t)/ratio-a*math.expm1(l8*t)-b

    pivot = math.log(a*ratio*l8/l5)/(l5-l8) if a>0 else -math.inf
    limits = [0.,maximum]
    if 0 < pivot < maximum:
        limits.insert(1,pivot)
        scale = max(abs(b),abs(a*math.expm1(l8*pivot)),abs(math.expm1(l5*pivot)/ratio))
        if abs(distance(pivot)) <= 4e-13*scale:
            return [],["拟合线与谐和曲线相切，交点年龄的不确定度不可辨识。"]
    ages, warnings = [],[]
    for lo,hi in zip(limits,limits[1:]):
        fl,fh = distance(lo),distance(hi)
        if fh==0:
            t = hi
        elif fl*fh < 0:
            for _ in range(90):
                mid = .5*(lo+hi)
                if distance(mid)*fl>0:
                    lo = mid
                else:
                    hi = mid
            t = .5*(lo+hi)
        else:
            continue
        if t<=0:
            continue
        e,f = math.expm1(l8*t),math.expm1(l5*t)
        d = l5*(f+1)/ratio-a*l8*(e+1)
        if abs(d) <= 1e-10*max(abs(a*l8*(e+1)), l5*(f+1)/ratio):
            warnings.append("交点接近相切，不给出不稳定的截距年龄。")
            continue
        line_var = _variance([e/d,1/d],line)
        const_var = ((a*t*(e+1)*constants.get("sigma_lambda238",0.)/d)**2+
                     (t*(f+1)*constants.get("sigma_lambda235",0.)/(ratio*d))**2+
                     (f*constants.get("sigma_u_ratio",0.)/(ratio**2*d))**2)
        item = _measurement("下交点" if d<0 else "上交点",t,line_var,const_var)
        item.update(x=1/e,y=f/(ratio*e))
        ages.append(item)
    if not ages:
        warnings.append(f"在 (0, {maximum:g}] Ma 内没有可辨识的谐和交点，不给出年龄。")
    if len(ages)==2 and ages[1]["age_ma"]-ages[0]["age_ma"]<=sum(q["sigma_ma"] for q in ages):
        warnings.append("两交点的 1σ 区间重叠，无法可靠区分两个年龄。")
        return [], warnings
    for q in ages:
        if q["age_ma"]<=2*q["sigma_ma"] or q["age_ma"]+2*q["sigma_ma"]>maximum:
            warnings.append(f"{q['kind']}的 2σ 范围跨越搜索边界，线性化区间须谨慎解释。")
    return ages,warnings


def luhf(line, constants, maximum, inverse=False):
    a,b = line["intercept"],line["slope"]
    lam = constants["lambda176"]
    if lam<=0:
        raise ValueError("镥衰变常数须大于零。")
    if a<=0:
        return [],["初始铪同位素比值非正，不能给出有效的等时线年龄。"]
    if inverse:
        # 177Hf/176Hf = 1/a0 − (m/a0) * 176Lu/176Hf
        initial, m = 1/a,-b/a
        gradient = [b/a**2,-1/a]
        sigma_initial = line["sigma_intercept"]/a**2
    else:
        initial, m = a,b
        gradient = [0.,1.]
        sigma_initial = line["sigma_intercept"]
    if m<=0 or math.log1p(m)/lam>maximum:
        return [],[f"等时线斜率对应的年龄不在 (0, {maximum:g}] Ma 内，不给出年龄。"]
    t = math.log1p(m)/lam
    line_var = _variance(gradient,line)/((1+m)*lam)**2
    external = (t*constants.get("sigma_lambda176",0.)/lam)**2
    item = _measurement("等时线",t,line_var,external)
    item.update(initial=initial,sigma_initial=sigma_initial,forward_slope=m)
    notes = []
    if t<=2*item["sigma_ma"] or t+2*item["sigma_ma"]>maximum:
        notes.append("2σ 区间跨越年龄边界，请核对斜率、测点分散与误差。")
    if initial<=2*sigma_initial:
        notes.append("初始铪比值的不确定度过大，请检查外推与测点范围。")
    return [item],notes
