"""Offline report projection of archived CIE results, independent of workflow execution."""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from workbench import colorimetry, figures, publication, report_nodes
from workbench import workflow_groups as groups, workflow_reports as reports
from workbench.store import Projects


class ColourReports(TestCase):
    def setUp(self):
        folder=self.enterContext(TemporaryDirectory(dir=Path(__file__).parent))
        self.db=Projects(Path(folder)/"test.db")
        self.project=self.db.create("透射测试")["id"]
        options=dict(unit="percent",illuminant="D50",observer="10",range="visible")
        self.nodes=[dict(op="quality", **{"from":"source"},options={}),
                    dict(op="colorimetry", **{"from":"quality"},options=options)]
        flow=dict(id="flow",version=1,title="合成紫外可见谱",
                  spec=dict(kind="uvvis",channel=0,nodes=self.nodes,schema=1))
        self.group=dict(id="group",project=self.project,flow=flow,items=[])
        self.records=[]
        for i,(path,value) in enumerate(((1.5,0),(3.5,50)),1):
            raw=("nm,%T\n"+"".join(f"{n},{value}\n" for n in range(380,781))).encode()
            item=self.db.import_file(self.project,f"{i}.csv","uvvis",raw,
                                     conditions=dict(path_mm=path,intensity_unit="%T"))
            result=self.db.calculate(self.project,item["id"],"colorimetry",
                                     dict(options,path_mm=path,confirmed=True))
            self.records.append(result)
            self.group["items"].append(dict(project=self.project,sample="透射测试",name=f"{i}.csv",point=i,
                run=str(i),status="done",channel="%T",unit="%T",conditions="",axis="波长 (nm)",
                warnings=result["data"]["warnings"],sha256=sha256(raw).hexdigest()))
        self.enterContext(patch.object(groups,"result_for",side_effect=lambda store,g,item,op:
                                       self.records[item["point"]-1]))

    def test_conditions_full_precision_and_undefined_xy(self):
        cfg=report_nodes.config(self.group,dict(operation="colorimetry",kind="comparison"))
        with patch.object(colorimetry,"calculate",side_effect=AssertionError("unexpected recomputation")):
            summary=groups.summarize(self.db,self.group,cfg)
        self.assertEqual([summary[k] for k in ("n","mean","sd","measure")],[0,None,None,None])
        a,b=summary["rows"]
        self.assertEqual((a["光程 (mm)"],b["光程 (mm)"]),(1.5,3.5))
        self.assertEqual((a["Y"],a["x"],a["y"],a["L*"]),(0,None,None,0))
        self.assertAlmostEqual(b["Y"],50)
        self.assertAlmostEqual(b["Yn"],100)
        for k in ("X","Y","Z","x","y","L*","a*","b*"):
            self.assertEqual(b[k],self.records[1]["data"]["rows"][0][k])
        self.assertIn("色度坐标无定义",a["复核提示"])
        self.assertIn("勿与全波段结果混用",b["复核提示"])
        images={i:reports.image(publication.build(r,"合成",{},preview=True))
                for i,r in enumerate(self.records,1)}
        model=reports.compose(self.group,cfg,summary)
        html=reports.render(model,"html",images).decode()
        for text in ("D50","10°","380–780","截断估算","%T（0–100）","CIELAB","参比白",
                     "1.5 mm","3.5 mm","cie-integration.csv",a["原件 SHA-256"],b["结果 SHA-256"],
                     self.records[0]["params"]["references"][0]["doi"]):
            self.assertIn(text,html)
        self.assertNotIn("样本标准差",html)
        self.assertIn("<td>—</td><td>—</td>",html)
        with ZipFile(BytesIO(reports.render(model,"docx",images))) as doc:
            self.assertIn("截断估算",doc.read("word/document.xml").decode())
        self.assertTrue(reports.render(model,"pdf",images).startswith(b"%PDF"))
        self.assertIn("CIELAB",reports.render(model,"tex",images).decode())

    def test_cie_plate_uses_dedicated_chart_and_integration_attachments(self):
        plate=dict(width=200,height=170,panels=[
            dict(item=i+1,op="colorimetry",x=i*100,y=0,w=100,h=150) for i in range(2)])
        for switch in (dict(linked={"x":None}),dict(linked={"y":[0,1]}),dict(shared=True)):
            with self.assertRaisesRegex(ValueError,"色度"):
                report_nodes.layout_style(dict(plate=dict(plate,**switch)),self.nodes)
        checked=report_nodes.layout_style(dict(plate=plate),self.nodes)["plate"]
        cfg,records,titles,sources=groups.resolve_plate(self.db,self.group,checked,None)
        self.assertEqual(sources[1]["colorimetry"]["光程 (mm)"],3.5)
        self.assertNotIn("series",records[0]["data"])
        with ZipFile(BytesIO(figures.package(cfg,records,self.project,titles,False))) as z:
            self.assertIn("figure.svg",z.namelist())
            for i,key in enumerate(("A","B")):
                params=json.loads(z.read(key+"/cie-conditions.json"))
                self.assertEqual(params,self.records[i]["params"])
                self.assertEqual(len(z.read(key+"/cie-integration.csv").splitlines()),402)
                self.assertIn("CC BY-SA",z.read(key+"/cie-references.md").decode())
                self.assertIn("截断估算",z.read("caption.txt").decode())

    def test_no_statistics_or_mismatched_archive(self):
        for option in (dict(confirmed=True),dict(group_by="all"),dict(window=[380,780])):
            with self.assertRaises(ValueError):
                report_nodes.config(self.group,dict(operation="colorimetry",**option))
        for options in (dict(confirmed=False),dict(range="full"),dict(observer="2"),
                        dict(illuminant="A"),dict(references=[])):
            r=deepcopy(self.records[0])
            r["params"].update(options)
            with self.assertRaisesRegex(ValueError,"复核归档"):
                reports.effective_method(r)
