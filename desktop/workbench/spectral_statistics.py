"""Full-resolution cross-sample band analysis, polar data and PCA."""
import csv
from hashlib import sha256
from io import StringIO
import json
import math

import numpy as np

from . import analysis,comparison,preprocessing,spectral_bands,spectral_noise
from .store import input_record,pack

METRICS={"height":"峰高","area":"窗口面积","height_ratio":"双窗峰高比","area_ratio":"双窗面积比"}


def pca(selected,params,rows,warnings):
    normalize=params.get("normalize",True)
    if type(normalize) is not bool:
        raise ValueError("归一化开关无效。")
    units={a["unit"] for a in selected}
    if not normalize and (len(units)>1 or "未知" in units):
        raise ValueError("原强度 PCA 需要统一且明确的单位，或勾选独立归一化。")
    lo=max(a["x"][0] for a in selected)
    hi=min(a["x"][-1] for a in selected)
    if "lo" in params or "hi" in params:
        left=spectral_bands.numeric(params.get("lo"),"起点")
        right=spectral_bands.numeric(params.get("hi"),"终点")
        if left<lo or right>hi:
            raise ValueError("PCA 区间不能超出各谱共同覆盖范围。")
        lo,hi=left,right
    if hi<=lo:
        raise ValueError("所选光谱没有共同范围。")
    coords=[np.asarray(a["x"],float) for a in selected]
    valid=[x[(x>=lo)&(x<=hi)] for x in coords]
    if any(len(x)<3 for x in valid):
        raise ValueError("共同区间内每条光谱至少需要 3 个实测点。")
    grid=np.unique(np.concatenate([*valid,[lo,hi]]))
    if len(grid)>300000:
        raise ValueError("共同网格超过 30 万个位置，请缩小区间或先进行等间距重采样。")
    if not np.allclose(np.diff(grid),grid[1]-grid[0],rtol=1e-6,atol=0):
        warnings.append("共同网格不等距，PCA 和相似度按坐标点等权，密集区影响较大。")
    signals=np.stack([np.interp(grid,x,a["y"]) for x,a in zip(coords,selected)])
    if np.any(np.ptp(signals,axis=1)==0):
        raise ValueError("共同区间存在恒定信号，无法计算 Pearson 相关性，请排除后重试。")
    scales=np.max(np.abs(signals),axis=1)
    if normalize:
        signals/=scales[:,None]
    else:
        scales[:]=1
    def similarity(m):
        normalized=m/np.linalg.norm(m,axis=1,keepdims=True)
        result=np.clip(normalized@normalized.T,-1,1)
        np.fill_diagonal(result,1)
        return result
    cosine=similarity(signals)
    corr=similarity(signals-signals.mean(axis=1,keepdims=True))
    cut=params.get("cut")
    if cut is not None:
        cut=spectral_bands.numeric(cut,"聚类截断距离")
        if not 0<=cut<=2:
            raise ValueError("聚类截断距离应在 0–2。")
    merges,used,labels,_=analysis.legacy.average_linkage((1-corr).tolist(),cut)
    mean=signals.mean(axis=0)
    signals-=mean
    # Diagonalize the smaller sample Gram matrix; recover loadings only for
    # identifiable components. Fix arbitrary signs by the largest absolute loading.
    eig,u=np.linalg.eigh(signals@signals.T)
    eig=np.maximum(eig[::-1],0.)
    u=u[:,::-1]
    total=float(eig.sum())
    if not math.isfinite(total) or total<=np.finfo(float).eps**2*len(grid)*len(selected)*max(float(np.max(abs(mean))),1e-200)**2:
        raise ValueError("样品间无可辨识的方差，请检查重复谱或归一化设置。")
    k=min(3,len(selected)-1,int(np.count_nonzero(eig>eig[0]*1e-12)))
    values=np.sqrt(eig[:k])
    loading=(u[:,:k].T@signals)/values[:,None]
    scores=u[:,:k]*values
    for j in range(k):
        if loading[j,np.argmax(abs(loading[j]))]<0:
            loading[j]*=-1
            scores[:,j]*=-1
    explained=(100*eig[:k]/total).tolist()
    if k<2:
        warnings.append("有效秩为 1，仅显示 PC1。")
    indices=[a["row"]+1 for a in selected]
    for i,a in enumerate(selected):
        rows[a["row"]].update({"聚类":labels[i],"归一化除数":float(scales[i]),
                               **{f"PC{j+1}":float(scores[i,j]) for j in range(k)}})
    params.update(normalize=normalize,lo=lo,hi=hi,cut=cut)
    summary=[{"主成分":f"PC{i+1}","方差占比 (%)":v,"累计 (%)":sum(explained[:i+1])}
             for i,v in enumerate(explained)]
    return dict(grid=grid.tolist(),mean=mean.tolist(),loadings=loading.tolist(),
                scores=scores.tolist(),explained=explained,indices=indices,clusters=labels,
                cut=used,merges=merges,correlation=corr.tolist(),cosine=cosine.tolist()),summary


def calculate(db,asset,options,inputs):
    kind=asset["kind"]
    mode=options.get("mode")
    if mode=="methods":
        from .preprocessing_compare import calculate
        return calculate(db, asset, options, inputs)
    if kind not in ("raman","ir","uvvis") or mode not in ("bands","polar","pca"):
        raise ValueError("请选择光谱对照方法。")
    items=options.get("items")
    group=options.get("group","project")
    if not isinstance(items,list) or not 2<=len(items)<=32 or group not in comparison.GROUPS:
        raise ValueError("请选择 2–32 条记录及分组方式。")
    params=dict(mode=mode,group=group,items=[])
    noise=spectral_noise.settings(options)
    if noise:
        params["noise_window"]=noise
    rejected=[]
    for key in (("lo","hi","cut","normalize") if mode=="pca" else
                ("lo","hi","baseline","polarity","secondary","metric")):
        if key in options:
            params[key]=options[key]
    inputs.clear()
    seen=set()
    selected,rows,warnings=[],[],[]
    for i,item in enumerate(items):
        if not isinstance(item,dict) or not all(isinstance(item.get(k),str) for k in ("project","id")):
            raise ValueError("光谱来源无效。")
        project,aid=item["project"],item["id"]
        if i==0 and (asset["id"]!=aid or asset["project"]!=project):
            raise ValueError("第一项应来自当前样品。")
        original=db.asset(project,aid)
        if original["kind"]!=kind:
            raise ValueError("请使用同一种光谱技术。")
        trace=input_record(original)
        meta=json.loads(original["metadata"])
        cond=meta.get("conditions") or {}
        with db.connect() as conn:
            sample=conn.execute("SELECT name FROM projects WHERE id=?",(project,)).fetchone()[0]
        trace.update(project=project,sample=sample)
        channel=item.get("channel",0)
        if type(channel) is not int or not 0<=channel<len(meta["channels"]):
            raise ValueError("光谱通道无效。")
        result=item.get("result")
        key=(aid,channel)
        if key in seen:
            raise ValueError("不能重复选择同一原件的同一通道。")
        seen.add(key)
        reason=str(item.get("exclude") or "").strip()[:200]
        source=dict(project=project,id=aid,channel=channel,exclude=reason)
        unit=cond.get("intensity_unit") or "未知"
        if result is not None:
            if not isinstance(result,str):
                raise ValueError("预处理版本无效。")
            try:
                saved=db.result(project,result)
            except LookupError:
                raise ValueError("所选预处理版本不属于该样品或已不存在。") from None
            if (saved["operation"]!="preprocess" or saved["asset"]!=aid or
                    saved["params"]["channel"]!=channel):
                raise ValueError("预处理结果与样品或通道不一致。")
            proof=saved["params"]["provenance"]
            if proof["inputs"][0]["sha256"]!=trace["sha256"] or sha256(pack(saved["data"]).encode()).hexdigest()!=proof["output_sha256"]:
                raise ValueError("预处理来源校验失败。")
            trace.update(result=result,version=proof["version"],output_sha256=proof["output_sha256"])
            source["result"]=result
            if saved["params"]["normalize"]!="none":
                unit=saved["data"]["ylabel"]
        name={"project":sample,"all":"全部"}.get(group)
        if group=="temperature_c" and cond.get("temperature_c") is not None:
            temperature=cond["temperature_c"]
            value=str(int(temperature)) if float(temperature).is_integer() else str(temperature)
            name=f"{value} °C"
        if name is None:
            name=str(cond[group]) if cond.get(group) is not None else "未知"
        row={"记录号":i+1,"样品":sample,"分组":name,"来源":original["name"],"通道":meta["channels"][channel],
             "输入":f"预处理 v{trace['version']}" if result else "原谱","强度单位":unit,
             "方向":cond.get("direction"),"温度 (°C)":cond.get("temperature_c"),"偏振":cond.get("polarization"),
             "测点":cond.get("point"),"状态":cond.get("treatment"),"排除原因":reason}
        if mode!="pca":
            row.update({"仪器":cond.get("instrument"),"激发波长 (nm)":cond.get("laser_nm"),
                        "激光功率 (mW)":cond.get("power_mw"),"积分时间 (s)":cond.get("integration_s"),
                        "光程 (mm)":cond.get("path_mm")})
        if not reason:
            if mode=="polar":
                source["angle"]=spectral_bands.numeric(item.get("angle"),f"第 {i+1} 条偏振角")
                if not 0<=source["angle"]<=360:
                    raise ValueError("偏振角需在 0–360° 范围内。")
                row["偏振角 (°)"]=source["angle"]
            if result is None or noise:
                if meta.get("large"):
                    raise ValueError(f"记录 {i+1} 为大谱图，请先从原谱派生包含全部窗口的实测区间。")
                x,y,_,_=analysis.selected_series(original,source)
            if noise:
                reason=spectral_noise.screen(x,y,meta,channel,params,row)
                if reason:
                    row["排除原因"]="信噪筛查 · "+reason
                    rejected.append(i+1)
                    warnings.append(f"记录 {i+1} · "+row["排除原因"])
        if not reason:
            processing=None
            if result is not None:
                x,y,_,_=preprocessing.spectrum(saved["data"],saved["params"])
                warnings.extend(f"记录 {i+1} · {w}" for w in saved["data"]["warnings"])
                processing=spectral_noise.processing(saved["params"])
            selected.append(dict(row=i,unit=unit,x=x,y=y,angle=source.get("angle"),conditions=cond,
                                 processing=processing,group=project if group=="project" else name))
        inputs.append(trace)
        rows.append(row)
        params["items"].append(source)
    if rejected and (len(selected)<2 or
                     (mode=="polar" and len({a["angle"]%360 for a in selected})<3)):
        example=rows[rejected[0]-1]["排除原因"]
        minimum="三个不同方向" if mode=="polar" else "两条有效光谱"
        raise ValueError(f"筛查后不足{minimum}。记录 {rejected[0]} · {example}。请调整窗口或核对测量。")
    if len(selected)<2:
        raise ValueError("排除后至少需要 2 条光谱。")
    if mode=="pca":
        try:
            with np.errstate(over="raise",invalid="raise",divide="raise"):
                detail,statistics=pca(selected,params,rows,warnings)
        except (FloatingPointError,OverflowError,np.linalg.LinAlgError) as exc:
            raise ValueError("PCA 数值不稳定，请检查量级与信号差异。") from exc
        summary=f"PCA · {len(detail['grid'])} 个共同坐标 · {len(set(detail['clusters']))} 类"
    else:
        if group not in ("all","project") and any(a["conditions"].get(group) is None for a in selected):
            warnings.append(f"部分记录未填写{comparison.GROUPS[group]}，未知组不能视为同条件重复。")
        if mode=="polar":
            varied=[comparison.GROUPS[k] for k in ("temperature_c","point","direction","treatment")
                    if len({s["conditions"].get(k) for s in selected})>1]
            if varied:
                warnings.append("偏振记录的"+"、".join(varied)+"有差异，请勿将变化仅归因于偏振角。")
        conditions_ok=spectral_noise.comparability(selected,kind,warnings,polar=mode=="polar")
        detail,statistics=spectral_bands.evaluate(selected,params,rows,kind,warnings,conditions_ok=conditions_ok)
        summary=("偏振拉曼" if mode=="polar" else "积分窗对照")+f" · 基准记录 {detail['reference']}"
        if noise:
            detail.update(noise_window=noise,noise_rejected=rejected)
            summary+=f" · 原谱 S/N ≥ {noise['minimum']:g}，筛除 {len(rejected)} 条"
            warnings.append("S/N 按原谱端点扣底峰高与无峰窗线性去趋势残差标准差之比筛查。"
                            "请核对无峰窗及噪声代表性，不能据此确定检出限或峰面积不确定度。")
    detail["mode"]=mode
    return params,dict(spectral_stats=detail,statistics=statistics,rows=rows,axis=analysis.AXIS[kind],
        warnings=warnings,summary=f"{summary} · 有效 {len(selected)} / {len(rows)} 条")


def attachments(data,outputs):
    info=data["spectral_stats"]
    def save(name,head,rows):
        f=StringIO(newline="")
        writer=csv.writer(f)
        writer.writerow(head)
        writer.writerows(rows)
        outputs[name+".csv"]=f.getvalue().encode("utf-8-sig")
    if info["mode"]=="methods":
        from .preprocessing_compare import attachments
        return attachments(info, save, outputs)
    if info.get("noise_window"):
        columns=["记录号","无峰窗起点","无峰窗终点","无峰窗实测点数","筛查忽略插值点数",
                 "原谱单位","原谱噪声 σ","原谱主窗峰高","主窗 S/N","原谱对照窗峰高","对照窗 S/N","最低 S/N","筛查状态"]
        excluded=info["noise_rejected"]
        def audit(row):
            status="信噪筛除" if row["记录号"] in excluded else "手动排除" if row["排除原因"] else "计入"
            return [row.get(k) for k in columns[:-1]]+[status]
        save("spectral-noise",columns,(audit(r) for r in data["rows"]))
    if info["mode"]!="pca":
        return
    ids=info["indices"]
    for key in ("correlation","cosine"):
        save(key,["记录号",*ids],([i,*v] for i,v in zip(ids,info[key])))
    save("pca-loadings",[data["axis"],"列均值",*[f"PC{i+1}" for i in range(len(info["loadings"]))]],
         zip(info["grid"],info["mean"],*info["loadings"]))
    save("cluster-merges",["新节点","节点 A","节点 B","距离","记录数"],
         ([len(ids)+i+1,a+1,b+1,d,n] for i,(a,b,d,n) in enumerate(info["merges"])))
    save("cluster-leaves",["叶节点","记录号","类别"],([i+1,v,g] for i,(v,g) in enumerate(zip(ids,info["clusters"]))))


def _score_offsets(points, sizes, bounds):
    """Fit record IDs around fixed score markers, in printer's points."""
    x0, y0, x1, y1 = bounds
    occupied = [(x, y, 3, 3) for x, y in points]
    for (x, y), (width, height) in zip(points, sizes):
        w, h = width / 2 + 1, height / 2 + 1
        candidates = []
        for gap in (3.5, 8):
            dx, dy = gap + w, gap + h
            for u, v in ((dx, 0), (-dx, 0), (0, dy), (0, -dy),
                         (dx, dy), (-dx, dy), (dx, -dy), (-dx, -dy)):
                cx, cy = x + u, y + v
                if not (x0+w <= cx <= x1-w and y0+h <= cy <= y1-h):
                    continue
                overlap = sum(max(0, w+a-abs(cx-p)) * max(0, h+b-abs(cy-q))
                              for p, q, a, b in occupied)
                candidates.append((overlap, u, v))
        _, u, v = min(candidates, key=lambda c: c[0], default=(0, 0, 0))
        occupied.append((x + u, y + v, w, h))
        yield u, v


def _score_labels(ax, points, ids):
    """Measure after layout so PNG, vector exports and small panels all fit."""
    from matplotlib.artist import Artist

    labels = [ax.annotate(str(i), xy, xytext=(0, 0), textcoords="offset points",
                          fontsize=7, ha="center", va="center", clip_on=True)
              for i, xy in zip(ids, points)]
    for text in labels:
        text.set_in_layout(False)

    class LabelLayout(Artist):
        def draw(self, renderer):
            scale = renderer.points_to_pixels(1)
            sizes = [text.get_window_extent(renderer).size / scale for text in labels]
            offsets = _score_offsets(ax.transData.transform(points) / scale, sizes,
                                     ax.bbox.extents / scale)
            for text, offset in zip(labels, offsets):
                text.set_position(offset)

    # Compute offsets immediately before the annotations, after the axes are sized.
    layout = LabelLayout()
    layout.set_zorder(2.9)
    layout.set_in_layout(False)
    ax.add_artist(layout)


def _radial_labels(ax, points, maximum):
    from matplotlib.ticker import MaxNLocator

    limit = maximum * 1.25 if maximum > 0 else 1.
    ticks = MaxNLocator(nbins=5, steps=[1, 2, 2.5, 5, 10]).tick_values(0, limit)
    ax.set_yticks([r for r in ticks if 0 < r <= limit * .89])
    ax.set_ylim(0, limit)
    # Keep radial numbers between measured directions and away from grid spokes.
    directions = [p[0] for p in points] + [0, 45, 90]
    angle = max(range(10, 81), key=lambda a: min(abs((a-t+180) % 360-180) for t in directions))
    ax.set_rlabel_position(angle)
    ax.set_axisbelow(True)


def draw(fig,data,cfg):
    info=data["spectral_stats"]
    mode=info["mode"]
    if mode=="methods":
        from .preprocessing_compare import draw
        return draw(fig, data, cfg)
    color="black" if cfg["mono"] else "#0072B2"
    if mode=="polar":
        ax=fig.add_subplot(111,projection="polar")
        points=info["points"]
        angle=np.deg2rad([p[0] for p in points])
        radius=[p[1] for p in points]
        ax.scatter(angle, radius, color=color, s=26, zorder=3)
        _radial_labels(ax, points, max(radius))
        unit=info["unit"]
        if info["metric"]=="area":
            unit+="·"+("nm" if "nm" in data["axis"] else "cm⁻¹")
        ax.set_title(METRICS[info["metric"]]+(" · "+unit if not info["metric"].endswith("ratio") else ""))
        return
    if mode=="bands":
        rows=[r for r in data["rows"] if not r["排除原因"]]
        axes=fig.subplots(2,1,sharex=True)
        unit="nm" if "nm" in data["axis"] else "cm⁻¹"
        for ax,key in zip(axes,("峰位漂移","半高宽")):
            ax.scatter([r["记录号"] for r in rows],[np.nan if r[key] is None else r[key] for r in rows],c=color)
            ax.set_ylabel(f"{'半高全宽' if key == '半高宽' else key} ({unit})")
            if key=="峰位漂移":
                ax.axhline(0,ls=":",color="gray")
        axes[-1].set_xlabel("记录号")
        axes[-1].set_xticks([r["记录号"] for r in rows][::max(1,len(rows)//10)])
        return
    axes=fig.subplots(3,1,gridspec_kw={"height_ratios":[1,.8,1.15]})
    scores=info["scores"]
    ids=info["indices"]
    positions = [(s[0], s[1] if len(s) > 1 else 0.) for s in scores]
    groups = {}
    for (x, y), label in zip(positions, info["clusters"]):
        marker = axes[0].scatter([x], [y], color="black" if cfg["mono"] else f"C{(label-1)%10}",
                                 marker="os^DPX"[label%6], s=22)
        groups.setdefault(label, marker)
    axes[0].margins(.16)
    _score_labels(axes[0], positions, ids)
    legend = dict(fontsize=7, frameon=False, loc="lower center", bbox_to_anchor=(.5, 1.01),
                  borderaxespad=.12, handlelength=1.6, columnspacing=.8, handletextpad=.45)
    if cfg["legend"] and 1 < len(groups) <= 6:
        ordered = sorted(groups)
        axes[0].legend([groups[k] for k in ordered], [f"第 {k} 类" for k in ordered],
                       ncol=min(3, len(groups)), **legend)
    titles=[f"PC{i+1} ({e:.1f}%)" for i,e in enumerate(info["explained"])]
    axes[0].set_xlabel(titles[0])
    if len(titles)>1:
        axes[0].set_ylabel(titles[1])
    else:
        axes[0].set_yticks([])
    for i,line in enumerate(info["loadings"]):
        axes[1].plot(info["grid"],line,label=f"PC{i+1}",ls=["-","--",":"][i],
                     color="black" if cfg["mono"] else f"C{i}",lw=cfg["line"])
    if cfg["legend"]:
        axes[1].legend(ncol=len(titles), **legend)
    axes[1].set_xlabel(data["axis"])
    axes[1].set_ylabel("载荷")
    if cfg["reverse"]:
        axes[1].invert_xaxis()
    mat=axes[2].imshow(info["correlation"],vmin=-1,vmax=1,cmap="gray" if cfg["mono"] else "coolwarm")
    step=max(1,math.ceil(len(ids)/10))
    ticks=range(0,len(ids),step)
    axes[2].set_xticks(list(ticks),ids[::step])
    axes[2].set_yticks(list(ticks),ids[::step])
    axes[2].set_xlabel("记录号")
    axes[2].set_ylabel("记录号")
    fig.colorbar(mat,ax=axes[2],label="Pearson r")
