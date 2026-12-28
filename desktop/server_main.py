# -*- coding: utf-8 -*-
"""打包用的后端入口：起服务、打印端口、常驻。

Flutter 前端传入桌面会话令牌后，以子进程方式拉起：
    CrystalServer.exe --port 0 --watch-parent
stdout 第一行就是 "PORT <实际端口>"，前端读它来拼 API 地址。
"""
import argparse
import os
import sys
import threading


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv in (["--mcp"], ["--mcp-readonly"]):
        # StdIO mode is separate from the HTTP service and its private token.
        from workbench.mcp_server import serve
        return serve(readonly=argv == ["--mcp-readonly"])
    if argv == ["--visa-status-worker"]:
        from workbench.visa_status_worker import main as status_worker
        return status_worker()
    if argv == ["--spectrum-worker"]:
        from workbench.spectrum_worker import main as spectrum_worker
        return spectrum_worker()
    if argv == ["--extension-worker"]:
        from workbench.extension_worker import main as worker
        return worker()
    ap = argparse.ArgumentParser()
    if "--legacy" in argv:
        ap.error("旧版 Tk 界面已停用，请使用新版工作台。")
    ap.add_argument("--port", type=int, default=0, help="0 = 让系统分配")
    ap.add_argument("--watch-parent", action="store_true")
    args = ap.parse_args(argv)

    # Importing the HTTP routes can already open session data. Check first.
    token = os.environ.get("CRYSTAL_DESKTOP_TOKEN", "")
    if getattr(sys, "frozen", False) and not token.strip():
        ap.error("缺少桌面会话令牌，请从晶体数据处理工具主窗口启动服务。")

    import webhost

    httpd, port = webhost.serve(args.port, token=token)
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
