"""Bounded-tile, orthographic depth compositing for publication polyhedra.

Screen X, Y and depth are in pixels. Positive Z is towards the reader.
Opaque spheres and optional ellipsoids establish a single depth buffer.
Draw translucent fragments in front of it, from farthest to nearest.
No geometry IDs or projected order are inferred from the colour of a pixel.
"""
from math import ceil, floor, hypot

import numpy as np
from PIL import Image


def _bounds(x, y, margin, width, height):
    return (max(0, floor(min(x) - margin)), max(0, floor(min(y) - margin)),
            min(width, ceil(max(x) + margin)), min(height, ceil(max(y) + margin)))


def _ball(xx, yy, zbuffer, rgb, position, radius, colour, ring):
    x, y, z = position
    u, v = (xx - x) / radius, (yy - y) / radius
    shadow = 1 - u * u - v * v
    normal = np.sqrt(shadow.clip(min=0))
    surface = z + radius * normal
    hit = (shadow >= 0) & (surface > zbuffer)
    if not hit.any():
        return
    zbuffer[hit] = surface[hit]
    # Main illumination, a soft rim and a specular spot. Alpha stays opaque.
    light = np.clip(-.43*u - .54*v + .72*normal, 0, 1)[hit]
    gloss = np.clip(-.24*u - .29*v + .926*normal, 0, 1)[hit] ** 32
    diffuse = (.42 + .62*light) * (.78 + .22*normal[hit])
    rgb[hit] = (diffuse[:, None] * colour * (1 - .46*gloss[:, None])
                + 150*gloss[:, None]).clip(0, 255)
    if ring:
        width = min(.18, max(.055, .60/radius))
        band = (shadow >= 1-(.70+width)**2) & (shadow <= 1-(.70-width)**2)
        rgb[hit & band] = 255


def _triangle(xx, yy, points):
    a, b, c = points
    area = (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])
    if abs(area) < 1e-9:
        return None
    if area < 0:
        b, c, area = c, b, -area

    def edge(p, q):
        dx, dy = q[0]-p[0], q[1]-p[1]
        d = (yy-p[1])*dx - (xx-p[0])*dy
        # Top-left coverage owns each shared edge exactly once.
        return d, (d >= -1e-9 if dy < 0 or (dy == 0 and dx > 0) else d > 1e-9)

    u, inside_a = edge(b, c)
    v, inside_b = edge(c, a)
    _, inside_c = edge(a, b)
    z = c[2] + (u*(a[2]-c[2]) + v*(b[2]-c[2])) / area
    return inside_a & inside_b & inside_c, z


def _stroke(xx, yy, points, radius):
    (x, y, z), (ex, ey, ez) = points
    dx, dy = ex - x, ey - y
    dd = dx*dx + dy*dy
    u, v = xx-x, yy-y
    if dd < 1e-10:
        return u*u + v*v <= radius*radius, np.full((len(yy), xx.shape[1]), max(z, ez))
    # Reject tiles nowhere near the actual line before allocating dense grids.
    cx, cy = (u[0, 0] + u[0, -1]) / 2, (v[0, 0] + v[-1, 0]) / 2
    bound = abs(dy)*(xx.shape[1]-1)/2 + abs(dx)*(len(yy)-1)/2 + radius*hypot(dx, dy)
    if abs(cx*dy - cy*dx) > bound:
        return None
    t = ((u*dx + v*dy) / dd).clip(0, 1)
    mask = (u-t*dx)**2 + (v-t*dy)**2 <= radius*radius
    return mask, z + (ez-z)*t + 1e-5


def _fragment_order(fragments):
    pixels, depths, owners = (np.concatenate(a) for a in zip(*fragments))
    order = np.lexsort((depths, pixels))
    px = pixels[order]
    # Step forwards through each stack in parallel. A tiny minority of
    # highly overlapped pixels cannot force a full extra image-sized layer.
    starts = np.flatnonzero(np.r_[True, px[1:] != px[:-1]])
    stops = np.r_[starts[1:], len(order)]
    return order, px, owners, starts, stops


def render(image, balls, polygons, strokes, tile=224, *, ellipsoids=()):
    """Draw into a PIL RGB or RGBA image. Keep scratch buffers local to one tile.

    Optional (center, bounding radius, RGB, prepared ellipsoid) entries
    contribute the actual front surface, not the bounding sphere.
    """
    width, height = image.size
    bins = {}
    colours = []

    def add(pts, r, color, alpha, ring=False, ellipsoid=None):
        rect = _bounds([p[0] for p in pts], [p[1] for p in pts], r, width, height)
        if rect[0] >= rect[2] or rect[1] >= rect[3]:
            return
        index = len(colours)
        colours.append((*color, alpha / 255.0))
        item = rect, pts, r, index, ring, ellipsoid
        for y in range(rect[1] // tile, (rect[3]-1) // tile + 1):
            for x in range(rect[0] // tile, (rect[2]-1) // tile + 1):
                bins.setdefault((x * tile, y * tile), []).append(item)

    for pos, radius, rgb, *flag in balls:
        add([pos], radius, rgb, 255, bool(flag and flag[0]))
    for pos, radius, rgb, shape in ellipsoids:
        add([pos], radius, rgb, 255, ellipsoid=shape)
    for points, rgb, alpha in polygons:
        add(points, 0., rgb, alpha)
    for points, rgb, alpha, line_width in strokes:
        add(points, max(.52, line_width / 2), rgb, alpha)
    colours = np.array(colours, dtype=np.float32)

    for (left, top), items in bins.items():
        w, h = min(width-left, tile), min(height-top, tile)
        pixels = np.asarray(image.crop((left, top, left+w, top+h)), dtype=np.float32)
        opacity = None
        if image.mode == "RGBA":
            opacity = pixels[:, :, 3] / 255.
            rgb = pixels[:, :, :3] * opacity[:, :, None]
        else:
            rgb = pixels.copy()
        depth = np.full((h, w), -np.inf, dtype=np.float64)
        samples = []
        for rect, pts, radius, index, ring, ellipsoid in items:
            x1, y1 = max(left, rect[0]), max(top, rect[1])
            x2, y2 = min(left+w, rect[2]), min(top+h, rect[3])
            xx = np.arange(x1, x2)[None, :] + .5
            yy = np.arange(y1, y2)[:, None] + .5
            region = np.s_[y1-top:y2-top, x1-left:x2-left]
            if ellipsoid is not None:
                ellipsoid.paint(xx, yy, depth[region], rgb[region], pts[0], colours[index, :3])
                continue
            if len(pts) == 1:
                _ball(xx, yy, depth[region], rgb[region], pts[0], radius, colours[index, :3], ring)
                continue
            fragment = _triangle(xx, yy, pts) if len(pts) == 3 else _stroke(xx, yy, pts, radius)
            if fragment is None:
                continue
            visible, z = fragment
            visible &= z > depth[region]
            if not visible.any():
                continue
            y, x = visible.nonzero()
            flat = (y + y1-top)*w + x + x1-left
            samples.append((flat, z[visible], np.full(len(flat), index, dtype=np.int32)))
        if opacity is not None:
            opacity[np.isfinite(depth)] = 1.
        if samples:
            order, px, owners, current, stops = _fragment_order(samples)
            dest = rgb.reshape(-1, 3)
            while current.size:
                ids = px[current]
                rgba = colours[owners[order[current]]]
                dest[ids] += (rgba[:, :3]-dest[ids])*rgba[:, 3:]
                if opacity is not None:
                    opacity.flat[ids] += (1. - opacity.flat[ids])*rgba[:, 3]
                current += 1
                more = current < stops
                current, stops = current[more], stops[more]
        if opacity is not None:
            np.divide(rgb, opacity[:, :, None], out=rgb, where=opacity[:, :, None] > 0)
            rgb = np.dstack((np.clip(rgb, 0, 255), 255.*opacity))
        result = Image.fromarray(np.rint(rgb).astype(np.uint8))
        image.paste(result, (left, top))
