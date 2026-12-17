"""A per-run checkpoint for the original UV–Vis transmission measurement."""
from hashlib import sha256
import json

from . import colorimetry as cie


def check_template(options):
    if set(options) != {"illuminant", "observer", "unit", "range"}:
        raise ValueError("色度模板仅保存光源、观察者、透过率单位和积分范围。请逐样品复核光程。")
    cie.check_settings(options)


def preflight(meta, channel, options, *, archived=False):
    label = meta["channels"][channel]
    conditions = meta.get("conditions", {})
    cie.check_units(meta.get("source_axis"), label, conditions.get("intensity_unit"), options["unit"], archived=archived)
    lo, hi = cie.RANGES[options["range"]]
    start, end = meta["range"]
    if start > lo or end < hi:
        raise ValueError(f"透过谱需覆盖 {lo}–{hi} nm，不外推未测波段。")
    recorded = conditions.get("path_mm")
    if recorded is not None:
        cie.optical_path(recorded, None)
    return label, recorded


def prepare(run, meta, options, revision, *, archived=False):
    channel = run["flow"]["spec"]["channel"]
    label, path = preflight(meta, channel, options, archived=archived)
    review = dict(options, channel=channel, channel_label=label, path_mm=path,
                  source_sha256=run["state"]["sha256"], revision=revision)
    # The same bytes can be measured in two different specimens. Never accept
    # a confirmation issued for another run, even with identical settings.
    binding = [run["id"], run["project"], run["asset"], review]
    review["token"] = sha256(json.dumps(binding, sort_keys=True, allow_nan=False).encode()).hexdigest()
    return review


def verify_pending(run, meta):
    state = run["state"]
    review = state["color_review"]
    node = next((n for n in run["flow"]["spec"]["nodes"] if n["op"] not in state["done"]), None)
    if (not isinstance(review, dict) or not node or node["op"] != cie.OP or
            state.get("peak_review") or state.get("error") or
            type(review.get("revision")) is not int or not 1 <= review["revision"] < run["revision"] or
            review != prepare(run, meta, node["options"], review["revision"], archived=True)):
        raise ValueError("待复核色度条件与当前原件、任务或模板不一致。")


def confirmed_path(review, decision):
    if (not isinstance(decision, dict) or set(decision) != {"token", "confirmed", "path_mm"}
            or decision["confirmed"] is not True or decision["token"] != review["token"]):
        raise ValueError("请重新核对本样品色度条件、参比、单位与光程，排除发光贡献。")
    return cie.optical_path(decision["path_mm"], review["path_mm"])


def verify_result(saved, spec, options, meta):
    if (saved.get("confirmed") is not True or saved.get("channel") != spec["channel"]
            or any(saved.get(k) != v for k,v in options.items())):
        raise ValueError("色度结果的观测条件与工作流模板不一致。")
    cie.optical_path(saved.get("path_mm"), meta.get("conditions", {}).get("path_mm"))
