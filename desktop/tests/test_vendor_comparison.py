"""Offline end-to-end tests for vendor exports and frozen calibration results."""
from base64 import b64encode
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from openpyxl import Workbook

from core import settings
from server import routes_desktop as routes
from workbench import instrument_methods, publication, quantitation_lab, vendor_exchange
from workbench.store import Projects


EXAMPLES = Path(__file__).resolve().parents[1] / "docs" / "示例工程"
COLUMNS = ["Sample", "Analyte", "Value", "Unit", "Status"]
QC = "定量练习-质控4.csv"
UNKNOWN = "定量练习-未知.csv"


class VendorComparison(TestCase):
    def setUp(self):
        folder = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.db = Projects(self.root / "lab.sqlite")
        self.enterContext(patch.object(routes, "store", return_value=self.db))
        self.enterContext(patch.object(settings, "data_root", return_value=self.root))
        self.project = self.db.create("合成定量教学")["id"]
        self.anchor = quantitation_lab.create(self.db, self.project)
        assets = quantitation_lab.sources(self.db, self.project)
        samples = []
        for asset, (role, ref) in zip(assets, [("blank", None), ("standard", 1), ("standard", 3),
                                               ("standard", 6), ("qc", 4), ("unknown", None)], strict=True):
            samples.append(dict(asset=asset, role=role, **({"concentration": ref} if ref else {})))
        params = dict(analyte="X", unit="mg/L", signal="counts", feature="height", baseline="linear",
                      lo=460, hi=468, channel=0, tolerance_pct=10, confirmed=True, samples=samples)
        self.model = self.db.calculate(self.project, self.anchor, "quantitation", params)

    def request(self, path, model=None):
        args = dict(project=self.project, result=(model or self.model)["id"], path=str(path),
                    vendor="other", software="教学示例 1", title="模拟外标", absolute=0.1, relative_pct=1)
        info = routes.vendor_comparison(dict(args, action="inspect"))
        return dict(args, sha256=info["sha256"], mapping=info["mapping"])

    def preview(self, body):
        return routes.vendor_comparison(dict(body, action="preview"))

    def test_tutorial_archive_retrieval_and_publication_agree(self):
        raw = (EXAMPLES / "厂商对照-教学.csv").read_bytes()
        file = self.root / "lesson.csv"
        file.write_bytes(raw)
        args = self.request(file)
        self.assertEqual(args["sha256"], sha256(raw).hexdigest())
        self.assertEqual(set(args["mapping"]), {"sample", "analyte", "unit", "value", "status"})
        preview = self.preview(args)
        metrics = preview["metrics"]
        self.assertEqual((metrics["paired"], metrics["within"], metrics["total"]), (2, 1, 2))
        self.assertAlmostEqual(metrics["bias"], -0.085)
        self.assertAlmostEqual(metrics["rmse"], math.sqrt((.02**2 + .15**2) / 2))
        qc, u = preview["rows"]
        self.assertEqual([qc["role"], u["role"]], ["qc", "unknown"])
        self.assertAlmostEqual(qc["local"], 4)
        self.assertAlmostEqual(u["local"], 5)
        self.assertAlmostEqual(qc["delta"], -.02)
        self.assertAlmostEqual(u["delta"], -.15)
        self.assertAlmostEqual(u["relative_pct"], -15 / 5.15)
        self.assertEqual([qc["status"], u["status"]], ["容差内", "超出容差"])
        self.assertEqual(len(self.db.overview(self.project)["results"]), 1)
        saved = routes.vendor_comparison(dict(args, action="save", review_sha256=preview["review_sha256"]))
        self.assertEqual(saved["params"]["provenance"]["parent"], self.model["id"])
        self.assertEqual(saved["data"]["rows"], preview["rows"])
        self.assertNotIn(instrument_methods._ATTACHMENT, saved["data"])
        self.assertEqual(file.read_bytes(), raw)
        file.unlink()
        exported = routes.vendor_comparison(dict(project=self.project, action="original", result=saved["id"]))
        self.assertEqual(Path(exported["path"]).read_bytes(), raw)
        archive = self.db.result(self.project, saved["id"])
        self.assertEqual(instrument_methods._digest(archive["data"]), saved["params"]["provenance"]["output_sha256"])
        with ZipFile(BytesIO(publication.build(archive, "模拟", {}))) as package:
            self.assertIsNone(package.testzip())
            manifest = json.loads(package.read("manifest.json"))
            self.assertEqual(manifest["comparison"]["sha256"], sha256(raw).hexdigest())
            self.assertEqual(manifest["comparison"]["source_result"], self.model["id"])
            report = json.loads(package.read("vendor-comparison.json"))
            self.assertEqual(report["metrics"], metrics)
            self.assertEqual(report["rows"][1]["status"], "超出容差")
            rows = list(csv.DictReader(StringIO(package.read("table.csv").decode("utf-8-sig"))))
            self.assertEqual([r["sample"] for r in rows], [QC, UNKNOWN])
            self.assertEqual(rows[0]["vendor_sha256"], sha256(raw).hexdigest())
            self.assertIn("figure.svg", package.namelist())
            for name in ("record.json", "vendor-comparison.json"):
                self.assertNotIn(b64encode(raw), package.read(name))
                self.assertNotIn(str(self.root).encode(), package.read(name))
        self.assertEqual(self.db.result(self.project, self.model["id"]), self.model)

    def test_xml_anomalies_stay_visible_but_out_of_statistics(self):
        report = self.preview(self.request(EXAMPLES / "厂商对照-异常.xml"))
        self.assertEqual(report["metrics"]["total"], 5)
        self.assertEqual(report["metrics"]["paired"], 0)
        for field in ("bias", "mae", "rmse", "max_abs"):
            self.assertIsNone(report["metrics"][field])
        for row, reason in zip(report["rows"], ["单位不一致", "含限定符", "未匹配", "空白", "组分不一致"], strict=True):
            self.assertIn(reason, row["status"])
            self.assertIsNone(row["delta"])
        self.assertEqual(report["rows"][1]["raw_value"], "<0.2")

    def test_six_exchange_formats_represent_the_same_measurement(self):
        sample = [UNKNOWN, "X", 5.1, "mg/L", "OK"]
        book = Workbook()
        book.active.append(COLUMNS)
        book.active.append(sample)
        stream = BytesIO()
        book.save(stream)
        book.close()
        obj = dict(zip(COLUMNS, sample))
        files = {".json": json.dumps({"results": [obj]}).encode(), ".xlsx": stream.getvalue(),
                 ".xml": ('<results><result sample="'+UNKNOWN+'" analyte="X" value="5.1" '
                          'unit="mg/L" status="OK" /></results>').encode()}
        for suffix, delimiter, codec in ((".csv", ",", "utf-8-sig"), (".tsv", "\t", "utf-16"),
                                         (".txt", ";", "gb18030")):
            files[suffix] = (delimiter.join(COLUMNS)+"\n"+delimiter.join(map(str, sample))).encode(codec)
        for ext, raw in files.items():
            with self.subTest(ext=ext):
                path = self.root / ("values"+ext)
                path.write_bytes(raw)
                report = self.preview(self.request(path))
                self.assertEqual(report["metrics"]["paired"], 1)
                row, missing = report["rows"]
                self.assertAlmostEqual(row["delta"], -.1)
                self.assertEqual(row["status"], "容差内")
                self.assertEqual(missing["name"], QC)
                self.assertIn("无对应", missing["status"])

    def test_changes_after_review_and_removed_quality_fields_fail_closed(self):
        path = self.root / "inputs.csv"
        path.write_bytes((EXAMPLES / "厂商对照-教学.csv").read_bytes())
        body = self.request(path)
        proof = self.preview(body)["review_sha256"]
        for changes in (dict(relative_pct=5), dict(absolute=False), dict(absolute=float("nan")),
                        dict(title="不同方法"), dict(mapping={k:v for k,v in body["mapping"].items() if k!="status"})):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                routes.vendor_comparison(dict(body, action="save", review_sha256=proof, **changes))
        path.write_bytes(path.read_bytes().replace(b"4.02", b"4.01"))
        with self.assertRaisesRegex(ValueError, "改变"):
            routes.vendor_comparison(dict(body, action="save", review_sha256=proof))
        self.assertEqual(len(self.db.overview(self.project)["results"]), 1)

    def test_duplicate_identity_digest_and_zero_readings(self):
        proofs = {s["name"]:s for s in self.model["params"]["provenance"]["inputs"]}
        qc, u = proofs[QC], proofs[UNKNOWN]
        path = self.root / "cases.csv"
        path.write_text("Sample,Analyte,Value,Unit,Status,SHA256\n" +
                        f"{QC},X,4,mg/L,OK,{qc['sha256']}\n" +
                        f"{qc['id']},X,4,mg/L,OK,{qc['sha256']}\n" +
                        f"{UNKNOWN},X,5,mg/L,OK,{qc['sha256']}\n" +
                        f"{u['sha256']},X,0,mg/L,OK,{u['sha256']}\n", encoding="utf-8")
        args = self.request(path)
        first, second, mismatch, zero = self.preview(args)["rows"]
        self.assertTrue(all("重复" in r["status"] and r["delta"] is None for r in [first, second]))
        self.assertIn("摘要不符", mismatch["status"])
        self.assertIsNone(zero["relative_pct"])
        self.assertEqual(zero["limit"], .1)
        self.assertAlmostEqual(zero["delta"], 5)
        args["mapping"].pop("sha256")
        with self.assertRaisesRegex(ValueError, "摘要"):
            self.preview(args)

    def test_linked_instrument_method_requires_matching_vendor(self):
        body = self.request(EXAMPLES / "厂商对照-教学.csv")
        path = self.root / "method.tsv"
        path.write_text("parameter\tvalue\nlaser_nm\t532\n", encoding="utf-8")
        opts = dict(project=self.project, asset=self.anchor, path=str(path), vendor="jasco", title="合成")
        proof = instrument_methods.handle(self.db, opts)["review_sha256"]
        method = instrument_methods.handle(self.db, dict(opts, save=True, review_sha256=proof))
        with self.assertRaisesRegex(ValueError, "同厂商"):
            self.preview(dict(body, method=method["id"]))
        report = self.preview(dict(body, method=method["id"], vendor="jasco"))
        self.assertEqual(report["vendor_comparison"]["method_record"]["sha256"], sha256(path.read_bytes()).hexdigest())

    def test_reject_ambiguous_tables(self):
        for suffix, sample in [(".csv", "Sample,Analyte,Value,Unit,Status,Flag\na,X,1,mg/L,OK,OK"),
                               (".tsv", "Sample\tAnalyte\tValue\tUnit\na\tX\t2"),
                               (".xml", "<results><result><x><y/></x></result></results>"),
                               (".json", '[{"Sample":"A","Sample":"B","Value":1,"Unit":"mg/L","Analyte":"X"}]')]:
            with self.subTest(suffix=suffix), self.assertRaises(ValueError):
                vendor_exchange.read(sample.encode(), suffix)
