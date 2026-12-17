import json
import math
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from PIL import Image

from workbench import publication, tutorial
from workbench.store import Projects


class XrdDifference(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(folder.cleanup)
        self.db = Projects(Path(folder.name) / "synthetic.sqlite3")
        guide = tutorial.create(self.db, "xrd")
        self.project = guide["project"]
        self.compare = self.db.result(self.project, guide["result"])
        self.crystal = self.compare["asset"]
        self.measured = self.compare["params"]["measured"]
        self.assertEqual(self.compare["params"]["alignment_shift"],
                         self.compare["data"]["metrics"]["shift"])
        self.assertEqual(self.compare["params"]["alignment_scale"],
                         self.compare["data"]["metrics"]["scale"])

    def difference(self, **options):
        return self.db.calculate(self.project, self.crystal, "difference", options,
                                 parent=self.compare["id"])

    def test_method_is_explicit_and_failures_keep_parent(self):
        snapshot = json.loads(json.dumps(self.compare, ensure_ascii=False))
        before = len(self.db.overview(self.project)["results"])
        bad = [
            ({"scale_mode": "none", "background": "none"}, "差值网格"),
            ({"grid": "measured", "background": "none"}, "强度比例"),
            ({"grid": "measured", "scale_mode": "none"}, "背景策略"),
            ({"grid": "uniform", "scale_mode": "none", "background": "none"}, "网格间距"),
            ({"grid": "uniform", "grid_step": .001, "scale_mode": "none", "background": "none"}, "0.005"),
            ({"grid": "measured", "scale_mode": "manual", "background": "none"}, "手动强度比例"),
            ({"grid": "measured", "scale_mode": "manual", "intensity_scale": -.5, "background": "none"}, "有效范围"),
            ({"grid": "measured", "scale_mode": "none", "background": "decoration"}, "背景策略"),
        ]
        for options, message in bad:
            with self.subTest(options=options):
                with self.assertRaisesRegex(ValueError, message):
                    self.difference(**options)
        with self.assertRaisesRegex(ValueError, "必须从已保存"):
            self.db.calculate(self.project, self.crystal, "difference",
                              {"grid": "measured", "scale_mode": "none", "background": "none"})
        self.assertEqual(self.db.result(self.project, self.compare["id"]), snapshot)
        self.assertEqual(len(self.db.overview(self.project)["results"]), before)

    def test_measured_grid_scale_background_and_replay(self):
        record = self.difference(grid="measured", scale_mode="least_squares", background="none")
        data = record["data"]
        self.assertEqual(record["operation"], "difference")
        self.assertEqual(record["params"]["grid"], "measured")
        self.assertEqual(data["difference"]["source_result"], self.compare["id"])
        self.assertEqual(record["params"]["provenance"]["parent"], self.compare["id"])
        self.assertEqual(record["params"]["provenance"]["parent_method"], "compare")
        self.assertEqual([item["id"] for item in record["params"]["provenance"]["inputs"]],
                         [self.crystal, self.measured])
        self.assertEqual(len(data["rows"]), len(self.compare["data"]["rows"]))
        self.assertTrue(data["rows"] and "h" in data["rows"][0])
        self.assertEqual(data["residual"]["label"], "差值 · 实测 − 模拟")
        self.assertEqual(data["residual"]["axis_label"], "差值")
        self.assertEqual(data["difference"]["points"], len(data["series"][0]["x"]))
        self.assertIn("不是精修", data["summary"])
        self.assertTrue(any("不是精修" in warning for warning in data["warnings"]))
        # With no background and a common grid, least squares makes the residual
        # orthogonal to the aligned simulated curve.
        simulated = data["series"][1]["y"]
        residual = data["residual"]["y"]
        dot = sum(a * b for a, b in zip(residual, simulated))
        self.assertLess(abs(dot), 1e-6 * sum(v * v for v in simulated))
        self.assertAlmostEqual(data["difference"]["intensity_scale"],
                               record["params"]["intensity_scale"], places=12)

        manual = self.difference(grid="measured", scale_mode="manual",
                                 intensity_scale=1.75, background="none")
        self.assertEqual(manual["data"]["difference"]["intensity_scale"], 1.75)
        for raw, scaled, value in zip(manual["data"]["series"][0]["y"],
                                       manual["data"]["series"][1]["y"],
                                       manual["data"]["residual"]["y"]):
            self.assertAlmostEqual(raw - scaled, value, places=10)

        bg = self.difference(grid="measured", scale_mode="none", background="linear_endpoints")
        self.assertEqual(bg["params"]["background"], "linear_endpoints")
        self.assertAlmostEqual(bg["data"]["series"][0]["y"][0], 0, places=10)
        self.assertAlmostEqual(bg["data"]["series"][0]["y"][-1], 0, places=10)
        self.assertAlmostEqual(bg["data"]["residual"]["y"][0], 0, places=10)
        self.assertAlmostEqual(bg["data"]["residual"]["y"][-1], 0, places=10)
        self.assertTrue(any("首末两点" in warning for warning in bg["data"]["warnings"]))

        reopened = Projects(self.db.path).result(self.project, record["id"])
        self.assertEqual(reopened, record)
        self.assertEqual(self.db.result(self.project, self.compare["id"]), self.compare)

    def test_uniform_grid_and_repeat_from_a_difference(self):
        first = self.difference(grid="uniform", grid_step=.05, scale_mode="none",
                                background="none")
        data = first["data"]
        xs = data["residual"]["x"]
        self.assertGreater(len(xs), 30)
        self.assertTrue(all(abs((b - a) - .05) < 1e-9 for a, b in zip(xs, xs[1:])))
        self.assertEqual(data["difference"]["grid_step"], .05)
        for actual, measured, simulated in zip(data["residual"]["y"],
                                               data["series"][0]["y"],
                                               data["series"][1]["y"]):
            self.assertAlmostEqual(actual, measured - simulated, places=10)
        # Model the desktop replay path: project/analyze copies saved parameters
        # into the request without provenance, then derives another version.
        options = {key: value for key, value in first["params"].items() if key != "provenance"}
        again = self.db.calculate(self.project, self.crystal, "difference", options,
                                  parent=first["id"])
        self.assertEqual(again["params"]["provenance"]["parent"], first["id"])
        self.assertEqual(again["params"]["provenance"]["parent_method"], "difference")
        self.assertEqual(again["data"]["difference"]["source_result"], self.compare["id"])
        self.assertEqual(again["params"]["provenance"]["version"], 2)
        self.assertEqual(again["data"], first["data"])
        options = {key: value for key, value in again["params"].items() if key != "provenance"}
        third = self.db.calculate(self.project, self.crystal, "difference", options,
                                  parent=again["id"])
        self.assertEqual(third["params"]["provenance"]["parent"], again["id"])
        self.assertEqual(third["data"]["difference"]["source_result"], self.compare["id"])
        self.assertEqual(third["data"], first["data"])

    def test_dense_grid_csv_and_legacy_decimation(self):
        import csv
        import hashlib
        record = self.difference(grid="uniform", grid_step=.01, scale_mode="manual",
                                 intensity_scale=1.25, background="linear_endpoints")
        data = self.db.result(self.project, record["id"])["data"]
        count = data["difference"]["points"]
        self.assertGreater(count, 3000)
        observed, simulated = data["series"]
        self.assertEqual(observed["x"], simulated["x"])
        self.assertEqual(observed["x"], data["residual"]["x"])
        with ZipFile(BytesIO(publication.build(record, "长谱", {}))) as package:
            raw = package.read("difference.csv")
            manifest = json.loads(package.read("manifest.json"))
            self.assertEqual(manifest["sha256"]["difference.csv"], hashlib.sha256(raw).hexdigest())
            rows = list(csv.reader(raw.decode("utf-8-sig").splitlines()))[1:]
            self.assertEqual(len(rows), count)
            for i, row in enumerate(rows):
                angle, a, b, delta = map(float, row)
                self.assertEqual(angle, observed["x"][i])
                self.assertEqual(delta, a - b)
        simulated["x"][2] += .001
        with ZipFile(BytesIO(publication.build(dict(record, data=data), "旧谱", {}))) as package:
            self.assertNotIn("difference.csv", package.namelist())
            self.assertIn("未保存完整公共网格", package.read("caption.txt").decode())

    def test_publication_keeps_hkl_ticks_and_difference_panel(self):
        record = self.difference(grid="measured", scale_mode="least_squares", background="none")
        for width, dpi in ((85, 300), (180, 600)):
            with self.subTest(width=width):
                payload = publication.build(record, "合成 XRD", {"width": width, "dpi": dpi})
                with ZipFile(BytesIO(payload)) as package:
                    manifest = json.loads(package.read("manifest.json"))
                    self.assertEqual(manifest["method"], "difference")
                    caption = package.read("caption.txt").decode()
                    self.assertIn("XRD 差值图", caption)
                    self.assertIn("不是精修", caption)
                    self.assertIn("grid", caption)
                    self.assertIn("scale_mode", caption)
                    self.assertIn("background", caption)
                    image = Image.open(BytesIO(package.read("figure.png")))
                    self.assertLessEqual(abs(image.width - round(width / 25.4 * dpi)), 1)
                    self.assertEqual(json.loads(package.read("record.json")), record)
                    report = package.read("report.html").decode()
                    self.assertIn("XRD 差值图", report)
                    self.assertIn("不是精修", report)


if __name__ == "__main__":
    unittest.main()
