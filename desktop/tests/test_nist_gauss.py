"""NIST StRD Gauss1–3. No reconstruction of intensities from reference answers."""
from hashlib import sha256
from io import BytesIO
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np

from server import routes_desktop as routes
from workbench import bounded_fit, publication, workflows
from workbench.store import Projects
from workbench.workflow_reports import effective_method


DIGESTS={
    1:"20d0b85ffc73681ce9bdd69c566e53969a65e0e2192c3de16ad4a1dcfdca6c27",
    2:"24fe86801c35c4f86140cced68894e31d73b6ed5738cf698474144f94bae3640",
    3:"24842a9e795db59c2c6cbc4c11047f90faedad014f8146faa6b5555259958d6d",
}
WIDTH=2*math.sqrt(math.log(2))


def fixture(number):
    raw=(Path(__file__).parent/"nist_gauss"/f"Gauss{number}.dat").read_bytes()
    if sha256(raw).hexdigest()!=DIGESTS[number]:
        raise ValueError("NIST fixture digest mismatch")
    lines=raw.decode("ascii").splitlines()
    rows=[line.split() for line in lines[60:310]]
    assert len(rows)==250 and [float(x) for _,x in rows]==list(range(1,251))
    csv=("x,y\n"+"".join(f"{x},{y}\n" for y,x in rows)).encode()
    params=np.array([line.split()[2:] for line in lines[40:48]],float)
    rss,sd,df,n=(float(line.split()[-1]) for line in lines[49:53])
    return csv,params,rss,sd,df,n


def options(parameters,start=0,offset=0):
    # Use only NIST's six peak seeds. The application initializes the background.
    seeds=[dict(height=float(parameters[i,start]),center=float(parameters[i+1,start])+offset,
                fwhm=float(parameters[i+2,start])*WIDTH) for i in (2,5)]
    return dict(shape="gaussian",max_peaks=2,background="exponential",initial_peaks=seeds)


class Gauss(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.db=Projects(Path(tmp.name)/"standards.db")
        self.p=self.db.create("NIST StRD")["id"]

    def add(self,csv):
        return self.db.import_file(self.p,"curve.csv","raman",csv,
                                   conditions={"intensity_unit":"numerical"})["id"]

    def test_six_starts(self):
        for n in DIGESTS:
            raw,values,rss,sd,df,count=fixture(n)
            asset=self.add(raw)
            for start in (0,1):
                with self.subTest(dataset=n,start=start):
                    r=self.db.calculate(self.p,asset,"fit",options(values,start))
                    data=r["data"]
                    stats=data["fit_diagnostics"]
                    self.assertEqual(stats["free"],8)
                    self.assertEqual(data["metrics"]["自由度"],df)
                    self.assertEqual(stats["n"],count)
                    self.assertEqual(data["metrics"]["收敛"],"是")
                    self.assertEqual(data["boundary"],[])
                    self.assertEqual(any("重叠" in w for w in data["warnings"]),n!=1)
                    self.assertAlmostEqual(stats["rss"]/rss,1,delta=1e-9)
                    self.assertAlmostEqual(math.sqrt(stats["rss"]/df)/sd,1,delta=1e-9)
                    bg=data["background"]
                    self.assertEqual(bg["origin"],1)
                    amp=bg["amplitude"]*math.exp(bg["origin"]*bg["decay"])
                    actual=[amp,bg["decay"]]+[v for peak in data["rows"]
                                              for v in (peak["height"],peak["center"],peak["fwhm"]/WIDTH)]
                    np.testing.assert_allclose(actual,values[:,2],rtol=1e-7,atol=0)
                    for i,peak in zip((2,5),data["rows"]):
                        expected=values[i,2]*values[i+2,2]*math.sqrt(math.pi)
                        self.assertAlmostEqual(peak["area"]/expected,1,delta=1e-7)
                    # Convert covariance from [p1 center,height,FWHM,p2 ...,A,k]
                    # to NIST's [b1,b2,b3,...,b8]. Retain Cov(A,k).
                    labels=[p["name"] for p in stats["parameters"]]
                    self.assertEqual(labels,[f"峰 {i} {key}" for i in (1,2)
                                              for key in ("峰位","峰高","半高宽")]+
                                     ["背景 起始强度 A","背景 衰减率 k"])
                    cov=np.array(stats["covariance"])
                    jac=np.eye(8)[[6,7,1,0,2,4,3,5]]
                    jac[0,6]=math.exp(bg["origin"]*bg["decay"])
                    jac[0,7]=amp*bg["origin"]
                    jac[4,2]=jac[7,5]=1/WIDTH
                    np.testing.assert_allclose(np.sqrt(np.diag(jac@cov@jac.T)),values[:,3],rtol=1e-7,atol=0)

    def test_automatic_initialization_and_count_limit(self):
        for n in DIGESTS:
            raw,values,rss,*_=fixture(n)
            asset=self.add(raw)
            opts=dict(shape="gaussian",background="exponential",max_peaks=2)
            r=self.db.calculate(self.p,asset,"fit",opts)
            data=r["data"]
            self.assertEqual(len(data["rows"]),2)
            stats=data["fit_diagnostics"]
            self.assertAlmostEqual(stats["rss"]/rss,1,delta=1e-9)
            self.assertEqual("residual_seed" in stats,n==3)
            for i,peak in zip((2,5),data["rows"]):
                self.assertAlmostEqual(peak["center"],values[i+1,2],delta=1e-5)
                self.assertAlmostEqual(peak["area"]/(values[i,2]*values[i+2,2]*math.sqrt(math.pi)),1,delta=1e-6)
            if n==3:
                self.assertGreater(stats["residual_seed"]["bic_gain"],10)
                self.assertIn("BIC",effective_method(r))
                with patch.object(routes,"store",return_value=self.db):
                    replay=routes.project_analyze(dict(project=self.p,asset=asset,operation="fit",parent=r["id"]))
                self.assertEqual(replay["data"],data)
                for fixed in (dict(opts,max_peaks=1),
                              dict(opts,initial_peaks=[dict(center=120,height=110,fwhm=60)])):
                    limited=self.db.calculate(self.p,asset,"fit",fixed)["data"]
                    self.assertEqual(len(limited["rows"]),1)
                    self.assertTrue(any("残差" in w for w in limited["warnings"]))
                    self.assertNotIn("covariance",limited["fit_diagnostics"])

    def test_shift_reverse_replay_and_publication(self):
        raw,values,*_=fixture(1)
        shift=100000
        rows=[(float(x)+shift,y) for x,y in (line.split(",") for line in raw.decode().splitlines()[1:])]
        asset=self.add(("x,y\n"+"".join(f"{x},{y}\n" for x,y in reversed(rows))).encode())
        r=self.db.calculate(self.p,asset,"fit",options(values,offset=shift))
        self.assertEqual(r["data"]["background"]["origin"],shift+1)
        self.assertAlmostEqual(r["data"]["background"]["decay"],values[1,2],places=8)
        with patch.object(routes,"store",return_value=self.db):
            replay=routes.project_analyze(dict(project=self.p,asset=asset,operation="fit",parent=r["id"]))
        self.assertEqual(replay["data"],r["data"])
        with ZipFile(BytesIO(publication.build(r,"standard",{}))) as z:
            self.assertIn("fit-covariance.csv",z.namelist())
            self.assertIn("起始强度",z.read("fit-parameters.csv").decode("utf-8-sig"))
            self.assertIn("x₀ = 100001",z.read("caption.txt").decode())

    def test_workflow_and_joint(self):
        records=[]
        for n in (1,2):
            raw,values,*_=fixture(n)
            asset=self.add(raw)
            sources=[dict(op="quality",options={}),dict(op="fit",options=options(values))]
            for source,parent in zip(sources,("source","quality")):
                source["from"]=parent
            spec=dict(kind="raman",schema=1,channel=0,nodes=sources)
            def act(action,**kwargs):
                return workflows.handle(self.db,dict(project=self.p,action=action,**kwargs))
            flow=act("save",title=f"NIST{n}",spec=spec)
            run=act("start",template=flow["id"],asset=asset)
            for _ in range(2):
                run=act("step",run=run["id"],revision=run["revision"])
                if run["state"]["done"]["quality"]["warnings"] and not run["state"].get("reviewed"):
                    run=act("review",run=run["id"],revision=run["revision"])
            r=self.db.result(self.p,run["state"]["done"]["fit"]["id"])
            self.assertIn("指数背景",effective_method(r))
            self.assertEqual(r["params"]["background"],"exponential")
            records.append(r)
        sources=[dict(project=self.p,id=r["id"]) for r in records]
        result=self.db.calculate(self.p,records[0]["asset"],"joint_fit",dict(sources=sources),
                                 parent=records[0]["id"])["data"]
        self.assertEqual(len(result["fit_diagnostics"]["parameters"]),16)
        for part,r in zip(result["joint_fit"],records):
            self.assertAlmostEqual(part["background"]["decay"],r["data"]["background"]["decay"],places=8)
        self.assertIn("区段2",result["fit_diagnostics"]["background_note"])

    def test_nonconvergence_and_flat_background(self):
        raw,values,*_=fixture(1)
        asset=self.add(raw)
        def stalled(*args):
            theta,r,cov,_,it,hits=original(*args)
            return theta,r,cov,"iteration_limit",it,hits
        original=bounded_fit.minimize
        with patch.object(bounded_fit,"minimize",side_effect=stalled):
            data=self.db.calculate(self.p,asset,"fit",options(values))["data"]
        self.assertIn("迭代上限",data["warnings"][0])
        self.assertNotIn("covariance",data["fit_diagnostics"])
        self.assertIsNone(data["rows"][0]["area_err"])
        # Rising baseline cannot be represented by a positive decay rate.
        content=("x,y\n"+"".join(f"{x},{100+x+90*math.exp(-((x-40)/5)**2)}\n" for x in range(81))).encode()
        opts=dict(shape="gaussian",background="exponential",
                  initial_peaks=[dict(center=40,height=90,fwhm=8,fixed=True)])
        data=self.db.calculate(self.p,self.add(content),"fit",opts)["data"]
        self.assertTrue(any(h["parameter"]=="decay" for h in data["boundary"]))
        self.assertTrue(any("背景" in w and "边界" in w for w in data["warnings"]))
        self.assertNotIn("covariance",data["fit_diagnostics"])
