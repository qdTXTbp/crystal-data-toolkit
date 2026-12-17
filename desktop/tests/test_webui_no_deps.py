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
pages = {"index.html":"app-v5-live.js","index-legacy.html":"app.js"}
def read_local(name):
    with io.open(os.path.join(WEBUI,name),encoding="utf-8") as f:
        return f.read()
html = "\n".join(read_local(page) for page in pages)
js = "\n".join(read_local(script) for script in pages.values())
js += "\n"+"\n".join(re.findall(r"<script>(.*?)</script>",html,re.S|re.I))

print("=== 文件清单 ===")
check("仅含当前与经典界面的本地入口", files == sorted([*pages,*pages.values()]), files)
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
for page,script in pages.items():
    tags = re.findall(r"<script\b[^>]*\bsrc\s*=\s*['\"]?([^\s'\">]+)",read_local(page),re.I)
    check(page + " 只引对应本地脚本", tags == [script],tags)
    check(page + " 蓝白主题", all(k in read_local(page) for k in
          ("--panel:#fff;","--accent:#1758d1;","--accentbg:#e5efff;")))
print("\nWeb 前端约束自测：通过 %d 项，失败 %d 项" % (ok[0], ok[1]))
sys.exit(1 if ok[1] else 0)
