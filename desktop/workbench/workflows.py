"""Local, declarative workflows. Each step checkpoints with its archived result."""
from hashlib import sha256
import json
import math
from uuid import uuid4

from . import analysis, preprocessing, fit_diagnostics, workflow_recipes
from .fit_profiles import SHAPES
from .store import name, now, pack, input_record

from . import research, workflow_nodes as ids, workflow_conditions as conditions

SPECTRA = ("raman", "uvvis", "ir")
EDGES = {"source": ("quality",), "quality": ("series_trend", "preprocess", "peaks", "fit", "absorption", "colorimetry", "cell", "sites", "simulate", "gem", "sheet_table", "sheet_plot", "sheet_grid"),
         "sheet_table": ("paper_table",), "absorption": ("absorption_bands",),
         "preprocess": ("peaks", "fit"), "peaks": ("fit",)}
OPS = {**{k: ("preprocess", "peaks", "fit")
           + (() if k=="raman" else ("absorption","absorption_bands"))
           + (("colorimetry",) if k=="uvvis" else ()) + ("series_trend",) for k in SPECTRA},
       "xrd": ("peaks", "fit"), "structure": ("cell", "sites", "simulate"), "gem": ("gem",),
       "table": ("sheet_table","paper_table","sheet_plot","sheet_grid")}
for _name in sorted(research.TEMPLATES):
    _kind = research.METHODS[_name].kind
    OPS[_kind] += (_name,)
    EDGES["quality"] += (_name,)
CHOICES = {"unit": ("percent","fraction","absorbance"), "spikes": ("none","mark","repair"), "smooth": tuple(preprocessing.SMOOTH), "baseline": ("none","linear","asls","snip","poly","adaptive"),
           "normalize": ("none","max","area","l2"), "shape": SHAPES,
           "mode": ("separate","sheet","bracket","plusminus"),
           "background": ("none","const","linear","exponential"),"compare": (*preprocessing.SMOOTH,"off")}
LIMITS = {"threshold": (0,100), "distance": (0,1e9), "window": (3,101), "max_peaks": (1,8),
          "lo": (-1e9,1e9), "hi": (-1e9,1e9), "wavelength": (.5,3), "fwhm": (.02,5),
          "sigma": (1,100), "degree": (1,6), "step": (0,1e9), "derivative": (0,2), "digits": (1,2)}
FIELDS = {"absorption": ("unit",), "absorption_bands": ("auto","windows","baseline","threshold","distance"),
          "preprocess": ("spikes","smooth","window","baseline","normalize","compare","sigma","degree","step","derivative"), "peaks": ("threshold","distance","baseline"),
          "fit": ("threshold","distance","lo","hi","max_peaks","shape","background",
                  "share_width","share_eta","initial_peaks"),
          "paper_table": ("mode","digits"),
          "sheet_grid": ("mode","palette","levels","azimuth","elevation","xReverse","yReverse"),
          "simulate": ("lo","hi","wavelength","fwhm")}


def init(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS workflow_templates(
        id TEXT PRIMARY KEY, title TEXT NOT NULL, version INTEGER NOT NULL, created TEXT NOT NULL,
        spec TEXT NOT NULL, UNIQUE(title,version));
    CREATE TABLE IF NOT EXISTS workflow_groups(
        id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id),
        template TEXT NOT NULL REFERENCES workflow_templates(id), created TEXT NOT NULL, members TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS workflow_runs(
        id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id),
        asset TEXT NOT NULL REFERENCES assets(id), template TEXT NOT NULL REFERENCES workflow_templates(id),
        revision INTEGER NOT NULL, updated TEXT NOT NULL, state TEXT NOT NULL);
    """)


def valid_edge(source, target):
    a,b=ids.operation(source),ids.operation(target)
    return ids.valid_id(source,a) and ids.valid_id(target,b) and b in EDGES.get(a, ())


def validate(raw):
    if (not isinstance(raw,dict) or type(raw.get("schema")) is not int or
            raw["schema"] not in (1,2,3) or
            raw.keys()-{"positions", "basis", "execution_order"}!=({"schema","kind","channel","nodes"} |
                ({"output"} if raw["schema"]==2 or raw["schema"]==3 and "output" in raw else set())) or
            not isinstance(raw["kind"],str) or raw["kind"] not in OPS):
        raise ValueError("请检查工作流格式版本、字段及原件类型。")
    kind, channel, nodes = raw["kind"], raw["channel"], raw["nodes"]
    explicit=raw["schema"]==3
    if not isinstance(nodes,list) or not 2<=len(nodes)<=(ids.MAX_NODES if explicit else 1+len(OPS[kind])):
        raise ValueError("请从质检开始，至少连接一个分析节点，总计不超过 64 个。")
    # The canvas includes inactive analysis cards. Its coordinates are not
    # operation options and never introduce executable nodes or dependencies.
    positions = raw.get("positions", {})
    cards = ["source", "quality", *OPS[kind]]
    if not isinstance(positions, dict):
        raise ValueError("工作流节点位置只能指定当前原件类型的画布节点。")
    y_max=5000 if explicit else 800
    for xy in positions.values():
        if (not isinstance(xy, list) or len(xy)!=2 or any(type(v) is not int for v in xy)
                or not 0<=xy[0]<=1200 or not 0<=xy[1]<=y_max):
            raise ValueError(f"工作流节点位置须为两个整数，X 范围 0–1200，Y 范围 0–{y_max}。")
    if type(channel) is not int or not 0<=channel<analysis.MAX_CHANNELS or (kind not in analysis.AXIS and channel):
        raise ValueError("通道号无效。")
    seen={"source":"source"}
    for node in nodes:
        if (not isinstance(node,dict) or set(node)!=({"op","from","options"} | ({"id"} if explicit else set())) or
                not isinstance(node["op"],str) or not isinstance(node["options"],dict)):
            raise ValueError("节点格式错误。")
        op, upstream, options=node["op"], node["from"], node["options"]
        nid=ids.key(node)
        parent=seen.get(upstream) if isinstance(upstream,str) else None
        if (op not in ("quality",*OPS[kind]) or not ids.valid_id(nid,op) or nid in seen
                or not valid_edge(parent,op)):
            raise ValueError("节点连接无效，请检查类型、重复节点及上游顺序。")
        seen[nid]=op
        if op in research.TEMPLATES:
            conditions.settings(op, options)
            continue
        if op=="series_trend":
            from .series_trend import _options
            _options(options)
            continue
        if op=="colorimetry":
            from .workflow_color import check_template
            check_template(options)
            continue
        if options.keys()-set(FIELDS.get(op,())):
            raise ValueError("含不支持的节点参数。")
        if op=="absorption" and "unit" not in options:
            raise ValueError("请明确选择原始纵轴为吸光度、透过率比例或百分数。")
        if op=="absorption_bands":
            from .absorption_bands import workflow_options
            workflow_options(kind,options)
        if op=="sheet_grid":
            from .grid_plots import options as grid_options
            grid_options(options)
            continue
        for field,v in options.items():
            if field in ("share_width","share_eta","initial_peaks","windows","auto"):
                continue  # validated with their cross-field constraints below
            if field in CHOICES:
                if not isinstance(v,str) or v not in CHOICES[field]:
                    raise ValueError(f"{field} 选项无效。")
            else:
                lo,hi=LIMITS[field]
                if (type(v) not in (int,float) or not lo<=v<=hi or
                        (field in ("max_peaks","window","derivative","degree","digits") and type(v) is not int) or
                        (field=="window" and v%2==0)):
                    raise ValueError(f"{field} 越界或类型错误，平滑窗口须为奇数。")
        if op=="peaks" and (options.get("baseline", "none") not in analysis.BASELINES or
                             parent=="preprocess" and options.get("baseline", "none")!="none"):
            raise ValueError("寻峰背景不可用或与预处理重复，请在预处理阶段设置基线。")
        if op=="simulate":
            lo,hi=options.get("lo",5),options.get("hi",90)
            if not 1<=lo<hi<=175 or hi-lo<2:
                raise ValueError("模拟角度需在 1–175° 内且跨度至少 2°。")
        if op=="preprocess" and options.get("compare","off")==options.get("smooth","none"):
            raise ValueError("请选择另一种平滑方法进行对照。")
        if op=="fit":
            lo,hi=options.get("lo",-1e9),options.get("hi",1e9)
            if lo>=hi:
                raise ValueError("拟合上限须高于下限。")
            seeds=options.get("initial_peaks",[])
            if parent=="peaks" and (seeds or "distance" in options or "threshold" in options):
                raise ValueError("连接寻峰后须复核峰表。请清除拟合节点的手动初值、寻峰阈值和峰距，或改接原谱。")
            allowed={"center","height","fwhm","fixed","shape","bounds","area_ratio"}
            if not isinstance(seeds,list) or len(seeds)>8 or any(
                    not isinstance(s,dict) or s.keys()-allowed for s in seeds):
                raise ValueError("拟合节点初始峰字段无效，最多 8 个峰。")
            try:
                fit_diagnostics.constraints(options,lo,hi,options.get("max_peaks",4),
                                            options.get("shape","pseudo_voigt"))
            except OverflowError as exc:
                raise ValueError("拟合节点初始峰参数过大。") from exc
    # Legacy templates still use canonical order. A deliberate reorder must
    # match all validated node IDs in the same topological order, without
    # inserting a hidden step or moving a child ahead of its parent.
    by_id={ids.key(n):n for n in nodes}
    if len({n["options"]["unit"] for n in nodes if n["op"] in ("colorimetry","absorption")})>1:
        raise ValueError("同一原件通道的透射色度和吸光度换算必须使用一致的透过率单位。")
    if any(seen[n["from"]]=="preprocess" and by_id[n["from"]]["options"].get("derivative") for n in nodes):
        raise ValueError("导数极值并非原谱峰位，请关闭求导或把寻峰与拟合接到质量检查。")
    ordered=sorted(by_id,key=lambda k:(cards.index(seen[k]),ids.ordinal(k)))
    if "execution_order" in raw:
        if raw["execution_order"] != list(by_id):
            raise ValueError("执行顺序与已核对的节点不一致，请按依赖顺序重新排列。")
        ordered=list(by_id)
    cards.extend(k for k in ordered if k not in cards)
    if positions.keys()-set(cards):
        raise ValueError("工作流节点位置只能指定当前原件类型的画布节点。")
    result=dict(schema=raw["schema"],kind=kind,channel=channel,nodes=[])
    if "execution_order" in raw:
        result["execution_order"]=ordered
    for k in ordered:
        item=by_id[k]
        options=item["options"]
        if item["op"]=="series_trend":
            options={"baseline":"linear","polarity":"positive",**options}
        result["nodes"].append({**({"id":k} if explicit else {}),"op":item["op"],
                                "from":item["from"],"options":options})
    if "basis" in raw:
        result["basis"]=workflow_recipes.validate_basis(raw["basis"], result)
    if "output" in raw:
        from .report_nodes import branch
        result["output"]=branch(result["nodes"],raw["output"])
    if positions:
        result["positions"]={card:list(positions[card]) for card in cards if card in positions}
    return result


def template(row):
    v=dict(row)
    v["spec"]=validate(json.loads(v["spec"]))
    return v


def affected(old,new):
    return ids.changed(old,new)


def save(db,body):
    title=name(body.get("title"),"工作流名称",80)
    spec=validate(body.get("spec"))
    db.execute("BEGIN IMMEDIATE")
    old=db.execute("SELECT * FROM workflow_templates WHERE title=? ORDER BY version DESC LIMIT 1",(title,)).fetchone()
    if old and template(old)["spec"]==spec:
        return template(old)
    if old and old["id"]!=body.get("base"):
        raise ValueError("同名工作流已有更新，请加载最新版本或另存新名称。")
    row=dict(id=uuid4().hex,title=title,version=old["version"]+1 if old else 1,created=now(),spec=pack(spec))
    db.execute("INSERT INTO workflow_templates VALUES(:id,:title,:version,:created,:spec)",row)
    return template(row)


def spec_for(db,key):
    row=db.execute("SELECT * FROM workflow_templates WHERE id=?",(key,)).fetchone()
    if not row:
        raise ValueError("工作流模板不存在。")
    return template(row)


def read(db,project,key):
    row=db.execute("SELECT * FROM workflow_runs WHERE id=? AND project=?",(key,project)).fetchone()
    if not row:
        raise ValueError("当前项目中没有该工作流。")
    run=dict(row)
    run["state"]=json.loads(run["state"])
    run["flow"]=spec_for(db,run["template"])
    return run


def sheet_hash(metadata,spec=None):
    sheet = json.loads(metadata).get("sheet")
    if not sheet:
        ids.check_raw(spec)
        # The original file hash already covers its header, cells and order.
        return None
    return sha256(json.dumps(sheet, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def initial_state(asset, *, spec=None, **extra):
    state = dict(sha256=input_record(asset)["sha256"], done={}, **extra)
    if asset["kind"] == "table":
        digest = sheet_hash(asset["metadata"],spec)
        ids.check_bindings(asset,spec)
        if digest is not None:
            state["sheet_sha256"] = digest
    return state


def verify_state(db,run,*,restoring=False):
    state=run["state"]
    spec=run["flow"]["spec"]
    asset=db.execute("SELECT kind,sha256,metadata FROM assets WHERE id=? AND project=?",
                     (run["asset"],run["project"])).fetchone()
    if (not asset or asset["kind"]!=spec["kind"] or not isinstance(state,dict) or
            state.get("sha256")!=asset["sha256"] or not isinstance(state.get("done"),dict)):
        raise ValueError("工作流原件与记录不一致。")
    if asset["kind"]=="table" and state.get("sheet_sha256")!=sheet_hash(asset["metadata"],spec):
        raise ValueError("工作流数据表列定义或来源已改变。")
    if restoring and ids.has_table_methods(spec):
        source={"project":run["project"],"id":run["asset"]}
        ids.check_columns(spec,ids.stored_headings(db,source,json.loads(asset["metadata"])))
    if (type(run["revision"]) is not int or run["revision"]<1 or
            any(type(state.get(k,False)) is not bool for k in ("reviewed","paused","cancelled"))
            or state.get("cancelled") and not state.get("paused")):
        raise ValueError("工作流状态或修订号无效。")
    done=state["done"]
    # 5.1 only stored the latest error. Capture its original checkpoint
    # before a retry, pause or template revision can alter the upstream IDs.
    # Reads change the in-memory copy only. A subsequent commit saves it.
    if "error" in state and "failures" not in state:
        workflow_recipes.remember_failure(run,legacy=True)
    if "failures" in state:
        workflow_recipes.verify_failures(db,run,restoring=restoring)
    if state.get("reviewed") and "quality" not in done:
        raise ValueError("缺少已复核的质检记录。")
    if "color_review" in state:
        from .workflow_color import verify_pending
        verify_pending(run,json.loads(asset["metadata"]))
    if "trend_review" in state:
        from .workflow_series import verify_pending
        verify_pending(run)
    if "research_review" in state:
        conditions.verify_pending(run)
    pending=state.get("peak_review")
    current=ids.pending(run)
    if pending is not None and (not isinstance(pending,dict) or not current or current["op"]!="fit"
            or ids.operation(current["from"])!="peaks" or current["from"] not in done
            or pending.get("result")!=done.get(current["from"],{}).get("id")
            or pending.get("source_sha256")!=state["sha256"] or pending.get("channel")!=spec["channel"]
            or not isinstance(pending.get("rows"),list) or not isinstance(pending.get("token"),str)):
        raise ValueError("待复核峰表与工作流来源不一致。")
    if pending is not None:
        from .workflow_peak_review import review_key
        opts=current["options"]
        if (type(pending.get("revision")) is not int or not 1 <= pending["revision"] < run["revision"]
                or pending["token"]!=review_key(run["id"],pending,dict(opts,channel=spec["channel"]))):
            raise ValueError("待复核峰表摘要不符，请核对任务来源。")
    valid={"source"}
    for node in spec["nodes"]:
        op=node["op"]
        nid=ids.key(node)
        if nid not in done:
            continue
        info=done[nid]
        if node["from"] not in valid or not isinstance(info,dict):
            raise ValueError("工作流进度缺少上游结果。")
        if (not isinstance(info.get("summary"),str) or not isinstance(info.get("warnings"),list)
                or not all(isinstance(w,str) for w in info["warnings"])):
            raise ValueError("工作流摘要格式无效。")
        if op=="quality":
            if set(info)!={"summary","warnings"}:
                raise ValueError("质检摘要格式无效。")
        else:
            if not isinstance(info.get("id"),str):
                raise ValueError("缺少工作流结果标识。")
            saved=ids.saved_parameters(db,run,nid,info["id"],"工作流结果归属错误。")
            proof=saved["provenance"]
            if op in research.TEMPLATES:
                conditions.verify_result(run,node,info,proof,saved)
            if op=="series_trend":
                from .workflow_series import verify_result
                verify_result(saved,node["options"])
            if op=="colorimetry":
                from .workflow_color import verify_result
                verify_result(saved,spec,node["options"],json.loads(asset["metadata"]))
            if op=="fit" and ids.operation(node["from"])=="peaks":
                trace=saved.get("reviewed_peaks",{})
                if (trace.get("result")!=done[node["from"]]["id"] or trace.get("channel")!=spec["channel"]
                        or trace.get("source_sha256")!=state["sha256"] or not trace.get("ids")):
                    raise ValueError("拟合记录缺少对应的复核峰表。")
            if (proof.get("workflow",{}).get("run")!=run["id"] or
                    proof.get("parent")!=done.get(node["from"],{}).get("id")):
                raise ValueError("工作流结果来源不一致。")
            origin=spec_for(db,proof["workflow"].get("template"))
            if nid in affected(origin["spec"],spec) or proof["workflow"].get("node")!=nid:
                raise ValueError("工作流分支与已保存的参数不符。")
            if restoring:
                raw=db.execute("SELECT data FROM results WHERE id=?",(info["id"],)).fetchone()[0]
                if sha256(raw.encode()).hexdigest()!=proof["output_sha256"]:
                    raise ValueError("工作流结果内容已改变。")
                data=json.loads(raw)
                if (info["summary"]!=data["summary"] or info["warnings"]!=data.get("warnings",[])
                        or info.get("preview")!=data.get("rows",[])[:5]):
                    raise ValueError("工作流预览与归档结果不一致。")
        valid.add(nid)
    if done.keys()-(valid-{"source"}):
        raise ValueError("工作流进度含未知节点。")


def commit(db,run):
    saved=db.execute("""UPDATE workflow_runs SET state=?,revision=revision+1,template=?,updated=?
        WHERE id=? AND project=? AND revision=?""",
        (pack(run["state"]),run["template"],now(),run["id"],run["project"],run["revision"]))
    if saved.rowcount!=1:
        raise ValueError("工作流已变化，请重新打开。")


def cancellation(db,run,cancel):
    """Persist a stop without deleting checkpoints, reviews or failed-node evidence."""
    state=run["state"]
    if cancel:
        if state.get("cancelled"):
            raise ValueError("任务已取消，请重新打开。")
        state.update(cancelled=True,paused=True)
    else:
        if not state.get("cancelled"):
            raise ValueError("任务状态已变化，请重新打开。")
        state.pop("cancelled")
        state["paused"]=False
    commit(db,run)


def checkpoint(db,run,result):
    op=result["operation"]
    current=ids.pending(run)
    if (not current or current["op"]!=op or ids.key(current)!=run.get("node_id",op)
            or current["from"] not in run["state"]["done"]):
        raise ValueError("计算结果与当前工作流节点不一致，请刷新后重试。")
    if op=="fit":
        run["state"].pop("peak_review",None)
    if op=="colorimetry":
        run["state"].pop("color_review",None)
    if op=="series_trend":
        run["state"].pop("trend_review",None)
    data=json.loads(result["data"])
    extra={}
    if "research_review" in run["state"]:
        checked=conditions.verify_pending(run)
        proof=conditions.receipt(checked)
        if (proof!=run.get("condition_review") or
                proof!=json.loads(result["params"])["provenance"]["workflow"].get("condition_review")):
            raise ValueError("科研条件复核信息与归档不一致。")
        run["state"].pop("research_review")
        extra["condition_review"]=proof
    run["state"]["done"][ids.key(current)]=dict(id=result["id"],summary=data["summary"],
                                    warnings=data.get("warnings",[]),preview=data.get("rows",[])[:5],**extra)
    commit(db,run)


def step(store,run,selection=None,color_confirmation=None,trend_confirmation=None,research_confirmation=None):
    spec=run["flow"]["spec"]
    state=run["state"]
    done=state["done"]
    if state.get("paused"):
        raise ValueError("请先恢复工作流。")
    node=ids.pending(run)
    if research_confirmation is not None and "research_review" not in state:
        raise ValueError("当前科研节点没有待复核条件，请重新核对样品。")
    if trend_confirmation is not None and (
            not node or node["op"]!="series_trend" or "trend_review" not in state):
        raise ValueError("当前步骤没有待复核的序列趋势。")
    if color_confirmation is not None and (
            not node or node["op"]!="colorimetry" or "color_review" not in state):
        raise ValueError("当前步骤没有待复核的透射色度条件。")
    if selection is not None and (not node or node["op"]!="fit" or ids.operation(node["from"])!="peaks"
                                  or "peak_review" not in state):
        raise ValueError("当前步骤没有可沿用的峰表复核，请重新执行。")
    if not node:
        return
    op=node["op"]
    if "quality" in done and done["quality"]["warnings"] and not state.get("reviewed"):
        raise ValueError("请先复核质检提示。")
    asset=store.asset(run["project"],run["asset"])
    if input_record(asset)["sha256"]!=state["sha256"]:
        raise ValueError("工作流输入已改变。")
    if "basis" in spec:
        workflow_recipes.describe(store, asset, spec)
    state.pop("error",None)
    if asset["kind"]=="table" and sheet_hash(asset["metadata"],spec) != state.get("sheet_sha256"):
        raise ValueError("工作流数据表列定义或来源已改变。")
    if op=="quality":
        meta=json.loads(asset["metadata"])
        warnings=meta.get("warnings",[])
        summary="原件 SHA-256 已核验"
        if asset["kind"] in analysis.AXIS:
            xs,ys,label,_=analysis.selected_series(asset,spec)
            warnings=preprocessing.quality(asset,ys,xs=xs)["flags"]
            summary+=f" · {label} · {len(xs)} 点 · {analysis.AXIS[asset['kind']]}"
            if asset["kind"] in SPECTRA:
                summary+=" · 原谱孤立尖峰筛查（仅标记）" if len(xs)>=7 else " · 不足 7 点，未筛查孤立尖峰"
        if asset["kind"]=="table" and "sheet" not in meta:
            headers,rows=research.table(asset)
            ids.check_raw(spec,headers)
            summary=f"已核验原表与所选列 · {len(rows)} 行 × {len(headers)} 列"
        elif asset["kind"]=="table":
            from .tables import original, validate as validate_rows, validate_measurements
            sheet=meta["sheet"]
            rows=original(asset,meta)
            if validate_rows(rows)!=len(sheet["columns"]) or len(rows)<=int(sheet["header"]):
                raise ValueError("派生表列定义不一致或缺少数据。")
            validate_measurements(rows,sheet["columns"],sheet["header"])
            summary=f"已核验表格与列定义 · {len(rows)-int(sheet['header'])} 行 × {len(sheet['columns'])} 列"
        if asset["kind"]=="gem":
            from .gemology import observation
            warnings=observation(asset["content"])[1]["warnings"]
        done[op]=dict(summary=summary,warnings=warnings)
        with store.connect() as db:
            commit(db,run)
        return
    parent=done[node["from"]].get("id")
    options=dict(node["options"])
    if op=="paper_table":
        options["sources"]=[parent]
    if asset["kind"] in analysis.AXIS and op!="series_trend":
        options["channel"]=spec["channel"]
    review_sha256=None
    receipt=None
    if "research_review" in state:
        receipt=conditions.confirm(run,research_confirmation)
    if "trend_review" in state:
        from .workflow_series import confirmed
        review_sha256=confirmed(run,trend_confirmation)
    if "peak_review" in state:
        if not selection:
            raise ValueError("请先复核峰表并勾选拟合初始峰。")
        from .workflow_peak_review import choose
        choose(state["peak_review"],selection)
        options["peak_selection"]=selection
    if "color_review" in state:
        from .workflow_color import confirmed_path
        options.update(confirmed=True,path_mm=confirmed_path(state["color_review"],color_confirmation))
    try:
        if receipt is None and (requirements:=conditions.prepare(run,node,run["revision"])):
            state["research_review"]=requirements
            with store.connect() as db:
                commit(db,run)
            return
        if op=="series_trend" and "trend_review" not in state:
            from .workflow_series import measure
            state["trend_review"],_=measure(asset,options)
            with store.connect() as db:
                commit(db,run)
            return
        if op=="colorimetry" and "color_review" not in state:
            from .workflow_color import prepare
            state["color_review"]=prepare(run,json.loads(asset["metadata"]),node["options"],run["revision"])
            with store.connect() as db:
                commit(db,run)
            return
        if op=="fit" and ids.operation(node["from"])=="peaks" and "peak_review" not in state:
            from .workflow_peak_review import prepare
            state["peak_review"],_=prepare(store,asset,parent,run,options)
            with store.connect() as db:
                commit(db,run)
            return
        if op=="absorption":
            from .absorption_bands import workflow_input
            workflow_input(asset,json.loads(asset["metadata"]),spec["channel"],options["unit"])
        execution=dict(run,node_id=ids.key(node),parent_node_id=node["from"])
        if receipt is not None:
            execution["condition_review"]=receipt
        store.calculate(run["project"],run["asset"],op,options,parent,workflow=execution,
                        **({"review_sha256":review_sha256} if op=="series_trend" else {}))
    except (ValueError,ArithmeticError) as e:
        state.pop("research_review",None)
        state.pop("peak_review",None)
        state.pop("color_review",None)
        state.pop("trend_review",None)
        state["error"]=dict(op=ids.key(node),message=str(e))
        workflow_recipes.remember_failure(run)
        with store.connect() as db:
            commit(db,run)


def handle(store,body,*,group=None):
    action=body.get("action")
    project=body.get("project")
    if action in ("inspect_runs","method_catalog","draft_method","preflight"):
        if group is not None:
            raise ValueError("请从单样品工作流检查方法。")
        return workflow_recipes.handle(store,body)
    with store.connect() as db:
        if action=="save":
            return save(db,body)
        if action=="validate":
            return {"spec":validate(body.get("spec"))}
        if action=="list":
            flows=[template(row) for row in db.execute("SELECT * FROM workflow_templates ORDER BY rowid DESC")]
            runs=[dict(row) for row in db.execute("""SELECT r.id,r.asset,r.template,r.updated,t.title,t.version,r.revision,
               json_extract(r.state,'$.error.op') failed,
               json_extract(r.state,'$.paused') paused,
               json_extract(r.state,'$.cancelled') cancelled,
               json_array_length(t.spec,'$.nodes') total,
               (SELECT COUNT(*) FROM json_each(r.state,'$.done')) completed
               FROM workflow_runs r JOIN workflow_templates t ON r.template=t.id
               WHERE r.project=? AND json_extract(r.state,'$.group') IS NULL ORDER BY r.updated DESC,r.rowid DESC""",(project,))]
            return dict(templates=flows,runs=runs)
        if action=="start":
            flow=spec_for(db,body.get("template"))
            asset=store.asset(project,body.get("asset"))
            spec=flow["spec"]
            meta=json.loads(asset["metadata"])
            if (spec["kind"]!=asset["kind"] or (asset["kind"] in analysis.AXIS and
                    spec["channel"]>=len(meta["channels"]))):
                raise ValueError("原件类型或通道与模板不匹配。")
            from .workflow_series import check_spec
            check_spec(meta,spec)
            if body.get("asset_sha256",asset["sha256"])!=asset["sha256"]:
                raise ValueError("工作流原件版本已变化，请重新核对。")
            if "basis" in spec:
                workflow_recipes.describe(store,asset,spec)
            key=uuid4().hex
            state=initial_state(asset,spec=spec)
            db.execute("INSERT INTO workflow_runs VALUES(?,?,?,?,?,?,?)",
                (key,project,asset["id"],flow["id"],1,now(),pack(state)))
            return read(db,project,key)
        key=body.get("run")
        run=read(db,project,key)
        if (run["state"].get("group")!=group or run["state"].get("retired")
                or (group and action not in ("step","review"))):
            raise ValueError("请从对应的多样品任务操作该记录。")
        verify_state(db,run)
        if action=="status":
            return run
        if type(body.get("revision")) is not int or body["revision"]!=run["revision"]:
            raise ValueError("工作流已变化，请重新打开。")
        state=run["state"]
        if action=="cancel":
            if len(state["done"])==len(run["flow"]["spec"]["nodes"]):
                raise ValueError("已完成的工作流不能取消。")
            cancellation(db,run,True)
            return read(db,project,key)
        if state.get("cancelled"):
            if action!="resume":
                raise ValueError("任务已取消，请先恢复任务。")
            cancellation(db,run,False)
            return read(db,project,key)
        if action=="trend_preview":
            from .workflow_series import preview
            return preview(store,run,body.get("revision"))
        if action=="retry":
            workflow_recipes.check_retry(db,run,body)
            action="step"
        if action=="step" and "node" in body:
            current=ids.pending(run)
            if current is None or body["node"]!=ids.key(current):
                raise ValueError("当前步骤与请求节点不一致，无法跳过或重复执行。")
        if action=="revise":
            flow=spec_for(db,body.get("template"))
            old,new=run["flow"]["spec"],flow["spec"]
            if (old["kind"]!=new["kind"] or old["channel"]!=new["channel"] or
                    old.get("basis")!=new.get("basis")):
                raise ValueError("改变原件类型或通道需新建任务。")
            # Moving cards or changing only publication settings must retain
            # the whole analysis checkpoint, including a pending review or error.
            if old["nodes"]!=new["nodes"]:
                from .workflow_series import check_spec
                source=store.asset(project,run["asset"])
                meta=json.loads(source["metadata"])
                check_spec(meta,new)
                if source["kind"]=="table":
                    sheet_hash(source["metadata"],new)
                    ids.check_bindings(source,new)
                stale=affected(old,new)
                prior=ids.pending(run)
                keep={ids.key(n) for n in new["nodes"]}-stale
                state["done"]={k:v for k,v in state["done"].items() if k in keep}
                next_id=next((ids.key(n) for n in new["nodes"] if ids.key(n) not in state["done"]),None)
                if prior is None or ids.key(prior)!=next_id or next_id not in keep:
                    for transient in ("trend_review","peak_review","color_review","research_review","error"):
                        state.pop(transient,None)
            run["template"]=flow["id"]
        elif action in ("pause","resume","review"):
            if action=="review":
                if "research_review" in state:
                    raise ValueError("请单独确认本样品的科研条件。")
                if "quality" not in state["done"]:
                    raise ValueError("请先完成质检。")
                state["reviewed"]=True
            else:
                state["paused"]=action=="pause"
        elif action!="step":
            raise ValueError("未知工作流操作。")
        if action!="step":
            commit(db,run)
            return read(db,project,key)
    step(store,run,body.get("peak_selection"),body.get("color_confirmation"),body.get("trend_confirmation"),
         body.get("research_confirmation"))
    with store.connect() as db:
        return read(db,project,key)
