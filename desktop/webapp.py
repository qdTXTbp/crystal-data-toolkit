# -*- coding: utf-8 -*-
"""v5 Web 版入口：本地起服务 + 用 WebView2 窗口打开。

用法：  python webapp.py            打开独立窗口（pywebview / WebView2）
        python webapp.py --browser  用系统浏览器打开

旧 Tkinter 界面不受影响：双击原来的 .bat 仍是老界面。
"""
import sys
import threading
import time

import webhost


class Api(object):
    """暴露给 JS 的少量能力：目前只有原生文件选择框。"""

    def __init__(self):
        self.window = None

    def pick_files(self):
        import webview
        if self.window is None:
            return []
        result = self.window.create_file_dialog(
            webview.OPEN_DIALOG, allow_multiple=True,
            file_types=("光谱文件 (*.csv;*.jws;*.spc;*.jdx;*.txt)", "所有文件 (*.*)"))
        if not result:
            return []
        return list(result)


def main(argv=None):
    argv = list(argv or sys.argv[1:])
    httpd, port = webhost.serve(0)
    url = "http://127.0.0.1:%d/" % port
    print("web ui:", url)

    if "--browser" in argv:
        import webbrowser
        webbrowser.open(url)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
        return 0

    try:
        import webview
    except Exception:
        import webbrowser
        print("pywebview 不可用，改用浏览器")
        webbrowser.open(url)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
        return 0

    api = Api()
    win = webview.create_window("晶体数据处理工具", url, width=1500, height=940,
                                min_size=(1100, 700), js_api=api)
    api.window = win
    webview.start()
    httpd.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
