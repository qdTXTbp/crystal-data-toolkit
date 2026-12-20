"""Compare only two verified result versions, never return full curves or images."""
from .assistant import verified, digest


def fields(value, path=()):
    if (len(path)>12 or isinstance(value,(list,dict)) and len(value)>64
            or isinstance(value,str) and len(value)>1024):
        yield path+("内容摘要 SHA-256",),digest(value)
    elif isinstance(value,dict) and value:
        for key,item in value.items():
            yield from fields(item,path+(key,))
    elif isinstance(value,list) and value:
        for i,item in enumerate(value,1):
            yield from fields(item,path+(f"[{i}]",))
    else:
        yield path,value


def sections(store,project,key):
    try:
        record,_=verified(store,dict(project=project,result=key))
        params=record["params"]
        proof=params["provenance"]
        version=proof["version"]
        if type(version) is not int or version<1:
            raise ValueError
    except (ValueError,TypeError,KeyError,LookupError,AttributeError,IndexError):
        raise ValueError("结果缺少可核验的来源、版本或摘要，或原件与结果已改变。请检查归档。") from None
    data=record["data"]
    source={"结果 ID":key,"归档时间":record["created"],"引擎":record["engine"],
            "版本":version,"输出 SHA-256":proof["output_sha256"]}
    source.update({k:proof[k] for k in ("parent","parent_version","parent_method","revision",
                   "reference_library","workflow","batch","sheet_reference") if k in proof})
    conditions={}
    for i,item in enumerate(proof["inputs"],1):
        label=f"输入 {i}"
        source[label]={k:item[k] for k in ("id","name","kind","sha256","axis","result","version",
                       "output_sha256","derivation") if k in item}
        if "conditions" in item:
            conditions[label]=item["conditions"]
    summary={}
    if "summary" in data:
        summary["摘要"]=data["summary"]
    if isinstance(data.get("rows"),list):
        summary["记录行数"]=len(data["rows"])
    if "axis" in data:
        summary["坐标轴"]=data["axis"]
    if "warnings" in data:
        summary["警告"]=data["warnings"]
    if proof.get("review"):
        summary["待复核"]=proof["review"]
    metrics=dict(data.get("metrics") or {})
    if record["operation"] in ("peaks","fit") and isinstance(data.get("rows"),list):
        metrics["峰表（按行序，未匹配峰位）"]=data["rows"]
    if data.get("fit_diagnostics",{}).get("parameters"):
        metrics["拟合参数"]=data["fit_diagnostics"]["parameters"]
    if record["operation"] == "quantitation":
        q = data["quantitation"]
        summary["外标模式"] = "沿用已存模型" if q.get("source") else "本次标定"
        summary["模型 SHA-256"] = q["model_sha256"]
        if q.get("source"):
            # A large batch may collapse its input list to a digest. Keep model links visible.
            summary["沿用外标"] = q["source"]
        metrics["标定与质控"] = {k: q[k] for k in (
            "unit", "response_unit", "range", "levels", "blank_count", "blank_mean",
            "inverse_stats", "tolerance_pct", "qc_count", "qc_status") if k in q}
        if q.get("reconstruction"):
            ref = q["reconstruction"]
            summary["外标模式"] = "沿用重建模型" if q.get("source") else "本地重建"
            source["交换方法"] = {k: ref[k] for k in ("method_result", "title", "sha256", "asset")}
            metrics["重建曲线核对"] = {k: ref[k] for k in (
                "slope", "intercept", "blank_mean", "low", "high", "unit",
                "delta_low", "delta_high", "worst_delta", "max_delta", "status")}
        # The input trace is anchor-first. Only params.samples follows the recorded row order.
        labels = {"standard": "标准样", "blank": "空白", "qc": "本批质控", "unknown": "未知样"}
        for sample, row in zip(params["samples"], data["rows"], strict=True):
            role = labels[row["role"]]
            metrics.setdefault(role, {})[sample["asset"]] = {
                k: row[k] for k in ("name", "reference", "response", "predicted", "uncertainty",
                                    "recovery_pct", "residual", "status") if k in row}
    if "series_trend" in data:
        trend = data["series_trend"]
        source["序列"] = {k: trend[k] for k in ("format", "block", "axis", "signal")}
        metrics["逐帧趋势"] = [{k: row[k] for k in ("frame", "coordinate", trend["metric"], "segment")}
                              for row in data["rows"]]
    if "beam_correction" in data:
        metrics["逐点校正"] = data["rows"][0]
        source["校正通道"] = data["beam_correction"]["sources"]
    if "colorimetry" in data:
        metrics["色度"]={k:data["colorimetry"][k] for k in ("xyz","xy","lab") if k in data["colorimetry"]}
    if record["operation"]=="cell" and data.get("rows"):
        metrics["晶胞"]=data["rows"][0]
    groups={"参数":{k:v for k,v in params.items() if k!="provenance"},
            "条件":conditions,"指标":metrics,"摘要":summary,"来源":source}
    result={}
    for group,values in groups.items():
        flat={}
        for path,value in fields(values):
            if path:
                flat[path]=value
            if len(flat)>1024:
                flat={("整组摘要 SHA-256",):digest(values)}
                break
        result[group]=flat
    identity=dict(id=key,version=version,operation=record["operation"],asset=record["asset"])
    return identity,result


def compare(store,project,current,baseline):
    if not all(isinstance(x,str) and x for x in (project,current,baseline)) or current==baseline:
        raise ValueError("请选择两个不同版本。")
    with store.connect() as db:
        refs=db.execute("SELECT asset,operation FROM results WHERE project=? AND id IN (?,?)",
                        (project,current,baseline)).fetchall()
        if len(refs)!=2 or tuple(refs[0])!=tuple(refs[1]):
            raise ValueError("仅可对比本项目同一原件、同一种分析的结果。")
    left,old=sections(store,project,baseline)
    right,new=sections(store,project,current)
    if left["version"]==right["version"] or left["asset"]!=right["asset"] or left["operation"]!=right["operation"]:
        raise ValueError("归档版本或来源不一致。")
    rows=[]
    for group,a in old.items():
        b=new[group]
        for path in sorted(a.keys()|b.keys()):
            row=dict(group=group,path=list(path))
            if path in a:
                row["baseline"]=a[path]
            if path in b:
                row["current"]=b[path]
            if path not in a:
                change="added"
            elif path not in b:
                change="removed"
            elif type(a[path]) is not type(b[path]) or a[path]!=b[path]:
                change="changed"
            else:
                change="same"
            rows.append(dict(row,change=change))
    return dict(baseline=left,current=right,rows=rows)
