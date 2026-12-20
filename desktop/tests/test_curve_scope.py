"""Synthetic checks for visible scope, source integrity and chart rendering."""
import base64
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from PIL import Image

import charts
import svgpreview
from server import (core, curve_query, routes_analysis, routes_batch, routes_chart,
                    routes_export, routes_files, routes_ops, routes_plot, routes_report,
                    routes_structure, routes_table_export, routes_tools)
from server.export_destination import destination


def query(**values):
    return {key: [str(value)] for key, value in values.items()}


class CurveScope(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=Path(__file__).parent)))
        self.enterContext(patch.object(core.J, "data_root", return_value=str(self.root / "isolated")))
        self.enterContext(patch.object(tempfile, "tempdir", str(self.root)))
        self.a = self.scan("alpha", 1)
        self.b = self.scan("beta", 2)
        self.c = self.scan("gamma", 3)
        self.enterContext(patch.dict(core.STATE, active=self.a, files=[self.a, self.b, self.c]))
        self.window = query(expected=self.a, xmin=7, xmax=9, pthr=12, pdist=0.02)
        self.multi = {**self.window, **query(paths=f"{self.c}|{self.b}")}

    def scan(self, name, factor, axis="2theta", descending=False):
        dest = self.root / f"{name}.csv"
        rows = []
        for i in range(241):
            x = 5 + i / 20
            y = factor * (1 + 7 * math.exp(-((x - 8) / .19) ** 2)
                          + 15 * math.exp(-((x - 12) / .23) ** 2))
            rows.append(f"{x:.2f},{y:.8f}\n")
        if descending:
            rows.reverse()
        dest.write_text(f"{axis},I\n" + "".join(rows), encoding="utf-8")
        return str(dest)

    def assert_drawn(self, png):
        with Image.open(io.BytesIO(png)) as image:
            self.assertEqual(image.format, "PNG")
            histogram = image.convert("L").histogram()
            pixels = image.width * image.height
            self.assertGreater(sum(histogram[:245]) / pixels, .002)
            # A dark Viridis cell (#440154) is valid, a black clipping mask isn't.
            colors = image.convert("RGB").getcolors(pixels)
            self.assertLess(sum(n for n, c in colors if max(c) < 32) / pixels, .15)
            self.assertGreater(sum(n for n, c in colors if max(c) - min(c) > 30), 50)

    def test_query_agrees_with_both_ui_aliases_and_refuses_bad_windows(self):
        q = {**self.window, **query(lo=7, hi=9, thresh=12, dist=.02)}
        self.assertEqual(curve_query.window(q), (7, 9))
        self.assertEqual(curve_query.options(q)["peak_min_dist"], .02)
        for fields in (dict(lo=1), dict(lo=8, hi=8), dict(xmin="nan", xmax=3),
                       dict(lo=3, hi=4, xmin=2, xmax=4)):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                curve_query.window(query(**fields))
        for fields in (dict(pdist=0), dict(thresh=101), dict(dist="inf"), dict(pthr=12, thresh=9)):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                curve_query.options(query(**fields))
        for label, unit in (("Wavelength (nm)", "nm"), ("2θ", "°"), ("d/Å", "Å"),
                            ("Raman shift (cm-1)", "cm⁻¹"), ("X", "")):
            self.assertEqual(curve_query.axis_unit(label), unit)

    def test_peaks_fit_csv_report_and_preview_share_a_window(self):
        digest = hashlib.sha256(Path(self.a).read_bytes()).digest()
        peaks = routes_analysis.peaks(self.window)
        self.assertEqual([pk["x"] for pk in peaks["peaks"]], [8])
        self.assertEqual((peaks["dist"], peaks["thresh"], peaks["x_unit"]), (.02, 12, "°"))
        fit = routes_analysis.fit({**self.window, **query(lo=7, hi=9, n=1, share=1, png=1, band=1)})
        self.assertEqual((fit["range"], fit["points"], fit["n"], fit["share"]), ([7, 9], 41, 1, True))
        self.assertAlmostEqual(fit["peaks"][0]["center"], 8, places=2)
        self.assert_drawn(base64.b64decode(fit["png"]))
        preview = routes_plot._preview({**self.window, **query(meta=1, w=520, h=380)})
        self.assertEqual((preview["geom"]["xmin"], preview["geom"]["xmax"]), (7, 9))
        self.assertEqual(preview["x_unit"], "°")
        for fmt in ("csv", "peaks", "xlsx"):
            dest = self.root / ("picked-" + fmt + (".xlsx" if fmt == "xlsx" else ".csv"))
            with destination(dest):
                saved = routes_export.export({**self.window, **query(fmt=fmt, save=1)})
            self.assertEqual(saved["window"], [7, 9])
            if fmt == "xlsx":
                with ZipFile(dest) as book:
                    self.assertEqual(book.read("xl/worksheets/sheet1.xml").count(b"<row "), 42)
            else:
                rows = list(csv.reader(io.StringIO(dest.read_text("utf-8-sig"))))
                if fmt == "peaks":
                    self.assertEqual([float(r[1]) for r in rows[1:]], [8])
                else:
                    self.assertEqual([float(r[0]) for r in rows[1:]], [7+i/20 for i in range(41)])
        dest = self.root / "selected.html"
        with destination(dest):
            result = routes_report.report({**self.window, **query(style="<script>")})
        self.assertEqual(result["peaks"], len(peaks["peaks"]))
        content = dest.read_text("utf-8")
        for value in ("7 – 9", "12%", "0.02", "41 个点", "&lt;script&gt;", "°"):
            self.assertIn(value, content)
        self.assertNotIn("<script>", content)
        self.assertEqual(hashlib.sha256(Path(self.a).read_bytes()).digest(), digest)

    def test_native_chart_png_has_data_and_pdf_uses_same_type(self):
        old = charts.backend()
        for kind in ("scatter", "bar", "box", "polar", "heatmap", "diffraction", "line", "stem"):
            with self.subTest(kind=kind):
                self.assert_drawn(routes_chart.chart({**self.window, **query(type=kind, fmt="png")}))
        self.assertEqual(charts.backend(), old)
        chosen = self.root / "box.pdf"
        with destination(chosen):
            out = routes_chart.chart_export({**self.window, **query(type="box", fmt="pdf")})
        self.assertEqual((out["type"], out["saved"]), ("box", str(chosen)))
        self.assertTrue(chosen.read_bytes().startswith(b"%PDF"))
        with self.assertRaises(ValueError):
            routes_chart.chart({**self.window, **query(type="unknown", fmt="png")})

    def test_opaque_clip_rect_is_never_a_background(self):
        dest = self.root / "test.png"
        svg = ('<svg width="80mm" height="50mm" viewBox="0 0 80 50">'
               '<line x1="1" y1="1" x2="70" y2="35" stroke="#006abc"/>'
               '<defs><clipPath id="clip"><rect width="80" height="50"/></clipPath></defs></svg>')
        svgpreview.render(svg, dest)
        with Image.open(dest) as image:
            self.assertEqual(image.getpixel((image.width//2, 0)), (255, 255, 255))
        with self.assertRaises(ValueError):
            svgpreview.render('<svg><path d="M0,0 L1,1"/></svg>', dest)

    def test_same_plot_flags_and_title_reach_preview_export_and_svg(self):
        params = {**self.window, **query(grid=0, title=1, ttl="Test & line", yticks=1, minor=1,
                                         frame=1, tickin=1, ymin=.1, ymax=10)}
        with patch.object(core.J, "render_png", wraps=core.J.render_png) as render:
            routes_plot._preview({**params, **query(mode="figure", w=520, h=320)})
            routes_export.export({**params, **query(fmt="png")})
            first, second = render.call_args_list
            self.assertEqual(first.args[2], second.args[2])
            for key in ("show_title", "show_grid", "show_y_ticks", "frame_box", "minor_ticks",
                        "tick_in", "x_min", "x_max", "y_min", "y_max", "peak_min_dist"):
                self.assertEqual(first.kwargs["plot"][key], second.kwargs["plot"][key])
        dest = self.root / "publication.svg"
        with destination(dest):
            routes_export.export({**params, **query(fmt="svg", save=1)})
        text = dest.read_text("utf-8")
        self.assertIn("Test &amp; line", text)
        self.assertNotIn('stroke="#e8e8e8"', text)
        self.assertIn('stroke="#aa1e1e"', text)

    def test_multi_selection_order_filter_and_nonuniform_last_row(self):
        capture = charts.waterfall_svg
        with patch.object(charts, "waterfall_svg", wraps=capture) as drawing:
            routes_chart.chart({**self.multi, **query(type="waterfall", path=self.a)})
            curves = drawing.call_args.args[0]
        self.assertEqual([row[0] for row in curves], ["gamma", "beta"])
        self.assertTrue(all(min(row[1]) == 7 and max(row[1]) == 9 for row in curves))
        self.assert_drawn(routes_chart.chart({**self.multi, **query(type="mirror", fmt="png")}))
        self.assertEqual(routes_tools.tool({**self.multi, **query(name="overlay")})["files"], ["gamma", "beta"])
        self.assertEqual(routes_ops.ops({**self.multi, **query(op="average")})["points"], 41)
        three = {**self.multi, **query(paths=f"{self.c}|{self.b}|{self.a}")}
        with patch.object(core.J, "render_heatmap", wraps=core.J.render_heatmap) as heat:
            res = routes_tools.tool({**three, **query(name="map", rows=2, metric="intensity")})
        self.assertEqual(res["values"], [24, 16, 8])
        self.assertEqual(heat.call_args.args[1], [[24, 16], [8, None]])
        self.assertEqual((res["rows"], res["cols"], res["count"]), (2, 2, 3))
        with self.assertRaises(ValueError):
            routes_chart.chart({**three, **query(type="mirror")})
        with self.assertRaises(ValueError):
            routes_ops.ops({**three, **query(op="subtract")})
        with self.assertRaises(ValueError):
            routes_tools.tool({**three, **query(name="map", rows=-1)})
        with self.assertRaises(ValueError):
            routes_tools.tool({**three, **query(name="map", metric="bogus")})

    def test_never_fall_back_to_unchecked_or_incompatible_spectra(self):
        nm = self.scan("other", 1, "wavelength (nm)")
        for paths in ("", f"{self.a}|{self.a}", f"{self.a}|{nm}",
                      f"{self.a}|bad.cif", f"{self.a}|{self.root / 'missing.csv'}"):
            for action, name in ((routes_ops.ops, "average"), (routes_tools.tool, "overlay"),
                                 (routes_chart.chart, "waterfall")):
                with self.subTest(paths=paths, name=name), self.assertRaises((ValueError, OSError)):
                    action(query(paths=paths, op=name, name=name, type=name))
        for request in ({"paths": []}, {"paths": [self.a], "formats": []}):
            with self.assertRaises(ValueError):
                routes_batch.batch_start(request)

    def test_changed_active_file_and_bad_bounds_never_generate_results(self):
        for f in (routes_plot._preview, routes_analysis.peaks, routes_analysis.fit,
                  routes_report.report, routes_export.export, routes_chart.chart):
            for invalid in (dict(xmin=19, xmax=23), dict(expected=self.b), dict(xmin=12, xmax=5)):
                with self.subTest(fn=f.__name__, invalid=invalid), self.assertRaises(ValueError):
                    f(query(**invalid))
        for action in (routes_files.table, routes_table_export.table_export):
            with self.assertRaises(ValueError):
                action(query(path=self.b, expected=self.b))
        dest = self.root / "wide.tsv"
        dest.write_text("\t".join(f"f{i}" for i in range(15)) + "\n" +
                        "\t".join(["v" * 90] * 15) + "\n", encoding="utf-8")
        with patch.dict(core.STATE, active=str(dest)):
            data = routes_files.table(query(path=dest, expected=dest, rows=500))
        self.assertEqual(data["rows"][0], ["v" * 90] * 15)

    def test_calibration_preview_cannot_infer_a_sample_response(self):
        cal = self.root / "cal.csv"
        cal.write_text("concentration,response\n0,1\n1,4\n2,7\n", encoding="utf8")
        params = query(name="quant", cal=cal, expected=self.a)
        info = routes_tools.tool(params)
        self.assertNotIn("predict", info)
        self.assertFalse(info["reportable"])
        self.assert_drawn(base64.b64decode(info["png_b64"]))
        for y in (0, 10):
            self.assertNotIn("predict", routes_tools.tool({**params, **query(y=y)}))
        pred = routes_tools.tool({**params, **query(y=4)})["predict"]
        self.assertEqual(pred["x"], 1)
        self.assertFalse(pred["reportable"])
        with self.assertRaises(ValueError):
            routes_tools.tool({**params, **query(cal=self.a)})
        with self.assertRaises(ValueError):
            routes_tools.tool({**params, **query(y="nan")})

    def test_xrd_misses_remain_null_and_cif_is_checked(self):
        module = routes_structure
        simulation = dict(two_theta=[7, 8, 9], intensity=[0, 100, 0], reflections=[])
        response = dict(r=None, shift=None, scale=None, mean_delta=None, hit=0, total=1,
                        matches=[dict(h=1, k=1, l=0, pred=8.1, obs=None, delta=None)])
        with patch.dict(module._CMP, key=None), \
             patch.object(module, "_model", return_value=("expected.cif", {})), \
             patch.object(module.structurelib, "powder_pattern", return_value=simulation), \
             patch.object(module.structurelib, "match_powder", return_value=response):
            with self.assertRaises(ValueError):
                module.compare({**self.window, **query(expected_cif="previous.cif")})
            result = module.compare({**self.window, **query(expected_cif="expected.cif")})
        json.dumps(result, allow_nan=False)
        self.assertIsNone(result["r"])
        self.assertIsNone(result["matches"][0]["obs"])
        self.assertIsNone(result["matches"][0]["delta"])
        self.assertIsNone(result["mean_delta"])
