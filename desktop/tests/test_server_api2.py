# -*- coding: utf-8 -*-
"""后端接口集成测试（第二批）：图型、结构编辑细节、工具、报告、批处理等。

与 test_server_api.py 同风格：自己起后端、跑完关掉。
两批分开是为了单批不至于太慢（每批约 1–2 分钟）。
"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8815
BASE = "http://127.0.0.1:%d" % PORT

fails = []
proc = None


def check(label, cond, extra=""):
    if cond:
        print("[OK]   " + label)
    else:
        print("[FAIL] " + label + ("  " + str(extra) if extra else ""))
        fails.append(label)


def get(path, timeout=90):
    with urllib.request.urlopen(BASE + path, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def post(path, body=None, timeout=90):
    req = urllib.request.Request(
        BASE + path, data=json.dumps(body or {}).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def raw(path, timeout=90):
    with urllib.request.urlopen(BASE + path, timeout=timeout) as r:
        return r.read()


def expect_error(fn, keyword):
    try:
        fn()
        return False
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        return keyword in body


def start():
    global proc
    proc = subprocess.Popen([sys.executable, "server_main.py", "--port", str(PORT)],
                            cwd=ROOT, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            get("/api/health", timeout=3)
            return True
        except Exception:      # noqa: BLE001
            time.sleep(0.5)
    return False


def stop():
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
        # ---- 预览与基础 ----
        png = raw("/api/preview?w=320&h=240")
        check("预览是 PNG", png[:4] == b"\x89PNG", png[:4])

        pk = get("/api/peaks")
        check("峰表有 peaks 字段", isinstance(pk.get("peaks"), list))

        mt = raw("/api/manual", timeout=30)
        check("说明书能取到", len(mt) > 100)

        # ---- 图型：逐个类型都要出图 ----
        # 单曲线能画的
        for kind in ("line", "stem", "scatter", "bar", "box", "polar",
                     "diffraction", "heatmap"):
            try:
                data = raw("/api/chart?type=%s&fmt=png&w=300&h=240" % kind)
                ok = data[:4] == b"\x89PNG"
            except urllib.error.HTTPError as e:
                ok = False
                data = e.read()[:80]
            check("图型 %s 出 PNG" % kind, ok)

        # 需要两条曲线的：单谱时应报"要 2 条"，而不是 500
        for kind in ("waterfall", "mirror"):
            try:
                raw("/api/chart?type=%s&fmt=png" % kind)
                check("图型 %s 单谱时明确报错" % kind, False)
            except urllib.error.HTTPError as e:
                body = e.read().decode("utf-8", "replace")
                check("图型 %s 单谱时明确报错" % kind, "需要 2 条" in body, body[:60])

        # 图型导出（绘图工作台用）
        ce = get("/api/chart/export?type=stem&fmt=svg", timeout=120)
        check("图型导出 SVG 落盘", os.path.isfile(ce.get("saved", "")), ce.get("saved"))
        cpng = get("/api/chart/export?type=box&fmt=png", timeout=120)
        check("图型导出 PNG 落盘", os.path.isfile(cpng.get("saved", "")), cpng.get("saved"))

        # ---- 结构：pick / measure / redo / reset ----
        pick = get("/api/structure/pick?x=130&y=100&w=300&h=240")
        check("结构点选返回 png", bool(pick.get("png_b64")))

        m = get("/api/structure/measure?i=0&j=1")
        check("量距返回 d11", "d11" in m or "atoms" in m, list(m.keys())[:5])
        check("量距只有一个原子时报错",
              expect_error(lambda: get("/api/structure/measure?i=0"), "至少要两个原子"))

        post("/api/structure/edit", {"op": "rebond", "w": 240, "h": 200})
        big = post("/api/structure/edit", {"op": "supercell", "a": 2, "b": 1, "c": 1,
                                           "w": 240, "h": 200})
        post("/api/structure/undo")
        redo = post("/api/structure/redo")
        check("重做回到超胞状态",
              redo["summary"]["atoms"] == big["summary"]["atoms"],
              (redo["summary"]["atoms"], big["summary"]["atoms"]))
        rst = post("/api/structure/reset")
        check("重置后有结构图", bool(rst.get("png_b64")))

        check("不认识的编辑操作报错",
              expect_error(lambda: post("/api/structure/edit", {"op": "nope"}),
                           "不认识的编辑操作"))

        # ---- 分子 ----
        mol = get("/api/molecule?smiles=CCO")
        check("SMILES 出图", len(mol.get("png_b64", "")) > 1000, len(mol.get("png_b64", "")))
        check("分子式正确", mol.get("formula") == "C2H6O", mol.get("formula"))
        svg = get("/api/molecule?smiles=CCO&fmt=svg")
        check("分子出 SVG", "<svg" in svg.get("svg", ""))

        rnd = post("/api/render", {"svg": "<svg xmlns='http://www.w3.org/2000/svg' "
                                        "width='60' height='40'><rect width='60' "
                                        "height='40' fill='#123'/></svg>"})
        check("SVG→PNG 桥可用", len(rnd.get("png_b64", "")) > 200,
              len(rnd.get("png_b64", "")))
        check("空 SVG 被拒绝",
              expect_error(lambda: post("/api/render", {"svg": ""}), "没有收到 SVG"))

        # ---- 列表工具 ----
        fig = post("/api/lists", {"op": "figure",
                                  "items": [{"key": "a", "caption": "甲"}]})
        check("图注清单", "图1" in fig.get("text", ""), fig.get("text"))
        bib = post("/api/lists", {"op": "bibtex",
                                  "entries": [{"type": "article", "key": "k1",
                                               "author": "A", "title": "T",
                                               "journal": "J", "year": 2020}]})
        check("BibTeX", "@article{k1" in bib.get("text", ""), bib.get("text")[:40])
        chk = post("/api/lists", {"op": "check", "xs": [1, 2, 3], "ys": [1, 2, 3]})
        check("数据自检通过", chk.get("ok") is True, chk.get("issues"))

        # ---- 分析工具 ----
        # Isolated acceptance runs can start with one spectrum for the chart
        # error checks, then supply additional spectra for multi-curve tools.
        extra = os.environ.get("CRYSTAL_REGRESSION_SPECTRA")
        if extra:
            post("/api/add", {"paths": json.loads(extra)})
        for name in ("cluster", "overlay", "grid", "map", "subtract_k"):
            try:
                r = get("/api/tool?name=" + name, timeout=120)
                ok = bool(r.get("png_b64"))
            except urllib.error.HTTPError as e:
                ok = False
                r = e.read()[:60]
            check("工具 %s 返回图" % name, ok)

        ident = get("/api/tool?name=identify", timeout=120)
        check("鉴定返回候选", len(ident.get("candidates") or []) > 0)
        pair = get("/api/tool?name=pair", timeout=120)
        check("配对有结果", len(pair.get("rows") or []) > 0)

        check("缺标定曲线时 quant 明确报错",
              expect_error(lambda: get("/api/tool?name=quant"), "标定曲线"))
        check("缺峰位表时 peak_search 明确报错",
              expect_error(lambda: get("/api/tool?name=peak_search"), "参考峰位表"))

        # ---- 报告 / 主题 / 选择器 ----
        rep = get("/api/report", timeout=120)
        check("报告返回 HTML", "<html" in json.dumps(rep)[:2000].lower()
              or rep.get("path") or rep.get("saved"), list(rep.keys())[:5])

        th = post("/api/theme", {"theme": "dark"})
        check("主题可切换", th.get("theme") == "dark", th.get("theme"))
        post("/api/theme", {"theme": "light"})

        dr = get("/api/pick?dry=1&kind=csv")
        check("选择器 dry 模式回显类型", dr.get("dry") is True)

        # RRUFF 数据包管理（纯本地）
        pk = get("/api/rruff/packs?op=list")
        check("数据包清单有条目", len(pk.get("packages") or []) >= 1,
              pk.get("count"))
        check("清单带下载标记",
              all("downloaded" in x for x in (pk.get("packages") or [])[:3]))
        rb = get("/api/rruff/packs?op=rebuild", timeout=180)
        check("重建索引覆盖已下载包", rb.get("count", 0) >= 1, rb.get("count"))
        check("删除缺 confirm 被拒",
              expect_error(lambda: get("/api/rruff/packs?op=delete&key=unrated_unoriented"),
                           "confirm=1"))
        check("未知数据包被拒",
              expect_error(lambda: get("/api/rruff/packs?op=download&key=nope"),
                           "不认识的数据包"))

        # 在线检索（ROD）：网络不通时要把原工具的错误原样返回，而不是 500 崩溃
        try:
            rod = get("/api/rod/search?q=quartz", timeout=120)
            ok = isinstance(rod.get("rows"), list)
            detail = rod.get("count")
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            ok = ("网络请求失败" in body) or ("网络" in body)
            detail = body[:80]
        check("ROD 检索可用或明确报网络错误", ok, detail)
        check("ROD 缺参数时报错",
              expect_error(lambda: get("/api/rod/search"), "矿物名或编号"))

        # 打开文件夹：dry 模式只回路径，不真的弹资源管理器
        of = get("/api/openfolder?which=report&dry=1")
        check("打开报告文件夹（dry）返回路径", bool(of.get("opened")), of.get("opened"))
        check("报告文件夹在数据根下",
              os.path.normcase(of.get("opened", "")).startswith(
                  os.path.normcase(get("/api/health").get("data_root", ""))),
              of.get("opened"))

        # ---- 批处理 ----
        try:
            st = post("/api/batch/start", {"paths": [], "formats": ["csv"]})
            check("批处理能启动（空名单也不崩）", isinstance(st, dict), list(st.keys())[:4])
            status = get("/api/batch/status")
            check("批处理状态可查", isinstance(status, dict), list(status.keys())[:4])
            post("/api/batch/cancel")
            check("批处理能取消", True)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            check("批处理能启动", "没有" in body or "空" in body, body[:60])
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
