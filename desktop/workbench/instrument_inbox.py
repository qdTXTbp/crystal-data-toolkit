"""Foreground instrument export folder. No driver calls and no background worker."""
from collections import OrderedDict
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
from threading import Lock
import time

from . import analysis, workflows, acquisition_receipts
from .store import name, now
from .method_fields import OPAQUE as _METHODS

_LIMIT = 32 * 1024 * 1024
_JCAMP = {".jdx", ".dx"}
_AUTO = analysis.jasco.SUFFIXES | {".spc"} | _JCAMP
_lock = Lock()
_seen = OrderedDict()
_STABLE = 2.0
_TTL = 120.0


def _special(info):
    return bool(getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _folder(value):
    if not isinstance(value, str) or not value:
        raise ValueError("请选择本地仪器导出目录。")
    folder = Path(value)
    if (not folder.is_absolute() or folder == folder.parent or folder.drive.startswith("\\\\")
            or ".." in folder.parts):
        raise ValueError("请使用本机专用子目录。")
    for part in (folder, *folder.parents):
        info = part.lstat()
        if not stat.S_ISDIR(info.st_mode) or _special(info):
            raise ValueError("仪器目录不能经过符号链接或目录联接。")
    return folder.resolve(strict=True)


def _stamp(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _read(path):
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or _special(before):
        raise ValueError("仅接收普通本地文件。")
    if not 0 < before.st_size <= _LIMIT:
        raise ValueError("等待非空文件，单件上限 32 MiB。")
    with path.open("rb") as stream:
        file = os.fstat(stream.fileno())
        if not os.path.samestat(before, file):
            raise ValueError("读取期间文件被替换。")
        raw = stream.read(_LIMIT + 1)
        if _stamp(os.fstat(stream.fileno())) != _stamp(file):
            raise ValueError("文件仍在写入。")
    if len(raw) != before.st_size or _stamp(path.lstat()) != _stamp(before):
        raise ValueError("文件仍在写入或被替换。")
    return raw, sha256(raw).hexdigest(), _stamp(before)


def _stable(key, fingerprint, *, consume=False):
    t = time.monotonic()
    with _lock:
        last = _seen.get(key)
        matching = last and last[0] == fingerprint and t - last[2] < _TTL
        since = last[1] if matching else t
        if consume:
            if not matching or t - since < _STABLE:
                raise ValueError("文件未稳定或扫描已过期，请重新扫描。")
            return True
        _seen[key] = (fingerprint, since, t)
        _seen.move_to_end(key)
        while len(_seen) > 4096:
            _seen.popitem(last=False)
        return t - since >= _STABLE


def _check_spc(raw, kind):
    return analysis.spc.check_kind(raw, kind)


def _explicit_axis(kind, axis):
    expected = {"nm", "nanometer", "nanometers", "nanometre", "nanometres"} if kind == "uvvis" else {
        "1/cm", "cm⁻¹", "cm-1", "cm^-1", "wavenumber", "wavenumbers"}
    if kind == "raman":
        expected.add("ramanshift(cm-1)")
    return "".join((axis or "").casefold().split()) in expected


def _jcamp_intake(raw, kind):
    from . import jcamp
    blocks = jcamp.preview(raw, kind)["blocks"]
    if not any(block["available"] for block in blocks):
        reason = next((b["reason"] for b in blocks if b.get("reason")), "")
        raise ValueError(reason or "没有与所选数据类型匹配的可用 JCAMP-DX 谱块。")
    return len(blocks), len(blocks) == 1 and _explicit_axis(kind, blocks[0]["axis"])


def _scan(db, project, folder, kind, profile=None, required=False):
    methods = {}
    items = []
    warnings = []
    with db.connect() as conn:
        known = {row[0] for row in conn.execute(
            "SELECT sha256 FROM assets WHERE project=? AND kind=?", (project, kind))}
        templates = [dict(row) for row in conn.execute(
            """SELECT id,title,version FROM workflow_templates WHERE json_extract(spec,'$.kind')=?
               ORDER BY rowid DESC""", (kind,))]
    total = 0
    with os.scandir(folder) as entries:
        for index, entry in enumerate(entries):
            if index >= 3000 or len(items) >= 500:
                raise ValueError("目录过大，请选择仅含本次导出的子目录（最多 500 个候选文件）。")
            if entry.name.startswith((".", "~")) or not entry.is_file(follow_symlinks=False):
                continue
            path = Path(entry.path)
            # A timeout may leave only the receipt. Keep that observation visible
            # without treating its declared filename as a path to open.
            orphan = False
            if entry.name.lower().endswith(acquisition_receipts._SUFFIX):
                leaf = entry.name[:-len(acquisition_receipts._SUFFIX)]
                if (not leaf or leaf.endswith((".", " ")) or leaf.startswith((".", "~"))
                        or os.path.lexists(folder / leaf)):
                    continue
                path = folder / leaf
                orphan = True
            suffix = path.suffix.lower()
            opus = analysis.opus.is_opus(suffix)
            if not opus and suffix not in analysis.TEXT | analysis.SPECTRUM | _METHODS:
                continue
            auto = suffix in _AUTO
            item = dict(name=path.name, path=str(path), size=0, stamp="", status="writing", reason="",
                        sha256="", text=suffix in analysis.TEXT, opus=opus, spc=suffix == ".spc",
                        jcamp=suffix in _JCAMP, auto=auto and suffix not in _JCAMP)
            items.append(item)
            key = (project, kind, path)
            try:
                info = entry.stat(follow_symlinks=False)
                if orphan or not info.st_size:
                    with _lock:
                        _seen.pop(key, None)
                    receipt, _, _, reason = acquisition_receipts.inspect(
                        db, project, kind, path, None, profile, required)
                    if receipt:
                        item["acquisition"] = receipt
                        if receipt["status"] not in ("running", "completed"):
                            item["status"] = "error"
                    item.update(reason=reason or "等待仪器写入。", auto=False)
                    continue
                item.update(size=info.st_size, stamp=str(info.st_mtime_ns))
                if suffix in _METHODS:
                    item.update(status="unsupported", reason="方法文件请在谱图的仪器方法记录中关联。")
                    continue
                total += min(info.st_size, _LIMIT)
                if total > 256 * 1024 * 1024:
                    raise ValueError("单轮扫描量超过 256 MiB，请分目录接收。")
                raw, digest, stamp = _read(path)
                receipt, _, receipt_stamp, reason = acquisition_receipts.inspect(
                    db, project, kind, path, digest, profile, required, methods)
                if receipt:
                    item["acquisition"] = receipt
                if reason:
                    with _lock:
                        _seen.pop(key, None)
                    if receipt and receipt["status"] != "running":
                        item["status"] = "error"
                    item.update(reason=reason, auto=False)
                    continue
                if suffix == ".spc":
                    count = _check_spc(raw, kind)
                    item["auto"] = auto = count == 1 and not raw[0] & 32 and not any(raw[252:257])
                elif suffix in _JCAMP:
                    count, auto = _jcamp_intake(raw, kind)
                    item.update(jcamp_count=count, auto=auto)
                item["sha256"] = digest
                if not _stable(key, (digest, stamp, receipt_stamp)):
                    item["reason"] = "等待连续两次扫描内容相同。"
                elif digest in known:
                    item.update(status="archived", reason="本项目已有相同原件。")
                    if item.get("jcamp_count", 0) > 1:
                        item["reason"] = "本项目已接收此原件，可手动选择其他 JCAMP-DX 谱块。"
                else:
                    item["status"] = "ready"
                    if not auto:
                        item["reason"] = "请手动核对谱块或数据列。"
            except (ValueError, OSError) as exc:
                with _lock:
                    _seen.pop(key, None)
                if total > 256 * 1024 * 1024:
                    raise ValueError("本目录扫描量超过 256 MiB，请分目录接收。") from exc
                item.update(status="error", reason=str(exc))
    items.sort(key=lambda item: item["name"].casefold())
    if not items:
        warnings.append("未找到支持的光谱文件。仅扫描当前层级，仪器采集和文件输出由原软件完成。")
    return dict(items=items, warnings=warnings, templates=templates)


def validate_intake(asset, metadata, source):
    if source["source_sha256"] != asset["sha256"]:
        raise ValueError("接收原件校验失败。")
    suffix = asset["suffix"]
    axis = metadata.get("source_axis", "")
    block = metadata.get("jcamp")
    if suffix in _JCAMP:
        axis = (block["axis"] if block else analysis.instrument_axis(asset)) or ""
    if axis:
        analysis.validate_axis(asset["kind"], axis, 1)
    if source["mode"] == "automatic":
        if suffix in analysis.jasco.SUFFIXES and metadata.get("jws", {}).get("axis") not in ("WAVELENGTH", "RAMAN SHIFT", "WAVENUMBER"):
            raise ValueError("JWS 轴代码未知，请手动核对后接收。")
        if suffix in _JCAMP:
            if block and (block["count"] != 1 or not block.get("available", True)):
                raise ValueError("JCAMP-DX 多谱原件需逐件确认谱块。")
            if not _explicit_axis(asset["kind"], axis):
                raise ValueError("JCAMP-DX 缺少明确的光谱横轴单位，请手动核对后接收。")


def _run(db, project, added, template):
    run = workflows.handle(db, dict(action="start", project=project, asset=added["id"], template=template))
    added["run"] = run["id"]
    nodes = run["flow"]["spec"]["nodes"]
    for _ in range(len(nodes)+1):
        state = run["state"]
        done = state["done"]
        if state.get("error"):
            added["workflow_error"] = state["error"]["message"]
            return "计算失败，请从工作流继续。"
        if (state.get("paused") or "color_review" in state or "peak_review" in state or "trend_review" in state
                or (done.get("quality", {}).get("warnings") and not state.get("reviewed"))):
            return "等待工作流复核。"
        if all(node["op"] in done for node in nodes):
            return "计算完成，输出请从工作流核对。"
        run = workflows.handle(db, dict(action="step", project=project, run=run["id"], revision=run["revision"]))
    return "等待继续。"


def _ingest(db, project, folder, kind, body, profile=None, required=False):
    leaf = name(body.get("name"), "文件名")
    if leaf in (".", "..") or any(c in leaf for c in "/\\:") or leaf != body.get("name"):
        raise ValueError("请从目录清单选择文件。")
    path = folder / leaf
    suffix = path.suffix.lower()
    is_opus = analysis.opus.is_opus(suffix)
    automatic = body.get("automatic", False)
    if type(automatic) is not bool or (automatic and suffix not in _AUTO):
        raise ValueError("该格式须逐件确认。")
    if not is_opus and suffix not in analysis.TEXT | analysis.SPECTRUM:
        raise ValueError("不是支持的光谱文件。")
    raw, digest, stamp = _read(path)
    if suffix == ".spc":
        count = _check_spc(raw, kind)
        if automatic and (count != 1 or raw[0] & 32 or any(raw[252:257])):
            raise ValueError("多子谱、自定义轴或已有处理标记的 SPC 需手动确认。")
    if body.get("sha256") != digest:
        raise ValueError("扫描后文件已变化，请重新核对。")
    receipt, receipt_text, receipt_stamp, reason = acquisition_receipts.inspect(
        db, project, kind, path, digest, profile, required)
    if reason:
        raise ValueError(reason)
    if (receipt or {}).get("sha256") != body.get("receipt_sha256"):
        raise ValueError("采集回执已变化或未复核，请重新扫描。")
    _stable((project, kind, path), (digest, stamp, receipt_stamp), consume=True)
    mapping = None
    if suffix in analysis.TEXT:
        mapping = body.get("mapping")
        if not isinstance(mapping, dict):
            raise ValueError("请先确认文本列映射。")
        from .large_spectrum import read
        if not read(raw, kind, mapping):
            curve = analysis.parse_curve(raw, mapping)
            analysis.validate_axis(kind, curve.header[curve.x], curve.x + 1)
    elif suffix == ".spc":
        mapping = analysis.spc.selection(raw, body.get("spc_selection"))
    elif suffix in _JCAMP:
        from . import jcamp
        if automatic:
            _, eligible = _jcamp_intake(raw, kind)
            if not eligible:
                raise ValueError("JCAMP-DX 多谱或横轴单位不明确，请手动确认谱块和单位。")
        mapping = jcamp.mapping_for(raw, body.get("jcamp_selection"))
    elif is_opus:
        mapping = analysis.opus.mapping_for(body)
    conditions = body.get("conditions") or {}
    if not isinstance(conditions, dict):
        raise ValueError("测量条件格式错误。")
    if body.get("instrument") and not conditions.get("instrument"):
        conditions = dict(conditions, instrument=body["instrument"])
    template = body.get("template")
    if template:
        with db.connect() as conn:
            flow = workflows.spec_for(conn, template)
            if flow["spec"]["kind"] != kind:
                raise ValueError("工作流与光谱类型不同。")
    source = dict(mode="automatic" if automatic else "reviewed", filename=leaf,
                  source_sha256=digest, received=now(), template=template)
    if receipt:
        source["acquisition"] = receipt
    if profile:
        if (conditions.get("instrument") not in (None, "", profile["label"])
                or body.get("instrument") not in (None, "", profile["label"])):
            raise ValueError("仪器名称与所选档案冲突，请核对。")
        conditions = dict(conditions, instrument=profile["label"])
        source["profile"] = profile
    added = db.import_file(project, leaf, kind, raw, mapping, conditions or None,
                           instrument_source=source, receipt_text=receipt_text)
    if template and not added["reused"]:
        try:
            added["workflow_status"] = _run(db, project, added, template)
        except (OSError, LookupError, ValueError, ArithmeticError, RuntimeError) as exc:
            added["workflow_error"] = str(exc)
    return added


def handle(db, body):
    project, kind = body.get("project"), body.get("kind")
    if kind not in ("raman", "ir", "uvvis"):
        raise ValueError("请选择拉曼、红外或 UV–Vis–NIR。")
    with db.connect() as conn:
        db.require(conn.execute("SELECT id FROM projects WHERE id=?", (project,)).fetchone(), "项目")
    folder = _folder(body.get("folder"))
    required = body.get("require_receipt", False)
    if type(required) is not bool:
        raise ValueError("请明确是否只接收带完成回执的光谱。")
    profile = None
    if "profile" in body:
        from .instrument_profiles import reference
        profile = reference(kind, body["profile"])
    if required and not profile:
        raise ValueError("只接收完成回执时须选择已启用的仪器档案。")
    if body.get("action") == "scan":
        return _scan(db, project, folder, kind, profile, required)
    if body.get("action") == "import":
        return _ingest(db, project, folder, kind, body, profile, required)
    raise ValueError("请选择扫描或接收。")
