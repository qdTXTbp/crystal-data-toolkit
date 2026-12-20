from hashlib import sha256
from io import BytesIO, StringIO
import csv
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree
from zipfile import ZipFile

from openpyxl import load_workbook
from tablekit import format_uncertainty
from workbench import tables, publication, outputs
from workbench.store import Projects


class Uncertainty(unittest.TestCase):
    def test_synthetic(self):
        cases=json.loads(Path(__file__).with_name("uncertainty_cases.json").read_bytes())
        self.assertEqual(len(cases),10)
        for c in cases:
            with self.subTest(**c):
                self.assertEqual(format_uncertainty(c["v"],c["s"],c["digits"]),c["expected"])

    def test_carry_large_missing(self):
        self.assertEqual(format_uncertainty(1.234,.099,1),"1.2(1)")
        self.assertEqual(format_uncertainty(-.001,.01,1),"0.00(1)")
        self.assertEqual(format_uncertainty(1234,31,1),"1.23(3)e3")
        self.assertEqual(format_uncertainty(1234,31,2),"1234(31)")
        self.assertEqual(format_uncertainty(1.235,.035,1,"plusminus"),"1.24 ± 0.04")
        self.assertEqual(format_uncertainty(3,0),"3 ± 0")
        for bad in [None,"",True,-1,float("inf"),float("nan")]:
            with self.assertRaises(ValueError):
                format_uncertainty(1,bad)


class PaperTables(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.db=Projects(self.folder/"demo.db")
        self.project=self.db.create("demo")["id"]
        self.raw=b"x,y,error\n1,2,0.02"
        self.original=self.db.import_file(self.project,"original.csv","table",self.raw)["id"]
        self.a=self.make("1.23456","0.005")
        self.b=self.make("2.34567","")
        self.params=dict(sources=[self.a["id"],self.b["id"]],title="测点 & 强度",note="合成 <A> 1%",
            labels={self.a["id"]:"样品 A",self.b["id"]:"样品 B"},mode="bracket",digits=1,
            fields=[dict(key="C2 signal (mV)",alias="信号"),dict(key="C1 x (nm)",decimals=2)])

    def make(self,v,e,unit="mV"):
        derived=tables.handle(self.db,dict(action="save",project=self.project,asset=self.original,
            sha256=sha256(self.raw).hexdigest(),header=True,
            columns=[dict(role="X",unit="nm"),dict(role="Y",unit=unit),dict(role="误差",unit=unit)],
            rows=[["x","signal","error"],["420",v,e]]))
        return self.db.calculate(self.project,derived["id"],"sheet_table",{})

    def save(self,**kwargs):
        return self.db.calculate(self.project,self.a["asset"],"paper_table",dict(self.params,**kwargs))

    def test_external_sample_preserves_owner_and_source_version(self):
        from workbench import paper_sources, project_package
        home, original = self.project, self.original
        other = self.db.create("other")["id"]
        self.project = other
        self.original = self.db.import_file(other,"original.csv","table",self.raw)["id"]
        external = self.make("3.67","0.01")
        self.project, self.original = home, original
        rows = paper_sources.catalog(self.db,dict(project=home,result=self.a["id"],query="other"))
        self.assertEqual([r["id"] for r in rows["items"]],[external["id"]])
        options = dict(sources=[self.a["id"],external["id"]],labels={})
        with self.assertRaises((ValueError,LookupError)):
            self.save(**options)
        output = self.save(**options,source_projects={external["id"]:other})
        paper_sources.verify(self.db,output)
        row = output["data"]["paper_table"]["sources"][-1]
        self.assertEqual((row["project"], row["sample"],row["version"]),(other,"other",1))
        with self.db.connect() as conn:
            self.assertIn(other,project_package.scope(conn,home)[0])
            conn.execute("UPDATE results SET data='{}' WHERE id=?",(external["id"],))
        with self.assertRaises(ValueError):
            paper_sources.verify(self.db,output)

    def test_preview_save_export(self):
        from server import routes_desktop as api
        with patch.object(api,"store",return_value=self.db),patch.object(
                api.settings,"data_root",return_value=str(self.folder)):
            preview=api.paper_preview(dict(self.params,project=self.project,asset=self.a["asset"]))
            self.assertEqual(len(self.db.overview(self.project)["results"]),2)
            result=self.save()
            self.assertEqual(preview["rows"],result["data"]["rows"])
            self.assertEqual(preview["headings"],["样品","信号 (mV)","C1 x (nm)"])
            self.assertEqual(preview["rows"][0]["信号 (mV)"],"1.235(5)")
            self.assertEqual(preview["rows"][1]["信号 (mV)"],"2.34567")
            self.assertEqual(preview["rows"][1]["C1 x (nm)"],"420.00")
            self.assertTrue(any("缺少不确定度" in w for w in preview["warnings"]))
            out=api.project_publication(dict(id=[self.project],result=[result["id"]],width=["180"]))
            again=api.project_analyze(dict(project=self.project,asset=self.a["asset"],operation="paper_table",
                                           parent=result["id"]))
        self.assertEqual(again["data"],result["data"])
        self.assertEqual(again["params"]["provenance"]["parent"],result["id"])
        self.assertEqual(self.db.result(self.project,self.a["id"]),self.a)
        self.assertEqual(self.db.asset(self.project,self.original)["content"],self.raw)
        history=outputs.history(self.db,self.project)["items"][0]["results"]
        self.assertEqual({r["result"] for r in history},{result["id"],self.a["id"],self.b["id"]})
        with ZipFile(out["path"]) as bundle:
            manifest=json.loads(bundle.read("manifest.json"))
            for k,value in manifest["sha256"].items():
                self.assertEqual(sha256(bundle.read(k)).hexdigest(),value)
            self.assertEqual([r["result"] for r in manifest["sources"]],self.params["sources"])
            self.assertEqual([r["first"] for r in manifest["sources"]],[1,2])
            for source in manifest["sources"]:
                self.assertEqual(source["ancestors"],[dict(id=self.original,sha256=sha256(self.raw).hexdigest())])
            self.assertIn("合成".encode(),bundle.read("figure.svg"))
            self.assertEqual(json.loads(bundle.read("record.json")),result)
            raw=list(csv.reader(StringIO(bundle.read("source_rows.csv").decode("utf-8-sig"))))
            self.assertEqual(raw[1][1:5],[self.a["id"],"1","1.23456","0.005"])
            self.assertIn(b"1.235(5)",bundle.read("table.csv"))
            self.assertIn(b"1.235(5)",bundle.read("table.tex"))
            self.assertIn(b"\\%",bundle.read("table.tex"))
            self.assertIn(b"&lt;A&gt;",bundle.read("report.html"))
            book=load_workbook(BytesIO(bundle.read("table.xlsx")))
            self.assertEqual(book.active["B2"].value,"1.235(5)")
            self.assertEqual(book["原始数值"]["D2"].value,1.23456)
            self.assertEqual(book["行来源"]["B3"].value,self.b["id"])
            with ZipFile(BytesIO(bundle.read("table.docx"))) as word:
                doc=ElementTree.fromstring(word.read("word/document.xml"))
                self.assertIn("1.235(5)","".join(doc.itertext()))
                self.assertIsNotNone(doc.find(".//{*}tblBorders"))
                self.assertIsNotNone(doc.find(".//{*}tcBorders"))

    def test_reject_mismatch(self):
        other=self.make("1.5","0.03","V")
        negative=self.make("2","-0.3")
        for bad in [dict(sources=[self.a["id"],other["id"]]),dict(sources=[self.a["id"],negative["id"]]),
                    dict(sources=[self.a["id"]]*2),dict(fields=[]),dict(fields=[dict(key="none")]),
                    dict(labels={self.a["id"]:"X",self.b["id"]:"X"})]:
            with self.subTest(**bad),self.assertRaises(ValueError):
                self.save(**bad)
        with self.assertRaises(LookupError):
            self.save(sources=[self.a["id"],"not-in-project"],labels={})

    def test_multi_panel_and_cif(self):
        from workbench import figures
        example=Path(__file__).resolve().parents[2]/"examples"/"silicon-demo.cif"
        asset=self.db.import_file(self.project,"silicon.cif","structure",example.read_bytes())["id"]
        cif=self.db.calculate(self.project,asset,"cell",{})
        cell=self.db.calculate(self.project,asset,"paper_table",dict(sources=[cif["id"]],mode="bracket"))
        self.assertEqual(cell["data"]["paper_table"]["combined"],{})
        self.assertEqual(cell["data"]["paper_table"]["raw_rows"][0][3:],list(cif["data"]["rows"][0].values()))
        plate=dict(project=self.project,width=180,height=180,panels=[
            dict(result=r["id"],x=0,y=i*90,w=180,h=90) for i,r in enumerate([self.save(),cell])])
        with ZipFile(BytesIO(figures.build(self.db,plate,False))) as bundle:
            self.assertIn("A/source_rows.csv",bundle.namelist())
            self.assertIn("B/sources.json",bundle.namelist())
            self.assertIn("合成".encode(),bundle.read("figure.svg"))

    def test_existing_fit(self):
        demo=Path(__file__).resolve().parents[2]/"examples"/"raman-demo.csv"
        asset=self.db.import_file(self.project,"demo.csv","raman",demo.read_bytes())["id"]
        fit=self.db.calculate(self.project,asset,"fit",dict(lo=420,hi=530,max_peaks=1))
        result=self.db.calculate(self.project,asset,"paper_table",dict(sources=[fit["id"]],mode="bracket"))
        paper=result["data"]["paper_table"]
        self.assertEqual(paper["combined"]["center"],"center_err")
        self.assertNotIn("峰位 σ (cm⁻¹)",paper["headings"])
        self.assertIn("峰位 σ (cm⁻¹)",paper["raw_head"])
        self.assertIn("峰位 (cm⁻¹)",paper["headings"])
        with ZipFile(BytesIO(publication.build(result,"demo",dict(docx=False)))) as bundle:
            self.assertNotIn("table.docx",bundle.namelist())
