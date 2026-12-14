from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import csv
import json
import re
import unittest

from PIL import Image
from openpyxl import load_workbook

from workbench.publication import build
from workbench.store import Projects


class PackageChecks(unittest.TestCase):
    def test_dimensions_values_and_identity(self):
        examples=Path(__file__).resolve().parents[2]/"examples"
        with TemporaryDirectory() as folder:
            db=Projects(Path(folder)/"projects.sqlite3")
            project=db.create("石英 & 硅")["id"]
            spectrum=db.import_file(project,"sample.csv","raman",(examples/"raman-demo.csv").read_bytes())["id"]
            crystal=db.import_file(project,"sample.cif","structure",(examples/"silicon-demo.cif").read_bytes())["id"]
            for method in ("fit","peaks","cell","sites","simulate"):
                source=spectrum if method in ("fit","peaks") else crystal
                params={"lo":420,"hi":530,"max_peaks":1} if method=="fit" else {}
                record=db.calculate(project,source,method,params)
                for width,dpi in [(85,300),(180,600)]:
                    with self.subTest(method=method,width=width,dpi=dpi):
                        payload=build(record,"石英 & 硅",{"width":width,"dpi":dpi})
                        z=ZipFile(BytesIO(payload))
                        manifest=json.loads(z.read("manifest.json"))
                        self.assertEqual(manifest["result"],record["id"])
                        for file,expected in manifest["sha256"].items():
                            self.assertEqual(sha256(z.read(file)).hexdigest(),expected)
                        png=Image.open(BytesIO(z.read("figure.png")))
                        self.assertLessEqual(abs(png.width-round(width/25.4*dpi)),1)
                        self.assertAlmostEqual(png.info["dpi"][0],dpi,places=1)
                        svg=float(re.search(rb'width="([0-9.]+)pt"',z.read("figure.svg"))[1])
                        pdf=float(re.search(rb'/MediaBox\s*\[\s*0\s+0\s+([0-9.]+)',z.read("figure.pdf"))[1])
                        for points in (svg,pdf):
                            self.assertLessEqual(abs(points*25.4/72-width),.5)
                        xlsx=load_workbook(BytesIO(z.read("table.xlsx")),read_only=True)
                        values=list(xlsx.active.values)
                        xlsx.close()
                        rows=record["data"]["rows"]
                        self.assertEqual(len(values),len(rows)+1)
                        exported=list(csv.DictReader(z.read("table.csv").decode("utf-8-sig").splitlines()))
                        for index,row in enumerate(rows):
                            for col,(key,value) in enumerate(row.items()):
                                if isinstance(value,(int,float)):
                                    self.assertAlmostEqual(values[index+1][col],value,places=8)
                                    self.assertEqual(float(exported[index][key]),value)
                        self.assertIn(b"booktabs",z.read("table.tex"))
                        self.assertIn(record["id"],z.read("caption.txt").decode())
                        self.assertEqual(json.loads(z.read("record.json")),record)
