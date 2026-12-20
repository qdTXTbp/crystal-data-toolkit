"""A saved spectrum outlives its UI preview and must be printable on its actual grid."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from server import routes_desktop as routes
from workbench import analysis, figures, publication, spectrum_output, tutorial
from workbench.store import Projects, pack


class SpectrumOutput(TestCase):
    def test_saved_grid_and_digest_survive_api_and_composite_print(self):
        temp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        db = Projects(Path(temp.name) / "spectra.db")
        pid = db.create("synthetic")["id"]
        x = list(range(6201))
        y = [10 + i / 8 + max(0, 500 - abs(i-3001)) for i in x]
        raw = "x,y\n" + "".join(f"{i},{v}\n" for i, v in zip(x, y))
        aid = db.import_file(pid, "s.csv", "raman", raw.encode())["id"]
        body = dict(project=pid, asset=aid, operation="peaks", options={"baseline": "linear"})
        with patch.object(routes, "store", return_value=db):
            response = routes.project_analyze(body)
            rid = response["id"]
            logged = routes.project_log({"id": [pid], "result": [rid]})
        self.assertEqual(response["data"], logged["data"])
        for curve in response["data"]["series"]:
            self.assertNotIn("native", curve)
            self.assertEqual(curve["native_points"], len(x))
            self.assertLessEqual(len(curve["x"]), 3000)
        with self.assertRaisesRegex(ValueError, "原网格"):
            spectrum_output.publication_data(logged)
        saved = db.result(pid, rid)
        snapshot = pack(saved)
        digest = hashlib.sha256(pack(saved["data"]).encode()).hexdigest()
        self.assertEqual(digest, saved["params"]["provenance"]["output_sha256"])
        self.assertEqual(saved["data"]["series"][0]["native"], dict(x=x, y=y))
        self.assertIn("6201", publication.describe(saved, "synthetic", publication.style({}), {}))
        self.assertNotIn("旧版", str(spectrum_output.desktop_view(saved)["data"].get("warnings", [])))

        legacy = {**response, "data": {**response["data"], "series": [
            {k: v for k, v in c.items() if k != "native_points"} for c in response["data"]["series"]
        ]}}
        old_snapshot = pack(legacy)
        self.assertIn("旧版", publication.describe(legacy, "synthetic", publication.style({}), {}))
        self.assertIn("旧版", str(spectrum_output.desktop_view(legacy)["data"]["warnings"]))

        def capture(fig, cfg, preview):
            self.assertEqual(list(fig.axes[0].lines[0].get_xdata()), x)
            self.assertEqual(list(fig.axes[0].lines[0].get_ydata()), y)
            self.assertEqual(list(fig.axes[0].lines[1].get_xdata()), x)
            self.assertFalse(fig.axes[0].lines[0].get_path().should_simplify)
            if len(fig.axes) == 2:
                self.assertTrue(any("旧版抽稀" in text.get_text() for text in fig.axes[1].texts))
            return {"figure.png": b"captured"}

        cfg = figures.layout(dict(width=200, height=110, panels=[
            dict(result=rid, x=100*i, y=0, w=100, h=110) for i in range(2)
        ]))
        with patch.object(publication, "encode_figure", side_effect=capture):
            self.assertEqual(publication.build(saved, "demo", {}, preview=True), b"captured")
            self.assertEqual(figures.package(cfg, [saved, legacy], pid, ["A", "B"], True), b"captured")
        self.assertEqual(snapshot, pack(saved))
        self.assertEqual(snapshot, pack(db.result(pid, rid)))
        self.assertEqual(old_snapshot, pack(legacy))

    def test_multi_sample_overlay_retains_independently_normalized_trace(self):
        temp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        db = Projects(Path(temp.name) / "overlays.db")
        pid = db.create("synthetic")["id"]
        x = list(range(4500))
        raw = "x,A,B\n" + "".join(f"{i},{i + 1},{4500 - i}\n" for i in x)
        aid = db.import_file(pid, "two.csv", "raman", raw.encode())["id"]
        items = [dict(project=pid, id=aid, channel=i) for i in (0, 1)]
        saved = db.calculate(pid, aid, "contrast", dict(items=items, normalize=True))
        full = spectrum_output.publication_data(saved)
        self.assertEqual(full["series"][0]["y"], [(i+1)/4500 for i in x])
        self.assertEqual(full["series"][1]["y"], [(4500-i)/4500 for i in x])
        self.assertEqual([row["原始峰顶强度"] for row in full["rows"]], [4500, 4500])
        for curve in spectrum_output.desktop_view(saved)["data"]["series"]:
            self.assertLessEqual(len(curve["x"]), 3000)
            self.assertNotIn("native", curve)

    def test_tutorial_powder_offset_uses_unsampled_grid(self):
        temp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        db = Projects(Path(temp.name) / "demo.db")
        demo = tutorial.create(db, "xrd")
        pid = demo["project"]
        comparison = db.result(pid, demo["result"])
        measured = db.asset(pid, comparison["params"]["measured"])
        x, y, _, _ = analysis.selected_series(measured, {})
        rid = next(r["id"] for r in db.overview(pid)["results"] if r["operation"] == "simulate")
        simulation = db.result(pid, rid)["data"]["series"][0]
        self.assertGreater(len(x), 3000)
        self.assertEqual(x, [v + .08 for v in simulation["native"]["x"]])
        self.assertEqual(y, simulation["native"]["y"])

    def test_historical_absorption_restored_from_data_table(self):
        x = list(range(4001))
        y = [i / 2000 for i in x]
        rows = [dict(x=i, absorbance=a) for i, a in zip(x, y)]
        curve = analysis.display_series(x, y, "A")
        record = dict(operation="absorption", data=dict(series=[curve], rows=rows))
        restored = spectrum_output.publication_data(record)
        self.assertEqual(restored["series"][0], dict(label="A", x=x, y=y))
        self.assertLess(len(curve["x"]), len(x))
        self.assertFalse(restored["_legacy_envelope"])

    def test_reduction_evidence_tracks_exclusions_and_resampling(self):
        inputs = [dict(quality=dict(points=n)) for n in (6201, 2000)]
        params = dict(provenance=dict(inputs=inputs))
        curve = dict(x=list(range(2000)), y=[1]*2000, number=2)
        data = dict(series=[curve])
        record = dict(operation="contrast", params=params, data=data)
        self.assertNotIn("warnings", spectrum_output.desktop_view(record)["data"])
        curve["number"] = 1
        self.assertIn("2000/6201", str(spectrum_output.desktop_view(record)["data"]["warnings"]))
        for example in (dict(record, operation="peaks", data=dict(data, prepared_signal=True)),
                        dict(record, operation="compare"), dict(record, params={})):
            self.assertNotIn("warnings", spectrum_output.desktop_view(example)["data"])
        curve.update(native_points=6201, native={"x": curve["x"], "y": curve["y"]})
        with self.assertRaisesRegex(ValueError, "点数"):
            spectrum_output.publication_data(record)
