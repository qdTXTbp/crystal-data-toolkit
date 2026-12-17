from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree
from zipfile import ZipFile

from PIL import Image
from workbench import figures, outputs
from workbench.store import Projects


class PanelTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.db = Projects(self.folder / "samples.db")
        self.project = self.db.create("synthetic")["id"]
        self.results = []
        for i in range(2):
            raw = ("x,y\n" + "\n".join(
                f"{x},{max(0,10-abs(x-120-i))}" for x in range(90,151))).encode()
            asset = self.db.import_file(self.project, f"s{i}.csv", "raman", raw)
            self.results.append(self.db.calculate(self.project,asset["id"],"peaks",{})["id"])
        self.body = dict(project=self.project,width=180,height=90,panels=[
            dict(result=r,x=i*90,y=0,w=90,h=90) for i,r in enumerate(self.results)])

    def test_rects(self):
        cases = json.loads(Path(__file__).with_name("figure_rects.json").read_bytes())
        self.assertEqual(len(cases),8)
        for c in cases:
            with self.subTest(case=c["id"]):
                body = dict(width=180,height=150,shared=c["shared"],
                            panels=[dict(zip("xywh",c[k]),result=k) for k in "ab"])
                if c["valid"]:
                    self.assertEqual(len(figures.layout(body)["panels"]),2)
                else:
                    with self.assertRaises(ValueError):
                        figures.layout(body)

    def test_scope(self):
        with self.assertRaises(LookupError):
            figures.build(self.db,dict(self.body,project=self.db.create("other")["id"]),True)
        with self.assertRaises(ValueError):
            figures.layout(dict(self.body,width=float('nan')))

    def test_shared(self):
        body = dict(self.body,shared=True,height=104)
        records = [self.db.result(self.project,r) for r in self.results]
        for r in records:
            r["data"]["series"][0]["label"]="强度"
        cfg = figures.layout(body)
        self.assertTrue(figures.draw(cfg,records,True)["figure.png"].startswith(b"\x89PNG"))
        records[1]["data"]["series"][0]["label"]="透过率"
        with self.assertRaisesRegex(ValueError,"不一致"):
            figures.draw(cfg,records,True)

    def test_xrd_plate(self):
        from workbench import tutorial
        guide = tutorial.create(self.db, "xrd")
        project = guide["project"]
        source = self.db.result(project, guide["result"])
        diff = self.db.calculate(project, source["asset"], "difference",
            dict(grid="measured", scale_mode="least_squares", background="none"),
            parent=source["id"])
        body = dict(project=project,width=85,height=210,dpi=600,panels=[
            dict(result=r["id"],x=0,y=i*105,w=85,h=105) for i,r in enumerate((source,diff))])
        with ZipFile(BytesIO(figures.build(self.db, body, False))) as z:
            self.assertIn("B/difference.csv",z.namelist())
            self.assertIn("不是精修",z.read("caption.txt").decode())
            svg = z.read("figure.svg")
            self.assertIn(b"hkl",svg)
            self.assertIn("残差".encode() if "axis_label" not in diff["data"]["residual"]
                          else diff["data"]["residual"]["axis_label"].encode(),svg)
            with Image.open(BytesIO(z.read("figure.png"))) as im:
                self.assertAlmostEqual(im.width,85/25.4*600,delta=1)
                self.assertAlmostEqual(im.height,210/25.4*600,delta=1)

    def test_dual_axes_publication(self):
        from workbench import tables, publication
        from matplotlib.figure import Figure
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        a = self.db.import_file(self.project,"synthetic.csv","table",b"x,y,t,sigma\n400,1,300,1")
        key = dict(project=self.project,asset=a["id"])
        request = dict(**key,action="save",sha256=tables.handle(self.db,key)["sha256"],header=True,
            columns=[dict(role="X",unit="nm",axes=dict(y2Log=True,y2Reverse=True)),
                     dict(role="Y",unit="mV"),dict(role="右Y",unit="K"),dict(role="误差",unit="K")],
            rows=[["wave","signal","temperature","sigma"],["400","-2","300","1"],
                  ["410","0","310","2"],["420","3","320","1"]])
        saved = tables.handle(self.db,request)
        record = self.db.calculate(self.project,saved["id"],"sheet_plot",{})
        data = record["data"]
        self.assertEqual(data["ylabel_right"],"K")
        self.assertEqual(data["series"][1]["errors"],[1,2,1])
        self.assertEqual(data["series"][1]["side"],"right")
        fig = Figure(figsize=(5,4))
        FigureCanvasAgg(fig)
        publication.render(data, [], [], publication.style({}), target=fig)
        left,right = fig.axes
        self.assertEqual(left.get_yscale(),"linear")
        self.assertEqual(right.get_yscale(),"log")
        self.assertTrue(right.yaxis_inverted())
        self.assertEqual(right.get_ylabel(),"K")
        self.assertEqual(len(left.get_legend().get_texts()),2)
        with ZipFile(BytesIO(publication.build(record,"demo",{}))) as z:
            self.assertIn("右 · ".encode(),z.read("figure.svg"))
        self.body["panels"][1]["result"]=record["id"]
        self.assertTrue(figures.build(self.db,self.body,True))
        request["rows"][1][3]="300"
        invalid = tables.handle(self.db,request)
        with self.assertRaisesRegex(ValueError,"误差下界"):
            self.db.calculate(self.project,invalid["id"],"sheet_plot",{})

    def test_export(self):
        from server import routes_desktop as api
        with patch.object(api,"store",return_value=self.db),patch.object(
                api.settings,"data_root",return_value=str(self.folder)):
            preview = api.desktop_figures(dict(self.body,action="preview"))
            self.assertTrue(preview["image"])
            self.assertFalse(outputs.history(self.db,self.project)["items"])
            saved = api.desktop_figures(dict(self.body,action="export",eps=True,tiff=True))
        path = Path(saved["path"])
        for result in self.results:
            info = outputs.inspect(self.db,self.project,saved["output"],path.parent,result)
            self.assertEqual(info["status"],"verified")
            self.assertTrue(info["image"])
        with ZipFile(path) as z:
            manifest = json.loads(z.read("manifest.json"))
            for k,h in manifest["sha256"].items():
                self.assertEqual(sha256(z.read(k)).hexdigest(),h)
            for letter,r in zip("AB",self.results):
                self.assertEqual(json.loads(z.read(letter+"/record.json"))["id"],r)
                self.assertIn(r,z.read("caption.txt").decode())
                self.assertIn(letter+"/table.xlsx",z.namelist())
            self.assertEqual([p["result"] for p in manifest["panels"]],self.results)
            for fmt in ("png","tiff"):
                with Image.open(BytesIO(z.read("figure."+fmt))) as im:
                    for n,mm in zip(im.size,(180,90)):
                        self.assertAlmostEqual(n,mm/25.4*300,delta=1)
                    for i in (0,1):
                        region=im.convert("L").crop((i*im.width//2,0,(i+1)*im.width//2,im.height))
                        self.assertLess(region.getextrema()[0],100)
            svg = ElementTree.fromstring(z.read("figure.svg"))
            self.assertAlmostEqual(float(svg.attrib["width"][:-2])*25.4/72,180,delta=.5)
            self.assertFalse(svg.findall(".//{*}image"))
            pdf=re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)",z.read("figure.pdf"))
            self.assertAlmostEqual(float(pdf.group(1))*25.4/72,180,delta=.5)
            self.assertTrue(z.read("figure.eps").startswith(b"%!PS-Adobe"))
