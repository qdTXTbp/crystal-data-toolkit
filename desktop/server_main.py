# -*- coding: utf-8 -*-
"""打包用的后端入口：起服务、打印端口、常驻。

被 Flutter 前端以子进程方式拉起：
    CrystalServer.exe --port 0
stdout 第一行就是 "PORT <实际端口>"，前端读它来拼 API 地址。
"""
import argparse
import os
import sys
import threading


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["--legacy"]:
        import jws2csv
        sys.argv = [sys.argv[0], *argv[1:]]
        return jws2csv.main()

    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=0, help="0 = 让系统分配")
    ap.add_argument("--watch-parent", action="store_true")
    args = ap.parse_args(argv)

    import webhost

    httpd, port = webhost.serve(args.port, token=os.environ.get("CRYSTAL_DESKTOP_TOKEN", ""))
    stop = threading.Event()
    if args.watch_parent:
        def wait_parent():
            try:
                sys.stdin.buffer.read(1)
            finally:
                stop.set()

        threading.Thread(target=wait_parent, daemon=True).start()
    print("PORT %d" % port, flush=True)
    try:
        while not stop.wait(0.5):
            pass
    except KeyboardInterrupt:
        pass
    finally:
        try:
            httpd.shutdown()
            httpd.server_close()
        except Exception:      # noqa: BLE001
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
