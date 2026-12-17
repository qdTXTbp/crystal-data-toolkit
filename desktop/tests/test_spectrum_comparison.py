"""Synthetic spectra, independent channels, original sampling order and full-resolution export."""
import csv
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from server import routes_desktop as routes
from workbench import large_spectrum as large, outputs, documents
from workbench.store import Projects

HERE = Path(__file__).parent


class SpectrumComparison(unittest.TestCase):
    def test_descending_cases(self):
        cases = json.loads((HERE/"spectrum_probe_cases.json").read_bytes())
        self.assertEqual((len(cases),sum(v["x"] is None for v in cases)),(12,4))
        xs = [12,9,5,3,0,-2,-6]
        raw = ("X,A,B\n"+"".join(f"{x},{x+1},{x-1}\n" for x in xs)).encode()
        with patch.object(large.analysis,"MAX_POINTS",6):
            spectrum = large.read(raw,"raman")
        for v in cases:
            with self.subTest(**v):
                def locate():
                    return large.probe(spectrum,1,v["lo"],v["hi"],v["target"],v["shift"],compare=[0])
                if v["x"] is None:
                    with self.assertRaisesRegex(ValueError,"端点"):
                        locate()
                    continue
                p = locate()
                self.assertEqual((p["x"],p["sample"]),(v["x"],v["sample"]))
                self.assertEqual([m["y"] for m in p["values"]],[v["x"]-1,v["x"]+1])
                self.assertEqual([m["column"] for m in p["values"]],[3,2])
                self.assertEqual(p["hasLower"],v["x"]>v["lo"])
                self.assertEqual(p["hasHigher"],v["x"]<v["hi"])


class MultiChannelArchive(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.db = Projects(self.root/"comparison.db")
        project = self.db.create("合成测点")["id"]
        self.n = 150003
        raw = ("A,X,B,C\n"+"".join(
            f"{100 if i==34562 else 2},{i},{-80 if i==34563 else 4},{i}\n"
            for i in range(self.n))).encode()
        self.sha = hashlib.sha256(raw).hexdigest()
        asset = self.db.import_file(project,"channels.csv","raman",raw,
                    mapping=dict(x_column=2,y_columns=[3,1,4]),conditions=dict(laser_nm=532))
        self.body = dict(project=project,asset=asset["id"],channel=1,compare=[0,2],
                         lo=0,hi=self.n-1,sha256=self.sha)
        for p in (patch.object(routes,"store",return_value=self.db),
                  patch.object(routes.settings,"data_root",return_value=self.root)):
            p.start()
            self.addCleanup(p.stop)

    def action(self, action, **fields):
        return routes.spectrum_window({**self.body,"action":action,**fields})

    def test_independent_extremes_and_actual_sample(self):
        v = self.action("preview",budget=64)
        self.assertIn(34562,v["x"])
        b,c = v["comparisons"]
        self.assertIn(34563,b["x"])
        self.assertNotIn(34567,c["x"])
        self.assertEqual(b["stats"]["minimum"],-80)
        self.assertEqual(v["stats"]["area"],2*(self.n-1)+98)
        self.assertEqual(b["stats"]["area"],4*(self.n-1)-84)
        self.assertEqual(c["stats"]["area"],(self.n-1)**2/2)
        for t in [v,b,c]:
            self.assertLessEqual(len(t["x"]),64)
        p = self.action("probe",target=34567.5)
        self.assertEqual((p["x"],p["sample"]),(34567,34568))
        self.assertEqual([v["y"] for v in p["values"]],[2,4,34567])
        self.assertEqual([v["column"] for v in p["values"]],[1,3,4])
        self.assertEqual(self.db.overview(self.body["project"])["results"],[])

    def test_layout_keeps_distinct_source_and_result_views(self):
        project,asset = self.body["project"],self.body["asset"]
        record = self.db.calculate(project,asset,"spectrum_window",dict(channel=0,lo=10,hi=900))
        meta = self.db.overview(project)
        first = dict(sha256=self.sha,channel=0,compare=[2],lo=10,hi=100,target=40)
        second = dict(sha256=self.sha,channel=1,compare=[0,2],lo=100,hi=200,target=170)
        tab = dict(asset=asset,view="source",spectrum=first)
        closed = dict(asset=asset,result=record["id"],view="table",spectrum=second)
        state = dict(tabs=[tab],active=asset,closed=[closed])
        normalized = documents.layout(self.db,meta,state)
        self.assertEqual(documents.read(Projects(self.db.path),meta),normalized)
        self.assertEqual(normalized["closed"][0]["spectrum"],second)
        self.assertEqual(normalized["tabs"][0]["spectrum"],first)
        for extra in [dict(compare=[0]),dict(channel=3),dict(sha256="wrong"),dict(compare=[True]),
                      dict(y=[0,1]),dict(target=109),dict(lo=120),dict(hi=self.n),dict(target=float("nan"))]:
            broken = dict(state,tabs=[dict(tab,spectrum=dict(first,**extra))])
            with self.assertRaises(ValueError):
                documents.layout(self.db,meta,broken)
            restored = documents.validate(meta,broken,restoring=True)
            self.assertNotIn("spectrum",restored["tabs"][0])
            self.assertEqual(restored["closed"][0]["spectrum"],second)
        self.assertEqual(documents.read(self.db,meta),normalized)

    def test_invalid_no_writes(self):
        for extra in [dict(compare=None),dict(compare=1),dict(compare=[True]),dict(compare=[0,0]),
                      dict(compare=[1]),dict(compare=[3]),dict(compare=[-1]),dict(compare=[1.0]),
                      dict(channel=False),dict(sha256="incorrect")]:
            with self.subTest(**extra),self.assertRaises(ValueError):
                self.action("export",**extra)
        for extra in [dict(target=None),dict(target=False),dict(target=float("nan")),dict(target=2,shift=True),
                      dict(target=2,shift=2),dict(target=5,lo=6),dict(target=0,shift=-1),
                      dict(target=5,sha256="unknown")]:
            with self.subTest(**extra),self.assertRaises(ValueError):
                self.action("probe",**extra)
        self.assertEqual(self.db.overview(self.body["project"])["results"],[])
        self.assertFalse((self.root/"分析结果").exists())

    def test_export_replay_and_derived_source(self):
        saved = self.action("export")
        record = saved["record"]
        project = self.body["project"]
        with Path(saved["path"]).open(encoding="utf-8-sig",newline="") as stream:
            rows = csv.reader(stream)
            self.assertEqual(next(rows)[1:],["Intensity_CH2","Intensity_CH1","Intensity_CH3"])
            for n,row in enumerate(rows):
                if n in (0,34562,34563,34567,self.n-1):
                    self.assertEqual(list(map(float,row)),[n,100 if n==34562 else 2,-80 if n==34563 else 4,n])
            self.assertEqual(n,self.n-1)
        self.assertEqual(saved["points"],self.n)
        self.assertEqual(record["params"]["compare"],[0,2])
        self.assertEqual([r["原始列号"] for r in record["data"]["rows"]],[1,3,4])
        self.assertEqual(outputs.inspect(self.db,project,saved["output"],self.root/"分析结果",record["id"])["status"],"verified")
        repeat = routes.project_analyze(dict(self.body,operation="spectrum_window",parent=record["id"]))
        self.assertEqual(record["data"],repeat["data"])
        derived = self.action("derive",lo=34560.5,hi=34567.3)
        child = self.db.asset(project,derived["asset"])
        meta = json.loads(child["metadata"])
        self.assertEqual(meta["derivation"]["compare"],[0,2])
        self.assertEqual(meta["conditions"]["laser_nm"],532)
        self.assertEqual(meta["points"],7)
        self.assertEqual(len(meta["channels"]),3)
        source = routes.project_source(dict(project=project,asset=child["id"]))
        self.assertIn("第 2、1、3 通道",source["note"])
        original = self.db.asset(project,self.body["asset"])
        self.assertEqual(hashlib.sha256(original["content"]).hexdigest(),self.sha)
