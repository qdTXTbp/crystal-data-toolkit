"""Orthographic view parameters, relative to each crystal's direct-lattice frame."""
import math
from .lattice import indices


def direction(value):
    if isinstance(value, str):
        tokens = list(value) if len(value) == 3 and value.isascii() and value.isdigit() else value.split()
        if len(tokens) != 3 or any(len(v)>4 or not v.isascii() for v in tokens):
            raise ValueError("晶向需三个整数，请用空格分隔。")
        try:
            value = [int(t, 10) for t in tokens if "_" not in t]
        except ValueError:
            raise ValueError("晶向需三个整数，请用空格分隔。") from None
    return indices(value, "晶向指数")


def label(uvw):
    sep = "" if all(0 <= n <= 9 for n in uvw) else " "
    return sep.join(map(str, uvw))


def validate(camera):
    defaults = dict(yaw=0., pitch=0., roll=0., zoom=1.)
    if not isinstance(camera, dict) or camera.keys()-defaults.keys():
        raise ValueError("视角参数不受支持。")
    for key, value in camera.items():
        low, high = (.1, 4.) if key == "zoom" else (-180., 180.)
        if type(value) not in (float, int) or not low <= value <= high:
            raise ValueError("视角须为 ±180° 内的有限角度，缩放范围为 0.1–4 倍。")
        defaults[key] = float(value)
    return defaults


def rotation(camera):
    yaw, pitch, roll = (math.radians(camera[k]) for k in ("yaw", "pitch", "roll"))
    a, b = math.cos(yaw), math.sin(yaw)
    c, d = math.cos(pitch), math.sin(pitch)
    e, f = math.cos(roll), math.sin(roll)

    def rotate(v):
        x, y, z = v[:3]
        x, z = a*x+b*z, a*z-b*x
        y, z = c*y-d*z, c*z+d*y
        return [e*x-f*y, f*x+e*y, z]
    return rotate


def orient(panel, camera):
    if not camera:
        return panel
    rotate = rotation(camera)
    atoms = [[*rotate(p), p[3]] for p in panel["atoms"]]
    atoms.sort(key=lambda p:p[2])
    return dict(corners=[rotate(p) for p in panel["corners"]], atoms=atoms)
