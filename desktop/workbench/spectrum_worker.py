"""Private binary pipe. No database, file names, output paths or HTTP in this process."""
import hashlib
import io
import json
import sys

MAX_HEADER = 8 << 20
MAX_SOURCE = 32 << 20
MAX_BLOCK = 8 << 20
MAX_OUTPUT = 256 << 20


class _CsvPipe:
    """Each writelines call is already bounded to 8,192 source measurements."""
    def __init__(self, sink):
        self.sink = sink
        self.digest = hashlib.sha256()
        self.size = 0

    def send(self, data):
        self.size += len(data)
        if self.size > MAX_OUTPUT:
            raise ValueError("导出超过大谱图区间容量。")
        self.digest.update(data)
        for pos in range(0, len(data), MAX_BLOCK):
            block = data[pos:pos+MAX_BLOCK]
            self.sink.write(b"+" + len(block).to_bytes(4, "big") + block)

    def write(self, text):
        self.send(text.encode("utf-8-sig" if not self.size else "utf-8"))

    def writelines(self, lines):
        self.write("".join(lines))


def compute(request, content, stream):
    from . import analysis, large_spectrum as large

    action, kind, suffix = request["action"], request["kind"], request["suffix"]
    if (kind not in analysis.AXIS or suffix not in analysis.TEXT or
            hashlib.sha256(content).hexdigest() != request["sha256"]):
        raise ValueError("谱图来源或完整性校验失败。")
    if action == "workspace":
        from .spectrum_workspace_engine import run
        stream.send(run(kind, content, request["options"]))
        return {"operation": request["options"]["operation"]}
    mapping = request.get("mapping")
    if action == "check":
        return large.check_text("spectrum" + suffix, kind, content, mapping)
    asset = dict(content=content, mapping=mapping, kind=kind, suffix=suffix, sha256=request["sha256"])
    if action == "import":
        if large.read(content, kind, mapping) is None:
            curve = analysis.parse_curve(content, mapping)
            analysis.validate_axis(kind, curve.header[curve.x], curve.x+1)
        return analysis.inspect(asset)
    spectrum, options = large.prepare(asset, dict(request["options"], action=action))
    if spectrum is None:
        return options
    params, data = large.calculate(asset, options)
    result = dict(params=params, data=data)
    if action == "derive":
        text = io.StringIO()
        large.stream_csv(text, spectrum, params)
        raw = text.getvalue().encode("utf-8-sig")
        result["metadata"] = analysis.inspect(dict(kind=kind, suffix=".csv", content=raw))
        stream.send(raw)
    else:
        large.stream_csv(stream, spectrum, params)
    return result


def main():
    source, sink = sys.stdin.buffer, sys.stdout.buffer
    while line := source.readline(MAX_HEADER + 1):
        if not line.endswith(b"\n") or len(line) > MAX_HEADER:
            return 2
        request = json.loads(line)
        size = request["size"]
        if type(size) is not int or not 0 < size <= MAX_SOURCE:
            return 2
        content = source.read(size)
        if len(content) != size:
            return 2
        stream = _CsvPipe(sink)
        try:
            result = compute(request, content, stream)
            response = dict(result=result, digest=stream.digest.hexdigest(), size=stream.size,
                            sha256=request["sha256"], token=request["token"])
            payload = json.dumps(response, ensure_ascii=False, allow_nan=False).encode()
            if len(payload) >= MAX_HEADER:
                raise ValueError("预览结果超出传输容量。")
        except (ValueError, LookupError) as exc:
            payload = json.dumps({"error": str(exc)[:500]}).encode()
        except Exception:
            payload = b'{"error":"Invalid spectrum request."}'
        sink.write(b"=" + payload + b"\n")
        sink.flush()
        del content, request, payload
    return 0
