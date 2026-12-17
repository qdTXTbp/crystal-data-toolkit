import base64
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from workbench import batches, preprocessing as pp, publication
from workbench.store import Projects


def source(xs, ys):
    content=("x,y\n"+"".join(f"{x},{y}\n" for x,y in zip(xs,ys))).encode()
    return dict(content=content,sha256=hashlib.sha256(content).hexdigest(),kind="raman",suffix=".csv")


class Pipeline(unittest.TestCase):
    def test_grid(self):
        cases=json.loads(Path(__file__).with_name("spectral_grids.json").read_bytes())
        self.assertEqual(len(cases),8)
        for c in cases:
            with self.subTest(**c):
                _,data=pp.calculate(source(c["x"][::-1],c["y"][::-1]),dict(step=c["step"],spikes="none"))
                np.testing.assert_allclose([r["x"] for r in data["rows"]],c["grid"],atol=1e-12)
                np.testing.assert_allclose([r["processed"] for r in data["rows"]],c["values"],atol=1e-12)

    def test_modes(self):
        x=np.arange(101)*.2
        asset=source(x,3+x*.1+np.exp(-((x-11)/1.5)**2))
        for method in pp.SMOOTH:
            for base in ("none","asls","linear","snip","poly","adaptive"):
                with self.subTest(method=method,base=base):
                    _,data=pp.calculate(asset,dict(smooth=method,baseline=base,normalize="max"))
                    rows=data["rows"]
                    self.assertAlmostEqual(max(abs(r["processed"]) for r in rows),1)
                    for r in rows:
                        self.assertAlmostEqual(r["filtered"]-r["background"],r["corrected"])
                        self.assertAlmostEqual(r["grid_raw"]-r["removed"],r["corrected"])

    def test_full_data(self):
        x=np.arange(5101)*.25
        a=source(x,x**2+5*x)
        for n in (1,2):
            _,data=pp.calculate(a,dict(derivative=n,spikes="none"))
            self.assertLess(len(data["series"][0]["x"]),len(x))
            np.testing.assert_allclose([r["processed"] for r in data["rows"]],2*x+5 if n==1 else 2,atol=1e-7)
        for norm in ("l2","area"):
            _,data=pp.calculate(a,dict(normalize=norm))
            y=np.array([r["processed"] for r in data["rows"]])
            self.assertAlmostEqual(np.linalg.norm(y) if norm=="l2" else sum((y[:-1]+y[1:])*.125),1)

    def test_screening(self):
        a={"metadata":json.dumps(dict(quality=dict(corrections=[{"line":5}])))}
        report=pp.quality(a,[0,1,3,3,3,1,0])
        self.assertTrue(any("饱和" in s for s in report["flags"]))
        self.assertTrue(any("缺值" in s for s in report["flags"]))
        self.assertTrue(any("低信噪比" in s for s in pp.quality({},[0,1]*10)["flags"]))
        self.assertFalse(pp.quality({},[0]*8)["contrast_to_noise"])

    def test_invalid(self):
        a=source(range(20),[0]*20)
        for bad in [dict(derivative=True),dict(step=1e-8),dict(step=-1),dict(channel=1),
                    dict(normalize="area"),dict(smooth="sg",window=4),dict(smooth="other"),
                    dict(baseline="poly",degree=9),dict(compare="none"),dict(sigma=float("nan"))]:
            with self.subTest(**bad), self.assertRaises(ValueError):
                pp.calculate(a,bad)
        with self.assertRaises(ValueError):
            pp.calculate(dict(a,content=b"changed"),{})
        with self.assertRaisesRegex(ValueError,"等间距"):
            pp.calculate(source([1,2,3,4,5,6,8],range(7)),dict(smooth="sg"))

    def test_constraints_diagnostics(self):
        from workbench import analysis
        x=np.arange(0,100,.5)
        def profile(c,h,eta):
            z=(x-c)/6
            return h*((1-eta)*np.exp(-4*np.log(2)*z*z)+eta/(1+4*z*z))
        a=source(x,profile(22,5,.2)+profile(72,9,.7)+.001*np.sin(x*2)+1)
        seeds=[dict(center=71,height=8,fwhm=5),dict(center=22,height=4,fwhm=5,fixed=True)]
        opts=dict(initial_peaks=seeds,share_width=True)
        settings,data=analysis.spectrum_operation(a,"fit",opts)
        rows=data["rows"]
        self.assertEqual(rows[0]["center"],22)
        self.assertIsNone(rows[0]["center_err"])
        self.assertAlmostEqual(rows[1]["center"],72,places=2)
        self.assertEqual(rows[0]["fwhm"],rows[1]["fwhm"])
        self.assertAlmostEqual(rows[0]["eta"],.2,places=2)
        self.assertAlmostEqual(rows[1]["eta"],.7,places=2)
        diag=data["fit_diagnostics"]
        self.assertEqual(diag["free"],7)
        self.assertEqual(len(diag["parameters"]),7,data["warnings"])
        self.assertNotIn("峰 1 峰位",[p["name"] for p in diag["parameters"]])
        cov=np.array(diag["covariance"])
        np.testing.assert_allclose(cov,cov.T,atol=1e-12)
        np.testing.assert_allclose(np.diag(diag["correlation"]),1)
        for i,p in enumerate(diag["parameters"]):
            self.assertAlmostEqual(p["se"]**2,cov[i,i])
            self.assertLess(p["low"],p["value"])
            self.assertGreater(p["high"],p["value"])
        self.assertAlmostEqual(data["metrics"]["BIC"]-data["metrics"]["AIC"],8*(np.log(len(x))-2))
        from io import BytesIO
        from zipfile import ZipFile
        record=dict(project="p",asset="a",operation="fit",id="r",engine="test",params=settings,data=data)
        with ZipFile(BytesIO(publication.build(record,"fit",dict(width=120)))) as package:
            manifest=json.loads(package.read("manifest.json"))
            for name in ("fit-parameters.csv","fit-covariance.csv","fit-correlation.csv"):
                payload=package.read(name)
                self.assertEqual(len(payload.decode("utf-8-sig").splitlines()),8)
                self.assertEqual(manifest["sha256"][name],hashlib.sha256(payload).hexdigest())
        _,tied=analysis.spectrum_operation(a,"fit",dict(opts,share_eta=True))
        self.assertEqual(tied["rows"][0]["eta"],tied["rows"][1]["eta"])
        for bad in [dict(share_width=1),dict(initial_peaks=[seeds[0]]*2),
                    dict(initial_peaks=[dict(seeds[0],center=-1)]),
                    dict(share_eta=True,shape="gaussian"),
                    dict(initial_peaks=[seeds[0],dict(seeds[1],fwhm=2)])]:
            with self.assertRaises(ValueError):
                analysis.spectrum_operation(a,"fit",dict(opts,**bad))

    def test_downstream(self):
        from server import routes_desktop as routes
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            db=Projects(Path(tmp)/"demo.sqlite3")
            project=db.create("demo")["id"]
            x=np.arange(121,dtype=float)
            a=source(x,.1*x+20*np.exp(-((x-52)/4)**2))
            aid=db.import_file(project,"demo.csv","raman",a["content"])["id"]
            prep=db.calculate(project,aid,"preprocess",dict(spikes="none",step=.5,baseline="linear",normalize="max"))
            body=dict(project=project,asset=aid,parent=prep["id"])
            with patch.object(routes,"store",return_value=db):
                preview=routes.project_fit_source(dict(body,processedResult=prep["id"]))
                self.assertEqual(len(preview["samples"]),241)
                self.assertAlmostEqual(max(preview["series"][0]["y"]),1)
                for op in ("peaks","fit"):
                    opts=dict(shape="gaussian",max_peaks=1,background="none") if op=="fit" else {}
                    result=routes.project_analyze(dict(body,operation=op,options=opts))
                    self.assertEqual(result["params"]["preparation"]["baseline"],"linear")
                    row=result["data"]["rows"][0]
                    self.assertAlmostEqual(row["x" if op=="peaks" else "center"],52,places=3)
                    if op=="peaks":
                        self.assertEqual(row["y"],1)
                    else:
                        # The linear half-step samples are chords, not a true Gaussian.
                        from workbench import analysis
                        target=source(preview["samples"],preview["series"][0]["y"])
                        _,reference=analysis.spectrum_operation(target,"fit",opts)
                        self.assertEqual(row,reference["rows"][0])
                        self.assertAlmostEqual(max(result["data"]["series"][0]["y"]),1)
                    self.assertNotIn("raw_y",row)
                    repeated=routes.project_analyze(dict(body,operation=op,parent=result["id"]))
                    self.assertEqual(result["data"],repeated["data"])
                for bad in (dict(channel=1),dict(baseline="linear")):
                    with self.assertRaises(ValueError):
                        routes.project_analyze(dict(body,operation="peaks",options=bad))
                derivative=db.calculate(project,aid,"preprocess",dict(derivative=1))
                with self.assertRaisesRegex(ValueError,"导数"):
                    db.calculate(project,aid,"peaks",{},derivative["id"])

    def test_preview_repair_version_batch(self):
        from server import routes_desktop
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            db=Projects(Path(tmp)/"demo.sqlite3")
            project=db.create("demo")["id"]
            y=np.arange(51,dtype=float)
            y[25]=1000
            a=source(range(51),y)
            aid=db.import_file(project,"demo.csv","raman",a["content"])["id"]
            opts=dict(spikes="repair",compare="sg")
            with patch.object(routes_desktop,"store",return_value=db):
                preview=routes_desktop.spectrum_preview(dict(project=project,asset=aid,options=opts))
            self.assertTrue(base64.b64decode(preview["image"]).startswith(b"\x89PNG"))
            self.assertEqual(preview["count"],1)
            self.assertFalse(db.overview(project)["results"])
            record=db.calculate(project,aid,"preprocess",preview["options"])
            self.assertEqual(record["data"]["rows"][25]["processed"],25)
            self.assertIn("alternative",record["data"]["rows"][0])
            undo=db.calculate(project,aid,"preprocess",dict(opts,spikes="mark"),record["id"])
            self.assertEqual(undo["data"]["rows"][25]["processed"],1000)
            self.assertEqual(undo["params"]["provenance"]["changes"]["spikes"],["repair","mark"])
            self.assertEqual(db.asset(project,aid)["content"],a["content"])
            template=batches.save(db,dict(project=project,result=record["id"],title="prep"))
            job=batches.handle(db,dict(project=project,action="create",template=template["id"],assets=[aid]))
            item=batches.handle(db,dict(project=project,action="step",job=job["id"]))["items"][0]
            self.assertEqual(item["status"],"done",item["error"])
            self.assertTrue(any("尖峰" in message for message in item["review"]))
            self.assertEqual(db.result(project,item["result"])["data"],record["data"])
            self.assertTrue(publication.build(record,"demo",dict(width=85),preview=True).startswith(b"\x89PNG"))
