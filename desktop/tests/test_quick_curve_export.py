"""Reproduce the 600 → 55 point selection in a private synthetic directory."""
import base64
import csv
import hashlib
import io
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import svgkit
from server import (core, export_prompt, routes_analysis, routes_chart, routes_export,
                    routes_plot)
from server.export_destination import ExportCancelled, destination, run_interactive


def query(**values):
    return {key: [str(value)] for key, value in values.items()}


class QuickCurveExport(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(core.J, "data_root", return_value=str(self.root)))
        self.a = self.scan("石英 A", 1)
        self.b = self.scan("石英 B", 2)
        self.c = self.scan("石英 C", 3)
        self.enterContext(patch.dict(core.STATE, active=self.a, files=[self.a, self.b, self.c]))
        self.limits = [407.84267241379314, 490.4633620689655]
        self.xs = [100 + 1.5 * i for i in range(206, 261)]
        self.digest = hashlib.sha256(Path(self.a).read_bytes()).hexdigest()
        self.style = query(expected=self.a, verify=1, pthr=7.0, pdist=12.0)
        self.figure = {**self.style, **query(mode="figure", xmin=self.limits[0], xmax=self.limits[1])}
        self.analysis = {**self.style, **query(lo=self.limits[0], hi=self.limits[1])}

    def scan(self, name, scale):
        path = self.root / f"{name}.csv"
        points = ["Raman Shift (cm-1),Intensity\n"]
        for i in range(600):
            x = 100 + i * 1.5
            y = 1 + 8 * math.exp(-((x - 449.5) / 6) ** 2) + 22 * math.exp(-((x - 800.5) / 5) ** 2)
            points.append(f"{x},{scale * y:.8f}\n")
        path.write_text("".join(points), encoding="utf-8")
        return str(path)

    def test_same_clipped_samples_for_preview_peaks_fit_and_all_file_types(self):
        with patch.object(core.J, "render_png", wraps=core.J.render_png) as render:
            preview = routes_plot._preview({**self.figure, **query(meta=1, w=480, h=320)})
            self.assertEqual(render.call_args.args[1][0][1], self.xs)
        peaks = routes_analysis.peaks(self.analysis)
        fit = routes_analysis.fit({**self.analysis, **query(n=1)})
        self.assertEqual(len(peaks["peaks"]), 1)
        self.assertEqual(peaks["peaks"][0]["x"], 449.5)
        self.assertEqual(fit["points"], 55)
        self.assertAlmostEqual(fit["peaks"][0]["center"], 449.5, places=1)
        for obj in (preview, peaks, fit):
            self.assertEqual(obj["window"], self.limits)
            self.assertEqual(obj["source_sha256"], self.digest)
            self.assertEqual(obj["x_unit"], "cm⁻¹")
            self.assertEqual((obj["thresh"], obj["dist"]), (7, 12))

        for fmt in ("csv", "xlsx", "peaks", "svg", "png", "pdf"):
            with self.subTest(fmt=fmt):
                target = self.root / ("peaks.csv" if fmt == "peaks" else f"selected.{fmt}")
                args = {**self.figure, **query(source_sha256=self.digest, fmt=fmt, save=1)}
                with patch.object(export_prompt, "ask", side_effect=AssertionError("picker before consent")):
                    info = run_interactive("GET", "/api/curve/summary", routes_export.curve_summary, args)
                self.assertEqual(info["counts"], [55])
                self.assertEqual(info["sources"], [{"name": Path(self.a).name, "sha256": self.digest}])
                self.assertEqual(info["window"], self.limits)
                self.assertFalse(target.exists())
                confirmed = {**args, **query(confirmation=info["confirmation"])}
                with patch.object(export_prompt, "ask", return_value=target) as choose, \
                        patch.object(core.J, "render_png", wraps=core.J.render_png) as render, \
                        patch.object(svgkit, "plot_svg", wraps=svgkit.plot_svg) as svg:
                    receipt = run_interactive("GET", "/api/export", routes_export.export, confirmed)
                choose.assert_called_once()
                self.assertEqual(receipt["path"], str(target))
                self.assertEqual(receipt["window"], self.limits)
                self.assertEqual(receipt["points"], len(self.xs))
                self.assertEqual(receipt["x_unit"], "cm⁻¹")
                if fmt in ("png", "pdf"):
                    self.assertEqual(render.call_args.args[1][0][1], self.xs)
                    self.assertTrue(target.read_bytes().startswith(b"%PDF" if fmt == "pdf" else b"\x89PNG"))
                elif fmt == "svg":
                    self.assertEqual(svg.call_args.args[0][0][1], self.xs)
                    self.assertEqual([p["x"] for p in svg.call_args.kwargs["peak_marks"]], [449.5])
                    self.assertIn("<svg", target.read_text("utf-8"))
                elif fmt == "xlsx":
                    with ZipFile(target) as book:
                        self.assertEqual(book.read("xl/worksheets/sheet1.xml").count(b"<row "), 56)
                else:
                    records = list(csv.reader(io.StringIO(target.read_text("utf-8-sig"))))[1:]
                    if fmt == "peaks":
                        self.assertEqual([float(row[1]) for row in records], [449.5])
                    else:
                        self.assertEqual([float(row[0]) for row in records], self.xs)
        self.assertEqual(hashlib.sha256(Path(self.a).read_bytes()).hexdigest(), self.digest)

    def test_cancel_changed_source_version_or_changed_scope_never_publishes(self):
        target = self.root / "cancelled.svg"
        args = {**self.figure, **query(fmt="svg", save=1, source_sha256=self.digest)}
        info = routes_export.curve_summary(args)
        confirmed = {**args, **query(confirmation=info["confirmation"])}
        with patch.object(export_prompt, "ask", return_value=None), self.assertRaises(ExportCancelled):
            run_interactive("GET", "/api/export", routes_export.export, confirmed)
        full = {k: v for k, v in confirmed.items() if k not in ("xmin", "xmax")}
        self.assertEqual(routes_export.curve_summary(full)["counts"], [600])
        for request in (full, {**confirmed, **query(fmt="png")}, {**confirmed, **query(pthr=17)}):
            with destination(target), self.assertRaises(ValueError):
                routes_export.export(request)
        self.assertFalse(target.exists())

        def replace_during_picker(_plan):
            self.scan("石英 A", 8)
            return target

        with patch.object(export_prompt, "ask", side_effect=replace_during_picker), self.assertRaises(ValueError):
            run_interactive("GET", "/api/export", routes_export.export, confirmed)
        self.assertFalse(target.exists())
        for reader in (routes_plot._preview, routes_analysis.peaks, routes_analysis.fit, routes_export.curve_summary):
            with self.subTest(reader=reader), self.assertRaisesRegex(ValueError, "更改|不符"):
                reader(args)

    def test_mirror_uses_only_checked_files_in_order_and_pins_each_version(self):
        target = self.root / "mirror.svg"
        args = {**self.figure, **query(fmt="svg", path=self.a, type="mirror", paths=f"{self.c}|{self.b}")}
        preview = routes_chart.chart({**args, **query(meta=1, t="1", fmt="png")})
        self.assertTrue(base64.b64decode(preview["png"]).startswith(b"\x89PNG"))
        self.assertEqual(preview["window"], self.limits)
        args["chart_preview"] = [preview["chart_preview"]]
        info = routes_export.curve_summary(args)
        self.assertEqual(info["counts"], [55, 55])
        self.assertEqual([item["name"] for item in info["sources"]], [Path(self.c).name, Path(self.b).name])
        confirmed = {**args, **query(confirmation=info["confirmation"])}
        with destination(target):
            routes_chart.chart_export(confirmed)
        self.assertIn("<svg", target.read_text("utf-8"))
        abandoned = self.root / "invalid.svg"
        reversed_order = {**confirmed, **query(paths=f"{self.b}|{self.c}")}
        with destination(abandoned), self.assertRaises(ValueError):
            routes_chart.chart_export(reversed_order)
        for change in (dict(xmin=425), dict(type="waterfall"), dict(pthr=15)):
            with self.assertRaisesRegex(ValueError, "与预览不符"):
                routes_export.curve_summary({**args, **query(**change)})
        self.scan("石英 B", 4)
        with self.assertRaisesRegex(ValueError, "与预览不符"):
            routes_export.curve_summary(args)
        with destination(abandoned), self.assertRaises(ValueError):
            routes_chart.chart_export(confirmed)
        self.assertFalse(abandoned.exists())

    def test_bad_or_empty_intervals_do_not_expand_to_full_curve(self):
        for bad in (dict(xmin=420), dict(xmax=490), dict(xmin=499, xmax=410),
                    dict(xmin=10, xmax=15), dict(xmin=420, xmax=490, lo=419, hi=489)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                routes_export.curve_summary({**self.style, **query(fmt="csv", **bad)})
        with self.assertRaises(ValueError):
            routes_export.curve_summary({**self.figure, **query(expected=self.b, fmt="csv")})
