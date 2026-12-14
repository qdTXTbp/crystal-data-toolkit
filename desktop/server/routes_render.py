# -*- coding: utf-8 -*-
"""/api/render —— 把 SVG（图表后端生成）转成 PNG 给前端显示。

为什么需要它：图表后端（charts.py / mplcharts.py）输出的是 SVG，
Flutter 不内置 SVG 渲染器，也不想为这一个功能引第三方包。
这里用项目自己的 svgpreview 光栅化，前端拿到 PNG 直接 Image.memory。
"""

import base64

import svgpreview

__all__ = ["svg_png", "ROUTES"]


def svg_png(body):
    """POST {"svg": "<svg …>", "scale": 2} → {"png_b64": "…", "width":…, "height":…}"""
    svg = str((body or {}).get("svg") or "")
    if "<svg" not in svg:
        raise ValueError("没有收到 SVG")
    try:
        scale = float((body or {}).get("scale") or 2)
    except Exception:      # noqa: BLE001
        scale = 2.0
    scale = max(0.5, min(4.0, scale))
    import io
    import os
    import tempfile
    from PIL import Image

    tmp = os.path.join(tempfile.gettempdir(), "render_bridge.png")
    svgpreview.render(svg, tmp, scale=scale)
    with open(tmp, "rb") as fh:
        data = fh.read()
    with Image.open(io.BytesIO(data)) as im:
        size = im.size
    return {"png_b64": base64.b64encode(data).decode("ascii"),
            "width": size[0], "height": size[1]}


ROUTES = {
    ("POST", "/api/render"): svg_png,
}
