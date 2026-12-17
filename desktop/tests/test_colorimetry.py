import csv
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from server import routes_desktop as routes
from workbench import colorimetry as cie, publication
from workbench.store import Projects

COND=dict(path_mm=1,illuminant="D65",observer="2",unit="fraction",range="full",confirmed=True)
# Published rounded coordinates (not regenerated from our bundled spectra).
# https://www.math.u-bordeaux.fr/~eprovenzi/include/Notes_main.pdf p.76
WHITES={"2":{"A":(.44757,.40745),"D50":(.34567,.35850),"D65":(.31271,.32902)},
        "10":{"A":(.45117,.40594),"D50":(.34773,.35952),"D65":(.31382,.33100)}}


class CIE(TestCase):
    def setUp(self):
        temp=TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.db=Projects(self.root/"study.db")
        mock=patch.object(routes,"store",return_value=self.db)
        mock.start()
        self.addCleanup(mock.stop)
        self.project=self.db.create("synthetic")["id"]

    def make(self,t,grid=range(360,831),conditions=None):
        raw=("nm,T\n"+"".join(f"{n},{t(n)}\n" for n in grid)).encode()
        return self.db.import_file(self.project,"color.csv","uvvis",raw,conditions=conditions)["id"]

    def run_case(self,a,**change):
        return self.db.calculate(self.project,a,cie.OP,{**COND,**change})["data"]["colorimetry"]

    def test_six_reference_whites(self):
        a=self.make(lambda n:1)
        for observer,expected in WHITES.items():
            for lamp,white in expected.items():
                with self.subTest(observer=observer,lamp=lamp):
                    v=self.run_case(a,observer=observer,illuminant=lamp)
                    self.assertEqual(len(v["grid"]),471)
                    for p,q in zip(v["xy"],white):
                        self.assertAlmostEqual(p,q,delta=3e-5)
                    self.assertAlmostEqual(v["xyz"][1],100)
                    self.assertEqual(v["lab"],[100,0,0])

    def test_neutral_and_black(self):
        v=self.run_case(self.make(lambda n:.5))
        self.assertAlmostEqual(v["lab"][0],76.069261)
        self.assertAlmostEqual(v["lab"][1],0)
        self.assertAlmostEqual(v["lab"][2],0)
        self.assertEqual(v["xyz"],self.run_case(self.make(lambda n:50),unit="percent")["xyz"])
        black=self.run_case(self.make(lambda n:0))
        self.assertEqual(black["xy"],[None,None])
        self.assertEqual(black["lab"],[0,0,0])

    def test_non_neutral_and_published_lab(self):
        # Colour 0.4.7 example with its rounded D65 2-degree white.
        # https://colour.readthedocs.io/en/latest/generated/colour.XYZ_to_Lab.html
        expected=[41.5278752,52.6385830,26.9231792]
        lab=cie.lab([.20654008,.12197225,.05136952],[.3127/.329,1,(1-.3127-.329)/.329])
        for p,q in zip(lab,expected):
            self.assertAlmostEqual(p,q,delta=1e-6)
        # Monochromatic 555 nm, CIE 1931 table at that row.
        v=self.run_case(self.make(lambda n:int(n==555)))
        self.assertAlmostEqual(v["xyz"][0]/v["xyz"][1],.5120501,places=6)
        self.assertAlmostEqual(v["xyz"][2]/v["xyz"][1],.005749999,places=6)

    def test_refuses_incomplete_conditions(self):
        a=self.make(lambda n:50,conditions={"path_mm":1,"intensity_unit":"%T"})
        for k in COND:
            with self.subTest(k=k),self.assertRaises(ValueError):
                self.run_case(a,**{**COND,"unit":"percent",k:None})
        for bad in [dict(unit="fraction"),dict(path_mm=2),dict(references=[]),dict(observer="5")]:
            with self.assertRaises(ValueError):
                self.run_case(a,**{"unit":"percent",**bad})
        for a in [self.make(lambda n:1.1),self.make(lambda n:-.2),self.make(lambda n:.5,range(380,781)),
                  self.make(lambda n:.5,[360,370,800,830])]:
            with self.assertRaises(ValueError):
                self.run_case(a)
        (self.root/"CIE_xyz_1931_2deg.csv").write_bytes(b"invalid")
        with patch.object(cie,"DATA",self.root),self.assertRaisesRegex(ValueError,"校验"):
            cie.reference("2")

    def test_selected_column_and_axis_units(self):
        raw=("nm,Absorbance,透过率（％）,T (0–1),R%,Sample B\n"+
             "".join(f"{w},0.2,0.5,0.1,0.3,0.4\n" for w in range(360,831))).encode()
        a=self.db.import_file(self.project,"record.csv","uvvis",raw)["id"]
        for channel,unit in ((0,"fraction"),(1,"fraction"),(2,"percent"),(3,"percent")):
            with self.subTest(channel=channel),self.assertRaisesRegex(ValueError,"透过率"):
                self.run_case(a,channel=channel,unit=unit)
        for channel,unit,y in ((1,"percent",.5),(2,"fraction",10),(4,"fraction",40)):
            self.assertAlmostEqual(self.run_case(a,channel=channel,unit=unit)["xyz"][1],y)
        for axis in ("波长 (µm)","Å","wavenumber (cm⁻¹)"):
            a=self.db.import_file(self.project,"wrong.csv","uvvis",raw.replace(b"nm,",axis.encode()+b",",1))["id"]
            with self.assertRaisesRegex(ValueError,"nm"):
                self.run_case(a,channel=2)

    def test_gap_fills_are_not_measurements(self):
        # A 6 nm gap hidden behind 5 import-time fills, an independent complete
        # channel and a short gap. Reordered mapping, descending wavelength.
        raw=("nm,T1,T2,T3\n"+"".join(
            f"{w},{'' if 510<w<516 else .5},0.4,{'' if w==512 else .3}\n"
            for w in range(830,359,-1))).encode()
        a=self.db.import_file(self.project,"interpolated.csv","uvvis",raw,
                              mapping={"y_columns":[3,4,2],"missing_policy":"interpolate"})["id"]
        with self.assertRaisesRegex(ValueError,"5 nm"):
            self.run_case(a,channel=2)
        for ch,gap,y in ((0,1,40),(1,2,30)):
            data=self.db.calculate(self.project,a,cie.OP,dict(COND,channel=ch))["data"]
            self.assertEqual(data["metrics"]["原谱最大间隔 (nm)"],gap)
            self.assertAlmostEqual(data["colorimetry"]["xyz"][1],y)
            self.assertEqual(any("导入" in m for m in data["warnings"]),ch==1)

    def test_dense_spectrum_keeps_narrow_peak(self):
        raw=("nm,T\n"+"".join(f"{w/400:.4f},{int(w==555*400)}\n"
              for w in range(360*400,830*400+1))).encode()
        a=self.db.import_file(self.project,"dense.csv","uvvis",raw)["id"]
        v=self.run_case(a)
        self.assertEqual(v["transmission"][195],1)
        self.assertAlmostEqual(v["xyz"][0]/v["xyz"][1],.5120501,places=6)

    def test_explicit_truncation_and_provenance(self):
        a=self.make(lambda n:(n-360)/500,range(780,379,-5))
        opts=dict(COND,range="visible")
        body=dict(project=self.project,asset=a,operation=cie.OP)
        preview=routes.colorimetry_preview(dict(body,options=opts))
        self.assertFalse(self.db.overview(self.project)["results"])
        rec=routes.project_analyze(dict(body,options=preview["params"]))
        self.assertIn("截断估算",rec["data"]["summary"])
        self.assertEqual(rec["data"]["rows"],preview["data"]["rows"])
        self.assertEqual(len(rec["params"]["provenance"]["reference_library"]),2)
        self.assertEqual(routes.project_analyze(dict(body,parent=rec["id"]))["data"],rec["data"])
        with ZipFile(BytesIO(publication.build(rec,"test",{}))) as z:
            values=list(csv.reader(StringIO(z.read("cie-integration.csv").decode("utf-8-sig"))))
            self.assertEqual(len(values),402)
            for j in range(3):
                self.assertAlmostEqual(sum(float(r[j+2]) for r in values[1:]),rec["data"]["colorimetry"]["xyz"][j])
            self.assertIn("CC BY-SA 4.0",z.read("cie-references.md").decode())
            self.assertIn("figure.svg",z.namelist())
