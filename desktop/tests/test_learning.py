import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from server import routes_desktop as routes
from workbench import learning,learning_docs,outputs,publication,gemology,archive,tables
from workbench.lessons import LABS
from workbench.store import Projects


class Learning(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.db=Projects(self.root/"lesson.db")
        mock=patch.object(routes,"store",return_value=self.db)
        mock.start()
        self.addCleanup(mock.stop)
        root=patch.object(routes.settings,"data_root",return_value=self.root)
        root.start()
        self.addCleanup(root.stop)

    def act(self,action,key="",**values):
        return routes.learning_center(dict(action=action,lesson=key,**values))

    def test_library(self):
        data=self.act("catalog")
        self.assertEqual(len(data["lessons"]),36)
        self.assertEqual(len(data["chapters"]),39)
        sections={v["key"]:v for v in data["chapters"]}
        self.assertEqual(len(sections),len(data["chapters"]))
        for key,terms in {
            "autoIntake": ("自动识别并预览","钻石磷光.csv","7 条有效","按此定义导入"),
            "referenceDesk": ("数据库与学习","直查 HEAS","alex:SiO2","导入 ZIP","取消收藏"),
            "aiAccess": ("仅查公开资料","crystal_connect","仅发送这次","断开并关闭接入"),
        }.items():
            with self.subTest(chapter=key):
                section=sections[key]
                self.assertTrue(section["entry"])
                self.assertGreaterEqual(len(section["topics"]),5)
                self.assertTrue(all(v["title"] and v["text"] for v in section["topics"]))
                text="\n".join([section["entry"],*(v["text"] for v in section["topics"])])
                for term in terms:
                    self.assertIn(term,text)
        self.assertEqual(self.db.list(),[])
        self.assertEqual(len({v["key"] for v in LABS}),len(LABS))
        for item in data["lessons"]:
            self.assertIn(item["chapter"],[c["key"] for c in data["chapters"]])
            self.assertNotIn("correct",item)
        with patch.object(routes.settings,"data_root",return_value=self.root):
            path=Path(self.act("export")["path"])
            self.assertEqual(path.read_bytes(),learning_docs.html())
            self.assertNotEqual(path,Path(self.act("export")["path"]))
            self.assertEqual(path.read_text(encoding="utf8").count('data-right="1"'),36)
        docs=Path(__file__).resolve().parents[1]/"docs"
        self.assertEqual((docs/"专业使用说明书.md").read_text(encoding="utf8"),learning_docs.markdown())
        self.assertEqual((docs/"工具实操课程.md").read_text(encoding="utf8"),learning_docs.markdown(True))
        self.assertEqual((docs/"说明书与实操课程.html").read_text(encoding="utf8"),learning_docs.html().decode())

    def test_no_credit_without_work(self):
        ctx=self.act("start","twins")
        self.assertFalse(self.act("answer","twins",answer=1)["passed"])
        self.assertFalse(self.act("verify","twins",result=ctx["original"])["ok"])
        p,a=ctx["project"],ctx["asset"]
        wrong=self.db.calculate(p,a,"peaks",dict(baseline="none"))
        self.assertFalse(self.act("verify","twins",result=wrong["id"])["ok"])
        self.act("start","print")
        self.assertFalse(self.act("verify","print",result=ctx["original"])["ok"])
        self.assertEqual(self.act("catalog")["progress"]["twins"]["passed"],0)
        resumed=self.act("start","twins")
        self.assertGreater(resumed["updated"],ctx["updated"])
        self.assertEqual(resumed,{**ctx,"updated":resumed["updated"]})
        self.assertGreater(resumed["updated"],self.act("catalog")["progress"]["print"]["updated"])

    def execute(self,key,method,c):
        p,a,r=c["project"],c["asset"],c["original"]
        original=self.db.result(p,r)
        if key=="diamond_counts":
            return self.db.calculate(p,a,method,{"group":"体色","category":"磷光"})
        if key=="displacements":
            return self.db.calculate(p,a,method,{"center":"Mg1","element":"O","radius":2.4})
        if key=="print":
            path=self.root/"分析结果"/"study.zip"
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(publication.build(original,"test",{}))
            outputs.register(self.db,p,"publication",path,[(r,None)])
            return original
        if key=="protect":
            self.assertFalse(self.act("verify",key,result=r)["ok"])
            with patch.object(routes,"project_path",return_value=self.db.path):
                preview=routes.project_protection(dict(action="preview",project=p))
                self.assertEqual(preview["unavailable"],0)
                exported=routes.project_protection(dict(action="export",project=p,confirmed=True,review=preview["review"]))
                self.copy=routes.project_protection(dict(action="import",path=exported["path"]))["copy"]
            return original
        if key=="plugin":
            item=next(v for v in routes.extensions(dict(action="catalog"))["examples"] if v["id"]=="demo.relative")
            routes.extensions(dict(action="install",digest=item["digest"],source=item["source"]))
            args=dict(id=item["id"],digest=item["digest"])
            routes.extensions(dict(action="set",enabled=True,confirmed=True,**args))
            result=routes.extensions(dict(action="run",project=p,asset=a,**args))
            return self.db.result(p,result["result"])
        if key=="group":
            spec=dict(schema=1,kind="raman",channel=0,nodes=[
                {"op":"quality","from":"source","options":{}},{"op":"peaks","from":"quality","options":{}}])
            flow=routes.workflows(dict(action="save",title="group",spec=spec))
            items=[dict(project=p,asset=v["id"]) for v in self.db.overview(p)["assets"]
                   if v["name"].startswith("窗口对照")]
            g=routes.workflow_groups(dict(action="start",project=p,template=flow["id"],asset=a,items=items))
            for i,row in enumerate(g["items"]):
                for _ in range(2):
                    row=routes.workflow_groups(dict(action="step",project=p,group=g["id"],
                                  run=row["run"],revision=row["revision"]))
                if not i:
                    primary=row["results"]["peaks"]
            return self.db.result(p,primary)
        if key in ("flow","report","assist"):
            spec=dict(schema=1,kind="raman",channel=0,nodes=[
                {"op":op,"from":parent,"options":opts} for op,parent,opts in [
                    ("quality","source",{}),("preprocess","quality",{"baseline":"linear"}),
                    ("peaks","preprocess",{})]])
            if key=="assist":
                spec=routes.assistant(dict(action="draft",project=p,asset=a,query="线性扣底，寻峰阈值 9%，峰距 12"))["spec"]
            if key=="report":
                spec.update(schema=2,output=[
                    {"op":"layout","from":"peaks","options":{}},
                    {"op":"report","from":"layout","options":{"kind":"experiment"}},
                    {"op":"export","from":"report","options":{"formats":["html","pdf"]}}])
            flow=routes.workflows(dict(action="save",title="training"+key,spec=spec))
            run=routes.workflows(dict(action="start",project=p,asset=a,template=flow["id"]))
            for _ in range(3):
                run=routes.workflows(dict(action="step",project=p,run=run["id"],revision=run["revision"]))
            if key=="report":
                self.assertFalse(self.act("verify",key,result=run["state"]["done"]["peaks"]["id"])["ok"])
                summary=routes.workflow_groups(dict(action="summary",project=p,single=run["id"]))
                routes.workflow_groups(dict(action="export",token=summary["token"],project=p,single=run["id"]))
            return self.db.result(p,run["state"]["done"]["peaks"]["id"])
        if key=="paired":
            items=[dict(id=v["id"]) for v in self.db.overview(p)["assets"] if v["name"].startswith("联合")]
            return self.db.calculate(p,a,method,dict(mode="treatment",items=items))
        if key=="quantitation":
            samples = []
            for asset, (role, ref) in zip(c["quantitation_assets"], [
                    ("blank", None), ("standard", 1), ("standard", 3), ("standard", 6),
                    ("qc", 4), ("unknown", None)]):
                samples.append(dict(asset=asset, role=role, **({"concentration": ref} if ref else {})))
            return self.db.calculate(p, a, method, dict(analyte="X", unit="mg/L", signal="counts",
                feature="height", baseline="linear", lo=460, hi=468, channel=0, tolerance_pct=10,
                confirmed=True, samples=samples))
        if key=="methods":
            refs=[dict(id=v["id"],version=v["params"]["provenance"]["version"],
                       output_sha256=v["params"]["provenance"]["output_sha256"])
                  for v in self.db.overview(p)["results"] if v["asset"]==a and v["operation"]=="preprocess"]
            self.assertEqual(len(refs),2)
            return self.db.calculate(p,a,method,dict(mode="methods",channel=0,display="shape",versions=refs))
        if key=="jasco_beams":
            from workbench import beam_records, jasco_lab, practice_files
            for (name, raw), key_id in zip(jasco_lab.spectra(), c["jasco_assets"], strict=True):
                self.assertEqual(self.db.asset(p,key_id)["content"],raw)
                self.assertEqual((practice_files.source_root()/name).read_bytes(),raw)
            options=dict(mode="fraction",channel=0,reference=dict(asset=c["jasco_assets"][1],channel=0),
                         confirmed=True,align="exact")
            body=dict(project=p,asset=a,options=options)
            for mode in ("absorbance", "fraction"):
                options["mode"]=mode
                stamp=beam_records.handle(self.db,dict(body,action="preview"))["review_sha256"]
                record=beam_records.handle(self.db,dict(body,action="save",review_sha256=stamp))
                if mode=="absorbance":
                    self.assertFalse(self.act("verify",key,result=record["id"])["ok"])
            return record
        if key=="series_flow":
            self.assertEqual(c["spec"]["kind"],"ir")
            asset=self.db.asset(p,a)
            self.assertEqual(json.loads(asset["metadata"])["opus"]["original_name"],"OPUS-间隔采集.0")
            self.assertEqual(asset["mapping"],{"opus_block":"b1","opus_indices":[3,0]})
            self.assertFalse(self.act("verify",key,result=r)["ok"])
            flow=routes.workflows(dict(action="save",project=p,title="间隔采集",spec=c["spec"]))
            run=routes.workflows(dict(action="start",project=p,asset=a,template=flow["id"]))
            def advance(action="step",**options):
                return routes.workflows(dict(action=action,project=p,run=run["id"],
                                             revision=run["revision"],**options))
            run=advance()
            if run["state"]["done"]["quality"]["warnings"]:
                run=advance("review")
            run=advance()
            self.assertNotIn("series_trend",run["state"]["done"])
            pending=run["state"]["trend_review"]
            self.assertEqual((pending["total"],pending["valid"]),(6,6))
            preview=advance("trend_preview")
            rows=preview["rows"]
            self.assertEqual([row["run"] for row in rows],[1,2,3,6,7,8])
            self.assertEqual([row["coordinate"] for row in rows],[3,7,11,23,27,31])
            self.assertEqual([row["segment"] for row in rows],[1,1,1,2,2,2])
            self.assertEqual(rows[3]["channel"],1)
            self.assertAlmostEqual(rows[-1]["ref_area"]/rows[-2]["ref_area"],.5,places=5)
            self.assertAlmostEqual(rows[-1]["area_ratio"],28.8,places=4)
            with self.assertRaisesRegex(ValueError,"确认"):
                advance(trend_confirmation="wrong")
            run=advance(trend_confirmation=preview["token"])
            self.assertNotIn("trend_review",run["state"])
            saved=self.db.result(p,run["state"]["done"]["series_trend"]["id"])
            self.assertEqual(saved["data"]["rows"],rows)
            self.assertEqual(saved["params"]["provenance"]["workflow"]["run"],run["id"])
            return saved
        if key=="review_fit":
            flow=routes.workflows(dict(action="save",project=p,title="双峰复核",spec=c["spec"]))
            run=routes.workflows(dict(action="start",project=p,asset=a,template=flow["id"]))
            def step(**options):
                return routes.workflows(dict(action="step",project=p,run=run["id"],
                                             revision=run["revision"],**options))
            for _ in range(4):
                run=step()
            review=run["state"]["peak_review"]
            self.assertEqual(len(review["rows"]),2)
            run=step(peak_selection=dict(token=review["token"],ids=[v["peak_id"] for v in review["rows"]]))
            return self.db.result(p,run["state"]["done"]["fit"]["id"])
        if key=="identifier":
            d=tables.handle(self.db,dict(project=p,asset=a))
            self.assertEqual([row[0] for row in d["rows"][1:]],["0032","32","0007"])
            for row in d["rows"][1:]:
                row[0]="S-"+row[0]
            a=tables.handle(self.db,dict(project=p,asset=a,action="save",sha256=d["sha256"],
                    rows=d["rows"],header=True,columns=[{"role":"标签"},{"role":"Y"}]))["id"]
        if key=="worksheet":
            d=tables.handle(self.db,dict(project=p,asset=a))
            d["rows"][1][1]="12"
            a=tables.handle(self.db,dict(project=p,asset=a,action="save",sha256=d["sha256"],
                    rows=d["rows"],header=True,columns=[{"role":"X"},{"role":"Y"}]))["id"]
        if key=="fieldbook":
            blob=gemology.snapshot({"测点":"P1","测次":"4","相对密度":2.65,"密度测法":"合成练习"})
            a=self.db.import_file(p,"fieldbook.json","gem",blob)["id"]
        if key=="replay":
            method="peaks"
        if key=="spread":
            a=original["params"]["items"][-1]["id"]
        opts={
            "twins":dict(baseline="linear",threshold=7),
            "paper":dict(title="合成拉曼特征峰",sources=[r]),
            "smooth":dict(smooth="sg",window=7),
            "fit":dict(shape="gaussian",background="linear",lo=400,hi=660,max_peaks=2),
            "map":dict(technique="raman",unit="counts",metric="height",layout="long",header=True,
                       columns=[1,2,3,4],lo=460,hi=468,mode="heatmap",space="μm"),
            "plane":dict(hkl=[1,1,1],uvw=[1,-1,0],wavelength=1.5406),
            "orbit":dict(direction="001",camera=dict(yaw=90)),
            "neighbors":dict(hkl=[0,0,1],selected=[1],radius=2.6,element="Si"),
            "residual":dict(grid="measured",background="none",scale_mode="least_squares"),
            "ticks":dict(instrument=dict(name="demo",wavelength=1.5406,zero=.08,fwhm=.12,eta=.5),
                         phases=[dict(project=p,id=original["asset"])]),
            "neutral":dict(illuminant="D65",observer="2",unit="percent",path_mm=1,range="full",confirmed=True),
            "optical":dict(auto=True,threshold=5,distance=20,baseline="linear"),
            "micrometer":dict(confirmed=True,photo_sha256=original["data"].get("photo_sha256"),
                  calibration=dict(length=100,unit="μm",source="合成图内标尺",points=[[100,340],[300,340]]),
                  items=[dict(kind="length",points=[[150,130],[390,130]])]),
            "width":dict(mode="column",instrument="Demo",standard="S1",shape="gaussian",unit="deg",
                         k=.9,wavelength=1.5406,confirmed=True),
            "spread":dict(items=list(reversed(original["params"].get("items",[]))),field="相对密度",group="all")
        }
        return routes.project_analyze(dict(project=p,asset=a,operation=method,options=opts.get(key,{}),
                parent=r if key in ("replay","baseline","residual","micrometer","optical") else None))

    def test_new_practice_requires_matching_saved_work(self):
        for key in ("identifier","methods","review_fit","diamond_counts","displacements"):
            with self.subTest(lesson=key):
                c=self.act("start",key)
                self.assertFalse(self.act("verify",key,result=c["original"])["ok"])
                self.assertFalse(self.act("answer",key,answer=learning.BY_KEY[key]["correct"])["passed"])
                record=self.execute(key,learning.BY_KEY[key]["method"],c)
                self.assertTrue(self.act("verify",key,result=record["id"])["ok"])
                self.assertEqual(self.act("start",key)["original"],c["original"])

    def test_orbit_requires_saved_rotation(self):
        ctx=self.act("start","orbit")
        view=self.db.calculate(ctx["project"],ctx["asset"],"crystal_view",dict(camera=dict(pitch=90)))
        self.assertFalse(self.act("verify","orbit",result=view["id"])["ok"])

    def test_course_and_restore(self):
        for lab in LABS:
            key=lab["key"]
            with self.subTest(lesson=key):
                context=self.act("start",key)
                result=self.execute(key,lab["method"],context)
                reply=self.act("verify",key,result=result["id"],copy=getattr(self,"copy",None))
                self.assertTrue(reply["ok"],str(result["data"].get("summary"))+" "+str(result["data"].get("warnings")))
                self.assertFalse(self.act("answer",key,answer=(lab["correct"]+1)%3)["passed"])
                self.assertTrue(self.act("answer",key,answer=lab["correct"])["passed"])
                self.assertEqual(self.act("start",key)["result"],result["id"])
        self.assertEqual(len(self.db.list()),3)
        b=Path(archive.backup(self.db,self.root)["path"])
        copy=Projects(Path(archive.restore(b,self.root)["path"])/"项目"/"projects.sqlite3")
        self.assertEqual(learning.index(copy)["progress"],self.act("catalog")["progress"])
