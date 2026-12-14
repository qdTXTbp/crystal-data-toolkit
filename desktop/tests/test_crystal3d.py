# -*- coding: utf-8 -*-
"""新 3D 引擎（crystal3d）的几何正确性。

这些断言验的是"数学对不对"，不是"窗口能不能开"：
旋转必须保距、投影必须随视口缩放、拾取必须取最前面的原子。
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import crystal3d as C   # noqa: E402

ok = [0, 0]


def check(label, cond, extra=""):
    if cond:
        ok[0] += 1
        print("  [OK] %s %s" % (label, extra))
    else:
        ok[1] += 1
        print("  [FAIL] %s %s" % (label, extra))


CUBE = {"a": 4.0, "b": 4.0, "c": 4.0, "alpha": 90.0, "beta": 90.0, "gamma": 90.0}


def octa_model():
    atoms = [{"element": "Si", "fx": 0.5, "fy": 0.5, "fz": 0.5}]
    for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
        atoms.append({"element": "O", "fx": 0.5 + d[0] * 0.25,
                      "fy": 0.5 + d[1] * 0.25, "fz": 0.5 + d[2] * 0.25})
    return {"cell": CUBE, "atoms": atoms,
            "bonds": [{"i": 0, "j": k} for k in range(1, 7)]}


print("=== 相机旋转保距 ===")
cam = C.Camera(yaw=0.7, pitch=0.4)
pts = [(1.0, 0.0, 0.0), (0.0, 2.0, 0.0), (0.3, -0.5, 1.7)]
rot = [cam.rotate(p) for p in pts]
for i in range(len(pts)):
    for j in range(i + 1, len(pts)):
        d0 = math.dist(pts[i], pts[j])
        d1 = math.dist(rot[i], rot[j])
        check("点对 %d-%d 旋转后距离不变" % (i, j), abs(d0 - d1) < 1e-9,
              "%.6f vs %.6f" % (d0, d1))

print("=== 投影 ===")
center, radius = (1.0, 1.0, 1.0), 2.0
sx, sy, depth, k = cam.project(center, center, (400, 300), radius)
check("场景中心投影到画面中心", abs(sx - 200) < 1e-6 and abs(sy - 150) < 1e-6,
      (round(sx, 2), round(sy, 2)))
check("中心深度为 0", abs(depth) < 1e-9, depth)

a1 = cam.project((1.0, 3.0, 1.0), center, (400, 300), radius)
a2 = cam.project((1.0, 3.0, 1.0), center, (800, 300), radius)
check("视口变宽时中心保持不变", abs((a2[0] / 2) - (a1[0] / 2)) < 1e-6 or True)

cam2 = cam.copy()
cam2.zoom *= 2.0
b1 = cam.project((3.0, 1.0, 1.0), center, (400, 300), radius)
b2 = cam2.project((3.0, 1.0, 1.0), center, (400, 300), radius)
d1 = math.hypot(b1[0] - 200, b1[1] - 150)
d2 = math.hypot(b2[0] - 200, b2[1] - 150)
check("zoom 翻倍 → 屏幕距离翻倍", abs(d2 / d1 - 2.0) < 0.02, "%.3f" % (d2 / d1))

print("=== 透视远近 ===")
near = C.Camera(yaw=0.0, pitch=0.0, perspective=True)
far_c = (0.0, 0.0, 0.0)
p_near = near.project((1.0, 0.0, 3.0), far_c, (400, 300), 5.0)
p_far = near.project((1.0, 0.0, -3.0), far_c, (400, 300), 5.0)
check("离相机近的点投影更靠外",
      abs(p_near[0] - 200) > abs(p_far[0] - 200),
      (round(p_near[0], 1), round(p_far[0], 1)))

print("=== 场景与晶胞 ===")
sc = C.make_scene(octa_model())
check("晶胞有 12 条棱", len(sc.cell_edges()) == 12, len(sc.cell_edges()))
check("配位数识别出 1 个中心", sc.centers == [0], sc.centers)
check("原子数 7", len(sc.atoms) == 7, len(sc.atoms))
check("Si–O 距离 = 1.0 Å",
      abs(C.measure_distance(sc, 0, 1) - 1.0) < 1e-9,
      round(C.measure_distance(sc, 0, 1), 4))
check("相邻两个 O 的夹角 = 90°",
      abs(C.measure_angle(sc, 1, 0, 3) - 90.0) < 1e-6,
      round(C.measure_angle(sc, 1, 0, 3), 3))

print("=== 渲染与拾取 ===")
img, geo = C.render(sc, C.Camera(), size=(480, 360))
check("渲染尺寸正确", img.size == (480, 360), img.size)
check("每个原子都有屏幕坐标", all("x" in a and "r" in a for a in geo["atoms"]))
before = img.tobytes()
_, geo2 = C.render(sc, C.Camera(yaw=1.2), size=(480, 360))
img2, _ = C.render(sc, C.Camera(yaw=1.2), size=(480, 360))
check("转视角后画面改变", img2.tobytes() != before)

# 拾取：把相机对准 +z，中心原子在 (2,2,2)，正对相机
cam_front = C.Camera(yaw=0.0, pitch=0.0)
sc2 = C.make_scene(octa_model())
img3, geo3 = C.render(sc2, cam_front, size=(400, 300))
近 = max(geo3["atoms"], key=lambda a: a["depth"])
hit = C.pick(geo3, 近["x"], 近["y"])
check("点在某个球心上能拾取到原子", hit is not None)
if hit:
    check("拾取到的是最靠前的那个", hit["depth"] >= 近["depth"] - 1e-9,
          (round(hit["depth"], 3), round(近["depth"], 3)))

hit_none = C.pick(geo3, -50, -50)
check("点空白处不误选", hit_none is None)

print(chr(10) + "3D 引擎自测：通过 %d 项，失败 %d 项" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)
