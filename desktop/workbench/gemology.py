"""Optical observations and explicitly typed transmission measurements."""
import base64
import hashlib
import io
import json
import math
from pathlib import Path

FIELDS = ("观察者", "测点", "测次", "折射率下限", "折射率上限", "折射率测量条件",
          "双折射实测值", "相对密度", "密度测法", "多色性", "长波荧光", "短波荧光",
          "包裹体类别", "包裹体描述", "测量方向", "处理状态", "荧光条件", "显微条件", "备注")
NUMERIC = {"折射率下限", "折射率上限", "双折射实测值", "相对密度"}


def related_sources(store, project, links):
    # References document the observation. They are not measurement inputs or
    # scientific confirmation that the linked files describe the same point.
    from .store import input_record
    if not isinstance(links, list) or len(links) > 32:
        raise ValueError("同一观察最多关联 32 份样品原件。")
    result, seen = [], set()
    for link in links:
        key = link.get("id") if isinstance(link, dict) else None
        if not isinstance(key, str) or key in seen or link.get("project", project) != project:
            raise ValueError("关联原件重复或样品不匹配，请重新选择。")
        seen.add(key)
        try:
            asset = store.asset(project, key)
        except LookupError:
            raise ValueError("关联原件不在该样品中，请重新选择。") from None
        if asset["kind"] not in {"structure", "gsas_cif", "xrd", "raman", "ir", "uvvis"}:
            raise ValueError("只能关联同一样品的光谱、CIF 和 XRD。")
        if link.get("sha256") != asset["sha256"]:
            raise ValueError("关联原件版本不符，请刷新并重新选择。")
        proof = input_record(asset)
        result.append({k: proof[k] for k in ("id", "name", "kind", "sha256")})
    return result


def validate_photo(raw, expected=None):
    """Verify container and decoded pixels before recommending or archiving a photo."""
    from PIL import Image
    if len(raw) > 12 * 1024 * 1024:
        raise ValueError("单张包裹体照片不得超过 12 MiB。")
    try:
        with Image.open(io.BytesIO(raw)) as image:
            if expected and image.format != expected:
                raise ValueError("图像格式与扩展名不符。")
            if (image.format not in ("JPEG", "PNG") or image.width * image.height > 40_000_000
                    or getattr(image, "n_frames", 1) != 1):
                raise ValueError("请选择单帧 JPEG 或 PNG，最多 4000 万像素。")
            image.verify()
        # Pillow verify() alone can accept a truncated JPEG scan.
        with Image.open(io.BytesIO(raw)) as image:
            image.load()
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("图像不完整、尺寸过大或无法解码，请核对原件。") from exc


def snapshot(values, photo=None, *, related=None):
    record = {}
    for key in FIELDS:
        text = "" if values.get(key) is None else str(values[key]).strip()
        if len(text) > 500:
            raise ValueError(f"{key} 最多 500 字。")
        if key in NUMERIC and text:
            try:
                value = float(text)
            except ValueError:
                raise ValueError(f"{key} 须为数值。") from None
            if not math.isfinite(value) or value < 0 or (value == 0 and key != "双折射实测值"):
                raise ValueError(f"请检查{key}数值。")
            record[key] = value
        else:
            record[key] = text or None
    low, high = record["折射率下限"], record["折射率上限"]
    if low is not None and high is not None and low > high:
        raise ValueError("折射率下限高于上限。")
    if not photo and not any(v is not None for k,v in record.items() if k not in FIELDS[:3]):
        raise ValueError("请填写至少一项观察结果。")
    # A project may hold observations for different specimens in a comparison.
    # Preserve the old schema byte-for-byte if the operator leaves this blank.
    specimen = str(values.get("样品编号") or "").strip()
    if specimen:
        if len(specimen) > 32 or any(ord(c) < 32 for c in specimen):
            raise ValueError("样品编号最多 32 个可见字符。")
        record["样品编号"] = specimen
    modality = values.get("影像类别")
    if modality:
        if not photo or modality not in ("微米 CT", "X 射线", "样照"):
            raise ValueError("请将影像类别与观察照片一同提交。")
        record["影像类别"] = modality
    payload = {"fields":record}
    if related:
        payload["related"] = related
    if photo:
        path = Path(photo)
        if path.stat().st_size > 12*1024*1024:
            raise ValueError("单张包裹体照片不得超过 12 MiB。")
        raw = path.read_bytes()
        validate_photo(raw)
        payload["photo"] = base64.b64encode(raw).decode()
        payload["photo_name"] = path.name
        payload["photo_sha256"] = hashlib.sha256(raw).hexdigest()
    return json.dumps(payload,ensure_ascii=False).encode()


def observation(content):
    obj = json.loads(content)
    record = obj["fields"]
    warnings = []
    if (record["折射率下限"] or record["折射率上限"]) and not record["折射率测量条件"]:
        warnings.append("未记录折射率的测量条件，不推算双折射率。")
    if record["相对密度"] and not record["密度测法"]:
        warnings.append("相对密度测量方法未记录。")
    data = {"summary":"宝石观察记录 · "+(record["测点"] or "测点未知"), "warnings":warnings,
            "rows":[{"项目":k,"观察值":v} for k,v in record.items()]}
    if obj.get("related"):
        data["related"] = obj["related"]
        for entry in data["related"]:
            data["rows"].append({"项目": "关联原件", "观察值": f'{entry["name"]} · {entry["sha256"]}'})
    if obj.get("photo"):
        from PIL import Image, ImageOps
        with Image.open(io.BytesIO(base64.b64decode(obj["photo"]))) as image:
            image.thumbnail((1200,900))
            out = io.BytesIO()
            ImageOps.exif_transpose(image).convert("RGB").save(out,"JPEG",quality=90)
        data.update(photo_preview=base64.b64encode(out.getvalue()).decode(),
                    photo_sha256=obj["photo_sha256"])
        data["rows"].append({"项目":"包裹体照片","观察值":obj["photo_name"]})
    return {}, data


def absorbance(values, unit):
    if unit == "absorbance":
        return list(values)
    if unit not in ("fraction","percent"):
        raise ValueError("请确认吸光度、透过率比例或透过率百分数。")
    scale = 100 if unit == "percent" else 1
    out = []
    for index,v in enumerate(values,1):
        if not math.isfinite(v) or not 0 < v <= scale:
            raise ValueError(f"采样点 {index} 透过率须大于 0 且不超过 {scale}，请核对单位和参比。")
        out.append(-math.log10(v/scale))
    return out
