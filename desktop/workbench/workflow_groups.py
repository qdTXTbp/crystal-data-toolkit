"""Recoverable multi-specimen execution of a pinned local workflow."""
from hashlib import sha256
import json
from statistics import fmean, stdev
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED

from . import analysis, batches, batch_summary, workflows as wf
from . import research, workflow_nodes as ids
from .store import input_record, now, pack
from .report_nodes import config as settings

STATES = {"pending":"未完成","review":"待复核","failed":"失败","done":"已完成"}
LABELS = {"series_trend":"序列特征窗趋势","colorimetry":"CIE 透射色度","absorption":"吸光度换算","absorption_bands":"吸收带与特征窗口",
          "preprocess":"预处理","peaks":"寻峰","fit":"峰型拟合","cell":"晶胞参数","sites":"分数坐标及占位",
          "simulate":"模拟衍射","gem":"宝石观察","sheet_table":"派生三线表",
          "sheet_plot":"数据表联动图","sheet_grid":"网格制图","paper_table":"论文三线表"}
LABELS.update({key:research.LABELS[key] for key in research.TEMPLATES})



def conditions(meta):
    labels={"run":"测次","direction":"方向","treatment":"处理状态","laser_nm":"激发波长 nm",
            "temperature_c":"温度 °C","instrument":"仪器","polarization":"偏振","power_mw":"功率 mW",
            "integration_s":"积分 s","path_mm":"光程 mm","wavelength_angstrom":"波长 Å"}
    cond=meta.get("conditions",{})
    obs=meta.get("observation",{})
    entries=[f"{label} {cond[key]}" for key,label in labels.items() if cond.get(key) is not None]
    entries.extend(f"{key} {obs[key]}" for key in ("测次","测量方向","处理状态","折射率测量条件","密度测法")
                   if obs.get(key))
    if meta.get("space_group"):
        entries.append("空间群 "+str(meta["space_group"]))
    if info := meta.get("instrument_text"):
        entries.append(f"XYDATA · 第 {info['start_line']}–{info['end_line']} 行")
        entries.extend(v for v in (info["data_type"], info["axis"]) if v)
    if meta.get("jcamp"):
        block = meta["jcamp"]
        entries.append(f"JCAMP-DX 谱块 {block['id']}（共 {block['count']} 块）")
        entries.extend(v for v in (block.get("data_type"), block.get("axis")) if v)
    return " · ".join(entries)


def describe(asset, flow, reference=None, *, archived=False, db=None):
    """Compare the actual imported columns, never the file name or display curve."""
    meta=json.loads(asset["metadata"])
    spec=flow["spec"]
    kind=asset["kind"]
    channels=meta.get("channels",[])
    cond=meta.get("conditions",{})
    channel=spec["channel"]
    unit=cond.get("intensity_unit")
    reason=""
    if kind!=spec["kind"] or kind in analysis.AXIS and channel>=len(channels):
        reason="原件类型或通道与模板不匹配"
    elif reference:
        reason=batches.mismatch(reference,kind,meta)
    schema=None
    if kind=="table":
        sheet=meta.get("sheet")
        if not sheet:
            try:
                headings=ids.stored_headings(db,asset,meta)
                ids.check_raw(spec,headings)
                if not headings or not all(headings) or len(set(headings))!=len(headings):
                    raise ValueError("普通原表需要唯一且非空的表头。")
                schema=dict(raw=True,headings=headings)
                if reference and reference.get("sheet")!=schema:
                    reason="原表列名、顺序或表类型不同"
            except ValueError as exc:
                reason=reason or str(exc)
        else:
            cols=sheet["columns"]
            schema=dict(header=sheet["header"],columns=[
                {k:c.get(k) for k in ("role","unit","formula","live","uncertainty")} for c in cols])
            if sheet["header"] and meta.get("rows"):
                schema["headings"]=meta["rows"][0]
            if ids.has_table_methods(spec):
                try:
                    headings=ids.stored_headings(db,asset,meta)
                    ids.check_columns(spec,headings)
                    if sheet["header"]:
                        schema["headings"]=headings
                except ValueError as exc:
                    reason=reason or str(exc)
            if reference and reference.get("sheet")!=schema:
                reason="派生表列角色、单位、表头、公式或不确定度规则不同"
    if not reason and kind in analysis.AXIS:
        lo,hi=meta["range"]
        for node in spec["nodes"]:
            opts=node["options"]
            if (not archived and (meta.get("jcamp") or meta.get("instrument_text") or meta.get("jws"))
                    and node["op"] in ("colorimetry", "absorption")):
                from .optical_units import check_jasco, check_signal
                try:
                    check_jasco(meta, channel)
                    signal = (meta["jws"]["signals"][channel]["signal"] if meta.get("jws") else
                              meta.get("jcamp", {}).get("signal") or analysis.text_signal(meta, channel))
                    check_signal(None, signal, opts["unit"])
                except ValueError as exc:
                    reason = str(exc)
                    break
            if node["op"]=="series_trend":
                from .workflow_series import preflight
                try:
                    preflight(meta,opts)
                except ValueError as exc:
                    reason=str(exc)
                    break
            if node["op"]=="colorimetry":
                from .workflow_color import preflight
                try:
                    preflight(meta,channel,opts,archived=archived)
                except ValueError as exc:
                    reason=str(exc)
                    break
            if node["op"]=="absorption":
                from .absorption_bands import workflow_input
                try:
                    workflow_input(asset,meta,channel,opts["unit"],archived=archived)
                except ValueError as exc:
                    reason=str(exc)
                    break
            if node["op"]=="absorption_bands" and any(
                    w["lo"]<lo or w["hi"]>hi for w in opts.get("windows",[])):
                reason="指定吸收窗口超出原谱范围"
                break
            if node["op"]=="preprocess" and opts.get("step",0)>hi-lo:
                reason="重采样步长超过横轴范围"
            if node["op"]=="fit":
                a,b=opts.get("lo",lo),opts.get("hi",hi)
                if not lo<=a<b<=hi:
                    reason="拟合区间超出范围"
                elif opts.get("distance",0)>b-a:
                    reason="最小间距超过拟合区间"
                elif opts.get("initial_peaks"):
                    from .fit_diagnostics import constraints
                    try:
                        constraints(opts,a,b,opts.get("max_peaks",4),opts.get("shape","pseudo_voigt"))
                    except ValueError as exc:
                        reason=str(exc)
            if opts.get("distance",0)>hi-lo:
                reason="最小间距超过横轴范围"
    signature=dict(kind=kind,axis=meta.get("axis"),channels=meta.get("channels"),unit=unit,
                   mapping=analysis.effective_mapping(meta),operation="workflow",sheet=schema)
    if "series" in meta.get("opus", {}):
        signature["opus_series"] = analysis.opus_series.signature(meta)
    if meta.get("spc"):
        signature["spc_series"] = analysis.spc.signature(meta)
        unit = meta["spc"]["signal"] or unit
    if meta.get("jcamp"):
        try:
            signature["jcamp"] = batches.jcamp_signature(meta)
        except ValueError as exc:
            reason = reason or str(exc)
        unit = meta["jcamp"].get("signal") or unit
    if meta.get("instrument_text"):
        signature["instrument_text"] = batches.text_signature(meta)
        unit = analysis.text_signal(meta, channel) or unit
    if meta.get("jws"):
        signature["jws_types"] = analysis.jws_metadata.channel_types(meta)
        if channel < len(meta["jws"]["signals"]):
            unit = meta["jws"]["signals"][channel]["signal"] or unit
    record=dict(project=asset["project"],asset=asset["id"],name=asset["name"],sample=asset["sample"],
                channel=channels[channel] if channel<len(channels) else None,unit=unit,reason=reason,
                point=cond.get("point") or (meta.get("observation") or {}).get("测点"),
                axis=meta.get("axis"),limits=meta.get("range"),conditions=conditions(meta))
    if not record["unit"] and channel < len(channels) and kind in analysis.AXIS:
        from .spectrum_workspace_source import _signal_unit
        record["unit"] = _signal_unit(asset, channel, channels[channel], meta)[0] or None
    if not record["reason"] and "basis" in spec and not archived:
        from .workflow_recipes import incompatibility
        record["reason"] = incompatibility(spec["basis"], record, signature, asset)
    if spec.get("output") and spec["output"][0]["op"]=="statistics":
        from .workflow_statistics import group_value
        record["group_value"]=group_value(spec["output"][0]["options"]["group_by"],record,meta)
    return record,signature


def metadata(db, project, key):
    row=db.execute("""SELECT a.id,a.project,a.name,a.kind,a.metadata,a.sha256,p.name AS sample
        FROM assets a JOIN projects p ON p.id=a.project WHERE a.project=? AND a.id=?""",
        (project,key)).fetchone()
    if not row:
        raise ValueError("请检查原件与样品的归属。")
    return row


def teaching(db,project):
    return db.execute("SELECT 1 FROM tutorials WHERE project=?",(project,)).fetchone() is not None


def catalog(db,body):
    flow=wf.spec_for(db,body["template"])
    anchor=metadata(db,body["project"],body["asset"])
    first,ref=describe(anchor,flow,db=db)
    if first["reason"]:
        raise ValueError(first["reason"])
    items=[_review(anchor,first,flow)]
    for row in db.execute("""SELECT a.id,a.project,a.name,a.kind,a.metadata,a.sha256,p.name AS sample
            FROM assets a JOIN projects p ON p.id=a.project WHERE a.kind=? AND a.id!=?
            AND EXISTS(SELECT 1 FROM tutorials WHERE project=a.project)=?
            ORDER BY a.project=? DESC,p.name,a.rowid""",(anchor["kind"],anchor["id"],
                teaching(db,anchor["project"]),anchor["project"])):
        items.append(_review(row,describe(row,flow,ref,db=db)[0],flow))
    return dict(items=items,review="source-v1",template=flow["id"])


def _review(row, info, flow):
    # Freeze exactly the inspected name, source, measurement conditions, column
    # mapping, template and version. Item order follows the user's selection.
    payload = [row[k] for k in ("project","sample","id","name","kind","sha256","metadata")]
    fingerprint = sha256(pack([payload,flow["id"],flow["version"],flow["spec"]]).encode()).hexdigest()
    return dict(info,sha256=row["sha256"],review=fingerprint)


def create(store,db,body):
    items=body.get("items")
    if not isinstance(items,list) or not 2<=len(items)<=100:
        raise ValueError("请选择 2–100 份不重复原件。")
    project=body["project"]
    flow=wf.spec_for(db,body["template"])
    group=uuid4().hex
    seen=set()
    members=[]
    ref=None
    db.execute("BEGIN IMMEDIATE")
    for i,item in enumerate(items):
        if (not isinstance(item,dict) or not isinstance(item.get("asset"),str)
                or not isinstance(item.get("project"),str) or item["asset"] in seen
                or not i and (item["project"]!=project or item["asset"]!=body.get("asset"))):
            raise ValueError("首项须为当前样品的基准原件，不能重复或跨样品错配。")
        if teaching(db,item["project"])!=teaching(db,project):
            raise ValueError("请将教学样品和研究样品分开处理。")
        row=metadata(db,item["project"],item["asset"])
        seen.add(row["id"])
        info,signature=describe(row,flow,ref,db=db)
        if "review" in body or "review" in item:
            if body.get("review")!="source-v1" or item.get("review")!=_review(row,info,flow)["review"]:
                raise ValueError(f"第 {i+1} 项在核对后已变化，请刷新并重新确认清单。")
        if info["reason"]:
            raise ValueError(f"第 {i+1} 项 · "+info["reason"])
        ref=ref or signature
        asset=store.asset(row["project"],row["id"])
        state=wf.initial_state(asset,spec=flow["spec"],group=group)
        key=uuid4().hex
        db.execute("INSERT INTO workflow_runs VALUES(?,?,?,?,?,?,?)",
                   (key,row["project"],row["id"],flow["id"],1,now(),pack(state)))
        members.append(key)
    db.execute("INSERT INTO workflow_groups VALUES(?,?,?,?,?)",
               (group,project,flow["id"],now(),pack(members)))
    return read(db,project,group)


def read(db,project,key):
    row=db.execute("SELECT * FROM workflow_groups WHERE id=? AND project=?",(key,project)).fetchone()
    if not row:
        raise ValueError("当前样品没有该多样品任务。")
    result=dict(row)
    result["flow"]=wf.spec_for(db,row["template"])
    ids=json.loads(result.pop("members"))
    if (not isinstance(ids,list) or not 2<=len(ids)<=100 or
            not all(isinstance(k,str) for k in ids) or len(set(ids))!=len(ids)):
        raise ValueError("多样品任务清单无效。")
    result["ids"]=ids
    return result


def member(db,group,key):
    if key not in group["ids"]:
        raise ValueError("该记录不属于所选任务。")
    row=db.execute("SELECT project FROM workflow_runs WHERE id=?",(key,)).fetchone()
    if not row:
        raise ValueError("多样品任务记录缺失。")
    run=wf.read(db,row["project"],key)
    if (run["template"]!=group["template"] or run["state"].get("group")!=group["id"]
            or group["ids"][0]==key and row["project"]!=group["project"]):
        raise ValueError("多样品任务归属或版本不一致。")
    return run


def overview(db,group,run,ref=None):
    row=metadata(db,run["project"],run["asset"])
    # Recovery verifies identity and template shape. New calculations recheck signal units.
    item,signature=describe(row,group["flow"],ref,archived=True,db=db)
    state=run["state"]
    if item["reason"] or row["sha256"]!=state["sha256"]:
        raise ValueError("多样品原件已变化，请重新核对。")
    done=state["done"]
    warnings=list(dict.fromkeys(w for result in done.values() for w in result["warnings"]))
    error=state.get("error")
    if error:
        status="failed"
    elif (state.get("color_review") or state.get("peak_review") or state.get("trend_review")
          or state.get("research_review")
          or done.get("quality",{}).get("warnings") and not state.get("reviewed")):
        status="review"
    else:
        status="done" if len(done)==len(group["flow"]["spec"]["nodes"]) else "pending"
    item.update(run=run["id"],revision=run["revision"],status=status,steps=len(done),warnings=warnings,
                error=error,sha256=row["sha256"],reviewed=state.get("reviewed",False),
                replaced=state.get("replaced",[]),failures=state.get("failures",[]),
                results={k:r["id"] for k,r in done.items() if k!="quality"})
    if "trend_review" in state:
        from .workflow_series import verify_pending
        verify_pending(run)
        item["trend_review"]={k:v for k,v in state["trend_review"].items() if k!="digest"}
    if state.get("peak_review"):
        item["needs_peaks"]=True
    if "research_review" in state:
        from .workflow_conditions import verify_pending
        item["research_review"]=verify_pending(run)
    if "color_review" in state:
        from .workflow_color import verify_pending
        verify_pending(run,json.loads(row["metadata"]))
        item["color_review"]=state["color_review"]
    return item,signature


def status(db,group):
    items=[]
    ref=None
    seen=set()
    cancelled=None
    for key in group["ids"]:
        run=member(db,group,key)
        stopped=run["state"].get("cancelled",False)
        if type(stopped) is not bool or cancelled is not None and cancelled!=stopped:
            raise ValueError("多样品任务的取消状态不一致。")
        cancelled=stopped
        row,signature=overview(db,group,run,ref)
        if teaching(db,run["project"])!=teaching(db,group["project"]):
            raise ValueError("任务含有混合的教学和研究样品。")
        if run["asset"] in seen:
            raise ValueError("多样品清单包含重复原件。")
        seen.add(run["asset"])
        ref=ref or signature
        items.append(row)
    return {**group,"items":items,"cancelled":cancelled}


def cancellation(db,group,body):
    # A member may have been replaced or advanced in another window.
    # Compare the entire ordered snapshot before committing any change.
    members=body.get("members")
    if not isinstance(members,list) or len(members)!=len(group["ids"]):
        raise ValueError("请重新打开多样品任务后操作。")
    runs=[]
    cancel=body["action"]=="cancel"
    for expected,key in zip(members,group["ids"]):
        run=member(db,group,key)
        if (not isinstance(expected,dict) or expected.get("run")!=key
                or type(expected.get("revision")) is not int or expected["revision"]!=run["revision"]):
            raise ValueError("任务进度已变化，请重新打开。")
        wf.verify_state(db,run)
        runs.append(run)
    if cancel and all(len(r["state"]["done"])==len(group["flow"]["spec"]["nodes"]) for r in runs):
        raise ValueError("已完成的多样品任务不能取消。")
    for run in runs:
        wf.cancellation(db,run,cancel)
    return status(db,group)


def verify_groups(db):
    linked=set()
    for row in db.execute("SELECT id,project FROM workflow_groups"):
        current=status(db,read(db,row["project"],row["id"]))
        for item in current["items"]:
            for previous in item["replaced"]:
                old=wf.read(db,item["project"],previous["run"])
                if (old["id"] in linked or old["state"].get("group")!=row["id"]
                        or old["template"]!=current["template"] or old["asset"]!=previous["asset"]
                        or old["state"].get("error")!=previous["error"]
                        or old["state"].get("sha256")!=previous["sha256"] or not old["state"].get("retired")):
                    raise ValueError("任务替换历史有误。")
                linked.add(old["id"])
            if item["run"] in linked:
                raise ValueError("重复的多样品记录。")
            linked.add(item["run"])
    declared={r[0] for r in db.execute("SELECT id FROM workflow_runs WHERE json_extract(state,'$.group') IS NOT NULL")}
    if linked!=declared:
        raise ValueError("多样品任务关联不完整。")


def replace_failed(store,db,group,body):
    """Keep the failed run as immutable evidence, restart just this slot."""
    run=member(db,group,body.get("run"))
    wf.verify_state(db,run)
    if (not run["state"].get("error") or type(body.get("revision")) is not int
            or run["revision"]!=body["revision"]):
        raise ValueError("只能替换当前版本的失败项。")
    old=metadata(db,run["project"],run["asset"])
    _,ref=describe(old,group["flow"],db=db)
    candidates=[]
    used={v["asset"] for v in status(db,group)["items"]}
    for key, in db.execute("SELECT id FROM assets WHERE project=? AND kind=? ORDER BY rowid DESC",
                           (run["project"],old["kind"])):
        if key not in used:
            item,_=describe(metadata(db,run["project"],key),group["flow"],ref,db=db)
            if not item["reason"]:
                candidates.append(item)
    if body["action"]=="alternatives":
        return {"items":candidates}
    if not any(v["asset"]==body.get("asset") for v in candidates):
        raise ValueError("请先在原样品下导入兼容且未使用的修正原件。")
    asset=store.asset(run["project"],body["asset"])
    key=uuid4().hex
    history=run["state"].get("replaced",[])+[dict(run=run["id"],asset=run["asset"],name=old["name"],
        sha256=run["state"]["sha256"],error=run["state"]["error"])]
    state=wf.initial_state(asset,spec=group["flow"]["spec"],group=group["id"],replaced=history)
    run["state"]["retired"]=True
    wf.commit(db,run)
    db.execute("INSERT INTO workflow_runs VALUES(?,?,?,?,?,?,?)",
               (key,run["project"],asset["id"],group["template"],1,now(),pack(state)))
    group["ids"][group["ids"].index(run["id"])]=key
    db.execute("UPDATE workflow_groups SET members=? WHERE id=?",(pack(group["ids"]),group["id"]))
    return status(db,group)


def advance(store,group,run,body):
    action=body["action"]
    key=run["id"]
    state=run["state"]
    if action=="retry" and not state.get("error"):
        raise ValueError("仅失败项可重试。")
    if action=="step" and state.get("error"):
        raise ValueError("请明确选择重试失败项。")
    if action=="review" and (not state["done"].get("quality",{}).get("warnings") or state.get("reviewed")):
        raise ValueError("当前原件没有待核对的质检提示。")
    updated=wf.handle(store,dict(project=run["project"],run=key,revision=body.get("revision"),
                      peak_selection=body.get("peak_selection"),
                      color_confirmation=body.get("color_confirmation"),
                      trend_confirmation=body.get("trend_confirmation"),
                      research_confirmation=body.get("research_confirmation"),
                      **({"node":body["node"]} if "node" in body else {}),
                      action="review" if action=="review" else "step"),group=group["id"])
    with store.connect() as db:
        return overview(db,group,updated)[0]


def snapshot(store,body):
    project=body["project"]
    with store.connect() as db:
        db.execute("BEGIN")
        if "single" in body:
            if "group" in body:
                raise ValueError("请只选择一个报告来源。")
            run=wf.read(db,project,body["single"])
            if run["state"].get("group"):
                raise ValueError("请在所属多样品任务中导出。")
            wf.verify_state(db,run)
            g=dict(id=run["id"],single=True,template=run["template"],project=project,
                   ids=[run["id"]],flow=run["flow"],created=run["updated"])
            return dict(**g,items=[overview(db,g,run)[0]])
        return status(db,read(db,project,body.get("group")))


def handle(store,body,folder=None,*,deliver=None):
    action=body.get("action")
    project=body["project"]
    if action in ("quant_catalog", "quant_preview", "quant_save"):
        from .workflow_quantitation import handle as quantify
        return quantify(store, body)
    if action in ("export_start","export_status","export_cancel"):
        from .report_jobs import handle as jobs
        if action == "export_start" and deliver is not None:
            return jobs(store,body,folder,deliver=deliver)
        return jobs(store,body,folder)
    if action in ("statistics","summary","export"):
        return report(store,snapshot(store,body),body,folder)
    with store.connect() as db:
        if action=="list":
            return {"groups":[dict(row) for row in db.execute("""SELECT g.id,g.created,
                json_array_length(g.members) AS total,t.title,t.version FROM workflow_groups g
                JOIN workflow_templates t ON t.id=g.template WHERE g.project=? ORDER BY g.rowid DESC""",(project,))]}
        if action=="catalog":
            import shutil
            listing = catalog(db,body)
            try:
                listing["free_bytes"] = shutil.disk_usage(store.path.parent).free
            except OSError:
                listing["free_bytes"] = None
            return listing
        if action=="start":
            return status(db,create(store,db,body))
        db.execute("BEGIN IMMEDIATE" if action in ("replace","cancel","resume") else "BEGIN")
        group=read(db,project,body.get("group"))
        if action=="status":
            return status(db,group)
        if action in ("cancel","resume"):
            return cancellation(db,group,body)
        if member(db,group,group["ids"][0])["state"].get("cancelled"):
            raise ValueError("多样品任务已取消，请先恢复任务。")
        if action in ("alternatives","replace"):
            return replace_failed(store,db,group,body)
        if action=="trend_preview":
            from .workflow_series import preview
            run=member(db,group,body.get("run"))
            wf.verify_state(db,run)
            return preview(store,run,body.get("revision"))
        if action=="peak_candidates":
            run=member(db,group,body.get("run"))
            wf.verify_state(db,run)
            if run["revision"]!=body.get("revision") or not run["state"].get("peak_review"):
                raise ValueError("复核进度已变化，请重新打开多样品任务。")
            return run["state"]["peak_review"]
        if action in ("step","review","retry"):
            run=member(db,group,body.get("run"))
            if action=="retry":
                wf.verify_state(db,run,restoring=True)
        else:
            raise ValueError("未知多样品操作。")
    return advance(store,group,run,body)


def result_for(store,group,item,op):
    with store.connect() as db:
        run=(wf.read(db,group["project"],item["run"]) if group.get("single")
             else member(db,group,item["run"]))
        if run["revision"]!=item["revision"]:
            raise ValueError("任务进度已变化，请重新预览。")
        wf.verify_state(db,run)
    asset=store.asset(item["project"],item["asset"])
    result=store.result(item["project"],item["results"][op])
    trace=result["params"]["provenance"]
    if (trace["inputs"][0]["sha256"]!=input_record(asset)["sha256"] or
            trace["output_sha256"]!=sha256(pack(result["data"]).encode()).hexdigest() or
            (not group.get("single") and trace["workflow"]["template"]!=group["template"])
            or trace["workflow"]["run"]!=item["run"] or trace["workflow"]["node"]!=op):
        raise ValueError("原件、模板或结果校验失败。")
    return result


def summarize(store,group,config,progress=None):
    from .workflow_reports import cie_fields, effective_method, series_fields
    op=config["operation"]
    rows=[]
    methods=set()
    measure=config["measure"]
    count=0
    for i,item in enumerate(group["items"],1):
        if progress:
            progress(f"校验归档 {i} / {len(group['items'])}")
        row={"序号":i,"样品":item["sample"],"原件":item["name"],"测点":item["point"],
             "状态":STATES[item["status"]],"通道":item["channel"],"强度单位":item["unit"],
             "实验条件":item["conditions"],"复核提示":" · ".join(item["warnings"]),"错误":(item.get("error") or {}).get("message"),
             "原件 SHA-256":item["sha256"]}
        rows.append(row)
        if item["status"]!="done":
            row["统计"]="未完成"
            continue
        result=result_for(store,group,item,config.get("node_id",op))
        count+=1
        data=result["data"]
        proof=result["params"]["provenance"]
        from .acquisition_receipts import summary as receipt_summary
        row.update(receipt_summary(proof["inputs"][0]))
        row.update({"实际参数":effective_method(result),"版本":proof["version"],"摘要":data["summary"],"结果":result["id"],
                    "结果 SHA-256":proof["output_sha256"]})
        if op in ("peaks","fit"):
            batch_summary.peak_window(row,{"review":item["warnings"]},result,config["window"])
            if op=="fit" and row.get("峰位") is not None:
                if any(seed.get("fixed") and seed["center"]==row["峰位"]
                       for seed in result["params"].get("initial_peaks") or []):
                    row["统计"]="峰位已固定"
                elif data["metrics"].get("收敛")!="是":
                    row["统计"]="未确认收敛"
        elif op=="absorption_bands":
            row["吸收窗数"]=len(data["rows"])
            row["待复核窗口数"]=sum(bool(v["复核"]) for v in data["rows"])
            row["统计"]="仅列示，不合并不同吸收窗"
        elif op=="series_trend":
            row.update(series_fields(result))
        elif op=="colorimetry":
            row.update(cie_fields(result))
            row["统计"]="仅列示，不合并色度读数"
        elif op=="sites":
            values = [r["occupancy"] for r in data["rows"]]
            row.update({"独立位点数":len(values), "默认占位":values.count("1 (默认)"),
                        "未知占位":values.count("?"), "不适用占位":values.count(".")})
            row["统计"]="仅逐样品列示，不跨晶体合并占位"
        elif op=="cell":
            row.update(data["rows"][0])
            row["统计"]="待复核" if item["warnings"] else "计入"
        elif op in ("sheet_table","sheet_grid","sheet_plot","paper_table") or op in research.TEMPLATES:
            row["记录行数"]=len(data["rows"])
            row["统计"]="仅列示，不跨表汇总读数"
        elif op=="gem":
            fields={r["项目"]:r["观察值"] for r in data["rows"]}
            method=fields.get("密度测法" if measure=="相对密度" else "折射率测量条件")
            row.update({measure:fields.get(measure),"测法或条件":method})
            row["统计"]=("未测" if row[measure] is None else "缺测量条件" if not method else
                       "待复核" if item["warnings"] else "计入")
            if row["统计"]=="计入":
                methods.add(method)
    if "group_by" in config:
        from .workflow_statistics import compute
        return compute(group,config,rows,count)
    values=[]
    for row in rows:
        if row.get("统计")!="计入":
            continue
        if len(methods)>1:
            row["统计"]="测法不一致"
        elif not config["confirmed"]:
            row["统计"]="未确认可比"
        else:
            values.append(row[measure])
    summary=dict(rows=rows,operation=op,window=config["window"],measure=measure,
                 axis=None if op=="series_trend" else group["items"][0]["axis"],n=len(values),completed=count,
                 mean=fmean(values) if values else None,sd=stdev(values) if len(values)>1 else None)
    summary["token"]=sha256(pack([group,config,summary]).encode()).hexdigest()
    return summary


def resolve_plate(store,group,plate,progress):
    from . import figures, workflow_reports
    records=[]
    titles=[]
    sources=[]
    boxes=[]
    for i,panel in enumerate(plate["panels"]):
        index=panel["item"]
        op=panel["op"]
        letter=chr(65+i)
        if progress:
            progress(f"校验子图 {letter}")
        if index>len(group["items"]) or group["items"][index-1]["status"]!="done":
            raise ValueError(f"子图 {letter} 需要第 {index} 项已完成的结果，请核对任务或修改版式。")
        item=group["items"][index-1]
        record=result_for(store,group,item,op)
        proof=record["params"]["provenance"]
        source=dict(letter=letter,item=index,op=op,project=item["project"],run=item["run"],
                    result=record["id"],version=proof["version"],input_sha256=item["sha256"],
                    output_sha256=proof["output_sha256"],
                    method=workflow_reports.effective_method(record,shared_axes=plate.get("linked",{})))
        if ids.operation(op)=="colorimetry":
            source["colorimetry"]=workflow_reports.cie_fields(record)
        sources.append(source)
        records.append(record)
        titles.append(f'第 {index} 项 · {item["sample"]} · {item["name"]}')
        boxes.append(dict(panel,result=record["id"]))
    cfg=figures.layout(dict(plate,panels=boxes))
    for box,source in zip(cfg["panels"],sources,strict=True):
        box.update(source)
    return cfg,records,titles,sources


def report(store,group,body,folder,progress=None,*,before_commit=None):
    from . import outputs,publication,workflow_reports,report_recovery
    from core.output import discard_created
    from os import fstat, path as fs_path
    from .report_jobs import Cancelled
    from zipfile import ZIP_STORED
    from io import BytesIO

    config=settings(group,body)
    summary=summarize(store,group,config,progress)
    if "group_by" in config:
        if body["action"]=="statistics":
            return summary
        if body.get("statistics_token")!=summary["statistics_token"]:
            raise ValueError("上游结果、任务或确认状态可能已变化，请重新执行统计节点。")
        summary["token"]=sha256(pack(["report",group,config,summary]).encode()).hexdigest()
    if config["plate"]:
        from . import figures
        cfg,records,titles,sources=resolve_plate(store,group,config["plate"],progress)
        summary["plate"]=sources
        summary["token"]=sha256(pack([summary["token"],sources]).encode()).hexdigest()
        def render_plate(preview):
            payload=figures.package(cfg,records,group["project"],titles,preview)
            # Only draw() knows the final limits for automatic shared axes.
            summary["plate_ranges"]=cfg.get("ranges",{})
            summary["plate_caption"]=workflow_reports.plate_caption(sources,summary["plate_ranges"])
            return payload
    # Quantitation belongs to the entire group. Leave ordinary and single-report
    # tokens unchanged, and keep the upstream descriptive-statistics step independent.
    from . import workflow_quant_report as quant_report
    quant_records = quant_report.records(store, group)
    quant_entries = [quant_report.describe(group, record, i)
                     for i, record in enumerate(quant_records, len(group["items"])+1)]
    if quant_entries:
        summary["quantitations"] = quant_entries
        summary["token"] = sha256(pack([summary["token"], quant_entries]).encode()).hexdigest()
    resume=None
    if folder and not group.get("single") and (progress or body["action"]=="summary"):
        resume=report_recovery.Resume(store,folder,group,summary["token"],extra_packages=len(quant_entries))
    if body["action"]=="summary":
        if resume and resume.entries:
            summary["resume_candidates"]=len(resume.entries)
        if config["plate"]:
            from base64 import b64encode
            png=render_plate(True)
            summary["plate_image"]=b64encode(png).decode("ascii")
        model=workflow_reports.compose(group,config,summary)
        if body.get("review_delivery") is True:
            from .figure_proof import workflow_review
            summary["delivery_review"] = workflow_review(store, group, config, summary, model["title"])
        return dict(summary,report_title=model["title"],sections=model["sections"],formats=config["formats"])
    if not summary["completed"] or body.get("token")!=summary["token"]:
        raise ValueError("请先按当前进度和版式重新预览，至少需一份完成记录。")
    total=summary["completed"]+len(config["formats"])+int(bool(config["plate"]))+len(quant_entries)
    if progress:
        progress("准备图表",0,total)
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/f"工作流报告_{uuid4().hex}.zip"
    pending=resume.pending if resume else path.with_suffix(".partial")
    links=[]
    images={}
    detail_tables=[]
    published=False
    archive=ZipFile(pending,"x",compression=ZIP_DEFLATED)
    owner=None
    try:
        with archive:
            owner=fstat(archive.fp.fileno())
            if resume:
                resume.start(owner)
            group["settings"]=config
            batch_summary.write_summary(archive,group,summary)
            if "group_by" in config:
                from .workflow_statistics import write_csv
                write_csv(archive,group,summary)
            done=0

            def add_package(i,result,title,style,info):
                payload=None
                if resume:
                    identity=report_recovery.identity(result,title,style)
                    payload=resume.load(i,result,identity)
                if payload is None:
                    payload=publication.build(result,title,style)
                elif progress:
                    progress(f"已校验并复用第 {i} 份图表",done)
                if progress:
                    progress(f"写入第 {i} 份图表",done)
                entry=f"{i:04d}.zip"
                archive.writestr(entry,payload,compress_type=ZIP_STORED)
                digest=sha256(payload).hexdigest()
                if resume:
                    resume.record(archive.fp,i,len(payload),identity,digest)
                info.update(package=entry,package_sha256=digest)
                if config["kind"]!="supplement":
                    with ZipFile(BytesIO(payload)) as source:
                        images[i]=workflow_reports.image(source.read("figure.png"))
                if result["project"]==group["project"]:
                    links.append((result["id"],entry))

            for i,item in enumerate(group["items"],1):
                if item["status"]!="done":
                    continue
                if progress:
                    progress(f"生成第 {i} 份图表",done)
                result=result_for(store,group,item,config.get("node_id",config["operation"]))
                if config["kind"] in ("supplement","experiment") or config["operation"] in ("absorption_bands","series_trend","sites"):
                    detail_tables.extend(workflow_reports.details(result,i))
                style = config["style"]
                if config["operation"]=="colorimetry":
                    item["colorimetry"]=workflow_reports.cie_fields(result)
                if config["operation"] in ("sheet_plot","sheet_grid"):
                    # Make numbered subpackages agree with the axes on their corresponding panels.
                    style = dict(style, reverse=result["data"]["axes"].get("xReverse",False))
                    if config["operation"]=="sheet_plot":
                        item["plot_limits"]=result["data"]["plot_limits"]
                    item["xReverse"]=style["reverse"]
                add_package(i,result,item["sample"],style,item)
                done+=1
            if quant_entries:
                group["quantitations"] = []
                csv_bytes = quant_report.csv_bytes(quant_entries)
                archive.writestr("workflow-quantitation.csv", csv_bytes)
                group["quantitation_csv_sha256"] = sha256(csv_bytes).hexdigest()
                for info, record in zip(quant_entries, quant_records, strict=True):
                    if progress:
                        progress(f'生成{info["label"]}定量报告 v{info["version"]}',done)
                    title = f'{info["analyte"]} · 整批定量 v{info["version"]}'
                    entry = dict(info)
                    add_package(info["index"],record,title,config["style"],entry)
                    group["quantitations"].append(entry)
                    done+=1
            if config["plate"]:
                if progress:
                    progress("生成多子图出版包",done)
                entry="0000.zip"
                payload=render_plate(False)
                archive.writestr(entry,payload)
                group["plate"]=dict(package=entry,package_sha256=sha256(payload).hexdigest(),
                                    sources=sources,ranges=summary["plate_ranges"],caption=summary["plate_caption"])
                with ZipFile(BytesIO(payload)) as source:
                    images[0]=workflow_reports.image(source.read("figure.png"))
                linked={key for key,_ in links}
                links.extend((s["result"],entry) for s in sources
                             if s["project"]==group["project"] and s["result"] not in linked)
                done+=1
            model=workflow_reports.compose(group,config,summary,detail_tables)
            files={}
            for fmt in config["formats"]:
                if progress:
                    progress("生成 "+fmt.upper()+" 报告",done)
                raw=workflow_reports.render(model,fmt,images,progress)
                archive.writestr("report."+fmt,raw)
                files[fmt]=sha256(raw).hexdigest()
                done+=1
            if "tex" in config["formats"]:
                for i,img in images.items():
                    archive.writestr(f"figures/{i:04d}.png",img)
            group["report_sha256"]=files["html"]
            group["reports"]=files
            archive.writestr("workflow.json",pack(group).encode("utf8"))
        if progress:
            progress("核对任务版本",total)
        fresh=snapshot(store,body)
        if "group_by" in config and summarize(store,fresh,config)["statistics_token"]!=summary["statistics_token"]:
            raise ValueError("导出期间任务已变化，请重新执行统计节点。")
        if fresh["ids"]!=group["ids"] or any(a["revision"]!=b["revision"] for a,b in zip(fresh["items"],group["items"])):
            raise ValueError("导出期间任务已变化，请重新预览。")
        if ([quant_report.fingerprint(record) for record in quant_report.records(store, fresh)]
                != [entry["record_sha256"] for entry in quant_entries]):
            raise ValueError("导出期间整批定量记录发生变化，请重新预览。")
        if progress:
            progress("登记输出记录",total,commit=True)
        if not fs_path.samestat(owner,pending.lstat()) or path.exists() or path.is_symlink():
            raise OSError("报告文件已变化，停止发布。")
        pending.rename(path)
        published=True
        output=outputs.register_created(store,group["project"],"batch",path,links,owner,
                                        **({"before_commit":before_commit} if before_commit is not None else {}))
    except Exception as exc:
        if resume and isinstance(exc,Cancelled):
            resume.clean()
        elif resume and not published and not resume.written:
            resume.clean(current_only=True)
        elif published:
            # register_created rolls back only its own just-published output.
            if resume:
                resume.clean(current_only=True)
        elif not resume:
            discard_created(pending, owner)
        raise
    if resume:
        resume.clean()
    return dict(path=str(path),output=output,exported=summary["completed"],reused=resume.used if resume else 0,
                skipped=len(group["items"])-summary["completed"])
