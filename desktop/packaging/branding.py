"""Compare source and Windows icon pixels without executing a candidate.

Run this file directly for source-only checks. verify_candidate.py calls
verify_icons(app, setup) for the unpacked payload and installation program.
"""
import base64
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
from struct import Struct

import pefile
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SIZES = (16, 24, 32, 48, 64, 128, 256)
HEADER = Struct("<HHH")
GROUP_ENTRY = Struct("<BBBBHHIH")
ICO_ENTRY = Struct("<BBBBHHII")


def pixels(actual, expected, label):
    if actual.size != expected.size or actual.convert("RGBA").tobytes() != expected.tobytes():
        raise ValueError(f"{label} 与 assets/logo.png 派生图像不一致，目标尺寸 {expected.width} px")


def png(source, expected, label):
    with Image.open(source, formats=["PNG"]) as image:
        pixels(image, expected, label)


def ico(source, frames, label):
    with Image.open(source, formats=["ICO"]) as image:
        if (image.ico.nb_items != len(frames)
                or image.ico.sizes() != {(size, size) for size in frames}):
            raise ValueError(f"{label} 图标尺寸缺失、重复或多余。")
        for size, expected in frames.items():
            pixels(image.ico.getimage((size, size)), expected, label)


def check_assets(folder, logo, frames):
    png(folder / "assets/logo.png", logo, "logo.png")
    for name, size in (("assets/icon.png", 512), ("webui/assets/icon.png", 128)):
        png(folder / name, logo.resize((size, size), Image.Resampling.LANCZOS), name)
    embedded = (folder / "assets/icon_64.b64").read_text(encoding="ascii").strip()
    png(BytesIO(base64.b64decode(embedded, validate=True)),
        logo.resize((64, 64), Image.Resampling.LANCZOS), "icon_64.b64")
    ico(folder / "assets/icon.ico", frames, "icon.ico")
    return embedded


def verify_sources():
    source = ROOT / "assets/logo.png"
    with Image.open(source, formats=["PNG"]) as image:
        logo = image.convert("RGBA")
    if logo.width != logo.height or logo.width < 512 or logo.getextrema()[3] != (0, 255):
        raise ValueError("母版应为带透明底的方形徽章。")
    # make_icon.py resamples ICO frames from the 256 px image, while its PNG
    # files (including the separate 64 px classic icon) use the full original.
    large = logo.resize((256, 256), Image.Resampling.LANCZOS)
    frames = {n: large.resize((n, n), Image.Resampling.LANCZOS) for n in SIZES}
    embedded = check_assets(ROOT, logo, frames)
    classic = (ROOT / "jws2csv.py").read_text(encoding="utf8")
    match = re.search(r'^_APP_ICON_B64\s*=\s*\(([^)]+)\)', classic, re.M)
    if not match or ''.join(re.findall(r'"([A-Za-z0-9+/=]+)"', match[1])) != embedded:
        raise ValueError("经典窗口内嵌图标未同步。")
    png(ROOT / "flutter_ui/assets/logo.png", logo.resize((512, 512), Image.Resampling.LANCZOS),
        "Flutter logo")
    ico(ROOT / "flutter_ui/windows/runner/resources/app_icon.ico", frames, "app_icon.ico")
    print("PASS source icons", logo.size, sha256(source.read_bytes()).hexdigest(), flush=True)
    return logo, frames


def group_ico(group, read_icon):
    """Rebuild an ICO directory using only RT_ICON IDs from one RT_GROUP_ICON.

    A DIB icon uses doubled height and a separate mask. Pillow's ICO decoder
    handles the mask and 32-bit alpha as well as compressed PNG frames.
    """
    if len(group) < HEADER.size:
        raise ValueError("主图标组头缺失。")
    reserved, kind, count = HEADER.unpack_from(group)
    if (reserved != 0 or kind != 1 or count != len(SIZES)
            or len(group) != HEADER.size + count * GROUP_ENTRY.size):
        raise ValueError(f"主图标组格式或帧数异常，实际 {count} 帧。")
    directory = bytearray(group[:HEADER.size])
    data = bytearray()
    start = HEADER.size + count * ICO_ENTRY.size
    for descriptor in GROUP_ENTRY.iter_unpack(group[HEADER.size:]):
        *fields, size, identifier = descriptor
        payload = read_icon(identifier)
        if not size or len(payload) != size:
            raise ValueError(f"图标资源 {identifier} 长度错误。")
        directory.extend(ICO_ENTRY.pack(*fields, size, start + len(data)))
        data.extend(payload)
    return BytesIO(directory + data)


def verify_pe_icon(path, frames, group_id=None):
    """Check the actual primary group, never search unrelated icons for a match."""
    with pefile.PE(str(path), fast_load=True) as pe:
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
        root = getattr(pe, "DIRECTORY_ENTRY_RESOURCE", None)
        types = {entry.id: entry.directory.entries for entry in root.entries} if root else {}
        groups = types.get(pefile.RESOURCE_TYPE["RT_GROUP_ICON"], [])
        icons = {entry.id: entry.directory.entries for entry in types.get(pefile.RESOURCE_TYPE["RT_ICON"], [])}
        # Flutter and PyInstaller assign numeric IDs. Inno also embeds auxiliary
        # icons. Its default named group is MAINICON, otherwise use shell index 0.
        if group_id is None:
            primary = next((e for e in groups if str(e.name).upper() == "MAINICON"),
                           groups[0] if groups else None)
        else:
            primary = next((e for e in groups if e.id == group_id), None)
        if not primary or not primary.directory.entries:
            raise ValueError(f"{path.name} 缺少主图标组。")

        def read(entry):
            desc = entry.data.struct
            return pe.get_data(desc.OffsetToData, desc.Size)

        def frame(identifier):
            choices = icons.get(identifier, [])
            for language in (variant.id, 0):
                selected = next((e for e in choices if e.id == language), None)
                if selected is not None:
                    return read(selected)
            if len(choices) == 1:
                return read(choices[0])
            raise ValueError(f"{path.name} 主图标引用缺失或语言不明确 {identifier}")

        for variant in primary.directory.entries:
            ico(group_ico(read(variant), frame), frames, path.name)
        print("PASS PE icons", path.name, "group", primary.name or primary.id,
              "sizes", *SIZES, flush=True)


def verify_icons(app, setup):
    logo, frames = verify_sources()
    png(app / "data/flutter_assets/assets/logo.png",
        logo.resize((512, 512), Image.Resampling.LANCZOS), "打包 Flutter logo")
    check_assets(app / "CrystalServer/_internal", logo, frames)
    verify_pe_icon(app / "晶体数据处理工具.exe", frames, 101)
    verify_pe_icon(app / "CrystalServer/CrystalServer.exe", frames, 1)
    verify_pe_icon(setup, frames)


if __name__ == "__main__":
    verify_sources()
