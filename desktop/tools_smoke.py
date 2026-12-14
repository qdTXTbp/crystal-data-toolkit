# -*- coding: utf-8 -*-
"""打包版冒烟：起 CrystalServer，逐项打接口，打印通过/失败。"""
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request

EXE = r"F:\csv\dist_app\晶体数据处理工具\CrystalServer\CrystalServer.exe"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8911
BASE = "http://127.0.0.1:%d" % PORT
DIR = r"C:\Users\qdTXTbp\Desktop\大学\课题\扫描\L20260917"
CIF = (r"C:\Users\qdTXTbp\Desktop\大学\课题\堇青石\晶体轴向与颜色的关系,晶轴方向与水和铁的关系"
       r"\堇青石_Cordierite_晶体数据包_Crystal_Data_Package\03_CIF_结构文件_CIF"
       r"\堇青石_含水低堇青石_Hydrous_Low_Cordierite_AMCSD0000556_Cohen1977.cif")

ok = fail = 0


def check(name, cond, detail=""):
    global ok, fail
    if cond:
        ok += 1
        print("  [OK] %s %s" % (name, detail))
    else:
        fail += 1
        print("  [FAIL] %s %s" % (name, detail))


def req(path, data=None, timeout=180):
    url = BASE + path
    if data is None:
        r = urllib.request.urlopen(url, timeout=timeout)
    else:
        body = json.dumps(data).encode("utf-8")
        rq = urllib.request.Request(url, data=body,
                                    headers={"Content-Type": "application/json"})
        r = urllib.request.urlopen(rq, timeout=timeout)
    return r.status, r.read()


proc = subprocess.Popen([EXE, "--port", str(PORT)], stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT, cwd=os.path.dirname(EXE))
try:
    deadline = time.time() + 40
    up = False
    while time.time() < deadline:
        try:
            req("/api/state", timeout=3)
            up = True
            break
        except Exception:      # noqa: BLE001
            time.sleep(0.5)
    check("服务启动", up)
    if not up:
        raise SystemExit(1)

    print("== 基础 ==")
    st, body = req("/api/state")
    check("state", b'"version"' in body)
    st, body = req("/api/health")
    h = json.loads(body)
    check("health 可写", h.get("writable") is True, h.get("data_root"))

    print("== 文件 ==")
    st, body = req("/api/add", {"paths": [DIR]})
    j = json.loads(body)
    # 会话里可能已经有了：added=0 也算通过，只要列表里确实有这 19 条
    st, body = req("/api/state")
    files = json.loads(body)["files"]
    check("加文件夹", len([f for f in files if "L20260917" in f["path"]]) >= 19,
          "added=%s，列表里 %d 条" % (j.get("added"),
                                    len([f for f in files if "L20260917" in f["path"]])))
    spectra = [f["path"] for f in files if f["path"].lower().endswith(".jws")]
    check("JWS 全在", len(spectra) >= 19, "%d 条" % len(spectra))
    req("/api/active", {"path": spectra[0]})

    print("== 看图/分析 ==")
    st, body = req("/api/preview?w=600&h=400&meta=1")
    j = json.loads(body)
    check("预览", (j.get("png") or "")[:4] == "iVBO")
    st, body = req("/api/peaks")
    j = json.loads(body)
    check("找峰", len(j.get("peaks") or []) >= 1, j["peaks"][:1])
    st, body = req("/api/fit?lo=400&hi=640&n=2", timeout=300)
    j = json.loads(body)
    check("分峰拟合", j.get("r2") is not None, "R2=%.4f" % (j.get("r2") or 0))

    print("== 导出 ==")
    for fmt in ("png", "svg", "pdf", "csv", "peaks"):
        st, body = req("/api/export?fmt=%s&save=1" % fmt, timeout=180)
        j = json.loads(body)
        p = j.get("path") or ""
        check("导出 " + fmt, os.path.isfile(p), os.path.basename(p))
    st, body = req("/api/report")
    j = json.loads(body)
    check("报告", os.path.isfile(j.get("path") or ""))

    print("== 多谱 ==")
    few = "|".join(spectra[:6])
    q = urllib.parse.quote(few)
    for op in ("average", "subtract", "concat", "similarity"):
        st, body = req("/api/ops?op=%s&paths=%s" % (op, q), timeout=240)
        check(op, b"error" not in body[:40])
    for name in ("overlay", "grid", "cluster", "map"):
        st, body = req("/api/tool?name=%s&paths=%s" % (name, q), timeout=300)
        check(name, b"error" not in body[:40])
    st, body = req("/api/tool?name=identify", timeout=300)
    j = json.loads(body)
    check("鉴定", j.get("total", 0) > 0, (j.get("verdict") or "")[:40])
    st, body = req("/api/mineral?q=" + urllib.parse.quote("石英"))
    j = json.loads(body)
    check("矿物库", j.get("count", 0) > 0, j["items"][0]["en"])

    print("== 批处理 ==")
    st, body = req("/api/batch/start", {"paths": spectra[:3], "formats": ["csv"],
                                        "out": os.path.join(os.path.dirname(EXE), "_smoke_out")})
    for _ in range(60):
        st, body = req("/api/batch/status")
        s = json.loads(body)
        if not s.get("running"):
            break
        time.sleep(0.5)
    check("批处理", s.get("done") == 3 and s.get("failed") == 0,
          "done=%s failed=%s" % (s.get("done"), s.get("failed")))

    print("== 结构 ==")
    st, body = req("/api/cif", {"path": CIF})
    check("载入 CIF", b"path" in body)
    st, body = req("/api/structure?w=500&h=360&meta=1", timeout=180)
    j = json.loads(body)
    atoms = (j.get("geom") or {}).get("atoms") or []
    check("结构渲染", len(atoms) > 20, "%d 个原子" % len(atoms))
    if len(atoms) >= 2:
        st, body = req("/api/structure/measure?i=%d&j=%d"
                       % (atoms[0]["i"], atoms[1]["i"]))
        j = json.loads(body)
        check("键长", (j.get("d12") or 0) > 0, "%.3f Å" % (j.get("d12") or 0))
    st, body = req("/api/xrd?fmt=png", timeout=180)
    check("XRD 模拟", body[:4] == bytes([137, 80, 78, 71]))
finally:
    try:
        proc.terminate()
    except Exception:      # noqa: BLE001
        pass

print("\n冒烟：通过 %d 项，失败 %d 项" % (ok, fail))
sys.exit(0 if fail == 0 else 1)
