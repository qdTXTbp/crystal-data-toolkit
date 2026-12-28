# -*- coding: utf-8 -*-
"""界面调用的每个端点，后端必须真的有。

为什么需要这条守卫：
  · 第 3 轮发现界面的"分峰拟合"打的是 /api/analysis/fit —— 后端根本没这个路由，
    界面上只会显示一段 HTML 404，用户看到的是"点了没反应"。
  · 这类错误编译不报、flutter analyze 不报，只有真点了才会发现。

做法：静态解析两端源码，把"界面引用的 /api/... 路径"和"后端 ROUTES 注册的路径"对比。
"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER = os.path.join(ROOT, "server")
DART_DIR = os.path.join(ROOT, "flutter_ui", "lib")

fails = []


def check(label, cond, extra=""):
    if cond:
        print("[OK]   " + label)
    else:
        print("[FAIL] " + label + ("  " + extra if extra else ""))
        fails.append(label)


def server_paths():
    out = set()
    for name in os.listdir(SERVER):
        if not (name.startswith("routes_") and name.endswith(".py")):
            continue
        text = io.open(os.path.join(SERVER, name), encoding="utf-8", errors="replace").read()
        # ROUTES = {("GET", "/api/xxx"): handler, ...}
        out |= set(re.findall(r'\(\s*"(?:GET|POST)"\s*,\s*"(/api/[A-Za-z0-9_/\-]+)"\s*\)', text))
    return out


def ui_paths():
    out = set()
    for base, _dirs, files in os.walk(DART_DIR):
        for name in files:
            if not name.endswith(".dart"):
                continue
            text = io.open(os.path.join(base, name), encoding="utf-8", errors="replace").read()
            # Resolve the prefix declaration into complete endpoint literals.
            # A direct call to the prefix itself must still be caught.
            prefix = "static const base = '/api/desktop';"
            if prefix in text:
                text = text.replace(prefix, "").replace("$base/", "/api/desktop/")
                # The saved result buttons dispatch csv/json in a loop,
                # and the project command invokes report directly.
                dynamic = "/api/desktop/project/$kind"
                if dynamic in text:
                    loop = re.search(r"for \(final kind in \[([^\]]+)\]\)\s*TextButton\.icon", text)
                    kinds = set(re.findall(r"_export\('([a-z]+)'\)", text))
                    if loop:
                        kinds.update(re.findall(r"'([a-z]+)'", loop[1]))
                    check("结果与报告导出入口齐全", {"csv", "json", "report"} <= kinds)
                    out.update("/api/desktop/project/" + kind for kind in kinds)
                    text = text.replace(dynamic, "")
            # Expand the shared structure save helper at its call sites.
            # A new nonliteral argument must be audited, never silently skipped.
            model_path = "/api/structure/$kind"
            if model_path in text:
                args = re.findall(r"_exportModel\(\s*([^,]+),", text)
                kinds = set()
                for value in args:
                    if value.strip() == "String kind":
                        continue
                    literal = re.fullmatch(r"'([A-Za-z0-9_-]+)'", value.strip())
                    if not literal:
                        check("结构导出路径必须明确", False, value[:60])
                    else:
                        kinds.add(literal[1])
                out.update("/api/structure/" + kind for kind in kinds)
                text = text.replace(model_path, "")
            # A URI prefix comparison is not a request. Keep literal calls
            # to the same path (including trailing slashes) under test.
            text = re.sub(r"\.path\.startsWith\(\s*'/api/[A-Za-z0-9_/-]+/'\s*\)", "", text)
            out |= set(re.findall(r"'(/api/[A-Za-z0-9_/\-]+)", text))
    return out


def main():
    srv = server_paths()
    ui = ui_paths()
    # 拼图已独立为带预览和保存确认的对话框，入口可能来自多个 Dart 文件。
    check("结构模型、旋转、出版与拼图入口齐全",
          all("/api/structure/" + kind in ui for kind in ("export", "anim", "figure", "panels")))

    check("后端注册了端点（%d 个）" % len(srv), len(srv) > 30)
    check("界面引用了端点（%d 个）" % len(ui), len(ui) > 20)

    missing = sorted(p for p in ui if p not in srv)
    check("界面引用的端点后端全都存在", not missing,
          "缺失: " + ", ".join(missing) if missing else "")

    # 反过来：后端有但界面没用到，只做提示，不算失败
    unused = sorted(p for p in srv if p not in ui)
    if unused:
        print("        （后端有、界面未用: %d 个）" % len(unused))

    # 关键端点逐个点名，防止"整个路由文件没注册"这种低级错误
    for must in ("/api/health", "/api/state", "/api/preview", "/api/fit",
                 "/api/peaks", "/api/chart", "/api/export", "/api/table",
                 "/api/mineral", "/api/rruff", "/api/molecule", "/api/mol",
                 "/api/structure/edit", "/api/structure/export"):
        check("关键端点存在: " + must, must in srv)


    # 文件选择器的 kind 覆盖：界面用到的都要有分支
    import re as _re
    files_py = io.open(os.path.join(SERVER, "routes_files.py"),
                       encoding="utf-8").read()
    for kind in ("spectrum", "cif", "dir", "csv"):
        ok = ('kind == "%s"' % kind in files_py) or (kind == "spectrum")
        check("文件选择器支持 kind=" + kind, ok)

    print()
    if fails:
        print("TOTAL FAIL=%d" % len(fails))
        return 1
    print("TOTAL FAIL=0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
