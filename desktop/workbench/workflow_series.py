"""Review a complete series per workflow member without embedding frames in the checkpoint."""
from hashlib import sha256

from . import series_trend as trend
from .store import input_record, pack


def preflight(meta, options):
    series = meta.get("opus", {}).get("series")
    if not series:
        series = meta.get("spc")
        if not series:
            raise ValueError("序列趋势节点需要 SPC 多子谱或 OPUS 序列块。")
        if options["coordinate"] in ("srt", "mid"):
            raise ValueError("起始与中点时间仅适用于 OPUS 序列。")
    if not series.get("selected"):
        raise ValueError("缺少已选子谱记录，请从原件重新导入。")
    n = len(series["selected"]) if options["scope"] == "selected" else series["count"]
    if n < 2:
        raise ValueError("所选范围不足两帧。请重选多帧或明确指定全部实存帧。")


def check_spec(meta, spec):
    for node in spec["nodes"]:
        if node["op"] == trend.OP:
            preflight(meta, node["options"])


def measure(asset, options):
    source = input_record(asset)
    params, data = trend.calculate(asset, options, source)
    detail = data[trend.OP]
    if detail["valid"] < 2:
        raise ValueError("当前坐标与指标的有效帧不足两帧。请在原件的序列趋势预览中检查窗口、坐标和逐帧状态。")
    pending = dict(summary=data["summary"], warnings=data["warnings"], valid=detail["valid"],
                   total=detail["total"], digest=trend.review(asset, None, params, data, source))
    return pending, data


def verify_pending(run):
    state = run["state"]
    node = next((n for n in run["flow"]["spec"]["nodes"] if n["op"] not in state["done"]), None)
    p = state.get("trend_review")
    if (not node or node["op"] != trend.OP or "quality" not in state["done"]
            or not isinstance(p, dict) or set(p) != {"summary", "warnings", "valid", "total", "digest"}
            or not isinstance(p["summary"], str) or not isinstance(p["warnings"], list)
            or any(not isinstance(w, str) for w in p["warnings"])
            or type(p["valid"]) is not int or type(p["total"]) is not int
            or not 2 <= p["valid"] <= p["total"]
            or not isinstance(p["digest"], str) or len(p["digest"]) != 64):
        raise ValueError("待复核的序列趋势与任务不符。")
    return node


def _token(run):
    return sha256(pack([run["project"], run["id"], run["asset"], run["template"], run["revision"],
                        run["state"]["trend_review"]]).encode()).hexdigest()


def preview(store, run, revision):
    if (type(revision) is not int or revision != run["revision"] or run["state"].get("paused")
            or run["state"].get("cancelled")):
        raise ValueError("进度已改变或暂停，请恢复任务并重新打开。")
    node = verify_pending(run)
    asset = store.asset(run["project"], run["asset"])
    pending, data = measure(asset, node["options"])
    if pending != run["state"]["trend_review"] or asset["sha256"] != run["state"]["sha256"]:
        raise ValueError("原件、序列或模板已变化，请重新核对。")
    return dict(data, token=_token(run))


def confirmed(run, decision):
    verify_pending(run)
    if decision != _token(run):
        raise ValueError("请打开本次任务的逐帧预览并确认，其他样品或旧进度的确认不能沿用。")
    return run["state"]["trend_review"]["digest"]


def verify_result(params, options):
    if {k: v for k, v in params.items() if k != "provenance"} != trend._options(options):
        raise ValueError("归档趋势参数与工作流窗口、帧范围或指标不符。")
