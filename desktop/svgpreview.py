# -*- coding: utf-8 -*-
"""把本项目自己生成的 SVG 子集画成 PNG（仅用于看效果）。

只支持 charts.py / svgkit.py 实际用到的元素：rect / line / circle / polygon /
polyline / text / transform="rotate(...)"。不是通用 SVG 渲染器。
"""

import re
from functools import lru_cache
import xml.etree.ElementTree as ET

from PIL import Image, ImageColor, ImageDraw, ImageFont

NS = "{http://www.w3.org/2000/svg}"


def _num(s, default=0.0):
    try:
        return float(str(s).replace("px", "").replace("mm", ""))
    except (TypeError, ValueError):
        return default


def _px(v, unit_scale):
    return float(v) * unit_scale


def _hex(text):
    """'#rrggbb' → (r, g, b)。"""
    t = str(text).strip().lstrip('#')
    if len(t) == 3:
        t = ''.join(c * 2 for c in t)
    try:
        return tuple(int(t[i:i + 2], 16) for i in (0, 2, 4))
    except (ValueError, IndexError):
        return (136, 136, 136)


def render(svg_text, out_png, scale=3, font_path=None, *, dpi=None):
    if dpi is not None:
        if dpi not in (300, 600):
            raise ValueError("位图分辨率只支持 300 或 600 dpi。")
        scale = dpi / (25.4 * 3.6)
    root = ET.fromstring(svg_text.strip())
    w_mm = _num(root.get("width"), 100.0)
    h_mm = _num(root.get("height"), 80.0)
    view = (root.get("viewBox") or "").split()
    if len(view) == 4:
        vw, vh = float(view[2]), float(view[3])
    else:
        vw, vh = w_mm * 3.6, h_mm * 3.6
    k = (w_mm * 3.6) / vw if vw else 1.0
    W = max(1, int(round(vw * k * scale)))
    H = max(1, int(round(vh * k * scale)))

    # 收集 radialGradient：id -> [(offset, "#rrggbb"), ...]
    grads = {}
    for el in root.iter():
        if el.tag.replace(NS, "") != "radialGradient":
            continue
        gid = el.get("id")
        stops = []
        for st in el:
            if st.tag.replace(NS, "") == "stop":
                off = _num(str(st.get("offset", "0")).replace("%", ""))
                stops.append((off, st.get("stop-color", "#888888")))
        if gid and stops:
            grads[gid] = sorted(stops)

    def grad_color(spec, t):
        """从 url(#id) 里按 t∈[0,1] 取颜色（0=圆心，1=边缘）。"""
        if not spec.startswith("url("):
            return spec
        gid = spec[4:].rstrip(")").lstrip("#")
        stops = grads.get(gid) or [(0.0, "#888888"), (100.0, "#888888")]
        norm = [(o / 100.0, c) for o, c in stops]
        for i in range(len(norm) - 1):
            o0, c0 = norm[i]
            o1, c1 = norm[i + 1]
            if o0 <= t <= o1:
                f = 0.0 if o1 == o0 else (t - o0) / (o1 - o0)
                rgb0 = _hex(c0)
                rgb1 = _hex(c1)
                return tuple(int(rgb0[k] + (rgb1[k] - rgb0[k]) * f) for k in range(3))
        return _hex(norm[-1][1])

    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img, "RGBA")

    from workbench.sc_fonts import paper_font, raster_text, raster_width

    @lru_cache(maxsize=96)
    def font_of(size):
        px = max(6, int(round(size * k * scale)))
        try:
            return ImageFont.truetype(font_path, px) if font_path else paper_font(px)
        except Exception:   # noqa: BLE001
            return ImageFont.load_default()

    def s(fn):
        return fn * k * scale

    def visible(node, dx=0.0, dy=0.0, size=8.0):
        # Clip/mask rectangles are definitions, never black background layers.
        for el in node:
            tag = el.tag.replace(NS, "")
            if tag in {"defs", "clipPath", "symbol", "mask", "metadata", "pattern"}:
                continue
            if el.get("display") == "none" or el.get("visibility") == "hidden":
                continue
            fs = _num(el.get("font-size"), size)
            if tag == "g":
                move = re.match(r"translate\(([^)]+)\)", el.get("transform", ""))
                offset = move[1].replace(",", " ").split() if move else []
                ax = s(_num(offset[0])) if offset else 0.0
                ay = s(_num(offset[1])) if len(offset) > 1 else 0.0
                yield from visible(el, dx + ax, dy + ay, fs)
            elif tag in {"rect", "line", "circle", "polygon", "polyline", "text"}:
                yield el, tag, dx, dy, fs
            elif tag in {"use", "path"}:
                raise ValueError("此图包含预览器不支持的路径或引用，请改用原生图型或导出 SVG。")

    drawn = False
    for el, tag, dx, dy, size in visible(root):
        drawn = True
        fill = el.get("fill", "#000000")
        stroke = el.get("stroke")
        if stroke == "none":
            stroke = None
        opacity = _num(el.get("fill-opacity"), 1) * _num(el.get("opacity"), 1)
        if opacity < 1 and fill != "none" and not fill.startswith("url("):
            fill = (*ImageColor.getrgb(fill)[:3], int(max(0, opacity) * 255))
        sw = s(_num(el.get("stroke-width"), 0.0))
        if tag == "rect":
            x, y = s(_num(el.get("x"))) + dx, s(_num(el.get("y"))) + dy
            w, h = s(_num(el.get("width"))), s(_num(el.get("height")))
            if el.get("width", "").endswith("%"):
                w, h = W, H
                x = y = 0
            d.rectangle([x, y, x + w, y + h], fill=fill if fill != "none" else None,
                        outline=stroke, width=max(1, int(sw)))
        elif tag == "line":
            d.line([s(_num(el.get("x1"))) + dx, s(_num(el.get("y1"))) + dy,
                    s(_num(el.get("x2"))) + dx, s(_num(el.get("y2"))) + dy],
                   fill=stroke or fill, width=max(1, int(sw)))
        elif tag == "circle":
            cx, cy, r = s(_num(el.get("cx"))) + dx, s(_num(el.get("cy"))) + dy, s(_num(el.get("r")))
            if str(fill).startswith("url("):
                # 近似球面光照：从边缘色往圆心色一圈圈填
                steps = max(4, int(r / 1.5))
                for ring in range(steps, 0, -1):
                    tt = ring / float(steps)
                    rr = r * tt
                    d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr],
                              fill=grad_color(fill, tt))
            else:
                d.ellipse([cx - r, cy - r, cx + r, cy + r],
                          fill=fill if fill != "none" else None,
                          outline=stroke, width=max(1, int(sw)))
        elif tag in ("polygon", "polyline"):
            pts = []
            for pair in (el.get("points") or "").replace(",", " ").split():
                pts.append(float(pair))
            xy = [(s(pts[i]) + dx, s(pts[i + 1]) + dy) for i in range(0, len(pts) - 1, 2)]
            if len(xy) >= 2:
                if tag == "polygon":
                    d.polygon(xy, fill=fill if fill != "none" else None, outline=stroke)
                else:
                    d.line(xy, fill=stroke or fill, width=max(1, int(sw)), joint="curve")
        elif tag == "text":
            text = "".join(el.itertext())
            if not text.strip():
                continue
            f = font_of(size)
            x, y = s(_num(el.get("x"))) + dx, s(_num(el.get("y"))) + dy
            anchor = el.get("text-anchor", "start")
            try:
                tw = raster_width(d, text, font=f)
            except Exception:   # noqa: BLE001
                tw = len(text) * size * k * scale * 0.5
            rotate = re.match(r"rotate\((-?90)\b", el.get("transform", ""))
            color = el.get("fill", "#111")
            if rotate:
                # All desktop y-axis labels rotate about their centered anchor.
                pad = max(2, round(s(size)))
                label = Image.new("RGBA", (round(tw) + 2 * pad, 3 * pad))
                raster_text(ImageDraw.Draw(label), (pad, 2 * pad), text, font=f,
                                           fill=color, anchor="ls")
                label = label.rotate(-int(rotate[1]), expand=True)
                img.paste(label, (round(x - label.width / 2), round(y - label.height / 2)), label)
            else:
                if anchor == "middle":
                    x -= tw / 2
                elif anchor == "end":
                    x -= tw
                raster_text(d, (x, y), text, font=f, fill=color, anchor="ls")
    if not drawn:
        raise ValueError("此图没有可预览的图形元素。")
    img.save(out_png, **({"dpi": (dpi, dpi)} if dpi else {}))
    return out_png