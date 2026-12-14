# -*- coding: utf-8 -*-
"""统一入口：一个开关选择界面。

    python launcher.py                 → 旧 Tkinter 界面（默认，保持习惯）
    python launcher.py --ui web        → v5 Web 界面（WebView2 窗口）
    python launcher.py --ui web --browser → Web 界面但用系统浏览器打开

其余参数原样透传给各自的界面（Tk 版用于命令行模式）。
"""
import sys


def parse(argv):
    """拆出 --ui，返回 (ui, 其余参数)。"""
    ui = "tk"
    rest = []
    i = 0
    while i < len(argv):
        if argv[i] == "--ui" and i + 1 < len(argv):
            ui = argv[i + 1]
            i += 2
            continue
        rest.append(argv[i])
        i += 1
    if ui not in ("tk", "web"):
        raise SystemExit("--ui 只能是 tk 或 web，收到：%s" % ui)
    return ui, rest


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    ui, rest = parse(argv)
    if ui == "web":
        import webapp
        return webapp.main(rest)

    import jws2csv
    sys.argv = ["jws2csv.py"] + rest
    return jws2csv.main()


if __name__ == "__main__":
    sys.exit(main())
