import io
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np
import structurelib as sl
from server import routes_desktop as routes
from workbench import cell_refinement as ref, publication, tutorial
from workbench.store import Projects


HKL=json.loads(Path(__file__).with_name("refine_hkl_cases.json").read_bytes())
CELLS={
 "triclinic":[5,6,7,83,101,109],"monoclinic":[5,6,7,90,106,90],
 "orthorhombic":[5,6,7,90,90,90],"cubic":[5,5,5,90,90,90],
 "tetragonal":[5,5,7,90,90,90],"trigonal_rhombo":[6,6,6,81,81,81],
 "trigonal_hex":[6,6,8,90,90,120],"hexagonal":[6,6,8,90,90,120]
}
WAVE=1.5406


def angles(cell,hkl,offset=0):
    return [math.degrees(2*math.asin(WAVE/(2*sl.d_spacing(cell,h))))+offset for h in hkl]


class Metric(TestCase):
    def test_seven_systems_and_zero(self):
        for system,cell in CELLS.items():
            with self.subTest(system=system):
                lines=HKL["full"] if system=="triclinic" else [[1,0,0],[1,1,0],[1,1,1],[2,1,1],[2,2,0],[3,0,1],[3,2,1],[2,2,2],[1,1,3]]
                y=angles(cell,lines,.082)
                fit,calc,_=ref.solve(system,lines,y,WAVE,0,True,[.001]*len(y))
                expected=[*cell,sl.cell_volume(cell),.082]
                np.testing.assert_allclose([p["值"] for p in fit["parameters"]],expected,rtol=1e-9,atol=1e-9)
                np.testing.assert_allclose(calc,y,atol=1e-9)
                self.assertGreater(fit["parameters"][0]["标准不确定度"],0)
                self.assertGreaterEqual(np.linalg.eigvalsh(fit["covariance"])[0],-1e-12)

    def test_covariance_by_finite_differences(self):
        cell=CELLS["triclinic"]
        h=HKL["full"]
        y=np.array(angles(cell,h,.04))
        sigma=np.linspace(.002,.006,len(y))
        def fit(y):
            return ref.solve("triclinic",h,y,WAVE,0,True,sigma)[0]
        def vector(y):
            return np.array([p["值"] for p in fit(y)["parameters"]])
        delta=1e-5
        grad=np.array([(vector(y+dy)-vector(y-dy))/(2*delta) for dy in np.eye(len(y))*delta]).T
        np.testing.assert_allclose(fit(y)["covariance"],(grad*sigma**2)@grad.T,rtol=1e-5,atol=1e-10)

    def test_rank_and_independence(self):
        for group in ["planar","axial"]:
            h=HKL[group]
            with self.assertRaisesRegex(ValueError,"不可辨识"):
                ref.solve("triclinic",h,angles(CELLS["triclinic"],h),WAVE,0,False)
        with self.assertRaisesRegex(ValueError,"等价"):
            ref.solve("cubic",[[1,0,0],[0,0,1]],[20,21],WAVE,0,False)
        with self.assertRaisesRegex(ValueError,"自由度"):
            ref.solve("cubic",[[1,0,0],[1,1,1]],[20,30],WAVE,0,True)

    def test_weight_and_unknown_precision(self):
        h=[[1,0,0],[1,1,0],[1,1,1],[2,2,2]]
        y=angles(CELLS["cubic"],h)
        def run(sigma=None):
            return ref.solve("cubic",h,y,WAVE,0,False,sigma)[0]
        self.assertIsNone(run()["covariance"])
        y[0]+=.3
        self.assertLess(abs(run([1,.001,.001,.001])["parameters"][0]["值"]-5),
                        abs(run()["parameters"][0]["值"]-5)*1e-4)


class Refinement(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.db=Projects(Path(tmp.name)/"refine.db")
        mocked=patch.object(routes,"store",return_value=self.db)
        mocked.start()
        self.addCleanup(mocked.stop)
        self.p=self.db.create("synthetic")["id"]

    def test_table_preview_record_repeat_and_export(self):
        h=HKL["full"]
        y=angles(CELLS["triclinic"],h,.02)
        content=("t,h,k,l,s\n"+"".join(f"{v},{i},{j},{k},.003\n" for v,(i,j,k) in zip(y,h))).encode()
        a=self.db.import_file(self.p,"indexed.csv","table",content)["id"]
        opt=dict(columns=[2,3,4,1,5],wavelength=WAVE,fit_zero=True,system="triclinic")
        body=dict(project=self.p,asset=a,operation="cell_refine")
        preview=routes.refinement_preview(dict(body,options=opt))
        self.assertFalse(self.db.overview(self.p)["results"])
        saved=routes.project_analyze(dict(body,options=opt))
        self.assertEqual(saved["data"],preview["data"])
        self.assertEqual(routes.project_analyze(dict(body,parent=saved["id"]))["data"],saved["data"])
        self.assertEqual(self.db.asset(self.p,a)["content"],content)
        with ZipFile(io.BytesIO(publication.build(saved,"test",{}))) as z:
            self.assertIn("标准不确定度",z.read("cell-parameters.csv").decode())
            self.assertIn("晶胞参数与标准不确定度",z.read("report.html").decode())
            self.assertEqual(len(z.read("cell-covariance.csv").splitlines()),9)
            self.assertIn("figure.svg",z.namelist())
        for bad in [dict(columns=[2,3,3,1]),dict(header=False),dict(zero=3),dict(wavelength=None),
                    dict(columns=[2,3,4,1,2+1]),dict(fit_zero="yes")]:
            with self.assertRaises(ValueError):
                routes.project_analyze(dict(body,options={**opt,**bad}))

    def test_matched_lines(self):
        example=tutorial.create(self.db,"xrd")
        p=example["project"]
        src=self.db.result(p,example["result"])
        a=src["params"]["measured"]
        parent=self.db.calculate(p,a,"multiphase",dict(
            instrument=dict(name="demo",wavelength=WAVE,zero=.08,fwhm=.12,eta=.5),
            phases=[dict(project=p,id=src["asset"])]))
        ids=[r["反射号"] for r in parent["data"]["rows"] if r["状态"]=="候选"]
        opt=dict(system="cubic",phase=1,reflections=ids)
        body=dict(project=p,asset=a,operation="cell_refine",parent=parent["id"])
        saved=routes.project_analyze(dict(body,options=opt))
        trace=saved["params"]["provenance"]
        self.assertEqual(trace["inputs"],parent["params"]["provenance"]["inputs"])
        self.assertAlmostEqual(saved["data"]["cell_refinement"]["parameters"][0]["值"],5.431,delta=.005)
        repeated=routes.project_analyze({**body,"parent":saved["id"]})
        self.assertEqual(repeated["data"],saved["data"])
        for changes in [dict(reflections=ids+[99999]),dict(reflections=ids*2),dict(phase=0),dict(system="hexagonal")]:
            with self.assertRaises(ValueError):
                routes.project_analyze(dict(body,options={**opt,**changes}))
