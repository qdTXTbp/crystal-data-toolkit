import hashlib
import tempfile
import unittest
from pathlib import Path

from workbench import tables
from workbench.store import Projects


class SheetPages(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(directory.cleanup)
        self.db=Projects(Path(directory.name)/"samples.db")
        p=self.db.create("demo")["id"]
        raw=("x,y\n"+"\n".join(f"{i},1" for i in range(100000))).encode()
        asset=self.db.import_file(p,"bulk.csv","table",raw)
        self.key=dict(project=p,asset=asset["id"],sha256=hashlib.sha256(raw).hexdigest())
        self.cols=[dict(role="X"),dict(role="Y",formula="C1*2",live=True)]

    def run_action(self, action, **kwargs):
        return tables.handle(self.db,dict(self.key,action=action,**kwargs))

    def collect(self, block):
        rows=block["rows"].copy()
        count=block["count"]
        while len(rows)<count:
            reply=self.run_action("page",ticket=block["ticket"],offset=len(rows),
                                  release=len(rows)+2048>=count)
            self.assertEqual(reply["offset"],len(rows))
            self.assertLessEqual(len(reply["rows"]),2048)
            rows.extend(reply["rows"])
        self.assertEqual(len(rows),count)
        return rows

    def test_sparse_edit_formulas_and_recovery(self):
        opening=self.run_action("open",paged=True)
        self.assertEqual(opening["pageSize"],2048)
        self.assertEqual(opening["revision"],"")
        self.assertEqual(len(opening["rows"]),2048)
        rows=self.collect(opening)
        self.assertEqual(rows[99999],["99998","1"])
        offset=2048*48
        tail=rows[offset:]
        tail[-1]=["222","-1"]
        staged=self.run_action("stage",offset=offset,rows=tail)
        meta=dict(count=len(rows),columns=self.cols,header=True)
        reply=self.run_action("draft",**meta,changes=[offset],ticket=staged["ticket"],revision="")
        self.assertEqual(reply["computed"]["keys"],["1"])
        calc=self.collect(reply["computed"])
        self.assertEqual(len(calc),100000)
        self.assertEqual(float(calc[-1][0]),444.)
        self.assertEqual(float(calc[2048][0]),4096.)
        self.db=Projects(self.db.path)
        reopened=self.run_action("open",paged=True)
        self.assertEqual(reopened["revision"],reply["revision"])
        self.assertEqual(self.collect(reopened)[-1],["99999","1"])
        self.assertEqual(self.collect(reopened["draft"])[-1][0],"222")
        with self.assertRaisesRegex(ValueError,"其他窗口"):
            self.run_action("draft",**meta,changes=[],revision="")
        with self.assertRaisesRegex(ValueError,"其他窗口"):
            self.run_action("discard",revision="")
        self.assertFalse(self.run_action("discard",revision="",closing=True)["discarded"])
        saved=self.run_action("save",**meta,revision=reply["revision"],changes=[])
        result=tables.handle(self.db,dict(self.key,asset=saved["id"]))
        self.assertEqual(float(result["rows"][-1][1]),444.)
        self.assertEqual(len(result["rows"]),100001)
        self.assertIsNone(self.run_action("open")["draft"])
        self.assertEqual(self.run_action("open")["sha256"],self.key["sha256"])

    def test_interrupted_and_wrong_scope(self):
        source=self.run_action("open",paged=True)
        for k in ("project","asset","sha256"):
            with self.assertRaises(ValueError):
                self.run_action("page",ticket=source["ticket"],offset=2048,**{k:"bad"})
        with self.assertRaises(ValueError):
            self.run_action("page",ticket=source["ticket"],offset=1)
        staged=self.run_action("stage",offset=0,rows=source["rows"])
        self.assertIsNone(self.run_action("open")["draft"])
        with self.assertRaisesRegex(ValueError,"分块缺失"):
            self.run_action("draft",ticket=staged["ticket"],changes=[0,2048],revision="",
                            count=100001,columns=self.cols)
        with self.assertRaises(ValueError):
            self.run_action("stage",ticket=staged["ticket"],offset=2048,rows=[["bad"]])
        self.assertIsNone(self.run_action("open")["draft"])
