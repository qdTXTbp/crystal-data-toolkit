"""Report a saved group prediction once, bound to the reviewed model and members."""
from hashlib import sha256
from io import BytesIO
import json
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

import test_workflow_quantitation as cases
from workbench import outputs, publication, workflow_groups as groups


class QuantitationReport(TestCase):
    def setUp(self):
        self.f = cases.WorkflowQuantitation()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.folder = self.f.store.path.parent / "分析结果"

    def action(self, op, **kwargs):
        return groups.handle(self.f.store, dict(self.body, action=op, **kwargs), self.folder)

    def prepare(self, *names):
        model, samples = self.f.linear(*names)
        group = self.f.begin(samples)
        self.body = dict(project=self.f.project, group=group["id"], operation="peaks",
                         kind="comparison", formats=["html", "tex", "docx"])
        original = self.action("summary")
        self.assertNotIn("quantitations", original)
        preview = self.f.preview(group, model, samples)
        self.saved = self.f.save(group, model, samples, preview["review_sha256"])
        with self.assertRaises(ValueError):
            self.action("export", token=original["token"])
        current = self.action("summary")
        self.assertNotEqual(original["token"], current["token"])
        self.assertEqual(len(current["quantitations"]), 1)
        entry = current["quantitations"][0]
        self.assertEqual(entry["source"]["result"], model["id"])
        self.assertEqual(entry["result"], self.saved["id"])
        self.assertEqual([r["asset"] for r in entry["rows"]], [s["asset"] for s in samples])
        self.body.update(action="export", token=current["token"])
        return entry

    def export(self, progress):
        store = self.f.store
        return groups.report(store, groups.snapshot(store, self.body), self.body, self.folder, progress)

    def test_resume_once_per_model_and_verify_output_links(self):
        entry = self.prepare("qc_A", "u_A", "u_high")
        self.assertAlmostEqual(entry["rows"][1]["predicted"], 2.5)
        self.assertIsNone(entry["rows"][2]["predicted"])

        def interrupt(message, *args, **kwargs):
            if message.startswith("生成 HTML"):
                raise OSError("synthetic interruption")

        with self.assertRaises(OSError):
            self.export(interrupt)
        self.assertEqual(self.action("summary")["resume_candidates"], 4)
        with patch.object(publication, "build", side_effect=AssertionError("rendered twice")):
            done = self.export(lambda *a, **kw: None)
        self.assertEqual(done["reused"], 4)
        with ZipFile(done["path"]) as report:
            manifest = json.loads(report.read("workflow.json"))
            saved = manifest["quantitations"][0]
            self.assertNotIn("quantitations", manifest["statistics"])
            raw_csv = report.read("workflow-quantitation.csv")
            self.assertEqual(manifest["quantitation_csv_sha256"], sha256(raw_csv).hexdigest())
            self.assertEqual(len(raw_csv.decode("utf-8-sig").splitlines()), 4)
            raw = report.read("0004.zip")
            self.assertEqual(saved["package"], "0004.zip")
            self.assertEqual(saved["package_sha256"], sha256(raw).hexdigest())
            with ZipFile(BytesIO(raw)) as nested:
                record = nested.read("record.json")
                self.assertEqual(sha256(record).hexdigest(), saved["record_sha256"])
                self.assertEqual(json.loads(record)["id"], self.saved["id"])
                self.assertIn("quantitation-model.json", nested.namelist())
            self.assertIn("整批定量与独立质控", report.read("report.html").decode())
            self.assertIn("figures/0004.png", report.read("report.tex").decode())
            self.assertIn("figures/0004.png", report.namelist())
            with ZipFile(BytesIO(report.read("report.docx"))) as word:
                self.assertIn(self.saved["id"], word.read("word/document.xml").decode())
        linked = outputs.inspect(self.f.store, self.f.project, done["output"], self.folder, self.saved["id"])
        self.assertEqual(linked["status"], "verified")
        self.assertTrue(linked["image"])

    def test_failed_control_keeps_reason_but_no_unknown_concentration(self):
        entry = self.prepare("qc_B", "u_B")
        self.assertEqual(entry["qc_status"], "fail")
        self.assertIsNone(entry["rows"][1]["predicted"])
        done = self.action("export")
        with ZipFile(done["path"]) as report:
            self.assertIn("质控未通过", report.read("report.html").decode())
            with ZipFile(BytesIO(report.read("0003.zip"))) as nested:
                data = json.loads(nested.read("quantitation-model.json"))
                self.assertEqual([r["predicted"] for r in data["rows"] if r["role"] == "unknown"], [None])
