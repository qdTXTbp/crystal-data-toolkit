# -*- coding: utf-8 -*-
"""core/ 是纯计算层：不许 import tkinter，且与 jws2csv 共用同一函数对象。"""
import io
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import core.io            # noqa: E402
import core.peaks         # noqa: E402
import jws2csv as J       # noqa: E402

ok = [0, 0]


def check(label, cond, extra=""):
    if cond:
        ok[0] += 1
        print("  [OK] %s %s" % (label, extra))
    else:
        ok[1] += 1
        print("  [FAIL] %s %s" % (label, extra))


print("=== core/ 纯度 ===")
for rel in ("core/__init__.py", "core/errors.py", "core/i18n.py",
            "core/i18n_data.py", "core/io.py", "core/peaks.py",
            "core/plotopts.py", "core/render.py", "core/settings.py",
            "core/signal.py"):
    text = io.open(os.path.join(ROOT, rel), encoding="utf-8").read()
    # 注释里提到 tkinter 无妨，真正禁止的是 import
    bad = [ln for ln in text.splitlines()
           if ln.strip().startswith(("import tkinter", "from tkinter"))]
    check("%s 不 import tkinter" % rel, not bad, bad[:1])

print("=== 函数同一性 ===")
check("load_csv_series 同一对象", J.load_csv_series is core.io.load_csv_series)
check("find_peaks 同一对象", J.find_peaks is core.peaks.find_peaks)
import core.render as _cr                  # noqa: E402
import core.signal as _cs                 # noqa: E402
import core.i18n as _ci                   # noqa: E402
import core.settings as _cst              # noqa: E402
check("render_png 同一对象", J.render_png is _cr.render_png)
check("_process_signal 同一对象", J._process_signal is _cs._process_signal)
check("T 同一对象", J.T is _ci.T)
check("data_root 同一对象", J.data_root is _cst.data_root)
from core.errors import JwsError as _CoreErr   # noqa: E402
check("JwsError 同一对象", J.JwsError is _CoreErr)

print("=== 行为仍然正确 ===")
tmp = os.path.join(tempfile.gettempdir(), "_core_test.csv")
with io.open(tmp, "w", encoding="utf-8") as f:
    f.write("shift,a,b\n")
    for i in range(40):
        f.write("%.1f,%.2f,%.2f\n" % (i * 5.0, 100 + (300 if i == 10 else 0), 50 + i))
xlabel, series = J.load_csv_series(tmp)
check("读到 2 条序列", len(series) == 2, len(series))
check("xlabel 取表头", xlabel == "shift", xlabel)
check("长度一致", len(series[0][1]) == 40, len(series[0][1]))
peaks = J.find_peaks(series[0][1], series[0][2], 20.0, thresh_pct=5)
check("find_peaks 找到峰", len(peaks) >= 1, [round(p["x"], 1) for p in peaks[:3]])

print("=== 出图 ===")
out_png = os.path.join(tempfile.gettempdir(), "_core_render.png")
try:
    _cr.render_png(out_png, [("s", [0, 1, 2, 3, 4], [0, 5, 3, 6, 1], "#1f77b4")],
                   "", "x", "y", plot=None, width=320, height=240)
    blob = io.open(out_png, "rb").read()
    check("render_png 产出 PNG", blob[:4] == bytes([137, 80, 78, 71]), len(blob))
    check("体积合理", len(blob) > 2000, len(blob))
except Exception as exc:      # noqa: BLE001
    check("render_png 不抛异常", False, "%s: %s" % (type(exc).__name__, exc))

print("\ncore 包自测：通过 %d 项，失败 %d 项" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)
