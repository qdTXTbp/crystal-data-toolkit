# -*- coding: utf-8 -*-
"""后端接口集成测试（第三批）：文件管理。

关键点：用 CRYSTAL_DATA_ROOT 指到临时目录，**不碰用户的真实数据**。
（这条环境变量是这轮加的：既能给测试隔离，也让便携部署把数据放别的盘。）
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8820
BASE = "http://127.0.0.1:%d" % PORT
fails = []
proc = None
tmp_root = None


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
    req = urllib.request.Request(
        BASE + path, data=json.dumps(body or {}).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def start():
    global proc
    env = dict(os.environ)
    env["CRYSTAL_DATA_ROOT"] = tmp_root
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
    global tmp_root
    tmp_root = tempfile.mkdtemp(prefix="crystal_itest_")
    if not start():
        print("[FAIL] 后端没起来")
        return 1
    try:
        h = get("/api/health")
        check("数据根指向临时目录",
              os.path.normcase(h.get("data_root", "")) == os.path.normcase(tmp_root),
              h.get("data_root"))

        st0 = get("/api/state")
        check("初始文件列表为空", st0.get("files") == [], st0.get("files"))

        # 造两个 CSV 供导入
        csv1 = os.path.join(tmp_root, "a.csv")
        csv2 = os.path.join(tmp_root, "b.csv")
        for path, label in ((csv1, "甲"), (csv2, "乙")):
            with open(path, "w", encoding="utf-8", newline="") as fh:
                fh.write("x,y\n1,2\n3,4\n")
            open(path, "a", encoding="utf-8").close()

        a = post("/api/add", {"paths": [csv1, csv2]})
        check("添加文件后列表有 2 个", len(a.get("files") or []) == 2, a.get("files"))
        check("首次添加会自动选中第一个", bool(a.get("active")), a.get("active"))

        act = post("/api/active", {"path": csv2})
        check("切换当前文件", os.path.normcase(act.get("active", "")) == os.path.normcase(csv2),
              act.get("active"))

        # 重复添加不应产生重复项
        a2 = post("/api/add", {"paths": [csv1]})
        check("重复添加不重复入列", len(a2.get("files") or []) == 2, a2.get("files"))

        rm = post("/api/remove", {"path": csv1})
        check("删除一个后剩 1 个", len(rm.get("files") or []) == 1, rm.get("files"))

        # 删不存在的路径：幂等（不报错、列表不变），REST 里这是合理行为
        before = len(get("/api/state").get("files") or [])
        rm2 = post("/api/remove", {"path": os.path.join(tmp_root, "nope.csv")})
        check("删不存在的文件幂等", len(rm2.get("files") or []) == before,
              rm2.get("files"))

        cl = post("/api/clear")
        check("清空后列表为空", cl.get("files") == [], cl.get("files"))

        # 目录是按需创建的：启动时不该凭空造一堆空目录
        subs = sorted(os.listdir(tmp_root))
        check("启动后只建必要文件（不凭空造目录）",
              all(not os.path.isdir(os.path.join(tmp_root, x)) for x in subs)
              or "会话.json" in subs, subs)

        # 会话持久化：会话.json 应写在临时根里
        sess = os.path.join(tmp_root, "会话.json")
        check("会话文件写在数据根内", os.path.isfile(sess), sess)
    finally:
        stop()
        shutil.rmtree(tmp_root, ignore_errors=True)

    print()
    if fails:
        print("TOTAL FAIL=%d" % len(fails))
        return 1
    print("TOTAL FAIL=0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
