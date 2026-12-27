"""Desktop constraints and local least-squares diagnostics for spectrum fits."""
import math
from .fit_profiles import SHAPES, profile


def termination_metrics(status):
    """The solver's stopping condition is independent of parameter identifiability."""
    reasons = {
        "stationary": "达到求解器驻点判据",
        "step_tolerance": "参数步长达到容差",
        "relative_cost": "残差平方和的相对变化达到容差",
        "iteration_limit": "达到迭代上限",
        "stalled": "迭代停滞，未找到降低残差的步长",
    }
    ok = status in ("stationary", "step_tolerance", "relative_cost")
    return {"收敛": "是" if ok else "未确认", "终止原因": reasons.get(status, "未识别的终止状态")}


def tail_overlap(peaks,shape):
    """Advisory for resolvable neighbours, independent of covariance validity."""
    worst=0.
    for a,b in zip(peaks,peaks[1:]):
        for peak,neighbour in ((a,b),(b,a)):
            if neighbour["height"]>0:
                value=profile(neighbour["center"],{"shape":shape,**peak})
                worst=max(worst,float(value)/neighbour["height"])
    if worst>=.01:
        return f"相邻峰存在尾部重叠。邻峰中心处的分量贡献最高为该邻峰峰高的 {100*worst:.3g}%，请复核分峰结果。"
    return None


def bounds_for(item, lo, hi):
    if "bounds" not in item:
        return {}
    bounds=item["bounds"]
    if not isinstance(bounds,dict) or not bounds or bounds.keys()-{"center","height","fwhm"}:
        raise ValueError("上下界仅支持峰位、峰高和半高全宽。")
    for key,limits in bounds.items():
        if (not isinstance(limits,list) or len(limits)!=2 or
                any(type(v) not in (int,float) or not math.isfinite(v) for v in limits)):
            raise ValueError("每个上下界需填写两个有限数。")
        a,b=limits
        if not a<b or not a<=item[key]<=b:
            raise ValueError("下限必须小于上限且包含初始值。")
        if key=="center" and (a<lo or b>hi):
            raise ValueError("峰位上下界不能超出拟合区间。")
        if key!="center" and (a<=0 or (key=="fwhm" and b>hi-lo)):
            raise ValueError("峰高与峰宽下限应为正，峰宽上限不超过拟合区间。")
    return bounds


def constraints(options, lo, hi, limit, shape):
    width = options.get("share_width",False)
    eta = options.get("share_eta",False)
    if type(width) is not bool or type(eta) is not bool:
        raise ValueError("共享参数设置无效，只有伪 Voigt 可共享混合系数。")
    peaks = options.get("initial_peaks",[])
    if not isinstance(peaks,list) or len(peaks)>limit:
        raise ValueError("初始峰数不能超过最大峰数。")
    clean=[]
    for item in peaks:
        if not isinstance(item,dict) or type(item.get("fixed",False)) is not bool:
            raise ValueError("初始峰需要指定峰位、峰高、半高全宽与固定状态。")
        for key in ("center","height","fwhm"):
            v=item.get(key)
            if type(v) not in (int,float) or not math.isfinite(v):
                raise ValueError("初始峰参数必须为有限数。")
        c,h,w=item["center"],item["height"],item["fwhm"]
        if not lo<=c<=hi or not h>0 or not 1e-9<w<=hi-lo:
            raise ValueError("峰位必须在区间内，峰高与峰宽须为正且峰宽不超过区间。")
        if any(pk["center"]==c for pk in clean):
            raise ValueError("初始峰位重复。")
        if width and clean and clean[0]["fwhm"]!=w:
            raise ValueError("共享半高全宽时，各峰的半高全宽初值须一致。")
        extra={}
        kind=item.get("shape",shape)
        if kind not in SHAPES:
            raise ValueError("不支持该分量的峰型。")
        if "shape" in item:
            extra["shape"]=kind
        limits=bounds_for(item,lo,hi)
        if limits:
            extra["bounds"]=limits
        if "area_ratio" in item:
            ratio=item["area_ratio"]
            if type(ratio) not in (int,float) or not math.isfinite(ratio) or ratio<=0:
                raise ValueError("面积比需为正的有限数。")
            if "height" in limits:
                raise ValueError("按面积比推导峰高时不能另设峰高上下界。")
            extra["area_ratio"]=ratio
        clean.append(dict(center=c,height=h,fwhm=w,fixed=item.get("fixed",False),**extra))
    if clean and "area_ratio" in min(clean,key=lambda q:q["center"]):
        raise ValueError("初始峰位最小的峰是面积基准，不能再指定面积比。")
    if eta and not (any(q.get("shape",shape)=="pseudo_voigt" for q in clean) if clean else shape=="pseudo_voigt"):
        raise ValueError("只有伪 Voigt 可共享混合系数。")
    if width and clean:
        intervals=[q.get("bounds",{}).get("fwhm",[0,hi-lo]) for q in clean]
        if max(a for a,b in intervals)>=min(b for a,b in intervals):
            raise ValueError("共享峰宽的上下界没有可用交集。")
    return dict(initial_peaks=sorted(clean,key=lambda q:q["center"]),share_width=width,share_eta=eta)


def _origin_effect(fit, cov, corr, x_mean):
    """Test the midpoint intercept without changing reported coefficients or covariance."""
    keys = fit["keys"]
    if x_mean is None or "labels" in fit or ("bg", "c0") not in keys or ("bg", "c1") not in keys:
        return False
    a, b = keys.index(("bg", "c0")), keys.index(("bg", "c1"))
    if abs(corr[a][b]) < .99:
        return False
    if any(abs(corr[i][j]) >= .99 and {i,j} != {a,b}
           for i in range(len(keys)) for j in range(i)):
        return False
    # c0' = c0 + mean(X) * c1. All other fitted parameters are unchanged.
    var = cov[a][a] + 2*x_mean*cov[a][b] + x_mean*x_mean*cov[b][b]
    if not math.isfinite(var) or var <= 0:
        return False
    return all(abs((cov[a][j]+x_mean*cov[b][j])/math.sqrt(var)/math.sqrt(cov[j][j])) < .99
               for j in range(len(keys)) if j != a)


def describe(fit, residual, constraints, warnings, *, x_mean=None):
    n,p=fit["n"],fit["p"]
    k=p+1  # Gaussian residual variance is estimated as well.
    rss=math.fsum(v*v for v in residual)
    terms={}
    if rss>0 and n>p:
        dev=n*(math.log(2*math.pi)+1+math.log(rss)-math.log(n))
        terms=dict(AIC=dev+2*k,BIC=dev+k*math.log(n))
        if n>k+1:
            terms["AICc"]=terms["AIC"]+2*k*(k+1)/(n-k-1)
    if n<=k+1:
        warnings.append("自由度过少，存在过拟合风险。")
    stats=dict(n=n,free=p,rss=rss,method="局部线性近似 · 95% 正态区间",parameters=[])
    if not terms:
        stats["criteria_note"]="残差平方和为零或自由度不足，不报告信息准则。"
    if warnings:
        stats["unavailable"]="拟合存在风险，不报告协方差与区间。"
        return stats,terms
    order=sorted(range(len(fit.get("peaks",[]))),key=lambda i:fit["peaks"][i]["center"])
    names=dict(asymmetry="不对称系数",lorentz_fraction="洛伦兹宽度占比",center="峰位",height="峰高",fwhm="半高宽",eta="η",c0="截距",c1="斜率",
               amplitude="起始强度 A",decay="衰减率 k")
    cov=fit["cov"]
    if any(not math.isfinite(v) for row in cov for v in row) or any(cov[i][i]<=0 for i in range(p)):
        stats["unavailable"]="协方差退化，无法确定相关性或区间。"
        warnings.append(stats["unavailable"])
        return stats,terms
    errors=[math.sqrt(cov[i][i]) for i in range(p)]
    for pos,(idx,key) in enumerate(fit["keys"]):
        if idx=="bg" and key in ("amplitude","decay"):
            value=fit["values"][pos] if "labels" in fit else fit["background"][key]
            if value<=1.95996398454*errors[pos]:
                stats["unavailable"]="指数背景"+names[key]+"的局部 95% 区间触及零，无法可靠区分衰减与平坦背景。请复核区间或简化背景。"
                warnings.append(stats["unavailable"])
                return stats,terms
    corr=[[cov[i][j]/errors[i]/errors[j] for j in range(p)] for i in range(p)]
    if any(not math.isfinite(v) or abs(v)>1.000001 for row in corr for v in row):
        stats["unavailable"]="相关矩阵数值不稳定，请调整拟合约束。"
        warnings.append(stats["unavailable"])
        return stats,terms
    stats.update(covariance=cov,correlation=[[min(1,max(-1,v)) for v in row] for row in corr])
    for pos,((idx,key),se) in enumerate(zip(fit["keys"],errors)):
        if "labels" in fit:
            tag=fit["labels"][pos]
            value=fit["values"][pos]
        else:
            shared=(key=="fwhm" and constraints["share_width"]) or (key=="eta" and constraints["share_eta"])
            tag="背景" if idx=="bg" else "共享" if shared else f"峰 {order.index(idx)+1}"
            value=(fit["background"] if idx=="bg" else fit["peaks"][idx])[key]
        stats["parameters"].append(dict(name=tag+" "+names[key],value=value,se=se,
                                        low=value-1.95996398454*se,high=value+1.95996398454*se))
    if _origin_effect(fit, cov, corr, x_mean):
        stats["background_note"] = (f"仅背景截距和斜率的相关系数绝对值达到 0.99。以横轴均值 {x_mean:.8g} 为原点复核后"
                                    "各相关系数绝对值均低于 0.99。矩阵保留原坐标，外推背景需谨慎。")
    elif any(abs(corr[i][j])>=.99 for i in range(p) for j in range(i)):
        stats["risk"]="自由参数相关系数绝对值达到 0.99，可能难以区分，请复核峰数与约束。"
    return stats,terms
