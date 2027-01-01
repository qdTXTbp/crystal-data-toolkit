"""Proof-only hit regions and page-relative label placement, never data offsets."""
import math


def validate(data, value):
    if not isinstance(value, dict) or len(value) > 128:
        raise ValueError("一页最多手动定位 128 个对象。")
    if not value:
        return {}
    keys = {"legend"} if data.get("series") and not data.get("preprocessing") else set()
    if not data.get("baseline_counts"):
        keys.update(f"peak:{row['peak_id']}" for row in data.get("rows", [])
                    if isinstance(row, dict) and "peak_id" in row)
    keys.update(f"text:{i}" for i, item in enumerate(data.get("marks", []))
                if item.get("kind") == "text")
    if value.keys() - keys:
        raise ValueError("标注或图例不属于当前结果版本。")
    for pair in value.values():
        if (not isinstance(pair, list) or len(pair) != 2 or
                any(type(v) not in (int, float) or not 0 <= v <= 1 for v in pair)):
            raise ValueError("版面位置须为两个 0–1 的有限数值。")
    return {k: list(v) for k, v in value.items()}


def region(store, page, key, title, rect, bounds=None):
    """Capture the final drawing in top-left page fractions, independent of DPI."""
    if store is None:
        return

    def fraction(box):
        return [float((box.x0-page.x0)/page.width), float((page.y1-box.y1)/page.height),
                float((box.x1-page.x0)/page.width), float((page.y1-box.y0)/page.height)]

    box = fraction(rect)
    if (not all(math.isfinite(x) for x in box) or box[2] <= box[0] or
            box[3] <= box[1] or box[2] < 0 or box[3] < 0 or box[0] > 1 or box[1] > 1):
        return
    store[key] = dict(label=title, rect=box,
                      bounds=fraction(page if bounds is None else bounds))


def place_text(renderer, text, original, center, frame, mono):
    """Keep the source anchor visible. Only the label is displaced."""
    from matplotlib.lines import Line2D
    from matplotlib.transforms import IdentityTransform
    page = text.get_figure().bbox
    size = text.get_window_extent(renderer)
    pad = renderer.points_to_pixels(1)
    half_w, half_h = size.width/2+pad, size.height/2+pad
    if half_w*2 > frame.width or half_h*2 > frame.height:
        raise ValueError("标注超出绘图区，请增大版宽或缩小字号。")
    x = min(frame.x1-half_w, max(frame.x0+half_w, page.x0+center[0]*page.width))
    y = min(frame.y1-half_h, max(frame.y0+half_h, page.y1-center[1]*page.height))
    text.set_transform(IdentityTransform())
    text.set_horizontalalignment("center")
    text.set_verticalalignment("center")
    text.set_position((x, y))
    if math.dist(original, (x, y)) > 2*pad:
        lead = Line2D([original[0], x], [original[1], y], lw=.45,
                      color="#333" if mono else "#486b92", transform=IdentityTransform())
        lead.set_figure(text.get_figure())
        lead.set_clip_box(frame)
        lead.draw(renderer)
    return text.get_window_extent(renderer)
