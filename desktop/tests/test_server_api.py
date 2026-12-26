# -*- coding: utf-8 -*-
"""后端接口的集成测试（Flutter 版共用的那套 HTTP 接口）。

为什么值得单独写：后端目前除手工 curl 之外没有任何自动化测试，
而 Flutter 端所有功能都压在这 40 个端点上 —— 端点的行为一旦变化，
界面只会表现为"点了没反应"。这里把关键语义固化成断言。

跑法：python3 tests/test_server_api.py
"""
import io
import json
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8799
BASE = "http://127.0.0.1:%d" % PORT

fails = []
proc = None


def check(label, cond, extra=""):
    if cond:
        print("[OK]   " + label)
    else:
        print("[FAIL] " + label + ("  " + str(extra) if extra else ""))
        fails.append(label)


def get(path, timeout=60):
    with urllib.request.urlopen(BASE + path, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def post(path, body=None, timeout=60):
    data = json.dumps(body or {}).encode()
    req = urllib.request.Request(BASE + path, data=data,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def start():
    global proc
    env = dict(os.environ)
    proc = subprocess.Popen([sys.executable, "server_main.py", "--port", str(PORT)],
                            cwd=ROOT, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, env=env)
    for _ in range(60):
        try:
            get("/api/health", timeout=3)
            return True
        except Exception:      # noqa: BLE001
            time.sleep(0.5)
    return False


def stop():
    global proc
    if proc is None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=10)
    except Exception:      # noqa: BLE001
        try:
            proc.kill()
        except Exception:      # noqa: BLE001
            pass


def main():
    if not start():
        print("[FAIL] 后端没起来")
        return 1
    try:
        h = get("/api/health")
        from pathlib import Path
        manifest = (Path(ROOT) / "flutter_ui/pubspec.yaml").read_text(encoding="utf8")
        release = next(s.split()[1].split("+")[0] for s in manifest.splitlines() if s.startswith("version:"))
        # Only the original 5.0 release advertised a two-part version.
        version = h.get("version")
        check("health 与桌面版本一致",
              version == release or (release == "5.0.0" and version == "5.0"), version)
        check("health 带数据根", bool(h.get("data_root")))

        st = get("/api/state")
        check("state 有文件列表", isinstance(st.get("files"), list))

        # 结构：PNG + meta
        png = urllib.request.urlopen(BASE + "/api/structure?w=260&h=200", timeout=60).read()
        check("结构图是 PNG", png[:4] == b"\x89PNG", png[:4])
        meta = get("/api/structure?w=260&h=200&meta=1")
        check("meta 带原子表", isinstance(meta.get("geom", {}).get("atoms"), list)
              and len(meta["geom"]["atoms"]) > 0)

        # 视角参数要真的改变输出
        a = urllib.request.urlopen(BASE + "/api/structure?w=260&h=200&yaw=0", timeout=60).read()
        b = urllib.request.urlopen(BASE + "/api/structure?w=260&h=200&yaw=1.2", timeout=60).read()
        check("yaw 改变渲染结果", a != b)

        # 编辑：超胞翻倍 → 撤销还原
        base_n = post("/api/structure/edit", {"op": "rebond", "w": 240, "h": 200})["summary"]["atoms"]
        big = post("/api/structure/edit", {"op": "supercell", "a": 2, "b": 1, "c": 1,
                                           "w": 240, "h": 200})
        check("超胞后原子数变多", big["summary"]["atoms"] > base_n,
              (base_n, big["summary"]["atoms"]))
        back = post("/api/structure/undo")
        check("撤销后原子数还原", back["summary"]["atoms"] == base_n,
              (base_n, back["summary"]["atoms"]))

        # 重建结构库索引
        ri = post("/api/structure/reindex")
        check("重建索引返回数量", ri.get("ok") is True and ri.get("count", 0) >= 0,
              (ri.get("ok"), ri.get("count")))

        # 导出 CIF
        exp = get("/api/structure/export?fmt=cif&save=1&name=itest")
        check("导出 CIF 落盘", os.path.isfile(exp.get("saved", "")), exp.get("saved"))

        # 表格导出
        # 表格导出要显式给文本文件：当前活动文件可能是 PNG（用户点过别的文件）
        demo = None
        cand = os.path.join(ROOT, "示例数据")
        if os.path.isdir(cand):
            for f in sorted(os.listdir(cand)):
                if f.lower().endswith(".csv"):
                    demo = os.path.join(cand, f)
                    break
        if demo:
            q = urllib.parse.quote(demo)
            tb = get("/api/table/export?fmt=markdown&rows=2&path=" + q)
            check("表格导出是 markdown",
                  tb.get("fmt") == "markdown" and "|" in tb.get("text", ""))
            # Always exercise the binary rejection, including in a fresh profile.
            png_cand = os.path.join(ROOT, "assets", "icon.png")
            assert os.path.isfile(png_cand)
            try:
                get("/api/table/export?fmt=markdown&path=" + urllib.parse.quote(png_cand))
                check("非文本表被拒绝", False)
            except urllib.error.HTTPError as e:
                body = e.read().decode("utf-8", "replace")
                check("非文本表被拒绝", "只支持文本表" in body, body[:60])
            htm = get("/api/table/export?fmt=html&rows=2&path=" + q)
            check("表格导出是 HTML 三线表",
                  "<table" in htm.get("text", "") and "<th>" in htm.get("text", ""))

            # 透视：造一个三列小表
            piv_csv = os.path.join(ROOT, "_pivot_itest.csv")
            with io.open(piv_csv, "w", encoding="utf-8", newline="") as fh:
                fh.write("样品,元素,含量\nA,Si,30\nA,Al,10\nB,Si,20\nB,Al,40\n")
            pq = urllib.parse.quote(piv_csv)
            piv = get("/api/table/pivot?fmt=markdown&path=" + pq)
            check("透视表形状正确", piv.get("shape") == [2, 2], piv.get("shape"))
            check("透视表内容正确", "Si" in piv.get("text", "") and "|" in piv.get("text", ""))
            # 长→宽 / 宽→长
            lw = get("/api/table/reshape?mode=long2wide&fmt=markdown&path=" + pq)
            check("长→宽形状正确", lw.get("rows") == 2 and lw.get("cols") == 3,
                  (lw.get("rows"), lw.get("cols")))

            wide_csv = os.path.join(ROOT, "_wide_itest.csv")
            with io.open(wide_csv, "w", encoding="utf-8", newline="") as fh:
                fh.write("样品,Si,Al,备注\nA,30,10,x\nB,20,40,y\n")
            wq = urllib.parse.quote(wide_csv)
            wl = get("/api/table/reshape?mode=wide2long&fmt=markdown&path=" + wq)
            check("宽→长只展开数值列", wl.get("rows") == 4, wl.get("rows"))
            # 三元图：三列成分表
            ter_csv = os.path.join(ROOT, "_ternary_itest.csv")
            with io.open(ter_csv, "w", encoding="utf-8", newline="") as fh:
                fh.write("An,Ab,Or\n30,50,20\n10,80,10\n50,20,30\n")
            tq = urllib.parse.quote(ter_csv)
            ter = get("/api/chart?type=ternary&path=" + tq)
            check("三元图有 3 个点", ter.get("points") == 3, ter.get("points"))
            check("三元图返回 SVG", "<svg" in ter.get("svg", ""))
            try:
                bad = get("/api/chart?type=ternary&path="
                          + urllib.parse.quote(os.path.join(ROOT, "x.csv")))
                check("三元图缺文件时报错", False)
            except urllib.error.HTTPError as e:
                check("三元图缺文件时报错",
                      "三元图需要" in e.read().decode("utf-8", "replace"))
            try:
                os.remove(ter_csv)
            except Exception:      # noqa: BLE001
                pass

            # 多级表头
            grp_csv = os.path.join(ROOT, "_group_itest.csv")
            with io.open(grp_csv, "w", encoding="utf-8", newline="") as fh:
                fh.write("样品,Si_a,Si_b,Al_a,Al_b\nA,30,31,10,11\nB,20,21,40,41\n")
            gq = urllib.parse.quote(grp_csv)
            gp = get("/api/table/grouped?path=" + gq + "&groups="
                     + urllib.parse.quote("样品:1,Si:2,Al:2"))
            txt = gp.get("text", "")
            check("多级表头有 multicolumn", "\\multicolumn{2}{c}{Si}" in txt, txt[:80])
            check("多级表头列数正确", gp.get("cols") == 5, gp.get("cols"))
            try:
                gp2_err = False
                get("/api/table/grouped?path=" + gq + "&groups="
                    + urllib.parse.quote("样品:1,Si:9"))
            except urllib.error.HTTPError as e:
                gp2_err = "不符" in e.read().decode("utf-8", "replace")
            check("跨列数不符时报错", gp2_err)
            try:
                os.remove(grp_csv)
            except Exception:      # noqa: BLE001
                pass

            try:
                os.remove(wide_csv)
            except Exception:      # noqa: BLE001
                pass

            try:
                os.remove(piv_csv)
            except Exception:      # noqa: BLE001
                pass
        else:
            print("        （跳过表格导出：找不到示例 CSV）")

        # 检索
        mn = get("/api/mineral?q=quartz")
        check("矿物检索有结果", mn.get("count", 0) >= 1)

        # 拟合参数语义
        fit = get("/api/fit?lo=400&hi=600&n=2")
        check("拟合区间被采用", fit.get("range") == [400.0, 600.0], fit.get("range"))

        # 分子：手绘块 → SMILES
        blk = ("drawn\n  t\n\n  3  2  0  0  0  0  0  0  0  0999 V2000\n"
               "    0.0000    0.0000    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0\n"
               "    1.5000    0.0000    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0\n"
               "    1.5000   -1.0000    0.0000 O   0  0  0  0  0  0  0  0  0  0  0  0\n"
               "  1  2  1  0  0  0  0\n  2  3  1  0  0  0  0\nM  END\n")
        mol = post("/api/mol", {"mol": blk})
        check("手绘分子转 SMILES", mol.get("smiles") == "CCO", mol.get("smiles"))

        # 错误路径：缺参数要有明确中文提示
        try:
            big_n = get("/api/fit?lo=400&hi=600&n=99")  # n 会被夹到 8
            check("峰数越界被夹住而不是崩溃", len(big_n.get("peaks") or []) <= 8,
                  len(big_n.get("peaks") or []))
        except urllib.error.HTTPError as e:
            check("峰数越界被夹住而不是崩溃", False, e.read().decode("utf-8", "replace")[:80])

        try:
            post("/api/mol", {"mol": ""})
            check("空 MOL 块报错", False)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            check("空 MOL 块报错", "没有收到 MOL 块" in body, body[:80])
    finally:
        stop()

    print()
    if fails:
        print("TOTAL FAIL=%d" % len(fails))
        return 1
    print("TOTAL FAIL=0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
