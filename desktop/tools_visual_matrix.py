# -*- coding: utf-8 -*-
"""色板对照图（v4）：同一张谱在 5 套配色下并排，便于挑色。

用法：
    python tools_visual_matrix.py [输入谱路径] [输出png]

不传输入时用内置合成谱（三条通道），方便在没有样品文件时也能看效果。
"""
import io
import math
import os
import sys
import tempfile

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import server.core as C  # noqa: E402
import svgkit  # noqa: E402

CELL_W = 760
RENDER_W, RENDER_H = 1400, 760


def synth(path):
    with io.open(path, "w", encoding="utf-8") as f:
        f.write("shift,alpha,beta,gamma\n")
        for i in range(400):
            x = 150.0 + i * 3.0
            a = 40 + 60 * math.exp(-((x - 520) ** 2) / 900.0)
            b = 35 + 45 * math.exp(-((x - 880) ** 2) / 2600.0)
            c = 30 + 30 * math.exp(-((x - 700) ** 2) / 1600.0)
            f.write("%.1f,%.2f,%.2f,%.2f\n" % (x, a, b, c))


def main(argv):
    src = argv[1] if len(argv) > 1 else None
    out = argv[2] if len(argv) > 2 else os.path.join(tempfile.gettempdir(), "palette_matrix.png")
    if not src:
        src = os.path.join(tempfile.gettempdir(), "_synth_spectrum.csv")
        synth(src)

    names = list(svgkit.PALETTES)
    cell_h = int(CELL_W * RENDER_H / RENDER_W)
    pad, label_w, top = 12, 72, 40
    sheet = Image.new("RGB", (label_w + CELL_W + pad * 2, top + (cell_h + pad) * len(names)), "white")
    draw = ImageDraw.Draw(sheet)
    draw.text((pad, 12), "same spectrum, 5 palettes", fill=(30, 30, 30))

    for row, name in enumerate(names):
        png = C.preview(src, RENDER_W, RENDER_H, "figure", extra={"palette": name})
        tmp = os.path.join(tempfile.gettempdir(), "_pal_%s.png" % name)
        with open(tmp, "wb") as fh:
            fh.write(png)
        img = Image.open(tmp).convert("RGB").resize((CELL_W, cell_h), Image.LANCZOS)
        y = top + row * (cell_h + pad)
        sheet.paste(img, (label_w, y))
        draw.text((10, y + cell_h // 2 - 4), name, fill=(20, 20, 20))
    sheet.save(out)
    print(out)


if __name__ == "__main__":
    main(sys.argv)
