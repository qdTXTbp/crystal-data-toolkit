"""Batch mapping contracts. Synthetic cases from CSV-E3-MAP-01 and CSV-E3-MAP-02."""
import json
import tempfile
import unittest
from pathlib import Path

from workbench import batches
from workbench.store import Projects

CASES = json.loads(Path(__file__).with_name("batch_mapping_cases.json").read_text(encoding="utf8"))


class BatchMapping(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.db = Projects(Path(tmp.name) / "samples.sqlite3")
        self.project = self.db.create("synthetic")["id"]
        self.assets = {}
        for case in CASES:
            item = self.db.import_file(self.project, case["id"]+".csv", "raman",
                                       case["csv"].encode(), case["mapping"])
            self.assets[case["id"]] = item["id"]
        self.template = self.make_template("auto")

    def make_template(self, key):
        result = self.db.calculate(self.project, self.assets[key], "peaks", {})
        return batches.save(self.db, dict(project=self.project, result=result["id"], title="mapping"))["id"]

    def check_preview(self, template):
        items = batches.describe(self.db, self.project, template)["items"]
        expected = {self.assets[c["id"]] for c in CASES if c["compatible"]}
        self.assertEqual(len(items), 12)
        self.assertEqual({v["name"] for v in items if not v["reason"]},
                         {k+".csv" for k,v in self.assets.items() if v in expected})

    def test_auto_and_explicit(self):
        self.check_preview(self.template)
        self.check_preview(self.make_template("explicit_default"))

    def downgrade_template(self):
        with self.db.connect() as db:
            spec = json.loads(db.execute("SELECT spec FROM method_templates WHERE id=?", (self.template,)).fetchone()[0])
            spec.pop("mapping_version", None)
            spec["mapping"] = None
            db.execute("UPDATE method_templates SET spec=? WHERE id=?", (json.dumps(spec), self.template))

    def test_legacy_template(self):
        self.downgrade_template()
        self.check_preview(self.template)

    def test_resume_legacy_job(self):
        body = dict(project=self.project, template=self.template)
        job = batches.handle(self.db, dict(body, action="create", assets=[self.assets["auto"]]))["id"]
        self.downgrade_template()
        # Previously two automatic mappings passed even if their axis names differed.
        with self.db.connect() as db:
            db.execute("UPDATE analysis_items SET asset=? WHERE job=?",
                       (self.assets["auto_x_renamed_bad"], job))
        for action in ("step", "retry", "step"):
            item = batches.handle(self.db, dict(body, action=action, job=job))["items"][0]
            if action == "step":
                self.assertEqual(item["status"], "failed")
                self.assertIn("表头", item["error"])
                self.assertIsNone(item["result"])

    def test_create_rechecks_schema(self):
        for case in CASES:
            with self.subTest(case=case["id"]):
                body = dict(action="create", project=self.project, template=self.template,
                            assets=[self.assets[case["id"]]])
                if case["compatible"]:
                    self.assertEqual(batches.handle(self.db,body)["items"][0]["status"], "pending")
                else:
                    with self.assertRaisesRegex(ValueError,"不兼容"):
                        batches.handle(self.db,body)

    def test_reimport_equivalent(self):
        raw=CASES[0]["csv"].encode()
        same=self.db.import_file(self.project,"auto.csv","raman",raw,
                                 {"header":["X","A","备注","B"],"x_column":1,"y_columns":[2,4]})
        self.assertEqual(same["id"], self.assets["auto"])
        with self.assertRaisesRegex(ValueError,"映射"):
            self.db.import_file(self.project,"auto.csv","raman",raw,{"y_columns":[4,2]})
