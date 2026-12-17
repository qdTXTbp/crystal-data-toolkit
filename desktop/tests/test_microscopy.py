import base64
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from PIL import Image
from server import routes_desktop as routes
from workbench import app, publication, microscopy as micro
from workbench.store import Projects

CASES=json.loads(Path(__file__).with_name("micro_cases.json").read_bytes())


class Micro(TestCase):
    def setUp(self):
        temp=TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        root=Path(temp.name)
        self.db=Projects(root/"sample.db")
        mock=patch.object(routes,"store",return_value=self.db)
        mock.start()
        self.addCleanup(mock.stop)
        self.project=self.db.create("synthetic")["id"]
        self.path=root/"micro.jpg"
        exif=Image.Exif()
        exif[274]=6
        exif[315]="PRIVATE"
        Image.new("RGB",(150,200),"#487cb3").save(self.path,exif=exif)
        self.obs=routes.project_observe(dict(project=self.project,photo=str(self.path),
                                            fields={"测点":"P1","包裹体描述":"合成"}))
        self.body=dict(project=self.project,asset=self.obs["asset"])
        self.opts=dict(confirmed=True,photo_sha256=sha256(self.path.read_bytes()).hexdigest(),
                  calibration=dict(length=100,unit="μm",source="Synthetic 20×",points=[[0,10],[50,10]]),
                  items=[dict(kind=r["kind"],points=r["points"]) for r in CASES])

    def test_oriented_photo_measurement_and_report(self):
        info=routes.microscopy(dict(self.body,action="image"))
        self.assertEqual((info["width"],info["height"]),(200,150))
        self.assertEqual(info["photo_sha256"],self.opts["photo_sha256"])
        self.assertNotIn(b"PRIVATE",base64.b64decode(info["image"]))
        preview=routes.microscopy(dict(self.body,action="preview",options=self.opts))
        self.assertEqual(len(self.db.overview(self.project)["results"]),1)
        self.assertNotIn("microscopy",preview["data"])
        body=dict(self.body,operation=micro.OP)
        saved=routes.project_analyze(dict(body,parent=self.obs["id"],options=preview["params"]))
        rows=saved["data"]["rows"]
        self.assertEqual(len(rows),9)
        self.assertEqual(rows,preview["data"]["rows"])
        for row,expected in zip(rows,CASES):
            self.assertAlmostEqual(row["数值"],expected["expected"])
        self.assertEqual(saved["params"]["provenance"]["parent_method"],"gem")
        repeat=routes.project_analyze(dict(body,parent=saved["id"]))
        self.assertEqual(repeat["data"],saved["data"])
        content=json.loads(self.db.asset(self.project,self.obs["asset"])["content"])
        self.assertEqual(base64.b64decode(content["photo"]),self.path.read_bytes())
        with ZipFile(BytesIO(publication.build(saved,"synthetic",{}))) as z:
            self.assertIn("figure.svg",z.namelist())
            geometry=json.loads(z.read("microscopy.json"))
            self.assertNotIn("image",geometry)
            self.assertEqual(geometry["scale"],2)
            self.assertEqual(geometry["photo_sha256"],self.opts["photo_sha256"])
        self.assertIn('alt="显微照片测量"',app.result_report(self.db,self.project).decode('utf-8'))

    def test_scaling_and_winding(self):
        items=[{**r,"points":r["points"][::-1]} for r in self.opts["items"]]
        options=dict(self.opts,items=items,calibration=dict(self.opts["calibration"],unit="mm",length=.1))
        rows=routes.microscopy(dict(self.body,action="preview",options=options))["data"]["rows"]
        for case,row in zip(CASES,rows):
            factor={"length":1e-3,"angle":1,"area":1e-6}[case["kind"]]
            self.assertAlmostEqual(case["expected"]*factor,row["数值"])
        self.assertEqual(rows[-1]["单位"],"mm²")

    def test_bad_calibration(self):
        for update in [dict(length=0),dict(length=True),dict(length=float("nan")),dict(unit="px"),
                       dict(source=""),dict(points=[[1,1],[2,1]]),dict(points=[[0,0],[0,151]])]:
            with self.assertRaises(ValueError):
                routes.microscopy(dict(self.body,action="preview",options=dict(self.opts,
                    calibration={**self.opts["calibration"],**update})))
        for change in [dict(confirmed=False),dict(confirmed=1),dict(photo_sha256="stale"),dict(items=[])]:
            with self.assertRaises(ValueError):
                routes.project_analyze(dict(self.body,operation=micro.OP,options={**self.opts,**change}))
        self.assertEqual(len(self.db.overview(self.project)["results"]),1)

    def test_invalid_geometry(self):
        for points in [[[0,0],[10,10],[10,0],[0,10]],[[0,0],[4,0],[2,0],[2,3]],
                       [[1,1],[1,1],[2,4]], [[1,1],[2,2],[3,3]],[[0,0],[0,5],[6,5],[0,3],[6,0]],
                       [[0,0],[10,0],[7,151]],[[0,0],[.1,0],[0,.2]]]:
            with self.assertRaises(ValueError):
                routes.project_analyze(dict(self.body,operation=micro.OP,
                     options=dict(self.opts,items=[dict(kind="area",points=points)])))
        self.assertEqual(len(self.db.overview(self.project)["results"]),1)

    def test_no_photo_or_wrong_digest(self):
        rec=routes.project_observe(dict(project=self.project,fields={"备注":"none"}))
        with self.assertRaises(ValueError):
            routes.microscopy(dict(project=self.project,asset=rec["asset"],action="image"))
        asset=self.db.asset(self.project,self.obs["asset"])
        payload=json.loads(asset["content"])
        payload["photo_sha256"]="mismatch"
        raw=json.dumps(payload).encode()
        with self.assertRaisesRegex(ValueError,"照片"):
            micro.photo(dict(asset,content=raw,sha256=sha256(raw).hexdigest()))
