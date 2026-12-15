"""Evidence from local RRUFF Raman peak indices. Never infer a mineral identity."""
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


def evidence(store, body):
    project = body["project"]
    result = store.result(project, body["result"])
    asset = store.asset(project, result["asset"])
    if asset["kind"] != "raman" or result["operation"] not in ("peaks", "fit"):
        raise ValueError("请选择拉曼找峰或拟合结果。")
    meta = json.loads(asset["metadata"])
    conditions = meta.get("conditions", {})
    lo, hi = meta["range"]
    params = result["params"]
    if result["operation"] == "fit":
        lo, hi = params["lo"], params["hi"]
    field = "x" if result["operation"] == "peaks" else "center"
    obs = sorted({row[field] for row in result["data"]["rows"]})
    if not obs:
        raise ValueError("当前结果没有峰位，请先复核找峰参数。")
    query = str(body.get("query", "")).strip().casefold()
    if not query:
        raise ValueError("请输入矿物名或 RRUFF 编号。")
    tolerance = number(body, "tolerance", 3, 0.01, 50)
    keys = [k for k in legacy.rruff_available_keys()
            if (legacy.rruff_package(k) or {}).get("kind") == "拉曼"]
    if not keys:
        raise ValueError("缺少本地 RRUFF 拉曼数据包，请先在数据包管理中导入。")
    candidates = []
    for key in keys:
        for row in legacy.rruff_peak_index(key):
            if query not in row[0].casefold() and query not in row[1].casefold():
                continue
            ref = sorted({v for v in legacy._peak_list_parse(row[6]) if lo <= v <= hi})
            if not ref:
                continue
            pairs, unmatched = pair(obs, ref, tolerance)
            candidates.append(dict(package=key, name=row[0], id=row[1], type=row[2],
                                   wavelength=row[3], entry=row[8],
                                   condition=wavelength_status(conditions.get("laser_nm"), row[3]),
                                   pairs=pairs, unmatched=unmatched, reference_count=len(ref),
                                   error=sum(abs(x-y) for x, y in pairs)))
    candidates.sort(key=lambda c: (-len(c["pairs"]), c["error"], c["id"], c["entry"]))
    return dict(candidates=candidates[:20], total=len(candidates), conditions=conditions,
                warnings=result["data"].get("warnings", []), channel=params.get("channel"), tolerance=tolerance, window=[lo, hi])
