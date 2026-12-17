from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from server import routes_desktop as routes
from workbench import absorption_bands as bands, publication
from workbench.store import Projects

CASES=json.loads(Path(__file__).with_name("absorption_triangles.json").read_bytes())


class Bands(TestCase):
    def setUp(self):
        temp=TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        self.db=Projects(Path(temp.name)/"bands.db")
        mock=patch.object(routes,"store",return_value=self.db)
        mock.start()
        self.addCleanup(mock.stop)
        self.p=self.db.create("synthetic")["id"]

    def sample(self,x,y,mode="absorbance",kind="uvvis"):
        raw=("x,y\n"+"".join(f"{t},{a}\n" for t,a in zip(x,y))).encode()
        a=self.db.import_file(self.p,"test.csv",kind,raw)["id"]
        src=self.db.calculate(self.p,a,"absorption",dict(unit=mode))
        return dict(project=self.p,asset=a,parent=src["id"],operation=bands.OP)

    def test_irregular_triangle_windows(self):
        self.assertEqual(len(CASES),6)
        for case in CASES:
            body=self.sample(case["x"],case["y"])
            rec=routes.project_analyze(dict(body,options=dict(auto=True)))
            r,=rec["data"]["rows"]
            self.assertAlmostEqual(r["积分面积 (A · nm)"],case["area"])
            self.assertAlmostEqual(r["半高宽 (nm)"],case["fwhm"])
            self.assertEqual(r["峰位 (nm)"],case["center"])

    def test_full_resolution_and_units(self):
        x=[400+i/100 for i in range(10001)]
        for mode,factor in [("percent",100),("fraction",1)]:
            y=[factor*10**(-max(0,1-abs(t-450)/10)) for t in x]
            body=self.sample(x,y,mode)
            rec=routes.project_analyze(dict(body,options=dict(auto=True)))
            self.assertEqual(len(rec["data"]["absorption_bands"]["x"]),len(x))
            self.assertAlmostEqual(rec["data"]["rows"][0]["积分面积 (A · nm)"],10)
            self.assertEqual(rec["data"]["rows"][0]["峰位 (nm)"],450)

    def test_preview_version_and_publication(self):
        body=self.sample([1050,1040,1030,1020,1010,1000],[0,0,.5,1,.5,0],kind="ir")
        opt=dict(auto=False,windows=[dict(lo=1005,hi=1035,label="test")])
        preview=routes.absorption_bands(dict(body,options=opt))
        self.assertTrue(preview["plot"])
        self.assertEqual(len(self.db.overview(self.p)["results"]),1)
        r=routes.project_analyze(dict(body,options=preview["params"]))
        self.assertEqual(preview["data"]["rows"],r["data"]["rows"])
        m=r["data"]["rows"][0]
        self.assertEqual(m["实测点"],3)
        self.assertAlmostEqual(m["积分面积 (A · cm⁻¹)"],11.25)
        self.assertEqual(m["峰位 (cm⁻¹)"],1020)
        replay=routes.project_analyze({**body,"parent":r["id"]})
        self.assertEqual(replay["data"],r["data"])
        self.assertEqual(replay["params"]["source_result"],body["parent"])
        with ZipFile(BytesIO(publication.build(r,"test",{}))) as z:
            self.assertEqual(len(z.read("absorbance.csv").splitlines()),7)
            self.assertEqual(json.loads(z.read("absorption-windows.json")),opt["windows"])
            self.assertIn("figure.svg",z.namelist())

    def test_flags_and_physical_spacing(self):
        x=[400,401,402,420,425,450,510,511,512]
        y=[0,5,0,4,0,0,3,3,0]
        body=self.sample(x,y)
        opts=dict(distance=25,threshold=20,windows=[dict(lo=400,hi=450)])
        data=routes.project_analyze(dict(body,options=opts))["data"]
        self.assertEqual(len(data["rows"]),3)
        self.assertTrue(any("重叠区间" in m for m in data["warnings"]))
        self.assertIsNone(data["rows"][1]["峰位 (nm)"])
        self.assertIn("平顶",data["rows"][1]["复核"])
        self.assertIn("多个",data["rows"][2]["复核"])

    def test_bad_inputs_and_parent(self):
        body=self.sample([430,440,450,460],[.1,.3,.2,.1])
        w=dict(lo=430,hi=460)
        for bad in [dict(auto=1),dict(auto=False),dict(baseline="x"),dict(distance=-1),
                    dict(threshold=101),dict(windows=[w,w]),dict(windows=[dict(lo=421,hi=440)]),
                    dict(windows=[dict(lo=430,hi=441)])]:
            with self.assertRaises(ValueError):
                routes.project_analyze(dict(body,options=bad))
        with self.assertRaises(ValueError):
            routes.project_analyze({**body,"parent":None})
        with self.db.connect() as conn:
            conn.execute("UPDATE results SET data='{}' WHERE id=?",(body["parent"],))
        with self.assertRaisesRegex(ValueError,"校验"):
            routes.project_analyze(dict(body,options=dict(auto=True)))
