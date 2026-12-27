# -*- coding: utf-8 -*-
"""HTTP 接口自测：起一个真实服务，逐条打接口。

不依赖浏览器：只验证契约（状态码、字段、PNG 魔数、错误 JSON）。
"""
import io
import json
import math
import os
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from server.app import serve          # noqa: E402
from server.core import STATE         # noqa: E402

ok = [0, 0]


def check(label, cond, extra=""):
    if cond:
        ok[0] += 1
        print("  [OK] %s %s" % (label, extra))
    else:
        ok[1] += 1
        print("  [FAIL] %s %s" % (label, extra))


httpd, port = serve(0)
BASE = "http://127.0.0.1:%d" % port


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=30) as r:
        return r.status, r.read(), r.headers.get("Content-Type", "")


def post(path, payload):
    req = urllib.request.Request(BASE + path, method="POST",
                                 data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status, json.loads(r.read().decode("utf-8"))


# 会话会持久化（工具数据/会话.json）。测试会清空它，所以先备份、跑完（atexit）再还原，
# 免得把用户"上次打开的文件"冲掉。
_SESS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "工具数据", "会话.json")
_SESS_BAK = None
try:
    if os.path.isfile(_SESS):
        _SESS_BAK = io.open(_SESS, encoding="utf-8").read()
except Exception:      # noqa: BLE001
    _SESS_BAK = None
try:
    post("/api/clear", {})
except Exception:      # noqa: BLE001
    pass

print("=== 静态页 ===")
st, body, ctype = get("/")
check("首页 200", st == 200)
check("返回 HTML", b"<!doctype html" in body.lower()[:200])

print("=== /api/state ===")
st, body, _ = get("/api/state")
j = json.loads(body.decode("utf-8"))
check("state 字段齐全", set(("files", "active", "theme", "version")) <= set(j), sorted(j))

print("=== /api/add ===")
tmp = os.path.join(tempfile.gettempdir(), "_api_test.csv")
with io.open(tmp, "w", encoding="utf-8") as f:
    f.write("shift,val\n")
    for i in range(150):
        x = i * 2.0
        f.write("%.1f,%.2f\n" % (x, 100 + 400 * math.exp(-((x - 100.0) ** 2) / 400.0)))
st, j = post("/api/add", {"paths": [tmp]})
check("加入 1 个文件", len(j.get("files", [])) == 1, j.get("files"))
check("自动设为当前", j.get("active"), j.get("active"))

print("=== /api/preview ===")
st, body, ctype = get("/api/preview?w=400&h=300&mode=spectrum")
check("preview 200", st == 200)
check("是 PNG", body[:8] == b"\x89PNG\r\n\x1a\n", body[:8])
check("有内容", len(body) > 2000, len(body))

print("=== /api/peaks ===")
st, body, _ = get("/api/peaks?thresh=7&dist=12")
j = json.loads(body.decode("utf-8"))
check("peaks 有列表", isinstance(j.get("peaks"), list), len(j.get("peaks", [])))
check("至少一个峰", len(j.get("peaks", [])) >= 1,
      [p["x"] for p in j.get("peaks", [])[:3]])

print("=== /api/structure ===")
st, body, ctype = get("/api/structure?w=400&h=300")
check("structure 200", st == 200)
check("是 PNG", body[:8] == b"\x89PNG\r\n\x1a\n")

print("=== /api/preview 缩放与几何 ===")
st, body, _ = get("/api/preview?w=400&h=300&meta=1")
j = json.loads(body.decode("utf-8"))
check("meta 返回 png+geom", "png" in j and "geom" in j, sorted(j))
g = j.get("geom") or {}
check("geom 字段齐全",
      set(("xmin", "xmax", "ml", "pw", "mt", "ph")) <= set(g), sorted(g))
check("geom 数值合理", g.get("pw", 0) > 0 and g.get("xmax", 0) > g.get("xmin", 0),
      (g.get("xmin"), g.get("xmax"), g.get("pw")))
st, body, _ = get("/api/preview?w=400&h=300&meta=1&xmin=100&xmax=200")
g2 = (json.loads(body.decode("utf-8")).get("geom") or {})
check("xmin/xmax 生效",
      abs(g2.get("xmin", 0) - 100) < 1e-6 and abs(g2.get("xmax", 0) - 200) < 1e-6,
      (g2.get("xmin"), g2.get("xmax")))

print("=== /api/peaks 窗口 ===")
st, body, _ = get("/api/peaks?thresh=7&dist=12&lo=90&hi=140")
jw = json.loads(body.decode("utf-8"))
inside = [p["x"] for p in jw.get("peaks", [])]
check("窗口内的峰都在范围内", all(90 <= x <= 140 for x in inside), inside)
check("返回 window 字段", jw.get("window") == [90, 140], jw.get("window"))

print("=== 预处理参数 ===")
_st, png_a, _ = get("/api/preview?w=400&h=300&smooth=1")
_st, png_b, _ = get("/api/preview?w=400&h=300&smooth=21&baseline=poly")
check("预处理改变出图", png_a != png_b, (len(png_a), len(png_b)))
_st, pj, _ = get("/api/peaks?thresh=5&dist=10&smooth=9")
jp2 = json.loads(pj.decode("utf-8"))
check("峰带 FWHM", all("fwhm" in p for p in jp2.get("peaks", [])),
      (jp2.get("peaks") or [{}])[0])

print("=== /api/fit ===")
_st, fb, _ = get("/api/fit?lo=60&hi=140&n=2")
jf = json.loads(fb.decode("utf-8"))
check("拟合返回 R²", 0.0 < jf.get("r2", 0) <= 1.0, jf.get("r2"))
check("拟合区间回显", jf.get("range") == [60.0, 140.0], jf.get("range"))
check("峰带 ±σ",
      all(set(("center", "center_err", "fwhm", "fwhm_err", "height", "area")) <= set(p)
          for p in jf.get("peaks", [])),
      (jf.get("peaks") or [{}])[0])
check("至少 1 个峰", len(jf.get("peaks", [])) >= 1, len(jf.get("peaks", [])))
_st, fb2, _ = get("/api/fit?lo=60&hi=140&n=1&png=1")
jf2 = json.loads(fb2.decode("utf-8"))
check("png=1 返回叠图", bool(jf2.get("png")) and len(jf2["png"]) > 1000, len(jf2.get("png", "")))
_st, fb3, _ = get("/api/fit?lo=60&hi=140&n=1&png=1&band=1")
jf3 = json.loads(fb3.decode("utf-8"))
check("置信带改变叠图", jf3.get("png") != jf2.get("png"),
      (len(jf2.get("png", "")), len(jf3.get("png", ""))))

print("=== /api/chart ===")
for kind in ("stem", "scatter", "bar", "box"):
    _st, cb, _ct = get("/api/chart?type=" + kind)
    jc = json.loads(cb.decode("utf-8"))
    check("chart %s 出 SVG" % kind,
          jc.get("type") == kind and "<svg" in (jc.get("svg") or ""),
          len(jc.get("svg") or ""))
_st, pv, pct = get("/api/chart?type=stem&fmt=png")
check("chart fmt=png 返回 PNG", pv[:4] == bytes([137, 80, 78, 71]), pct)
check("PNG 尺寸合理", len(pv) > 1500, len(pv))

try:
    get("/api/chart?type=waterfall")
    check("单曲线瀑布图应 400", False)
except urllib.error.HTTPError as exc:
    payload = json.loads(exc.read().decode("utf-8"))
    check("单曲线瀑布图 400", exc.code == 400)
    check("错误信息说明原因", "曲线" in payload.get("error", ""), payload.get("error"))

print("=== /api/pick ===")
_st, pb, _ = get("/api/pick?dry=1")
jp = json.loads(pb.decode("utf-8"))
check("dry 模式不弹窗", jp.get("dry") is True, jp.get("dry"))
check("抛回文件类型", any("csv" in f[1] for f in jp.get("filetypes", [])),
      jp.get("filetypes"))

print("=== /api/export ===")
for fmt in ("png", "svg", "pdf", "csv"):
    _st, eb, _ct = get("/api/export?fmt=" + fmt + "&save=1")
    je = json.loads(eb.decode("utf-8"))
    path = je.get("path") or ""
    check("导出 %s 落盘" % fmt,
          os.path.isfile(path) and je.get("bytes", 0) > 500,
          (path.split(os.sep)[-1] if path else je))
try:
    get("/api/export?fmt=bmp")
    check("未知格式应 400", False)
except urllib.error.HTTPError as exc:
    check("未知格式 400", exc.code == 400)

print("=== /api/cif | /api/xrd ===")
_st, cb, _ = get("/api/cif")
jc = json.loads(cb.decode("utf-8"))
check("有默认 CIF", bool(jc.get("path")) and jc["path"].lower().endswith(".cif"),
      jc.get("name"))
_st, xb, _ = get("/api/xrd?lo=5&hi=60")
jx = json.loads(xb.decode("utf-8"))
check("反射数 > 0", jx.get("count", 0) > 0, jx.get("count"))
rels = [r["i"] for r in jx.get("reflections", [])]
check("相对强度归一化到 100", rels and max(rels) <= 100.5, max(rels) if rels else None)
check("反射带 hkl", any(r.get("hkl") for r in jx.get("reflections", [])),
      (jx.get("reflections") or [{}])[0])
_st, xp, xct = get("/api/xrd?fmt=png")
check("xrd 出 PNG", xp[:4] == bytes([137, 80, 78, 71]), xct)
try:
    post("/api/cif", {"path": os.path.join(ROOT, "tests", "不存在.cif")})
    check("坏 CIF 应 400", False)
except urllib.error.HTTPError as exc:
    check("坏 CIF 400", exc.code == 400)

print("=== /api/xrd/compare ===")
# 用一条 2θ 数据构造可比对的实测谱
xr = os.path.join(tempfile.gettempdir(), "_xrd_api.csv")
with io.open(xr, "w", encoding="utf-8") as f:
    f.write("2theta,Intensity\n")
    for i in range(1200):
        t = 10 + i * (70.0 / 1200)
        y = 20 + 80 * math.exp(-((t - 28.3) ** 2) / 0.02) + 45 * math.exp(-((t - 40.1) ** 2) / 0.02)
        f.write("%.3f,%.2f\n" % (t, y))
post("/api/add", {"paths": [xr]})
post("/api/active", {"path": xr})
_t0 = time.time()
_st, cb2, _ = get("/api/xrd/compare?tol=0.4")
jc2 = json.loads(cb2.decode("utf-8"))
_first = time.time() - _t0
check("比对返回 r", 0.0 <= (jc2.get("r") or 0) <= 1.0, jc2.get("r"))
check("比对有命中数", isinstance(jc2.get("hit"), int), jc2.get("hit"))
check("比对有 verdict", jc2.get("verdict") in ("good", "partial", "poor"), jc2.get("verdict"))
check("matches 带 hkl",
      all("h" in m and "pred" in m for m in jc2.get("matches", [])),
      (jc2.get("matches") or [{}])[0])
_st, cp, cct = get("/api/xrd/compare?tol=0.4&fmt=png")
check("比对出 PNG", cp[:4] == bytes([137, 80, 78, 71]), cct)
_t1 = time.time()
_st, _, _c = get("/api/xrd/compare?tol=0.4")
_cached = time.time() - _t1
check("结果有缓存（第二次 < 2 s）", _cached < 2.0, round(_cached, 3))
# 收拾干净：把临时 XRD 文件移出列表，否则后面的 /api/remove 断言会看到残留
post("/api/remove", {"path": xr})
post("/api/active", {"path": tmp})

print("=== /api/batch ===")
bs = os.path.join(tempfile.gettempdir(), "_batch_out")
_st, bb = post("/api/batch/start", {"paths": [tmp, xr], "formats": ["csv", "png"],
                                    "out": bs})
check("批次已启动", bb.get("running") is True and bb.get("total") == 2, bb.get("total"))
_deadline = time.time() + 30
bsnap = bb
while time.time() < _deadline:
    _st, sb, _ = get("/api/batch/status")
    bsnap = json.loads(sb.decode("utf-8"))
    if not bsnap.get("running"):
        break
    time.sleep(0.2)
check("批次跑完", bsnap.get("running") is False, bsnap.get("running"))
check("全部成功", bsnap.get("done") == 2 and bsnap.get("failed") == 0,
      (bsnap.get("done"), bsnap.get("failed")))
check("产物落盘", any(os.path.exists(os.path.join(bs, f))
                     for f in os.listdir(bs)) if os.path.isdir(bs) else False,
      os.listdir(bs) if os.path.isdir(bs) else None)
post("/api/batch/cancel", {})
check("取消后仍是停止态", json.loads(get("/api/batch/status")[1].decode("utf-8")).get("running") is False)

print("=== /api/report ===")
_st, rb, _ = get("/api/report")
jr = json.loads(rb.decode("utf-8"))
rp = jr.get("path") or ""
check("报告落盘", os.path.isfile(rp) and jr.get("bytes", 0) > 5000, rp.split(os.sep)[-1])
check("报告是 HTML", rp.endswith(".html"))
_html = io.open(rp, encoding="utf-8").read() if os.path.isfile(rp) else ""
check("图已内嵌", "data:image/png;base64," in _html)
check("含峰表", "峰表" in _html and "半高全宽" in _html)

print("=== /api/mineral | /api/tool ===")
_st, mb, _ = get("/api/mineral?q=" + urllib.parse.quote("石英"))
jm = json.loads(mb.decode("utf-8"))
check("矿物库命中", jm.get("count", 0) > 0, jm.get("count"))
_mit = (jm.get("items") or [{}])[0]
check("矿物记录有中英文与峰",
      _mit.get("cn") == "石英" and _mit.get("en") == "Quartz" and _mit.get("bands"),
      (_mit.get("cn"), len(_mit.get("bands") or [])))
check("最强峰 464", abs(float(_mit["bands"][0]["x"]) - 464.0) < 1.0,
      _mit["bands"][0])

# 定量：用临时标定表
cal = os.path.join(tempfile.gettempdir(), "_cal.csv")
with io.open(cal, "w", encoding="utf-8") as f:
    f.write("浓度,响应\n1,12.4\n2,24.1\n4,49.2\n8,97.6\n")
_st, qb, _ = get("/api/tool?name=quant&cal=%s&y=97.6"
                 % urllib.parse.quote(cal))
jq = json.loads(qb.decode("utf-8"))
check("标定 R² 接近 1", jq.get("r2", 0) > 0.999, jq.get("r2"))
check("反推浓度合理", 7.0 < (jq.get("predict") or {}).get("x", 0) < 9.0,
      (jq.get("predict") or {}).get("x"))

print("=== /api/structure/measure ===")
_st, sm, _ = get("/api/structure?w=400&h=300&meta=1")
jsm = json.loads(sm.decode("utf-8"))
check("结构 meta 带原子", len((jsm.get("geom") or {}).get("atoms") or []) > 0,
      len((jsm.get("geom") or {}).get("atoms") or []))
check("meta 带 png", (jsm.get("png") or "")[:4] == "iVBO")
_a = (jsm.get("geom") or {}).get("atoms") or []
_i0, _i1 = (_a[0]["i"], _a[1]["i"]) if len(_a) > 1 else (0, 1)
_st, m2, _ = get("/api/structure/measure?i=%d&j=%d" % (_i0, _i1))
jm2 = json.loads(m2.decode("utf-8"))
check("能量出键长", isinstance(jm2.get("d12"), (int, float)) and jm2["d12"] > 0,
      jm2.get("d12"))
_st, m3, _ = get("/api/structure/measure?i=%d&j=%d&k=%d" % (_i0, _i1, _a[2]["i"] if len(_a) > 2 else 2))
jm3 = json.loads(m3.decode("utf-8"))
check("能量出键角", 0 <= (jm3.get("angle") or -1) <= 180, jm3.get("angle"))

print("=== /api/health ===")
_st, hb, _ = get("/api/health")
jh = json.loads(hb.decode("utf-8"))
check("自检有版本", bool(jh.get("version")), jh.get("version"))
check("数据目录可写", jh.get("writable") is True, jh.get("writable"))
check("自检报告库数量", isinstance(jh.get("refs"), int) and jh["refs"] >= 0,
      jh.get("refs"))

print("=== /api/table ===")
st, body, _ = get("/api/table?rows=5")
jt = json.loads(body.decode("utf-8"))
check("表头返回", jt.get("header") == ["shift", "val"], jt.get("header"))
check("行数不超过请求", 0 < jt.get("shown", 0) <= 5, jt.get("shown"))
check("行宽与表头一致",
      all(len(r) == len(jt.get("header") or []) for r in jt.get("rows", [])),
      (jt.get("rows") or [])[:1])

print("=== /api/remove ===")
st, jr = post("/api/remove", {"path": tmp})
check("移除后列表为空", jr.get("files") == [], jr.get("files"))
check("当前文件被清空", jr.get("active") is None, jr.get("active"))
post("/api/add", {"paths": [tmp]})

print("=== /api/theme ===")
st, j = post("/api/theme", {"name": "dark"})
check("切到深色", j.get("theme") == "dark", j.get("theme"))
check("状态同步", STATE["theme"] == "dark")
post("/api/theme", {"name": "light"})

# 还原用户的会话文件（放 atexit：测试末尾还有请求会触发 save_session，早写会被覆盖）
if _SESS_BAK is not None:
    import atexit

    def _restore_session():
        try:
            os.makedirs(os.path.dirname(_SESS), exist_ok=True)
            io.open(_SESS, "w", encoding="utf-8").write(_SESS_BAK)
        except Exception:      # noqa: BLE001
            pass

    atexit.register(_restore_session)

print("=== 错误契约 ===")
post("/api/clear", {})          # 先清空，才有“无当前文件”的状态
try:
    get("/api/preview")
    check("无文件时应 4xx", False)
except urllib.error.HTTPError as exc:
    payload = json.loads(exc.read().decode("utf-8"))
    check("无文件时 400", exc.code == 400)
    check("错误体含 error", "error" in payload, payload)
except Exception as exc:      # noqa: BLE001
    check("异常类型", False, type(exc).__name__)

try:
    post("/api/nope", {})
    check("未知路由 404", False)
except urllib.error.HTTPError as exc:
    check("未知路由 404", exc.code == 404)

httpd.shutdown()
print("\n接口自测：通过 %d 项，失败 %d 项" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)
