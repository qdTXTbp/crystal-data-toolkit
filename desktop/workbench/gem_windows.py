"""Full-resolution band evidence for one specimen. Never subtract unlike axes."""
from bisect import bisect_left, bisect_right
import math
import json
import re
import unicodedata

from . import analysis, spectral_bands

UNITS = {"raman": "cm⁻¹", "ir": "cm⁻¹", "uvvis": "nm"}
FIELDS = {"instrument": "仪器", "intensity_unit": "纵轴单位", "laser_nm": "激光波长",
          "path_mm": "光程", "integration_s": "积分时间", "polarization": "偏振",
          "temperature_c": "温度", "power_mw": "激光功率"}


def parse(options, kinds, paired):
    windows = options.get("windows", [])
    verified = options.get("bands_confirmed", False)
    if not isinstance(windows, list) or len(windows) > 9:
        raise ValueError("每份报告最多设置 9 个特征窗口。")
    if type(verified) is not bool or (verified and (not paired or not windows)):
        raise ValueError("请先设置配对方式和特征窗口，再核对峰的归属及实验条件。")
    result = []
    seen = set()
    for spec in windows:
        if not isinstance(spec, dict) or set(spec) != {"kind", "name", "lo", "hi", "polarity"}:
            raise ValueError("特征窗口需要技术、名称、起点、终点和峰谷方向。")
        kind, label = spec["kind"], spec["name"]
        if not isinstance(kind, str) or kind not in UNITS or kind not in kinds:
            raise ValueError("特征窗口所用技术没有对应光谱。")
        if (not isinstance(label, str) or not 1 <= len(label.strip()) <= 48
                or not label.isprintable() or (kind, label.strip().casefold()) in seen):
            raise ValueError("同一技术的窗口名称需唯一且为 1–48 个可打印字符。")
        seen.add((kind, label.strip().casefold()))
        conf = spectral_bands.settings(spec)
        if kind == "uvvis" and conf["lo"] <= 0:
            raise ValueError("波长窗口起点须为正数。")
        result.append(dict(kind=kind, name=label.strip(), lo=conf["lo"], hi=conf["hi"],
                           polarity=conf["polarity"]))
    return result, verified


def check_axis(asset):
    label = json.loads(asset["metadata"]).get("source_axis") or ""
    if "content" in asset.keys() and asset["suffix"] not in analysis.TEXT:
        label = analysis.instrument_axis(asset) or label
    analysis.validate_axis(asset["kind"], label, 1)
    text = unicodedata.normalize("NFKC", label).lower().replace("−", "-")
    if re.search(r"(?<![a-z])(?:μm|um|mm|å|angstroms?|ev|thz|hz)(?![a-z])|微米|毫米", text):
        raise ValueError("特征窗使用 cm⁻¹ 或 nm，请先转换原谱的横轴单位。")


def series(asset, item):
    """Use the archived channel, including the unthinned large-spectrum path."""
    from .large_spectrum import read
    channel = item.get("channel", 0)
    if type(channel) is not int:
        raise ValueError("请选择有效的光谱通道序号。")
    if asset["suffix"] in analysis.TEXT:
        large = read(asset["content"], asset["kind"], asset.get("mapping"))
        if large:
            xs, ys, label = large.select(channel)
            return xs.tolist(), ys.tolist(), label, channel
    return analysis.selected_series(asset, item)


def affected(quality, channel, left, right):
    if not quality or not quality.get("corrections"):
        return False
    # A masked row disappears from every channel. Interpolation only changes
    # the affected channel. Include neighbours used to interpolate each edge.
    column = quality["channels"][channel]["column"]
    return any(left <= c["x"] <= right and
               (quality.get("missing_policy") == "mask" or c["column"] == column)
               for c in quality["corrections"])


def measure(trace, proof, channel, window):
    xs, ys = trace["x"], trace["y"]
    lo, hi = window["lo"], window["hi"]
    left = max(0, bisect_right(xs, lo) - 1)
    right = min(len(xs) - 1, bisect_left(xs, hi))
    if lo < xs[0] or hi > xs[-1]:
        raise ValueError(f"原谱未覆盖 {lo:g}–{hi:g}，不外推。")
    if affected(proof.get("quality"), channel, xs[left], xs[right]):
        return dict(position=None, height=None, width=None, area=None, count=None,
                    note="窗口含掩蔽或补值点，未计算", step=None)
    result = spectral_bands.measure(xs, ys, lo, hi, "linear", window["polarity"])
    result["step"] = max(xs[j+1] - xs[j] for j in range(left, right))
    if not all(v is None or isinstance(v, str) or math.isfinite(v) for v in result.values()):
        raise ValueError("读数溢出，请复核单位和窗口。")
    return result


def compatibility(kind, first, second):
    required = ("instrument", "intensity_unit", "laser_nm" if kind == "raman" else "path_mm")
    extra = ("temperature_c", "polarization", "integration_s")
    if kind == "raman":
        extra += ("power_mw",)
    for field in required + extra:
        a, b = first.get(field), second.get(field)
        if field in required and (a is None or b is None):
            return "缺少" + FIELDS[field]
        if a != b:
            return FIELDS[field] + "不同"
    return ""


def calculate(data, params, traces, inputs, levels, dim, tech, options):
    windows, verified = parse(options, {t["kind"] for t in traces}, bool(levels))
    if not windows:
        return
    params.update(windows=windows, bands_confirmed=verified)
    data["bands"], data["band_shifts"] = [], []
    data["warnings"].append("特征窗按两端直线扣底。负谷翻转后计算。峰位取采样点，面积为有符号全窗积分，"
                            "不作分峰、亚采样定位或跨技术相减。")
    for window in windows:
        kind = window["kind"]
        unit = UNITS[kind]
        label = window["name"]
        prefix = {"技术": tech[kind], "窗口": label, "横轴单位": unit}
        groups = {key: [] for key in levels}
        for trace in traces:
            if trace["kind"] != kind:
                continue
            idx = trace["index"]
            row = data["rows"][idx-1]
            proof = inputs[idx-1]
            group = row.get(dim)
            try:
                result = measure(trace, proof, params["items"][idx-1]["channel"], window)
            except (ValueError, OverflowError) as exc:
                raise ValueError(f"#{idx} · {label} · {exc}") from exc
            if levels:
                groups[group].append((idx, result, proof["conditions"]))
            y_unit = row["纵轴单位"] or "未记录"
            data["bands"].append({
                "编号": idx, **prefix, "组别": group, "起点": window["lo"], "终点": window["hi"],
                "方向": "正峰" if window["polarity"] == "positive" else "负谷",
                "实测点数": result["count"], "最大采样间距": result["step"],
                "极值位置": result["position"], "半高宽": result["width"],
                "峰高": result["height"], "纵轴单位": y_unit, "全窗面积": result["area"],
                "面积单位": y_unit + " · " + unit, "复核": result["note"]})
        if not levels:
            continue
        a, b = levels
        report = {**prefix, "A 组": a, "B 组": b, "A 编号": None, "B 编号": None,
                  "位置 B − A": None, "半高宽 B − A": None, "复核": ""}
        data["band_shifts"].append(report)
        if len(groups[a]) != 1 or len(groups[b]) != 1:
            report["复核"] = "该技术每组须恰有一份光谱"
            continue
        (ia, va, ca), (ib, vb, cb) = groups[a][0], groups[b][0]
        report.update({"A 编号": ia, "B 编号": ib})
        reason = va["note"] or vb["note"] or compatibility(kind, ca, cb)
        if reason or not verified:
            report["复核"] = reason or "待人工核对峰归属、通道与实验条件"
            continue
        shift = vb["position"] - va["position"]
        report["位置 B − A"] = shift
        report["半高宽 B − A"] = vb["width"] - va["width"]
        if abs(shift) < max(va["step"], vb["step"]):
            report["复核"] = "差值小于窗内最大采样间距，勿作显著位移解释"
    data["summary"] += f" · {len(windows)} 个特征窗"
