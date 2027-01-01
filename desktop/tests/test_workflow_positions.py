"""Workflow coordinates are versioned canvas metadata, never computation inputs."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from test_workflows import node, spec
from workbench import archive, project_package, workflows as wf
from workbench.store import Projects


class WorkflowPositions(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = Projects(self.root/"项目"/"projects.sqlite3")
        self.p = self.db.create("synthetic")["id"]
        self.a = self.source(self.p)
        self.raw = spec("raman", node("peaks",distance=1),
                        node("fit","peaks",shape="gaussian",max_peaks=2))
        self.positions = {"source":[0,0],"quality":[200,100],"preprocess":[1200,800],"fit":[900,150]}

    def source(self,project,flat=False):
        points = [1 if flat else 1+max(0,10-2*abs(i-15))+max(0,8-abs(i-39)) for i in range(61)]
        content = ("x,y\n"+"".join(f"{i},{y}\n" for i,y in enumerate(points))).encode()
        return self.db.import_file(project,"synthetic.csv","raman",content)["id"]

    def act(self,action,run=None,**kw):
        body=dict(action=action,project=self.p,asset=self.a)
        if run is not None:
            body.update(run=run["id"],revision=run["revision"])
        return wf.handle(self.db,{**body,**kw})

    def save(self,raw,base=None,title="layout"):
        return self.act("save",title=title,spec=raw,base=base)

    def move(self,run,positions):
        changed=self.save(dict(run["flow"]["spec"],positions=positions),run["template"])
        revised=self.act("revise",run,template=changed["id"])
        self.assertEqual(revised["state"],run["state"])
        self.assertEqual(wf.affected(run["flow"]["spec"],changed["spec"]),set())
        self.assertEqual(self.act("status",revised),revised)
        return revised

    def test_schema_copy_and_noop_layout(self):
        graph=deepcopy(self.raw)
        for schema in (1,2):
            if schema==2:
                graph.update(schema=2,output=[
                    node("layout","peaks",width=90),
                    node("report","layout",kind="comparison"),
                    node("export","report",formats=["html"])])
            raw=dict(graph,positions=deepcopy(self.positions))
            checked=self.act("validate",spec=raw)["spec"]
            raw["positions"]["fit"][0]=5
            self.assertEqual(checked["positions"],self.positions)
            self.assertNotIn("preprocess",[n["op"] for n in checked["nodes"]])
            self.assertEqual(self.act("validate",spec=json.loads(json.dumps(checked)))["spec"],checked)
            self.assertEqual(wf.affected(checked,wf.validate(graph)),set())
            self.assertEqual(wf.validate(dict(graph,positions={})),wf.validate(graph))
        first=self.save(graph)
        self.assertEqual(first,self.save(dict(graph,positions={})))
        changed=self.save(dict(graph,positions=self.positions),first["id"])
        self.assertEqual(changed["version"],first["version"]+1)
        reordered=dict(reversed(list(self.positions.items())))
        self.assertEqual(self.save(dict(graph,positions=reordered)),changed)
        self.assertNotIn("positions",first["spec"])
        self.assertEqual(self.act("list")["templates"],[changed,first])

    def test_ordered_branches_preserve_dependency_and_resume(self):
        graph=spec("raman",node("peaks",distance=1),node("preprocess"))
        before=wf.validate(graph)
        self.assertEqual([n["op"] for n in before["nodes"]],["quality","preprocess","peaks"])
        order=["quality","peaks","preprocess"]
        custom=dict(graph,execution_order=order)
        changed=self.save(custom)
        self.assertEqual(changed["spec"],custom)
        self.assertEqual(wf.affected(before,custom),set())
        run=self.act("step",self.act("start",template=changed["id"]))
        run=self.act("resume",self.act("pause",run))
        run=self.act("step",run,node="peaks")
        self.assertIn("peaks",run["state"]["done"])
        self.assertNotIn("preprocess",run["state"]["done"])
        for bad in (None,True,[],list(reversed(order)),order+["peaks"],["quality","fit"]):
            with self.assertRaisesRegex(ValueError,"顺序"):
                wf.validate(dict(custom,execution_order=bad))
        with self.assertRaisesRegex(ValueError,"顺序"):
            wf.validate(dict(spec("raman",node("peaks","preprocess"),node("preprocess")),execution_order=order))

    def test_all_kinds_and_inactive_analysis_cards(self):
        for kind,ops in wf.OPS.items():
            with self.subTest(kind=kind):
                cards={"source":[0,0],"quality":[100,20],**{op:[1200,800] for op in ops}}
                raw=dict(spec(kind,node(ops[0])),positions=cards)
                self.assertEqual(wf.validate(raw)["positions"],cards)
                self.assertEqual(len(wf.validate(raw)["nodes"]),2)

    def test_reject_nonportable_or_invalid_values(self):
        bad=[None,False,[],17,"",{"source":{}},{0:[0,0]},
             *({key:[1,2]} for key in ("layout","report","export","statistics","gem","absorption","unknown")),
             *({"quality":xy} for xy in ([],[0],[0,1,2],(1,2),[True,1],[1,False],[0.0,1],
                                        [1,2.0],[1,None],["0",0],[-1,0],[0,-1],[1201,0],[0,801]))]
        for value in bad:
            with self.subTest(positions=value), self.assertRaisesRegex(ValueError,"位置"):
                self.save(dict(self.raw,positions=value))
        self.assertEqual(self.act("list")["templates"],[])
        with self.assertRaises(ValueError):
            wf.validate(dict(self.raw,positions={},path="private"))
        with self.assertRaises(ValueError):
            wf.validate(dict(self.raw,schema=2,positions={}))

    def test_move_preserves_pending_review_and_finished_fit(self):
        original=self.save(self.raw)
        run=self.act("start",template=original["id"])
        for _ in range(3):
            run=self.act("step",run)
        pending=run["state"]["peak_review"]
        run=self.move(self.act("pause",run),self.positions)
        self.assertTrue(run["state"]["paused"])
        done=self.act("step",self.act("resume",run),peak_selection=dict(token=pending["token"],ids=[1]))
        self.assertIn("fit",done["state"]["done"])
        final=self.move(done,{})
        self.assertEqual(self.act("step",final),final)
        with self.db.connect() as db:
            wf.verify_state(db,final,restoring=True)
        changed=deepcopy(self.raw)
        changed["nodes"][1]["options"]["distance"]=2
        new=self.save(dict(changed,positions=self.positions),final["template"])
        revised=self.act("revise",final,template=new["id"])
        self.assertEqual(set(revised["state"]["done"]),{"quality"})
        self.assertNotIn("peak_review",revised["state"])

    def test_quality_review_and_failed_step_are_retained(self):
        raw=spec("raman",node("peaks",distance=99))
        current=self.save(raw)
        run=self.act("start",asset=self.source(self.p,flat=True),template=current["id"])
        run=self.act("step",self.act("review",self.act("step",run)))
        self.assertTrue(run["state"]["reviewed"])
        self.assertEqual(run["state"]["error"]["op"],"peaks")
        revised=self.move(run,self.positions)
        fixed=self.save(spec("raman",node("peaks",distance=1)),revised["template"])
        retry=self.act("revise",revised,template=fixed["id"])
        self.assertNotIn("error",retry["state"])
        self.assertIn("peaks",self.act("step",retry)["state"]["done"])

    def test_project_restore_keeps_only_required_templates_and_review(self):
        other=self.db.create("unrelated")["id"]
        other_flow=self.save(self.raw,title="other")
        self.act("start",project=other,asset=self.source(other),template=other_flow["id"])
        origin=self.save(self.raw)
        run=self.act("start",template=origin["id"])
        for _ in range(3):
            run=self.act("step",run)
        run=self.move(run,self.positions)
        path=Path(archive.backup(self.db,self.root)["path"])
        restored=Projects(Path(archive.restore(path,self.root)["path"])/"项目"/"projects.sqlite3")
        self.assertEqual(wf.handle(restored,dict(action="status",project=self.p,run=run["id"])),run)
        desc=project_package.preview(self.db,self.root,self.p)
        package=project_package.export(self.db,self.root,dict(project=self.p,review=desc["review"],confirmed=True))
        root=Path(project_package.restore(Path(package["path"]),self.root)["path"])
        self.db=Projects(root/"项目"/"projects.sqlite3")
        self.assertEqual([p["id"] for p in self.db.list()],[self.p])
        self.assertEqual({v["id"] for v in self.act("list")["templates"]},{origin["id"],run["template"]})
        self.assertEqual(self.act("status",run),run)
        token=run["state"]["peak_review"]["token"]
        done=self.act("step",run,peak_selection=dict(token=token,ids=[1]))
        self.assertIn("fit",done["state"]["done"])
