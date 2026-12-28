"""Actual local publication route and immutable result read-back. No GUI claims."""
from hashlib import sha256
from io import BytesIO
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from workbench import publication, research
from workbench.store import Projects

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT/"docs"/"示例工程"/"科研制图"/"光谱"


class SpectralPublicationTests(unittest.TestCase):
    def check(self, op, name, options, attached, count):
        with TemporaryDirectory(dir=ROOT/"tests") as folder:
            db = Projects(Path(folder)/"临时试样.sqlite3")
            project = db.create("谱学验证")["id"]
            content = (SAMPLES/name).read_bytes()
            asset = db.import_file(project, name, "table", content)["id"]
            body = dict(project=project, asset=asset, operation=op)
            schema = research.route(db, dict(body, action="fields"))
            self.assertEqual(schema["sha256"], sha256(content).hexdigest())
            preview = research.route(db, dict(body, action="preview", options=options))
            self.assertEqual(preview["count"], count)
            self.assertTrue(preview["figure"].startswith("iVBOR"))
            record = db.calculate(project, asset, op, preview["options"], review_sha256=preview["review_sha256"])
            self.assertEqual(record, db.result(project, record["id"]))
            self.assertEqual(record["data"]["research"]["operation"], op)
            self.assertEqual(db.asset(project, asset)["sha256"], schema["sha256"])
            with ZipFile(BytesIO(publication.build(record, "谱学验证", {"width": 85}))) as z:
                manifest = json.loads(z.read("manifest.json"))
                self.assertEqual(record["id"], manifest["result"])
                self.assertEqual(op, manifest["method"])
                for path in ("figure.png", "figure.svg", "figure.pdf", "table.csv", "table.xlsx", "report.html",
                             "caption.txt", *attached):
                    raw = z.read(path)
                    self.assertGreater(len(raw), 50)
                    self.assertEqual(manifest["sha256"][path], sha256(raw).hexdigest())
                    if path in attached:
                        table = list(csv.reader(raw.decode("utf-8-sig").splitlines()))
                        self.assertEqual(len(table), attached[path]+1)
                        self.assertEqual(len(set(table[0])), len(table[0]))
                        self.assertTrue(all(len(row) == len(table[0]) for row in table))

    def test_emission(self):
        options = dict(wavelength="波长 (nm)", spectra=["样品 " + s for s in "ABCD"], observer="2",
                       quantity="relative", excitation_nm=464, corrected=True)
        self.check("emission_cie", "发射光谱.csv", options, {"emission-integration.csv": 471}, 4)

    def test_libs(self):
        with (SAMPLES/"LIBS光谱.csv").open(encoding="utf-8-sig", newline="") as f:
            lines = next(csv.reader(f))[2:]
        options = dict(sample="样品编号", group="组别", features=lines, unit="counts")
        self.check("libs_pca", "LIBS光谱.csv", options, {"libs-loadings.csv": 10, "libs-variance.csv": 3}, 24)

    def test_doublets(self):
        options = dict(velocity="速度 (mm/s)", signal="透射率 (%)", unit="percent", weight="sigma",
                       sigma="标准不确定度 (%)", reference="α-Fe 箔，室温", calibrated=True)
        self.check("mossbauer", "穆斯堡尔双峰.csv", options,
                   {"mossbauer-points.csv": 401, "mossbauer-parameters.csv": 10, "mossbauer-covariance.csv": 10}, 2)


if __name__ == "__main__":
    unittest.main()
