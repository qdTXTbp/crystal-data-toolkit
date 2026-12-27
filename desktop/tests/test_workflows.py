from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from server import routes_desktop as routes
from workbench import workflows as wf, tutorial, archive
from workbench.store import Projects


def node(op, parent="quality", **options):
    return {"op":op,"from":parent,"options":options}


def spec(kind,*nodes):
    return dict(kind=kind,schema=1,channel=0,nodes=[node("quality","source"),*nodes])


class WorkflowTest(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.db=Projects(self.root/"data.db")
        data=tutorial.create(self.db,"raman")
        self.p,self.a=data["project"],data["asset"]
        self.spec=spec("raman",node("preprocess",baseline="linear"),
                       node("peaks","preprocess"),node("fit",lo=450,hi=480,max_peaks=1))
        patcher=patch.object(routes,"store",side_effect=lambda:self.db)
        patcher.start()
        self.addCleanup(patcher.stop)

    def act(self,action,run=None,**kwargs):
        body=dict(project=self.p,action=action,**kwargs)
        if run:
            body.update(run=run["id"],revision=run["revision"])
        return routes.workflows(body)

    def begin(self,raw):
        saved=self.act("save",title=raw["kind"],spec=raw)
        return self.act("start",template=saved["id"],asset=self.a)

    def test_edges(self):
        cases=json.loads(Path(__file__).with_name("workflow_edges.json").read_text())
        self.assertEqual(len(cases),12)
        for item in cases:
            self.assertEqual(wf.valid_edge(item["from"],item["to"]),item["ok"])
        for bad in [node("peaks","preprocess"),node("cell"),node("fit",path="bad"),
                    node("preprocess",window=4),node("peaks",threshold=float("nan")),node("simulate")]:
            with self.assertRaises(ValueError):
                self.act("validate",spec=spec("raman",bad))
        with self.assertRaises(ValueError):
            self.act("save",title="invalid",spec={**self.spec,"asset":self.a})

    def test_exchange_and_invalid_checkpoint(self):
        raw=spec("raman",node("fit"),node("peaks"))
        canonical=self.act("validate",spec=raw)["spec"]
        self.assertEqual([n["op"] for n in canonical["nodes"]],["quality","peaks","fit"])
        r=self.act("step",self.act("step",self.begin(spec("raman",node("peaks")))))
        with self.db.connect() as db:
            wf.verify_state(db,r,restoring=True)
            forged=deepcopy(r)
            forged["state"]["done"]["peaks"]["preview"]=[]
            with self.assertRaisesRegex(ValueError,"预览"):
                wf.verify_state(db,forged,restoring=True)
            altered=deepcopy(r)
            altered["flow"]["spec"]["nodes"][1]["options"]["threshold"]=77
            with self.assertRaisesRegex(ValueError,"分支"):
                wf.verify_state(db,altered)

    def test_table_sheet_fingerprint(self):
        from workbench import tables
        self.a=self.db.import_file(self.p,"raw.csv","table",b"x,y\\n1,2\\n2,3")["id"]
        graph=spec("table",node("sheet_plot"))
        saved=self.act("save",title="plot",spec=graph)
        with self.assertRaisesRegex(ValueError,"派生版本"):
            self.act("start",template=saved["id"],asset=self.a)
        key=dict(project=self.p,asset=self.a)
        new=tables.handle(self.db,dict(**key,action="save",sha256=tables.handle(self.db,key)["sha256"],
            columns=[dict(role="X",limits={"x":[.5,2.5]}),dict(role="Y")],rows=[["1","2"],["2","3"]]))
        run=self.act("start",template=saved["id"],asset=new["id"])
        r=self.act("step",self.act("step",run))
        result=self.db.result(self.p,r["state"]["done"]["sheet_plot"]["id"])
        self.assertEqual(result["data"]["plot_limits"]["x"],[.5,2.5])
        with self.db.connect() as db:
            db.execute("UPDATE assets SET metadata=json_set(metadata,'$.sheet.columns[0].unit','K') WHERE id=?",(new["id"],))
        with self.assertRaisesRegex(ValueError,"列定义"):
            self.act("status",r)

    def test_advanced_fit_pipeline(self):
        from workbench.workflow_reports import effective_method
        seeds=[dict(center=464,height=8,fwhm=4,fixed=True,shape="voigt",bounds={"height":[.01,5000]}),
               dict(center=472,height=2,fwhm=4,shape="split_gaussian",area_ratio=.25)]
        raw=spec("raman",node("preprocess",sigma=7,smooth="mean",compare="median",
                               baseline="poly",degree=3,step=.5,derivative=0),
                 node("fit","preprocess",lo=450,hi=480,max_peaks=2,shape="voigt",
                      background="linear",share_width=True,initial_peaks=seeds))
        r=self.begin(raw)
        for _ in range(3):
            r=self.act("step",r)
        done=r["state"]["done"]
        self.assertIn("fit",done,str(r["state"].get("error")))
        record=self.db.result(self.p,done["fit"]["id"])
        p=record["params"]
        self.assertEqual(p["provenance"]["parent"],done["preprocess"]["id"])
        self.assertEqual(p["initial_peaks"],[seeds[0],dict(seeds[1],fixed=False)])
        self.assertEqual(p["preparation"]["step"],.5)
        rows=sorted(record["data"]["rows"],key=lambda x:x["seed_id"])
        self.assertEqual(rows[0]["center"],464)
        self.assertEqual(rows[0]["fwhm"],rows[1]["fwhm"])
        self.assertAlmostEqual(rows[1]["area"]/rows[0]["area"],.25)
        method=effective_method(record)
        for phrase in ("峰位固定","voigt","split_gaussian","重采样步长 0.5","共享半高全宽","面积比 0.25","峰高范围","3 阶多项式"):
            self.assertIn(phrase,method)
        self.assertNotIn("最小峰距",method)

    def test_explicit_shape_validation(self):
        for shape in ("voigt","split_gaussian"):
            self.act("validate",spec=spec("raman",node("fit",shape=shape,background="none")))
        self.act("validate",spec=spec("raman",node("preprocess",derivative=1),node("peaks","quality")))
        for bad in [node("preprocess",compare="mean",smooth="mean"),
                    node("preprocess",step=-2),node("preprocess",degree=True),
                    node("fit",share_eta=True,shape="voigt"),node("fit",share_width=1),
                    node("fit",initial_peaks=[dict(center=10,height=1,fwhm=1,unknown=True)]),
                    node("fit",lo=10,hi=20,initial_peaks=[dict(center=30,height=2,fwhm=2)])]:
            with self.assertRaises(ValueError):
                self.act("validate",spec=spec("raman",bad))
        with self.assertRaisesRegex(ValueError,"导数"):
            self.act("validate",spec=spec("raman",node("preprocess",derivative=1),node("fit","preprocess")))

    def test_cancel_persists_and_requires_explicit_resume(self):
        before=self.act("step",self.act("step",self.begin(self.spec)))
        self.assertNotIn("cancelled",before["state"])
        stopped=self.act("cancel",before)
        self.assertTrue(stopped["state"]["cancelled"])
        self.assertEqual(stopped["state"]["done"],before["state"]["done"])
        with self.assertRaisesRegex(ValueError,"变化"):
            self.act("cancel",before)
        for act in ("review","pause","step","revise"):
            with self.assertRaisesRegex(ValueError,"已取消"):
                self.act(act,stopped)
        old=Path(archive.backup(self.db,self.root)["path"])
        self.db=Projects(Path(archive.restore(old,self.root)["path"])/"项目"/"projects.sqlite3")
        self.assertEqual(self.act("status",stopped),stopped)
        resumed=self.act("resume",stopped)
        self.assertNotIn("cancelled",resumed["state"])
        self.assertEqual(resumed["state"]["done"],before["state"]["done"])
        complete=self.act("step",self.act("step",resumed))
        with self.assertRaisesRegex(ValueError,"已完成"):
            self.act("cancel",complete)

    def test_cancel_racing_node_does_not_archive_orphan(self):
        run=self.act("step",self.begin(self.spec))
        ids=self.db.overview(self.p)["results"]
        original=self.db.calculate
        def race(*args,**kw):
            self.act("cancel",run)
            return original(*args,**kw)
        with patch.object(self.db,"calculate",side_effect=race):
            with self.assertRaisesRegex(ValueError,"变化"):
                self.act("step",run)
        self.assertTrue(self.act("status",run)["state"]["cancelled"])
        self.assertEqual(self.db.overview(self.p)["results"],ids)

    def test_resume_version_and_reuse(self):
        start=self.begin(self.spec)
        q=self.act("step",start)
        with self.assertRaisesRegex(ValueError,"变化"):
            self.act("step",start)
        paused=self.act("pause",q)
        with self.assertRaisesRegex(ValueError,"恢复"):
            self.act("step",paused)
        r=self.act("resume",paused)
        for _ in range(3):
            r=self.act("step",r)
        done=r["state"]["done"]
        self.assertEqual(len(done),4,str(r["state"].get("error")))
        pk=self.db.result(self.p,done["peaks"]["id"])
        self.assertEqual(pk["params"]["provenance"]["parent"],done["preprocess"]["id"])
        self.assertEqual(pk["params"]["provenance"]["workflow"]["run"],r["id"])
        new=deepcopy(self.spec)
        new["nodes"][1]["options"]["smooth"]="mean"
        with self.assertRaisesRegex(ValueError,"更新"):
            self.act("save",title="raman",spec=new)
        v2=self.act("save",title="raman",base=r["template"],spec=new)
        self.assertEqual(v2["version"],2)
        r=self.act("revise",r,template=v2["id"])
        self.assertEqual(set(r["state"]["done"]),{"quality","fit"})
        self.assertEqual(r["state"]["done"]["fit"],done["fit"])
        path=Path(archive.backup(self.db,self.root)["path"])
        self.db=Projects(Path(archive.restore(path,self.root)["path"])/"项目"/"projects.sqlite3")
        restored=self.act("status",r)
        self.assertEqual(restored,r)
        r=self.act("step",self.act("step",r))
        self.assertNotEqual(r["state"]["done"]["peaks"]["id"],done["peaks"]["id"])
        self.assertEqual(self.db.result(self.p,pk["id"]),pk)
        self.assertEqual(len(self.act("list")["templates"]),2)

    def test_quality_failure_retry(self):
        flat=self.db.import_file(self.p,"f.csv","raman",("x,y\n"+"".join(f"{i},1\n" for i in range(50))).encode())
        self.a=flat["id"]
        run=self.act("step",self.begin(spec("raman",node("peaks",distance=99))))
        self.assertTrue(run["state"]["done"]["quality"]["warnings"])
        with self.assertRaisesRegex(ValueError,"复核"):
            self.act("step",run)
        run=self.act("step",self.act("review",run))
        self.assertEqual(run["state"]["error"]["op"],"peaks")
        fixed=self.act("save",title="raman",base=run["template"],spec=spec("raman",node("peaks",distance=2)))
        run=self.act("revise",run,template=fixed["id"])
        self.assertIn("peaks",self.act("step",run)["state"]["done"])

    def test_atomic_cancel(self):
        run=self.act("step",self.begin(self.spec))
        before=self.db.overview(self.p)
        original=self.db.calculate
        def raced(*args,**kwargs):
            self.act("pause",run)
            return original(*args,**kwargs)
        with patch.object(self.db,"calculate",side_effect=raced):
            with self.assertRaisesRegex(ValueError,"变化"):
                self.act("step",run)
        self.assertEqual(before,self.db.overview(self.p))
        self.assertTrue(self.act("status",run)["state"]["paused"])

    def test_project_and_types(self):
        template=self.act("save",title="R",spec=self.spec)
        old=self.p
        for kind,nodes in [("structure",[node("cell"),node("simulate")]),("gem",[node("gem")])]:
            data=tutorial.create(self.db,"xrd" if kind=="structure" else "gem")
            self.p=data["project"]
            self.a=next(a["id"] for a in self.db.overview(self.p)["assets"] if a["kind"]==kind)
            with self.assertRaises(ValueError):
                self.act("start",template=template["id"],asset=self.a)
            r=self.begin(spec(kind,*nodes))
            for _ in range(len(nodes)+1):
                if "quality" in r["state"]["done"]:
                    r=self.act("review",r)
                r=self.act("step",r)
            self.assertEqual(len(r["state"]["done"]),len(nodes)+1)
            with self.assertRaises(ValueError):
                wf.handle(self.db,dict(action="status",project=old,run=r["id"]))
