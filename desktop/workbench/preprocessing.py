"""Deterministic per-channel preprocessing. Never modifies an imported asset."""
import math
import hashlib
import json
from decimal import Decimal

import numpy as np
from core import signal
import speclib
import xrdlib
from . import analysis

SMOOTH = {"none":"不平滑", "sg":"SG", "mean":"移动平均", "median":"中值", "haar":"Haar 小波"}


def grid_for(x, step):
    if not step:
        return x
    start, end, delta = map(lambda v: Decimal(str(v)), (x[0], x[-1], step))
    intervals = (end - start) / delta
    if not 2 <= intervals < analysis.MAX_POINTS:
        raise ValueError("调整步长，使重采样后有 3–150,000 点。")
    grid = x[0] + np.arange(int(intervals)+1) * step
    if intervals == int(intervals):
        grid[-1] = x[-1]
    if np.any(np.diff(grid) <= 0) or grid[-1] > x[-1]:
        raise ValueError("重采样步长超出坐标精度。")
    return grid


def haar(y):
    # Three-level orthonormal Haar transform with symmetric end padding.
    a = np.pad(y, (0, -len(y) % 8), mode="symmetric")
    details = []
    for _ in range(3):
        d = (a[::2]-a[1::2])/math.sqrt(2)
        a = (a[::2]+a[1::2])/math.sqrt(2)
        details.append(d)
    sigma = np.median(np.abs(details[0])) / .67448975
    threshold = sigma * math.sqrt(2*math.log(len(y)))
    for d in reversed(details):
        d = np.sign(d)*np.maximum(np.abs(d)-threshold, 0)
        a = np.column_stack((a+d,a-d)).ravel()/math.sqrt(2)
    return a[:len(y)]


def smooth(y, method, window):
    if method == "none":
        return y
    if method == "haar":
        if len(y) < 8:
            raise ValueError("三级 Haar 小波至少需要 8 点。")
        return haar(y)
    if window % 2 == 0 or len(y) < window or (method=="sg" and window<5):
        raise ValueError("平滑窗需为不大于谱长的奇数，二次 SG 至少 5 点。")
    if method == "sg":
        return np.asarray(signal._savgol(y.tolist(), window, order=2))
    if method == "median":
        return np.asarray(signal._median_filter(y.tolist(), window))
    return np.convolve(np.pad(y,window//2,mode="reflect"), np.ones(window)/window, mode="valid")


def background(x, y, method, degree, warnings):
    if method == "none":
        return np.zeros_like(y)
    if method == "linear":
        return np.interp(x, [x[0],x[-1]], [y[0],y[-1]])
    if method in ("asls", "snip"):
        if len(y) < (5 if method=="asls" else 8):
            raise ValueError("AsLS 至少需要 5 点，SNIP 至少需要 8 点。")
        fn = speclib.asls_baseline if method=="asls" else xrdlib.snip_background
        return np.asarray(fn(y.tolist()))
    if len(y) <= degree+1:
        raise ValueError("多项式拟合至少需要阶数加 2 个点。")
    t = 2*(x-x[0])/(x[-1]-x[0])-1
    design = np.polynomial.legendre.legvander(t,degree)
    target = y
    for _ in range(30):
        coef, _, rank, _ = np.linalg.lstsq(design,target,rcond=None)
        if rank != degree+1:
            raise ValueError("坐标分布无法支持此多项式阶数。")
        base = design @ coef
        if method == "poly":
            break
        clipped = np.minimum(target,base)
        if np.max(np.abs(clipped-target)) <= max(np.max(np.abs(y)),1e-30)*1e-6:
            break
        target = clipped
    else:
        warnings.append("自适应多项式已到 30 次迭代上限，请核查背景。")
    return base


def _instrument_warnings(meta):
    # New text imports also copy the block warnings to the top level. Older
    # assets and SPC keep them only under the original instrument details.
    flags = []
    for source in (meta, *(meta.get(k) for k in ("instrument_text", "jcamp", "spc", "opus", "jws"))):
        if isinstance(source, dict) and isinstance(source.get("warnings"), list):
            flags.extend(w for w in source["warnings"] if isinstance(w, str) and w.strip())
    opus = meta.get("opus")
    if isinstance(opus, dict) and isinstance(opus.get("series"), dict):
        flags.extend(w for w in opus["series"].get("warnings", []) if isinstance(w, str) and w.strip())
    if (isinstance(opus, dict) and opus.get("unit") in ("TRANSMITTANCE", "REFLECTANCE")
            and not any("百分数" in w and "比例" in w for w in flags)):
        # Only the selected OPUS block matters here, not other signals present in the file.
        flags.append("请核实透过率或反射率采用百分数还是比例，导入保留原值。")
    return list(dict.fromkeys(flags))


def _isolated_spikes(ys, xs):
    """Conservative screening of abrupt, isolated excursions. Never use repaired values."""
    _, hits = signal.remove_spikes(ys, thresh=12, max_width=2, min_rel=.75)
    groups = []
    for i in hits:
        if groups and groups[-1][-1] == i - 1:
            groups[-1].append(i)
        else:
            groups.append([i])
    for group in groups:
        a, b = group[0], group[-1]
        if a < 2 or b + 2 >= len(ys):
            continue
        if xs is not None:
            # Do not treat gaps or very uneven local spacing as detector transients.
            steps = [xs[j+1]-xs[j] for j in range(a-2, b+2)]
            if min(steps) <= 0 or max(steps) > 1.5 * min(steps):
                continue
        sides = [ys[a-2], ys[a-1], ys[b+1], ys[b+2]]
        low, high = min(sides), max(sides)
        # Both shoulders must be quiet relative to the entire excursion.
        # A steep side of a resolved peak, a step or an alternating pair fails.
        jump = max(min(ys[j] for j in group) - high, low - max(ys[j] for j in group))
        if jump > 6 * (high - low):
            yield group


def quality(asset,ys,*,xs=None):
    """Screen only: no inference about detector limits or mineral identity."""
    meta=json.loads(asset.get("metadata","{}"))
    flags=_instrument_warnings(meta)
    history=meta.get("quality") or {}
    if history.get("corrections"):
        flags.append(f"导入时已处理缺值 {len(history['corrections'])} 处（全文件）。")
    top=max(ys)
    if max(ys)==min(ys):
        flags.append("原谱强度恒定，无法判断有效信号。")
    elif any(a==b==c==top for a,b,c in zip(ys,ys[1:],ys[2:])):
        flags.append("原谱连续平顶，疑似饱和。")
    noise=speclib.noise_sigma(ys)
    amplitude=float(np.max(np.abs(ys-np.median(ys))))
    ratio=amplitude/noise if noise>0 else None
    if ratio is not None and not math.isfinite(ratio):
        ratio=None
    if ratio is not None and ratio<5:
        flags.append("原谱相对中位数的最大偏离不足差分噪声的 5 倍，疑似低信噪比。")
    kind = asset.get("kind")
    if kind in ("raman", "ir", "uvvis") and len(ys) >= 7 and top > min(ys):
        groups = list(_isolated_spikes(ys, xs))
        if groups:
            def location(group):
                return "–".join(f"{xs[i]:.9g}" if xs is not None else str(i+1) for i in group)
            axis = analysis.AXIS[kind] if xs is not None else "升序采样点编号"
            first = "、".join(location(g) for g in groups[:5])
            flags.append(f"原谱有 {len(groups)} 处孤立尖峰候选（{axis} {first}{' 等' if len(groups)>5 else ''}）。"
                         "质检仅标记，可能是真实窄峰，请与重复测量核对。")
    return dict(noise=noise,contrast_to_noise=ratio,flags=list(dict.fromkeys(flags)))


def reviewed_indices(review, params, sha256, xs, ys, hits):
    """Only interpolate candidate points explicitly approved for this source."""
    if (not isinstance(review, dict) or params["spikes"] != "repair"
            or review.get("sha256") != sha256 or type(review.get("channel")) is not int
            or review["channel"] != params["channel"] or type(review.get("sigma")) not in (int, float)
            or review["sigma"] != params["sigma"]):
        raise ValueError("人工尖峰选择与原件、通道、阈值或修复方式不符，请重新预览。")
    picks = review.get("repair")
    if not isinstance(picks, list) or len(picks) > 100:
        raise ValueError("请在预览的前 100 个尖峰候选中选择修复点。")
    candidates = {xs[i]: i for i in hits[:100] if 0 < i < len(xs)-1}
    selected = set()
    for pick in picks:
        if (not isinstance(pick, dict) or type(pick.get("x")) not in (int, float)
                or type(pick.get("before")) not in (int, float)):
            raise ValueError("每个修复点均须包含候选的原始坐标和强度。")
        index = candidates.get(pick["x"])
        if index is None or index in selected or ys[index] != pick["before"]:
            raise ValueError("人工修复点重复、超出预览或与原始候选不符，请重新选择。")
        selected.add(index)
    params["spike_review"] = dict(sha256=sha256, channel=params["channel"], sigma=params["sigma"],
                                  repair=[dict(x=xs[i], before=ys[i]) for i in sorted(selected)])
    return selected


def calculate(asset, options):
    if asset["kind"] not in ("raman","uvvis","ir") or not isinstance(options,dict):
        raise ValueError("请选择拉曼、红外或 UV–Vis–NIR 曲线。")
    if hashlib.sha256(asset["content"]).hexdigest()!=asset["sha256"]:
        raise ValueError("原件校验失败，请检查样品库备份。")
    if {"workspace", "workspace_method", "range"}.intersection(options):
        raise ValueError("请在光谱工作区按已存的来源和区间恢复预处理。")
    if "channel" in options and type(options["channel"]) not in (int, float):
        raise ValueError("channel 必须为数值。")
    return _calculate(asset, options, analysis.selected_series(asset, options))


def _calculate(asset, options, prepared):
    """Shared numerical pipeline for a verified scan or a verified closed interval."""
    for key in ("channel","sigma","step","degree","derivative","window"):
        if key in options and type(options[key]) not in (int,float):
            raise ValueError(f"{key} 必须为数值。")
    xs, ys, name, channel = prepared
    def choice(key, allowed, default="none"):
        value = options.get(key,default)
        if not isinstance(value,str) or value not in allowed:
            raise ValueError(f"{key} 方法无效。")
        return value
    detect = choice("spikes",("none","mark","repair"),"mark")
    method = choice("smooth",SMOOTH)
    other = choice("compare",[*SMOOTH,"off"],"off")
    if other == method:
        raise ValueError("请选择另一种平滑方法进行对照。")
    baseline = choice("baseline",("none","linear","asls","snip","poly","adaptive","anchors"))
    norm = choice("normalize",("none","max","area","l2"))
    degree = analysis.whole(options,"degree",2,1,6)
    window = analysis.whole(options,"window",7,3,101)
    deriv = analysis.whole(options,"derivative",0,0,2)
    sigma = analysis.number(options,"sigma",8,1,100)
    step = analysis.number(options,"step",0,0,xs[-1]-xs[0])
    params = dict(channel=channel, spikes=detect,sigma=sigma,step=step,smooth=method,
                  compare=other,window=window,baseline=baseline,degree=degree,normalize=norm,derivative=deriv)
    screening=quality(asset,ys,xs=xs)
    warnings = list(screening["flags"])
    original = np.array(xs,dtype=float)
    x = grid_for(original,step)
    raw = np.interp(x,original,ys)
    if step and x[-1]<original[-1]:
        warnings.append("网格末端未整除，已停在最后一个范围内的等距点。")
    if step and step > np.min(np.diff(original))*1.01:
        warnings.append("线性重采样不含抗混叠滤波，增大步长可能遗漏窄峰。")
    hits = []
    if detect!="none":
        if len(xs)<7:
            raise ValueError("尖峰检测至少需要 7 点，短谱请关闭检测。")
        _, hits = signal.remove_spikes(ys,thresh=sigma,max_width=2)
        if hits:
            warnings.append("尖峰仅为候选，可能包含真实窄峰。请与重复测量核对。")
    review = options.get("spike_review")
    if review is not None:
        selected = reviewed_indices(review, params, asset["sha256"], xs, ys, hits)
        warnings.append(f"人工选择插值 {len(selected)} 点，其余 {len(hits)-len(selected)} 个候选保留原值。保留仅针对尖峰修复步骤。")
        if len(hits) > 100:
            warnings.append("仅前 100 个候选可逐点选择，其余全部保留。建议核对检测阈值。")
    else:
        selected = set(hits) if detect == "repair" else set()
        # An explicit null clears the previous review when merging a parent result.
        if "spike_review" in options:
            params["spike_review"] = None
    good = np.ones(len(xs),dtype=bool)
    good[list(selected)] = False
    if hits and (0 in hits or len(xs)-1 in hits):
        warnings.append("端点尖峰仅标记，不外推修复。")
        good[0] = good[-1] = True
    repaired = np.interp(original,original[good],np.asarray(ys)[good]) if detect=="repair" else np.asarray(ys)
    clean = np.interp(x,original,repaired)
    spikes = [dict(x=xs[i],before=ys[i],after=float(repaired[i])) for i in hits]
    if review is not None:
        for n, (i, row) in enumerate(zip(hits, spikes)):
            row.update(repaired=i in selected, selectable=n < 100 and 0 < i < len(xs)-1)
    diffs = np.diff(x)
    if not np.allclose(diffs,diffs[0],rtol=1e-5,atol=0) and (
            method!="none" or other not in ("none","off") or baseline in ("asls","snip")):
        raise ValueError("按点窗平滑、AsLS 与 SNIP 需要等间距坐标，请设置重采样步长。")
    anchor_base = None
    if baseline == "anchors":
        points = options.get("anchors")
        if (not isinstance(points, list) or not 2 <= len(points) <= 128
                or any(not isinstance(point, list) or len(point) != 2
                       or any(type(v) not in (int, float) or not math.isfinite(v) for v in point)
                       for point in points)):
            raise ValueError("请提供 2–128 个含有限横坐标和信号值的基线锚点。")
        ax, ay = zip(*points)
        if ax[0] > x[0] or ax[-1] < x[-1] or any(a >= b for a, b in zip(ax, ax[1:])):
            raise ValueError("锚点须按横坐标严格递增并覆盖首末采样点，禁止外推基线。")
        anchor_base = np.interp(x, ax, ay)
        params["anchors"] = points
    elif options.get("anchors"):
        raise ValueError("仅手动基线可使用锚点。")
    def process(key):
        filtered = smooth(clean,key,window)
        base = anchor_base if anchor_base is not None else background(x,filtered,baseline,degree,warnings)
        corrected = filtered-base
        scale = 1.
        if norm=="max":
            scale = np.max(np.abs(corrected))
        elif norm=="area":
            scale = np.sum((np.abs(corrected[1:])+np.abs(corrected[:-1]))*.5*diffs)
        elif norm=="l2":
            scale = np.linalg.norm(corrected)
        if not math.isfinite(scale) or scale<=0:
            raise ValueError("归一化分母为零或非有限数，请检查强度和背景。")
        out = corrected/scale
        for _ in range(deriv):
            out = np.gradient(out,x,edge_order=2)
        if not all(np.isfinite(v).all() for v in (filtered,base,corrected,out)):
            raise ValueError("处理产生非有限数，请检查坐标间隔及强度。")
        return filtered,base,corrected,out,float(scale)
    filtered,base,corrected,y,scale = process(method)
    columns = dict(x=x, grid_raw=raw, despiked=clean, filtered=filtered, background=base,
                   corrected=corrected, removed=raw-corrected, processed=y)
    scales = [scale]
    if other!="off":
        *_,columns["alternative"],s = process(other)
        scales.append(s)
    if deriv:
        warnings.append("导数按实际横坐标数值差分，端点采用单侧差分。")
    axis = analysis.AXIS[asset["kind"]]
    unit = "nm" if asset["kind"]=="uvvis" else "cm⁻¹"
    label = {"none":"强度","area":f"面积归一 (1/({unit}))","max":"最大绝对值归一","l2":"L2 归一"}[norm]
    if deriv:
        label += f" · {deriv} 阶导数 / ({unit})^{deriv}"
    rows = [dict(zip(columns,values)) for values in zip(*(v.tolist() for v in columns.values()))]
    return params,dict(axis=axis,ylabel=label,rows=rows,series=[analysis.display_series(x.tolist(),y.tolist(),"处理谱")],
        screening=screening,preprocessing=dict(spikes=spikes,scales=scales,methods=[SMOOTH[m] for m in (method,other) if m!="off"],
                           source_points=len(xs),baseline=baseline),
        warnings=list(dict.fromkeys(warnings)),
        summary=f"{name} · {len(xs)} → {len(x)} 点 · 尖峰候选 {len(hits)} 处 · {label}")


def draw(fig,data,cfg):
    info,rows = data["preprocessing"],data["rows"]
    axes = fig.subplots(3,1,sharex=True,height_ratios=[1.5,1,1.5])
    x = [r["x"] for r in rows]
    from . import artwork
    rank = {item["key"]: i for i, item in enumerate(artwork.layers(data))}
    def line(ax,key,label,color,ls="-"):
        color, weight, dash, _ = artwork.stroke(cfg, key, rank[key], color, cfg["line"], ls)
        ax.plot(x,[r[key] for r in rows],label=label,linewidth=weight,color=color,linestyle=dash)
    top,mid,bottom = axes
    line(top,"grid_raw","原谱（同网格）","#777777")
    line(top,"filtered","滤波后","#0072B2","--")
    if info["baseline"]!="none":
        line(top,"background","背景","#D55E00",":")
    hits = info["spikes"]
    if hits:
        for state, label, marker in ((None, "尖峰候选", "x"), (True, "已插值", "x"), (False, "保留原值", "+")):
            group = [s for s in hits if s.get("repaired") is state]
            if group:
                color = "#00796B" if state is False else "#C04170"
                top.scatter([s["x"] for s in group], [s["before"] for s in group],
                            marker=marker, s=18, c="black" if cfg["mono"] else color, label=label)
    line(mid,"removed","原谱 − 扣底后（归一前）","#00796B")
    line(bottom,"processed",info["methods"][0],"#0072B2")
    if len(info["methods"])>1:
        line(bottom,"alternative",info["methods"][1],"#D55E00","--")
    for ax in axes:
        ax.tick_params(direction="in")
        if cfg["legend"]:
            ax.legend(loc="lower left",bbox_to_anchor=(0,1),ncol=1 if cfg["width"]<105 else 2,
                      frameon=False,fontsize=max(6,cfg["font"]-1))
    top.set_ylabel("强度")
    mid.set_ylabel("差值")
    bottom.set_ylabel("处理谱")
    if scope := data.get("workspace"):
        bottom.set_xlim(*scope["range"])
        unit = scope["source"]["y_unit"] or "单位未注明"
        top.set_ylabel(f"输入 ({unit})")
        mid.set_ylabel(f"差值 ({unit})")
        bottom.set_ylabel("处理谱 (" + (scope["output_unit"] or "单位未注明") + ")")
    bottom.set_xlabel(artwork.label(data["axis"], cfg, "x"))
    bottom.set_title(data["ylabel"],loc="left",fontsize=max(6,cfg["font"]-1),pad=2 if not cfg["legend"] else 24)
    if cfg["reverse"]:
        bottom.invert_xaxis()


def spectrum(data, params):
    if params["derivative"]:
        raise ValueError("导数极值并非原谱峰位，请关闭求导后再寻峰或拟合。")
    rows=data["rows"]
    return [r["x"] for r in rows],[r["processed"] for r in rows],"预处理谱",params["channel"]


def downstream(asset, operation, options, previous):
    source = previous if previous and previous["operation"]=="preprocess" else None
    if source:
        from .store import pack
        params = dict(source["params"])
        trace = params.pop("provenance")
        data = source["data"]
        if (hashlib.sha256(pack(data).encode("utf-8")).hexdigest()!=trace["output_sha256"]
                or hashlib.sha256(asset["content"]).hexdigest()!=asset["sha256"]):
            raise ValueError("预处理结果或原件校验失败。")
    else:
        params,data = calculate(asset,options["preparation"])
    if options.get("channel",params["channel"])!=params["channel"]:
        raise ValueError("预处理后请沿用原通道。")
    if operation=="peaks" and options.get("baseline","none")!="none":
        raise ValueError("请在预处理阶段调整背景，不可再次扣底。")
    settings,result=analysis.spectrum_operation(asset,operation,options,prepared=spectrum(data,params))
    settings["preparation"]=params
    if operation=="peaks":
        result["series"][0]["label"]="预处理谱"
        for row in result["rows"]:
            row.pop("raw_y",None)
    else:
        result["residual"]["label"]="预处理谱 − 拟合"
    result["warnings"]=list(dict.fromkeys(data["warnings"]+result.get("warnings",[])))
    result["summary"]="预处理谱 · "+result["summary"]
    result["ylabel"]=data["ylabel"]
    result["screening"]=data["screening"]
    result["prepared_signal"]=True
    result["prepared_range"]=[data["rows"][0]["x"], data["rows"][-1]["x"]]
    return settings,result
