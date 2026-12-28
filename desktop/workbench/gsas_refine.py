"""Local, cancellable monochromatic powder refinement using a managed GSAS-II.

Only the component manager supplies python, gsas_root and scratch. No program,
script, project or path is selected by a sample or a request. The caller owns
sample identity, job lifetime and the atomic result/provenance transaction.
"""
from concurrent.futures import CancelledError
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import time

import numpy as np

from . import gsas_exchange, gsas_refine_cif, gsas_reflections
from .xrd_phases import bounded

_STAGE = {"background": "背景", "scale": "分相标度", "cell": "晶胞参数", "zero": "零点偏移"}
_ALLOWED = {"confirmed", "source_sha256", "wavelength", "weights", "channel", "sigma_channel",
            "excluded_ranges", "instrument", "instrument_confirmed", "cycles", "stages",
            "background_terms", "phases", "phase_sha256"}
_INSTRUMENT = {"Zero": (-5, 5), "Polariz.": (0, 1), "U": (-10000, 10000),
               "V": (-10000, 10000), "W": (-10000, 10000), "X": (-1000, 1000),
               "Y": (-1000, 1000), "Z": (-1000, 1000), "SH/L": (.002, 1)}
_WORKER = Path(__file__).resolve().with_name("gsas_refine_worker.py")


def _instrument(raw, lo, hi):
    if not isinstance(raw, dict) or set(raw) != set(_INSTRUMENT):
        raise ValueError("请提供 PXC 单波长仪器参数 Zero、Polariz.、U、V、W、X、Y、Z、SH/L。")
    d = {k: bounded(raw[k], k, *limits) for k, limits in _INSTRUMENT.items()}
    if not 0 < lo - d["Zero"] < hi - d["Zero"] < 180:
        raise ValueError("零点校正后 2θ 必须在 (0, 180)° 内。")
    # GSASIImath.getCWsig and getCWgam. Check continuous minima, not
    # merely a few representative peak positions.
    t0, t1 = (math.tan(math.radians(deg / 2)) for deg in (lo, hi))
    t = [t0, t1]
    u, v, w, x, y, z = (d[k] for k in "UVWXYZ")
    if u > 0 and t0 < -v/(2*u) < t1:
        t.append(-v/(2*u))
    if x > 0 and 0 < -y/x < 1:
        q = (-y/x) / math.sqrt(1 - (y/x)**2)
        if t0 < q < t1:
            t.append(q)
    if min(u*r*r + v*r + w for r in t) <= 0 or min(x*math.hypot(1,r) + y*r + z for r in t) < 0:
        raise ValueError("测量范围内高斯方差须为正，洛伦兹展宽不能为负。请复核仪器参数。")
    return d


def _prepare(asset, phases, options):
    if not isinstance(options, dict) or set(options) - _ALLOWED:
        raise ValueError("本机精修仅接受登记的选项，不能指定外部脚本、文件或命令。")
    if options.get("instrument_confirmed") is not True:
        raise ValueError("请核实恒波长 X 射线、单色光及实际仪器参数，勿将教学参数用于测量结论。")
    if not isinstance(phases, (list, tuple)) or not 1 <= len(phases) <= 8:
        raise ValueError("请选择 1–8 个同一样品的不同结构 CIF。")
    for key, field in (("phases", "id"), ("phase_sha256", "sha256")):
        values = [a[field] for a in phases]
        if len(set(values)) != len(values) or key in options and options[key] != values:
            raise ValueError("物相原件重复、顺序不符或内容已变化。")
    stages = options.get("stages", ["background", "scale"])
    if not isinstance(stages, list) or not stages or stages != [s for s in _STAGE if s in stages]:
        raise ValueError("请按背景、分相标度、晶胞参数、零点偏移的顺序选择至少一步，不能重复。")
    cycles = options.get("cycles", 5)
    terms = options.get("background_terms", 3)
    if type(cycles) is not int or not 1 <= cycles <= 20:
        raise ValueError("每步最大循环次数须为 1–20 的整数。")
    if type(terms) is not int or not 1 <= terms <= 12:
        raise ValueError("背景项数须为 1–12 的整数。")
    if type(options.get("channel", 0)) is not int:
        raise ValueError("强度通道须为整数。")
    xye, count = gsas_exchange.export_xye(asset, options)
    xs, ys, params, contributions = gsas_exchange.source(asset, options)
    ranges = options.get("excluded_ranges", [])
    mask = gsas_exchange.exclusion_mask(xs, ranges)
    if any(a < xs[0] or b > xs[-1] or a >= b for a, b in ranges):
        raise ValueError("排除区须落在实测范围内，起点小于终点。")
    if count != len(xs) or count > 150000 or sum(y > 0 and not m for y, m in zip(ys, mask)) < 20:
        raise ValueError("精修需至少 20 个未排除的正强度点，总点数上限 15 万。")
    inst = _instrument(options.get("instrument"), xs[0], xs[-1])
    params.update(instrument=inst, instrument_confirmed=True, background_terms=terms, stages=stages,
                  cycles=cycles, weights=options["weights"], excluded_ranges=ranges,
                  phases=[a["id"] for a in phases], phase_sha256=[a["sha256"] for a in phases])
    if options["weights"] == "sigma":
        params["sigma_channel"] = options["sigma_channel"]
    # Keep engine units and names. Never parse file paths or arbitrary
    # instrument expressions supplied by a client.
    header = ("#GSAS-II instrument parameter file for Crystal PXC\nType:PXC;Bank:1\n"
              f"Lam:{params['wavelength']:.17g};Azimuth:0.0\n"
              + ";".join(f"{k}:{v:.17g}" for k, v in inst.items()) + "\n")
    files = {"data.xye": xye, "crystal.instprm": header.encode("ascii")}
    specs, warnings, structures = [], [], set()
    for i, phase in enumerate(phases, 1):
        cif, check, notes = gsas_refine_cif.prepare(phase, asset["project"], f"P{i:02d}",
                                                   params["wavelength"], xs[-1])
        signature = sha256(cif.partition(b"\n")[2]).digest()
        if signature in structures:
            raise ValueError("多个 CIF 的结构模型相同，不能独立拟合标度。")
        structures.add(signature)
        files[f"p{i:02d}.cif"] = cif
        specs.append(check)
        warnings.extend(notes)
    request = dict(phases=specs, stages=stages, background_terms=terms,
                   cycles=cycles, excluded_ranges=ranges)
    files["request.json"] = json.dumps(request, allow_nan=False).encode("ascii")
    return params, files, warnings, xs, ys, mask, contributions


def _env(folder, python):
    system = Path(os.environ.get("SystemRoot", os.sep))
    search = [python.parent / "Library/bin", python.parent, system / "System32", system]
    return {k: str(v) for k, v in dict(
        SystemRoot=system, WINDIR=system, PATH=os.pathsep.join(str(d) for d in search if d.is_dir()),
        HOME=folder, USERPROFILE=folder, LOCALAPPDATA=folder, APPDATA=folder, TEMP=folder, TMP=folder,
        MPLBACKEND="Agg", MPLCONFIGDIR=folder/"mpl", OPENBLAS_NUM_THREADS=1,
        OMP_NUM_THREADS=1, MKL_NUM_THREADS=1).items()}


def _cancel(event):
    if event is not None and event.is_set():
        raise CancelledError("已取消精修。")


def _status(folder):
    try:
        return int((folder/"step").read_text("ascii"))
    except (OSError, ValueError):
        return -1


def _message(status, stages):
    if status == 0:
        return 10, "加载本机 GSAS-II 组件"
    if status == 1:
        return 15, "核对恒波长及仪器参数"
    if 10 < status < 19:
        return 17 + status - 10, f"读取物相 {status-10}，核对空间群和位点"
    if 20 <= status < 20 + len(stages):
        i = status - 20
        return 26 + 60 * i // len(stages), f"精修 {i+1}/{len(stages)} · {_STAGE[stages[i]]}"
    if status >= 30:
        return 90, "整理实测谱、计算谱、背景和反射表"
    return 6, "启动精修组件"


def _run_worker(folder, python, root, stages, cancel, progress, timeout):
    _cancel(cancel)
    start = time.monotonic()
    args = [str(python), "-I", "-B", "-u", "-X", "utf8", str(_WORKER), str(root)]
    with (folder/"engine.log").open("xb") as log:
        process = subprocess.Popen(args, cwd=folder, env=_env(folder, python), stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=subprocess.STDOUT,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            previous = None
            while process.poll() is None:
                _cancel(cancel)
                if time.monotonic() - start > timeout:
                    raise TimeoutError("GSAS-II 精修超时，请检查结构规模、步数或仪器参数。")
                if log.tell() > 8_000_000:
                    raise ValueError("GSAS-II 日志超过上限，已停止此次计算。")
                status = _status(folder)
                if status != previous and status >= 0:
                    progress(*_message(status, stages))
                    previous = status
                try:
                    process.wait(timeout=.1)
                except subprocess.TimeoutExpired:
                    pass
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
    _cancel(cancel)
    status = _status(folder)
    if process.returncode or status != 31:
        if 10 < status < 19:
            raise ValueError(f"GSAS-II 无法确认物相 {status-10}。请核对 CIF 位点、空间群、晶胞和原点设置。")
        if 20 <= status < 20 + len(stages):
            raise ValueError(f"{_STAGE[stages[status-20]]}精修失败，未获得完整解。请核对物相、权重及约束后重试。")
        raise ValueError(f"GSAS-II 在“{_message(status, stages)[1]}”时失败，请检查组件自检和输入条件。")


def _read(folder, name, limit):
    path = folder / name
    if not path.is_file() or path.is_symlink() or path.stat().st_size > limit:
        raise ValueError("本机精修输出不完整或过大。")
    return path.read_bytes()


def _profile(folder, params, files, xs, ys, mask, result):
    payload = _read(folder, "profile.f64", len(xs)*56)
    if len(payload) != len(xs)*56:
        raise ValueError("本机精修点数与原始数据不一致。")
    x, y, w, yc, bg, q, excluded = np.frombuffer(payload, dtype="<f8").reshape(-1,7).T
    if not (np.array_equal(x, xs) and np.array_equal(y, ys)
            and np.array_equal(excluded, list(mask))):
        raise ValueError("本机精修输出的角度、计数或排除区与原件不符。")
    # The Topas reader assigns zero weight to zero counts even in a three-column file.
    weight = np.zeros_like(y)
    if params["weights"] == "counts":
        np.divide(1., y, out=weight, where=y>0)
    else:
        sig = np.fromiter((float(r.split()[2]) for r in files["data.xye"].splitlines()[2:]),
                          dtype=float, count=len(xs))
        np.divide(1., sig**2, out=weight, where=y>0)
    if not np.allclose(w, weight, rtol=1e-12, atol=0) or not np.isfinite(w).all():
        raise ValueError("GSAS-II 精修权重与输入的计数或标准差不一致。")
    if not math.isclose(result["wavelength"], params["wavelength"], rel_tol=1e-12):
        raise ValueError("GSAS-II 精修波长与输入不一致。")
    zero = result["zero"]
    keep = excluded == 0
    used = keep & (w > 0)
    if not 0 < xs[0] - zero < xs[-1] - zero < 180:
        raise ValueError("精修后零点超出量程。")
    expected_q = 4 * np.pi * np.sin(np.radians((x[keep]-zero)/2)) / params["wavelength"]
    if (not np.allclose(q[keep], expected_q, rtol=1e-10, atol=1e-12)
            or not np.isfinite([yc[keep], bg[keep]]).all() or not np.any(yc[used] != bg[used])):
        raise ValueError("本机精修的 Q、背景或物相衍射信号无效。")
    delta = y-yc
    mse = float(np.mean(delta[used]**2))
    chi2 = float(np.dot(w[used], delta[used]**2))
    total_norm = float(np.dot(w, y**2))
    norm = float(np.dot(w[used], y[used]**2))
    if not all(math.isfinite(v) for v in (mse, chi2, total_norm, norm)) or norm <= 0:
        raise ValueError("精修权重或强度超出可计算范围。")
    active = 100*math.sqrt(chi2 / norm)
    reported = result["stages"][-1]
    # GSAS-II 5.11.2 masks residuals in excluded regions, but its denominator
    # can include those observed points. Preserve both definitions.
    all_points = 100*math.sqrt(chi2/total_norm)
    if (not math.isclose(chi2, reported["chi2"], rel_tol=1e-7, abs_tol=1e-8)
            or not any(math.isclose(r, reported["rwp"], rel_tol=1e-7, abs_tol=1e-8)
                       for r in (active, all_points))):
        raise ValueError("本机精修的加权残差与报告不一致，未归档。")
    result["rwp_denominator"] = ("all_observations" if norm != total_norm and
                                 abs(all_points-reported["rwp"]) < abs(active-reported["rwp"])
                                 else "included_observations")
    rows = np.column_stack([x, y, w, yc, bg, q, delta]).tolist()
    for i in np.flatnonzero(~keep):
        rows[i][3:] = [None]*4
    metrics = {"总点数":len(xs), "正权重点数":int(used.sum()), "排除点数":int((~keep).sum()),
               "正权重点 RMSE":math.sqrt(mse), "GSAS-II Rwp (%)":reported["rwp"],
               "有效点 Rwp (%)":active, "拟合优度 GOF":reported["gof"], "零点偏移 (°)":zero}
    return rows, metrics


def _assemble(folder, phases, params, files, warnings, xs, ys, mask, contributions):
    info = json.loads(_read(folder, "result.json", 1_000_000))
    if ([s["stage"] for s in info["stages"]] != params["stages"]
            or [s["alias"] for s in info["phases"]] != [f"P{i+1:02d}" for i in range(len(phases))]
            or len(info["background"]) != params["background_terms"]):
        raise ValueError("本机精修条件或物相顺序不符。")
    rows, metrics = _profile(folder, params, files, xs, ys, mask, info)
    raw = _read(folder, "hkl.csv", 16_000_000)
    reflections, summaries = gsas_reflections.parse_reflections(
        dict(kind="table", suffix=".csv", content=raw), info["histogram"],
        params["wavelength"], info["zero"], xs)
    if [s["相名"] for s in summaries] != [s["alias"] for s in info["phases"]]:
        raise ValueError("精修结果与反射表的物相编号不一致。")
    for phase, summary, source in zip(info["phases"], summaries, phases, strict=True):
        phase.update(asset=source["id"], sha256=source["sha256"], name=source["name"])
        summary.update({"原件": gsas_reflections.safe_name(source["name"]),
                        "空间群":phase["space_group"], "分相标度":phase["scale"],
                        "体积 (Å³)":phase["cell"]["volume"]})
        if phase["scale"] <= 0 or not summary["谱内反射数"]:
            warnings.append(f"{phase['alias']} 标度非正或无谱内反射，请核对物相及测量范围。")
    metrics.update({"相数":len(phases), "反射数":len(reflections),
                    "谱内反射数":sum(s["谱内反射数"] for s in summaries)})
    logs = []
    for i, step in enumerate(info["stages"], 1):
        title = _STAGE[step["stage"]]
        state = {True:"收敛", False:"未收敛", None:"收敛状态未知"}[step["converged"]]
        logs.append(f"{i} · {title} · {state} · 参数 {step['nvars']} 个 · "
                    f"Rwp {step['rwp']:.7g}% · GOF {step['gof']:.7g}")
        if step["converged"] is not True:
            warnings.append(f"{title}精修{state}，需复核模型及残差。")
        if step["singular"] or step["caution"] or step["frozen"]:
            warnings.append(f"{title}步骤存在奇异解、冻结参数或引擎警告，请复核。")
    final = info["stages"][-1]
    info["log"] = logs
    if info["rwp_denominator"] == "all_observations":
        warnings.append("GSAS-II 的 Rwp 分母含排除区内的观测点。有效点 Rwp 在分子和分母均剔除排除区。")
    if any(mask):
        warnings.append("排除区保留实测点和原始权重，计算、背景、Q、残差为空。零权重点不参与 RMSE。")
    elif metrics["正权重点数"] < len(rows):
        warnings.append("零计数点按 GSAS-II XYE 规则取零权重，不参与 RMSE。")
    if "scale" not in params["stages"]:
        warnings.append("未精修各相标度，按固定初值计算。")
    warnings.append("实验性恒波长粉末精修。分相标度不等于物相质量分数，算法收敛不能证明模型正确。")
    params.update(engine="GSAS-II", engine_version=info["version"], engine_revision=info["revision"],
                  generated_sha256={name:sha256(b).hexdigest() for name,b in files.items()})
    data = dict(summary=f"GSAS-II · {len(phases)} 相 · {len(rows)} 点 · Rwp {final['rwp']:.5g}%",
                rows=summaries, metrics=metrics, warnings=warnings, gsas_profile=rows,
                gsas_reflections=reflections, refinement=info)
    if contributions is not None:
        data["gsas_contributions"] = contributions
    json.dumps(data, allow_nan=False)
    return params, data


def run(asset, phases, options, *, python, gsas_root, scratch, cancel=None, progress=None, timeout=300):
    """Run synchronously on a background thread. Cancel with threading.Event.

    Returns (params, data) after child termination and validation. Never touches
    project state. A cancelled or stale job must not be archived by the caller.
    """
    callback = progress or (lambda percent, message: None)
    _cancel(cancel)
    callback(1, "核对精修原件、仪器参数和排除区")
    ready = _prepare(asset, phases, options)
    _cancel(cancel)
    interpreter, root, base = map(Path, (python, gsas_root, scratch))
    if (not all(p.is_absolute() for p in (interpreter, root, base))
            or not interpreter.is_file() or not (root/"GSASII/GSASIIscriptable.py").is_file()
            or not _WORKER.is_file()):
        raise ValueError("GSAS-II 组件未就绪，请先完成安装与自检。")
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("精修时限须为正数。")
    base.mkdir(parents=True, exist_ok=True)
    params, files = ready[:2]
    with TemporaryDirectory(dir=base, prefix="gsas-") as tmp:
        folder = Path(tmp)
        for name, content in files.items():
            (folder / name).write_bytes(content)
        _run_worker(folder, interpreter, root, params["stages"], cancel, callback, timeout)
        callback(94, "复核权重、残差、反射和物相编号")
        _cancel(cancel)
        if any(_read(folder, name, len(content)) != content for name, content in files.items()):
            raise ValueError("本机精修输入副本已变化。")
        output = _assemble(folder, phases, *ready)
    _cancel(cancel)
    callback(98, "精修结果已核对，等待归档")
    _cancel(cancel)
    return output


def verify_archived(db, item):
    """Verify the 5.2.3 review receipt without a local engine, job or script.

    The transport manifest protects a complete table. The receipt binds a
    particular result to the ordered raw inputs and parameters actually shown
    for review. Neither checksum is an author signature.
    """
    from .store import pack, input_record
    from .research_records import verify_identity

    def require(ok):
        if not ok:
            raise ValueError("GSAS-II 精修归档中的原件、参数或结果与复核记录不一致。")

    try:
        params, data = json.loads(item["params"]), json.loads(item["data"])
        verify_identity(item, params)
        proof = params.pop("provenance")
        inputs, job = proof["inputs"], proof["job"]
        require(proof["method"] == item["operation"] == "gsas_refine"
                and proof["revision"] == "gsas-local-1" and proof["parent"] is None
                and proof["reference_library"] is None and re.fullmatch("[0-9a-f]{32}", job)
                and (proof["retry_of"] is None or re.fullmatch("[0-9a-f]{32}", proof["retry_of"]))
                and type(inputs) is list and 2 <= len(inputs) <= 9)
        require(sha256(item["data"].encode()).hexdigest() == proof["output_sha256"])
        digest = sha256((job + pack(inputs)).encode())
        digest.update(pack(dict(params=params, data=data)).encode())
        require(digest.hexdigest() == proof["review_sha256"])
        require([r["id"] for r in inputs] == [item["asset"], *params["phases"]])
        sources = []
        for record in inputs:
            require(re.fullmatch("[0-9a-f]{32}", record["id"]))
            row = db.execute("SELECT * FROM assets WHERE project=? AND id=?",
                             (item["project"], record["id"])).fetchone()
            require(row is not None)
            original = dict(row)
            # Conditions can be corrected after archiving. Reconstruct this
            # calculation with its own snapshot and the immutable originals.
            meta = json.loads(original["metadata"])
            meta["conditions"] = record["conditions"]
            original.update(metadata=pack(meta), mapping=meta.get("mapping"))
            require(input_record(original) == record)
            sources.append(original)
        options = {k:v for k,v in params.items() if k in _ALLOWED}
        expected, files, _, xs, ys, mask, contributions = _prepare(sources[0], sources[1:], options)
        fit = data["refinement"]
        expected.update(engine="GSAS-II", engine_version=fit["version"], engine_revision=fit["revision"],
                        generated_sha256={k:sha256(v).hexdigest() for k,v in files.items()})
        require(params == expected and fit["wavelength"] == params["wavelength"]
                and [s["stage"] for s in fit["stages"]] == params["stages"]
                and len(fit["background"]) == params["background_terms"]
                and len(fit["phases"]) == len(data["rows"]) == len(inputs) - 1
                and contributions == data.get("gsas_contributions"))
        for i, (phase, record) in enumerate(zip(fit["phases"], inputs[1:], strict=True), 1):
            require(phase["alias"] == f"P{i:02d}" and phase["asset"] == record["id"]
                    and phase["sha256"] == record["sha256"] and phase["name"] == record["name"])
        for point, x, y, excluded in zip(data["gsas_profile"], xs, ys, mask, strict=True):
            require(len(point) == 7 and point[:2] == [x,y]
                    and all((v is None) == bool(excluded) for v in point[3:]))
    except (AttributeError, IndexError, KeyError, OverflowError, TypeError, ValueError) as exc:
        raise ValueError("GSAS-II 精修归档校验失败，请核对原件、参数和复核版本。") from exc


def add_publication(outputs, params, data):
    """Add the local (never external CSV-import) refinement record and caption."""
    from .app import csv_result
    fit = data["refinement"]
    outputs["gsas-profile.csv"] = gsas_exchange.profile_csv(
        data["gsas_profile"], data.get("gsas_contributions"))
    outputs["gsas-reflections.csv"] = gsas_reflections.reflections_csv(data["gsas_reflections"])
    outputs["gsas-refinement.json"] = json.dumps(
        fit, ensure_ascii=False, allow_nan=False, indent=2).encode("utf-8")
    cells = []
    for phase in fit["phases"]:
        row = {"相名":phase["alias"], "结构原件":gsas_reflections.safe_name(phase["name"]),
               "原件 SHA-256":phase["sha256"], "空间群":phase["space_group"],
               "分相标度":phase["scale"]}
        for key, label in (("length_a","a (Å)"), ("length_b","b (Å)"), ("length_c","c (Å)"),
                           ("angle_alpha","α (°)"), ("angle_beta","β (°)"),
                           ("angle_gamma","γ (°)"), ("volume","V (Å³)")):
            row[label] = phase["cell"][key]
            row["u " + label] = phase["cell_esd"].get(key)
        cells.append(row)
    outputs["gsas-cells.csv"] = csv_result({"rows":cells})
    variables = [{"步骤":i, "新增精修项":_STAGE[step["stage"]], "GSAS-II 变量":p["name"],
                  "值":p["value"], "标准不确定度":p["esd"]}
                 for i, step in enumerate(fit["stages"], 1) for p in step["variables"]]
    outputs["gsas-variables.csv"] = csv_result({"rows":variables})
    mode = {"counts":"原始计数，正计数权重 1/I", "sigma":"独立测量标准差，正计数权重 1/σ²",
            "gsas_std":"GSAS STD 贡献数 n，正计数权重 n/I"}[params["weights"]]
    note = [f"本机 GSAS-II {fit['version']} · PXC · λ = {params['wavelength']:g} Å · 2θ (°)。",
            f"{mode}。零计数的权重为零。差值为实测减计算，计算谱已含背景。",
            f"第一类切比雪夫背景 {params['background_terms']} 项，每步最多 {params['cycles']} 次循环。",
            *fit["log"], "参数、晶胞及反射见附件。空白标准不确定度表示固定或不可用。"]
    if params["excluded_ranges"]:
        span = "、".join(f"{lo:g}–{hi:g}°" for lo, hi in params["excluded_ranges"])
        note.append(f"2θ 排除区 {span}，共 {data['metrics']['排除点数']} 点。空心点不参与拟合。")
    return "\n" + "\n".join(note)
