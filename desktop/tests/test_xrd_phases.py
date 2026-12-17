import csv
import io
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from server import routes_desktop as routes
from zipfile import ZipFile

from workbench import publication,xrd_phases as xp
from workbench.store import Projects
from test_crystal_views import cif

PROFILE=dict(name="synthetic",wavelength=1.5406,zero=0,fwhm=.12,eta=.5)


class Phases(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.db=Projects(Path(tmp.name)/"test.sqlite3")
        self.p=self.db.create("synthetic")["id"]
        self.phases=[]
        for a in [4,5]:
            p=self.db.create(f"phase {a}")["id"]
            sid=self.db.import_file(p,"demo.cif","structure",cif(a))["id"]
            self.phases.append(dict(project=p,id=sid,weight=a))
        pos=math.degrees(2*math.asin(1.5406/8))+.08
        raw="2theta,I\n"
        for i in range(4001):
            t=10+i*.005
            y=1+.1*t+sum(100*math.exp(-((t-x)/.05)**2) for x in [pos,13.5])
            raw+=f"{t},{y}\n"
        self.a=self.db.import_file(self.p,"obs.csv","xrd",raw.encode(),conditions={"wavelength_angstrom":1.5406})["id"]
        self.options=dict(phases=self.phases,instrument={**PROFILE,"zero":.08},background="linear",tolerance=.02)

    def test_cases(self):
        cases=json.loads(Path(__file__).with_name("xrd_profile_cases.json").read_text())
        self.assertEqual(len(cases),8)
        for case in cases:
            profile={**PROFILE,**case["patch"]}
            if case["ok"]:
                self.assertEqual(xp.instrument(profile),profile)
            else:
                with self.assertRaises(ValueError):
                    xp.instrument(profile)
        with self.assertRaises(ValueError):
            xp.width_limits({"caglioti":[1,-1,.249]},10,100)

    def test_overlay(self):
        result=self.db.calculate(self.p,self.a,"multiphase",self.options)
        data=result["data"]
        view=data["multiphase"]
        self.assertEqual(len(view["x"]),4001)
        self.assertEqual(len(view["peaks"]),2)
        self.assertEqual(view["peaks"][0]["status"],"实测未解释")
        found=next(r for r in data["rows"] if r.get("实测峰号")==2 and r["相号"]==1)
        self.assertLess(abs(found["实测 − 预测 (°)"]),.003)
        for i,m in enumerate(view["measured"]):
            calc=view["background"][i]+sum(p["curve"][i] for p in view["phases"])
            self.assertAlmostEqual(m-calc,view["residual"][i])
        rid=found["反射号"]
        labelled=self.db.calculate(self.p,self.a,"multiphase",dict(labels=[rid]),parent=result["id"])
        self.assertEqual(labelled["data"]["multiphase"]["labels"],[rid])
        self.assertFalse(self.db.result(self.p,result["id"])["data"]["multiphase"]["labels"])
        with patch.object(routes,"store",return_value=self.db):
            repeat=routes.project_analyze(dict(project=self.p,asset=self.a,operation="multiphase",parent=labelled["id"]))
            self.assertEqual(repeat["data"],labelled["data"])
        with ZipFile(io.BytesIO(publication.build(labelled,"demo",{}))) as z:
            self.assertEqual(len(list(csv.reader(io.StringIO(z.read("xrd-profile.csv").decode("utf-8-sig"))))),4002)
            self.assertIn("实测未解释",z.read("xrd-observed.csv").decode())
            self.assertEqual(len(json.loads(z.read("manifest.json"))["inputs"]),3)

    def test_invalid(self):
        for patch in (dict(phases=self.phases[:1]*2),dict(instrument={**PROFILE,"wavelength":1.5}),
                      dict(background="unknown"),dict(labels=[1]),dict(phases=[])):
            with self.assertRaises(ValueError):
                self.db.calculate(self.p,self.a,"multiphase",patch if "labels" in patch else {**self.options,**patch})

    def test_ambiguity(self):
        peaks=[dict(x=30,plateau=False)]
        tick=dict(id=1,x=30,d=3,hkl=[[1,0,0]],rel=100)
        rows=xp.assign([{"ticks":[tick]},{"ticks":[{**tick,"x":30.02,"id":2}]}],peaks,.03)
        self.assertEqual([r["状态"] for r in rows],["多解","多解"])
