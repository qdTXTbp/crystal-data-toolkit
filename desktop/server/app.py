# -*- coding: utf-8 -*-
"""HTTP 外壳：静态页 + 路由表。路由函数返回 dict 走 JSON，返回 bytes 走 PNG。"""
import json
from hmac import compare_digest
import threading
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

from . import (
    routes_analysis, routes_batch, routes_chart, routes_export,
    routes_files, routes_health, routes_manual, routes_mineral, routes_ops,
    routes_mol, routes_molecule, routes_online, routes_plot, routes_render,
    routes_report, routes_desktop,
    routes_lists, routes_struct_edit, routes_struct_pick,
    routes_rruff, routes_structure, routes_sys, routes_table_export, routes_tools,
)
from .core import WEBUI

ROUTES = {}
ROUTES.update(routes_files.ROUTES)
ROUTES.update(routes_plot.ROUTES)
ROUTES.update(routes_chart.ROUTES)
ROUTES.update(routes_export.ROUTES)
ROUTES.update(routes_structure.ROUTES)
ROUTES.update(routes_struct_edit.ROUTES)
ROUTES.update(routes_struct_pick.ROUTES)
ROUTES.update(routes_lists.ROUTES)
ROUTES.update(routes_table_export.ROUTES)
ROUTES.update(routes_rruff.ROUTES)
ROUTES.update(routes_online.ROUTES)
ROUTES.update(routes_batch.ROUTES)
ROUTES.update(routes_report.ROUTES)
ROUTES.update(routes_ops.ROUTES)
ROUTES.update(routes_render.ROUTES)
ROUTES.update(routes_molecule.ROUTES)
ROUTES.update(routes_mol.ROUTES)
ROUTES.update(routes_tools.ROUTES)
ROUTES.update(routes_mineral.ROUTES)
ROUTES.update(routes_manual.ROUTES)
ROUTES.update(routes_sys.ROUTES)
ROUTES.update(routes_health.ROUTES)
ROUTES.update(routes_analysis.ROUTES)
ROUTES.update(routes_desktop.ROUTES)


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=WEBUI, **kw)

    def log_message(self, *a):
        pass

    def _send(self, code, ctype, body):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        # no-store 会让 Chromium/WebView2 偶发不绘制图片，用可重验证的缓存头
        self.send_header("Cache-Control", "public, max-age=0, must-revalidate")
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:      # noqa: BLE001
            pass

    def _json(self, obj, code=200):
        self._send(code, "application/json; charset=utf-8",
                   json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def _run(self, fn, arg):
        try:
            if self.headers.get("X-Crystal-Export") == "choose":
                from .export_destination import run_interactive, ExportCancelled
                try:
                    out = run_interactive(self.command, urlparse(self.path).path, fn, arg)
                except ExportCancelled:
                    return self._json({"cancelled": "export"}, 409)
            else:
                out = fn(arg)
        except Exception as exc:      # noqa: BLE001
            return self._json({"error": "%s: %s" % (type(exc).__name__, exc)}, 400)
        if isinstance(out, (bytes, bytearray)):
            return self._send(200, "image/png", bytes(out))
        return self._json(out)

    def _allow_api(self):
        token = getattr(self.server, "desktop_token", "")
        received = self.headers.get("X-Crystal-Desktop", "")
        if token and not compare_digest(token.encode(), received.encode()):
            self._json({"error": "请通过晶体数据处理工具的窗口操作。"}, 403)
            return False
        return True

    def do_GET(self):
        u = urlparse(self.path)
        if u.path.startswith("/fonts/"):
            from workbench.sc_fonts import ui_font_asset
            font = ui_font_asset(u.path)
            if font:
                return self._send(200, "font/ttf", font.read_bytes())
            return self._json({"error": "字体资源不存在。"}, 404)
        fn = ROUTES.get(("GET", u.path))
        if fn is not None:
            if not self._allow_api():
                return
            params = parse_qs(u.query)
            if u.path == "/api/desktop/project/publication" and "footnote" not in params:
                # Explicitly clearing an inherited batch note differs from omitting it.
                if "footnote" in parse_qs(u.query, keep_blank_values=True):
                    params["footnote"] = [""]
            return self._run(fn, params)
        return super().do_GET()

    def do_POST(self):
        u = urlparse(self.path)
        fn = ROUTES.get(("POST", u.path))
        if fn is not None:
            if not self._allow_api():
                return
            n = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(n) or b"{}")
            except Exception:      # noqa: BLE001
                body = {}
            if (u.path == "/api/desktop/references" and isinstance(body, dict)
                    and (body.get("action") in ("resume","website") or body.get("interactive") is True)
                    and not getattr(self.server, "desktop_token", "")):
                return self._json({"error": "官网授权接续仅在桌面会话中可用。"}, 403)
            if (u.path == "/api/desktop/references" and isinstance(body, dict)
                    and (body.get("action") == "rruff" or body.get("includeFiles") is True)
                    and not getattr(self.server, "desktop_token", "")):
                return self._json({"error": "RRUFF 取件仅在桌面会话中可用。"}, 403)
            if (u.path == "/api/desktop/instruments/profiles" or
                    (u.path == "/api/desktop/instruments/inbox" and isinstance(body, dict) and "profile" in body)):
                if not getattr(self.server, "desktop_token", ""):
                    return self._json({"error": "本机仪器档案仅在桌面会话中可用。"}, 403)
            return self._run(fn, body)
        return self._json({"error": "not found"}, 404)


def make_handler():
    return Handler


def serve(port=0, token=""):
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    httpd.desktop_token = token
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]
