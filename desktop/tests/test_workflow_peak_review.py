from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from server import routes_desktop as routes
from workbench import workflows as wf, batches
from workbench.store import Projects
from workbench.workflow_reports import effective_method
from workbench.workflow_peak_review import eligible


def node(op, source="quality", **options):
    return {"op": op, "from": source, "options": options}


def spec(*nodes):
    return dict(schema=1, channel=0, kind="raman", nodes=[node("quality","source"),*nodes])


class ReviewedFits(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.db = Projects(Path(tmp.name)/"db.sqlite3")
        self.p, self.q = [self.db.create(s)["id"] for s in "PQ"]
        self.a = self.source(self.p)
        self.b = self.source(self.q, 1)
        for target, attr, value in [(routes, "store", self.db), (routes.settings, "data_root", tmp.name)]:
            mock = patch.object(target, attr, return_value=value)
            mock.start()
            self.addCleanup(mock.stop)
        self.flow = self.save("review", spec(node("preprocess", baseline="linear", step=.5),
            node("peaks", "preprocess", distance=1), node("fit", "peaks", shape="gaussian",
            background="none", max_peaks=2, share_width=True)))

    def source(self, project, offset=0):
        content = ("x,y,other\n"+"".join(
            f"{i},{1+.1*i+max(0,10-2*abs(i-15-offset))+max(0,8-abs(i-39))},{i}\n"
            for i in range(61))).encode()
        return self.db.import_file(project, "demo.csv", "raman", content,
                                   conditions={"intensity_unit":"counts"})["id"]

    def save(self, title, raw):
        return routes.workflows(dict(action="save", project=self.p, title=title, spec=raw))

    def step(self, run, action="step", **kwargs):
        return routes.workflows(dict(action=action, project=self.p, run=run["id"],
                                     revision=run["revision"], **kwargs))

    def run_to_review(self, flow=None):
        run = routes.workflows(dict(action="start", project=self.p, asset=self.a,
                                    template=(flow or self.flow)["id"]))
        for _ in range(6):
            if run["state"].get("error") or run["state"].get("peak_review"):
                return run
            run = self.step(run)
        self.fail("No review")

    def test_prepared_selection_checkpoints_replay(self):
        run = self.run_to_review()
        review = run["state"]["peak_review"]
        self.assertEqual([r["x"] for r in review["rows"]], [15,39])
        self.assertEqual([r["reason"] for r in review["rows"]], ["",""])
        paused = self.step(run, "pause")
        run = self.step(paused, "resume")
        self.assertEqual(self.step(run, "status")["state"]["peak_review"],review)
        with self.db.connect() as db:
            wf.verify_state(db,run,restoring=True)
            altered = deepcopy(run)
            altered["state"]["peak_review"]["rows"][0]["x"] = 22
            with self.assertRaisesRegex(ValueError, "摘要不符"):
                wf.verify_state(db,altered,restoring=True)
        with self.assertRaisesRegex(ValueError, "复核"):
            self.step(run)
        for ids in ([], [True], [1,1], [3], [1,2,3]):
            with self.assertRaises(ValueError):
                self.step(run, peak_selection=dict(token=review["token"], ids=ids))
        done = self.step(run, peak_selection=dict(token=review["token"], ids=[2,1]))
        self.assertNotIn("peak_review", done["state"])
        with self.db.connect() as db:
            wf.verify_state(db,done,restoring=True)
        results = done["state"]["done"]
        fit = self.db.result(self.p, results["fit"]["id"])
        p = fit["params"]
        self.assertEqual(p["provenance"]["parent"],results["peaks"]["id"])
        self.assertEqual(p["reviewed_peaks"]["preparation"],results["preprocess"]["id"])
        self.assertEqual(p["reviewed_peaks"]["ids"], [1,2])
        # Peak table prominence uses the nine-sample moving average on the 0.5 grid.
        self.assertEqual([pk["height"] for pk in p["initial_peaks"]], [70/9,62/9])
        # Widths are the discrete peak-table estimates, not analytic model widths.
        observed = self.db.result(self.p,results["peaks"]["id"])["data"]["rows"]
        shared = (observed[0]["fwhm"]+observed[1]["fwhm"])/2
        self.assertEqual([pk["fwhm"] for pk in p["initial_peaks"]], [shared,shared])
        self.assertEqual(p["preparation"]["step"],.5)
        self.assertIn("人工复核峰表",effective_method(fit))
        repeated = routes.project_analyze(dict(project=self.p, asset=self.a, operation="fit", parent=fit["id"]))
        self.assertEqual(repeated["params"]["reviewed_peaks"],p["reviewed_peaks"])
        self.assertEqual(repeated["data"],fit["data"])
        with self.assertRaisesRegex(ValueError,"跨样品"):
            self.db.calculate(self.q,self.b,"fit",p)
        with self.assertRaisesRegex(ValueError,"逐样品"):
            batches.save(self.db,dict(project=self.p,result=fit["id"],title="blocked"))

    def test_upstream_revision_and_channel_binding(self):
        run = self.run_to_review()
        old = run["state"]["peak_review"]
        replace = self.save("changed", spec(node("peaks",distance=1),node("fit","peaks",lo=3,hi=27)))
        updated = self.step(run,"revise",template=replace["id"])
        self.assertNotIn("peak_review",updated["state"])
        self.assertNotIn("peaks",updated["state"]["done"])
        updated = self.step(self.step(updated))
        pending = updated["state"]["peak_review"]
        self.assertEqual(len(pending["rows"]),1)
        self.assertEqual(pending["omitted"],1)
        with self.assertRaisesRegex(ValueError,"不一致"):
            self.step(updated,peak_selection=dict(token=old["token"],ids=[1]))
        with self.db.connect() as db:
            db.execute("UPDATE results SET params=json_set(params,'$.channel',1) WHERE id=?",(pending["result"],))
        rejected = self.step(updated,peak_selection=dict(token=pending["token"],ids=[1]))
        self.assertIn("来源校验失败",rejected["state"]["error"]["message"])
        self.assertNotIn("fit",rejected["state"]["done"])

    def test_raw_table_and_old_template(self):
        raw = self.save("raw", spec(node("peaks",distance=1),node("fit","peaks",shape="gaussian")))
        run = self.run_to_review(raw)
        review = run["state"]["peak_review"]
        saved = self.step(run,peak_selection=dict(token=review["token"],ids=[2]))
        fit = self.db.result(self.p,saved["state"]["done"]["fit"]["id"])
        self.assertNotIn("preparation",fit["params"])
        self.assertEqual(fit["params"]["initial_peaks"][0]["center"],39)
        previous = self.save("old",spec(node("peaks",distance=1),node("fit",max_peaks=1)))
        reopen = routes.workflows(dict(action="list",project=self.p))
        self.assertIn(previous, reopen["templates"])
        r = routes.workflows(dict(action="start",project=self.p,asset=self.a,template=previous["id"]))
        for _ in range(3):
            r=self.step(r)
        self.assertIn("fit",r["state"]["done"])
        self.assertNotIn("peak_review",r["state"])

    def test_invalid_and_unresolved(self):
        for bad in (dict(initial_peaks=[dict(center=1,height=4,fwhm=3)]),dict(distance=3),dict(threshold=2)):
            with self.assertRaisesRegex(ValueError,"复核峰表"):
                wf.validate(spec(node("peaks"),node("fit","peaks",**bad)))
        for width in (None,0,-1,float("nan"),12):
            self.assertTrue(eligible(dict(x=2,prominence=9,fwhm=width),range(5),[0,2,9,2,0],0,4))
        self.assertIn("单点",eligible(dict(x=2,prominence=9,fwhm=1),range(5),[0,2,9,2,0],0,4))
        failed=self.run_to_review(self.save("empty",spec(node("peaks"),node("fit","peaks",lo=22,hi=32))))
        self.assertIn("没有可用",failed["state"]["error"]["message"])
        self.assertNotIn("fit",failed["state"]["done"])

    def test_each_group_member_must_review_own_peaks(self):
        initial = routes.workflow_groups(dict(project=self.p,action="start",template=self.flow["id"],
            asset=self.a,items=[dict(project=self.p,asset=self.a),dict(project=self.q,asset=self.b)]))
        def act(item, action="step", **extras):
            return routes.workflow_groups(dict(project=self.p, group=initial["id"], action=action,
                run=item["run"],revision=item["revision"],**extras))
        tokens=[]
        for item in initial["items"]:
            for _ in range(4):
                item=act(item)
            self.assertTrue(item["needs_peaks"])
            self.assertEqual(item["status"],"review")
            review=act(item,"peak_candidates")
            if tokens:
                with self.assertRaisesRegex(ValueError,"不一致"):
                    act(item,peak_selection=dict(token=tokens[0],ids=[1]))
            tokens.append(review["token"])
            finished=act(item,peak_selection=dict(token=review["token"],ids=[1]))
            self.assertEqual(finished["status"],"done")
            fit=self.db.result(item["project"],finished["results"]["fit"])
            self.assertEqual(fit["params"]["reviewed_peaks"]["result"],item["results"]["peaks"])
