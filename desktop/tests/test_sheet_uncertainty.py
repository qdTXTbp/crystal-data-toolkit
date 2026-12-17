"""The table editor and the archived paper renderer share decimal cases."""
import json
from pathlib import Path
from hashlib import sha256
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from workbench import tables, paper_tables
from workbench.store import Projects


class SheetUncertainty(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.db = Projects(self.folder / "demo.db")
        self.project = self.db.create("test")["id"]
        self.content = b"x,a,u,b,s\n1,2,0.1,3,0.1"
        self.source = self.db.import_file(self.project, "input.csv", "table", self.content)["id"]
        self.columns = [
            dict(role="X", unit="nm"),
            dict(role="Y", unit="Å", uncertainty=dict(mode="bracket", digits=2)),
            dict(role="误差", unit="Å"),
            dict(role="右Y", unit="mV", uncertainty=dict(mode="plusminus", digits=1)),
            dict(role="误差"),
        ]
        self.rows = [["x","a","u","b","s"],
                     ["420","1.23449999999999999999","0.012","-12.35","0.25"],
                     ["430","2.1200","","3.00","0"]]
        self.body = dict(project=self.project, asset=self.source, sha256=sha256(self.content).hexdigest(),
                         columns=self.columns, header=True, rows=self.rows)

    def result(self, op="sheet_table"):
        asset = tables.handle(self.db, dict(self.body, action="save"))
        return self.db.calculate(self.project, asset["id"], op, {})

    def paper(self, *sources):
        return self.db.calculate(self.project, sources[0]["asset"], "paper_table",
                                 dict(mode="sheet", sources=[s["id"] for s in sources]))

    def test_draft_to_result_and_publication(self):
        from server import routes_desktop as api
        tables.handle(self.db, dict(self.body, action="draft"))
        draft = tables.handle(self.db, self.body)["draft"]
        self.assertEqual(draft["columns"][1]["uncertainty"], self.columns[1]["uncertainty"])
        self.assertEqual(draft["rows"], self.rows)
        record = self.result("sheet_plot")
        source = self.db.asset(self.project, record["asset"])
        self.assertIn(self.rows[1][1].encode(),source["content"])
        self.assertEqual(record["data"]["series"][0]["errors"], [0.012,None])
        self.assertEqual(record["data"]["series"][1]["y"], [-12.35,3.0])
        self.assertEqual(self.db.asset(self.project,self.source)["content"],self.content)
        preview = paper_tables.compose(self.db,self.project,source,dict(mode="sheet",sources=[record["id"]]),[],preview=True)
        saved = self.paper(record)
        data = saved["data"]
        self.assertEqual(preview["rows"],data["rows"])
        self.assertEqual(preview["headings"],["样品","C1 x (nm)","C2 a (Å)","C4 b (mV)"])
        self.assertEqual([list(r.values())[2:] for r in data["rows"]],
                         [["1.234(12)","-12.4 ± 0.3"],["2.1200","3.00 ± 0"]])
        self.assertTrue(any("缺少不确定度" in w for w in data["warnings"]))
        self.assertEqual(data["paper_table"]["sheet_uncertainty"],record["data"]["sheet_uncertainty"])
        with patch.object(api,"store",return_value=self.db),patch.object(
                api.settings,"data_root",return_value=str(self.folder)):
            out=api.project_publication(dict(id=[self.project],result=[saved["id"]],width=["180"]))
            again=api.project_analyze(dict(project=self.project,asset=source["id"],operation="paper_table",
                                           parent=saved["id"]))
        self.assertEqual(again["data"],data)
        with ZipFile(out["path"]) as bundle:
            self.assertIn(b"1.234(12)",bundle.read("table.csv"))
            self.assertIn(self.rows[1][1].encode(),bundle.read("source_rows.csv"))
            self.assertEqual(json.loads(bundle.read("record.json")),saved)

    def test_cross_language_decimal_examples(self):
        cases=json.loads(Path(__file__).with_name("sheet_uncertainty_cases.json").read_bytes())
        self.assertEqual(len(cases),14)
        for digits in (1,2):
            batch=[case for case in cases if case["digits"]==digits]
            self.columns[1]["uncertainty"]["digits"]=self.columns[3]["uncertainty"]["digits"]=digits
            self.rows[1:]=[[str(i),case["value"],case["sigma"],case["value"],case["sigma"]]
                            for i,case in enumerate(batch)]
            rows=self.paper(self.result())["data"]["rows"]
            self.assertEqual([list(row.values())[2:] for row in rows],
                             [[case["bracket"],case["plusminus"]] for case in batch])

    def test_version_compatibility(self):
        first=self.result()
        self.assertEqual(len(self.paper(first,self.result())["data"]["rows"]),4)
        self.columns[1]["uncertainty"]["digits"]=1
        with self.assertRaisesRegex(ValueError,"规则不一致"):
            self.paper(first,self.result())
        del self.columns[1]["uncertainty"]
        partial=self.result()
        self.assertIn("C3 u (Å)",self.paper(partial)["data"]["rows"][0])
        del self.columns[3]["uncertainty"]
        with self.assertRaisesRegex(ValueError,"至少一列"):
            self.paper(self.result())

    def test_invalid_draft_can_be_corrected_but_not_archived(self):
        for v in ("-1","nan","1_0","1e9999","1e-325",".","1e-99999999"):
            self.rows[1][2]=v
            tables.handle(self.db,dict(self.body,action="draft"))
            with self.assertRaisesRegex(ValueError,"第 2 行 C3"):
                self.result()
        self.rows[1][2]="0.1"
        self.rows[1][1]="NaN"
        with self.assertRaisesRegex(ValueError,"估计值"):
            self.result()

    def test_invalid_pair_or_rule(self):
        for index,changes in [(2,dict(unit="nm")),(2,dict(role="普通")),(1,dict(role="X")),
                              (1,dict(uncertainty=dict(mode="bracket",digits=True))),
                              (1,dict(uncertainty=dict(mode="any",digits=1)))]:
            with patch.dict(self.columns[index],changes), self.assertRaises(ValueError):
                tables.handle(self.db,dict(self.body,action="draft"))
