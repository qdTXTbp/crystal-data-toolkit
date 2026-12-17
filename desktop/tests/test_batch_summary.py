import hashlib
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from server import routes_desktop as routes
from workbench import batches
from workbench.store import Projects


class BatchSummary(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.db=Projects(self.folder/"demo.sqlite3")
        self.p=self.db.create("demo")["id"]
        self.ids=[]
        for i,centers in enumerate(([50],[52],[48,70],[5])):
            name="=demo.csv" if not i else f"test{i}.csv"
            data="x,y\n"+"".join(f"{x},{max([0]+[9-abs(x-c) for c in centers])}\n" for x in range(101))
            self.ids.append(self.db.import_file(self.p,name,"raman",data.encode())["id"])
        source=self.db.calculate(self.p,self.ids[0],"peaks",dict(distance=5))
        self.template=self.request("save",result=source["id"],title="sample")["id"]
        self.job=self.request("create",template=self.template,assets=self.ids)["id"]

    def request(self,action,**args):
        return batches.handle(self.db,dict(project=self.p,action=action,**args))

    def test_stats_and_publication(self):
        for i in range(3):
            self.request("step",job=self.job)
        result=self.request("summary",job=self.job,window=[35,80])
        self.assertEqual([r["统计"] for r in result["rows"]],["计入","计入","多峰歧义","未完成"])
        self.assertEqual(result["n"],2)
        self.assertAlmostEqual(result["mean"],51)
        self.assertAlmostEqual(result["sd"],math.sqrt(2))
        self.assertEqual(self.request("summary",job=self.job,window=[-1,81])["n"],0)
        with patch("workbench.publication.build",return_value=b"test"):
            path=batches.export_completed(self.db,self.p,self.job,self.folder,[35,80])["path"]
        with ZipFile(path) as archive:
            info=json.loads(archive.read("batch.json"))
            self.assertEqual(info["statistics"]["mean"],51)
            payload=archive.read("batch-summary.csv")
            self.assertEqual(hashlib.sha256(payload).hexdigest(),info["summary_sha256"])
            self.assertIn("'=demo.csv",payload.decode("utf-8-sig"))
        with self.db.connect() as db:
            db.execute("UPDATE results SET data='{}' WHERE id=?",(result["rows"][0]["结果"],))
        with self.assertRaisesRegex(ValueError,"校验"):
            self.request("summary",job=self.job)

    def test_import_with_template_mapping(self):
        preview=self.request("preview",template=self.template)
        self.assertIn(".csv",preview["extensions"])
        spec=preview["spec"]
        good,bad=self.folder/"good.csv",self.folder/"wrong.csv"
        good.write_bytes(self.db.asset(self.p,self.ids[0])["content"])
        bad.write_bytes(good.read_bytes().replace(b"x,y",b"other,y"))
        with patch.object(routes,"store",return_value=self.db),patch.object(routes.settings,"data_root",return_value=self.folder):
            reply=routes.project_add(dict(project=self.p,paths=[str(good),str(bad)],kind=spec["kind"],mapping=spec["mapping"]))
        self.assertEqual([i["name"] for i in reply["added"]],["good.csv"])
        self.assertEqual(len(reply["errors"]),1)
        self.assertEqual(good.read_bytes(),self.db.asset(self.p,self.ids[0])["content"])
        for window in ([1,0],[0,float("inf")],[True,1],"12"):
            with self.assertRaises(ValueError):
                self.request("summary",job=self.job,window=window)
