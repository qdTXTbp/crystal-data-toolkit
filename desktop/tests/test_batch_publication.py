import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from openpyxl import load_workbook
from workbench import batches, publication
from workbench.store import Projects

CASES = json.loads(Path(__file__).with_name("batch_style_cases.json").read_text())


class BatchPublication(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(root.cleanup)
        self.folder = Path(root.name)
        self.db = Projects(self.folder / "samples.db")
        self.project = self.db.create("synthetic")["id"]
        raw = ("x,y\n" + "\n".join(
            f"{x},{max(0,9.87654-abs(x-120))}" for x in range(90,151))).encode()
        self.ids = [self.db.import_file(self.project, f"s{i}.csv", "raman", raw)["id"] for i in range(2)]
        self.source = self.db.calculate(self.project,self.ids[0],"peaks",{})["id"]

    def request(self,action,**args):
        return batches.handle(self.db,dict(action=action,project=self.project,**args))

    def save(self,style):
        return self.request("save",title="test",result=self.source,publication=style)

    def test_rules(self):
        self.assertEqual(len(CASES),8)
        for case in CASES:
            with self.subTest(case=case["id"]):
                if case["valid"]:
                    t = self.save(case["style"])
                    spec = self.request("preview",template=t["id"])["spec"]
                    self.assertEqual(spec["publication"],publication.style(case["style"]))
                else:
                    with self.assertRaisesRegex(ValueError,"版式"):
                        self.save(case["style"])
        self.assertEqual(len(self.request("list")["templates"]),3)

    def test_optional_attachments(self):
        from PIL import Image
        from xml.etree import ElementTree
        record = self.db.result(self.project,self.source)
        style = publication.template_style(dict(tiff=True,eps=True,docx=True,footnote="峰 & <Si>"))
        with ZipFile(io.BytesIO(publication.build(record,"合成",style))) as bundle:
            manifest = json.loads(bundle.read("manifest.json"))
            for name in ("figure.eps","figure.tiff","table.docx"):
                self.assertEqual(hashlib.sha256(bundle.read(name)).hexdigest(),manifest["sha256"][name])
            self.assertTrue(bundle.read("figure.eps").startswith(b"%!PS-Adobe"))
            with Image.open(io.BytesIO(bundle.read("figure.tiff"))) as image:
                image.load()
                self.assertLessEqual(abs(image.width - 85*300/25.4),1)
                self.assertAlmostEqual(image.info["dpi"][0],300)
            with ZipFile(io.BytesIO(bundle.read("table.docx"))) as word:
                xml=ElementTree.fromstring(word.read("word/document.xml"))
                self.assertIsNotNone(xml.find(".//{*}tblHeader"))
                self.assertIn("峰 & <Si>", "".join(xml.itertext()))

    def test_custom_page(self):
        note = "拉曼 & 50% <Si> " + "校准 2θ cm⁻¹ " * 9
        spec = publication.template_style({"width": 103, "footnote":note, "family":"serif"})
        for bad in ({"family":"unknown"}, {"width": 69}, {"width": 85.5}, {"footnote": "a\nb"},
                    {"footnote": True}, {"footnote":"x"*161}):
            with self.assertRaises(ValueError):
                publication.template_style(bad)
        record = self.db.result(self.project,self.source)
        record["params"]["provenance"]["batch"] = {"publication": spec}
        payload = publication.build(record, "synthetic", {})
        with ZipFile(io.BytesIO(payload)) as files:
            self.assertEqual(json.loads(files.read("manifest.json"))["style"],spec)
            self.assertIn(note.strip().encode(), files.read("caption.txt"))
            self.assertIn(b"50% &lt;Si&gt;",files.read("report.html"))
            self.assertIn(rb"\& 50\%",files.read("table.tex"))
            self.assertLessEqual(abs(int.from_bytes(files.read("figure.png")[16:20],"big")-103*300/25.4),1)
            self.assertIn("校准".encode(),files.read("figure.svg"))
        cleared = publication.build(record,"synthetic",{"footnote":""},preview=True)
        annotated = publication.build(record,"synthetic",{},preview=True)
        self.assertGreater(int.from_bytes(annotated[20:24],"big"),int.from_bytes(cleared[20:24],"big"))

    def test_version_and_package(self):
        first = self.save(CASES[0]["style"])
        job = self.request("create",template=first["id"],assets=self.ids)["id"]
        second = self.save(CASES[1]["style"])
        self.assertEqual(second["version"],2)
        self.db = Projects(self.db.path)
        with self.assertRaisesRegex(ValueError,"成功项"):
            batches.export_completed(self.db,self.project,job,self.folder)
        item = self.request("step",job=job)["items"][0]
        result = self.db.result(self.project,item["result"])
        self.assertEqual(result["params"]["provenance"]["batch"]["publication"],CASES[0]["style"])
        self.assertEqual(publication.build(result,"demo",{},True),
                         publication.build(result,"demo",CASES[0]["style"],True))
        from server import routes_desktop as routes
        with patch.object(routes,"store",return_value=self.db), patch.object(routes.settings,"data_root",return_value=self.folder):
            reply = routes.project_batch(dict(action="export",project=self.project,job=job))
        self.assertEqual((reply["exported"],reply["skipped"]),(1,1))
        from workbench import outputs
        checked = outputs.inspect(self.db,self.project,reply["output"],Path(reply["path"]).parent,item["result"])
        self.assertEqual(checked["status"],"verified")
        self.assertTrue(checked["image"])
        with ZipFile(reply["path"]) as outer:
            idx = json.loads(outer.read("batch.json"))
            self.assertEqual(idx["version"],1)
            self.assertEqual(idx["items"][1]["status"],"pending")
            self.assertNotIn("package",idx["items"][1])
            payload = outer.read(idx["items"][0]["package"])
            self.assertEqual(idx["items"][0]["sha256"],hashlib.sha256(payload).hexdigest())
            with ZipFile(io.BytesIO(payload)) as inner:
                self.assertEqual(json.loads(inner.read("manifest.json"))["style"],CASES[0]["style"])
                self.assertIn(b"9.87654",inner.read("table.csv"))
                self.assertIn(b"9.88",inner.read("table.tex"))
                sheet = load_workbook(io.BytesIO(inner.read("table.xlsx"))).active
                self.assertAlmostEqual(sheet["C2"].value,9.87654)
                self.assertEqual(sheet["C2"].number_format,"0.00")
        self.assertEqual(len(self.db.overview(self.project)["results"]),2)
        self.request("step",job=job)
        with patch.object(publication,"build",side_effect=[payload,OSError("disk")]):
            with self.assertRaises(OSError):
                batches.export_completed(self.db,self.project,job,self.folder)
        self.assertEqual(list(self.folder.glob("*.zip")),[])
        self.assertTrue(Path(reply["path"]).is_file())

    def test_cancel_pending(self):
        job = self.request("create",template=self.save({})["id"],assets=self.ids)["id"]
        first = self.request("step",job=job)["items"][0]
        for action in ("cancel", "cancel", "retry", "step"):
            items = self.request(action,job=job)["items"]
            self.assertEqual(items[0],first)
            self.assertEqual(items[1]["status"],"cancelled")
            self.assertIsNone(items[1]["result"])

    def test_forced_exit_before_commit(self):
        import subprocess
        import sys
        job = self.request("create",template=self.save({})["id"],assets=self.ids)["id"]
        first = self.request("step",job=job)["items"][0]
        worker = '''
from contextlib import contextmanager
from pathlib import Path
import os,sys
from workbench import batches
from workbench.store import Projects
def interrupt(sql):
    if sql.startswith("UPDATE analysis_items SET status='done'"):
        os._exit(37)
class Interrupted(Projects):
    @contextmanager
    def connect(self):
        with super().connect() as db:
            db.set_trace_callback(interrupt)
            yield db
batches.handle(Interrupted(Path(sys.argv[1])),dict(action="step",project=sys.argv[2],job=sys.argv[3]))
'''
        desktop = Path(__file__).resolve().parents[1]
        result = subprocess.run([sys.executable,"-B","-c",worker,str(self.db.path.resolve()),self.project,job],
                                cwd=desktop,timeout=30)
        self.assertEqual(result.returncode,37)
        self.db = Projects(self.db.path)
        self.assertEqual(len(self.db.overview(self.project)["results"]),2)
        self.assertEqual(self.request("status",job=job)["items"][1]["status"],"pending")
        items = self.request("step",job=job)["items"]
        self.assertEqual(items[0],first)
        self.assertEqual(items[1]["status"],"done")
        self.assertEqual(len(self.db.overview(self.project)["results"]),3)
        for item in items:
            asset = self.db.asset(self.project,item["asset"])
            self.assertEqual(hashlib.sha256(asset["content"]).hexdigest(),asset["sha256"])

    def test_legacy_defaults(self):
        t = self.save({})
        with self.db.connect() as db:
            spec = json.loads(db.execute("SELECT spec FROM method_templates").fetchone()[0])
            del spec["publication"]
            db.execute("UPDATE method_templates SET spec=?",(json.dumps(spec),))
        self.assertEqual(self.request("preview",template=t["id"])["spec"]["publication"],
                         publication.style({}))

