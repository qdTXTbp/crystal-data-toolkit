"""Compare independent, explicitly corresponding CIF sites in the first cell."""
from itertools import product
import math
import structurelib as sl


def _settings(st):
    name = "".join(st.get("sg_name", "").split()).casefold()
    it = st.get("it_number")
    if name in ("?", "."):
        name = ""
    if it is not None and not 1 <= it <= 230:
        raise ValueError("空间群编号应在 1–230 之间。")
    if not it and not name:
        raise ValueError("位点对照要求每份 CIF 声明空间群。")
    issues = st.get("warnings", [])
    if any(w.startswith(("bad_symop", "位点坐标", "alt_setting")) for w in issues):
        raise ValueError("存在无效对称操作、自动切换的设置或坐标缺失，不能逐位点对照。")
    if it and name and (name=="p1") != (it==1):
        raise ValueError("空间群名称与编号矛盾。")
    if "no_symmetry" in issues and name != "p1" and it != 1:
        raise ValueError("请核对空间群和完整对称操作后再比较位点。")
    signature = set()
    for rotation, translation in st["ops"]:
        matrix = tuple(tuple(round(v, 10) for v in r) for r in rotation)
        origin = tuple(round(v % 1, 10) % 1 for v in translation)
        signature.add((matrix, origin))
    return name, it, signature


def _index(st):
    result = {}
    for site in st["sites"]:
        key = site["label"]
        if (site.get("generated_label") or key in ("", ".", "?") or not key.isprintable()
                or key.strip()!=key or len(key)>100 or key in result):
            raise ValueError("逐位点对照要求 CIF 原有的独立、唯一位点标签。请检查重复、缺失或无效标签。")
        if any(abs(site[c])>10000 for c in ("fx","fy","fz")):
            raise ValueError("分数坐标超出可比较范围。")
        result[key] = site
    return result


def _occupancy(site):
    if not site:
        return None
    # The rendering path supplies a default of 1. Only explicitly reported,
    # physical occupancies may contribute to a difference.
    value = sl._num(site["source_values"][3])
    return value if value is not None and 0 <= value <= 1 else None


def _periodic(cell, heights, delta, budget):
    # For a distance <= R, the component normal to each pair of cell faces
    # cannot exceed R. This bounds all competing images even in oblique cells.
    initial = [x-round(x) for x in delta]
    radius = math.hypot(*sl.to_cart(cell, initial)) + 1e-9
    shifts = []
    for value, h in zip(delta, heights):
        extent = radius/h
        shifts.append(range(math.ceil(-value-extent), math.floor(-value+extent)+1))
    count = math.prod(len(r) for r in shifts)
    if count < 1 or count > 4096 or count > budget:
        raise ValueError("晶胞过度倾斜或平移候选过多，请核对晶胞设置或减少结构数。")
    distances = []
    for shift in product(*shifts):
        frac = tuple(v+n for v,n in zip(delta,shift))
        distances.append((math.hypot(*sl.to_cart(cell, frac)), shift, frac))
    distances.sort()
    distance, shift, frac = distances[0]
    if len(distances)>1 and math.isclose(distance, distances[1][0], rel_tol=1e-10, abs_tol=1e-9):
        return count, distance, None, (None,)*3
    return count, distance, " ".join(map(str, shift)), frac


def compare(structures, summary, warnings):
    first = structures[0]
    cell = first["cell"]
    if not all(1e-4 < x < 1e5 for x in cell[:3]) or not 1e-9 <= sl.cell_volume(cell) < math.inf:
        raise ValueError("首图的晶胞无法作为位点差异的可靠参考。")
    heights = [sl.d_spacing(cell, hkl) for hkl in ((1,0,0),(0,1,0),(0,0,1))]
    if not all(h and math.isfinite(h) and h>1e-6 for h in heights):
        raise ValueError("晶胞面间距太小，无法可靠比较独立位点。")
    name, it, sym = _settings(first)
    reference = _index(first)
    entries = []
    budget = 300000
    for i,st in enumerate(structures[1:], 2):
        label, number, ops = _settings(st)
        if (name and label and name!=label or it and number and it!=number or sym!=ops
                or not ((name and label) or (it and number))):
            raise ValueError(f"图 {i} 与首图的空间群、设置或对称操作不一致，未计算位点差异。")
        current = _index(st)
        if len(entries) + len(reference.keys() | current.keys()) > 50000:
            raise ValueError("位点差异明细超过 50,000 条，请拆分结构对照。")
        distances = []
        ties = unmatched = unknown = 0
        for key in dict.fromkeys((*reference, *current)):
            a, b = reference.get(key), current.get(key)
            occ_a, occ_b = _occupancy(a), _occupancy(b)
            state, length, shift, frac, change = "匹配", None, None, (None,)*3, None
            if not a or not b:
                state = "仅对照图有此标签" if b else "仅首图有此标签"
                unmatched += 1
            elif (a["element"]!=b["element"] or not a["element"] or a["element"]=="X"
                  or a.get("unconfirmed_element") or b.get("unconfirmed_element")):
                state = "元素不同或未知"
                unmatched += 1
            else:
                delta = [b[c]-a[c] for c in ("fx","fy","fz")]
                cost, length, shift, frac = _periodic(cell, heights, delta, budget)
                budget -= cost
                distances.append(length)
                if shift is None:
                    state = "等距像，方向不唯一"
                    ties += 1
                if occ_a is not None and occ_b is not None:
                    change = occ_b-occ_a
                else:
                    unknown += 1
            entries.append({"图号": i, "位点":key, "匹配状态":state, "位移 (Å)":length, "Δ占位":change,
                            "首图元素":a["element"] if a else None, "对照元素":b["element"] if b else None,
                            "首图占位":occ_a, "对照占位":occ_b, "平移":shift,
                            "Δx":frac[0], "Δy":frac[1], "Δz":frac[2]})
        if not distances:
            raise ValueError(f"图 {i} 与首图没有同标签且同元素的独立位点。")
        summary[i-1].update({"匹配位点数":len(distances), "未匹配数":unmatched,
                             "位移 RMS (Å)":math.sqrt(math.fsum(d*d for d in distances)/len(distances)),
                             "最大位移 (Å)":max(distances)})
        if unmatched or ties or unknown:
            warnings.append(f"图 {i} · 未匹配 {unmatched} 项，等距方向不唯一 {ties} 项，"
                            f"匹配但未报告有效占位差 {unknown} 项。")
    warnings.append("位移按首图晶胞度量，保留原晶轴与原点。仅对同标签同元素的独立位点作周期平移，"
                    "未展开对称等价点或拟合结构。差值不能证明原子迁移，未传播精修不确定度。")
    return entries


def csv_bytes(rows):
    from .app import csv_result
    from .gsas_reflections import safe_name
    return csv_result({"rows":[{**r, "位点":safe_name(r["位点"]),
                                "平移":f"({r['平移']})" if r["平移"] is not None else None} for r in rows]})
