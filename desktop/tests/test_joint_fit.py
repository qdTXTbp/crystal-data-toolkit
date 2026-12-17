import csv
from io import BytesIO,StringIO
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from server import routes_desktop as routes
from workbench import publication
from workbench.store import Projects


class Joint(TestCase):
    def setUp(self):
        temp=TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        self.db=Projects(Path(temp.name)/"db")
        self.a=self.add("A",1)
        self.b=self.add("B",2)
        self.body=dict(project=self.a["project"],asset=self.a["asset"],
                       operation="joint_fit",parent=self.a["id"])

    def add(self,name,scale,kind="raman"):
        pid=self.db.create(name)["id"]
        def signal(x):
            return scale*(math.exp(-4*math.log(2)*((x-20)/4)**2)+
                          .5*math.exp(-4*math.log(2)*((x-60)/4)**2))+.0001*math.sin(x+scale)
        raw="x,y\n"+"".join(f"{i/4},{signal(i/4)}\n" for i in range(321))
        aid=self.db.import_file(pid,"curve.csv",kind,raw.encode())["id"]
        return self.db.calculate(pid,aid,"fit",dict(lo=10,hi=30,max_peaks=1,shape="gaussian"))

    def run_joint(self,b,**links):
        options=dict(sources=[dict(id=r["id"],project=r["project"]) for r in (self.a,b)],**links)
        with patch.object(routes,"store",return_value=self.db):
            return routes.project_analyze(dict(self.body,options=options))

    def test_link(self):
        with patch.object(routes,"store",return_value=self.db):
            self.assertEqual(len(routes.fit_catalog(self.body)["items"]),2)
        record=self.run_joint(self.b,link_center=True,link_width=True)
        data=record["data"]
        a,b=data["rows"]
        self.assertEqual(a["center"],b["center"])
        self.assertEqual(a["fwhm"],b["fwhm"])
        self.assertAlmostEqual(a["center"],20,places=3)
        self.assertAlmostEqual(a["fwhm"],4,places=3)
        self.assertAlmostEqual(b["area"]/a["area"],2,places=3)
        self.assertEqual(data["fit_diagnostics"]["free"],6)
        self.assertEqual(len(data["fit_diagnostics"]["parameters"]),6,data["warnings"])
        self.assertEqual(len(record["params"]["provenance"]["inputs"]),2)
        table=self.db.calculate(self.a["project"],self.a["asset"],"paper_table",{"sources":[record["id"]]})
        self.assertEqual(table["params"]["provenance"]["inputs"][1]["project"],self.b["project"])
        self.assertEqual(len(table["data"]["rows"]),2)
        with patch.object(routes,"store",return_value=self.db):
            repeat=routes.project_analyze(dict(self.body,parent=record["id"]))
        self.assertEqual(data,repeat["data"])
        with ZipFile(BytesIO(publication.build(record,"demo",dict(width=120)))) as z:
            for i in (1,2):
                rows=list(csv.DictReader(StringIO(z.read(f"segment-{i}.csv").decode("utf-8-sig"))))
                self.assertEqual(len(rows),81)
                for r in rows:
                    self.assertAlmostEqual(float(r["y"])-float(r["fit"]),float(r["residual"]))

    def test_disjoint(self):
        second=self.db.calculate(self.a["project"],self.a["asset"],"fit",
                                 dict(lo=50,hi=70,max_peaks=1,shape="gaussian"))
        with self.assertRaisesRegex(ValueError,"交集"):
            self.run_joint(second,link_center=True)
        a,b=self.run_joint(second,link_width=True)["data"]["rows"]
        self.assertAlmostEqual(b["center"]-a["center"],40,places=3)
        self.assertEqual(a["fwhm"],b["fwhm"])
        with self.assertRaisesRegex(ValueError,"重叠"):
            self.run_joint(self.a)

    def test_wrong_sources(self):
        with self.assertRaisesRegex(ValueError,"同一种"):
            self.run_joint(self.add("IR",3,"ir"))
        with self.db.connect() as conn:
            conn.execute("UPDATE assets SET content=? WHERE id=?",(b"test",self.b["asset"]))
        with self.assertRaisesRegex(ValueError,"校验"):
            self.run_joint(self.b)
