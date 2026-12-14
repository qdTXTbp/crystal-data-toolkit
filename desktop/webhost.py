# -*- coding: utf-8 -*-
"""兼容层：真正的实现在 server/ 包里（见 docs/重构计划.md 的 P0）。

保留这个文件是为了 python -m webhost 与老脚本仍能用。
"""
from server.app import Handler, serve   # noqa: F401

if __name__ == "__main__":
    import time

    httpd, port = serve(0)
    print("serving on http://127.0.0.1:%d" % port)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
