"""JASCO axes and signals shared by the workbench and the file converter."""
import math
import struct

from .errors import JwsError

IR = 0x10000100
RAMAN = 0x10000101
WAVELENGTH = 0x10000103
AXES = {IR: "WAVENUMBER", RAMAN: "RAMAN SHIFT", WAVELENGTH: "WAVELENGTH"}
KINDS = {IR: "ir", RAMAN: "raman", WAVELENGTH: "uvvis"}
SIGNALS = {0: "TRANSMITTANCE", 2: "REFLECTANCE", 3: "ABSORBANCE",
           8: "INTENSITY", 9: "INTENSITY", 10: "INTENSITY",
           4097: "CD", 8193: "HT VOLTAGE"}


def signal(axis, code):
    # A Raman CCD and a fluorescence instrument reuse the same mode number.
    if code == 14:
        return {RAMAN: "INTENSITY", WAVELENGTH: "FLUORESCENCE"}.get(axis, "")
    if code in (0, 2, 8, 9, 10) and axis not in (IR, WAVELENGTH):
        return ""
    return SIGNALS.get(code, "")


def exchange_axis(axis):
    return {RAMAN: ("RAMAN SPECTRUM", "1/CM"), IR: ("INFRARED SPECTRUM", "1/CM"),
            WAVELENGTH: ("UV/VIS SPECTRUM", "NM")}.get(axis, ("SPECTRUM", "?"))


def explicit_axis(blob, points, first, last):
    """An OLE X-Data stream is the actual acquisition grid, never a hint."""
    if points < 2 or len(blob) != 4 * points:
        raise JwsError("JWS 的 X-Data 长度与声明点数不一致。")
    xs = struct.unpack(f"<{points}f", blob)
    if not all(math.isfinite(x) for x in xs):
        raise JwsError("JWS 的 X-Data 含非有限坐标。")
    increasing = xs[-1] > xs[0]
    if any(a == b or (b > a) != increasing for a, b in zip(xs, xs[1:])):
        raise JwsError("JWS 的 X-Data 必须严格单调且无重复。")
    if (not math.isclose(xs[0], first, rel_tol=1e-6, abs_tol=1e-5)
            or not math.isclose(xs[-1], last, rel_tol=1e-6, abs_tol=1e-5)
            or (last > first) != increasing or last == first):
        raise JwsError("JWS 的 X-Data 与声明的起止坐标不符。")
    return xs

MODERN_MAGIC = b"L~S "
_DATA_OFFSET = 0x740
SUFFIXES = frozenset({".jws", ".jrs"})


class FormatError(JwsError, ValueError):
    def __init__(self, code, description):
        self.code = code
        super().__init__("JWS/JRS " + description)


def _field(blob, offset, size):
    # Read identifying fields only. Sample title, free text and serial stay in the original.
    raw = blob[offset:offset+size].split(b"\x00", 1)[0].strip(b" ")
    if any(b < 32 or b > 126 for b in raw):
        raise FormatError("format", "文件头不是支持的仪器格式。")
    return raw.decode("ascii")


def modern_header(blob, *, kind=None, max_points=150_000):
    """Validate a complete single-trace R2 record before unpacking any intensities."""
    if not blob.startswith(MODERN_MAGIC):
        raise FormatError("signature", "文件标识无效。")
    if len(blob) < _DATA_OFFSET:
        raise FormatError("length", "固定文件头被截断。")
    container, version = _field(blob, 8, 16), _field(blob, 32, 16)
    if container not in ("SPECMAN", "SPECIRM") or version != "R2.0.0":
        raise FormatError("format", "暂只支持 SPECMAN 或 SPECIRM 的 R2.0.0，请导出原厂文本。")
    model = _field(blob, 320, 32)
    n, x0, end, step, axis, mode = struct.unpack_from("<I3dII", blob, 132)
    expected = IR if model.startswith("FT/IR") else WAVELENGTH if model.startswith("V-") else None
    if axis != expected or (kind is not None and KINDS[axis] != kind):
        raise FormatError("axis", "仪器型号、轴代码与所选技术不一致。请核对红外或 UV–Vis–NIR。")
    if mode not in (0, 2, 3, 8, 9, 10):
        raise FormatError("signal", "暂未识别该信号代码，请按原厂软件的信号单位导出。")
    if not 3 <= n <= max_points:
        raise FormatError("count", "点数不在允许范围内。")
    if struct.unpack_from("<I", blob, 200)[0] != 4*n or len(blob) != _DATA_OFFSET + 4*n:
        raise FormatError("length", "强度数据长度与点数不符，可能有截断、额外区块或多谱数据。")
    last = x0 + (n-1) * step
    if (not all(map(math.isfinite, (x0, end, step, last))) or not step or (end-x0)*step <= 0
            or x0 + step == x0 or last - step == last
            or not math.isclose(last, end, rel_tol=1e-8, abs_tol=1e-7)
            or (axis == WAVELENGTH and min(x0, last) <= 0)):
        raise FormatError("grid", "起止坐标、步长或点数矛盾，请在仪器软件核对后导出逐点数据。")
    return dict(container=container, version=version, instrument=model, points=n,
                start=x0, end=last, step=step, derived_step=False, axis_code=axis,
                axis=AXES[axis], signals=[dict(channel=0, code=mode, signal=signal(axis, mode))])


def modern_values(blob, header):
    ys = list(struct.unpack_from(f"<{header['points']}f", blob, _DATA_OFFSET))
    if not all(map(math.isfinite, ys)):
        raise FormatError("finite", "信号包含非有限数值，不能作为连续谱分析。")
    return ys
