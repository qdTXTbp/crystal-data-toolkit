"""Stable workflow instance identities, independent of calculation methods.

Schemas 1 and 2 already identify each node by its unique operation name.
That remains the implicit first ID. A schema 3 instance adds an explicit id;
a repeated operation gets a permanent numeric suffix, never a position index.
"""
import json
import re

from . import research

MAX_NODES = 64


def key(node):
    return node.get("id",node["op"])


def operation(node_id):
    return node_id.partition("__")[0] if isinstance(node_id,str) else None


def saved_parameters(db, run, node_id, result_id, missing):
    """Validate active and historical checkpoints without loading result arrays."""
    op=operation(node_id)
    record=db.execute("""SELECT id,project,asset,operation,engine,created,params FROM results
                         WHERE id=? AND project=? AND asset=? AND operation=?""",
                      (result_id,run["project"],run["asset"],op)).fetchone()
    if not record:
        raise ValueError(missing)
    try:
        params=json.loads(record["params"])
        proof=params["provenance"]
        source=proof["inputs"][0]
        if (source.get("id",run["asset"])!=run["asset"] or proof.get("method",op)!=op
                or source["sha256"]!=run["state"]["sha256"] or not isinstance(proof["workflow"],dict)):
            raise ValueError("工作流结果来源不一致。")
        if op in research.TEMPLATES:
            from .research_records import verify_identity
            verify_identity(record,params)
        return params
    except (AttributeError,IndexError,KeyError,TypeError,json.JSONDecodeError) as exc:
        raise ValueError("工作流结果来源或参数记录不完整，请从备份恢复。") from exc


def valid_id(node_id,op):
    if not isinstance(node_id,str):
        return False
    if node_id==op:
        return True
    return (op not in {"source","quality"} and operation(node_id)==op
            and re.fullmatch(r"(?:[2-9]|[1-9][0-9]{1,4})",node_id.partition("__")[2]) is not None)


def ordinal(node_id):
    number = node_id.partition("__")[2]
    return int(number) if number else 1


def label(node_id, names):
    title = names.get(operation(node_id),node_id)
    return f"{title} · {ordinal(node_id)}" if "__" in node_id else title


def pending(run):
    done = run["state"]["done"]
    return next((n for n in run["flow"]["spec"]["nodes"] if key(n) not in done),None)


def changed(old,new):
    updated = set()
    if any(old.get(k)!=new.get(k) for k in ("basis","channel","kind")):
        updated.add("source")
    before = {key(n):n for n in old["nodes"]+old.get("output",[])}
    for node in new["nodes"]+new.get("output",[]):
        ident = key(node)
        previous = before.get(ident)
        panels = node["options"].get("plate",{}).get("panels",[]) if node["op"]=="layout" else []
        if (not previous or any(previous[k]!=node[k] for k in ("op","from","options"))
                or node["from"] in updated or any(p["op"] in updated for p in panels)):
            updated.add(ident)
    return updated


def check_raw(spec, headers=None):
    """Regular table sources admit table research only, never sheet editors."""
    if not spec or spec["kind"]!="table" or any(
            n["op"]!="quality" and n["op"] not in research.TEMPLATES for n in spec["nodes"]):
        raise ValueError("请先在数据表编辑器保存派生版本，再运行工作流。")
    if headers is not None:
        check_columns(spec,headers)


def has_table_methods(spec):
    return (bool(spec) and spec["kind"]=="table" and
            any(node["op"] in research.TEMPLATES for node in spec["nodes"]))


def check_columns(spec, headers):
    for node in spec["nodes"]:
        if node["op"] in research.TEMPLATES:
            try:
                research.options_for(node["op"],node["options"],headers)
            except ValueError as exc:
                raise ValueError(f"{label(key(node), research.LABELS)} · {exc}") from exc


def check_bindings(asset, spec):
    if has_table_methods(spec):
        headers,_=research.table(asset,headings_only=True)
        check_columns(spec,headers)
        return headers


def stored_headings(db, asset, meta):
    """Use the source for wide files. Inspection rows stop after column 64."""
    sheet=meta.get("sheet")
    if sheet and not sheet["header"]:
        return [f"C{i+1}" for i in range(len(sheet["columns"]))]
    preview=meta.get("rows")
    first=preview[0] if isinstance(preview,list) and preview and isinstance(preview[0],list) else []
    if 0<len(first)<64:
        return [str(v).strip() if v is not None else "" for v in first]
    if db is None:
        raise ValueError("请先打开原件，核对完整表头。")
    record=db.execute("SELECT * FROM assets WHERE id=? AND project=?",
                      (asset["id"],asset["project"])).fetchone()
    if not record:
        raise ValueError("原件已移除，请重新选择。")
    return research.table(dict(record,mapping=meta.get("mapping")),headings_only=True)[0]
