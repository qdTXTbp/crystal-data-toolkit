# -*- coding: utf-8 -*-
"""webui/ 不许引框架、不许引外部资源。

硬约束（用户明确要求）：前端是原生 HTML/CSS/JS，无框架、无构建、可离线。
这条测试就是把它钉住——有人哪天加了个 CDN 或 React，会立刻红。
"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEBUI = os.path.join(ROOT, "webui")
ok = [0, 0]


def check(label, cond, extra=""):
    if cond:
        ok[0] += 1
        print("  [OK] %s %s" % (label, extra))
    else:
        ok[1] += 1
        print("  [FAIL] %s %s" % (label, extra))


files = sorted(f for f in os.listdir(WEBUI) if os.path.isfile(os.path.join(WEBUI, f)))
html = io.open(os.path.join(WEBUI, "index.html"), encoding="utf-8").read()
js = io.open(os.path.join(WEBUI, "app.js"), encoding="utf-8").read()

print("=== 文件清单 ===")
check("只有 index.html 与 app.js", files == ["app.js", "index.html"], files)
check("没有 node_modules", not os.path.isdir(os.path.join(WEBUI, "node_modules")))
check("没有 package.json", not os.path.exists(os.path.join(WEBUI, "package.json")))

print("=== 无外部资源 ===")
check("HTML 无 http(s) 外链", not re.search(r"https?://", html),
      re.findall(r"https?://[^\s\"']+", html)[:3])
check("HTML 无 CDN 字样", not re.search(r"cdn|unpkg|jsdelivr|googleapis", html, re.I))
check("JS 无 http(s) 外链", not re.search(r"https?://", js))
check("JS 无 import/require",
      not re.search(r"(^|\n)\s*(import\s|import\(|require\()", js))
check("JS 无框架全局", not re.search(r"\b(React|Vue|angular|jQuery|window\.\$)\b", js))

print("=== 只调本机接口 ===")
paths = set(re.findall(r'"(/api/[a-z-]*)', js))
check("接口都在 /api/ 下", bool(paths), sorted(paths))
check("没有绝对地址的接口", not re.search(r'https?://[^"]*/api/', js))

print("=== 无构建步骤 ===")
check("没有 .jsx/.ts/.vue 源文件",
      not [f for f in os.listdir(WEBUI) if f.endswith((".jsx", ".ts", ".tsx", ".vue", ".svelte"))])
check("HTML 只引本地 app.js",
      html.count("<script src=") == 1 and 'src="app.js"' in html,
      re.findall(r"<script[^>]*>", html))

print("\nWeb 前端约束自测：通过 %d 项，失败 %d 项" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)
