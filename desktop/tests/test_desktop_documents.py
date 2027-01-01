import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from workbench import documents,tables
from workbench.store import Projects


class Documents(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.db=Projects(Path(tmp.name)/"demo.sqlite3")
        self.project=self.db.create("sample")["id"]

    def test_layout_isolation(self):
        assets=[self.db.import_file(self.project,f"{i}.csv","table",b"x,y\n1,2")["id"] for i in range(10)]
        state=dict(tabs=[dict(asset=a,view="source") for a in assets],active=assets[6],pinned=assets[0],ratio=.4)
        meta=self.db.overview(self.project)
        normalized=documents.layout(self.db,meta,state)
        self.assertEqual(documents.read(Projects(self.db.path),meta),normalized)
        other=self.db.overview(self.db.create("other")["id"])
        self.assertEqual(documents.read(self.db,other),{})
        with self.assertRaises(ValueError):
            documents.layout(self.db,other,state)
        with self.assertRaises(ValueError):
            documents.layout(self.db,meta,dict(state,ratio=float("nan")))
        with self.assertRaises(ValueError):
            documents.layout(self.db,meta,dict(state,tabs=state["tabs"]*2))

    def test_sidebar_swap_restore_legacy_and_isolation(self):
        meta = self.db.overview(self.project)
        old = dict(tabs=[], left=305, right=206, hideInfo=True, ratio=.45)
        self.assertIs(documents.validate(meta, old)["treeRight"], False)
        swapped = documents.layout(self.db, meta, dict(old, treeRight=True))
        restored = documents.read(Projects(self.db.path), meta)
        self.assertEqual(restored, swapped)
        for field, expected in old.items():
            self.assertEqual(restored[field], expected)
        self.assertIs(restored["treeRight"], True)
        other = self.db.overview(self.db.create("independent")["id"])
        self.assertEqual(documents.read(self.db, other), {})
        documents.layout(self.db, other, old)
        self.assertIs(documents.read(self.db, other)["treeRight"], False)
        self.assertEqual(documents.read(self.db, meta), swapped)

    def test_malformed_sidebar_choice_cannot_replace_a_valid_session(self):
        asset = self.db.import_file(self.project,"table.csv","table",b"x,y\n1,2")["id"]
        meta = self.db.overview(self.project)
        state = dict(tabs=[dict(asset=asset,view="source")], active=asset, pinned=asset,
                     treeRight=True, left=280, right=230, hideTree=True)
        saved = documents.layout(self.db, meta, state)
        for value in (0, 1, "true", None, [True], {}):
            bad = dict(saved, treeRight=value)
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    documents.layout(self.db, meta, bad)
                self.assertEqual(documents.validate(meta, bad, restoring=True),
                                 dict(saved, treeRight=False))
                self.assertEqual(documents.read(self.db, meta), saved)

    def test_sheet_view_isolation_and_validation(self):
        raw = b"x,y,z\n1,2,3"
        items = [self.db.import_file(self.project,f"{i}.csv","table",raw) for i in range(10)]
        key = items[0]["id"]
        meta = self.db.overview(self.project)
        sha = hashlib.sha256(raw).hexdigest()
        views = {item["id"]:dict(sha256=sha,revision="",rows=100000,cols=28,
                 r=99999-i,c=27,endR=3,endC=2,firstRow=99990,firstCol=22,chart=i%2==0)
                 for i,item in enumerate(items)}
        state = dict(tabs=[dict(asset=k,view="source") for k in views],active=key,sheetViews=views)
        saved = documents.layout(self.db,meta,state)
        self.assertEqual(documents.read(Projects(self.db.path),meta)["sheetViews"],views)
        for changes in [dict(rows=0),dict(rows=150001),dict(endC=28),dict(firstRow=True),
                        dict(r=-1),dict(firstCol=29),dict(c=0.5),dict(chart=1),
                        dict(text="raw"),dict(revision="wrong"),dict(sha256="different")]:
            bad = dict(state,sheetViews={**views,key:dict(views[key],**changes)})
            with self.subTest(**changes),self.assertRaises(ValueError):
                documents.layout(self.db,meta,bad)
            restored = documents.validate(meta,bad,restoring=True)
            self.assertEqual(len(restored["sheetViews"]),9)
            self.assertEqual(restored["tabs"],saved["tabs"])
        self.assertEqual(documents.read(self.db,meta),saved)

    def test_sheet_display_is_bounded_and_cannot_embed_cell_values(self):
        asset = dict(kind="table",sha256="h")
        state = dict(sha256="h",revision="",rows=32,cols=4,r=3,c=0,
                     endR=4,endC=2,firstRow=1,firstCol=0,chart=False)
        self.assertEqual(documents.sheet_view(asset,state),state)
        display = dict(first=True,pinned=2,widths={"1":155},order=[2,False])
        modified = dict(state,display=display)
        self.assertEqual(documents.sheet_view(asset,modified),modified)
        for change in ({"first":1},{"pinned":5},{"widths":{"2":900}},
                       {"widths":{"7":160}},{"order":[3,"YES"]},
                       {"filter":"confidential"},{"order":[True,False]}):
            with self.subTest(change=change),self.assertRaises(ValueError):
                documents.sheet_view(asset,dict(state,display=change))

    def test_recover_valid_documents_only(self):
        from sqlite3 import connect
        from contextlib import closing

        ids = [self.db.import_file(self.project,"run.csv","table",f"x,y\n1,{i}".encode())["id"]
               for i in range(14)]
        other = self.db.create("elsewhere")["id"]
        foreign = self.db.import_file(other,"run.csv","table",b"x,y\n1,2")["id"]
        meta = self.db.overview(self.project)
        tabs = [dict(asset=k,view="source") for k in ids[:12]]
        closed = [dict(asset=ids[12],view="source",closedAt=4),
                  dict(asset=ids[13],view="source",closedAt=9)]
        state = dict(tabs=tabs,closed=closed,active=ids[8],pinned=ids[0],ratio=.42)
        saved = documents.layout(self.db,meta,state)
        self.assertEqual(documents.read(Projects(self.db.path),meta),saved)
        for index in (-1,256,True,3.5,"4"):
            with self.subTest(index=index),self.assertRaises(ValueError):
                documents.layout(self.db,meta,dict(state,closed=[dict(closed[0],closedAt=index)]))
        # Simulate a stale local session after the underlying library was restored.
        bad = dict(state,active=foreign,pinned=ids[12],left=1,hideTree=3,
                   tabs=[dict(asset=foreign,view="source"),*tabs[:6],None,
                         dict(asset=ids[1],result="old",view="plot"),*tabs[6:]],
                   closed=[tabs[1],closed[0],dict(closed[1],closedAt=False)])
        with self.assertRaises(ValueError):
            documents.layout(self.db,meta,bad)
        with closing(connect(str(self.db.path)+".layout")) as conn, conn:
            conn.execute("UPDATE layouts SET state=? WHERE project=?",(json.dumps(bad),self.project))
        recovered = documents.read(Projects(self.db.path),meta)
        self.assertEqual(recovered["tabs"],saved["tabs"])
        self.assertEqual(recovered["active"],ids[0])
        self.assertIsNone(recovered["pinned"])
        self.assertEqual(recovered["closed"][0],saved["closed"][0])
        self.assertEqual(recovered["closed"][1],dict(asset=ids[13],result=None,view="source"))
        self.assertEqual(recovered["ratio"],.42)
        self.assertEqual(recovered["left"],248)
        self.assertFalse(recovered["hideTree"])
        self.assertEqual(documents.layout(self.db,meta,recovered),recovered)

    def test_closed_history(self):
        a,b=[self.db.import_file(self.project,i,"table",b"x,y\n1,2")["id"] for i in ("a.csv","b.csv")]
        meta=self.db.overview(self.project)
        doc=dict(asset=a,view="source")
        history=dict(tabs=[],closed=[doc])
        saved=documents.layout(self.db,meta,history)
        self.assertEqual(documents.read(Projects(self.db.path),meta),saved)
        self.assertEqual(saved["closed"][0]["asset"],a)
        self.assertEqual(documents.validate(meta,{"tabs":[]})["closed"],[])
        for bad in [dict(active=a),dict(pinned=a),dict(tabs=[doc],active=a),
                    dict(closed=[doc]*33),dict(closed=[dict(doc,asset="other")]),
                    dict(closed=[dict(doc,result=b)]),dict(closed=None)]:
            with self.assertRaises(ValueError):
                documents.layout(self.db,meta,dict(history,**bad))
        self.assertEqual(documents.read(self.db,meta),saved)

    def test_derived_table(self):
        raw=b'x,y\n1,2\n2,4\n'
        asset=self.db.import_file(self.project,"s.csv","table",raw)
        request=dict(project=self.project,asset=asset["id"])
        source=tables.handle(self.db,request)
        data=source["rows"]
        data[1][0]="#text"
        data[2][0]="a,b"
        saved=tables.handle(self.db,dict(request,action="save",sha256=source["sha256"],
            header=True,columns=[{"role":"标签"},{"role":"Y","unit":"a.u."}],rows=data))
        derived=tables.handle(self.db,dict(request,asset=saved["id"]))
        self.assertEqual(derived["rows"],data)
        self.assertEqual(derived["sheet"]["parent"],asset["id"])
        self.assertEqual(derived["sheet"]["source_sha256"],hashlib.sha256(raw).hexdigest())
        self.assertEqual(self.db.asset(self.project,asset["id"])["content"],raw)
        self.assertEqual(len(self.db.overview(self.project)["assets"]),2)

    def test_draft_recovery_and_discard(self):
        a=self.db.import_file(self.project,"draft.csv","table",b"x,y\n1,2")
        request=dict(project=self.project,asset=a["id"])
        original=tables.handle(self.db,request)
        draft=dict(request,action="draft",sha256=original["sha256"],rows=[["a","b"]],
                   columns=[{"role":"X"},{"role":"Y"}])
        tables.handle(self.db,draft)
        restored=tables.handle(Projects(self.db.path),request)
        self.assertEqual(restored["rows"],original["rows"])
        self.assertEqual(restored["draft"]["rows"],draft["rows"])
        with self.assertRaises(ValueError):
            tables.handle(self.db,dict(draft,action="discard",sha256="wrong"))
        tables.handle(self.db,dict(draft,action="discard"))
        self.assertIsNone(tables.handle(self.db,request)["draft"])
        tables.handle(self.db,draft)
        tables.handle(self.db,dict(draft,action="save"))
        self.assertIsNone(tables.handle(self.db,request)["draft"])

    def test_dependencies_and_invalid_draft(self):
        a = self.db.import_file(self.project,"calc.csv","table",b"x,y\n1,2")
        request = dict(project=self.project,asset=a["id"],sha256=self.db.asset(self.project,a["id"])["sha256"],header=True,
                       rows=[["x","z","y","old"],["2","999","999","123"],["4","0","0","234"]],
                       columns=[dict(role="X"),dict(role="Y",live=True,formula="C3-mean(C3)",
                          digits=3,markers=True,color=2,line=2),dict(role="普通",live=True,formula="C1*3"),
                          dict(role="普通",formula="C1*100")])
        reply = tables.handle(self.db,dict(request,action="draft"))
        self.assertEqual(reply["updates"],{"1":["-3.0","3.0"],"2":["6.0","12.0"]})
        request["rows"][1][0]="10"
        saved = tables.handle(self.db,dict(request,action="save"))
        fresh = tables.handle(self.db,dict(project=self.project,asset=saved["id"]))
        self.assertEqual(fresh["rows"][1],["10","9.0","30.0","123"])
        self.assertEqual(fresh["sheet"]["columns"][1]["digits"],3)
        self.assertEqual(fresh["sheet"]["columns"][1]["color"],2)
        for invalid in ("C2","1/0","C99","C3"):
            request["columns"][2]["formula"]=invalid
            reply = tables.handle(self.db,dict(request,action="draft"))
            self.assertEqual(set(reply["issues"]),{"1","2"})
            self.assertEqual(reply["updates"]["1"],["",""])
            with self.assertRaisesRegex(ValueError,"待重算"):
                tables.handle(self.db,dict(request,action="save"))
        self.assertEqual(len(self.db.overview(self.project)["assets"]),2)

    def test_sheet_publication(self):
        from io import BytesIO
        from zipfile import ZipFile
        from openpyxl import load_workbook
        from workbench import publication
        a=self.db.import_file(self.project,"raw.csv","table",b"x,y\n1,2")
        key=dict(project=self.project,asset=a["id"])
        request=dict(**key,action="save",sha256=tables.handle(self.db,key)["sha256"],header=True,
            columns=[dict(role="X",unit="nm"),dict(role="Y",unit="a.u.",markers=True),
                     dict(role="误差"),dict(role="Y",unit="a.u.",color=3)],
            rows=[["wave","signal","sigma","fit"],["400","1.235","0.01","1.23"],
                  ["410","", "", "1.4"],["420","1.6","0.02","1.59"]])
        saved=tables.handle(self.db,request)
        for method in ("sheet_table","sheet_plot"):
            record=self.db.calculate(self.project,saved["id"],method,{})
            if method=="sheet_plot":
                self.assertEqual(record["data"]["series"][0]["errors"],[.01,None,.02])
                self.assertEqual(record["data"]["series"][1]["color"],3)
                self.assertTrue(record["data"]["warnings"])
            with ZipFile(BytesIO(publication.build(record,"demo",dict(width=180)))) as bundle:
                self.assertIn(b"1.235",bundle.read("table.csv"))
                self.assertEqual(load_workbook(BytesIO(bundle.read("table.xlsx"))).active["B2"].value,1.235)
                self.assertIn(b"signal",bundle.read("figure.svg"))
        request["columns"][0]["axes"]=dict(xLog=True,yLog=True,xReverse=True,yReverse=True)
        log=tables.handle(self.db,request)
        record=self.db.calculate(self.project,log["id"],"sheet_plot",{})
        with ZipFile(BytesIO(publication.build(record,"log",{}))) as bundle:
            self.assertTrue(json.loads(bundle.read("manifest.json"))["style"]["reverse"])
        request["rows"][1][2]="2"
        invalid=tables.handle(self.db,request)
        with self.assertRaisesRegex(ValueError,"误差下界"):
            self.db.calculate(self.project,invalid["id"],"sheet_plot",{})
        request["columns"][3]["unit"]="K"
        bad=tables.handle(self.db,request)
        with self.assertRaisesRegex(ValueError,"单位"):
            self.db.calculate(self.project,bad["id"],"sheet_plot",{})

    def test_formula(self):
        rows=[["X","Y"]]+[[str(i),"2"] for i in range(100000)]
        values=tables.formula(rows,"(C1-mean(C1))*sqrt(C2**2)",True)
        self.assertEqual(len(values),100000)
        self.assertEqual([values[0],values[-1]],["-99999.0","99999.0"])
        for expr in ("C1/0","C3","C1.real","__import__('os')","sqrt(-1)","C1[0]"):
            with self.assertRaises(ValueError):
                tables.formula(rows[:5],expr,True)
