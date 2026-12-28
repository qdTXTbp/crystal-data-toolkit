"""Orthographic voxel traversal with front-to-back, path-length-corrected opacity."""
from __future__ import annotations

import numpy as np

from .volume_grid import check_cancel, edges


def basis(azimuth, elevation):
    a, e = np.radians([azimuth, elevation])
    result = np.array([[-np.sin(a), np.cos(a), 0.],
                       [-np.cos(a)*np.sin(e), -np.sin(a)*np.sin(e), np.cos(e)],
                       [np.cos(a)*np.cos(e), np.sin(a)*np.cos(e), np.sin(e)]])
    result[abs(result) < 1e-14] = 0.
    return result


def _accumulate(rgb, through, ids, pigment, attenuation, length):
    fraction = -np.expm1(-attenuation * length)
    rgb[ids] += (through[ids] * fraction)[:, None] * pigment
    through[ids] *= 1.-fraction


def integrate(origin, direction, bounds, values, density, point, normal):
    """Composite every crossed cell. Clip the second view by (p-point)·normal <= 0."""
    check_cancel()
    count = len(origin)
    full, cut = np.zeros((2, count, 3))
    transmission, remaining = np.ones((2, count))
    start = np.full(count, -np.inf)
    stop = np.full(count, np.inf)
    shape = np.array(values.shape[:3])
    step = np.sign(direction).astype(int)
    components = np.flatnonzero(step)
    for k, axis in enumerate(bounds):
        if step[k]:
            enter = axis[0] if step[k] > 0 else axis[-1]
            leave = axis[-1] if step[k] > 0 else axis[0]
            start = np.maximum(start, (enter-origin[:, k])/direction[k])
            stop = np.minimum(stop, (leave-origin[:, k])/direction[k])
        else:
            stop[(origin[:, k] < axis[0]) | (origin[:, k] > axis[-1])] = -np.inf
    ids = np.flatnonzero(start < stop)
    if not len(ids):
        return full, cut
    sense = float(direction @ normal)
    offset = (origin-point) @ normal
    clip_left, clip_right = start.copy(), stop.copy()
    if abs(sense) <= 1e-12:
        clip_right[offset > 0] = -np.inf
    elif sense < 0.:
        clip_left = np.maximum(clip_left, -offset/sense)
    else:
        clip_right = np.minimum(clip_right, -offset/sense)
    entry = origin[ids]+start[ids, None]*direction
    cell = np.column_stack([np.clip(np.searchsorted(axis, entry[:, k], side="right")-1, 0, shape[k]-1)
                            for k, axis in enumerate(bounds)])
    longest = max(axis[-1]-axis[0] for axis in bounds)
    tolerance = 1e-12*longest
    # Crossing times are recomputed from measured midplanes to avoid accumulating
    # errors on nonuniform layers. Ties cross all adjoining faces together.
    for iteration in range(int(shape.sum())):
        if iteration % 4 == 0:
            check_cancel()
        if not len(ids):
            break
        times = np.full((len(ids), 3), np.inf)
        for k in components:
            wall = bounds[k][cell[:, k]+int(step[k] > 0)]
            times[:, k] = (wall-origin[ids, k])/direction[k]
        end = np.minimum(times.min(axis=1), stop[ids])
        colors = values[tuple(cell.T)]
        value = colors.max(axis=1)
        attenuation = density*value/longest
        pigment = colors / np.where(value > 0., value, 1.)[:, None]
        distance = np.maximum(0., end-start[ids])
        retained = np.maximum(0., np.minimum(end, clip_right[ids]) - np.maximum(start[ids], clip_left[ids]))
        _accumulate(full, transmission, ids, pigment, attenuation, distance)
        _accumulate(cut, remaining, ids, pigment, attenuation, retained)
        cell += (times <= end[:, None]+tolerance) * step
        keep = (end < stop[ids]-tolerance) & np.all((cell >= 0) & (cell < shape), axis=1)
        start[ids] = end
        ids, cell = ids[keep], cell[keep]
    if len(ids):
        raise ValueError("体绘制无法遍历完整网格，请核对坐标精度。")
    return full, cut


def volume_images(axes, colors, camera, density, point, normal, pixels):
    bounds = [edges(axis) for axis in axes]
    center = np.array([(v[0]+v[-1])*.5 for v in bounds])
    radius = np.linalg.norm([v[-1]-v[0] for v in bounds])*.51
    position = ((np.arange(pixels)+.5)*2./pixels-1.) * radius
    full, cut = np.zeros((2, pixels*pixels, 3))
    # Limit temporary allocations independently of raster size or number of layers.
    for start in range(0, pixels*pixels, 32768):
        check_cancel()
        ids = np.arange(start, min(start+32768, pixels*pixels))
        origin = center + position[ids % pixels, None]*camera[0] + position[ids // pixels, None]*camera[1]
        full[ids], cut[ids] = integrate(origin, -camera[2], bounds, colors, density, point, normal)
    # An isolated, subpixel source can fall between *all* pixel-centre rays.
    # In that case re-evaluate just the pixel containing the strongest voxel,
    # with the exact ray through its measured centre, for both views.  No
    # coordinate shift, intensity rescaling or invented optical path.
    if not np.any(full) and np.any(colors):
        check_cancel()
        site = np.unravel_index(np.argmax(colors), colors.shape)[:3]
        xyz = np.array([a[i] for a, i in zip(axes, site, strict=True)])
        uv = (camera[:2] @ (xyz-center)/radius + 1.) * (.5*pixels)
        ix, iy = np.floor(uv).astype(int)
        if not (0 <= ix < pixels and 0 <= iy < pixels):
            raise ValueError("体素投影超出画面，请检查坐标精度。")
        ray, clipped = integrate(xyz[None, :], -camera[2], bounds, colors, density, point, normal)
        full[iy*pixels+ix] = ray[0]
        cut[iy*pixels+ix] = clipped[0]
    check_cancel()
    return [np.clip(img.reshape((pixels, pixels, 3)), 0., 1.) for img in (full, cut)]
