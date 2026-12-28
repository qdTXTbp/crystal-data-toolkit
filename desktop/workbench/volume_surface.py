"""Consistent six-tetrahedron cells and orthographic per-pixel depth testing."""
from __future__ import annotations

from itertools import product

import numpy as np

from .volume_grid import check_cancel

_CORNERS = np.array(list(product((0, 1), repeat=3)), dtype=np.intp)
# Every shared face uses the same low-low to high-high diagonal.
_TETS = ((0, 4, 6, 7), (0, 4, 5, 7), (0, 2, 6, 7), (0, 2, 3, 7), (0, 1, 5, 7), (0, 1, 3, 7))
MAX_TRIANGLES = 180000


def _triangulate(xyz, intensity, level):
    for tet in _TETS:
        check_cancel()
        flags = (intensity[:, tet] > level) @ np.array([1, 2, 4, 8], dtype=np.int8)
        for case in range(1, 15):
            mask = np.flatnonzero(flags == case)
            if not len(mask):
                continue
            inner = [v for i, v in enumerate(tet) if (case >> i) & 1]
            outer = [v for v in tet if v not in inner]
            edges = ([(outer[a], inner[b]) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]
                     if len(inner) == 2 else list(product(outer, inner)))
            crossings = []
            for low, high in edges:
                # Always start at the low endpoint, even on a neighbouring cell.
                f = (level-intensity[mask, low])/(intensity[mask, high]-intensity[mask, low])
                low_point = xyz[mask, low]
                crossings.append(low_point + f[:, None] * (xyz[mask, high] - low_point))
            direction = xyz[mask, outer[0]] - xyz[mask, inner[0]]
            for end in range(2, len(edges)):
                a, b, c = crossings[0], crossings[end-1], crossings[end]
                signed = np.einsum("ij,ij->i", np.cross(b-a, c-a), direction)
                # A level coinciding with a sample can collapse part of a face.
                triangles = np.stack((a, b, c), axis=1)
                triangles[signed < 0] = triangles[signed < 0, ::-1, :]
                if np.any(signed != 0.):
                    yield triangles[signed != 0.]


def mesh(axes, values, level):
    """Coordinates are in actual measured units, including nonuniform intervals."""
    check_cancel()
    if not np.min(values) < level < np.max(values):
        raise ValueError("等值面阈值须严格介于实测最小、最大强度之间。")
    shape = np.subtract(values.shape, 1)
    triangles, count = [], 0
    mask = np.ma.getmask(values)
    values = np.ma.getdata(values)
    for start in range(0, np.prod(shape), 65536):
        check_cancel()
        origins = np.array(np.unravel_index(np.arange(start, min(start+65536, np.prod(shape))), shape)).T
        corners = origins[:, None, :] + _CORNERS
        indices = tuple(corners[:, :, k] for k in range(3))
        signal = values[indices]
        active = (signal.min(axis=1) <= level) & (signal.max(axis=1) > level)
        if mask is not np.ma.nomask:
            active &= ~mask[indices].any(axis=1)
        if not np.any(active):
            continue
        xyz = np.stack([axis[index[active]] for axis, index in zip(axes, indices, strict=True)], axis=-1)
        for batch in _triangulate(xyz, signal[active], level):
            count += len(batch)
            if count > MAX_TRIANGLES:
                raise ValueError("等值面超过 18 万个三角面，请缩小目标反射附近的测量区域或调整阈值。")
            triangles.append(batch)
    check_cancel()
    if not triangles:
        raise ValueError("阈值没有形成可辨识的三角面，请核对掩码、强度范围和采样密度。")
    vertices, inverse = np.unique(np.concatenate(triangles).reshape(-1, 3), axis=0, return_inverse=True)
    check_cancel()
    faces = inverse.reshape(-1, 3)
    # A level passing through a complete plateau can create two coincident faces.
    _, distinct = np.unique(np.sort(faces, axis=1), axis=0, return_index=True)
    return vertices, faces[np.sort(distinct)]


def boundary_counts(faces):
    check_cancel()
    edges = np.vstack([faces[:, [i, (i+1) % 3]] for i in range(3)])
    _, counts = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    return int(np.count_nonzero(counts == 1)), int(np.count_nonzero(counts > 2))


def _normals(vertices, faces):
    normals = np.zeros_like(vertices)
    tri = vertices[faces]
    area_vector = np.cross(tri[:, 1]-tri[:, 0], tri[:, 2]-tri[:, 0])
    for j in range(3):
        np.add.at(normals, faces[:, j], area_vector)
    size = np.linalg.norm(normals, axis=1)[:, None]
    return np.divide(normals, size, out=np.zeros_like(normals), where=size > 0)


def _edge_view(bounds, image, pixels, mono):
    """Preserve the true projected silhouette for an edge-on planar isosurface."""
    from PIL import Image, ImageDraw
    with Image.new("L", (pixels, pixels), 0) as layer:
        draw = ImageDraw.Draw(layer)
        width = max(1, round(pixels/420.))
        for start in range(0, len(bounds), 4096):
            check_cancel()
            triangle = bounds[start:start+4096, [0, 1, 2, 0], :]
            for line in np.floor(triangle+.5).astype(int).reshape(-1, 8).tolist():
                draw.line(line, fill=1, width=width)
        selected = np.asarray(layer).ravel() != 0
    image[selected, :3] = (.25, .25, .25) if mono else (.10, .32, .65)
    image[selected, 3] = 1.


def surface_image(vertices, faces, center, radius, camera, pixels, mono=False, *, modes=None):
    """Rasterize a mesh with a Z buffer; +camera[2] points toward the viewer."""
    check_cancel()
    xyz = ((vertices-center) @ camera.T) / radius
    screen = (xyz[:, :2]+1.) * (.5*pixels) - .5
    bounds = screen[faces]
    lo = np.maximum(0, np.ceil(bounds.min(axis=1))).astype(int)
    hi = np.minimum(pixels-1, np.floor(bounds.max(axis=1))).astype(int)
    size = np.maximum(0, hi-lo+1)
    a, b, c = np.moveaxis(bounds, 1, 0)
    ab, ac = b-a, c-a
    det = ab[:, 0]*ac[:, 1]-ab[:, 1]*ac[:, 0]
    counts = size[:, 0]*size[:, 1]
    counts[abs(det) < 1e-12] = 0
    end = np.cumsum(counts)
    if end[-1] > 120_000_000:
        raise ValueError("当前等值面投影过于密集，请改变视角或缩小倒易空间范围。")
    depths = np.full(pixels*pixels, -np.inf)
    image = np.ones((pixels*pixels, 4), dtype=float)
    image[:, 3] = 0.
    normals = _normals(vertices, faces) @ camera.T
    facing = np.where(normals[:, 2] < 0., -1., 1.)
    tone = .25 + .72 * np.clip((normals @ [-.40, .53, .748]) * facing, 0., 1.)
    pigment = np.array((.85, .85, .85) if mono else (.16, .53, .87))
    for start in range(0, int(end[-1]), 150000):
        check_cancel()
        k = np.arange(start, min(start+150000, end[-1]))
        ids = np.searchsorted(end, k, side="right")
        offset = k - (end[ids]-counts[ids])
        ix = lo[ids, 0] + offset % size[ids, 0]
        iy = lo[ids, 1] + offset // size[ids, 0]
        x, y = ix-a[ids, 0], iy-a[ids, 1]
        u = (x*ac[ids, 1]-y*ac[ids, 0])/det[ids]
        v = (ab[ids, 0]*y-ab[ids, 1]*x)/det[ids]
        valid = (u >= -1e-9) & (v >= -1e-9) & (u+v <= 1.+1e-9)
        if not np.any(valid):
            continue
        pix = (iy*pixels+ix)[valid]
        corners = faces[ids[valid]]
        weights = np.stack((1.-u[valid]-v[valid], u[valid], v[valid]), axis=1)
        z = np.sum(xyz[corners, 2]*weights, axis=1)
        np.maximum.at(depths, pix, z)
        win = z >= depths[pix]
        shade = np.sum(tone[corners[win]]*weights[win], axis=1)
        high = np.maximum(shade-.75, 0.)**2 * 5.
        image[pix[win], :3] = np.minimum(1., shade[:, None]*pigment + high[:, None])
        image[pix[win], 3] = 1.
    if not np.any(image[:, 3]):
        # No projected triangle covers a pixel centre. Draw only real projected
        # edges instead of inventing surface area or silently changing the view.
        _edge_view(bounds, image, pixels, mono)
        if modes is not None:
            modes["edges"] = True
    return image.reshape((pixels, pixels, 4))
