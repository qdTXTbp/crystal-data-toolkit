"""Bounded JCAMP-DX data records. Independent of the GUI and project database."""
import io
import math
import re
from dataclasses import dataclass, field

_NAMES = {"DATATYPE": "DATA TYPE", "DATACLASS": "DATA CLASS", "JCAMPDX": "JCAMP-DX",
          "PEAKTABLE": "PEAK TABLE", "BLOCKID": "BLOCK ID", "SAMPLEDESCRIPTION": "SAMPLE DESCRIPTION",
          "SPECTROMETER/DATASYSTEM": "SPECTROMETER/DATA SYSTEM", "INSTRUMENTPARAMETERS": "INSTRUMENT PARAMETERS",
          "SAMPLINGPROCEDURE": "SAMPLING PROCEDURE", "DATAPROCESSING": "DATA PROCESSING"}
_UNIT = {"XUNITS", "YUNITS"}
_TABLES = {"XYPOINTS", "PEAK TABLE", "XYDATA", "XY..XY", "X++", "Y++"}
_LIMIT = 1024
_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?")
_LEADING = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-][0-9]+)?")
_PSEUDO = re.compile(r"[@%A-Za-z][0-9]*")
_SQZ = "@ABCDEFGHIabcdefghi"
_DIF = "%JKLMNOPQRjklmnopqr"
_DUP = "STUVWXYZs"


@dataclass
class Block:
    headers: dict = field(default_factory=dict)
    lines: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    table: str = ""
    descriptor: str = ""
    children: int = 0
    link: bool = False

    def add(self, key, value):
        if key in _UNIT:
            if value.startswith("<") and value.endswith(">"):
                value = value[1:-1].strip()
            if value.casefold() in ("", "?", "n/a", "unknown"):
                return
        if key in _TABLES:
            if self.table:
                self.errors.append("同一谱块含多张数据表，请分别导出。")
            self.table, self.descriptor = key, re.sub(r"\s+", "", value.upper())
            return
        if key in ("NTUPLES", "PAGE", "DATATABLE", "PEAKASSIGNMENTS", "PEAKTABLES"):
            self.errors.append("暂不支持多维、分页面或带归属的数据表。")
        if (key in self.headers and key in _UNIT | {"FIRSTX", "LASTX", "FIRSTY", "NPOINTS",
                "XFACTOR", "YFACTOR", "DELTAX", "DATA TYPE", "BLOCKS", "XINCREMENT"}
                and self.headers[key].casefold() != value.casefold()):
            self.errors.append(f"JCAMP-DX 的 {key} 声明不一致。")
        if len(self.headers) > 4096:
            raise ValueError("单个谱块的标签过多。")
        if key == "DATA TYPE" and value.upper() == "LINK":
            self.link = True
        self.headers.setdefault(key, value)


def blocks(text):
    """Flatten LINK containers in file order without inheriting units from adjacent spectra."""
    if "\0" in text:
        raise ValueError("JCAMP-DX 须为文本格式。")
    stack, spectra = [], []
    active = False
    total = 0

    def close():
        node = stack.pop()
        if node.link:
            count = node.headers.get("BLOCKS", "")
            if (node.errors or node.table or not node.children or not re.fullmatch(r"[0-9]{1,6}", count)
                    or int(count) != node.children):
                raise ValueError("JCAMP LINK 声明块数与实际子块不符，或包含混合数据。")
        else:
            if node.children or "BLOCKS" in node.headers:
                raise ValueError("JCAMP-DX 复合文件缺少 LINK 声明。")
            spectra.append(node)

    for i, raw in enumerate(io.StringIO(text.removeprefix("\ufeff"), newline=None), 1):
        if i > 1500000 or len(raw) > 2000000:
            raise ValueError("JCAMP-DX 文本超过行数或单行长度上限。")
        line = raw.partition("$$")[0].strip()
        if not line:
            continue
        if not line.startswith("##"):
            if active:
                stack[-1].lines.append((i, line))
            elif not stack:
                raise ValueError(f"第 {i} 行不属于任何 JCAMP-DX 谱块。")
            continue
        token, _, value = line[2:].partition("=")
        key = re.sub(r"[ \t_-]+", "", token).upper()
        if key.startswith(("X++(", "Y++(")):
            value, key = key, key[:3]
        key = _NAMES.get(key, key)
        value = value.strip()
        if key == "END":
            if not stack:
                raise ValueError("JCAMP-DX 出现多余的 END。")
            close()
            active = False
            continue
        if not stack or key == "TITLE":
            if stack:
                if not stack[-1].link:
                    raise ValueError("新谱块前缺少 END 或 LINK 声明。")
                stack[-1].children += 1
            elif spectra and key != "TITLE":
                raise ValueError("END 之后缺少下一个谱块的 TITLE。")
            total += 1
            if total > _LIMIT or len(stack) >= 16:
                raise ValueError("JCAMP-DX 谱块数量或嵌套层级超限。")
            stack.append(Block())
        if len(key) > 256 or len(value) > 65536:
            raise ValueError(f"第 {i} 行标签或内容过长。")
        stack[-1].add(key, value)
        active = key in _TABLES
    if stack:
        if total > 1 or stack[0].link:
            raise ValueError("JCAMP-DX 复合文件没有完整闭合，请检查 END。")
        stack[0].warnings.append("单谱未写 END，已按文件末尾结束。")
        close()
    if not spectra:
        raise ValueError("没有可读取的 JCAMP-DX 光谱。")
    return spectra


def _float(text):
    if len(text) > 80 or not _NUMBER.fullmatch(text):
        raise ValueError("需要有效数值。")
    v = float(text)
    if not math.isfinite(v):
        raise ValueError("遇到非有限数值。")
    return v


def _tokens(line, modes, *, checkpoint=False, anchor=None):
    """Stream AFFN/PAC and ASDF. A pseudo-digit replaces the sign and leading digit."""
    pos = 0
    while pos < len(line):
        c = line[pos]
        if c in " \t,;":
            pos += 1
            continue
        if c == "?":
            raise ValueError("读数缺失或超量程，请核对原谱后导出完整区段。")
        if c in _SQZ + _DIF + _DUP:
            match = _PSEUDO.match(line, pos)
            if match.end()-pos > 18:
                raise ValueError("压缩数字过长。")
            tail = line[pos+1:match.end()]
            if c in _DUP:
                modes.add("DUP")
                yield "repeat", int(str(_DUP.index(c)+1)+tail)
            else:
                difference = c in _DIF
                index = (_DIF if difference else _SQZ).index(c)
                value = int(str(index if index < 10 else index-9)+tail)
                modes.add("DIF" if difference else "SQZ")
                yield "delta" if difference else "value", -value if index >= 10 else value
        else:
            match = _NUMBER.match(line, pos)
            if checkpoint and match:
                # In a compact row E/e can be a SQZ digit rather than an exponent.
                short = _LEADING.match(line, pos)
                if short.end() < match.end() and (
                        match.end() == len(line) or
                        (anchor is not None and abs(_float(short.group())-anchor) <
                         abs(float(match.group())-anchor))):
                    match = short
            if not match or pos and c not in "+-" and line[pos-1] not in " \t,;":
                raise ValueError("无法识别的数据字符或缺失读数。")
            if pos and c in "+-" and line[pos-1] not in " \t,;":
                modes.add("PAC")
            yield "value", _float(match.group())
        checkpoint = False
        pos = match.end()


def _ordinates(tokens, limit):
    last = previous = None
    for op, v in tokens:
        if op == "repeat":
            if previous is None or v < 2:
                raise ValueError("DUP 缺少前值或计数无效。")
            count = v-1
            op, v = previous
            previous = None
        else:
            count = 1
            previous = (op, v)
        if count > limit:
            raise ValueError("解压后点数超过声明值或单谱上限。")
        limit -= count
        if op == "delta" and last is None:
            raise ValueError("每行首个强度必须是绝对值。")
        for _ in range(count):
            last = last + v if op == "delta" else v
            yield last, op == "delta"


def decode(node, limit):
    """Return physical coordinates in native direction. FIRSTX and DELTAX are already physical."""
    if node.errors:
        raise ValueError(node.errors[0])
    meta = node.headers
    if not node.table or not node.lines:
        raise ValueError("谱块中没有支持的一维数据表。")
    def header(k, default=None):
        if k not in meta:
            return default
        try:
            return _float(meta[k])
        except ValueError as exc:
            raise ValueError(f"JCAMP-DX 的 {k} 无效。") from exc

    xf, yf = header("XFACTOR", 1.), header("YFACTOR", 1.)
    n = header("NPOINTS")
    if not xf or not yf or n is not None and (not n.is_integer() or not 2 <= n <= limit):
        raise ValueError(f"比例因子不能为零，NPOINTS 应在 2–{limit} 内。")
    cap = int(n) if n else limit
    lo, hi, fy = header("FIRSTX"), header("LASTX"), header("FIRSTY")
    step = header("DELTAX", header("XINCREMENT"))
    pairs = node.table in ("XYPOINTS", "PEAK TABLE", "XY..XY")
    implicit = node.table in ("X++", "Y++")
    if node.table == "XYDATA":
        if node.descriptor in ("(XY..XY)", "XY..XY"):
            pairs = True
        elif node.descriptor not in ("(X++(Y..Y))", "X++(Y..Y)"):
            raise ValueError("仅支持 XYDATA=(X++(Y..Y)) 或逐点 XY 数据。")
    if node.table == "XYPOINTS" and node.descriptor not in ("", "(XY..XY)", "XY..XY"):
        raise ValueError("不支持此 XYPOINTS 数据布局。")
    if not pairs:
        if lo is not None and hi is not None and n:
            expected = (hi-lo)/(n-1)
            if step is not None and not math.isclose(step, expected, rel_tol=5e-4, abs_tol=1e-12):
                raise ValueError("DELTAX 与首末坐标、声明点数不符。")
            step = expected
        if not step or not math.isfinite(step) or implicit and lo is None:
            raise ValueError("缺少有效起点或有向步长，无法恢复等间距横轴。")
    xs, ys, modes = [], [], set()
    warnings = list(node.warnings)
    need_check = False
    last_raw = None
    for line_no, line in node.lines:
        try:
            anchor = None
            if not (pairs or implicit) and lo is not None:
                anchor = (lo + (len(ys)-int(need_check))*step)/xf
            tokens = _tokens(line, modes, checkpoint=not (pairs or implicit), anchor=anchor)
            if pairs:
                previous = None
                for op, value in tokens:
                    if op != "value":
                        raise ValueError("逐点 XY 数据不接受差分或重复码。")
                    if previous is None:
                        previous = value
                    else:
                        if len(xs) >= cap:
                            raise ValueError("逐点数据超过声明点数或上限。")
                        xs.append(previous*xf)
                        ys.append(value*yf)
                        previous = None
                if previous is not None:
                    raise ValueError("横坐标缺少对应强度。")
                continue
            if not implicit:
                first = next(tokens, None)
                if not first or first[0] != "value" or line[0] not in "0123456789+-.":
                    raise ValueError("缺少行首横坐标。")
                start = first[1]*xf
                if lo is None:
                    lo = start
                expected = lo + (len(ys)-int(need_check))*step
                if not math.isclose(start, expected, rel_tol=0, abs_tol=abs(step)*.25):
                    raise ValueError("行首 X 校验失败，可能有漏点、重复行或异常步长。")
            values = _ordinates(tokens, cap-len(ys)+int(need_check))
            first_y = next(values, None)
            if first_y is None:
                raise ValueError("数据行缺少强度。")
            if need_check:
                if first_y[0] != last_raw:
                    raise ValueError("DIF 跨行强度校验失败。")
                need_check = False
            else:
                last_raw = first_y[0]
                ys.append(last_raw*yf)
            for last_raw, is_delta in values:
                ys.append(last_raw*yf)
                need_check = is_delta and not implicit
        except ValueError as exc:
            raise ValueError(f"第 {line_no} 行 · {exc}") from exc
    if len(ys) < 2 or n and len(ys) != n:
        raise ValueError(f"实存 {len(ys)} 点，与声明点数或最少点数不符。")
    if not pairs:
        xs = [lo + j*step for j in range(len(ys))]
        if hi is not None and n:
            xs[-1] = hi
    if need_check:
        if n is None:
            raise ValueError("DIF 缺少末尾校验行且未声明点数。")
        warnings.append("DIF 未提供末尾独立校验行，已按 NPOINTS 核对点数。")
    if not all(math.isfinite(x) and math.isfinite(y) for x, y in zip(xs, ys)):
        raise ValueError("解码后存在非有限坐标或强度。")
    for key, declared, value in (("FIRSTX", lo, xs[0]), ("LASTX", hi, xs[-1])):
        if declared is not None and not math.isclose(declared, value, rel_tol=1e-8,
                abs_tol=abs(xf)*.500001 if pairs and xf != 1 else abs(step or 0)*.001):
            raise ValueError(f"{key} 与恢复的横坐标不符。")
    if fy is not None and not math.isclose(fy, ys[0], rel_tol=1e-6, abs_tol=abs(yf)*.500001):
        raise ValueError("FIRSTY 与恢复的首点强度不符。")
    mode = "/".join(s for s in ("PAC", "SQZ", "DIF", "DUP") if s in modes) or "AFFN"
    if implicit:
        mode = "legacy · " + mode
    return xs, ys, mode, warnings


def single(text):
    spectra = blocks(text)
    if len(spectra) != 1:
        raise ValueError("JCAMP-DX 含多个谱块，请在项目中选择一个谱块。")
    xs, ys, _, _ = decode(spectra[0], 2_000_000)
    return xs, ys, spectra[0].headers


def encode(xs, ys, *, title, dtype, xunits, yunits, meta=None, per_line=5):
    """Write uncompressed data without integer rounding or truncating unequal columns."""
    if len(xs) != len(ys) or len(xs) < 2:
        raise ValueError("JCAMP-DX 需要至少两个坐标，且坐标与强度点数必须一致。")
    xs, ys = list(map(float, xs)), list(map(float, ys))
    n = len(xs)
    if any(not math.isfinite(x) or not math.isfinite(y) for x, y in zip(xs, ys)):
        raise ValueError("JCAMP-DX 不输出缺失或非有限数值。")
    positive = xs[0] < xs[-1]
    if any(a == b or (a < b) != positive for a, b in zip(xs, xs[1:])):
        raise ValueError("JCAMP-DX 连续谱的横轴必须严格单调。")
    step = (xs[-1]-xs[0])/(n-1)
    even = step and math.isfinite(step) and all(
        math.isclose(x, xs[0]+i*step, abs_tol=math.ulp(x)*4, rel_tol=0) for i, x in enumerate(xs))

    def label(value):
        return " ".join(str(value or "?").replace("$$", " ").replace("##", " ").split())[:60] or "?"

    lines = ["##TITLE="+label(title), "##JCAMP-DX=5.01", "##DATA TYPE="+label(dtype),
             "##ORIGIN=Crystal Data Toolkit", "##OWNER=?"]
    for key in ("RRUFFID", "MINERAL", "WAVELENGTH", "SAMPLE"):
        if meta and meta.get(key):
            lines.append("##"+key+"="+label(meta[key]))
    lines.extend(["##XUNITS="+label(xunits), "##YUNITS="+label(yunits), "##XFACTOR=1", "##YFACTOR=1",
                  f"##FIRSTX={xs[0]!r}", f"##LASTX={xs[-1]!r}", f"##NPOINTS={n}", f"##FIRSTY={ys[0]!r}"])
    if even:
        lines.extend([f"##DELTAX={step!r}", "##XYDATA=(X++(Y..Y))"])
    else:
        lines.append("##XYPOINTS=(XY..XY)")
    line, count = "", 0
    width = max(1, int(per_line))
    for x, y in zip(xs, ys):
        entry = repr(y) if even else f"{x!r},{y!r}"
        if line and (count == width or len(line)+len(entry)+1 > 76):
            lines.append(line)
            line, count = "", 0
        if not line and even:
            line = repr(x)
        line = line+" "+entry if line else entry
        count += 1
    lines.extend([line, "##END="])
    return "\n".join(lines)+"\n"
