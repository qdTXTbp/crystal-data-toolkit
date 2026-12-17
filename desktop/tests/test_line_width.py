import io
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

import xrdlib
from server import routes_desktop as routes
from workbench import line_width as lw, publication
from workbench.store import Projects

COMMON = dict(instrument="Test A", wavelength=1.5406, shape="gaussian", unit="deg", standard="synthetic")
COL = dict(COMMON, confirmed=True, mode="column", k=.9)


def instr(angle):
    t = math.tan(math.radians(angle/2))
    return math.sqrt(.004*t*t - .002*t + .006)


def synth(angle, power, shape):
    theta = math.radians(angle/2)
    b = math.degrees(((.9*1.5406/(800*math.cos(theta)))**power +
                      (.008*math.tan(theta))**power)**(1/power))
    return math.hypot(b, instr(angle)) if shape == "gaussian" else b+instr(angle)


class Width(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.db = Projects(Path(tmp.name)/"synthetic.db")
        mocked = patch.object(routes, "store", return_value=self.db)
        mocked.start()
        self.addCleanup(mocked.stop)
        self.p = self.db.create("synthetic")["id"]

    def table(self, rows):
        raw = ("angle,width,instrument\n"+"".join(",".join(map(str,r))+"\n" for r in rows)).encode()
        return self.db.import_file(self.p,"width.csv","table",raw)["id"]

    def test_units_and_shapes(self):
        cases = json.loads(Path(__file__).with_name("width_cases.json").read_bytes())
        self.assertEqual(len(cases),10)
        for unit, convert in [("rad",math.radians),("deg",float)]:
            a = self.table((r["angle"],convert(r["observed"]),convert(r["instrument"])) for r in cases)
            for shape, method in lw.SHAPES.items():
                data = self.db.calculate(self.p,a,lw.MEASURE,dict(COL,unit=unit,shape=shape))["data"]
                self.assertEqual(data["metrics"]["有效峰"],6)
                for r, case in zip(data["rows"],cases,strict=True):
                    if case[method] is None:
                        self.assertIsNone(r["Scherrer D (nm)"])
                        self.assertIsNone(r["校正 FWHM (°)"])
                    else:
                        self.assertAlmostEqual(r["校正 FWHM (°)"],case[method])
                json.dumps(data,allow_nan=False)

    def test_standard_to_export(self):
        std = self.table((t,instr(t)) for t in (15,25,35,45,60,75,90,110))
        b = dict(project=self.p,asset=std,operation=lw.CALIBRATE,options=COMMON)
        preview = routes.line_width_preview(b)
        self.assertTrue(preview["plot"])
        self.assertFalse(self.db.overview(self.p)["results"])
        saved = routes.project_analyze(b)
        self.assertEqual(saved["data"],preview["data"])
        for val, truth in zip(saved["data"]["line_width"]["uvw"],[.004,-.002,.006]):
            self.assertAlmostEqual(val,truth,places=10)
        ref = dict(project=self.p,id=saved["id"])
        self.assertEqual(routes.line_width_preview(dict(action="standards"))["items"][0]["id"],ref["id"])
        sample = self.table((t,synth(t,2,"gaussian")) for t in range(20,126,15))
        raw = self.db.asset(self.p,sample)["content"]
        opt = dict(COL,mode="reference",reference=ref)
        body = dict(project=self.p,asset=sample,operation=lw.MEASURE)
        preview = routes.line_width_preview(dict(body,options=opt))
        rec = routes.project_analyze(dict(body,options=opt))
        self.assertEqual(preview["data"],rec["data"])
        self.assertEqual(rec["data"]["rows"][-1]["状态"],"超出校准范围")
        self.assertEqual(len(rec["params"]["provenance"]["inputs"]),2)
        self.assertEqual(routes.project_analyze(dict(body,parent=rec["id"]))["data"],rec["data"])
        self.assertEqual(self.db.asset(self.p,sample)["content"],raw)
        self.assertAlmostEqual(rec["data"]["line_width"]["wh"]["size_nm"],80)
        with ZipFile(io.BytesIO(publication.build(rec,"sample",{}))) as z:
            self.assertIn("figure.svg",z.namelist())
            self.assertIn("williamson-hall.csv",z.namelist())
            self.assertAlmostEqual(json.loads(z.read("line-width.json"))["wh"]["strain"],.002)
        for bad in [dict(shape="lorentzian"),dict(wavelength=1.55),dict(instrument="B")]:
            with self.assertRaises(ValueError):
                routes.project_analyze(dict(body,options={**opt,**bad}))
        with self.assertRaises(ValueError):
            self.db.calculate(self.p,std,lw.MEASURE,opt)
        with self.db.connect() as conn:
            conn.execute("UPDATE results SET data='{}' WHERE id=?",(ref["id"],))
        with self.assertRaisesRegex(ValueError,"校验"):
            routes.project_analyze(dict(body,options=opt))

    def test_independent_model_selection(self):
        for shape in lw.SHAPES:
            for power,model in [(1,"linear"),(2,"quadratic")]:
                a = self.table((t,synth(t,power,shape),instr(t)) for t in range(20,95,10))
                r = self.db.calculate(self.p,a,lw.MEASURE,dict(COL,shape=shape,wh_model=model))
                wh = r["data"]["line_width"]["wh"]
                self.assertAlmostEqual(wh["size_nm"],80)
                self.assertAlmostEqual(wh["strain"],.002)
                self.assertAlmostEqual(wh["r2"],1)

    def test_no_unjustified_quantities(self):
        a = self.table([(20,.25,.1),(30,.20,.1),(40,.15,.1),(50,.12,.1)])
        for option in [dict(unit=None),dict(mode=None),dict(confirmed=1),dict(shape="voigt"),
                       dict(k=0),dict(instrument=""),dict(standard=""),dict(columns=[1,2,2]),
                       dict(margin=-1),dict(wavelength=0),dict(wh_model="x"),dict(header=False)]:
            with self.assertRaises(ValueError):
                self.db.calculate(self.p,a,lw.MEASURE,{**COL,**option})
        r = self.db.calculate(self.p,a,lw.MEASURE,COL)["data"]["line_width"]["wh"]
        self.assertIsNone(r["strain"])
        self.assertIsNone(r["size_nm"])
        no = routes.line_width_preview(dict(project=self.p,asset=a,operation=lw.MEASURE,
                                           options=dict(COL,margin=.2)))
        self.assertIsNone(no["data"]["line_width"]["wh"])
        self.assertTrue(all(r["Scherrer D (nm)"] is None for r in no["data"]["rows"]))

    def test_invalid_or_unstable_standard(self):
        for angles in [[10,20,35],[10,20,20,35],[20,20.0001,20.0002,20.0003]]:
            with self.assertRaises(ValueError):
                self.db.calculate(self.p,self.table((t,.1) for t in angles),lw.CALIBRATE,COMMON)
        # Quadratic positive at measurement points but negative at its vertex.
        with self.assertRaisesRegex(ValueError,"非正"):
            xrdlib.checked_instrument([(math.degrees(2*math.atan(x)),math.sqrt((x-.5)**2-.01))
                                        for x in (.15,.25,.8,.9)])
        a = self.table([(t,.1 if t!=40 else .15) for t in range(10,90,10)])
        rec = self.db.calculate(self.p,a,lw.CALIBRATE,COMMON)
        self.assertFalse(rec["data"]["line_width"]["usable"])
        self.assertFalse(lw.standards(self.db)["items"])

    def test_published_corrected_widths(self):
        # CeO2, doi:10.3389/fchem.2020.00057 Table 1. No second instrumental subtraction.
        # Assumed K=0.9. Only checks the final Scherrer conversion within reported +/-1 nm.
        for t,b,size in [(47.26,2.49,3),(47.47,2.44,4),(47.45,1.44,6),(47.26,2.75,3),
                         (47.43,2.40,4),(47.47,1.58,5),(47.18,2.55,3),(47.49,2.41,4),
                         (47.47,1.74,5),(47.26,4.22,2)]:
            self.assertAlmostEqual(xrdlib.scherrer_size_nm(b,t,1.5406,.9),size,delta=1)

    def test_xrd_regions(self):
        def point(x):
            return 2+.001*math.sin(52*x)+sum(100*math.exp(-4*math.log(2)*((x-t)/.2)**2)
                                              for t in (25,35,45))
        raw = ("2theta,intensity\n"+"".join(f"{i/100},{point(i/100)}\n" for i in range(2000,5001))).encode()
        a = self.db.import_file(self.p,"sample.csv","xrd",raw)["id"]
        def fit(t):
            return self.db.calculate(self.p,a,"fit",dict(lo=t-2,hi=t+2,shape="gaussian",max_peaks=1))
        ids = [fit(t)["id"] for t in (25,35,45)]
        opt = dict(COL,mode="fixed",lo=20,hi=50,instrument_deg=.1,fits=ids)
        body = dict(project=self.p,asset=a,operation=lw.MEASURE,parent=ids[0])
        rec = routes.project_analyze(dict(body,options=opt))
        self.assertEqual(rec["data"]["metrics"]["有效峰"],3)
        self.assertEqual(len(rec["params"]["sources"]),3)
        self.assertAlmostEqual(rec["data"]["rows"][0]["校正 FWHM (°)"],math.sqrt(.03),places=4)
        self.assertEqual(routes.project_analyze({**body,"parent":rec["id"]})["data"],rec["data"])
        for change in [dict(fits=ids[::-1]),dict(fits=ids+ids),dict(shape="lorentzian"),
                       dict(fits=ids+[fit(25)["id"]])]:
            with self.assertRaises(ValueError):
                routes.project_analyze(dict(body,options={**opt,**change}))
