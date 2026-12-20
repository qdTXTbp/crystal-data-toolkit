"""Reviewed beam corrections and immutable, traceable analysis spectra."""
import csv
from io import StringIO
import json

from .beam_correction import OP, calculate, checked_jasco_beam, digest
from .store import input_record, measurement


def view(record):
    if record.get("operation") != OP:
        return record
    return dict(record, data={k: v for k, v in record["data"].items() if k != "beam_points"})


def review_digest(anchor, parent, params, data, inputs):
    return digest([anchor["project"], anchor["id"], parent, params, inputs, digest(data)])


def _verified(db, project, result):
    record = db.result(project, result)
    if record["operation"] != OP:
        raise ValueError("请从样品与参考校正结果生成派生谱。")
    data, params = record["data"], record["params"]
    trace, detail = params["provenance"], data["beam_correction"]
    if (trace.get("method") != OP or trace["output_sha256"] != digest(data)
            or detail["parameters_sha256"] != digest({k: v for k, v in params.items() if k != "provenance"})
            or not trace["inputs"] or record["asset"] != trace["inputs"][0]["id"]):
        raise ValueError("校正结果与参数记录不一致。")
    proofs = {p["id"]: p for p in trace["inputs"]}
    if {s["asset"] for s in detail["sources"]} != proofs.keys():
        raise ValueError("校正来源记录不完整。")
    for key, proof in proofs.items():
        source = db.asset(project, key)
        if source["kind"] != detail["kind"] or input_record(source) != proof or proof.get("derivation"):
            raise ValueError("校正原件、单位或条件与已保存的记录不一致。")
        # Recheck historical inputs before allowing a derivative to enter another analysis.
        for item in detail["sources"]:
            if item["asset"] == key:
                beam = checked_jasco_beam(source, proof, item["channel"], item["role"])
                if "jasco_beam" in item and item["jasco_beam"] != beam:
                    raise ValueError("JASCO 光束角色与保存的来源不一致。")
    return record


def _derivative(record):
    params, data = record["params"], record["data"]
    proof = params["provenance"]
    detail, points = data["beam_correction"], data["beam_points"]
    if (not detail["can_derive"] or data["rows"][0]["invalid"] or any(points["reason"])
            or any(v is None for v in points["value"])):
        raise ValueError("存在无效点，不能派生。请更换输入或调整范围后另存新版本。")
    source = proof["inputs"][0]
    origin = dict(method=OP, result=record["id"], source=record["asset"], source_sha256=source["sha256"],
                  output_sha256=proof["output_sha256"], version=proof["version"], channel=params["channel"],
                  **{k: detail[k] for k in ("sources", "lo", "hi", "mode", "unit", "align")})
    receipt = source.get("instrument_source", {}).get("acquisition")
    if receipt:
        origin["acquisition"] = receipt
    profile = source.get("instrument_source", {}).get("profile")
    if profile:
        origin["profile"] = profile
    axis = {"uvvis": "Wavelength (nm)", "ir": "Wavenumber (cm-1)", "raman": "Raman shift (cm-1)"}
    mode = detail["mode"]
    intensity = detail["unit"] if mode == "subtract" else mode
    label = {"fraction": "Transmittance fraction", "absorbance": "Absorbance",
             "subtract": "Difference " + intensity}[mode]
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow((axis[detail["kind"]], label))
    writer.writerows(zip(points["x"], points["value"], strict=True))
    conditions = dict(source["conditions"], intensity_unit=intensity)
    return stream.getvalue().encode("utf-8-sig"), conditions, origin


def verify_asset(db, asset, *, unit=None, channel=0):
    """Compare the complete CSV and acquisition context, not just its displayed range."""
    try:
        meta = json.loads(asset["metadata"])
        origin = meta["derivation"]
        if db is None or origin["method"] != OP or channel != 0:
            raise ValueError("需要当前项目中的单通道校正派生谱。")
        record = _verified(db, asset["project"], origin["result"])
        payload, conditions, expected = _derivative(record)
        if (asset["kind"] != record["data"]["beam_correction"]["kind"]
                or origin != expected or asset["content"] != payload
                or meta["conditions"] != measurement(conditions, asset["kind"])
                or asset.get("mapping") is not None or asset["suffix"] != ".csv"):
            raise ValueError("校正派生谱与原件、条件或结果版本不一致。")
        if unit is not None and unit != expected["mode"]:
            raise ValueError("请选择与校正记录一致的透过率比例或吸光度。")
    except (KeyError, IndexError, TypeError) as exc:
        raise ValueError("校正派生谱的来源记录不完整。") from exc


def handle(db, body):
    project, action = body.get("project"), body.get("action")
    if action == "derive":
        record = _verified(db, project, body.get("result"))
        payload, conditions, origin = _derivative(record)
        item = db.import_file(project, f"校正-{record['id']}.csv", record["data"]["beam_correction"]["kind"],
                              payload, conditions=conditions, derivation=origin)
        return dict(asset=item["id"], result=record["id"])
    key, parent, options = body.get("asset"), body.get("parent"), body.get("options")
    if action == "preview":
        anchor = db.asset(project, key)
        if parent:
            prior = _verified(db, project, parent)
            if prior["asset"] != key:
                raise ValueError("校正版本的主样品不符。")
        params, data, inputs = calculate(db, anchor, options)
        stamp = review_digest(anchor, parent, params, data, inputs)
        return dict(view(dict(operation=OP, data=data))["data"], review_sha256=stamp)
    if action == "save":
        return view(db.calculate(project, key, OP, options, parent, review_sha256=body.get("review_sha256")))
    raise ValueError("请选择预览、保存或派生。")
