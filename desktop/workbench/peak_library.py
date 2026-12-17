"""User-curated characteristic peaks. Revisions are append-only, matches are snapshots."""
from hashlib import sha256
from .reference_store import handle, latest, check_row
import json
import math

from .analysis import AXIS
from .reference import pair
from .store import name, pack

KINDS = ("raman", "ir", "uvvis")


def validate(raw):
    if not isinstance(raw, dict) or raw.get("kind") not in KINDS:
        raise ValueError("请选择拉曼、红外或 UV–Vis–NIR。")
    entry = {"kind": raw["kind"]}
    for key, label, size in (("title", "条目名", 120), ("citation", "文献或内部来源", 500),
                             ("conditions", "实验条件", 500)):
        if not isinstance(raw.get(key), str):
            raise ValueError(f"需要填写{label}。")
        entry[key] = name(raw[key], label, size)
    positions = raw.get("positions")
    if not isinstance(positions, list) or not 1 <= len(positions) <= 100:
        raise ValueError("每个条目需要 1–100 个特征峰。")
    if any(type(x) not in (float, int) or not -1e7 <= x <= 1e7 or
           (entry["kind"] != "raman" and x <= 0) for x in positions):
        raise ValueError("峰位必须是有限数值，红外波数和光波长需为正。")
    if len(set(positions)) != len(positions):
        raise ValueError("同一条目不能有重复峰位。")
    entry["positions"] = sorted(map(float, positions))
    return entry


def match(store, asset, previous, options):
    kind = asset["kind"]
    if kind not in KINDS or not previous or previous["operation"] not in ("peaks", "fit"):
        raise ValueError("请从同一光谱的找峰或拟合结果进入。")
    with store.connect() as db:
        item = latest(db, options.get("library_id"))
    if (item["retired"] or type(options.get("library_version")) is not int or
            item["version"] != options.get("library_version")):
        raise ValueError("条目已停用或版本已改变，请重新选择。")
    entry = item["entry"]
    if kind != entry["kind"]:
        raise ValueError("实测与参考条目的光谱技术不一致。")
    tolerance = options.get("tolerance")
    if type(tolerance) not in (float, int) or not 0 < tolerance <= 50:
        raise ValueError("容差须大于 0 且不超过 50 个横轴单位。")
    data, params = previous["data"], previous["params"]
    proof = params["provenance"]
    if (proof["inputs"][0]["sha256"] != asset["sha256"] or
            proof["output_sha256"] != sha256(pack(data).encode()).hexdigest()):
        raise ValueError("源峰表或原件校验失败。")
    fit = previous["operation"] == "fit"
    lo, hi = ((params["lo"], params["hi"]) if fit else
              data.get("prepared_range", json.loads(asset["metadata"])["range"]))
    obs = sorted({r["center" if fit else "x"] for r in data["rows"]})
    if not obs or len(obs) > 2000 or any(not math.isfinite(v) or not lo <= v <= hi for v in obs):
        raise ValueError("请使用含 1–2000 个有效峰位的结果。")
    refs = [x for x in entry["positions"] if lo <= x <= hi]
    if not refs:
        raise ValueError("参考峰全部在分析范围之外。")
    pairs, unmatched = pair(obs, refs, tolerance)
    hits = {y for x, y in pairs}
    unit = "nm" if kind == "uvvis" else "cm⁻¹"
    def row(x, y, state):
        return {"匹配状态": state, f"实测 ({unit})": x, f"参考 ({unit})": y,
                f"实测 − 参考 ({unit})": x-y if x is not None and y is not None else None}
    rows = [row(x, y, "匹配") for x, y in pairs]
    rows.extend(row(x, None, "实测未解释") for x in unmatched)
    rows.extend(row(None, y, "参考未检出") for y in refs if y not in hits)
    rows.extend(row(None, y, "范围外") for y in entry["positions"] if not lo <= y <= hi)
    warnings = list(data.get("warnings", []))
    warnings.append("仅作峰位对照，请复核测量条件、分辨率与峰重叠。不能据此鉴定或推断产地和处理方式。")
    cfg = dict(channel=params["channel"], tolerance=tolerance, window=[lo, hi], library=item,
               peak_sha256=proof["output_sha256"])
    summary = (f"{entry['title']} v{item['version']} · 匹配 {len(pairs)}/{len(refs)} 个范围内参考峰"
               f" · {len(unmatched)} 个实测峰未解释 · ±{tolerance:g} {unit}")
    return cfg, dict(axis=AXIS[kind], summary=summary, rows=rows, warnings=warnings,
                     evidence=dict(observed=obs, reference=refs, pairs=pairs, window=[lo,hi],
                                   citation=entry["citation"], conditions=entry["conditions"]))


def draw(fig, data, cfg):
    detail = data["evidence"]
    ax = fig.add_subplot(111)
    for key, height, color in (("observed", 1, "#0072B2"), ("reference", -1, "#D55E00")):
        ax.vlines(detail[key], 0.14*height, height, color="black" if cfg["mono"] else color, lw=cfg["line"])
    for x,y in detail["pairs"]:
        ax.plot([x,y],[.14,-.14],c="gray",ls="--",lw=cfg["line"])
    ax.set_xlim(*detail["window"])
    ax.set_yticks([-.55,.55], ["参考","实测"])
    ax.set_xlabel(data["axis"])
    if cfg["reverse"]:
        ax.invert_xaxis()
