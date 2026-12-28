"""Per-asset confirmation for scientific workflows, independent of reusable options."""
from hashlib import sha256
import json

from . import research, workflow_nodes as ids


def settings(op, values):
    params=research.options_for(op,values)
    # Check the exact same declarations as the standalone methods. A copied
    # template may describe how a file was acquired, never attest to this file.
    if op=="emission_cie" and params.get("corrected") is not True:
        raise ValueError("请在节点参数中确认已扣除暗信号并校正仪器光谱响应。")
    if op=="mossbauer" and params.get("calibrated") is not True:
        raise ValueError("请在节点参数中校准速度轴并核实参照物。")
    return params


def prepare(run,node,revision):
    if not node or node["op"] not in research.TEMPLATES:
        return None
    op=node["op"]
    params=settings(op,node["options"])
    terms=research.approval_terms(op,params)
    if not terms:
        return None
    columns=[]
    for field in research.METHODS[op].fields:
        if field["key"] not in params:
            continue
        value=params[field["key"]]
        if field["type"]=="column":
            columns.append(f'{field["title"]} → {value}')
        if field["type"]=="columns":
            columns.append(f'{field["title"]} → {"、".join(value)}')
    review=dict(node_id=ids.key(node),source_sha256=run["state"]["sha256"],
                terms=terms,columns=columns,revision=revision)
    identity=[run["id"],run["project"],run["asset"],params,review]
    review["token"]=sha256(json.dumps(identity,sort_keys=True,allow_nan=False).encode()).hexdigest()
    return review


def verify_pending(run):
    state=run["state"]
    review=state.get("research_review")
    node=ids.pending(run)
    if (not isinstance(review,dict) or not node or node["from"] not in state["done"]
            or any(k in state for k in ("error","trend_review","color_review","peak_review"))
            or type(review.get("revision")) is not int or not 1<=review["revision"]<run["revision"]
            or review!=prepare(run,node,review["revision"])):
        raise ValueError("待复核的科研条件与当前样品、任务或节点参数不一致。")
    return review


def receipt(review):
    return dict(confirmed=True,revision=review["revision"],token=review["token"],terms=review["terms"])


def confirm(run,decision):
    review=verify_pending(run)
    if (not isinstance(decision,dict) or set(decision)!={"confirmed","token"}
            or decision["confirmed"] is not True or decision["token"]!=review["token"]):
        raise ValueError("请逐样品复核当前科研节点的实验条件和数据列。")
    return receipt(review)


def verify_result(run,node,info,proof,saved):
    details=proof.get("workflow",{}).get("condition_review")
    actual=info.get("condition_review")
    params=settings(node["op"],node["options"])
    if {k:v for k,v in saved.items() if k!="provenance"}!=params:
        raise ValueError("科研节点分支与归档参数不一致。")
    if not research.approval_terms(node["op"],params):
        if details is not None or actual is not None:
            raise ValueError("当前科研节点不需要单独确认实验条件。")
        return
    if (not isinstance(details,dict) or actual!=details or details.get("confirmed") is not True
            or type(details.get("revision")) is not int
            or not 1<=details["revision"]<run["revision"]
            or details!=receipt(prepare(run,node,details["revision"]))):
        raise ValueError("科研节点缺少匹配的逐样品复核记录。")
