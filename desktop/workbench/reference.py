"""Evidence from local RRUFF Raman text spectra. Never infer a mineral identity."""
import json
import math
import re

from .analysis import legacy, number


def pair(obs, ref, tolerance):
    """Ordered one-to-one match. Maximize hits, then minimize total distance."""
    # Each index entry contains at most 25 peaks. Retain only two DP rows.
    previous = [(0, 0., ())] * (len(ref) + 1)
    for x in obs:
        current = [previous[0]]
        for j, y in enumerate(ref, 1):
            best = max(previous[j], current[-1])
            distance = abs(x - y)
            if distance <= tolerance + 1e-10:
                hits, cost, pairs = previous[j - 1]
                best = max(best, (hits + 1, cost - distance, pairs + ((x, y),)))
            current.append(best)
        previous = current
    pairs = previous[-1][2]
    matched = {x for x, _ in pairs}
    return [list(p) for p in pairs], [x for x in obs if x not in matched]


def wavelength_status(laser, label):
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:nm)?\s*", label, re.I)
    if not laser or not match or not 0 < float(match[1]) < math.inf:
        return "未知"
    return "一致" if float(match[1]) == laser else "不同"


def _observation(store, body):
    from .spectrum_workspace_source import frozen, read_scan, window
    from .spectrum_workspace_view import restore

    project = body["project"]
    browsing = body.get("action") == "browse"
    if body.get("result") is not None:
        result = store.result(project, body["result"])
        asset = store.asset(project, result["asset"])
        if asset["kind"] != "raman" or result["operation"] not in (
                ("preprocess",) if browsing else ("peaks", "fit")):
            raise ValueError("请选择拉曼找峰或拟合结果。")
        # Includes verifying SHA-256, channel, axis, ancestor and frozen output.
        # A scoped peaks result must not silently revert to the whole file.
        saved = restore(store, asset, result)
        source = saved["source"]
        limits = saved["range"]
        trace = dict(source=source, result=result["id"], version=saved["version"],
                     output_sha256=saved["output_sha256"], params_sha256=saved["params_sha256"],
                     operation=result["operation"])
        warnings = list(saved["warnings"])
        obs = []
        if not browsing:
            field = "x" if result["operation"] == "peaks" else "center"
            obs = sorted({row[field] for row in result["data"]["rows"]})
            if not obs:
                raise ValueError("当前结果没有峰位，请先复核找峰参数。")
            if any(not math.isfinite(x) or x < limits[0] or x > limits[1] for x in obs):
                raise ValueError("已存峰位超出本次分析选区。请重新核对结果。")
    else:
        identity = body.get("source")
        if not browsing or not isinstance(identity, dict) or identity.get("project") != project:
            raise ValueError("请先核对样品和拉曼原件。")
        asset = store.asset(project, identity.get("asset"))
        if asset["kind"] != "raman":
            raise ValueError("仅支持拉曼位移谱。")
        scan = read_scan(store, asset, identity.get("channel"))
        if identity.get("parent") is not None:
            scan = frozen(store, scan, identity["parent"])
        scan.check(identity)
        source = scan.source
        limits = body.get("range")
        window(scan.x, limits)
        trace = dict(source=source, operation="input")
        warnings = list(scan.warnings)
        obs = []
    conditions = json.loads(asset["metadata"]).get("conditions") or {}
    return trace, limits, conditions, warnings, obs


def evidence(store, body):
    from .raman_references import references

    query = body.get("query")
    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 120:
        raise ValueError("请输入矿物名或 RRUFF 编号（1–120 字符）。")
    if body.get("action", "match") not in ("match", "browse"):
        raise ValueError("请选择区间检索或已归档峰位对照。")
    browse = body.get("action") == "browse"
    query = query.strip().casefold()
    tolerance = None if browse else number(body, "tolerance", 3, 0.01, 50)
    trace, limits, conditions, warnings, obs = _observation(store, body)
    lo, hi = limits
    candidates = []
    empty = outside = 0
    for row in references(query, warnings):
        start, end = row["range"]
        left, right = max(lo, start), min(hi, end)
        if not left < right:
            outside += 1
            continue
        ref = [v for v in row.pop("peaks") if left <= v <= right]
        if not ref:
            empty += 1
            continue
        inside = [x for x in obs if left <= x <= right]
        pairs, missing = ([], []) if browse else pair(inside, ref, tolerance)
        paired = {p[1] for p in pairs}
        candidates.append(dict(row, condition=wavelength_status(conditions.get("laser_nm"), row["wavelength"]),
                               pairs=pairs, unmatched=missing, reference_count=len(ref),
                               reference=ref, unpaired_reference=[v for v in ref if v not in paired],
                               outside=[x for x in obs if x < left or x > right],
                               overlap=[left, right], error=sum(abs(x-y) for x, y in pairs)))
    candidates.sort(key=lambda c: (-len(c["pairs"]), c["error"], c["id"], c["entry"], c["package"]))
    return dict(candidates=candidates[:20], total=len(candidates), conditions=conditions,
                warnings=list(dict.fromkeys(warnings)), channel=trace["source"]["channel"], trace=trace,
                observed=obs, tolerance=tolerance, window=limits, mode="browse" if browse else "match",
                excluded=dict(no_overlap=outside, no_peaks=empty), query=query,
                algorithm=dict(id="raman-local-grid-1", max_peaks=legacy._PEAK_INDEX_MAX,
                               reference_window=9, separation=20., threshold=7., unit="cm⁻¹"))
