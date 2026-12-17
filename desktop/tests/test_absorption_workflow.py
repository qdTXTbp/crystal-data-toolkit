"""Portable UV/IR workflow, multi-project source checks and publication."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from server import routes_desktop as routes
from workbench import workflows as wf, workflow_groups as groups
from workbench.store import Projects
from test_workflows import node, spec

CASES = json.loads(Path(__file__).with_name("absorption_workflow_cases.json").read_bytes())


def plan(case, **options):
    return spec(case["kind"], node("absorption", unit=case["unit"]),
                node("absorption_bands", "absorption", **options))


class AbsorptionWorkflow(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = Projects(self.root/"db.sqlite3")
        self.p = self.db.create("A")["id"]
        for ctx in (patch.object(routes,"store",return_value=self.db),
                    patch.object(routes.settings,"data_root",return_value=self.root)):
            ctx.start()
            self.addCleanup(ctx.stop)

    def sample(self, case, label="Y", project=None, **opts):
        data = f"x,{label}\n" + "".join(f"{x},{y}\n" for x,y in zip(case["x"],case["y"]))
        return self.db.import_file(project or self.p, "sample.csv", case["kind"], data.encode(), **opts)["id"]

    def save(self, raw):
        flow = wf.handle(self.db,dict(action="save",title="吸收",spec=raw,base=getattr(self,"base",None)))
        self.base = flow["id"]
        return flow

    def act(self, action, run=None, **opts):
        if run:
            opts.update(run=run["id"],revision=run["revision"])
        return wf.handle(self.db,dict(action=action,project=self.p,**opts))

    def run_flow(self, raw, a):
        run = self.act("start",template=self.save(raw)["id"],asset=a)
        run = self.act("step",run)
        if run["state"]["done"]["quality"]["warnings"]:
            run = self.act("review",run)
        run = self.act("step",run)
        return self.act("step",run)

    def test_source_units_and_windows(self):
        self.assertEqual(len(CASES),6)
        for case in CASES:
            with self.subTest(case=case):
                key = self.sample(case)
                original = self.db.asset(self.p,key)
                run = self.run_flow(plan(case), key)
                done = run["state"]["done"]
                value = self.db.result(self.p,done["absorption_bands"]["id"])
                self.assertEqual(value["params"]["source_result"],done["absorption"]["id"])
                self.assertEqual(value["params"]["unit"],case["unit"])
                row, = value["data"]["rows"]
                unit = "nm" if case["kind"]=="uvvis" else "cm⁻¹"
                self.assertEqual(row[f"峰位 ({unit})"],case["center"])
                self.assertAlmostEqual(row[f"积分面积 (A · {unit})"],case["area"])
                self.assertEqual(original["content"],self.db.asset(self.p,key)["content"])

    def test_revision_changes_only_descendants(self):
        c = CASES[2]
        run = self.run_flow(plan(c), self.sample(c))
        parent = run["state"]["done"]["absorption"]
        flow = self.save(plan(c,auto=False,windows=[dict(lo=500,hi=508,label="P")]))
        revised = self.act("revise",run,template=flow["id"])
        self.assertEqual(revised["state"]["done"]["absorption"],parent)
        self.assertNotIn("absorption_bands",revised["state"]["done"])
        result = self.act("step",revised)
        self.assertEqual(result["state"]["done"]["absorption_bands"]["preview"][0]["窗口"],"P")
        revised = self.act("revise",result,template=self.save(plan(CASES[0]))["id"])
        self.assertEqual(list(revised["state"]["done"]),["quality"])

    def test_reject_unsafe_templates(self):
        w = dict(lo=500,hi=508)
        for raw in [spec("uvvis",node("absorption")),plan(dict(kind="raman",unit="fraction")),
                    spec("ir",node("absorption_bands")),plan(CASES[0],auto=False),
                    plan(CASES[0],baseline="snip"),plan(CASES[0],auto=1),
                    plan(CASES[0],windows=[w,w]),plan(CASES[0],windows=[dict(w,lo=True)]),
                    plan(CASES[0],windows=[dict(w,source_result="untrusted")]),
                    plan(CASES[0],windows=[dict(w,hi=499)]),plan(CASES[0],threshold=101)]:
            with self.subTest(raw=raw),self.assertRaises(ValueError):
                wf.validate(raw)

    def test_batch_rejects_unit_mismatch_and_bad_range(self):
        c = CASES[2]
        for label,unit in [("%T","fraction"),("Y (%)","fraction"),("Absorbance","percent"),("counts","absorbance"),("%T","absorbance")]:
            key = self.sample(c,label)
            flow = self.save(plan(dict(c,unit=unit)))
            with self.db.connect() as db:
                record,_ = groups.describe(groups.metadata(db,self.p,key),flow)
            self.assertTrue(record["reason"])
            run = self.act("start",template=flow["id"],asset=key)
            run = self.act("step",run)
            if run["state"]["done"]["quality"]["warnings"]:
                run = self.act("review",run)
            run = self.act("step",run)
            self.assertEqual(run["state"]["error"]["op"],"absorption")
            self.assertNotIn("absorption",run["state"]["done"])
        flow = self.save(plan(c,windows=[dict(lo=500,hi=509)]))
        key = self.sample(c)
        with self.db.connect() as db:
            self.assertIn("超出",groups.describe(groups.metadata(db,self.p,key),flow)[0]["reason"])

    def test_cross_project_report(self):
        c = CASES[5]
        raw = plan(c,auto=False,windows=[dict(lo=1100,hi=1108,label="P1")])
        raw.update(schema=2,output=[node("layout","absorption_bands",width=110),
                   node("report","layout",kind="comparison"),node("export","report",formats=["html"])])
        f = self.save(raw)
        q = self.db.create("B")["id"]
        items = [dict(project=p,asset=self.sample(c,"%T",p)) for p in (self.p,q)]
        def act(action, **opts):
            return routes.workflow_groups(dict(action=action,project=self.p,template=f["id"],
                asset=items[0]["asset"],**opts))
        key = act("start",items=items)["id"]
        for _ in range(5):
            for row in act("status",group=key)["items"]:
                if row["status"] in ("pending","review"):
                    act("step" if row["status"]=="pending" else "review", group=key,
                        run=row["run"],revision=row["revision"])
        report = act("summary",group=key)
        self.assertEqual(report["completed"],2,report["rows"])
        self.assertEqual([r["吸收窗数"] for r in report["rows"]],[1,1])
        self.assertIsNone(report["mean"])
        result = act("export",group=key,token=report["token"])
        with ZipFile(result["path"]) as package:
            html = package.read("report.html").decode()
            for part in ("吸收窗口明细","P1","积分面积 (A · cm⁻¹)","%T","吸光度版本"):
                self.assertTrue(part in html,part)
            self.assertIn("0002.zip",package.namelist())
