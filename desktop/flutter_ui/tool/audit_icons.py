"""Audit all command glyphs and render the actual bundled fonts without a network."""
from argparse import ArgumentParser
from pathlib import Path
import re
import shutil

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont


UI = Path(__file__).resolve().parents[1]
ASSETS = UI / "assets/fonts"


def verify(sdk, target, bundle=None):
    if bundle:
        fonts = (bundle / "fonts/MaterialIcons-Regular.otf",
                 bundle / "assets/fonts/CrystalScience.ttf")
    else:
        fonts = (sdk / "bin/cache/artifacts/material_fonts/materialicons-regular.otf",
                 ASSETS / "CrystalScience.ttf")
    material = dict(re.findall(
        r"static const IconData (\w+)\s*=\s*IconData\(\s*(0x[0-9a-f]+)",
        (sdk / "packages/flutter/lib/src/material/icons.dart").read_text("utf8")))
    registry = (UI / "lib/ui/command_registry.dart").read_text("utf8")
    definitions = (UI / "lib/ui/command_icons.dart").read_text("utf8")
    labels = dict(re.findall(
        r"ResearchCommand\._\(\s*'([\w.]+)',\s*_Section\.\w+,\s*_Input\.\w+,\s*'([^']+)'", registry))
    entries = re.findall(
        r"'([\w.]+)':\s*(?:Icons\.(\w+)|IconData\((0x[\da-f]+),)", definitions)
    if sorted(labels) != sorted(key for key, _, _ in entries) or not entries:
        raise ValueError("Registry and icon declarations differ.")
    cmaps = []
    for path in fonts:
        with TTFont(path) as face:
            cmaps.append(face.getBestCmap())
    extra = re.findall(r"const science(\w+)\s*=\s*IconData\((0x[\da-f]+),", definitions)
    controls = {
        "Distance": "测量距离", "Angle": "三点夹角", "Torsion": "有向二面角",
        "Projection": "晶面投影", "Supercell": "扩胞与晶面", "PickAtom": "选择原子",
        "SectionPlane": "晶体切片", "AtomicStyle": "结构显示样式",
        "Perspective": "透视", "RamanTrace": "拉曼光谱", "InfraredTrace": "红外光谱",
        "VisibleTrace": "UV–Vis–NIR", "Diffractogram": "粉末 XRD", "CrystalFile": "晶体结构 · CIF",
        "RefinementFile": "GSAS-II 精修交换 CIF", "ObjectTree": "结构对象", "SeedPeak": "图上设初峰",
    }
    if set(controls) != {k for k, _ in extra}:
        raise ValueError("An auxiliary control is missing from the icon key.")
    labels.update(controls)
    # Navigation is audited alongside the commands. Home has one deliberate
    # mapping to the very same destination. All other destinations differ.
    hub = (UI / "lib/ui/studio_hub.dart").read_text("utf8")
    sources = (UI / "lib/ui/studio_sources.dart").read_text("utf8")
    groups = dict(re.findall(r"\b(\w+)\('[\w.]+',\s*'([^']+)'", registry.split("enum _Section {")[1].split(";")[0]))
    areas = dict(re.findall(r"'(\w+)':\s*\('([^']+)'", registry.split("const commandAreas =")[1].split("};")[0]))
    navigation = []
    for family, names in [("area", areas), ("group", groups)]:
        subset = hub.split("const "+family+"Icons =")[1].split("};")[0]
        icons = re.findall(r"'(\w+)':\s*Icons\.(\w+)", subset)
        if sorted(k for k,_ in icons) != sorted(names):
            raise ValueError(f"Incomplete {family} icons: {names} vs {icons}")
        for key, name in icons:
            if family == "area" and key == "home" and (key, name, "") in entries:
                continue
            tag = family+"."+key
            labels[tag] = ("导航 · " if family == "area" else "分类 · ")+names[key]
            navigation.append((tag, name, ""))
    for key, name in re.findall(r"'(\w+)':\s*Icons\.(\w+)", sources.split("const sourceIcons =")[1].split("};")[0]):
        tag = "source."+key
        labels[tag] = {"gem":"宝石记录", "photo":"显微照片", "table":"表格原件"}[key]
        navigation.append((tag, name, ""))
    rows = entries + [(k, "", cp) for k,cp in extra] + navigation
    used = set()
    count = 0
    xstep, ystep = 250, 44
    cols = 5
    sheet = Image.new("RGB", (xstep*cols, ystep*((len(rows)+cols-1)//cols)), "white")
    draw = ImageDraw.Draw(sheet)
    title = ImageFont.truetype(str(ASSETS / "CrystalSansSC-Regular.ttf"), 13)
    sizes = (17,20,23)
    mono = {(s,i): ImageFont.truetype(str(p),s) for s in sizes for i,p in enumerate(fonts)}
    images = {}
    for i, (key, icon, cp) in enumerate(rows):
        kind = int(not icon)
        scalar = int(cp or material[icon], 16)
        if scalar not in cmaps[kind] or not cmaps[kind][scalar]:
            raise ValueError(f"Missing icon for {key}")
        used.add((kind, scalar))
        count += kind
        x = i % cols * xstep
        y = i // cols * ystep
        draw.rectangle((x, y, x+xstep-1, y+ystep-1), fill="#f3f7fe" if (i//cols) % 2 else "#ffffff")
        for px in sizes:
            patch = Image.new("L", (32, 32))
            brush = ImageDraw.Draw(patch)
            brush.text((16, 16), chr(scalar), font=mono[px,kind], anchor="mm", fill=255)
            sig = px, patch.tobytes()
            if not patch.getbbox() or sig in images:
                raise ValueError(f"Blank or duplicate glyph for {key} and {images.get(sig)} at {px}px")
            images[sig] = key
        sheet.paste("#1758d2", (x+4, y+6, x+36, y+38), patch)
        label = labels[key]
        if title.getlength(label) > xstep-45:
            while title.getlength(label+"…") > xstep-45:
                label = label[:-1]
            label += "…"
        draw.text((x+40, y+11), label, font=title, fill="#11284c")
    if len(used) != len(rows):
        raise ValueError("Duplicate icon code points")
    if {cp for kind, cp in used if kind} != set(cmaps[1]):
        raise ValueError("Unused or unexpected scientific glyphs")
    print(f"{len(entries)} commands, {len(extra)} science controls, {len(navigation)} navigation/source icons, "
          f"{count} science glyphs; all {len(used)} render distinctly at {sizes} px")
    if target:
        target.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(target)


if __name__ == "__main__":
    cli = ArgumentParser()
    cli.add_argument("--sdk", type=Path)
    cli.add_argument("--sheet", type=Path, help="Optional local PNG proof")
    cli.add_argument("--bundle", type=Path, help="Optional flutter_assets directory of built app")
    args = cli.parse_args()
    verify(args.sdk or Path(shutil.which("flutter.bat") or shutil.which("flutter")).resolve().parents[1],
           args.sheet, args.bundle)
