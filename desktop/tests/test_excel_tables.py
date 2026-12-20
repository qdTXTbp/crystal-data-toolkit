"""Workbook table identity, import boundaries and downstream readers."""
from datetime import date
import hashlib
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from openpyxl import Workbook

from server import routes_desktop as routes
from workbench import analysis, excel_tables, tables
from workbench.store import Projects, input_record


def make_book():
    w = Workbook()
    a = w.active
    a.title = "测点"
    a.append(["编号", "日期", "信号"])
    a.append(["003", date(2025, 1, 2), .25])
    a["C2"].number_format = "0%"
    a["A4"] = "005"
    a.row_dimensions[2].hidden = True
    b = w.create_sheet("独立")
    b.sheet_state = "veryHidden"
    b.append(["波长", "透射率"])
    for x in range(400, 404):
        b.append([x, x - 350])
    w.create_sheet("公式")["B2"] = "=1+2"
    w.create_sheet("合并").merge_cells("A1:C2")
    w.create_sheet("空白")
    w.create_sheet("越界")["DY1"] = 1
    w.create_sheet("错误")["A1"] = "#N/A"
    stream = BytesIO()
    w.save(stream)
    return stream.getvalue()


class ExcelTables(TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.db = Projects(root/"work.db")
        self.project = self.db.create("XLSX 合成")["id"]
        self.path = root/"示范.xlsx"
        self.raw = make_book()
        self.path.write_bytes(self.raw)
        for target, key, value in [(routes, "store", self.db), (routes.settings, "data_root", str(root))]:
            mock = patch.object(target, key, return_value=value)
            mock.start()
            self.addCleanup(mock.stop)
        self.preview = routes.project_xlsx(dict(path=str(self.path)))
        self.digest = hashlib.sha256(self.raw).hexdigest()

    def add(self, names):
        path = str(self.path)
        return routes.project_add(dict(project=self.project, paths=[path], kind="table",
            xlsx_selections={path: dict(sha256=self.preview["sha256"], sheets=names)}))

    def test_selected_tables_preserve_coordinates_and_original(self):
        self.assertEqual(self.preview["sha256"], self.digest)
        self.assertEqual(self.preview["items"][1], dict(sheet="独立", index=2, state="veryHidden"))
        reply = self.add(["独立", "测点"])
        self.assertFalse(reply["errors"])
        ids = [a["id"] for a in reply["added"]]
        self.assertEqual(len(set(ids)), 2)
        self.assertEqual(self.add(["独立"])["added"][0]["id"], ids[0])
        a, b = [self.db.asset(self.project, key) for key in ids]
        self.assertEqual(a["content"], b["content"])
        self.assertEqual(input_record(a)["xlsx"]["sheet"], "独立")
        self.assertEqual(input_record(b)["xlsx"]["original_name"], self.path.name)
        self.assertEqual(excel_tables.extension_text(a).splitlines(), [
            "波长,透射率", "400,50", "401,51", "402,52", "403,53"])
        data = tables.handle(self.db, dict(project=self.project, asset=ids[1], action="open"))
        self.assertEqual(data["rows"][1:], [
            ["003", "2025-01-02T00:00:00", "0.25"], ["", "", ""], ["005", "", ""]])
        self.assertEqual(list(analysis.table_rows(b)), data["rows"])
        self.assertEqual(json.loads(b["metadata"])["rows"], data["rows"])
        self.assertEqual(routes.project_source(dict(project=self.project, asset=ids[1]))["rows"][3],
                         [4, ["005", "", ""]])
        self.assertEqual(self.path.read_bytes(), self.raw)

    def test_bad_sheets_do_not_replace_good_ones(self):
        result = self.add(["公式", "合并", "空白", "越界", "错误", "测点"])
        self.assertEqual(len(result["added"]), 1)
        self.assertEqual(len(result["errors"]), 5)
        self.assertTrue(any("B2" in s for s in result["errors"]))

    def test_reject_changed_workbook_or_ambiguous_selection(self):
        for invalid in [[], ["测点", "测点"], ["不存在"], [1], "测点", ["独立"]*33]:
            self.assertFalse(self.add(invalid)["added"])
        self.path.write_bytes(self.raw + b"changed")
        self.assertFalse(self.add(["测点"])["added"])
        self.assertFalse(self.db.overview(self.project)["assets"])
        with self.assertRaises(ValueError):
            self.db.import_file(self.project, "示范.xlsx", "table", self.raw)
        with self.assertRaises(ValueError):
            self.db.import_file(self.project, "示范.xlsx", "raman", self.raw)

    def test_bundled_example(self):
        path = Path(__file__).parents[1]/"docs"/"示例工程"/"宝石双表-合成练习.xlsx"
        raw = path.read_bytes()
        self.assertEqual([v["sheet"] for v in excel_tables.preview(raw)["items"]], ["折射率", "相对密度"])
        for name in ("折射率", "相对密度"):
            rows, info = excel_tables.extract(dict(content=raw, mapping={"xlsx_sheet": name}))
            self.assertEqual(info["rows"], 7)
            self.assertEqual(rows[3][0], "S-03")
