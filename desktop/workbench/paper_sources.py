"""Explicit, project-qualified sources for merged publication tables."""
from hashlib import sha256
import json

from .store import pack, input_record


def catalog(store, body):
    if (not isinstance(body, dict) or set(body)-{"project","result","query","offset","include"}
            or not all(isinstance(body.get(k), str) and body[k] for k in ("project","result"))):
        raise ValueError("请先选择表格的首个来源结果。")
    project, key = body["project"], body["result"]
    first = store.result(project, key)
    op = first["operation"]
    if op == "paper_table" or not first["data"].get("rows"):
        raise ValueError("请从带结果行的分析版本选择同类来源。")
    include = body.get("include")
    query, offset = body.get("query", ""), body.get("offset", 0)
    if (not isinstance(query,str) or len(query)>200 or type(offset) is not int or not 0<=offset<=10000000):
        raise ValueError("请核对样品搜索词和页码。")
    params = [project, op]
    where = ""
    if include is not None:
        if (not isinstance(include, list) or len(include)>32 or any(not isinstance(k,str) for k in include)
                or len(set(include))!=len(include)):
            raise ValueError("请选择最多 32 条外部来源。")
        if not include:
            return dict(items=[], more=False)
        where = " AND r.id IN (" + ",".join("?" for _ in include) + ")"
        params.extend(include)
        offset = 0
    elif query.strip():
        where = " AND (instr(lower(p.name),lower(?)) OR instr(lower(a.name),lower(?)))"
        params.extend([query.strip()]*2)
    with store.connect() as db:
        rows = db.execute("""SELECT r.id,r.project,p.name AS sample,r.asset,a.name AS filename,r.operation,r.created,
            json_extract(r.params,'$.provenance.version') AS version,
            json_extract(r.params,'$.analyte') AS analyte,json_extract(r.params,'$.unit') AS unit
            FROM results r JOIN projects p ON r.project=p.id
            JOIN assets a ON a.project=r.project AND a.id=r.asset
            WHERE r.project<>? AND r.operation=?""" + where + """
            AND json_array_length(r.data,'$.rows')>0 ORDER BY r.rowid DESC LIMIT 51 OFFSET ?""",
            [*params,offset]).fetchall()
    return dict(items=[dict(r) for r in rows[:50]], more=len(rows)>50)


def owners(project, ids, options):
    refs = options.get("source_projects", {})
    if (not isinstance(refs,dict) or refs.keys()-set(ids[1:])
            or any(not isinstance(p,str) or not p or p==project for p in refs.values())):
        raise ValueError("外部来源必须对应已选的其他样品结果，首项属于当前样品。")
    return refs


def calibration(store, record, reference):
    from .app import verify_calibration
    op = record["operation"]
    if op not in ("quantitation", "pls"):
        return {}
    verify_calibration(store, record)
    method = record["data"][op]
    if any(method[k] != reference["data"][op][k] or method[k] != record["params"][k]
           for k in ("analyte","unit")):
        raise ValueError("待测组分或浓度单位不同，不能合并定量结果。")
    if (method["qc_status"] != "pass" or method.get("gates")
            or method.get("test_status","pass") != "pass"
            or method.get("reconstruction",{}).get("status","pass") != "pass"):
        if any(r["role"]=="unknown" and r.get("predicted") is not None for r in record["data"]["rows"]):
            raise ValueError("未通过独立复核的结果中存在未知样浓度，不能用于论文表。")
    return {k:method[k] for k in ("analyte","unit","model_sha256","qc_status")}


def verify(store, table):
    """Recheck source records for tables that can include external or quantified results."""
    info = table["data"]["paper_table"]
    if not info.get("qualified_sources"):
        return
    params, data = table["params"], table["data"]
    if sha256(pack(data).encode()).hexdigest() != params["provenance"]["output_sha256"]:
        raise ValueError("论文表与归档摘要不一致。")
    project = table["project"]
    refs = owners(project, params["sources"], params)
    first = None
    for key, source in zip(params["sources"], info["sources"], strict=True):
        owner = refs.get(key, project)
        record = store.result(owner, key)
        if first is None:
            first = record
        if (record["operation"] == "paper_table" or record["operation"] != first["operation"]
                or owner != source["project"] or record["asset"] != source["asset"]
                or record["operation"] != source["method"] or key != source["result"]
                or source["version"] != record["params"]["provenance"]["version"]
                or sha256(pack(record["data"]).encode()).hexdigest() != source["output_sha256"]
                or source["output_sha256"] != record["params"]["provenance"]["output_sha256"]
                or calibration(store, record, first) != source.get("calibration", {})):
            raise ValueError("论文表与引用的结果版本不一致。")
    for p in params["provenance"]["inputs"]:
        original = input_record(store.asset(p.get("project",project),p["id"]))
        if original["sha256"] != p["sha256"]:
            raise ValueError("论文表原始输入已变化。")
