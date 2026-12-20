"""Validate stated optical signals. Never infer the signal from its magnitude."""
import io
import json
import re
import unicodedata
from hashlib import sha256


def normalize(value):
    return unicodedata.normalize("NFKC", str(value or "")).casefold().strip()


def check_signal(label, declared, unit):
    """Blank declarations and generic channel IDs require a manual choice."""
    for raw, explicit in ((label, False), (declared, True)):
        text = normalize(raw)
        if not text:
            continue
        if (re.search(r"reflect(?:ance|ion|ivity)|反射|计数|(?<![a-z])(?:counts?|cps|spec_r|specr)(?![a-z])", text)
                or (("%" in text or explicit)
                    and re.search(r"(?<![a-z])r(?![a-z])", text))):
            raise ValueError("反射率或计数不能作为透过率或吸光度使用，请核对测量方式。")
        if explicit and re.search(
                r"(?<![a-z])(?:fluorescence|emission|cd|interferogram|kubelka[ -]munk|volts?|voltage|single[ -]beam)(?![a-z])"
                r"|荧光|发射强度|电压|干涉图", text):
            raise ValueError("该仪器信号不能作为透过率或吸光度使用。")
        absorbance = ((explicit and text == "a") or
                      re.search(r"(?<![a-z])(?:abs(?:orbance)?|o\.?d\.?)(?![a-z])|吸光度|光密度", text))
        percent = ("%" in text or re.search(r"\bpercent(?:age)?\b|百分|(?<!\d)0\s*[-–−~至]\s*100(?!\d)", text))
        fraction = re.search(r"\bfraction\b|(?<!\d)0\s*[-–−~至]\s*1(?!\d)", text)
        transmission = re.search(r"(?<![a-z])t(?![a-z])|透过|透射|transmittance|transmission", text)
        if ((absorbance and unit != "absorbance") or (transmission and unit == "absorbance")
                or (percent and unit != "percent") or (fraction and unit != "fraction")):
            raise ValueError("所选通道或记录的透过率、吸光度单位与选项不符。")


def check_jasco(meta, channel):
    """Require beam correction before treating a known detector trace as T or A."""
    header = meta.get("jws")
    if not header:
        return
    from .jws_metadata import needs_review
    if needs_review(meta):
        raise ValueError("请先从归档原件重读 JWS 的坐标和通道。")
    if type(channel) is not int or not 0 <= channel < len(header["signals"]):
        raise ValueError("JASCO 信号通道无效。")
    info = header["signals"][channel]
    if info["signal"] == "INTENSITY":
        raise ValueError("JASCO 原始强度不能直接用作透过率或吸光度。请先做样品与参考校正。")


def check_measurement(asset, channel, label, unit, db):
    from . import analysis
    from .gem_windows import check_axis

    meta = json.loads(asset["metadata"])
    check_axis(asset)
    check_jasco(meta, channel)
    check_signal(label, meta.get("conditions", {}).get("intensity_unit"), unit)
    if asset["suffix"] not in analysis.TEXT or meta.get("instrument_text"):
        check_signal(None, analysis.instrument_signal(asset, channel), unit)
    origin = meta.get("derivation")
    if origin is None:
        return
    if isinstance(origin, dict) and origin.get("method") == "beam_correction":
        from .beam_records import verify_asset
        verify_asset(db, asset, channel=channel, unit=unit)
        return
    if not isinstance(origin, dict) or origin.get("method") != "spectrum_window" or db is None:
        raise ValueError("无法核实派生数据的信号单位，请使用实测原件。")
    try:
        verify_window(db, asset, origin, channel, unit)
    except (KeyError, IndexError, TypeError) as exc:
        raise ValueError("派生区间的通道或来源记录不完整。") from exc


def verify_window(db, asset, origin, channel, unit):
    """The safe CSV headings intentionally omit the original channel units."""
    from . import large_spectrum
    from .gem_windows import check_axis
    from .store import input_record, pack

    source = db.asset(asset["project"], origin["source"])
    record = db.result(asset["project"], origin["result"])
    params = record["params"]
    trace = params["provenance"]
    if (source["kind"] != asset["kind"] or record["asset"] != source["id"]
            or record["operation"] != "spectrum_window"
            or origin["source_sha256"] != source["sha256"] or trace["inputs"] != [input_record(source)]
            or origin["output_sha256"] != trace["output_sha256"]
            or sha256(pack(record["data"]).encode()).hexdigest() != trace["output_sha256"]
            or any(origin.get(k) != params.get(k) for k in ("channel", "compare", "lo", "hi"))):
        raise ValueError("派生区间与原谱记录不一致。")
    check_axis(source)
    meta = json.loads(source["metadata"])
    if meta.get("derivation") is not None:
        raise ValueError("派生区间需要可核实的实测原件。")
    spectrum = large_spectrum.archived(source)
    key = [params["channel"], *params.get("compare", [])][channel]
    check_signal(spectrum.select(key)[2], meta.get("conditions", {}).get("intensity_unit"), unit)
    stream = io.StringIO()
    large_spectrum.stream_csv(stream, spectrum, params)
    if stream.getvalue().encode("utf-8-sig") != asset["content"]:
        raise ValueError("派生数据与原谱实测区间不一致。")
