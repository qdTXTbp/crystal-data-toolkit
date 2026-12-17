"""Optional physical-quantity metadata must not rewrite sheet measurements or legends."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from workbench import project_package, tables
from workbench.store import Projects


class SheetQuantities(TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = Projects(self.root/"项目"/"projects.sqlite3")
        self.project = self.db.create("quantities")["id"]
        self.content = b"seed\n1\n2"
        self.source = self.db.import_file(self.project, "source.csv", "table", self.content)["id"]
        self.columns = [
            dict(role="标签",quantity=" 标识 "),
            dict(role="右Y",unit=" K ",quantity=" 温度 ",yOffset=-1),
            dict(role="误差",unit="K",quantity="温度不确定度"),
            dict(role="Y",unit="mV",quantity="  电压　"),
            dict(role="X",unit=" nm ",quantity=" 波长 "),
            dict(role="Y",unit="mV",quantity="电压",formula="C4*2",live=True,yOffset=12.5),
            dict(role="Z",quantity="高程"),
            dict(role="分组",quantity="批次"),
            dict(role="普通",quantity="普通列"),
            dict(role="备注",quantity="观察说明")]
        self.rows = [["点","T","s","A","  λ  ","B","Z","g","other","notes"],
                     ["P1","300","0.1","5","420","","1","A","12",""],
                     ["P2","301","0.2","7","430","","2","A","13",""]]
        self.key = dict(project=self.project,asset=self.source)
        self.body = dict(**self.key,columns=self.columns,rows=self.rows,
                         sha256=sha256(self.content).hexdigest(),header=True)

    def save(self):
        return tables.handle(self.db,dict(deepcopy(self.body),action="save"))["id"]

    def plot(self,key):
        return self.db.calculate(self.project,key,"sheet_plot",{})

    def test_column_order_independent_axes_and_formula(self):
        key = self.save()
        result = self.plot(key)
        data = result["data"]
        self.assertEqual(data["axis_columns"],{
            "x":[dict(column=5,title="  λ  ",quantity="波长",unit="nm")],
            "y":[dict(column=4,title="A",quantity="电压",unit="mV"),
                 dict(column=6,title="B",quantity="电压",unit="mV")],
            "y2":[dict(column=2,title="T",quantity="温度",unit="K")]})
        self.assertEqual([c["quantity"] for c in result["params"]["columns"]],
                         [c["quantity"].strip() for c in self.columns])
        self.assertEqual(data["series"][2]["label"],"C6 B (mV) [ΔY=+12.5]")
        self.assertEqual(data["series"][2]["y"],[22.5,26.5])
        self.assertEqual([r["C6 B (mV)"] for r in data["rows"]],[10,14])
        table = self.db.calculate(self.project,key,"sheet_table",{})["data"]
        self.assertNotIn("axis_columns",table)
        self.assertEqual(table["rows"],data["rows"])
        for col in self.columns:
            del col["quantity"]
        old = self.save()
        before = self.plot(old)["data"]
        self.assertEqual(before["series"],data["series"])
        self.assertEqual(before["rows"],data["rows"])
        self.assertEqual(before["plot_limits"],data["plot_limits"])
        self.assertTrue(all(c["quantity"]=="" for cols in before["axis_columns"].values() for c in cols))
        self.assertEqual(self.db.asset(self.project,key)["content"],self.db.asset(self.project,old)["content"])
        self.assertEqual(self.db.asset(self.project,self.source)["content"],self.content)

    def test_without_headers_whitespace_absence_and_unicode_boundary(self):
        self.body.update(header=False,rows=[["1","2"],["2","3"]],
                         columns=[dict(role="X",quantity="\u3000  "),dict(role="Y",quantity="  "+"𠮷"*48+" ")])
        key = self.save()
        info = tables.handle(self.db,dict(self.key,asset=key))
        self.assertNotIn("quantity", info["sheet"]["columns"][0])
        self.assertEqual(self.plot(key)["data"]["axis_columns"],{
            "x":[dict(column=1,title="",quantity="",unit="")],
            "y":[dict(column=2,title="",quantity="𠮷"*48,unit="")],
            "y2":[]})
        self.body["columns"] = [dict(role="X"),dict(role="Y",quantity="")]
        self.assertTrue(all("quantity" not in c for c in self.plot(self.save())["params"]["columns"]))

    def test_project_restore_draft_revision_and_saved_result(self):
        key = self.save()
        published = self.plot(key)
        self.columns[1]["quantity"] = " 温度 T "
        tables.handle(self.db,dict(deepcopy(self.body),action="draft"))
        original = tables.handle(self.db,dict(self.key,paged=True))
        self.assertEqual(original["draft"]["columns"][1]["quantity"],"温度 T")
        preview = project_package.preview(self.db,self.root,self.project)
        package = project_package.export(self.db,self.root,dict(project=self.project,confirmed=True,
                                                                review=preview["review"]))
        target = project_package.restore(Path(package["path"]),self.root)
        copy = Projects(Path(target["path"])/"项目"/"projects.sqlite3")
        reopened = tables.handle(copy,dict(self.key,paged=True))
        self.assertEqual(reopened["revision"],original["revision"])
        self.assertEqual(reopened["draft"],original["draft"])
        self.assertEqual(tables.handle(copy,dict(self.key,asset=key))["sheet"]["columns"][1]["quantity"],"温度")
        self.assertEqual(copy.result(self.project,published["id"]),published)
        self.assertEqual(copy.calculate(self.project,key,"sheet_plot",{})["data"],published["data"])

    def test_invalid_quantity_at_editor_and_saved_result_boundaries(self):
        asset = self.db.asset(self.project,self.save())
        meta = json.loads(asset["metadata"])
        for bad in (None,1,True,{},[],1.2,"𠮷"*49,"A\x00B","bad\n","A\tB","\x85","A\u202eB",
                    "a\u2028b","a\u2029b","\ud800"):
            with self.subTest(quantity=repr(bad)):
                self.columns[-1]["quantity"] = bad
                for action in ("draft","save"):
                    with self.assertRaisesRegex(ValueError,"物理量"):
                        tables.handle(self.db,dict(self.body,action=action))
                meta["sheet"]["columns"][-1]["quantity"] = bad
                broken = dict(asset,metadata=json.dumps(meta))
                for plot in (False,True):
                    with self.assertRaisesRegex(ValueError,"物理量"):
                        tables.sheet_result(broken,plot)
                with patch.object(self.db,"asset",return_value=broken),self.assertRaisesRegex(ValueError,"物理量"):
                    tables.handle(self.db,self.key)

    def test_invalid_restored_draft_does_not_get_rewritten(self):
        tables.handle(self.db,dict(deepcopy(self.body),action="draft"))
        path = self.db.path.with_suffix(self.db.path.suffix+".drafts")
        with sqlite3.connect(path) as db:
            value = json.loads(db.execute("SELECT data FROM sheets").fetchone()[0])
            value["columns"][0]["quantity"] = "x\ny"
            encoded = json.dumps(value)
            db.execute("UPDATE sheets SET data=?",(encoded,))
        db.close()
        with self.assertRaisesRegex(ValueError,"物理量"):
            tables.handle(self.db,self.key)
        with sqlite3.connect(path) as db:
            self.assertEqual(db.execute("SELECT data FROM sheets").fetchone()[0],encoded)
        db.close()
