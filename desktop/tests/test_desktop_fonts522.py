"""Run via python -B tests/run_isolated.py --run test_desktop_fonts522.

HTTP requests use memory streams. Classic Tk runs only on the runner's
inactive desktop and the HTTP modules see only the staged synthetic session.
"""
import ast
from hashlib import file_digest, sha256
from http.client import parse_headers
from io import BytesIO
import json
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

from workbench import sc_fonts


ROOT = Path(__file__).resolve().parents[1]
STAGED = (ROOT == Path.cwd() and ROOT.name.startswith("src-")
          and ROOT.parent.name.startswith("regression-"))
FACES = {400: "CrystalSansSC-Regular.ttf", 600: "CrystalSansSC-SemiBold.ttf",
         700: "CrystalSansSC-Bold.ttf"}


def inactive_test_desktop():
    """Never create a Tk root on the normal desktop, even under discovery."""
    if sys.platform != "win32" or not STAGED:
        return False
    import ctypes as c
    from ctypes import wintypes as w

    user = c.WinDLL("user32")
    user.GetThreadDesktop.restype = w.HANDLE
    handle = user.GetThreadDesktop(c.windll.kernel32.GetCurrentThreadId())
    info = user.GetUserObjectInformationW
    info.argtypes = (w.HANDLE, c.c_int, w.LPVOID, w.DWORD, c.POINTER(w.DWORD))
    name, used, active = c.create_unicode_buffer(128), w.DWORD(), w.BOOL()
    return (bool(handle) and info(handle, 2, name, c.sizeof(name), c.byref(used))
            and re.fullmatch("Compatibility-[0-9a-f]{32}", name.value)
            and info(handle, 6, c.byref(active), c.sizeof(active), c.byref(used)) and not active.value)


class ClassicFonts(unittest.TestCase):
    def test_gui_uses_shared_ui_family_except_data_and_element_symbols(self):
        tree = ast.parse((ROOT / "jws2csv.py").read_bytes())
        gui = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "_run_gui")
        calls = {ast.unparse(node) for node in ast.walk(gui)
                 if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                 and node.func.id in ("configure_tk", "tk_family")}
        self.assertIn("tk_family()", calls)
        self.assertIn("configure_tk(self)", calls)
        for kw in ast.walk(gui):
            if not isinstance(kw, ast.keyword) or kw.arg != "font" or not isinstance(kw.value, ast.Tuple):
                continue
            family = kw.value.elts[0]
            if isinstance(family, ast.Constant):
                self.assertIn(family.value, {"Consolas", "Times New Roman"}, f"line {kw.lineno}")
            else:
                self.assertEqual(ast.unparse(family), "ui_family", f"line {kw.lineno}")

    @unittest.skipUnless(sys.platform == "win32", "Windows private font registration")
    def test_registration_failure_keeps_windows_ui_fallback(self):
        # Do not replace or alter any real fonts to simulate an unavailable face.
        with patch("ctypes.WinDLL") as dll:
            add = dll.return_value.AddFontResourceExW
            add.return_value = 0
            self.assertEqual(sc_fonts.tk_family.__wrapped__(), "Microsoft YaHei UI")
            add.assert_called_once_with(str(sc_fonts.directory() / FACES[400]), 0x10, None)

    def test_tk_named_fonts_really_render_simplified_chinese(self):
        if not inactive_test_desktop():
            self.skipTest("Use tests/run_isolated.py on an inactive compatibility desktop")
        import tkinter as tk
        from tkinter import font

        # Match _run_gui: register private GDI faces before constructing Tk.
        self.assertEqual(sc_fonts.tk_family(), "Crystal Sans SC")
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        fixed = font.nametofont("TkFixedFont", root=root)
        fixed_before = fixed.actual()
        names = ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont",
                 "TkCaptionFont", "TkSmallCaptionFont", "TkTooltipFont", "TkIconFont")
        configured = {k: font.nametofont(k, root=root) for k in names if k in font.names(root)}
        self.assertTrue({"TkDefaultFont", "TkTextFont", "TkHeadingFont"} <= configured.keys())
        before = {k: (face.cget("size"), face.cget("weight")) for k, face in configured.items()}
        self.assertEqual(sc_fonts.configure_tk(root), sc_fonts.SANS)
        for name, face in configured.items():
            self.assertEqual(face.actual("family"), sc_fonts.SANS, name)
            self.assertEqual(root.tk.call("font", "actual", name, "-family", "角"), sc_fonts.SANS, name)
            self.assertEqual((face.cget("size"), face.cget("weight")), before[name])
            self.assertGreater(face.measure("三点夹角 占位率"), face.measure("角"))
        self.assertEqual(fixed.actual(), fixed_before)


def get(handler, path):
    """Exercise the actual GET parser and headers without binding a port."""
    class LocalRequest(handler):
        def setup(self):
            self.rfile = BytesIO(f"GET {path} HTTP/1.0\r\nHost: localhost\r\n\r\n".encode("ascii"))
            self.wfile = BytesIO()

        def finish(self):
            self.wfile.seek(0)

    stream = LocalRequest(None, ("127.0.0.1", 0), object()).wfile
    code = int(stream.readline().split()[1])
    headers = parse_headers(stream)
    body = stream.getbuffer()[stream.tell():]
    return code, headers, body


@unittest.skipUnless(STAGED, "Run in the isolated source tree, not a desktop session")
class WebFonts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from server.app import Handler as Desktop
        from workbench.app import Handler as Workbench
        cls.desktop = Desktop
        cls.workbench = Workbench

    def fetch(self, handler, path, mime, status=200):
        code, headers, body = get(handler, path)
        self.assertEqual(code, status, path)
        self.assertEqual(headers.get_content_type(), mime, path)
        self.assertEqual(int(headers["Content-Length"]), len(body), path)
        return body

    def check_styles(self, source):
        self.assertRegex(source, r'--font:\s*"Crystal Sans SC",\s*"Source Han Sans SC",\s*"Noto Sans SC"')
        self.assertRegex(source, r"\bbody\s*\{[^}]*var\(--font\)")
        rules = re.findall(r"@font-face\s*\{([^{}]+)\}", source)
        self.assertEqual(len(rules), 3)
        found = {}
        for rule in rules:
            fields = dict(field.strip().split(":", 1) for field in rule.split(";") if field.strip())
            self.assertEqual(fields["font-family"].strip('"'), sc_fonts.SANS)
            self.assertEqual(fields["font-display"], "swap")
            self.assertEqual(fields["font-style"], "normal")
            found[int(fields["font-weight"])] = fields["src"]
        self.assertEqual(found, {w: f'url("/fonts/{filename}") format("truetype")'
                                 for w, filename in FACES.items()})

    def test_both_webui_pages_and_workbench_load_only_local_sc_faces(self):
        for path in ("/", "/index-legacy.html"):
            html = bytes(self.fetch(self.desktop, path, "text/html")).decode()
            self.assertIn('<html lang="zh-CN">', html)
            self.check_styles(html)
        home = bytes(self.fetch(self.workbench, "/", "text/html")).decode()
        self.assertIn('<html lang="zh-CN">', home)
        self.assertIn('href="/style.css"', home)
        self.check_styles(bytes(self.fetch(self.workbench, "/style.css", "text/css")).decode())

    def test_each_allowed_response_matches_the_bundled_ttf(self):
        self.assertEqual(sc_fonts.directory(), ROOT / "flutter_ui/assets/fonts")
        for name in FACES.values():
            path = "/fonts/" + name
            asset = sc_fonts.directory() / name
            self.assertEqual(sc_fonts.ui_font_asset(path), asset)
            with asset.open("rb") as source:
                expected = file_digest(source, "sha256").digest()
            for handler in (self.desktop, self.workbench):
                with self.subTest(name=name, server=handler.__module__):
                    body = self.fetch(handler, path + "?v=522", "font/ttf")
                    self.assertEqual(bytes(body[:4]), b"\x00\x01\x00\x00")
                    self.assertEqual(sha256(body).digest(), expected)
                    body.release()

    def test_non_ui_names_and_missing_files_return_404(self):
        for name in ("", "unknown.ttf", "CrystalScience.ttf", "CrystalSerifSC-Regular.ttf",
                     "CrystalSerifSC-Bold.ttf", "NOTICE.txt", "crystalsanssc-regular.ttf",
                     "extra/CrystalSansSC-Regular.ttf"):
            path = "/fonts/" + name
            self.assertIsNone(sc_fonts.ui_font_asset(path))
            for handler in (self.desktop, self.workbench):
                with self.subTest(path=path, server=handler.__module__):
                    body = self.fetch(handler, path, "application/json", 404)
                    self.assertIn("error", json.loads(bytes(body)))
        with patch.object(sc_fonts, "directory", return_value=ROOT / "tests" / "missing-fonts"):
            for handler in (self.desktop, self.workbench):
                self.fetch(handler, "/fonts/" + FACES[400], "application/json", 404)


if __name__ == "__main__":
    unittest.main(verbosity=2)
