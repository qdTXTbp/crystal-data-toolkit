import csv
import hashlib
import io
import json
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from PIL import Image
from server import routes_desktop as routes
from workbench import crystal_camera as camera, crystal_views, publication
from workbench.store import Projects
from test_crystal_views import cif

HERE = Path(__file__).parent


class CameraGeometry(unittest.TestCase):
    def test_quarter_turn_vectors(self):
        cases = json.loads((HERE/"orbit_vectors.json").read_text())
        self.assertEqual(len(cases), 10)
        for case in cases:
            with self.subTest(**case):
                rot = camera.rotation(camera.validate({k:case[k] for k in ("yaw", "pitch")}))
                for a,b in zip(rot(case["p"]), case["expected"]):
                    self.assertAlmostEqual(a,b,places=12)
        roll = camera.rotation(camera.validate(dict(roll=90)))
        for a,b in zip(roll([1,2,3]), [-2,1,3]):
            self.assertAlmostEqual(a,b)

    def test_direct_axis_oblique_negative_and_orthogonal_view(self):
        for uvw in [[1,-1,0], [0,0,-2], [12,0,-9], [-1,2,3]]:
            project = crystal_views.projector([4,6,8,80,95,110],camera.label(uvw))
            p = project(uvw)
            self.assertGreater(p[2],0)
            self.assertAlmostEqual(math.hypot(*p[:2]),0.,places=10)
        for d in ["0 0 0","1000 0 1","1/2 1 1","1 2",None,[0,False,1],[1.,1,1]]:
            with self.assertRaises(ValueError):
                camera.direction(d)
        for option in [None,{"pitch":181},{"roll":True},{"yaw":float("nan")},{"zoom":4.1},{"zoom":0},{"angle":90}]:
            with self.assertRaises(ValueError):
                camera.validate(option)

    def test_depth_and_immutability(self):
        panel = dict(corners=[[1,2,3]],atoms=[[1,0,-1,"Si"],[-1,0,1,"O"]])
        before = json.dumps(panel)
        result = camera.orient(panel,camera.validate(dict(yaw=180)))
        self.assertEqual([p[-1] for p in result["atoms"]],["O","Si"])
        self.assertEqual(json.dumps(panel), before)
        self.assertIs(camera.orient(panel,None),panel)


class CameraApi(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(temp.cleanup)
        self.db = Projects(Path(temp.name)/"orbit.db")
        self.items = []
        for i in range(2):
            project = self.db.create(f"C{i}")["id"]
            asset = self.db.import_file(project,"test.cif","structure",cif(4+i))
            self.items.append(dict(project=project,id=asset["id"]))
        self.query = dict(project=self.items[0]["project"],asset=self.items[0]["id"])
        mock = patch.object(routes,"store",return_value=self.db)
        mock.start()
        self.addCleanup(mock.stop)

    def test_single_save_and_export(self):
        params = dict(direction="1 -1 0",palette="mono",camera=dict(yaw=25,pitch=-15,roll=90,zoom=.64))
        body = dict(self.query,options=params,operation="crystal_view")
        preview = routes.crystal_view_preview(body)
        self.assertFalse(self.db.overview(body["project"])["results"])
        self.assertEqual(len(preview["data"]["projection"]["panels"]),1)
        record = routes.project_analyze(body)
        self.assertEqual(record["data"],preview["data"])
        self.assertEqual(record["params"]["camera"],params["camera"])
        self.assertNotIn("相对首图 ΔV (%)", record["data"]["rows"][0])
        cfg = dict(width=85,dpi=600,transparent=True,tiff=True)
        with ZipFile(io.BytesIO(publication.build(record,"single",cfg))) as z:
            self.assertEqual(json.loads(z.read("record.json")),record)
            raw = z.read("projected-sites.csv")
            self.assertEqual(hashlib.sha256(raw).hexdigest(),
                             json.loads(z.read("manifest.json"))["sha256"]["projected-sites.csv"])
            projected = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
            self.assertEqual(len(projected),2)
            for site, atom in zip(projected, record["data"]["projection"]["panels"][0]["atoms"]):
                self.assertEqual(site["元素"],atom[3])
                self.assertAlmostEqual(math.hypot(*(float(site[k]) for k in
                        ["视图 X (Å)","视图 Y (Å)","深度 (Å)"])),math.hypot(*atom[:3]))
            self.assertIn("起始晶向",z.read("table.csv").decode())
            self.assertIn("绕视图固定轴 Y 25°",z.read("caption.txt").decode())
            self.assertIn(b"rot.",z.read("figure.svg"))
            self.assertNotIn(b"[1 -1 0]",z.read("figure.svg"))
            for name in ["figure.png","figure.tiff"]:
                with Image.open(io.BytesIO(z.read(name))) as im:
                    self.assertLessEqual(abs(im.width-85*600/25.4),1)
                    self.assertEqual(im.getpixel((0,0))[3],0)
                    self.assertEqual(im.getchannel("A").getextrema(),(0,255))

    def test_publication_switches(self):
        record = routes.project_analyze(dict(self.query,operation="crystal_view",options={}))
        with ZipFile(io.BytesIO(publication.build(record,"single",dict(mono=True,legend=False)))) as z:
            svg = z.read("figure.svg").lower()
            self.assertNotIn(b"#0072b2",svg)
            self.assertIn(b"#555555",svg)
            self.assertNotIn(b"legend_1",svg)

    def test_reopen_compare_version_without_double_rotation(self):
        original = routes.project_analyze(dict(self.query,operation="contrast",options=dict(items=self.items)))
        opts = dict(camera=dict(yaw=90,pitch=0,roll=0,zoom=2))
        body = dict(self.query,operation="contrast",parent=original["id"],options=opts)
        current = routes.project_analyze(body)
        v = current["data"]["projection"]
        self.assertEqual(v["panels"], original["data"]["projection"]["panels"])
        self.assertEqual(v["span"]*2,original["data"]["projection"]["span"])
        self.assertTrue(any("裁切" in w for w in current["data"]["warnings"]))
        self.assertEqual(len(current["params"]["provenance"]["inputs"]),2)
        sample = self.query["project"]
        self.assertEqual(self.db.result(sample,original["id"]),original)
        again = routes.project_analyze(dict(body,parent=current["id"],options={}))
        self.assertEqual(again["data"],current["data"])
        self.assertEqual(again["params"]["provenance"]["parent"],current["id"])
        for change in [{"camera":{"zoom":10}},{"items":self.items[::-1]}, {"items":self.items[:1]}]:
            with self.assertRaises(ValueError):
                routes.project_analyze(dict(body,options=change))
