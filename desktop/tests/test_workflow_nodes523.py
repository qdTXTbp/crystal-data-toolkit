"""Explicit node identity through revisions, review, retry, archive and report."""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from workbench import archive, report_exchange, report_nodes, workflow_groups, workflow_reports, workflows as wf
from workbench import outputs, project_package
from workbench.store import Projects


BASE = Path(__file__).resolve().parent
RAW = (BASE.parent/"docs"/"示例工程"/"科研制图"/"高压"/"pressure-volume.csv").read_bytes()


def n(key, parent="quality", **parameters):
    return {"id":key,"op":key.split("__")[0],"from":parent,"options":parameters}


def flow(*nodes,kind="raman",**extras):
    return dict(schema=3,channel=0,kind=kind,nodes=[n("quality","source"),*nodes],**extras)


def old_version(spec):
    raw = deepcopy(spec)
    raw["schema"] = 2 if "output" in raw else 1
    for node in raw["nodes"]:
        del node["id"]
    return raw


def branch(source):
    return [{"op":"layout","from":source,"options":{}},
            {"op":"report","from":"layout","options":{"kind":"experiment"}},
            {"op":"export","from":"report","options":{"formats":["html"]}}]


def tables():
    source = {"pressure":"P_GPa","volume":"V_A3","sigma_p":"sigma_P_GPa"}
    return flow(n("eos_fit",**source),n("eos_fit__2",split=16.,**source),kind="table",
                output=branch("eos_fit__2"),positions={"eos_fit__2":[450,210]})


def spectrum():
    return flow(n("preprocess",baseline="linear",step=.5),
                n("preprocess__2",baseline="linear",step=.25),
                n("peaks","preprocess",distance=1),
                n("peaks__2","preprocess__2",distance=1),
                n("fit","peaks",shape="gaussian",background="none",max_peaks=2),
                n("fit__2","peaks__2",shape="gaussian",background="none",max_peaks=2))


class Identity(TestCase):
    def setUp(self):
        t = TemporaryDirectory(dir=BASE)
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.db = Projects(self.root/"example.db")
        self.pid = self.db.create("节点练习")["id"]
        self.asset = self.db.import_file(self.pid,"pv.csv","table",RAW)["id"]

    def source(self):
        content = ("x,y\n"+"".join(
            f"{i},{1+.1*i+max(0,10-2*abs(i-15))+max(0,8-abs(i-39))}\n" for i in range(61))).encode()
        self.asset=self.db.import_file(self.pid,"spectrum.csv","raman",content,
                                       conditions={"intensity_unit":"counts"})["id"]

    def act(self,action,run=None,**values):
        request=dict(project=self.pid,action=action,**values)
        if run:
            request.update(run=run["id"],revision=run["revision"])
        return wf.handle(self.db,request)

    def start(self,spec):
        saved=self.act("save",title="one",spec=spec)
        return self.act("start",asset=self.asset,template=saved["id"])

    def revise(self,run,spec):
        updated=self.act("save",title="one",base=run["template"],spec=spec)
        return self.act("revise",run,template=updated["id"])

    def finish(self,run):
        for _ in range(30):
            state=run["state"]
            if len(state["done"])==len(run["flow"]["spec"]["nodes"]) or state.get("error"):
                return run
            if state.get("peak_review"):
                review=state["peak_review"]
                selected=[row["peak_id"] for row in review["rows"] if not row["reason"]]
                run=self.act("step",run,peak_selection={"ids":selected,"token":review["token"]})
            elif state["done"].get("quality",{}).get("warnings") and not state.get("reviewed"):
                run=self.act("review",run)
            else:
                run=self.act("step",run)
        self.fail("workflow did not stop")

    def test_edge_ids_and_canvas_bounds(self):
        for a,b in (("preprocess__2","peaks__7"),("peaks__7","fit__42")):
            self.assertTrue(wf.valid_edge(a,b))
        for a,b in (("quality__2","fit"),("source__2","quality"),("peaks__01","fit"),("peaks__2","fit__1")):
            self.assertFalse(wf.valid_edge(a,b))
        spec=flow(n("peaks"),positions={"peaks":[200,5000]})
        self.assertEqual(wf.validate(spec)["positions"],spec["positions"])
        with self.assertRaises(ValueError):
            wf.validate(old_version(spec))
        spec["positions"]["peaks"][1]=5001
        with self.assertRaises(ValueError):
            wf.validate(spec)

    def test_validation_and_parent_types(self):
        g=spectrum()
        g["nodes"][1],g["nodes"][2]=g["nodes"][2],g["nodes"][1]
        self.assertEqual(wf.validate(g)["nodes"],spectrum()["nodes"])
        invalid=[
            flow(n("peaks"),n("peaks")),
            flow(n("quality__2","source"),n("peaks")),
            flow(n("fit__2","peaks__2"),n("peaks__2")),
            flow(n("fit__2","fit__2")),
            flow(n("fit__2"),n("fit","fit__2")),
            flow(n("preprocess__2",derivative=1),n("peaks","preprocess__2")),
            flow(n("preprocess__2"),n("peaks","preprocess__2",baseline="linear")),
            flow(n("peaks__2"),n("fit","peaks__2",threshold=5)),
            flow(n("peaks"),positions={"peaks__2":[4,6]}),
            flow(n("peaks"),output=branch("peaks__2")),
            flow(n("fit"),n("fit__2","source")),
        ]
        for bad in ("peaks__01","peaks__1","peaks__-3","peaks__2__3","fit",None,10,[],{}):
            item=flow(n("peaks"))
            item["nodes"][-1]["id"]=bad
            invalid.append(item)
        for raw in invalid:
            with self.subTest(raw=raw),self.assertRaises(ValueError):
                wf.validate(raw)

    def test_import_and_promotion_do_not_invalidate_prior_work(self):
        self.source()
        primary = flow(n("preprocess",baseline="linear"),n("peaks","preprocess",distance=2))
        legacy = old_version(primary)
        run = self.finish(self.start(legacy))
        prior = run["state"]["done"]
        self.assertEqual(wf.affected(legacy,primary),set())
        expanded = deepcopy(primary)
        expanded["nodes"].append(n("peaks__2","preprocess",distance=4))
        self.assertEqual(wf.affected(legacy,expanded),{"peaks__2"})
        run=self.revise(run,expanded)
        self.assertEqual(run["state"]["done"],prior)
        run=self.finish(run)
        self.assertEqual(set(run["state"]["done"]),{"quality","preprocess","peaks","peaks__2"})
        self.assertEqual(run["state"]["done"]["peaks"],prior["peaks"])
        moved=deepcopy(expanded)
        moved["positions"]={"peaks__2":[640,500]}
        self.assertEqual(self.revise(run,moved)["state"]["done"],run["state"]["done"])

    def test_repeated_peak_reviews_and_exact_downstream_invalidation(self):
        self.source()
        raw=spectrum()
        run=self.finish(self.start(raw))
        done=run["state"]["done"]
        self.assertEqual(len(done),7,run["state"].get("error"))
        for suffix in ("","__2"):
            fit=self.db.result(self.pid,done["fit"+suffix]["id"])
            p=fit["params"]
            self.assertEqual(p["provenance"]["workflow"]["node"],"fit"+suffix)
            self.assertEqual(p["provenance"]["parent"],done["peaks"+suffix]["id"])
            self.assertEqual(p["reviewed_peaks"]["preparation"],done["preprocess"+suffix]["id"])
        changed=deepcopy(raw)
        changed["nodes"][2]["options"]["step"]=.4
        self.assertEqual(wf.affected(raw,changed),{"preprocess__2","peaks__2","fit__2"})
        run=self.revise(run,changed)
        self.assertEqual(run["state"]["done"],{k:v for k,v in done.items() if "__" not in k})
        run=self.finish(run)
        self.assertEqual(len(run["state"]["done"]),7,run["state"].get("error"))
        self.assertEqual(run["state"]["done"]["fit"],done["fit"])
        self.assertNotEqual(run["state"]["done"]["fit__2"],done["fit__2"])

    def test_report_exchange_preserves_explicit_graph_and_rejects_missing_instance(self):
        spec=tables()
        exported=report_exchange.handle(dict(action="export",spec=spec))
        del spec["output"]
        preview=report_exchange.handle(dict(action="preview",spec=spec,text=exported["text"]))
        self.assertEqual(preview["output"][0]["from"],"eos_fit__2")
        self.assertEqual(preview["sha256"],exported["sha256"])
        spec["nodes"].pop()
        del spec["positions"]
        with self.assertRaises(ValueError):
            report_exchange.handle(dict(action="preview",spec=spec,text=exported["text"]))

    def test_ordinary_tables_repeated_and_selected_report(self):
        run=self.finish(self.start(tables()))
        done=run["state"]["done"]
        self.assertEqual(len(done),3,run["state"].get("error"))
        self.assertIn("原表",done["quality"]["summary"])
        self.assertNotEqual(done["eos_fit"]["id"],done["eos_fit__2"]["id"])
        self.assertEqual(len(done["eos_fit"]["preview"]),1)
        self.assertEqual(len(done["eos_fit__2"]["preview"]),3)
        self.assertEqual(self.act("status",run)["state"]["done"],done)
        cfg=report_nodes.config({"flow":run["flow"]},{})
        self.assertEqual(cfg["operation"],"eos_fit")
        self.assertEqual(cfg["node_id"],"eos_fit__2")
        group={"id":run["id"],"flow":run["flow"],"project":self.pid,"single":True,
               "template":run["template"]}
        with self.db.connect() as db:
            wf.verify_state(db,run,restoring=True)
            item,_=workflow_groups.overview(db,group,run,None)
            swapped=deepcopy(run)
            swapped["state"]["done"]["eos_fit"]=done["eos_fit__2"]
            with self.assertRaisesRegex(ValueError,"分支"):
                wf.verify_state(db,swapped,restoring=True)
        group["items"]=[item]
        info=workflow_groups.summarize(self.db,group,cfg)
        self.assertEqual(info["rows"][0]["结果"],done["eos_fit__2"]["id"])
        details=info["rows"][0]["实际参数"]
        self.assertIn("P_GPa",details)
        self.assertIn("V_A3",details)
        self.assertIn("16",details)
        self.assertNotIn("provenance",details)
        model=workflow_reports.compose(group,cfg,info)
        self.assertIn(" · 2",json.dumps(model,ensure_ascii=False))
        exported=self.act("validate",spec=json.loads(json.dumps(run["flow"]["spec"])))["spec"]
        self.assertEqual(exported,run["flow"]["spec"])
        self.assertEqual(exported["output"][0]["from"],"eos_fit__2")
        self.assertEqual(self.db.asset(self.pid,self.asset)["sha256"],sha256(RAW).hexdigest())

    def test_parallel_research_plate_report_and_scoped_restore(self):
        spec=tables()
        ids=("eos_fit","eos_fit__2")
        plate=dict(width=210,height=160,panels=[
            dict(item=1,op=k,x=i*105,y=0,w=105,h=153) for i,k in enumerate(ids)])
        spec["output"][0]["options"]=dict(width=180,dpi=300,plate=plate)
        spec["output"][2]["options"]["formats"]=["html","pdf","docx","tex"]
        run=self.finish(self.start(spec))
        done=run["state"]["done"]
        results=[done[k]["id"] for k in ids]

        def request(action,**opts):
            return workflow_groups.handle(self.db,dict(project=self.pid,single=run["id"],action=action,**opts),
                                          self.root/"分析结果")

        summary=request("summary",review_delivery=True)
        self.assertEqual([s["op"] for s in summary["plate"]],list(ids))
        self.assertEqual([s["result"] for s in summary["plate"]],results)
        self.assertTrue(summary["plate_image"].startswith("iVBOR"))
        result=request("export",token=summary["token"])
        with ZipFile(result["path"]) as outer:
            record=json.loads(outer.read("workflow.json"))
            self.assertEqual(record["plate"]["sources"],summary["plate"])
            self.assertEqual(record["plate"]["package_sha256"],sha256(outer.read("0000.zip")).hexdigest())
            with ZipFile(BytesIO(outer.read("0000.zip"))) as nested:
                panels=json.loads(nested.read("manifest.json"))["panels"]
                self.assertEqual([p["result"] for p in panels],results)
                self.assertEqual([p["op"] for p in panels],list(ids))
            self.assertTrue(outer.read("report.pdf").startswith(b"%PDF"))
            self.assertIn("figures/0000.png",outer.read("report.tex").decode())
            self.assertIn(" · 2",outer.read("report.html").decode())
            with ZipFile(BytesIO(outer.read("report.docx"))) as doc:
                self.assertEqual(outer.read("figures/0000.png"),doc.read("word/media/0.png"))
        preview=project_package.preview(self.db,self.root,self.pid)
        self.assertEqual(preview["unavailable"],0)
        path=project_package.export(self.db,self.root,dict(project=self.pid,review=preview["review"],confirmed=True))
        copy=Path(project_package.restore(Path(path["path"]),self.root/"异库")["path"])
        self.db=Projects(copy/"项目"/"projects.sqlite3")
        self.root=copy
        self.assertEqual(self.act("status",run)["state"]["done"],done)
        self.assertEqual(request("summary")["plate"],summary["plate"])
        for rid in results:
            probe=outputs.inspect(self.db,self.pid,result["output"],copy/"分析结果",rid)
            self.assertEqual(probe["status"],"verified")
            self.assertTrue(probe["image"])

    def test_retry_failed_copy_only_and_restore(self):
        run=self.start(tables())
        inserted=[]
        real=self.db.calculate
        def temporary_error(*args,**kwargs):
            ident=kwargs["workflow"]["node_id"]
            inserted.append(ident)
            if ident=="eos_fit__2":
                raise ValueError("合成的临时错误")
            return real(*args,**kwargs)
        with patch.object(self.db,"calculate",side_effect=temporary_error):
            run=self.finish(run)
        self.assertEqual(inserted,["eos_fit","eos_fit__2"])
        self.assertEqual(run["state"]["error"]["op"],"eos_fit__2")
        prior=run["state"]["done"]["eos_fit"]
        target=dict(asset=self.asset,asset_sha256=sha256(RAW).hexdigest())
        with self.assertRaisesRegex(ValueError,"失败节点"):
            self.act("retry",run,node="eos_fit",**target)
        run=self.act("retry",run,node="eos_fit__2",**target)
        self.assertEqual(run["state"]["done"]["eos_fit"],prior)
        self.assertEqual(len(run["state"]["done"]),3)
        self.assertEqual(self.act("inspect_runs",runs=[run["id"]])["records"][0]
                         ["attempts"][0]["options"]["split"],16.)
        copy=Path(archive.backup(self.db,self.root)["path"])
        self.db=Projects(Path(archive.restore(copy,self.root)["path"])/"项目"/"projects.sqlite3")
        self.assertEqual(self.act("status",run)["state"],run["state"])
        # Revising an independent sibling removes the old checkpoint from
        # done, but the earlier failure must still identify that exact result.
        changed=tables()
        changed["nodes"][1]["options"]["split"]=16.
        run=self.revise(run,changed)
        self.assertNotIn("eos_fit",run["state"]["done"])
        self.assertTrue(run["state"]["failures"])
        with self.db.connect() as conn:
            conn.execute("UPDATE results SET created='2000-01-01' WHERE id=?",(prior["id"],))
        with self.assertRaisesRegex(ValueError,"版本记录"):
            self.act("status",run)

    def test_scoped_project_retains_failed_template_before_first_result(self):
        spec=tables()
        run=self.start(spec)
        initial=run["template"]
        with patch.object(self.db,"calculate",side_effect=ValueError("首个节点暂时失败")):
            run=self.finish(run)
        self.assertEqual(run["state"]["error"]["op"],"eos_fit")
        self.assertFalse(run["state"]["failures"][0]["upstream"])
        self.assertFalse(self.db.overview(self.pid)["results"])
        spec["nodes"][1]["options"]["split"]=16.
        run=self.finish(self.revise(run,spec))
        self.assertNotEqual(initial,run["template"])
        self.assertEqual(len(run["state"]["done"]),3)
        unrelated=self.act("save",title="不随包转移",spec=spec)
        preview=project_package.preview(self.db,self.root,self.pid)
        path=project_package.export(self.db,self.root,dict(project=self.pid,review=preview["review"],confirmed=True))
        copy=Path(project_package.restore(Path(path["path"]),self.root/"历史版本")["path"])
        self.db=Projects(copy/"项目"/"projects.sqlite3")
        recovered=self.act("status",run)
        self.assertEqual(recovered["state"]["failures"][0]["template"],initial)
        with self.db.connect() as conn:
            self.assertFalse(conn.execute("SELECT 1 FROM workflow_templates WHERE id=?",
                                          (unrelated["id"],)).fetchone())

    def test_modified_result_version_is_blocked_before_workflow_export(self):
        run=self.finish(self.start(tables()))
        rid=run["state"]["done"]["eos_fit__2"]["id"]
        with self.db.connect() as conn:
            conn.execute("""UPDATE results SET params=json_set(params, '$.provenance.version', 99)
                            WHERE id=?""",(rid,))
        with self.assertRaisesRegex(ValueError,"版本记录"):
            self.act("status",run)
        with self.assertRaisesRegex(ValueError,"版本记录"):
            workflow_groups.handle(self.db,dict(action="summary",project=self.pid,single=run["id"]))

    def test_draft_from_saved_scientific_result_and_derived_table_rule(self):
        source = self.db.asset(self.pid,self.asset)
        result=self.db.calculate(self.pid,self.asset,"eos_fit",tables()["nodes"][-1]["options"])
        proof=result["params"]["provenance"]
        target=dict(asset=self.asset,asset_sha256=source["sha256"])
        draft=self.act("draft_method",result=result["id"],result_sha256=proof["output_sha256"],
                       version=proof["version"],**target)
        self.assertEqual(draft["spec"]["nodes"][-1]["options"]["split"],16)
        run=self.finish(self.start(draft["spec"]))
        self.assertEqual(len(run["state"]["done"]),2,run["state"].get("error"))
        for op in ("sheet_table","sheet_plot","sheet_grid"):
            g=flow(n(op),kind="table")
            with self.subTest(op=op),self.assertRaises(ValueError):
                self.act("preflight",spec=g,**target)
        bad=tables()
        bad["nodes"][2]["options"]["pressure"]="mismatched"
        with self.assertRaisesRegex(ValueError,"未找到"):
            self.act("preflight",spec=bad,**target)
