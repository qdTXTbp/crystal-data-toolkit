"""Read a bounded, non-executable summary of OPUS file logs.

Only the history block type (0,0,0,0,0,5) is eligible. Text, file references
and other arguments are never copied into metadata or method exports.
"""
import hashlib
import re

_TAG = 5 << 19
_MAX_BLOCKS = 8
_MAX_BYTES = 512 * 1024
_MAX_STEPS = 32
_MAX_LINES = 4096
_OPERATIONS = {
    "baseline": "Baseline", "baseline correction": "Baseline",
    "smooth": "Smooth", "smoothing": "Smooth",
    "abtr": "ABTR", "normalize": "Normalize", "normalization": "Normalize",
    "derivative": "Derivative", "straightline": "StraightLine",
    "基线校正": "Baseline", "平滑": "Smooth", "归一化": "Normalize", "导数": "Derivative",
}
_PARAMS = {"Baseline": {"BME": (1, 2), "BPO": range(10, 201), "BCO": (0, 1)},
           "Smooth": {"QSP": (5, 9, 13, 17, 21, 25)}}
_NOTICE = "OPUS 含文件级历史。记录顺序不代表当前谱块的处理链，请核对是否已扣底或平滑。"


def _step(line):
    if len(line)>2048:
        return None
    name, sep, rest = line.partition("(")
    op = _OPERATIONS.get(name.strip().casefold())
    if not op:
        return None
    if not sep:
        return dict(operation=op, parameters={})
    # Match a whole OPUS command, not words inside a user comment or path.
    command = re.fullmatch(r"\s*(?:\d{1,5}|\[[^\[\]{}]*\])\s*,\s*\{([^{}]*)\}\s*\)\s*;?", rest)
    if not command:
        return None
    args = command[1].strip()
    values = {}
    for pair in args.split(",") if args else ():
        field = re.fullmatch(r"([A-Za-z][A-Za-z0-9]{2})\s*=\s*([0-9]{1,3})", pair.strip())
        if not field:
            return None
        key, value = field[1].upper(), int(field[2])
        if key in values or value not in _PARAMS.get(op, {}).get(key, ()):
            return None
        values[key] = value
    return dict(operation=op, parameters=values)


def extract(raw, directory):
    logs = [(i, n*4, start) for i, (tag,n,start) in enumerate(directory)
            if tag & 0x3fffff == _TAG and tag & 0xffc00000 in (0, 0x40000000, 0x40400000)]
    if not logs:
        return None
    limited = len(logs)>_MAX_BLOCKS
    blocks, steps = [], []
    for i, size, start in logs[:_MAX_BLOCKS]:
        block = memoryview(raw)[start:start+size]
        entry = dict(id=f"b{i}", bytes=size, sha256=hashlib.sha256(block).hexdigest(),
                     encoding=None, skipped=0)
        blocks.append(entry)
        if size>_MAX_BYTES:
            limited = True
            continue
        payload = bytes(block)
        encoding = "utf-16" if payload.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
        try:
            text = payload.decode(encoding)
        except UnicodeError:
            limited = True
            continue
        entry["encoding"] = "UTF-16" if encoding=="utf-16" else "UTF-8"
        for number, part in enumerate(re.finditer(r"[^\0\r\n]+", text), 1):
            if number > _MAX_LINES or len(steps) >= _MAX_STEPS:
                limited = True
                break
            step = _step(part[0].strip())
            if step is None:
                entry["skipped"] += 1
            else:
                steps.append(dict(block=entry["id"], entry=number, **step))
    return dict(scope="file", block_count=len(logs), blocks=blocks, steps=steps, limited=limited)


def warnings(history):
    flags = [_NOTICE]
    if history["limited"] or any(b["skipped"] for b in history["blocks"]):
        flags.append("仅列出可识别的操作和受支持的数值参数，部分记录未展示。")
    return flags


def label(step):
    params = ", ".join(f"{k}={v}" for k,v in step["parameters"].items())
    return step["operation"] + (f" ({params})" if params else "")


def fields(history):
    section = "OPUS 文件历史"
    yield section, "日志块数", history["block_count"], ""
    yield section, "受读取上限或编码限制", int(history["limited"]), ""
    for b in history["blocks"]:
        yield section, b["id"]+" SHA-256", b["sha256"], ""
        yield section, b["id"]+" 略过条目", b["skipped"], ""
    for i, step in enumerate(history["steps"], 1):
        yield section, f"{i:02} · {step['block']} #{step['entry']}", label(step), ""
