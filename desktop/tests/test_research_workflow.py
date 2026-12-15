import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.curve_import import parse
from workbench import archive,batches,gemology,tutorial,publication
from workbench.store import Projects


class ResearchWorkflow(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.db=Projects(self.root/"sample.sqlite3")
        self.project=self.db.create("SAMPLE-PRIVATE")["id"]

    def test_gem_and_optical(self):
        for i in range(10):
            values={"观察者":"实验员","折射率下限":"1.54","折射率上限":"1.55",
                    "相对密度":str(2.5+i*.01),"测次":str(i),"处理状态":"未知"}
            content=gemology.snapshot(values)
            record=self.db.import_file(self.project,f"{i}.json","gem",content)
            result=self.db.calculate(self.project,record["id"],"gem",{})
            obs={r["项目"]:r["观察值"] for r in result["data"]["rows"]}
            self.assertIsNone(obs["双折射实测值"])
            self.assertEqual(obs["测次"],str(i))
            self.assertEqual(len(result["data"]["warnings"]),2)
        for unit,values in [("percent",[50,10,1]),("fraction",[.5,.1,.01])]:
            raw="Wavelength (nm),T\n"+"".join(f"{400+i},{v}\n" for i,v in enumerate(values))
            a=self.db.import_file(self.project,unit+".csv","uvvis",raw.encode())
            res=self.db.calculate(self.project,a["id"],"absorption",{"unit":unit})
            self.assertAlmostEqual(res["data"]["rows"][0]["absorbance"],.30103,places=5)
            for v in [0,-1,101]:
                with self.assertRaises(ValueError):
                    gemology.absorbance([v],unit)

    def test_missing(self):
        raw=b"x,y,z\n10,0,1\n8,,2\n5,,3\n4,12,4\n1,3,5"
        self.assertEqual(parse(raw,mapping={"missing_policy":"mask"}).xs,[10,4,1])
        curve=parse(raw,mapping={"missing_policy":"interpolate"})
        self.assertEqual(curve.columns[0],[0,4,10,12,3])
        self.assertEqual([v["line"] for v in curve.metadata()["corrections"]],[3,4])
        with self.assertRaisesRegex(ValueError,"edge"):
            parse(b"x,y\n1,\n2,1\n3,3",mapping={"missing_policy":"interpolate"})

    def test_guides_backup_and_stats(self):
        for kind in ["raman","gem","xrd"]:
            demo=tutorial.create(self.db,kind)
            r=self.db.result(demo["project"],demo["result"])
            if kind=="gem":
                stats=r["data"]["statistics"][0]
                self.assertAlmostEqual(stats["样本标准差"],.01)
                self.assertEqual(stats["有效 n"],3)
                self.assertTrue(publication.build(r,"合成样品",{}).startswith(b"PK"))
            elif kind=="xrd":
                self.assertGreater(r["data"]["metrics"]["r"],.9)
        backup=archive.backup(self.db,self.root)
        target=archive.restore(Path(backup["path"]),self.root)
        db=Projects(Path(target["path"])/"项目"/"projects.sqlite3")
        self.assertEqual(db.list(),self.db.list())
        for sample in db.list():
            p=sample["id"]
            self.assertEqual(db.overview(p),self.db.overview(p))
            for item in db.overview(p)["assets"]:
                self.assertEqual(hashlib.sha256(db.asset(p,item["id"])["content"]).hexdigest(),item["sha256"])
        diag=Path(archive.diagnostics(self.db,self.root)["path"]).read_text()
        self.assertNotIn("SAMPLE-PRIVATE",diag)
        self.assertNotIn(str(self.root),diag)

    def test_batch_recovery(self):
        ids=[self.db.import_file(self.project,f"{i}.csv","raman",b"x,y\n1,1\n2,2\n3,1\n4,2\n5,1")["id"] for i in range(100)]
        result=self.db.calculate(self.project,ids[0],"peaks",{})
        def request(action,**kwargs):
            return batches.handle(self.db,dict(project=self.project,action=action,**kwargs))
        template=request("save",title="找峰",result=result["id"])
        self.assertEqual(request("save",title="找峰",result=result["id"])["version"],2)
        job=request("create",template=template["id"],assets=ids)["id"]
        original=Projects.calculate
        def fail_five(db,project,asset,*args,**kwargs):
            if asset in ids[::20]:
                raise ValueError("模拟暂时故障")
            return original(db,project,asset,*args,**kwargs)
        with patch.object(Projects,"calculate",fail_five):
            for i in range(100):
                if i==37:
                    self.db=Projects(self.db.path)
                state=request("step",job=job)
        done={v["asset"]:v["result"] for v in state["items"] if v["status"]=="done"}
        self.assertEqual(len(done),95)
        request("retry",job=job)
        for _ in range(5):
            state=request("step",job=job)
        self.assertTrue(all(v["status"]=="done" for v in state["items"]))
        for item in state["items"]:
            if item["asset"] in done:
                self.assertEqual(done[item["asset"]],item["result"])
        self.assertEqual(len(self.db.overview(self.project)["results"]),101)
