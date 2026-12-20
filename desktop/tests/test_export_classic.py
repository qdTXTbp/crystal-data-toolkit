"""Classic desktop routes with a real picker scope, synthetic inputs and no GUI."""
import base64
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import tempfile
from threading import Barrier
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image

from server import (routes_chart as charts, routes_export as curves, routes_molecule as molecules,
                    routes_report as reports, routes_struct_pick as edit, routes_structure as views)
from server.export_destination import destination


def png(path, *_args, **_kwargs):
    Image.new("RGB", (8, 6), "white").save(path, "PNG")


class ClassicExports(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=Path(__file__).parent)))
        self.target = self.root / "另存 目录"
        self.target.mkdir()
        self.default = self.root / "工具数据"
        self.enterContext(patch.object(tempfile, "tempdir", str(self.root)))
        self.enterContext(patch.object(curves.J, "data_root", return_value=str(self.default)))
        self.enterContext(patch.object(curves.J, "render_png", png))
        self.enterContext(patch.object(curves.J, "analyze_peaks", return_value=[{"x": 2, "y": 9}]))
        series = ("Shift", [("signal", [1, 2, 3], [1, 9, 2], "#0000ff")])
        for mod in (curves, reports, charts):
            self.enterContext(patch.object(mod, "active_spectrum", return_value="sample.csv"))
            self.enterContext(patch.object(mod, "series", return_value=series))
        self.enterContext(patch.object(curves, "plot_from", return_value={}))

    def save(self, method, request, name, field="path"):
        target = self.target / name
        with destination(target):
            result = method(request)
        self.assertEqual(result[field], str(target))
        self.assertTrue(target.stat().st_size)
        if "bytes" in result:
            self.assertEqual(result["bytes"], target.stat().st_size)
        self.assertFalse(self.default.exists())
        self.assertFalse(list(self.target.glob(".crystal-*")))
        return target.read_bytes()

    def test_curve_formats_and_preview(self):
        for fmt, ext, marker in (("peaks", "csv", b"prominence"), ("xlsx", "xlsx", b"PK"),
                                 ("csv", "csv", b"Shift"), ("svg", "svg", b"<svg"),
                                 ("png", "png", b"\x89PNG"), ("pdf", "pdf", b"%PDF")):
            with self.subTest(fmt=fmt):
                query = {"fmt": [fmt]}
                if fmt not in ("peaks", "xlsx"):
                    query["save"] = ["1"]
                data = self.save(curves.export, query, f"谱图 {fmt}.{ext}")
                self.assertIn(marker, data)
        preview = self.target / "preview.png"
        with destination(preview):
            self.assertTrue(curves.export({"fmt": ["png"]}).startswith(b"\x89PNG"))
        self.assertFalse(preview.exists())

    def test_legacy_default_and_folder_keep_prior_files(self):
        request = {"fmt": ["csv"], "save": ["yes"]}
        with patch.object(curves, "_stamp", return_value="fixed"):
            for parent in (self.target, self.default / "导出"):
                if parent == self.target:
                    with destination(parent, folder=True):
                        first, second = curves.export(request), curves.export(request)
                    self.assertFalse(self.default.exists())
                else:
                    first, second = curves.export(request), curves.export(request)
                self.assertEqual(Path(first["path"]), parent / "sample_fixed.csv")
                self.assertEqual(Path(second["path"]), parent / "sample_fixed_v2.csv")
                self.assertEqual(Path(first["path"]).read_bytes(), Path(second["path"]).read_bytes())

    def test_reports_have_private_images_and_embed_only_their_own(self):
        gate = Barrier(2)
        rendered = []

        def render(path, _series, title, *_args, **_kwargs):
            rendered.append(Path(path))
            Path(path).write_bytes(title.encode())
            gate.wait(timeout=10)

        def report(number):
            target = self.target / f"分析 {number}.html"
            with destination(target):
                answer = reports.report({})
            self.assertEqual(answer["path"], str(target))
            return target.read_text("utf8")

        with patch.object(reports, "active_spectrum", side_effect=["one.csv", "two.csv"]), \
             patch.object(reports.J, "render_png", render), ThreadPoolExecutor(2) as pool:
            pages = list(pool.map(report, range(2)))
        self.assertEqual(len(set(rendered)), 2)
        self.assertFalse(any(path.exists() for path in rendered))
        for title in ("one", "two"):
            page, = (p for p in pages if f"<title>{title} " in p)
            self.assertIn("data:image/png;base64," + base64.b64encode(title.encode()).decode(), page)
        self.assertEqual(len(list(self.target.iterdir())), 2)
        self.assertFalse(self.default.exists())

    def test_chart_and_molecule_exports_keep_saved_field(self):
        mol = SimpleNamespace(formula=lambda: "CH4", molecular_weight=lambda: 16.04)
        engines = {"cheminfo": SimpleNamespace(from_smiles=lambda _: mol),
                   "mollib": SimpleNamespace(molecule_png=lambda _, path: png(path),
                                             molecule_svg=lambda _: "<svg>mol</svg>")}
        with patch.dict(sys.modules, engines):
            for fmt in ("png", "svg"):
                request = {"fmt": [fmt], "save": ["true"], "smiles": ["C"]}
                data = self.save(molecules.molecule, request, "甲烷." + fmt, "saved")
                self.assertIn(b"<svg>mol" if fmt == "svg" else b"\x89PNG", data)
                fixture = {"type": "stem", "svg": "<svg>plot</svg>"} if fmt == "svg" else b"png"
                with patch.object(charts, "chart", return_value=fixture):
                    self.assertEqual(self.save(charts.chart_export, request, "图表." + fmt, "saved"),
                                     b"<svg>plot</svg>" if fmt == "svg" else b"png")
            with destination(self.target / "unused.svg"):
                self.assertEqual(molecules.molecule({"smiles": ["C"], "fmt": ["svg"]})["svg"], "<svg>mol</svg>")
            self.assertFalse((self.target / "unused.svg").exists())

    def test_chart_and_molecule_previews_are_private_and_cleaned(self):
        paths = []

        def draw(_, path, **kwargs):
            paths.append(Path(path))
            png(path)

        mol = SimpleNamespace(formula=lambda: "CH4", molecular_weight=lambda: 16.04, atoms=[], bonds=[])
        engines = {"cheminfo": SimpleNamespace(from_smiles=lambda _: mol),
                   "mollib": SimpleNamespace(molecule_png=draw), "svgpreview": SimpleNamespace(render=draw)}
        with patch.dict(sys.modules, engines), destination(self.target / "unused.png"):
            for _ in range(2):
                self.assertTrue(charts.chart({"fmt": ["png"], "type": ["scatter"]}).startswith(b"\x89PNG"))
                value = molecules.molecule({"smiles": ["C"]})
                self.assertTrue(base64.b64decode(value["png_b64"]).startswith(b"\x89PNG"))
                self.assertEqual((value["width"], value["height"]), (8, 6))
        self.assertEqual(len({path.parent for path in paths}), 4)
        self.assertFalse(any(path.parent.exists() for path in paths))
        self.assertFalse(list(self.target.iterdir()))
        self.assertFalse(self.default.exists())

    def test_edited_structure_exports_and_in_memory_download(self):
        html = SimpleNamespace(write_html=lambda path, *a, **k: Path(path).write_text("<html>", "utf8"))
        with patch.dict(sys.modules, html3d=html), patch.object(edit, "_model", return_value={}), \
             patch.object(edit.structedit, "to_cif", return_value="data_test"):
            for fmt, expected in (("cif", b"data_test"), ("html", b"<html>")):
                request = {"fmt": [fmt], "save": ["1"]}
                self.assertEqual(self.save(edit.export, request, "结构." + fmt, "saved"), expected)
            with destination(self.target / "unused.cif"):
                self.assertEqual(edit.export({})["text"], "data_test")
            self.assertFalse((self.target / "unused.cif").exists())
            with destination(self.target, folder=True), self.assertRaises(ValueError):
                edit.export({"save": ["1"], "name": ["../escape"]})
            self.assertFalse((self.root / "escape.cif").exists())

    def test_structure_renderers_and_interrupted_write(self):
        def write(path, *args, **kwargs):
            staged = Path(path)
            self.assertEqual(staged.parent.parent, self.target)
            staged.write_bytes(staged.suffix.encode())

        def fail(path, *args, **kwargs):
            write(path)
            raise OSError("simulated failure")

        render = SimpleNamespace(render_poly=lambda src, path, **kw: write(path),
                                 render_anim=lambda src, path, **kw: write(path), render_panels=write)
        with patch.dict(sys.modules, polyrender=render), patch.object(views, "cif_path", return_value="test.cif"), \
             patch.object(views, "_model", return_value=("test.cif", {})), \
             patch.object(views.structurelib, "render_three_views", write), \
             patch.object(views.structurelib, "render_structure", write):
            for name, method, request in (("figure.png", views.figure, {}), ("panels.png", views.panels, {}),
                                          ("anim.gif", views.anim, {}), ("view.png", views.view_export, {}),
                                          ("three.png", views.view_export, {"three": True})):
                self.assertEqual(self.save(method, request, name), Path(name).suffix.encode())
            failed = self.target / "失败.png"
            with destination(failed), patch.object(views.structurelib, "render_structure", fail), \
                 self.assertRaises(OSError):
                views.view_export({})
            self.assertFalse(failed.exists())
            self.assertFalse(list(self.target.glob(".crystal-*")))
            with destination(self.target / "wrong.csv"), self.assertRaises(ValueError):
                views.view_export({})
            self.assertFalse((self.target / "wrong.csv").exists())
