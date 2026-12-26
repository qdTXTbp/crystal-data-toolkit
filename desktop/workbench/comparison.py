"""Cross-project comparison. Statistics always use original samples."""
import json
from statistics import mean, stdev

from . import analysis, spectral_views
from .gemology import NUMERIC

GROUPS = {"temperature_c":"温度","project":"样品","point":"测点","direction":"测量方向","polarization":"偏振",
          "treatment":"处理状态","all":"所有选中记录"}


def catalog(db):
    result=[]
    with db.connect() as conn:
        prepared={}
        for row in conn.execute("SELECT id,asset,params FROM results WHERE operation='preprocess' ORDER BY rowid DESC"):
            spec=json.loads(row["params"])
            if not spec.get("derivative"):
                prepared.setdefault(row["asset"],[]).append(dict(id=row["id"],channel=spec["channel"],
                    version=spec["provenance"]["version"],smooth=spec["smooth"],baseline=spec["baseline"]))
        rows=conn.execute("""SELECT a.project,a.id,a.name,a.kind,a.metadata,a.sha256,p.name AS sample
            FROM assets a JOIN projects p ON a.project=p.id ORDER BY a.rowid DESC""")
        for row in rows:
            if row["kind"] not in {*analysis.AXIS,"gem","structure"}:
                continue
            meta=json.loads(row["metadata"])
            result.append({**{k:row[k] for k in ("project","id","name","kind","sample")},
                           **({"sha256": row["sha256"], "cell": meta.get("cell"),
                               "space_group": meta.get("space_group")} if row["kind"] == "structure" else {}),
                           **({"range": meta.get("range"), "points": meta.get("points"),
                               "axis": meta.get("axis")} if row["kind"] == "xrd" else {}),
                           "prepared":prepared.get(row["id"],[]),"channels":meta.get("channels",[]),"conditions":meta.get("conditions",{}),
                           "observation":meta.get("observation",{})})
    return {"items":result}


def compare(db, primary, options, inputs, record_input):
    items=options["items"]
    group=options.get("group","project")
    kind=primary["kind"]
    if "stack" in options and (kind not in analysis.AXIS or type(options.get("normalize", False)) is not bool
                               or type(options.get("facets", False)) is not bool):
        raise ValueError("堆叠仅适用于光谱或衍射曲线，请核对独立归一化和分面设置。")
    if kind != "structure" and "compare_sites" in options:
        raise ValueError("逐位点比较只适用于 CIF 结构。")
    if kind == "structure":
        from .crystal_views import compare as project_cells
        return project_cells(db, primary, options, inputs, record_input)
    is_gem=kind=="gem"
    if group not in GROUPS or not 2<=len(items)<=32 or items[0]["id"]!=primary["id"]:
        raise ValueError("请选择 2–32 条记录，首条应来自当前样品。")
    field=options.get("field","相对密度")
    if is_gem and field not in NUMERIC:
        raise ValueError("请选择可统计的宝石学读数。")
    if kind not in {*analysis.AXIS,"gem"}:
        raise ValueError("不支持该类型的对照。")
    seen=set()
    series,rows,groups,units=[],[],{},set()
    normalized=bool(options.get("normalize",False))
    for i,item in enumerate(items):
        identity=(item["id"],item.get("channel",0))
        if identity in seen:
            raise ValueError("同一个测次不能重复计入。")
        seen.add(identity)
        asset=db.asset(item["project"],item["id"])
        if asset["kind"]!=kind:
            raise ValueError("物理量不同，禁止直接共轴。")
        if i:
            inputs.append(record_input(asset))
        with db.connect() as conn:
            sample=conn.execute("SELECT name FROM projects WHERE id=?",(item["project"],)).fetchone()[0]
        inputs[-1].update(project=item["project"],sample=sample)
        meta=json.loads(asset["metadata"])
        cond=meta.get("conditions") or {}
        obs=meta.get("observation") or {}
        point=cond.get("point") or obs.get("测点") or "未知"
        treatment=cond.get("treatment") or obs.get("处理状态") or "未知"
        key={"temperature_c":str(cond["temperature_c"])+" °C" if cond.get("temperature_c") is not None else "未知","project":sample,"point":point,"all":"全部","treatment":treatment}.get(group) or cond.get(group) or "未知"
        reason=str(item.get("exclude") or "").strip()[:200]
        row={"样品":sample,"测点":point,"分组":key,"方向":cond.get("direction") or "未知",
             "偏振":cond.get("polarization") or "未知","状态":treatment,"来源":asset["name"]}
        if group=="temperature_c":
            row["温度 (°C)"]=cond.get("temperature_c")
        if is_gem:
            value=obs.get(field)
            row.update(obs)
            if value is None:
                reason=reason or "缺少该读数"
        else:
            x,y,name,channel=analysis.selected_series(asset,item)
            unit=cond.get("intensity_unit") or "未知"
            if not reason:
                units.add(unit)
            value=max(y)
            row.update({"通道":name,"原始强度单位":unit,"原始峰顶强度":value,"峰顶横坐标":x[y.index(value)]})
            if not reason:
                if normalized:
                    scale=max(map(abs,y))
                    if not scale:
                        raise ValueError(f"{asset['name']} 全为零，不能归一化。")
                    y=[v/scale for v in y]
                curve = analysis.result_series(x, y, f"{i+1} · {sample} · {key}")
                curve.update(number=i+1, sample=sample, group=key, polarization=cond.get('polarization'),
                             group_id=item["project"] if group=="project" else key,
                             style=spectral_views.symbol(len(series)))
                series.append(curve)
            row["曲线号"] = None if reason else i+1
        row["排除原因"]=reason
        rows.append(row)
        stats=groups.setdefault((item["project"] if group=="project" else key,key), [[],[]])
        if reason:
            stats[1].append(f"{i+1} · {reason}")
        else:
            stats[0].append(value)
    if not is_gem and not series:
        raise ValueError("没有可用于对照的曲线。")
    incompatible=len(units)>1 or "未知" in units
    if incompatible and not normalized:
        raise ValueError("强度单位不同或未知，请勾选各谱独立归一化。")
    metric=field if is_gem else "原始峰顶强度"
    summary=[]
    for (_,group_name),(values,reasons) in groups.items():
        summary.append({"分组":group_name,"指标":metric,"有效 n":len(values),
                        "均值":mean(values) if values and not incompatible else None,
                        "样本标准差":stdev(values) if len(values)>1 and not incompatible else None,
                        "排除数":len(reasons),"排除原因":"；".join(reasons)})
    data={"summary":f"{len(items)} 条记录 · 按{GROUPS[group]}分组","rows":rows,
          "statistics":summary,"warnings":["原始强度单位不一致或未知，未合并计算强度均值与标准差。"] if incompatible else []}
    if not is_gem:
        data.update(series=series,axis=analysis.AXIS[kind],ylabel="归一化强度" if normalized else next(iter(units)),
                    facets=bool(options.get("facets")),comparison=True,
                    spectral_view=spectral_views.layout(series, options))
    params = {k:v for k,v in options.items() if k in ("items","field","group","normalize","facets","palette")}
    if "stack" in options:
        params["stack"] = spectral_views.stack(data, options["stack"], normalized)
    return params, data
