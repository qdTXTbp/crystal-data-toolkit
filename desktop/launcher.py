# -*- coding: utf-8 -*-
"""源码入口。无参数打开新版 Web 界面，有参转换继续交给命令行。

    python launcher.py
    python launcher.py --ui web --browser
    python launcher.py --batch 数据目录 --out 输出目录
"""
import sys


def parse(argv):
    """拆出 --ui，返回 (ui, 其余参数)。"""
    ui = None
    rest = []
    i = 0
    while i < len(argv):
        if argv[i] == "--legacy":
            raise SystemExit("旧版 Tk 界面已停用，请使用新版工作台。")
        if argv[i] == "--ui":
            if i + 1 >= len(argv) or argv[i + 1] != "web":
                raise SystemExit("--ui 仅支持 web。批转换请直接传入命令行参数。")
            ui = "web"
            i += 2
            continue
        rest.append(argv[i])
        i += 1
    if ui is None:
        ui = "web" if not rest or rest == ["--browser"] else "cli"
    return ui, rest


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    ui, rest = parse(argv)
    if ui == "web":
        import webapp
        return webapp.main(rest)

    import jws2csv
    original = sys.argv
    try:
        sys.argv = ["jws2csv.py"] + rest
        return jws2csv.main()
    finally:
        sys.argv = original


if __name__ == "__main__":
    sys.exit(main())
