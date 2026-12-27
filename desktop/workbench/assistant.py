"""Local research drafts, with optional consent-bound prioritisation of checks."""
import json
import math
from hashlib import sha256
from pathlib import Path

from . import analysis, assistant_models, assistant_queries, preprocessing, workflows
from .app import LABELS, verify_calibration
from .store import input_record, now, pack
from .workflow_reports import effective_method

INTENTS={"method":"实验方法","caption":"图注","report":"报告摘要","risk":"复核清单"}
CONDITIONS={
    "instrument":"仪器", "laser_nm":"激发波长 / nm","power_mw":"功率 / mW",
    "integration_s":"积分时间 / s","path_mm":"光程 / mm","temperature_c":"温度 / °C",
    "wavelength_angstrom":"波长 / Å","intensity_unit":"强度单位","polarization":"偏振",
}
REQUIRED={"raman":("instrument","laser_nm","power_mw","integration_s"),
          "ir":("instrument","intensity_unit"),"uvvis":("instrument","path_mm","intensity_unit"),
          "xrd":("instrument","wavelength_angstrom")}
NUMERIC=("threshold","distance","window","lo","hi","channel","max_peaks","wavelength","fwhm","sigma","step")
# Sending a newly introduced workflow field requires an explicit review here.
ENUMS={
    "spikes":("none","mark","repair"),"smooth":("none","sg","mean","median","haar"),
    "baseline":("none","linear","asls","snip","poly","adaptive"),"normalize":("none","max","area","l2"),
    "shape":("gaussian","lorentzian","pseudo_voigt","split_gaussian","voigt"),
    "mode":("separate","sheet","bracket","plusminus"),
    "background":("none","const","linear","exponential"),
    "compare":("off","none","sg","mean","median","haar"),
}
METRICS=("RMSE","R²","AIC","BIC","自由度")


def digest(value):
    return sha256(pack(value).encode()).hexdigest()


def numbers(src,fields):
    return {k:src[k] for k in fields if type(src.get(k)) in (int,float) and math.isfinite(src[k])}


def parameters(p):
    values=numbers(p,NUMERIC)
    values.update({k:p[k] for k,choices in ENUMS.items() if p.get(k) in choices})
    return values


def verified(store,body):
    project=body["project"]
    result=store.result(project,body["result"])
    proof=result["params"].get("provenance") or {}
    inputs=proof.get("inputs")
    if (not inputs or proof.get("method")!=result["operation"] or not proof.get("version")
            or digest(result["data"])!=proof.get("output_sha256")):
        raise ValueError("结果缺少完整来源或校验失败，请复算后再生成草稿。")
    primary=None
    for item in inputs:
        if item["id"]==result["asset"]:
            primary=store.asset(project,item["id"])
            current=input_record(primary)["sha256"]
        else:
            with store.connect() as db:
                row=db.execute("SELECT content,sha256 FROM assets WHERE id=?",(item["id"],)).fetchone()
            current=sha256(row["content"]).hexdigest() if row else None
            if not row or current!=row["sha256"]:
                raise ValueError("关联原件不可用或校验失败。")
        if current!=item["sha256"]:
            raise ValueError("来源记录与原件不一致。")
    if not primary:
        raise ValueError("未找到该结果对应的主原件。")
    source=next(item for item in inputs if item["id"]==primary["id"])
    origin=source.get("derivation") or {}
    if origin.get("method") == "beam_correction":
        from .beam_records import verify_asset
        if input_record(primary).get("derivation") != origin:
            raise ValueError("校正来源与当前原件不一致。")
        verify_asset(store, primary)
    if origin.get("method")=="spectrum_window":
        saved=store.result(project,origin["result"])
        record=input_record(primary)
        upstream=store.asset(project,origin["source"])
        cfg=saved["params"]
        if (origin!=record.get("derivation") or saved["operation"]!="spectrum_window"
                or saved["asset"]!=upstream["id"] or input_record(upstream)["sha256"]!=origin["source_sha256"]
                or digest(saved["data"])!=origin["output_sha256"]
                or cfg.get("provenance",{}).get("output_sha256")!=origin["output_sha256"]
                or any(origin.get(k)!=cfg.get(k) for k in ("lo","hi","channel","compare"))):
            raise ValueError("派生谱段与原谱区间来源不一致，请重新派生。")
    verify_calibration(store, result)
    if result["operation"] in ("instrument_method", "vendor_comparison", "pls"):
        from .assistant_evidence import verify
        result = dict(result, local_checks=verify(store, result, primary["kind"]))
    if result["operation"]=="joint_fit":
        references=result["params"]["sources"]
        if len(references)!=len(inputs):
            raise ValueError("联合拟合的来源数量不一致。")
        source_traces=[]
        for item,ref in zip(inputs,references):
            if item.get("result")!=ref["id"] or item.get("project")!=ref["project"]:
                raise ValueError("联合拟合的来源记录不一致。")
            saved=store.result(ref["project"],ref["id"])
            proof=saved["params"].get("provenance") or {}
            if (saved["operation"]!="fit" or saved["asset"]!=item["id"]
                    or digest(saved["data"])!=item.get("output_sha256")
                    or proof.get("output_sha256")!=item["output_sha256"]
                    or proof.get("version")!=item["version"]):
                raise ValueError("联合拟合的来源结果校验失败。")
            candidate=bool(saved["data"].get("fit_diagnostics",{}).get("residual_seed"))
            source_traces.append(dict(result=saved["id"],version=item["version"],
                                      output_sha256=item["output_sha256"],residual_candidate=candidate))
        result=dict(result,source_fits=source_traces)
    return result,primary


def method_text(result,kind):
    op=result["operation"]
    p=result["params"]
    if op in ("peaks","fit","preprocess","simulate","cell","sites","gem","sheet_table","sheet_plot","sheet_grid","paper_table"):
        text=effective_method(result)
        if op=="peaks" and not p.get("preparation"):
            text+=f"，基线 {p['baseline']}"
        return text
    if op in ("instrument_method", "vendor_comparison", "pls"):
        from .assistant_evidence import method_text as local_method
        return local_method(result)
    if op == "quantitation":
        from .quantitation_plot import method
        return " ".join(method(result["data"], figure=False))
    if op == "series_trend":
        from .series_plot import method
        return " ".join(method(result["data"])[:-1]).rstrip("。")
    if op == "beam_correction":
        detail = result["data"]["beam_correction"]
        formula = {"fraction": "透过率比例 T = (S − D)/(R − D)",
                   "absorbance": "吸光度 A = −log₁₀((S − D)/(R − D))",
                   "subtract": "拉曼样品强度减参考背景，保留负值"}[p["mode"]]
        alignment = "逐点同网格" if p["align"] == "exact" else "在样品网格上线性对齐，不外推"
        dark = "，D 取零" if "dark" not in p and p["mode"] != "subtract" else ""
        return f"{formula}{dark}。{alignment}，范围 {detail['lo']:.10g}–{detail['hi']:.10g}，{detail['axis']}"
    if op=="spectrum_window":
        extra=p.get("compare",[])
        compare="，同步对照通道 "+"、".join(str(i+1) for i in extra) if extra else ""
        return (f"按{analysis.AXIS[kind]}选取闭区间 [{p['lo']:.10g}, {p['hi']:.10g}]{compare}。"
                "各通道按横轴升序使用全部实测点进行有符号梯形积分，不插值、不扣底。显示抽稀不参与计算")
    if op=="joint_fit":
        tied=[name for key,name in (("link_center","峰位"),("link_width","半高全宽")) if p.get(key)]
        text=f"对 {len(p['sources'])} 个区段等权联合拟合，"+("跨区共享"+"、".join(tied) if tied else "各区峰参数独立")
        note=result["data"].get("fit_diagnostics",{}).get("background_note")
        return text+("。"+note.rstrip("。") if note else "")
    if op=="spectral_map":
        from .spectral_map import METRICS as map_metrics
        direction="正峰" if p["polarity"]=="positive" else "负峰"
        baseline="端点线性扣底" if p["baseline"]=="linear" else "未扣底"
        return (f"测点坐标单位 {p['space']}，按{analysis.AXIS[p['technique']]}选取 "
                f"[{p['lo']:g}, {p['hi']:g}]，{baseline}，逐点统计{direction}{map_metrics[p['metric']]}")
    if op=="peak_match":
        return (f"按归档峰库 v{p['library']['version']} 逐峰比对，"
                f"容差 ±{p['tolerance']:g} {'nm' if kind=='uvvis' else 'cm⁻¹'}，保留未匹配项")
    if op=="gsas_profile":
        info=f"按波长 {p['wavelength']:g} Å 对齐外部计算谱，正权重点以实测减计算得到未加权 RMSE"
        if p.get("weights") == "gsas_std":
            info += (f"。{p['instrument']['Type']} · GSAS STD 按贡献数 n 与计数 I 取权重 n/I，"
                     "零计数权重为零，以未扣背景的实测值和导出计算值复核逐点 Rwp")
        if p.get("excluded_ranges"):
            span = "、".join(f"{lo}–{hi}°" for lo,hi in p["excluded_ranges"])
            info+=f"。2θ 排除区 {span} 按原件行序定位，不参与 RMSE"
        if p.get("refinement_sha256"):
            info += "。按人工确认的同轮 pdCIF 提取晶胞、分数坐标、占位及报告的标准不确定度"
            if p.get("mass_unit") in ("fraction", "percent"):
                info += "。外部相质量分数按报告单位换算至百分数，未重新归一化，待独立验证"
        if p.get("reflections_sha256"):
            info+=f"。按外部反射表的相号分列 {len(p['phase_summary'])} 相刻线，需人工核对是否来自同轮精修，不据此判断物相含量"
        return info
    if op=="difference":
        return (f"公共网格 {p['grid']}，范围 {p['lo']:g}–{p['hi']:g}°，"
                f"模拟强度比例 {p['intensity_scale']:g}，差值为实测减模拟")
    if op=="lattice":
        return f"采用 CIF 原晶胞计算晶面 {p['hkl']} 的间距及其与晶向 {p['uvw']} 的夹角"
    if op=="section":
        return f"超胞复制 {p['reps']}，沿晶面 {p['hkl']} 法向投影，保留厚度与偏移参数"
    if op=="extension":
        kind=p["kind"]
        cfg=p["config"]
        detail={"algorithm":cfg.get("expression","WebAssembly 数值变换"),"chart":cfg.get("style"),
                "parser":"仪器表提取","reference":cfg.get("source"),"export":cfg.get("format")}
        return f"使用 {p['name']}（{p['id']} v{p['version']}），{detail[kind]}，清单 SHA-256 {p['digest']}"
    if op=="compare":
        return (f"波长 {p['wavelength']:g} Å，模拟半高全宽 {p['fwhm']:g}°，"
                f"峰位匹配容差 {p['tolerance']:g}°，保留对齐前后曲线")
    if op=="multiphase":
        profile=p["instrument"]
        return (f"在 {p['lo']:g}–{p['hi']:g}° 进行 {len(p['phases'])} 相定性对照，"
                f"波长 {profile['wavelength']:g} Å，零点偏移 {profile['zero']:g}°")
    if op=="cell_refine":
        return f"按 {p['system']} 晶系约束精修，"+("同时拟合零点" if p["fit_zero"] else "固定零点")
    if op in ("width_standard","crystallite"):
        text=f"波长 {p['wavelength']:g} Å，峰型 {p['shape']}"
        if op=="crystallite":
            text+=f"，仪器展宽修正模式 {p['mode']}，形状因子 K = {p['k']:g}"
        return text
    if op in ("absorption","absorption_bands","colorimetry"):
        unit={"fraction":"透过率比例","percent":"透过率百分数","absorbance":"吸光度"}[p["unit"]]
        if op=="colorimetry":
            return (f"输入为{unit}，按 {p['illuminant']} 光源和 {p['observer']}° 观察者计算透射色度，"
                    f"光程 {p['path_mm']:g} mm，"+("截断估算" if p["range"]=="visible" else "全范围积分"))
        if op=="absorption_bands":
            return f"从{unit}对应的吸光度读取 {len(p['windows'])} 个窗口，基线 {p['baseline']}"
        return "直接读取吸光度" if p["unit"]=="absorbance" else f"由{unit}换算为吸光度"
    if op=="contrast":
        metric=p.get("field","相对密度") if kind=="gem" else "原始峰顶强度"
        return f"按归档分组对照{metric}，逐组报告有效数量和排除原因"
    if op=="spectral_stats":
        if p["mode"]=="methods":
            return "对照同一原件同通道的已存预处理方案，保留各自网格，差值为归一化及求导前同网格的原谱减扣底谱"
        method=f"统计模式 {p['mode']}，按 {p['group']} 分组，核对共同坐标范围与排除记录"
        if p.get("noise_window"):
            noise=p["noise_window"]
            method+=(f"。按原谱端点扣底峰高及无峰窗 [{noise['lo']:g}, {noise['hi']:g}] 的直线残差标准差"
                     f"进行筛查，最低 S/N 为 {noise['minimum']:g}，不用于判定检出限")
        return method
    if op=="microscopy":
        return "使用归档标尺换算像素坐标，在同一比例下测量并保留测点"
    if op=="gem_report":
        if p.get("windows"):
            return "按技术分轴，各窗口采用端点直线扣底与全窗梯形积分。仅核对同技术配对差值及复核提示"
        return "按测点和技术核对实验条件，仅比较记录中已有的观察量"
    return "请结合归档参数复核方法与适用范围"


def window_warnings(asset,p):
    """Screen full-resolution selected intervals. Keep free text out of model facts."""
    import numpy as np
    from . import large_spectrum
    spectrum=large_spectrum.archived(asset)
    channels=large_spectrum.selected_channels(spectrum,p["channel"],p.get("compare",[]))
    xs,_,_=spectrum.select(p["channel"])
    span=large_spectrum.window(xs,p["lo"],p["hi"])
    for index in channels:
        y=spectrum.select(index)[1][span]
        title=f"第 {index+1} 通道实测区间"
        apex=y==np.max(y)
        if apex.all():
            yield title+"强度恒定，请核对信号和参比。"
        elif len(y)<3:
            yield title+"仅有两个点，无法判断峰形。"
        elif np.any(apex[:-2]&apex[1:-1]&apex[2:]):
            yield title+"连续平顶，疑似饱和。"
        elif apex[0] or apex[-1]:
            yield title+"最大值位于端点，请核对窗口是否截断谱峰。"


def describe(result,asset,intent):
    p=result["params"]
    data=result["data"]
    proof=p["provenance"]
    op=result["operation"]
    kind=asset["kind"]
    if op not in LABELS or kind not in analysis.KINDS or intent not in INTENTS:
        raise ValueError("当前记录或草稿类型暂不支持。")
    inputs=proof["inputs"]
    primary=next(v for v in inputs if v["id"]==asset["id"])
    cond=primary.get("conditions") or {}
    origin=primary.get("derivation") or {}
    missing=[k for k in REQUIRED.get(kind,()) if cond.get(k) in ("",None)]
    warnings=list(data.get("warnings") or [])+list(proof.get("review") or [])
    if op == "quantitation":
        q = data["quantitation"]
        if q.get("source"):
            warnings.append("请核对初始标定与本次沿用版本，并确认本批质控与原标准独立。")
        if q["qc_status"] != "pass":
            warnings.append("本批独立质控缺失或未通过，不能报告未知样浓度。")
        reconstruction = q.get("reconstruction")
        if reconstruction and reconstruction["status"] != "pass":
            warnings.append("本地重建曲线超出允许浓度差，即使质控通过也不能报告未知样浓度或沿用该模型。")
    if op == "pls":
        from .assistant_evidence import blocked
        q = data["pls"]
        if blocked(q):
            warnings.append("PLS1 验证或质控条件不满足。请核对分组折外 Q²、独立测试和本批质控，不报告未知样浓度。")
        if q.get("source"):
            warnings.append("请核对初始 PLS1 模型、锁定的测试集与本批质控是否独立。")
        withheld = sum(row["role"] == "unknown" and row.get("predicted") is None for row in data["rows"])
        if withheld:
            warnings.append(f"{withheld} 份未知样未报告浓度，请逐项核对谱域、浓度范围和停报原因。")
    if op == "vendor_comparison":
        from .assistant_evidence import blocked
        if blocked(result.get("local_checks", {})):
            warnings.append("原定量结果存在未通过的验证、质控或重建条件，配对差异仅供排查。")
    if op == "instrument_method":
        missing_identity = [label for k, label in (("model","机型"), ("software","软件版本"), ("firmware","固件版本"))
                            if not data["method"].get(k)]
        if missing_identity:
            warnings.append("仪器方法未登记" + "、".join(missing_identity) + "，请对照原厂记录。")
    if op == "series_trend":
        warnings.append("帧间趋势不能直接解释成反应速率或浓度变化。请复核采集间隔与测量条件。")
    if op=="spectrum_window":
        warnings.extend(window_warnings(asset,p))
        warnings.append("区间最大值位置未经分峰，积分包含背景，请复核窗口与强度单位。")
    if op=="gem_report":
        for key,label in (("bands","光谱窗口"),("band_shifts","配对差值")):
            for n,row in enumerate(data.get(key,[]),1):
                if row.get("复核"):
                    warnings.append(f"{label}第 {n} 项 · {row['复核']}")
    if op=="spectral_map":
        warnings.append("面扫描按窗口逐点测量，请核对缺测位置、空间标定及技术对应的仪器条件。")
    screen=data.get("screening")
    if screen is None and op in ("fit","peaks") and kind in workflows.SPECTRA:
        _,ys,_,_=analysis.selected_series(asset,p)
        screen=preprocessing.quality(asset,ys)
    warnings.extend((screen or {}).get("flags",[]))
    metrics=data.get("metrics") or {}
    if not isinstance(metrics,dict):
        metrics={}
    diag=data.get("fit_diagnostics") or {}
    if op in ("fit","joint_fit"):
        if ((op=="fit" and metrics.get("收敛")!="是") or
                (op=="joint_fit" and data.get("termination") not in ("stationary","step_tolerance","relative_cost"))):
            warnings.append("未确认收敛，请复核拟合范围及初值。")
        if data.get("boundary"):
            if any(h.get("seed") is None and h.get("parameter") in ("amplitude","decay") for h in data["boundary"]):
                warnings.append("指数背景触及边界，请先核对背景假设与采样密度，再解释峰面积。")
            else:
                warnings.append("有参数触及边界，请复核约束。")
        for i,source in enumerate(result.get("source_fits",[]),1):
            if source["residual_candidate"]:
                warnings.append(f"联合拟合第 {i} 区段的来源使用了残差候选峰，请核对原始分峰依据。")
        if diag.get("residual_seed"):
            warnings.append("拟合使用了残差候选峰，请用原谱和独立测量核对，不能仅凭 BIC 下降确认新峰。")
        warnings.extend(diag[k] for k in ("risk","unavailable","overlap_note") if diag.get(k))
    rows=data.get("rows") or []
    if op=="peaks" and not rows:
        warnings.append("未检出峰，请复核阈值与信噪比。")
    if missing:
        warnings.append("主原件缺少条件 · "+"、".join(CONDITIONS[k] for k in missing))
    for index,item in enumerate(inputs,1):
        if item["id"]==asset["id"]:
            continue
        extra=[CONDITIONS[k] for k in REQUIRED.get(item["kind"],()) if (item.get("conditions") or {}).get(k) in ("",None)]
        if extra:
            warnings.append(f"关联原件 {index} 缺少条件 · "+"、".join(extra))
    if len(inputs)>1:
        warnings.append("涉及多份原件，请逐份核对实验条件与可比性。")
    warnings=list(dict.fromkeys(str(w) for w in warnings))
    title=f"{analysis.KINDS[kind]} · {LABELS[op]}"
    method=method_text(result,kind)
    if op not in ("quantitation", "pls") and "channel" in p and type(p["channel"]) is int:
        method=f"第 {p['channel']+1} 通道，"+method
    if origin.get("method") == "beam_correction":
        method = (f"输入为校正派生谱，来源 v{origin['version']}，{origin['unit']}，"
                  f"{'原网格' if origin['align'] == 'exact' else '线性对齐'}。" + method)
    description="；".join(f"{v} {cond[k]}" for k,v in CONDITIONS.items() if cond.get(k) not in ("",None))
    procedure=f"{title}。{method}。"+(f"\n主原件记录的条件为 {description}。" if description else "")
    summary=str(data.get("summary") or f"已归档 {len(rows)} 行")
    stats=numbers(metrics,METRICS)
    if op in ("peaks","fit"):
        field="x" if op=="peaks" else "center"
        positions=[f"{row[field]:.6g}" for row in rows[:6] if field in row]
        if positions:
            summary+=f"。{analysis.AXIS[kind]}，"+("前六项" if len(rows)>6 else "峰位")+"为 "+"、".join(positions)
        stats["count"]=len(rows)
    if op=="spectrum_window":
        for channel,row in zip([p["channel"],*p.get("compare",[])],rows):
            summary+=(f"。通道 {channel+1} 最大值位置 {row['最大值位置']:.9g}，"
                      f"有符号积分 {row['有符号积分']:.9g}")
    if op=="colorimetry" and rows:
        summary+="。样品 "+"，".join(f"{k} = {v:.6g}" for k,v in numbers(rows[0],("X","Y","Z","x","y","a*","b*")).items())
    if op=="cell" and rows:
        stats.update(numbers(rows[0],("V_Å³",)))
    if stats:
        summary+="\n"+" · ".join(f"{k} = {v:.6g}" for k,v in stats.items())
    text={"method":procedure,"caption":f"图 [待编号]　{title}。{summary}。{method}。",
          "report":procedure+"\n结果摘要\n"+summary,
          "risk":title+"。请核对原始记录、方法参数及重复测量，保留异常记录。"}[intent]
    selected=parameters(p)
    if isinstance(p.get("preparation"),dict):
        selected["preparation"]=parameters(p["preparation"])
    # The only input to the optional model is this typed, allow-listed subset.
    facts=dict(intent=intent,kind=kind,method=op,missing=missing,warning_count=len(warnings))
    trace=dict(result=result["id"],version=proof["version"],operation=op,engine=result["engine"],
               parent=proof.get("parent"),output_sha256=proof["output_sha256"],
               inputs=[dict(id=i["id"],sha256=i["sha256"]) for i in inputs],
               parameters=selected,params_sha256=digest(p))
    if op == "quantitation":
        from .quantitation_plot import lineage
        trace["quantitation"] = lineage(data)
        trace["method_details"] = method
    if op in ("instrument_method", "vendor_comparison", "pls"):
        from .assistant_evidence import local_trace
        trace[op] = local_trace(result)
        trace["method_details"] = method
    if result.get("source_fits"):
        trace["source_fits"]=result["source_fits"]
    if origin.get("method")=="spectrum_window":
        trace["spectrum_origin"]={k:origin[k] for k in ("source","source_sha256","result","output_sha256",
                                                         "lo","hi","channel","compare") if k in origin}
    if origin.get("method") == "beam_correction":
        trace["spectrum_origin"] = {k: origin[k] for k in ("method", "result", "version", "output_sha256",
                                                          "mode", "align", "lo", "hi", "sources")}
    if op in ("series_trend","beam_correction","colorimetry","crystallite","cell_refine","absorption_bands","compare","multiphase","extension",
              "fit","joint_fit","spectrum_window","spectral_map","spectral_stats","peak_match","gsas_profile","difference","gem_report"):
        trace["method_details"]=method
    return dict(title=INTENTS[intent]+"草稿",text=text,warnings=warnings,trace=trace,
                created=now(),notice="实验性草稿，请逐项核对。不得据此作鉴定结论。"),facts,stats,selected


def handle(store,body):
    action=body.get("action")
    if action=="send":
        # Invalid inputs can fail well before authorize(). Never leave such a
        # ticket reusable for a later send after the user has already tried it.
        try:
            return _handle(store,body)
        finally:
            assistant_models.discard(body.get("ticket"))
    return _handle(store,body)


def _handle(store,body):
    action=body.get("action")
    if action=="discard":
        return assistant_models.discard(body.get("ticket"))
    if action=="search":
        return assistant_queries.search(body)
    if action not in ("draft","note","preview","send") or not isinstance(body.get("project"),str):
        raise ValueError("请从项目中选择原件或已保存的结果。")
    if action=="draft":
        if not isinstance(body.get("asset"),str):
            raise ValueError("请选择原件。")
        asset=store.asset(body["project"],body["asset"])
        spec = assistant_queries.draft(asset["kind"],body)
        proof = input_record(asset)
        source = dict(asset=asset["id"], sha256=proof["sha256"])
        if asset["kind"] in analysis.AXIS:
            channels = json.loads(asset["metadata"]).get("channels", [])
            channel = spec["channel"]
            if channel >= len(channels):
                raise ValueError("请求的通道不在所选原件中，请先核对通道编号。")
            source.update(channel=channel, label=channels[channel])
        return dict(spec=spec, source=source)
    if not isinstance(body.get("result"),str) or not isinstance(body.get("intent"),str):
        raise ValueError("请选择已归档结果和草稿类型。")
    result,asset=verified(store,body)
    note,facts,stats,selected=describe(result,asset,body["intent"])
    if action=="note":
        return note
    if body.get("include_metrics") is True:
        facts.update(metrics=stats,parameters=selected)
    preview,choices=assistant_models.envelope(body,facts)
    binding=digest([str(Path(store.path).resolve()),body["project"],note["trace"],preview])
    ticket=assistant_models.authorize(body,preview,binding)
    if action=="preview":
        return ticket
    note.update(checks=assistant_models.request(preview,choices),
                review={k:v for k,v in preview.items() if k!="payload"})
    return note
