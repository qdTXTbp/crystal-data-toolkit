"""Local GSAS-II powder exchange. No GPX, executable loading or network I/O."""
from bisect import bisect_left, bisect_right
import csv
from io import StringIO
import json
import math
import re

from . import analysis, gsas_std
from .gsas_reflections import ANGLE_TOLERANCE, parse_reflections, reflections_csv
from .store import input_record
from .xrd_phases import bounded

OP = "gsas_profile"
HEADER = ["x", "y_obs", "weight", "y_calc", "y_bkg", "q"]


def source(asset, options):
    if asset["kind"] != "xrd" or not isinstance(options, dict):
        raise ValueError("请选择粉末 XRD 原件。")
    if options.get("confirmed") is not True:
        raise ValueError("请核对恒波长、2θ 度和强度通道。")
    wave = bounded(options.get("wavelength"), "波长 (Å)", .01, 10)
    if "source_sha256" in options and options["source_sha256"] != asset["sha256"]:
        raise ValueError("XRD 原件与预览时的 SHA-256 不一致。")
    info = json.loads(asset["metadata"])
    meta = info.get("conditions", {})
    axis = re.sub(r"\s+", "", str(info.get("source_axis") or "")).casefold()
    if (re.search(r"^(?:q|d|θ|theta|tof|energy)(?:$|[(/\[°_-])|rad|弧度|晶面间距|散射矢量|dspacing|å|kev", axis)
            or (info.get("quality") or {}).get("corrections") or info.get("derivation")):
        raise ValueError("请使用未经插值、删点或派生处理的 2θ (°) XRD 原件。")
    if meta.get("wavelength_angstrom") and not math.isclose(
            meta["wavelength_angstrom"], wave, rel_tol=1e-6):
        raise ValueError("波长与归档条件不一致。")
    contributions = None
    if asset["suffix"] in gsas_std.SUFFIXES:
        channel = analysis.whole(options, "channel", 0, 0, 0)
        xs, ys, contributions = gsas_std.decode(asset)
        label = "counts"
    else:
        xs, ys, label, channel = analysis.selected_series(asset, options)
    if re.search(r"^(sigma|σ|std|标准差|误差|weight|权重)(?:$|[ _(/\[])", str(label).strip().casefold()):
        raise ValueError("请勿将不确定度或权重列作为观测强度。")
    intensity = (str(label) + " " + (meta.get("intensity_unit") or "")).casefold()
    if options.get("weights") == "counts" and re.search(
            r"\bcps\b|/\s*s\b|s[⁻^-]+[¹1]|每秒|计数率|归一化|normaliz|\ba\.?u\.?\b|%", intensity):
        raise ValueError("每秒计数或相对强度不能假定原始计数权重，请使用独立实测标准差。")
    if not 0 < xs[0] < xs[-1] < 180 or any(a >= b for a,b in zip(xs,xs[1:])):
        raise ValueError("仅支持严格递增的 2θ 度，范围 (0,180)。")
    if max(ys)>1e80:
        raise ValueError("强度超出可复核范围。")
    if min(ys)<0 or max(ys)<=0:
        raise ValueError("请使用未经扣底的非负原始强度。GSAS-II XYE 读取器会改变负值。")
    if len(set(format(x,".6g") for x in xs))!=len(xs):
        raise ValueError("GSAS-II CSV 的六位有效数字无法区分部分角度，不能可靠回读。")
    return xs, ys, dict(channel=channel,wavelength=wave,confirmed=True,source_sha256=asset["sha256"]), contributions


def export_xye(asset, options):
    proof = input_record(asset)
    xs,ys,params,contributions = source(asset,options)
    mode = options.get("weights")
    if contributions is not None:
        if mode != "gsas_std":
            raise ValueError("GSAS STD 必须按每点贡献数与计数导出，不能改用单次计数权重。")
        sigma = [math.sqrt(y/n) for y, n in zip(ys, contributions, strict=True)]
    elif mode=="counts":
        if any(y!=int(y) for y in ys):
            raise ValueError("存在非整数强度，不能假定原始计数。请选择实际标准差通道。")
        sigma = None
    elif mode=="sigma":
        col = options.get("sigma_channel")
        if type(col) is not int or col==params["channel"]:
            raise ValueError("请指定独立的强度标准差通道。")
        _,sigma,_,_ = analysis.selected_series(asset,dict(channel=col))
        if any(not 1e-100 < v < 1e100 for v in sigma):
            raise ValueError("强度标准差须为有限正数，且在可计算范围内。")
    else:
        raise ValueError("请选择原始计数或实测标准差通道。")
    header = (f"# SHA256 {proof['sha256']}\n# 2theta_deg intensity"
              + (" sigma" if sigma is not None else "")
              + f" wavelength_A={params['wavelength']} channel={params['channel']} weights={mode}\n")
    body = (f"{x:.17g} {y:.17g}" + (f" {sigma[i]:.17g}" if sigma is not None else "") + "\n"
            for i,(x,y) in enumerate(zip(xs,ys)))
    return (header+"".join(body)).encode("ascii"),len(xs)


def matches(value, expected):
    # G2export_csv.ExportPowderCSV writes six significant digits.
    return value==expected or value==float(format(expected,".6g"))


def exclusion_mask(xs, ranges):
    """Use only declared closed intervals on the source grid, never infer from a NaN."""
    if not isinstance(ranges, list) or len(ranges) > 100:
        raise ValueError("排除区须为最多 100 段 2θ 角度区间。")
    mask = bytearray(len(xs))
    previous = 0
    for i, pair in enumerate(ranges, 1):
        if (not isinstance(pair, list) or len(pair) != 2
                or any(type(v) not in (int, float) for v in pair)
                or not previous < pair[0] <= pair[1] < 180):
            raise ValueError(f"排除区第 {i} 段须在 (0,180) 度内，按升序排列且不能重叠。")
        lo, hi = pair
        left, right = bisect_left(xs, lo), bisect_right(xs, hi)
        if left == right:
            raise ValueError(f"排除区第 {i} 段没有原件采样点。")
        mask[left:right] = b"\x01" * (right - left)
        previous = hi
    return mask


def parse(table, xs, ys, wave, *, excluded_ranges=None):
    if table["kind"]!="table" or table["suffix"]!=".csv":
        raise ValueError("请先将 GSAS-II 单谱 Powder CSV 作为普通表格导入同一样品。")
    params={}
    excluded = exclusion_mask(xs, [] if excluded_ranges is None else excluded_ranges)
    histogram=None
    header=False
    rows=[]
    for n, row in enumerate(analysis.tabular(table["content"],".csv"),1):
        if n>len(xs)+1024:
            raise ValueError("仅支持单个粉末谱。")
        cells=[v.strip() for v in row]
        if not header:
            if [v.lower() for v in cells]==HEADER:
                header=True
            elif len(cells)==2 and cells[0]=="Histogram" and histogram is None:
                histogram=cells[1]
            elif len(cells)==2 and cells[0].startswith("Instparm: "):
                key=cells[0][10:].strip()
                if key in params:
                    raise ValueError("仪器参数重复，请导出单个谱。")
                params[key]=cells[1]
            elif cells and cells[0].startswith("Samparm: "):
                continue
            else:
                raise ValueError("需要 GSAS-II 单谱 Powder CSV，含 x、y_obs、weight、y_calc、y_bkg、Q。")
            continue
        i=len(rows)
        if len(cells)!=6 or i>=len(xs):
            raise ValueError(f"第 {n} 行不符合单谱格式，不能拼接多份精修。")
        try:
            # GSAS-II masks x, y_calc, y_bkg and Q together, but can leave
            # a positive weight. Keep that reported value for audit only.
            masked = all(cells[j].casefold() == "nan" for j in (0, 3, 4, 5))
            if masked:
                x = xs[i]
                y, w = map(analysis.finite, cells[1:3])
                calc = bg = q = None
            else:
                x,y,w,calc,bg,q=map(analysis.finite,cells)
        except (ValueError,OverflowError):
            raise ValueError(f"第 {n} 行含缺失或非有限值。") from None
        if masked != bool(excluded[i]):
            raise ValueError(f"第 {i+1} 点与声明的排除区不符。请按同轮 GSAS-II 的排除区填写 2θ 闭区间，不要改写 CSV。")
        if not matches(x,xs[i]) or not matches(y,ys[i]):
            raise ValueError(f"第 {i+1} 点与原件的 2θ 或强度不符，请检查文件、裁剪和通道。")
        if w < 0 or max(abs(y), w) > 1e80 or (not masked and (q <= 0 or max(abs(calc), abs(bg), q) > 1e80)):
            raise ValueError(f"第 {n} 行权重、Q 或强度异常。")
        rows.append([x,y,w,calc,bg,q,None if masked else y-calc])
    if not header or not histogram or len(rows)!=len(xs):
        raise ValueError("需要单个 Histogram 和与原件等长的完整谱。")
    if params.get("Type") not in ("PXC","PNC"):
        raise ValueError("仅支持恒波长 PXC 或 PNC 粉末谱，暂不支持 TOF。")
    if "Lam" not in params or "Lam1" in params or "Lam2" in params:
        raise ValueError("本次交换仅支持单波长 Lam，请检查辐射参数。")
    lam=analysis.finite(params["Lam"])
    if not math.isclose(lam,wave,abs_tol=5.01e-7):
        raise ValueError("GSAS-II 导出波长与当前原件不一致。")
    zero = analysis.finite(params.get("Zero", 0))
    # G2lat.Pos2dsp subtracts Zero before converting 2theta to d. Lam
    # and Zero have 6 decimal places; Q has 6 significant figures.
    for index, (angle, row) in enumerate(zip(xs, rows), 1):
        if not 0 < angle - zero < 180:
            raise ValueError("零点校正后 2θ 必须在 (0,180) 度内。")
        if row[5] is None:
            continue
        expected = 4 * math.pi * math.sin(math.radians((angle - zero) / 2)) / lam
        tolerance = expected * (5.01e-6 + 5.02e-7 / lam) + math.pi ** 2 * 5.02e-7 / (90 * lam)
        if abs(row[5] - expected) > tolerance:
            raise ValueError(f"第 {index} 点的 Q (Å⁻¹) 与 2θ (°)、零点或波长不一致。")
    if not any(r[2]>0 and r[3] not in (None, 0) for r in rows):
        raise ValueError("没有含正权重的有效计算谱，请在外部程序完成计算后导出。")
    return rows, histogram, params


def calculate(db, asset, options, inputs):
    xs,ys,params,contributions=source(asset,options)
    if not isinstance(options.get("table"),str):
        raise ValueError("请选择同一样品内的 Powder CSV。")
    table=db.asset(asset["project"],options["table"])
    inputs.append(input_record(table))
    ranges = options.get("excluded_ranges", [])
    if ranges is None:
        raise ValueError("排除区不能为 null，请提供区间列表。")
    rows,hist,inst=parse(table,xs,ys,params["wavelength"],excluded_ranges=ranges)
    if contributions is not None:
        for i, (y, n, row) in enumerate(zip(ys, contributions, rows, strict=True), 1):
            # Check the actual XYE path too, for half-way decimal rounding of 1/σ².
            weight = n/y if y else 0
            via_sigma = 1/math.sqrt(y/n)**2 if y else 0
            if not (matches(row[2], weight) or matches(row[2], via_sigma)):
                raise ValueError(f"第 {i} 点权重与 GSAS STD 贡献数不符，请核对同轮三列 XYE。")
        params.update(weights="gsas_std", contribution_range=[min(contributions), max(contributions)])
    params.update(table=table["id"],histogram=hist,instrument=inst)
    if "table_sha256" in options and options["table_sha256"]!=table["sha256"]:
        raise ValueError("关联 CSV 已变化。")
    params["table_sha256"]=table["sha256"]
    n=sum(r[2]>0 and r[6] is not None for r in rows)
    rms=math.sqrt(math.fsum(r[6]**2 for r in rows if r[2]>0 and r[6] is not None)/n)
    metrics={"总点数":len(rows),"正权重点数":n,"正权重点 RMSE":rms}
    warnings=["实验性外部结果复核。RMSE 取正权重点的未加权残差，非 GSAS-II 的 Rwp。",
              "差值按导出实测减计算得到，计算曲线已含背景。逐点一致不代表模型收敛或物相定量有效。"]
    if contributions is not None:
        warnings.append(f"GSAS STD · 每点贡献数 {min(contributions)}–{max(contributions)}。"
                        "按计数 I 和贡献数 n 计算 σ = √(I/n)，零计数权重为零。")
    excluded = 0
    if ranges:
        excluded = sum(r[6] is None for r in rows)
        params["excluded_ranges"] = ranges
        metrics["排除点数"] = excluded
        span = "、".join(f"{a}–{b}°" for a, b in ranges)
        warnings.append(f"排除区 2θ {span} 共 {excluded} 点。按原件行序定位并核对实测强度，无法复核遮蔽点的外部角度与 Q。"
                        "保留导出权重，计算、背景、Q、差值留空，不参与 RMSE。请核对同轮 Histogram。")
    if n+excluded<len(rows):
        warnings.append("零权重点只绘制，不参与 RMSE。请核对 GSAS-II 中的排除区与拟合范围。")
    data = dict(summary=f"GSAS-II · {len(rows)} 点 · RMSE {rms:.5g}", metrics=metrics,
                warnings=warnings, rows=[metrics], gsas_profile=rows)
    if contributions is not None:
        # Use exact source counts and contributions rather than rounded CSV weights.
        # Only STD here guarantees that those are the input weights.
        used = [(n, row[1], row[6]) for n, row in zip(contributions, rows, strict=True)
                if row[1] > 0 and row[6] is not None]
        wr = 100 * math.sqrt(math.fsum(n*delta**2/y for n, y, delta in used)
                             / math.fsum(n*y for n, y, _ in used))
        metrics["STD 逐点 Rwp (%)"] = wr
        data["gsas_contributions"] = contributions
        data["summary"] += f" · STD 逐点 Rwp {wr:.5g}%"
        warnings.append("STD 逐点 Rwp 使用未扣背景的观测强度与导出计算谱。"
                        "排除区、拟合范围和导出舍入可能影响与外部报告的比较。")
    if excluded:
        data["summary"] += f" · 排除 {excluded} 点"
    if "reflections" in options or "reflections_sha256" in options:
        key = options.get("reflections")
        if not isinstance(key, str) or not key or key == table["id"]:
            raise ValueError("请另选当前样品的 reflection list CSV file。")
        refl = db.asset(asset["project"], key)
        inputs.append(input_record(refl))
        if "reflections_sha256" in options and options["reflections_sha256"] != refl["sha256"]:
            raise ValueError("关联反射表已变化。")
        details, phases = parse_reflections(refl, hist, params["wavelength"],
                                           analysis.finite(inst.get("Zero", 0)), xs)
        params.update(reflections=key, reflections_sha256=refl["sha256"],
                      reflection_tolerance_deg=ANGLE_TOLERANCE, phase_summary=phases)
        metrics.update({"相数": len(phases), "反射数": len(details),
                        "谱内反射数": sum(p["谱内反射数"] for p in phases)})
        data.update(rows=phases, gsas_reflections=details)
        data["summary"] += f" · {len(phases)} 相 · {len(details)} 条反射"
        warnings.append("刻线为外部计算反射，相号对应 GSAS-II 的 phase #。同名 Histogram 和几何一致不能证明同轮精修，须人工核对来源。")
        warnings.append(f"d 与校正后 2θ 的一致性筛查容差 {ANGLE_TOLERANCE}°，另计导出舍入，不用于判定精度或物相含量。")
        if metrics["谱内反射数"] < len(details) or any(not p["谱内反射数"] for p in phases):
            warnings.append("部分反射或相不在实测范围内，仅绘制谱内刻线，反射明细保留完整记录。")
    fields = ("refinement", "refinement_sha256", "refinement_block", "mass_unit", "same_refinement")
    if any(k in options for k in fields):
        from . import gsas_pdcif
        key = options.get("refinement")
        if not isinstance(key, str) or not key or options.get("same_refinement") is not True:
            raise ValueError("请选择精修交换 CIF，并核对样品、仪器、数据块与同轮精修报告。")
        report = db.asset(asset["project"], key)
        if report["kind"] != "gsas_cif" or report["suffix"] != ".cif":
            raise ValueError("请从当前样品中选择 GSAS-II 精修交换 CIF。")
        if report["sha256"] != options.get("refinement_sha256"):
            raise ValueError("精修 CIF 与预览的原件不一致。")
        inputs.append(input_record(report))
        result = gsas_pdcif.read(report["content"], options.get("refinement_block"),
                                options.get("mass_unit"), params["wavelength"])
        phases, sites = result["phases"], result["sites"]
        by_name = {p["相名"]: p for p in phases}
        # Keep the reflection file's order and its phase # for the tick plot.
        if "phase_summary" in params:
            ordered = params["phase_summary"]
            if len(ordered) != len(by_name) or {p["相名"] for p in ordered} != set(by_name):
                raise ValueError("反射表与精修 CIF 物相名称不一致，请核对是否来自同一精修。")
        else:
            ordered = [{"相名": p["相名"]} for p in phases]
        counts = {name: 0 for name in by_name}
        for site in sites:
            counts[site["相名"]] += 1
        rows = []
        for item in ordered:
            p = by_name[item["相名"]]
            row = {**item, "CIF 相号": p["相号"], "空间群": p["空间群"], "位点数": counts[p["相名"]]}
            if options["mass_unit"] != "none":
                row.update({k: p[k] for k in ("质量分数 (%)", "标准不确定度 (%)")})
            rows.append(row)
        data.update(rows=rows, gsas_phases=phases, gsas_sites=sites)
        params.update({k: options[k] for k in fields})
        metrics.update({"精修相数": len(phases), "精修位点数": len(sites)})
        data["summary"] += f" · pdCIF {len(phases)} 相 {len(sites)} 位点"
        warnings.extend(result["warnings"])
    return params, data


def profile_csv(rows, contributions=None):
    stream=StringIO(newline="")
    writer=csv.writer(stream)
    fields = [*HEADER[:-1],"Q","observed_minus_calculated"]
    has_mask = any(row[6] is None for row in rows)
    if has_mask:
        fields.extend(["excluded", "x_source", "included_in_rmse"])
    if contributions is not None:
        if len(contributions) != len(rows):
            raise ValueError("GSAS STD 贡献数与谱点数不符。")
        fields.extend(["std_contributions", "std_sigma"])
    writer.writerow(fields)
    for i, row in enumerate(rows):
        values = list(row)
        if has_mask:
            masked = row[6] is None
            values.extend([int(masked), "original" if masked else "gsas",
                           int(not masked and row[2] > 0)])
        if contributions is not None:
            values.extend([contributions[i], math.sqrt(row[1]/contributions[i])])
        writer.writerow(values)
    return stream.getvalue().encode("utf-8-sig")


def draw(fig,data,cfg):
    if data.get("gsas_reflections"):
        count = len(data["rows"])
        main, ticks, diff = fig.subplots(3, 1, sharex=True,
            gridspec_kw={"height_ratios": [3, max(.65, .22 * count), 1]})
        labels = list(range(count))
        positions = [[] for _ in labels]
        for row in data["gsas_reflections"]:
            summary = data["rows"][row["phase_id"]]
            if (summary["谱内反射数"] and summary["谱内最小 2θ (°)"] <= row["two_theta_deg"]
                    <= summary["谱内最大 2θ (°)"]):
                positions[row["phase_id"]].append(row["two_theta_deg"])
        for phase, values in enumerate(positions):
            ticks.vlines(values, phase - .35, phase + .35, linewidth=cfg["line"],
                         colors="black" if cfg["mono"] else f"C{phase % 10}")
        ticks.set_ylim(count - .5, -.5)
        ticks.set_yticks(labels, fontsize=6, labels=[str(n) for n in labels])
        ticks.set_ylabel("相号")
    else:
        main,diff=fig.subplots(2,1,sharex=True,gridspec_kw={"height_ratios":[3,1]})
    x,y,_,calc,bg,_,res=zip(*data["gsas_profile"])
    c=["black",".35",".55","black"] if cfg["mono"] else ["#0072B2","#D55E00","#009E73","#704692"]
    if None in calc:
        main.plot(x,[yi if ci is not None else None for yi,ci in zip(y,calc)],
                  ".",ms=1.7,color=c[0],label="实测")
        main.plot(x,[yi if ci is None else None for yi,ci in zip(y,calc)],
                  "o",ms=2,mfc="none",mew=.45,color=c[2],label="排除点")
    else:
        main.plot(x,y,".",ms=1.7,color=c[0],label="实测")
    main.plot(x,calc,color=c[1],lw=cfg["line"],label="计算")
    main.plot(x,bg,"--",color=c[2],lw=cfg["line"],label="背景")
    diff.axhline(0,color=".55",lw=.5)
    diff.plot(x,res,color=c[3],lw=cfg["line"])
    if cfg["legend"]:
        main.legend()
    main.set_ylabel("强度")
    diff.set_ylabel("实测 − 计算")
    diff.set_xlabel("2θ (°)")
    if cfg["reverse"]:
        main.invert_xaxis()
