"""One GSAS CW CONST bank of fixed-width STD counts and contribution numbers."""
from decimal import Decimal
import re

SUFFIXES = {".gsa", ".gsas", ".raw"}
_NUMBER = re.compile(r"[0-9]{1,8}(?:\.[0-9]{1,10})?")


def header(line):
    from .analysis import MAX_POINTS
    fields = line.split()
    if (len(line) > 160 or len(fields) not in (9, 10) or fields[0] != "BANK"
            or fields[4] != "CONST" or fields[9:] not in ([], ["STD"])
            or not all(re.fullmatch("[0-9]{1,9}", s) for s in fields[1:4])
            or not all(_NUMBER.fullmatch(s) for s in fields[5:9])):
        raise ValueError("需要单 BANK、CONST、STD 定宽计数，不支持厂商二进制 RAW、TOF 或其他格式。")
    bank, count, records = map(int, fields[1:4])
    if bank < 1 or not 3 <= count <= MAX_POINTS or records != (count + 9) // 10:
        raise ValueError("GSAS 的 BANK 编号、点数或每行 10 点的记录数不符。")
    start, step, c, d = map(Decimal, fields[5:9])
    if c or d or start <= 0 or step <= 0 or start + step * (count - 1) >= 18000:
        raise ValueError("GSAS CONST 起点和步长须为正，末角小于 180°，末两项须为零。")
    return count, records, start / 100, step / 100


def decode(asset, curve=None):
    if asset["kind"] != "xrd" or curve is not None or asset.get("mapping") is not None:
        raise ValueError("单 BANK GSAS STD 仅按粉末 XRD 原件读取，无需映射列。")
    raw = asset["content"]
    if len(raw) > 2 * 1024 * 1024 or re.search(rb"[^\x20-\x7e\r\n]", raw):
        raise ValueError("只接受 GSAS STD 定宽 ASCII 文本，不支持厂商二进制 RAW。")
    lines = raw.decode("ascii").rstrip("\r\n").splitlines()
    if len(lines) < 3 or not 1 <= len(lines[0]) <= 160:
        raise ValueError("需要 GSAS 标题、单个 BANK 和完整计数记录。")
    count, records, start, step = header(lines[1])
    if len(lines) != records + 2:
        raise ValueError("GSAS 记录数不符。请检查是否缺行或包含多个 BANK。")
    ys, contributions = [], []
    for line_no, line in enumerate(lines[2:], 3):
        n = min(10, count - len(ys))
        if not n * 8 <= len(line) <= 80:
            raise ValueError(f"GSAS 第 {line_no} 行宽度不正确。每点需占 8 列。")
        for i in range(n):
            item = line[8*i:8*i+8]
            if (not re.fullmatch(r" *[0-9]+", item[:2]) or int(item[:2]) <= 0
                    or not re.fullmatch(r" *[0-9]+", item[2:])):
                raise ValueError(f"GSAS 第 {line_no} 行第 {i+1} 点需为正整数贡献数和非负整数计数。")
            contributions.append(int(item[:2]))
            ys.append(int(item[2:]))
        # Accept empty positions or explicit (0, 0) padding only after Nch.
        tail = line[n*8:].ljust((10-n)*8)
        for i in range(0, len(tail), 8):
            cell = tail[i:i+8]
            if cell.strip() and (cell[:2].strip() != "0" or cell[2:].strip() != "0"):
                raise ValueError("GSAS 声明的点数之后仍有数据。")
    return [float(start + i*step) for i in range(count)], ys, contributions


def read(asset, curve=None):
    xs, ys, _ = decode(asset, curve)
    return "2θ (°)", xs, [("counts", ys)]
