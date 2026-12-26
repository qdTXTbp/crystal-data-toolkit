"""Intake guards use a disposable project and manufactured inputs only."""
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from core import settings
from workbench import intake, tables
from workbench.store import Projects


class IntakeCase(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=Path(__file__).parent)))
        self.db = Projects(self.root / "测试.sqlite3")
        self.enterContext(patch.dict(os.environ, CRYSTAL_DATA_ROOT=str(self.root),
                                     CRYSTAL_PROJECT_DB=str(self.db.path)))
        self.enterContext(patch.object(settings, "_settings_path", return_value=str(self.root / "test.ini")))
        from server import routes_desktop
        self.routes = routes_desktop
        self.enterContext(patch.object(routes_desktop, "store", return_value=self.db))
        self.enterContext(patch.object(routes_desktop.settings, "data_root", return_value=self.root))
        self.project = self.db.create("合成数据")["id"]
        self.path = self.root / "光谱，表格.csv"
        self.content = "λ,信号,空白,备注\n420,1e-6,,A\n430,2e-5,0.01,B\n".encode("gb18030")
        self.path.write_bytes(self.content)
        self.layout = dict(sha256=sha256(self.content).hexdigest(), header=True, columns=[
            dict(role="X", unit="nm"), dict(role="Y", unit="A"),
            dict(role="误差", unit="A"), dict(role="备注", unit="")])

    def submit(self, **changes):
        request = dict(project=self.project, kind="table", paths=[str(self.path)],
                       table_selections={str(self.path): self.layout})
        return self.routes.project_add({**request, **changes})

    def test_text_inputs(self):
        cases = json.loads(Path(__file__).with_name("intake_cases.json").read_text("utf-8"))
        self.assertEqual(len(cases), 8)
        for case in cases:
            with self.subTest(case=case['id']):
                content = case["text"].encode(case["encoding"])
                ui = intake.inspect(self.path, content, "table")
                self.assertEqual([r for _, r in ui["rows"]], case["rows"])
                self.assertEqual(ui["blanks"], case["blanks"])
                self.assertEqual(ui["nonfinite"], case["nonfinite"])
                self.assertEqual([r["line"] for r in ui["irregular"]], case["irregular"])
                self.assertEqual(ui["sha256"], sha256(content).hexdigest())

    def test_preview_is_read_only_and_layout_is_recoverable(self):
        for mode in ("text", "table"):
            data = self.routes.inspect_document({"path": str(self.path), "mode": mode})
            self.assertEqual(data["encoding"], "GB18030")
            self.assertEqual(data["source_lines"][1], [2, "420,1e-6,,A"])
            self.assertEqual(data["rows"][1], [2, ["420", "1e-6", "", "A"]])
            self.assertEqual(self.db.overview(self.project)["assets"], [])
        result = self.submit()
        self.assertEqual(result["errors"], [])
        key = result["added"][0]["id"]
        opened = tables.handle(self.db, {"project": self.project, "asset": key, "action": "open"})
        self.assertTrue(opened["sheet"]["header"])
        self.assertEqual(opened["sheet"]["columns"], self.layout["columns"])
        self.assertEqual(opened["rows"][1][1:3], ["1e-6", ""])
        self.assertIsNone(opened["draft"])
        self.assertEqual(self.path.read_bytes(), self.content)
        self.assertEqual(self.db.asset(self.project, key)["content"], self.content)
        self.assertEqual(self.submit()["added"][0]["id"], key)
        self.layout["columns"][0]["unit"] = "Å"
        self.assertFalse(self.submit()["added"])

    def test_replacing_one_source_does_not_reassign_the_mapping(self):
        self.path.write_bytes(self.content.replace(b"420", b"451"))
        result = self.submit()
        self.assertFalse(result["added"])
        self.assertIn("预览", result["errors"][0])
        result = self.submit(kind="uvvis", table_selections=None,
                             reviewed_files={str(self.path): self.layout["sha256"]})
        self.assertFalse(result["added"])
        self.assertIn("变化", result["errors"][0])
        self.assertEqual(self.db.overview(self.project)["assets"], [])

    def test_never_evaluate_expressions_from_import_metadata(self):
        for item in ({"formula": "1+1"}, {"unit": "Å" * 49}, {"role": "X"}, {"unit": "a\nb"}):
            with self.subTest(item=item):
                columns = [*self.layout["columns"]]
                columns[1] = {**columns[1], **item}
                with self.assertRaises(ValueError):
                    intake.mapping(self.content, {**self.layout, "columns": columns})
        with self.assertRaises(ValueError):
            self.submit(table_selections={})
        with self.assertRaises(ValueError):
            self.submit(reviewed_files={"unknown": "0"*64})

    def test_compatibility_without_intake(self):
        result = self.submit(table_selections=None)
        self.assertEqual(result["errors"], [])
        self.assertIsNone(tables.handle(self.db, {"project": self.project,
            "asset": result["added"][0]["id"]})["sheet"])
