from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
from unittest import TestCase
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from workbench import archive, outputs, publication, report_nodes, tutorial, workflows as wf
from workbench.store import Projects
from test_workflows import node, spec
from server import routes_desktop as routes


def recipe(kind="experiment"):
    graph=spec("raman",node("preprocess",baseline="linear"),node("peaks","preprocess"))
    return dict(**{**graph,"schema":2},output=[
        node("layout","peaks",width=90,dpi=300),
        node("report","layout",kind=kind,window=[460,470]),
        node("export","report",formats=list(report_nodes.FORMATS))])


class Reports(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.db=Projects(self.root/"test.db")
        data=tutorial.create(self.db,"raman")
        self.project=data["project"]
        self.asset=data["asset"]
        for m in (patch.object(routes,"store",side_effect=lambda:self.db),
                  patch.object(routes.settings,"data_root",return_value=self.root)):
            m.start()
            self.addCleanup(m.stop)

    def save(self,graph,base=None):
        return wf.handle(self.db,dict(action="save",title="拉曼 <复核> & test_1",spec=graph,base=base))

    def begin(self,graph):
        flow=self.save(graph)
        run=wf.handle(self.db,dict(action="start",template=flow["id"],project=self.project,asset=self.asset))
        for _ in range(len(graph["nodes"])):
            run=wf.handle(self.db,dict(action="step",project=self.project,run=run["id"],revision=run["revision"]))
        return run

    def request(self,action,**kw):
        return routes.workflow_groups(dict(action=action,project=self.project,**kw))

    def wait(self,job):
        until=monotonic()+60
        while monotonic()<until:
            status=self.request("export_status",job=job)
            if status["status"] in ("done","failed","cancelled"):
                return status
            sleep(.05)
        self.fail("报告导出超时")

    def test_sheet_plot_preserves_physical_range_and_direction(self):
        from workbench import tables
        raw=self.db.import_file(self.project,"sheet.csv","table",b"x,y\\n1,2")["id"]
        key=dict(project=self.project,asset=raw)
        self.asset=tables.handle(self.db,dict(**key,action="save",sha256=tables.handle(self.db,key)["sha256"],
            columns=[dict(role="X",unit="nm",axes=dict(xReverse=True),limits={"x":[1,2]}),
                     dict(role="Y",unit="mV")],rows=[["1","2"],["2","5"],["3","9"]]))["id"]
        graph=spec("table",node("sheet_plot"))
        run=self.begin(graph)
        source=dict(single=run["id"],operation="sheet_plot",kind="experiment",formats=["html"])
        preview=self.request("summary",**source)
        exported=self.request("export",token=preview["token"],**source)
        with ZipFile(exported["path"]) as z:
            record=json.loads(z.read("workflow.json"))["items"][0]
            self.assertTrue(record["xReverse"])
            self.assertEqual(record["plot_limits"]["x"],[1,2])
            with ZipFile(BytesIO(z.read("0001.zip"))) as sub:
                self.assertTrue(json.loads(sub.read("manifest.json"))["style"]["reverse"])
                self.assertEqual(len(sub.read("table.csv").splitlines()),4)

    @staticmethod
    def plate():
        return dict(width=180,height=210,columns=1,panels=[
            dict(item=1,op="preprocess",x=0,y=0,w=180,h=124),
            dict(item=1,op="peaks",x=0,y=126,w=172,h=84)])

    def test_invalid_plate_sources_and_layout(self):
        for bad in [{"item":True},{"item":101},{"item":0},{"op":"quality"},{"op":"fit"},
                    {"op":"preprocess"},{"result":"unauthorized"},{"path":"file"},{"y":30}]:
            raw=recipe()
            plate=self.plate()
            plate["panels"][1].update(bad)
            raw["output"][0]["options"]["plate"]=plate
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                wf.validate(raw)
        raw=recipe()
        plate=self.plate()
        plate["panels"][1]["item"]=2
        raw["output"][0]["options"]["plate"]=plate
        run=self.begin(raw)
        with self.assertRaisesRegex(ValueError,"第 2 项"):
            self.request("summary",single=run["id"])

    def test_plate_in_all_reports(self):
        from base64 import b64decode
        raw=recipe()
        raw["output"][0]["options"]["plate"]=dict(self.plate(),linked={"x":[450,625]})
        run=self.begin(raw)
        source=dict(single=run["id"])
        preview=self.request("summary",**source)
        self.assertTrue(b64decode(preview["plate_image"]).startswith(b"\x89PNG"))
        self.assertEqual([s["op"] for s in preview["plate"]],["preprocess","peaks"])
        self.assertIn("共享 X 轴 [450, 625]",preview["plate_caption"])
        self.assertEqual(preview["plate_ranges"]["x"]["view"],[450,625])
        exported=self.request("export",token=preview["token"],**source)
        with ZipFile(exported["path"]) as z:
            info=json.loads(z.read("workflow.json"))
            self.assertEqual(info["plate"]["package_sha256"],sha256(z.read("0000.zip")).hexdigest())
            self.assertEqual(info["plate"]["sources"],preview["plate"])
            self.assertEqual(info["plate"]["ranges"],preview["plate_ranges"])
            self.assertIn(preview["plate_caption"],z.read("report.html").decode())
            self.assertIn("图 1　多子图对照",z.read("report.html").decode())
            self.assertIn("图 2　",z.read("report.html").decode())
            self.assertTrue(z.read("report.pdf").startswith(b"%PDF"))
            self.assertIn("figures/0000.png",z.read("report.tex").decode())
            self.assertIn("共享 X 轴",z.read("report.tex").decode())
            with ZipFile(BytesIO(z.read("report.docx"))) as doc:
                self.assertIn("共享 X 轴 [450, 625]",doc.read("word/document.xml").decode())
                self.assertEqual(z.read("figures/0000.png"),doc.read("word/media/0.png"))
            with ZipFile(BytesIO(z.read("0000.zip"))) as plate:
                self.assertEqual(json.loads(plate.read("layout.json"))["panels"][1]["w"],172)
                for s in preview["plate"]:
                    rec=json.loads(plate.read(s["letter"]+"/record.json"))
                    self.assertEqual(rec["id"],s["result"])
                    self.assertEqual(rec["params"]["provenance"]["output_sha256"],s["output_sha256"])
                self.assertIn("figure.svg",plate.namelist())
        key=preview["plate"][0]["result"]
        self.assertTrue(outputs.inspect(self.db,self.project,exported["output"],Path(exported["path"]).parent,key)["image"])

    def test_plate_caption_retains_precision_and_match_basis(self):
        from workbench.workflow_reports import plate_caption
        panels=[dict(letter="A",item=1,op="sheet_plot",version=1)]
        self.assertNotIn("共享",plate_caption(panels,{}))
        axis=dict(view=[1.0000000001,1.0000000002],full=[0,2],unit="nm",log=False)
        for basis,quantity,note in (("same_columns","","物理量待核对"),
                                    ("header","波长","按表头匹配"),
                                    ("mixed","波长","按物理量与表头匹配")):
            with self.subTest(basis=basis):
                caption=plate_caption(panels,{"x":dict(axis,basis=basis,quantity=quantity)})
                self.assertIn("[1.0000000001, 1.0000000002]",caption)
                self.assertNotIn("[0, 2]",caption)
                self.assertIn(note,caption)

    def test_form_and_old_schema(self):
        cases=json.loads(Path(__file__).with_name("workflow_formats.json").read_text())
        self.assertEqual(len(cases),12)
        for v in cases:
            raw=recipe()
            raw["output"][2]["options"]["formats"]=v["formats"]
            if v["ok"]:
                self.assertEqual(set(wf.validate(raw)["output"][2]["options"]["formats"]),set(v["formats"]))
            else:
                with self.assertRaises(ValueError):
                    wf.validate(raw)
        for i,k,v in [(0,"from","fit"),(1,"from","peaks"),(2,"from","layout"),(1,"op","script")]:
            raw=recipe()
            raw["output"][i][k]=v
            with self.assertRaises(ValueError):
                wf.validate(raw)
        for i,k,v in [(0,"width",999),(1,"confirmed",True),(2,"path","path"),(1,"window",[5,1])]:
            raw=recipe()
            raw["output"][i]["options"][k]=v
            with self.assertRaises(ValueError):
                wf.validate(raw)
        raw=spec("raman",node("peaks"))
        self.assertEqual(wf.validate(raw),raw)
        with self.assertRaises(ValueError):
            wf.validate({**raw,"output":recipe()["output"]})

    def test_change_layout_preserves_results(self):
        run=self.begin(recipe())
        source=dict(single=run["id"],confirmed=True)
        old=self.request("summary",**source)
        self.assertEqual(old["formats"],list(report_nodes.FORMATS))
        other=recipe("supplement")
        other["output"][0]["options"]["width"]=180
        v2=self.save(other,run["template"])
        updated=wf.handle(self.db,dict(action="revise",project=self.project,template=v2["id"],
                                      revision=run["revision"],run=run["id"]))
        self.assertEqual(run["state"]["done"],updated["state"]["done"])
        preview=self.request("summary",**source)
        self.assertNotEqual(old["token"],preview["token"])
        self.assertNotIn("结果图",str(preview["sections"]))
        with self.assertRaisesRegex(ValueError,"重新预览"):
            self.request("export",token=old["token"],**source)
        with self.assertRaisesRegex(ValueError,"模板"):
            self.request("summary",operation="preprocess",**source)
        path=Path(archive.backup(self.db,self.root)["path"])
        self.db=Projects(Path(archive.restore(path,self.root)["path"])/"项目"/"projects.sqlite3")
        self.assertEqual(self.request("summary",**source),preview)

    def test_all_formats(self):
        run=self.begin(recipe())
        source=dict(single=run["id"],confirmed=True)
        p=self.request("summary",**source)
        job=self.request("export_start",token=p["token"],**source)
        result=self.wait(job["job"])
        self.assertEqual(result["status"],"done",result)
        self.assertEqual(result["completed"],5)
        with ZipFile(result["result"]["path"]) as z:
            info=json.loads(z.read("workflow.json"))
            for k in report_nodes.FORMATS:
                self.assertEqual(sha256(z.read("report."+k)).hexdigest(),info["reports"][k])
            html=z.read("report.html").decode()
            self.assertIn("&lt;复核&gt; &amp;",html)
            self.assertIn("图 1",html)
            self.assertIn("表 1",html)
            self.assertIn("寻峰明细",html)
            self.assertIn("半高全宽 cm⁻¹",html)
            self.assertIn("阈值 7%",html)
            self.assertIn("最小峰距 12",html)
            self.assertIn(run["state"]["done"]["peaks"]["id"],html)
            self.assertTrue(z.read("report.pdf").startswith(b"%PDF"))
            self.assertIn(r"test\_1",z.read("report.tex").decode())
            self.assertIn("figures/0001.png",z.namelist())
            with ZipFile(BytesIO(z.read("report.docx"))) as word:
                for part in word.namelist():
                    if part.endswith((".xml",".rels")):
                        ET.fromstring(word.read(part))
                self.assertIn("word/media/1.png",word.namelist())
                self.assertIn("w:tblHeader",word.read("word/document.xml").decode())
        self.assertEqual(len(outputs.history(self.db,self.project)["items"]),1)

    def test_supplement_has_uncertainties_and_no_figures(self):
        graph=spec("raman",node("fit",lo=445,hi=485,max_peaks=1))
        run=self.begin(graph)
        source=dict(single=run["id"],operation="fit",kind="supplement",formats=["html","docx","tex"])
        preview=self.request("summary",**source)
        self.assertEqual(preview["completed"],1)
        exported=self.request("export",token=preview["token"],**source)
        with ZipFile(exported["path"]) as package:
            text=package.read("report.html").decode()
            self.assertIn("拟合标准误差",text)
            self.assertIn("积分面积",text)
            self.assertNotIn("<figure>",text)
            self.assertNotIn("figures/0001.png",package.namelist())
            with ZipFile(BytesIO(package.read("report.docx"))) as doc:
                self.assertFalse(any(p.startswith("word/media") for p in doc.namelist()))
                self.assertIn("拟合参数",doc.read("word/document.xml").decode())

    def test_cancel_and_scope(self):
        run=self.begin(recipe())
        source=dict(single=run["id"])
        preview=self.request("summary",**source)
        ready,release=Event(),Event()
        def stall(*args):
            ready.set()
            release.wait(15)
            return b""
        with patch.object(publication,"build",side_effect=stall):
            job=self.request("export_start",token=preview["token"],**source)["job"]
            try:
                self.assertTrue(ready.wait(10))
                with self.assertRaisesRegex(ValueError,"已有"):
                    self.request("export_start",token=preview["token"],**source)
                with self.assertRaises(ValueError):
                    routes.workflow_groups(dict(action="export_cancel",project="other",job=job))
                self.assertEqual(self.request("export_cancel",job=job)["status"],"cancelling")
            finally:
                release.set()
            self.assertEqual(self.wait(job)["status"],"cancelled")
        self.assertEqual(list((self.root/"分析结果").iterdir()),[])
        self.assertFalse(outputs.history(self.db,self.project)["items"])

    def test_aborted_on_race_or_error(self):
        run=self.begin(recipe("supplement"))
        source=dict(single=run["id"])
        preview=self.request("summary",**source)
        def race(*args):
            wf.handle(self.db,dict(action="pause",project=self.project,run=run["id"],revision=run["revision"]))
            return b"unused"
        with patch.object(publication,"build",side_effect=race):
            with self.assertRaisesRegex(ValueError,"导出期间"):
                self.request("export",token=preview["token"],**source)
        preview=self.request("summary",**source)
        with patch.object(publication,"build",side_effect=OSError("test failure")):
            job=self.request("export_start",token=preview["token"],**source)["job"]
            self.assertEqual(self.wait(job)["status"],"failed")
        self.assertFalse(outputs.history(self.db,self.project)["items"])
        self.assertEqual(list((self.root/"分析结果").iterdir()),[])
