import json
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from server import routes_desktop as routes
from workbench import archive, batch_summary, gemology, outputs, tutorial, workflows as wf
from workbench.store import Projects
from test_workflows import node, spec


class GroupTests(TestCase):
    def setUp(self):
        temp=TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.db=Projects(self.root/"data.db")
        self.p=self.db.create("A & <b>")["id"]
        self.q=self.db.create("B")["id"]
        self.a=self.curve(self.p)
        self.b=self.curve(self.q,center=11)
        self.flow=wf.handle(self.db,dict(action="save",title="R",spec=spec("raman",node("peaks",distance=1))))
        for patcher in [patch.object(routes,"store",side_effect=lambda:self.db),
                        patch.object(routes.settings,"data_root",return_value=self.root)]:
            patcher.start()
            self.addCleanup(patcher.stop)

    def curve(self,project,center=10,name="same.csv",header="x,y",unit="a.u.",size=41):
        raw=(header+"\n"+"".join(f"{x/2},{1+max(0,8-2*abs(x/2-center))}\n" for x in range(size))).encode()
        return self.db.import_file(project,name,"raman",raw,conditions={"intensity_unit":unit,"temperature_c":0,"laser_nm":532})["id"]

    def act(self,action,g=None,row=None,**opts):
        body=dict(project=self.p,action=action,template=self.flow["id"],asset=self.a)
        if g:
            body["group"]=g["id"]
        if row:
            body.update(run=row["run"],revision=row["revision"])
        return routes.workflow_groups({**body,**opts})

    def begin(self,b=None):
        return self.act("start",items=[dict(project=self.p,asset=self.a),dict(project=self.q,asset=b or self.b)])

    def finish(self,g):
        for row in g["items"]:
            for _ in range(5):
                if row["status"]!="pending":
                    break
                row=self.act("step",g,row)
        return self.act("status",g)

    def restored(self):
        backup=Path(archive.backup(self.db,self.root)["path"])
        self.db=Projects(Path(archive.restore(backup,self.root)["path"])/"项目"/"projects.sqlite3")

    def test_cross_project_plate(self):
        plate=dict(width=180,height=90,linked={"x":None},panels=[
            dict(item=2,op="peaks",x=0,y=0,w=90,h=90),dict(item=1,op="peaks",x=90,y=0,w=90,h=90)])
        opts=dict(operation="peaks",style=dict(plate=plate),kind="supplement")
        g=self.begin()
        with self.assertRaisesRegex(ValueError,"第 2 项"):
            self.act("summary",g,**opts)
        g=self.finish(g)
        preview=self.act("summary",g,**opts)
        plate["panels"][0]["h"]=88
        with self.assertRaisesRegex(ValueError,"重新预览"):
            self.act("export",g,token=preview["token"],**opts)
        plate["panels"][0]["h"]=90
        exported=self.act("export",g,token=preview["token"],**opts)
        with ZipFile(exported["path"]) as z:
            info=json.loads(z.read("workflow.json"))["plate"]
            self.assertEqual([v["project"] for v in info["sources"]],[self.q,self.p])
            self.assertIn("x",info["ranges"])
            self.assertEqual(info["ranges"],preview["plate_ranges"])
            self.assertEqual(info["ranges"]["x"]["full"],info["ranges"]["x"]["view"])
            self.assertEqual(info["caption"],preview["plate_caption"])
            self.assertIn("共享 X 轴",info["caption"])
            self.assertEqual(z.read("report.html").count(b"<figure>"),1)
            with ZipFile(BytesIO(z.read("0000.zip"))) as nested:
                self.assertEqual(json.loads(nested.read("A/record.json"))["id"],g["items"][1]["results"]["peaks"])
        self.assertEqual(len(outputs.history(self.db,self.p)["items"][0]["results"]),1)

    def test_shared_sheet_view_in_caption_not_source_method(self):
        from workbench import tables
        def sheet(project):
            raw=self.db.import_file(project,"input.csv","table",b"x,y,z\n1,2,30")["id"]
            key=dict(project=project,asset=raw)
            limits=dict(x=[1,4],y=[1,6],y2=[20,50])
            columns=[dict(role="X",unit="nm",quantity="波长",axes=dict(xLog=True),limits=limits),
                     dict(role="Y",unit="mV",quantity="电压"),dict(role="右Y",unit="K")]
            return tables.handle(self.db,dict(**key,action="save",sha256=tables.handle(self.db,key)["sha256"],
                columns=columns,header=True,rows=[["x","y","z"],["1","2","30"],["2","3","32"],
                                                ["3","4","36"],["4","5","40"]]))["id"]
        self.a,self.b=sheet(self.p),sheet(self.q)
        self.flow=wf.handle(self.db,dict(action="save",title="共轴",spec=spec("table",node("sheet_plot"))))
        group=self.finish(self.begin())
        plate=dict(width=210,height=120,linked=dict(x=[2,3],y=[2,5]),panels=[
            dict(item=i+1,op="sheet_plot",x=105*i,y=0,w=105,h=120) for i in range(2)])
        opts=dict(operation="sheet_plot",kind="experiment",style=dict(plate=plate))
        preview=self.act("summary",group,**opts)
        caption=preview["plate_caption"]
        self.assertIn("共享 X 轴 [2, 3]（波长，nm，对数轴）",caption)
        self.assertIn("共享左 Y 轴 [2, 5]（电压，mV）",caption)
        self.assertNotIn("[1, 4]",caption)
        self.assertIn("x [1, 4]",preview["rows"][0]["实际参数"])
        self.assertNotIn("x [1, 4]",preview["plate"][0]["method"])
        self.assertIn("y2 [20, 50]",preview["plate"][0]["method"])
        exported=self.act("export",group,token=preview["token"],**opts)
        with ZipFile(exported["path"]) as z:
            info=json.loads(z.read("workflow.json"))
            self.assertEqual(info["plate"]["ranges"],preview["plate_ranges"])
            self.assertEqual(info["items"][0]["plot_limits"]["x"],[1,4])
            self.assertIn("<figcaption>"+caption+"</figcaption>",z.read("report.html").decode())
            with ZipFile(BytesIO(z.read("0000.zip"))) as nested:
                self.assertEqual(json.loads(nested.read("layout.json"))["ranges"],preview["plate_ranges"])
                self.assertEqual(json.loads(nested.read("A/record.json"))["data"]["plot_limits"]["x"],[1,4])
            with ZipFile(BytesIO(z.read("0001.zip"))) as solo:
                self.assertIn("X [1, 4]",solo.read("caption.txt").decode())

    def test_windows(self):
        tests=json.loads(Path(__file__).with_name("workflow_windows.json").read_text())
        self.assertEqual(len(tests),9)
        for v in tests:
            for op,key in (("peaks","x"),("fit","center")):
                row={}
                lo,hi=v["range"]
                result=dict(operation=op,params=dict(lo=lo,hi=hi),
                            data=dict(metrics=dict(RMSE=.1),series=[{"x":[lo,hi]}],
                                      rows=[{key:p} for p in v["peaks"]]))
                value=batch_summary.peak_window(row,dict(review=v["flag"]),result,[10,12])
                self.assertEqual(row["统计"],dict(include="计入",partial="未覆盖全窗",absent="未检出",
                                                  ambiguous="多峰歧义",review="待复核")[v["expected"]])
                self.assertEqual(value is not None,v["expected"]=="include")

    def test_compatible(self):
        wrong=self.curve(self.q,name="bad.csv",unit="counts")
        different=self.curve(self.q,name="header.csv",header="x,z")
        missing=self.curve(self.q,name="unknown.csv",unit=None)
        training=tutorial.create(self.db,"raman")
        practice=self.curve(training["project"])
        by_id={v["asset"]:v["reason"] for v in self.act("catalog")["items"]}
        self.assertNotIn(practice,by_id)
        with self.assertRaisesRegex(ValueError,"教学"):
            self.act("start",items=[dict(project=self.p,asset=self.a),
                                    dict(project=training["project"],asset=practice)])
        self.assertEqual(by_id[self.b],"")
        for asset in (wrong,different,missing):
            self.assertTrue(by_id[asset])
            with self.assertRaises(ValueError):
                self.begin(asset)
        self.assertEqual(self.act("list")["groups"],[])
        with self.db.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0],0)
        with self.assertRaises(ValueError):
            self.begin(self.a)
        g=self.begin()
        with self.assertRaises(ValueError):
            self.act("status",g,project=self.q)
        with self.assertRaises(ValueError):
            self.act("step",g,self.begin()["items"][0])
        with self.assertRaises(ValueError):
            wf.handle(self.db,dict(action="step",project=self.p,run=g["items"][0]["run"],revision=1))
        self.assertFalse(wf.handle(self.db,dict(action="list",project=self.q))["runs"])

    def test_derived_table_to_paper_and_grid_report(self):
        from workbench import tables
        def derived(project,unit):
            raw=self.db.import_file(project,"input.csv","table",b"x,y,z,u\\n1,1,1,1")["id"]
            key=dict(project=project,asset=raw)
            columns=[dict(role="X",unit="nm"),dict(role="Y",unit=unit),dict(role="Z"),
                     dict(role="误差")]
            # Z uncertainty belongs to the grid measurement.
            columns[2]["uncertainty"]=dict(mode="bracket",digits=2)
            return tables.handle(self.db,dict(**key,action="save",sha256=tables.handle(self.db,key)["sha256"],
                header=True,columns=columns,rows=[["x","y","z","u"],["1","1","1.2345",".012"],
                ["1","2","2",".1"],["2","1","3",".1"],["2","2","4",".1"]]))["id"]
        self.a=derived(self.p,"mm")
        self.b=derived(self.q,"mm")
        bad=derived(self.q,"cm")
        graph=spec("table",node("sheet_table"),node("paper_table","sheet_table",mode="sheet"),
                   node("sheet_grid",mode="contour",palette="cividis",xReverse=True))
        plate=dict(width=180,height=215,panels=[
            dict(item=1,op="sheet_grid",x=0,y=0,w=165,h=138),
            dict(item=2,op="paper_table",x=0,y=140,w=180,h=75)])
        graph.update(schema=2,output=[node("layout","paper_table",width=170,dpi=300,plate=plate),
            node("report","layout",kind="supplement"),node("export","report",formats=["html"])])
        self.flow=wf.handle(self.db,dict(action="save",title="sheet output",spec=graph))
        with self.assertRaisesRegex(ValueError,"列角色"):
            self.begin(bad)
        g=self.finish(self.begin())
        for item in g["items"]:
            self.assertEqual(item["status"],"done",item.get("error"))
            ids=item["results"]
            paper=self.db.result(item["project"],ids["paper_table"])
            self.assertEqual(paper["params"]["sources"],[ids["sheet_table"]])
            self.assertEqual(paper["params"]["provenance"]["parent"],ids["sheet_table"])
            grid=self.db.result(item["project"],ids["sheet_grid"])
            self.assertEqual(grid["data"]["grid_plot"]["palette"],"cividis")
        report=self.act("summary",g)
        self.assertEqual(report["n"],0)
        result=self.act("export",g,token=report["token"])
        with ZipFile(result["path"]) as package:
            self.assertIn(b"1.235(12)",package.read("report.html"))
            with ZipFile(BytesIO(package.read("0000.zip"))) as nested:
                self.assertTrue(json.loads(nested.read("A/record.json"))["data"]["axes"]["xReverse"])
                self.assertIn(b"1.235(12)",nested.read("B/table.csv"))
            for i in (1,2):
                with ZipFile(BytesIO(package.read(f"{i:04d}.zip"))) as z:
                    self.assertIn(b"1.235(12)",z.read("table.csv"))
                    self.assertIn(b"1.2345",z.read("source_rows.csv"))
        self.restored()
        self.assertEqual(self.act("status",g)["items"][0]["status"],"done")

        self.flow=wf.handle(self.db,dict(action="save",title="grid",
            spec=spec("table",node("sheet_grid",mode="contour",xReverse=True))))
        g=self.finish(self.begin())
        preview=self.act("summary",g,operation="sheet_grid")
        grid_export=self.act("export",g,operation="sheet_grid",token=preview["token"])
        with ZipFile(grid_export["path"]) as package:
            with ZipFile(BytesIO(package.read("0001.zip"))) as nested:
                self.assertTrue(json.loads(nested.read("manifest.json"))["style"]["reverse"])

    def test_report_export(self):
        g=self.finish(self.begin())
        self.assertEqual([r["status"] for r in g["items"]],["done","done"])
        options=dict(operation="peaks",window=[8,12])
        self.assertEqual(self.act("summary",g,**options)["n"],0)
        options.update(confirmed=True,style=dict(width=90,mono=True))
        report=self.act("summary",g,**options)
        self.assertEqual(report["n"],2,report["rows"])
        self.assertIn("温度 °C 0",report["rows"][0]["实验条件"])
        self.assertIn("激发波长 nm 532",report["rows"][1]["实验条件"])
        self.assertAlmostEqual(report["mean"],10.5,places=4)
        self.assertAlmostEqual(report["sd"],2**-.5,places=4)
        with self.assertRaisesRegex(ValueError,"重新预览"):
            self.act("export",g,token=report["token"],**{**options,"style":dict(width=88)})
        result=self.act("export",g,token=report["token"],**options)
        self.assertEqual(result["exported"],2)
        with ZipFile(result["path"]) as z:
            info=json.loads(z.read("workflow.json"))
            self.assertEqual(info["summary_sha256"],sha256(z.read("batch-summary.csv")).hexdigest())
            self.assertIn("A &amp; &lt;b&gt;",z.read("report.html").decode())
            self.assertEqual(info["settings"]["style"]["width"],90)
            for i,item in enumerate(info["items"]):
                payload=z.read(item["package"])
                self.assertEqual(sha256(payload).hexdigest(),item["package_sha256"])
                with ZipFile(BytesIO(payload)) as nested:
                    record=json.loads(nested.read("record.json"))
                    self.assertEqual(record["asset"],[self.a,self.b][i])
                    self.assertEqual(record["id"],item["results"]["peaks"])
        self.assertEqual(len(outputs.history(self.db,self.p)["items"][0]["results"]),1)
        self.assertFalse(outputs.history(self.db,self.q)["items"])
        self.assertEqual(outputs.inspect(self.db,self.p,result["output"],Path(result["path"]).parent,
                                         g["items"][0]["results"]["peaks"])["status"],"verified")
        self.restored()
        self.assertEqual(self.act("status",g),g)
        with self.db.connect() as db:
            db.execute("UPDATE results SET data='{}' WHERE id=?",(g["items"][1]["results"]["peaks"],))
        with self.assertRaisesRegex(ValueError,"校验"):
            self.act("summary",g,**options)

    def test_cancel_resume_atomic_and_restorable(self):
        def members(g):
            return [dict(run=r["run"],revision=r["revision"]) for r in g["items"]]
        g=self.begin()
        item=self.act("step",g,g["items"][0])
        self.act("step",g,item)
        current=self.act("status",g)
        self.assertFalse(current["cancelled"])
        bad=members(current)
        bad[-1]["revision"]+=1
        for changed in (members(g),bad,bad[:1],members(current)[::-1]):
            with self.assertRaises(ValueError):
                self.act("cancel",g,members=changed)
            self.assertEqual(self.act("status",g),current)
        cancelled=self.act("cancel",g,members=members(current))
        self.assertTrue(cancelled["cancelled"])
        self.assertEqual(cancelled["items"][0]["results"],current["items"][0]["results"])
        for action in ("step","retry","review","replace"):
            with self.assertRaisesRegex(ValueError,"已取消"):
                self.act(action,g,cancelled["items"][1])
        self.restored()
        self.assertEqual(self.act("status",g),cancelled)
        resumed=self.act("resume",g,members=members(cancelled))
        self.assertFalse(resumed["cancelled"])
        with self.assertRaisesRegex(ValueError,"变化"):
            self.act("step",g,current["items"][1])
        finished=self.finish(resumed)
        self.assertEqual(finished["items"][0]["results"],current["items"][0]["results"])
        self.assertEqual([r["status"] for r in finished["items"]],["done","done"])
        with self.assertRaisesRegex(ValueError,"已完成"):
            self.act("cancel",g,members=members(finished))

    def test_review_and_stale(self):
        flat=self.db.import_file(self.q,"flat.csv","raman",
                ("x,y\n"+"".join(f"{i},1\n" for i in range(40))).encode(),
                conditions=dict(intensity_unit="a.u."))["id"]
        g=self.finish(self.begin(flat))
        a,b=g["items"]
        self.assertEqual([a["status"],b["status"]],["done","review"])
        with self.assertRaisesRegex(ValueError,"复核"):
            self.act("step",g,b)
        summary=self.act("summary",g,operation="peaks")
        self.assertEqual(summary["completed"],1)
        reviewed=self.act("review",g,b)
        with self.assertRaisesRegex(ValueError,"变化"):
            self.act("step",g,b)
        self.assertEqual(self.act("step",g,reviewed)["status"],"done")
        with self.assertRaisesRegex(ValueError,"重新预览"):
            self.act("export",g,operation="peaks",token=summary["token"])

    def test_retry_and_replace(self):
        self.flow=wf.handle(self.db,dict(action="save",title="smooth",
                            spec=spec("raman",node("preprocess",smooth="mean",window=31))))
        short=self.curve(self.q,center=4,name="short.csv",size=19)
        g=self.finish(self.begin(short))
        good,bad=g["items"]
        if bad["status"]=="review":
            self.assertTrue(bad["warnings"])
            bad=self.act("step",g,self.act("review",g,bad))
        self.assertEqual(good["status"],"done")
        self.assertEqual(bad["status"],"failed")
        with self.assertRaisesRegex(ValueError,"失败"):
            self.act("retry",g,good)
        with self.assertRaisesRegex(ValueError,"失败"):
            self.act("step",g,bad)
        bad=self.act("retry",g,bad)
        self.assertEqual(bad["status"],"failed")
        self.assertEqual(self.act("alternatives",g,bad)["items"][0]["asset"],self.b)
        with self.assertRaises(ValueError):
            self.act("replace",g,bad,asset=self.a)
        g=self.act("replace",g,bad,asset=self.b)
        self.assertEqual(g["items"][1]["replaced"][0]["asset"],short)
        self.restored()
        g=self.finish(g)
        self.assertEqual(g["items"][0],good)
        self.assertEqual(g["items"][1]["status"],"done")
        self.assertEqual(len(self.db.overview(self.p)["results"]),1)

    def test_hundred_inputs_five_replacements(self):
        self.flow=wf.handle(self.db,dict(action="save",title="100",
                          spec=spec("raman",node("preprocess",smooth="mean",window=31))))
        items=[dict(project=self.p,asset=self.a)]
        for i in range(1,100):
            key=self.curve(self.q,name=f"input{i}.csv",size=25 if i%19==0 else 41)
            items.append(dict(project=self.q,asset=key))
        g=self.act("start",items=items)
        for i,row in enumerate(g["items"]):
            row=self.act("step",g,row)
            if row["status"]=="review":
                self.assertIn(i,[19,38,57,76,95])
                row=self.act("review",g,row)
            self.act("step",g,row)
        g=self.act("status",g)
        good={r["asset"]:r["results"] for r in g["items"] if r["status"]=="done"}
        failed=[r for r in g["items"] if r["status"]=="failed"]
        self.assertEqual((len(good),len(failed)),(95,5))
        for i,bad in enumerate(failed):
            corrected=self.curve(self.q,name=f"fix{i}.csv")
            g=self.act("replace",g,bad,asset=corrected)
        self.assertEqual(sum(r["status"]=="pending" for r in g["items"]),5)
        g=self.finish(g)
        self.assertTrue(all(r["status"]=="done" for r in g["items"]))
        self.assertEqual(good,{r["asset"]:r["results"] for r in g["items"] if r["asset"] in good})
        self.assertEqual(sum(len(self.db.overview(k)["results"]) for k in (self.p,self.q)),100)

    def test_gem_methods(self):
        self.flow=wf.handle(self.db,dict(action="save",title="SG",spec=spec("gem",node("gem"))))
        def observation(project,value,method):
            return self.db.import_file(project,f"{method}.json","gem",gemology.snapshot({
                "相对密度":value,"密度测法":method,"双折射实测值":0,"折射率测量条件":"D"}))["id"]
        self.a=observation(self.p,2.6,"A")
        self.b=observation(self.q,2.7,"B")
        g=self.finish(self.begin())
        result=self.act("summary",g,operation="gem",confirmed=True)
        self.assertIsNone(result["mean"])
        self.assertEqual(result["rows"][0]["统计"],"测法不一致")
        self.assertEqual(self.act("summary",g,operation="gem",field="双折射实测值",confirmed=True)["mean"],0)

    def test_independent_sites_keep_source_occupancy(self):
        from workbench.assistant_queries import draft
        src = (Path(__file__).parents[1]/"docs"/"示例工程"/"GSAS-精修示意.cif").read_bytes()
        single = b"data_phase_0" + src.split(b"data_phase_0",1)[1].split(b"data_phase_2",1)[0]
        missing = single.replace(b"0.950(12)", b"?").replace(b"1.0 Uiso", b". Uiso")
        self.a = self.db.import_file(self.p,"A.cif","structure",single)["id"]
        self.b = self.db.import_file(self.q,"B.cif","structure",missing)["id"]
        flow = draft("structure",dict(query="晶胞和分数坐标占位，生成对照报告"))
        self.assertEqual([v["op"] for v in flow["nodes"]], ["quality", "cell", "sites"])
        self.flow = wf.handle(self.db,dict(action="save",title="sites",spec=flow))
        group = self.finish(self.begin())
        for item in group["items"]:
            if item["status"]=="review":
                self.act("review",group,item)
        group = self.finish(self.act("status",group))
        summary = self.act("summary",group)
        self.assertEqual((summary["completed"],summary["n"]), (2,0))
        self.assertEqual(summary["rows"][0]["独立位点数"], 2)
        self.assertEqual(summary["rows"][1]["未知占位"], 1)
        self.assertEqual(summary["rows"][1]["不适用占位"], 1)
        exported = self.act("export",group,token=summary["token"])
        with ZipFile(exported["path"]) as z:
            self.assertIn(b"0.950(12)", z.read("report.html"))
            with ZipFile(BytesIO(z.read("0002.zip"))) as nested:
                self.assertEqual(json.loads(nested.read("record.json"))["data"]["rows"][0]["occupancy"], "?")

    def test_cells(self):
        data=[tutorial.create(self.db,"xrd") for _ in range(2)]
        self.p,self.q=[v["project"] for v in data]
        self.a,self.b=[next(a["id"] for a in self.db.overview(p)["assets"] if a["kind"]=="structure")
                       for p in (self.p,self.q)]
        self.flow=wf.handle(self.db,dict(action="save",title="V",spec=spec("structure",node("cell"))))
        g=self.finish(self.begin())
        for v in g["items"]:
            if v["status"]=="review":
                self.act("review",g,v)
        g=self.finish(self.act("status",g))
        result=self.act("summary",g,operation="cell",confirmed=True)
        self.assertEqual(result["completed"],2)
        self.assertGreater(result["rows"][0]["V_Å³"],0)
