import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from workbench import archive, gem_library, gemology, publication, tutorial
from workbench.store import Projects
from server import routes_desktop as routes


class JointReport(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = Projects(self.root/"catalog.db")
        self.p = self.db.create("synthetic")["id"]
        self.first = tutorial.paired(self.db, self.p)
        self.items = [dict(id=v["id"]) for v in self.db.overview(self.p)["assets"]]
        patcher = patch.object(routes, "store", return_value=self.db)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.entry = dict(title="demo", citation="synthetic", conditions="D line",
                          ranges=dict(ri=[1.55,1.57], biref=[0,.01], density=[2.6,2.7]), 多色性="未见")
        self.ref = routes.gem_reference(dict(action="save",entry=self.entry))

    def args(self, **opts):
        return dict(project=self.p, asset=self.first, operation="gem_report",
                    options={"mode":"treatment","items":self.items,**opts})

    def test_cases(self):
        cases=json.loads(Path(__file__).with_name("gem_reference_cases.json").read_text())
        self.assertEqual(len(cases),12)
        for item in cases:
            pair=self.ref["entry"]["ranges"][item["field"]]
            self.assertEqual(gem_library.classify(pair,item["value"]),item["expected"])
        for value in ([-1,1],[1,0],[False,.03],[0,float("inf")],"test"):
            with self.assertRaises(ValueError):
                gem_library.validate({**self.entry,"ranges":{"biref":value}})
        self.assertEqual(routes.gem_reference(dict(query="未见"))["total"],1)

    def test_pair(self):
        body=self.args(reference=self.ref,confirmed=True)
        preview=routes.gem_report_preview(body)
        self.assertFalse(self.db.overview(self.p)["results"])
        self.assertNotIn("gem_report",preview["data"])
        saved=routes.project_analyze(body)
        data=saved["data"]
        self.assertEqual(data["observations"][0]["双折射实测值"],0)
        self.assertAlmostEqual(data["deltas"][-1]["B − A"],.02)
        self.assertEqual([v["核对"] for v in data["checks"]],["未测"]*4+["区间内"]*4)
        self.assertEqual(len(saved["params"]["provenance"]["inputs"]),4)
        self.assertEqual(data["checks"],preview["data"]["checks"])
        self.assertEqual(saved["params"]["provenance"]["reference_library"]["digest"],self.ref["digest"])
        with ZipFile(BytesIO(publication.build(saved,"P4",{}))) as z:
            self.assertIn("gem-checks.csv",z.namelist())
            self.assertEqual(len(z.read("gem-trace-03.csv").splitlines()),32)
            self.assertIn("配对差值",z.read("report.html").decode())
            self.assertEqual(json.loads(z.read("gem-reference.json")),self.ref)
        self.assertTrue(publication.build(routes.project_analyze(self.args(items=self.items[:2])),
                                          "P4",{},preview=True))

    def test_axis_units_and_missing(self):
        items=self.items[:3]
        for kind in ("ir","uvvis"):
            raw=("x,y,z\n"+"".join(f"{i},3,{i*3}\n" for i in range(400,4000))).encode()
            spec=self.db.import_file(self.p,kind+".csv",kind,raw)
            items.append(dict(id=spec["id"],channel=1))
        result=routes.project_analyze(self.args(mode="overview",items=items,reference=self.ref))
        data=result["data"]
        self.assertEqual(data["checks"][-1]["核对"],"待核对条件")
        self.assertFalse(data["deltas"])
        self.assertEqual([t["kind"] for t in data["gem_report"]["traces"]],["raman","ir","uvvis"])
        self.assertEqual(data["gem_report"]["traces"][-1]["y"][-1],3999*3)
        with ZipFile(BytesIO(publication.build(result,"P4",{}))) as z:
            self.assertEqual(len(z.read("gem-trace-05.csv").splitlines()),3601)
        with self.assertRaisesRegex(ValueError,"配对"):
            routes.project_analyze(self.args(items=items))

    def test_first_selected_spectrum_sets_group_order(self):
        rev=[self.items[i] for i in (3,0,1,2)]
        data=routes.project_analyze({**self.args(items=rev),"asset":rev[0]["id"]})["data"]
        self.assertAlmostEqual(data["deltas"][-1]["B − A"],-.02)
        self.assertIn("A=后 / B=前",data["summary"])

    def test_method_guards(self):
        for key,field in (("point","测点"),("direction","测量方向")):
            obs={"测点":"P4","测量方向":"平行","处理状态":"前","相对密度":2.7,field:"changed"}
            item=self.db.import_file(self.p,key+".json","gem",gemology.snapshot(obs))
            result=routes.project_analyze(self.args(items=[self.items[0],dict(id=item["id"])],
                                                   mode=key,reference=self.ref,confirmed=True))
            self.assertIsNone(result["data"]["deltas"][-1]["B − A"])
            self.assertEqual(result["data"]["checks"][-1]["核对"],"缺测量条件")
        other=self.db.create("other")["id"]
        foreign=tutorial.paired(self.db,other)
        for extra in (self.items[0],dict(id=foreign),dict(id=self.items[1]["id"],project=other)):
            with self.assertRaises(ValueError):
                routes.project_analyze(self.args(items=[self.items[0],extra]))
        with self.db.connect() as db:
            db.execute("UPDATE assets SET content=? WHERE id=?",(b"bad",self.items[-1]["id"]))
        with self.assertRaisesRegex(ValueError,"校验"):
            routes.project_analyze(self.args())

    def test_history(self):
        saved=routes.project_analyze(self.args(reference=self.ref))
        update=dict(id=self.ref["id"],version=1,entry={**self.entry,"title":"changed"},action="save")
        routes.gem_reference(update)
        with self.assertRaises(ValueError):
            routes.gem_reference(update)
        routes.gem_reference(dict(action="retire",id=self.ref["id"],version=2))
        with self.assertRaises(ValueError):
            routes.project_analyze(self.args(reference=self.ref))
        replay=routes.project_analyze({**self.args(),"parent":saved["id"],"options":{}})
        self.assertEqual(replay["data"],saved["data"])
        self.assertEqual(replay["params"]["reference"],self.ref)
        self.assertEqual(routes.gem_reference({})["total"],0)
        routes.gem_reference(dict(action="restore",id=self.ref["id"],version=3))
        self.assertEqual(len(routes.gem_reference(dict(action="history",id=self.ref["id"]))["items"]),4)

    def test_restore(self):
        def restore(src):
            target=Path(archive.restore(src,self.root)["path"])
            return Projects(target/"项目"/"projects.sqlite3")
        path=Path(archive.backup(self.db,self.root)["path"])
        self.assertEqual(gem_library.handle(restore(path),{})["items"],[self.ref])
        old=self.root/"legacy.crystalbackup"
        with ZipFile(path) as src,ZipFile(old,"w") as dst:
            meta=json.loads(src.read("manifest.json"))
            meta["schema"]=5
            del meta["tables"]["gem_library"]
            dst.writestr("manifest.json",json.dumps(meta))
            for table in meta["tables"]:
                dst.writestr(table+".jsonl",src.read(table+".jsonl"))
        legacy=restore(old)
        self.assertEqual(gem_library.handle(legacy,{})["total"],0)
        self.assertEqual(legacy.list(),self.db.list())
