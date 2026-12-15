# -*- coding: utf-8 -*-
"""从 assets/logo.png 生成应用图标与各端 Logo。

源图：assets/logo.png（唯一视觉来源，透明底方形徽章）。
产物：
    assets/icon.png                                 512×512 展示图标
    assets/icon.ico                                 多尺寸 Windows 图标
    assets/icon_64.b64                              64×64 PNG 的 base64（经典窗口内嵌）
    flutter_ui/assets/logo.png                      Flutter 顶栏/加载页/欢迎页 Logo
    flutter_ui/windows/runner/resources/app_icon.ico Windows 窗口与 exe 图标
    webui/assets/icon.png                           Web 工作台顶栏 Logo
"""
import base64
import io
import shutil
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SOURCE = HERE / "logo.png"
ICO_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def _square(image):
    image = image.convert("RGBA")
    if image.width == image.height:
        return image
    side = max(image.size)
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.paste(image, ((side - image.width) // 2, (side - image.height) // 2))
    return canvas


def _png(image, path, size):
    path.parent.mkdir(parents=True, exist_ok=True)
    image.resize((size, size), Image.Resampling.LANCZOS).save(path, "PNG", optimize=True)


def main():
    if not SOURCE.is_file():
        raise SystemExit("缺少图标源图 assets/logo.png")
    with Image.open(SOURCE) as source:
        logo = _square(source)

    _png(logo, HERE / "icon.png", 512)

    ico = HERE / "icon.ico"
    logo.resize((256, 256), Image.Resampling.LANCZOS).save(
        ico, format="ICO", sizes=ICO_SIZES)

    small = logo.resize((64, 64), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    small.save(buffer, "PNG", optimize=True)
    b64 = base64.b64encode(buffer.getvalue()).decode("ascii")
    (HERE / "icon_64.b64").write_text(b64, encoding="ascii")

    _png(logo, ROOT / "flutter_ui" / "assets" / "logo.png", 512)
    target = ROOT / "flutter_ui" / "windows" / "runner" / "resources" / "app_icon.ico"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ico, target)
    _png(logo, ROOT / "webui" / "assets" / "icon.png", 128)

    print("logo.png  ", SOURCE.stat().st_size, "bytes")
    print("icon.png  ", (HERE / "icon.png").stat().st_size, "bytes")
    print("icon.ico  ", ico.stat().st_size, "bytes")
    print("base64 len", len(b64))


if __name__ == "__main__":
    main()
