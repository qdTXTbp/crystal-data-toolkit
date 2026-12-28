"""Bind an operator's peak choices to one peak table, channel and fit node."""
from bisect import bisect_left, bisect_right
from hashlib import sha256
import json
import math
from statistics import median

from . import analysis, preprocessing
from .store import pack


def digest(value):
    return sha256(pack(value).encode("utf-8")).hexdigest()


def review_key(run_id, review, options):
    content = [run_id, {k: v for k, v in review.items() if k != "token"}, options]
    return sha256(json.dumps(content, allow_nan=False, sort_keys=True).encode("utf-8")).hexdigest()


def validate_source(record, asset, op, channel):
    params = record["params"]
    proof = params.get("provenance") or {}
    origins = proof.get("inputs") or []
    if (record["operation"] != op or record["project"] != asset["project"] or record["asset"] != asset["id"]
            or params.get("channel") != channel or proof.get("method") != op or not origins
            or origins[0].get("id") != asset["id"] or origins[0].get("sha256") != asset["sha256"]
            or digest(record["data"]) != proof.get("output_sha256")):
        raise ValueError("峰表、上游结果或原谱通道的来源校验失败。")
    return proof


def eligible(row, xs, ys, lo, hi):
    x, height, width = (row.get(k) for k in ("x", "prominence", "fwhm"))
    if not all(type(v) in (int, float) and math.isfinite(v) for v in (x, height, width)):
        return "峰位、突出度或半高全宽缺失"
    if not lo < x < hi or height <= 0 or not 1e-9 < width <= hi-lo:
        return "峰位不在区间内部或突出度、半高全宽无效"
    pos = bisect_left(xs, x)
    pos = min(range(max(0, pos-1), min(len(xs), pos+1)), key=lambda j: abs(xs[j]-x))
    if not 0 < pos < len(xs)-1 or not lo <= xs[pos-1] < xs[pos+1] <= hi:
        return "区间内缺少相邻采样点"
    if max(ys[pos-1], ys[pos+1]) <= ys[pos] - height/2:
        return "仅单点超过半高，疑似尖峰或采样不足"
    if ys[pos] == ys[pos-1] or ys[pos] == ys[pos+1]:
        return "平顶或未分辨峰，请核对饱和"
    return ""


def prepare(store, asset, parent, run, options):
    from .workflow_nodes import key, pending, operation
    node=pending(run)
    if not node or node["op"]!="fit" or operation(node["from"])!="peaks":
        raise ValueError("当前拟合节点没有可复核的上游峰表。")
    source=next(n for n in run["flow"]["spec"]["nodes"] if key(n)==node["from"])
    channel = run["flow"]["spec"]["channel"]
    peak = store.result(run["project"], parent)
    proof = validate_source(peak, asset, "peaks", channel)
    if (parent != run["state"]["done"][node["from"]]["id"]
            or proof.get("workflow",{}).get("node")!=node["from"]
            or proof.get("workflow", {}).get("run") != run["id"]
            or peak["params"].get("baseline", "none") != "none"):
        raise ValueError("请使用本次工作流的同源寻峰结果。")
    upstream = proof.get("parent")
    prepared = None
    if upstream:
        prepared = store.result(run["project"], upstream)
        prior = validate_source(prepared, asset, "preprocess", channel)
        if (prior.get("workflow", {}).get("run") != run["id"]
                or prior.get("workflow",{}).get("node")!=source["from"]
                or upstream != run["state"]["done"].get(source["from"], {}).get("id")
                or peak["params"].get("preparation") != {
                    k: v for k, v in prepared["params"].items() if k != "provenance"}):
            raise ValueError("寻峰所用的预处理版本不一致。")
        xs, ys, _, _ = preprocessing.spectrum(prepared["data"], prepared["params"])
    else:
        if "preparation" in peak["params"]:
            raise ValueError("峰表缺少预处理来源。")
        xs, ys, _, _ = analysis.selected_series(asset, {"channel": channel})
    lo, hi = options.get("lo", xs[0]), options.get("hi", xs[-1])
    if not xs[0] <= lo < hi <= xs[-1] or not 10 <= bisect_right(xs, hi)-bisect_left(xs, lo) <= 5000:
        raise ValueError("请调整拟合范围，须在寻峰所用谱内且包含 10–5,000 个采样点。")
    table = peak["data"]["rows"]
    rows = []
    for row in table:
        x = row.get("x")
        if type(x) not in (int, float) or not lo <= x <= hi:
            continue
        item = {k: row.get(k) for k in ("peak_id", "x", "prominence", "fwhm")}
        item["reason"] = eligible(row, xs, ys, lo, hi)
        rows.append(item)
    if not any(not r["reason"] for r in rows):
        raise ValueError("拟合区间没有可用的峰位、正突出度和可分辨半高全宽。请核对峰表、平顶与采样间隔。")
    review = dict(result=parent, version=proof["version"], output_sha256=proof["output_sha256"],
                  source_sha256=asset["sha256"], channel=channel, preparation=upstream,
                  limit=options.get("max_peaks", 4), share_width=options.get("share_width", False),
                  axis=peak["data"]["axis"], warnings=peak["data"].get("warnings", []),
                  lo=lo, hi=hi, omitted=len(table)-len(rows), rows=rows)
    review["revision"] = run["state"].get("peak_review", {}).get("revision", run["revision"])
    review["token"] = review_key(run["id"], review, options)
    return review, prepared


def choose(review, selection):
    if not isinstance(selection, dict) or selection.get("token") != review["token"]:
        raise ValueError("峰表复核与本次样品或参数不一致，请重新打开。")
    ids = selection.get("ids")
    if (not isinstance(ids, list) or not 1 <= len(ids) <= review["limit"]
            or any(type(k) is not int for k in ids) or len(set(ids)) != len(ids)):
        raise ValueError("请明确勾选不重复、未超出拟合峰数上限的峰号。")
    selected = sorted((r for r in review["rows"] if r["peak_id"] in ids), key=lambda r: r["x"])
    if len(selected) != len(ids) or any(r["reason"] for r in selected):
        raise ValueError("所选峰不在有效候选列表，请重新核对。")
    shared = median(r["fwhm"] for r in selected) if review["share_width"] else None
    initial = [dict(center=r["x"], height=r["prominence"], fwhm=shared or r["fwhm"], fixed=False)
               for r in selected]
    trace = {k: review[k] for k in ("result", "version", "source_sha256", "output_sha256",
                                    "channel", "preparation", "revision", "token")}
    trace.update(ids=[r["peak_id"] for r in selected], height="prominence",
                 width="median" if shared else "fwhm")
    return initial, trace


def fit(store, asset, peak, options, run):
    options = dict(options)
    selection = options.pop("peak_selection", None)
    review, prepared = prepare(store, asset, peak["id"], run, options)
    if run["state"].get("peak_review") != review or options.get("channel") != review["channel"]:
        raise ValueError("上游峰表或拟合条件已变化，不能沿用旧选择。")
    options["initial_peaks"], trace = choose(review, selection)
    if prepared:
        params, data = preprocessing.downstream(asset, "fit", options, prepared)
    else:
        params, data = analysis.spectrum_operation(asset, "fit", options)
    params["reviewed_peaks"] = trace
    return params, data


def replay(store, asset, previous, options, params):
    trace = options.get("reviewed_peaks")
    if (not previous or previous["operation"] != "fit" or not isinstance(trace, dict)
            or previous["params"].get("reviewed_peaks") != trace):
        raise ValueError("不能跨样品或跨记录引用人工复核的峰表。")
    old = previous["params"]
    if any(old.get(k) != params.get(k) for k in ("channel", "initial_peaks", "preparation", "share_width")):
        # An edited fit is a new manual seed set. The parent still records its origin.
        return
    source = store.result(asset["project"], trace["result"])
    proof = validate_source(source, asset, "peaks", params["channel"])
    if (proof["output_sha256"] != trace["output_sha256"] or proof["version"] != trace["version"]
            or proof.get("parent") != trace.get("preparation") or trace["source_sha256"] != asset["sha256"]):
        raise ValueError("复核峰表的绑定版本或摘要不一致。")
    if trace.get("preparation"):
        prep = store.result(asset["project"], trace["preparation"])
        validate_source(prep, asset, "preprocess", params["channel"])
    params["reviewed_peaks"] = trace
