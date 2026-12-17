"""Synthetic version trees and archive-backed recomputation."""
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from workbench import tables
from workbench.store import Projects
from workbench.sheet_revisions import pending


class Versions(unittest.TestCase):
    def test_synthetic_branches(self):
        examples=json.loads(Path(__file__).with_name("sheet_revision_cases.json").read_bytes())
        self.assertEqual(len(examples),8)
        for case in examples:
            parents=case["parents"]
            hashes={"original":"raw", **case["states"]}
            assets=[dict(id="original",kind="table",metadata={},sha256="raw")]
            for k,state in case["states"].items():
                parent=parents.get(k,"original")
                assets.append(dict(id=k,kind="table",sha256=state,
                    metadata=dict(sheet=dict(parent=parent,source_sha256=hashes[parent]))))
            results=[dict(id=k+op,asset=k,params={},operation="sheet_table" if op=="T" else "sheet_plot")
                     for k,ops in case["results"].items() for op in ops]
            jobs=pending(dict(assets=assets[::-1],results=results))
            self.assertEqual(sorted(f"{j['target']}:{j['result'][1]}:{j['asset']}" for j in jobs),
                             case["pending"],case)

    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.db=Projects(Path(tmp.name)/"versions.db")
        self.project=self.db.create("grid")["id"]
        self.rows=[["x","y","z","u"],["0","0","1.2345","0.012"],["1","0","2",""],
                   ["0","1","3","0.2"],["1","1","4","0.1"]]
        self.columns=[dict(role="X"),dict(role="Y"),dict(role="Z"),dict(role="误差")]
        self.original=self.db.import_file(self.project,"input.csv","table",b"x,y,z,u\n1,2,3,4")["id"]
        self.root=self.save(self.original)

    def save(self, parent):
        return tables.handle(self.db, dict(project=self.project,asset=parent,action="save",
            sha256=self.db.asset(self.project,parent)["sha256"],header=True,columns=self.columns,
            rows=[r.copy() for r in self.rows]))["id"]

    def compute(self, key, op="sheet_table", **options):
        return self.db.calculate(self.project,key,op,options)

    def tasks(self):
        from server import routes_desktop as api
        with patch.object(api,"store",return_value=self.db):
            return api.project_get(dict(id=[self.project]))["sheetRecalculations"]

    def test_recipe_preserved_without_replacing_archive(self):
        from server import routes_desktop as api
        heat=self.compute(self.root,"sheet_grid",palette="magma",xReverse=True)
        contour=self.compute(self.root,"sheet_grid",mode="contour",levels=10)
        self.assertEqual(self.tasks(),[])
        identical=self.save(self.root)
        self.assertEqual(self.tasks(),[])
        self.columns[2]["uncertainty"]=dict(mode="bracket",digits=2)
        child=self.save(identical)
        jobs=self.tasks()
        self.assertEqual({j["mode"] for j in jobs},{"heatmap","contour"})
        self.assertTrue(all(j["columns"] and not j["values"] for j in jobs))
        with patch.object(api,"store",return_value=self.db):
            result=api.project_analyze(dict(project=self.project,asset=child,operation="sheet_grid",
                                             options=dict(sheet_reference=heat["id"])))
        self.assertEqual(result["params"]["palette"],"magma")
        self.assertTrue(result["params"]["xReverse"])
        trace=result["params"]["provenance"]
        self.assertIsNone(trace["parent"])
        link=trace["sheet_reference"]
        self.assertEqual(link["result"],heat["id"])
        self.assertEqual([p["id"] for p in link["ancestors"]],[identical,self.root])
        self.assertEqual(link["output_sha256"],heat["params"]["provenance"]["output_sha256"])
        self.assertEqual([j["result"] for j in self.tasks()],[contour["id"]])
        self.assertEqual(self.db.result(self.project,heat["id"]),heat)
        paper=self.compute(child,"paper_table",sources=[result["id"]],mode="sheet")
        self.assertEqual(paper["data"]["rows"][0]["C3 z"],"1.235(12)")
        with self.assertRaisesRegex(ValueError,"已重算"):
            self.compute(child,"sheet_grid",sheet_reference=heat["id"])

    def test_unrelated_references_and_ambiguity_rejected(self):
        source=self.compute(self.root)
        self.rows[1][2]="9"
        child=self.save(self.root)
        unrelated=self.save(self.original)
        self.assertEqual([j["target"] for j in self.tasks()],[child])
        for target,method,extra in [(child,"sheet_plot",{}),(unrelated,"sheet_table",{}),
                                    (child,"sheet_table",{"mode":"heatmap"})]:
            with self.assertRaises(ValueError):
                self.compute(target,method,sheet_reference=source["id"],**extra)
        update=self.compute(child,sheet_reference=source["id"])
        self.assertEqual(update["data"]["rows"][0]["C3 z"],9)
        self.assertEqual(self.tasks(),[])
        self.assertEqual(self.db.result(self.project,source["id"]),source)

    def test_corrupt_reference_rejected(self):
        source=self.compute(self.root)
        self.rows[2][2]="12"
        child=self.save(self.root)
        with self.db.connect() as db:
            db.execute("UPDATE results SET data='{}' WHERE id=?",(source["id"],))
        with self.assertRaisesRegex(ValueError,"校验失败"):
            self.compute(child,sheet_reference=source["id"])
        self.assertEqual(len(self.tasks()),1)
