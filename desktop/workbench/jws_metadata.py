"""Strict intake checks for new samples. Legacy Spectrum remains the data reader."""
import math
import struct

import jws2csv as legacy


def inspect(content, kind, max_channels, max_points):
    try:
        file = legacy.CompoundFile(content)
        streams = {}
        for entry in file.children(file.root):
            if entry.obj_type == 2 and entry.name in ("DataInfo", "Y-Data"):
                if entry.name in streams:
                    raise ValueError("JWS 含重复的数据流，请从原软件分谱导出。")
                streams[entry.name] = entry
        info = file.read_stream(streams["DataInfo"])
        size = streams["Y-Data"].size
        count, points, start, end, step, x_code = struct.unpack_from("<I4xI3dI", info, 12)
        if not 1 <= count <= max_channels or not 3 <= points <= max_points:
            raise ValueError("JWS 声明的通道数或采样点数超出范围。")
        if size != points * count * 4 or len(file.read_stream(streams["Y-Data"])) != size:
            raise ValueError("JWS 通道数、点数与 Y-Data 长度不一致，请检查原件或分通道导出。")
    except (legacy.JwsError, KeyError, IndexError, struct.error, OverflowError, RecursionError) as exc:
        raise ValueError("JWS 缺少完整的 DataInfo 或 Y-Data 数据流。") from exc
    axis = legacy._DATA_TYPES.get(x_code, "")
    if axis == "WAVELENGTH" and kind != "uvvis":
        raise ValueError("JWS 声明波长轴。请核对波长单位并选择 UV–Vis–NIR。")
    if not all(map(math.isfinite, (start, end))) or start == end:
        raise ValueError("JWS 坐标端点无效。")
    derived = not math.isfinite(step) or step == 0
    spacing = (end - start) / (points - 1) if derived else step
    if not math.isclose(start + (points - 1) * spacing, end, rel_tol=1e-6, abs_tol=1e-7):
        raise ValueError("JWS 声明的步长与起止坐标不一致，请核对扫描方向和原始点数。")
    signals = []
    for index in range(count):
        # Only the first three type codes have known offsets in this layout.
        code = (struct.unpack_from("<I", info, 52 + 4 * index)[0]
                if index < 3 and len(info) >= 56 + 4 * index else None)
        signals.append(dict(channel=index, code=code, signal=legacy._DATA_TYPES.get(code, "")))
    return dict(points=points, start=start, end=end, step=spacing, derived_step=derived,
                axis_code=x_code, axis=axis, signals=signals)


def channel_types(meta):
    header = meta.get("jws")
    if header:
        return [header["axis_code"], *[s["code"] for s in header["signals"]]]
    return None
