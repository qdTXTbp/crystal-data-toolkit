# -*- coding: utf-8 -*-
"""扭转角与旋转图自测（P3）。

扭转角是能对照文献数值的量：这里用解析构造的四种构象验证，
外加退化输入（三点共线）必须返回 None 而不是乱给一个角。
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import structurelib as S          # noqa: E402
import server.app as A            # noqa: E402

ok = [0, 0]


def check(name, cond):
    if cond:
        ok[0] += 1
        print("  ok   " + name)
    else:
        ok[1] += 1
        print("  FAIL " + name)


def case(theta_deg):
    t = math.radians(theta_deg)
    return S.dihedral((0.0, 1.0, 0.0), (0.0, 0.0, 0.0),
                      (1.0, 0.0, 0.0), (1.0, math.cos(t), math.sin(t)))


print("=== 二面角 ===")
for theta in (0, 60, 90, 120, 180, -60):
    got = case(theta)
    check("θ=%d 幅值正确" % theta, got is not None and abs(abs(got) - abs(theta)) < 0.05)
_t = math.radians(60)
_p1 = (0.0, 1.0, 0.0)
_p2 = (0.0, 0.0, 0.0)
_p3 = (1.0, 0.0, 0.0)
_p4 = (1.0, math.cos(_t), math.sin(_t))
check("整体反序角度不变", abs(S.dihedral(_p4, _p3, _p2, _p1) - S.dihedral(_p1, _p2, _p3, _p4)) < 0.05)
check("首尾互换变号", abs(S.dihedral(_p4, _p2, _p3, _p1) + S.dihedral(_p1, _p2, _p3, _p4)) < 0.05)
check("三点共线返回 None", S.dihedral([0, 0, 0], [1, 0, 0], [2, 0, 0], [3, 1, 0]) is None)
check("正交感光 90°", abs(abs(S.dihedral([0, 0, 0], [1, 0, 0], [1, 1, 0], [1, 1, 1])) - 90) < 0.05)

print("=== 四点测量接口 ===")
try:
    r = A.ROUTES[("GET", "/api/structure/measure")]({"i": ["0"], "j": ["1"], "k": ["2"], "l": ["3"]})
    check("返回 torsion 字段", "torsion" in r)
    check("torsion 是数值", isinstance(r.get("torsion"), (int, float)))
    check("仍返回 angle 与距离", "angle" in r and "d12" in r)
except Exception as exc:      # noqa: BLE001
    check("四点测量可用（%s）" % str(exc)[:40], False)

print("=== 旋转图 ===")
try:
    out = A.ROUTES[("GET", "/api/structure/anim")]({"w": ["320"], "h": ["280"], "frames": ["8"]})
    from PIL import Image
    im = Image.open(out["path"])
    check("文件存在", os.path.isfile(out["path"]))
    check("帧数 8", getattr(im, "n_frames", 1) == 8)
    check("尺寸正确", im.size == (320, 280))
    check("体积合理", os.path.getsize(out["path"]) < 5 * 1024 * 1024)
except Exception as exc:      # noqa: BLE001
    check("旋转图可用（%s）" % str(exc)[:40], False)

print("\n扭转角/旋转图自测：通过 %d 项，失败 %d 项" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)
