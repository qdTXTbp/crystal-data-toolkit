"""UV–Vis workflow integration with explicit per-run confirmation on synthetic spectra."""
from hashlib import sha256
from io import BytesIO
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from server import routes_desktop as routes
from test_workflows import node, spec
from workbench import archive, colorimetry as cie
from workbench.store import Projects, pack

OPTIONS = dict(illuminant="D65", observer="2", unit="percent", range="full")


def graph(options=None, *, report=False):
    raw = spec("uvvis", node(cie.OP, **(OPTIONS if options is None else options)))
    raw["channel"] = 1
    if report:
        raw.update(schema=2, output=[
            node("layout", cie.OP, width=100),
            node("report", "layout", kind="experiment"),
            node("export", "report", formats=["html"])])
    return raw


def confirm(review, path_mm):
    return dict(token=review["token"], confirmed=True, path_mm=path_mm)


class WorkflowColor(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = Projects(self.root/"study.db")
        self.p = self.db.create("synthetic")["id"]
        self.a = self.source(self.p, path=2.5)
        for mock in (patch.object(routes, "store", side_effect=lambda: self.db),
                     patch.object(routes.settings, "data_root", return_value=self.root)):
            mock.start()
            self.addCleanup(mock.stop)

    def source(self, project, *, path=None, fraction=False):
        # The reference channel is deliberately different from the selected one.
        scale = 100 if fraction else 1
        content = ("nm,monitor,T\n"+"".join(
            f"{x},{(87-(x-360)/50)/scale:.6f},{(20+(x-360)/10)/scale:.6f}\n"
            for x in range(360, 831))).encode()
        conditions = dict(intensity_unit="fraction" if fraction else "%T")
        if path is not None:
            conditions["path_mm"] = path
        return self.db.import_file(project, "transmission.csv", "uvvis", content,
                                   conditions=conditions)["id"]

    def act(self, action, run=None, **extra):
        body = dict(action=action, project=self.p)
        if run:
            body.update(run=run["id"], revision=run["revision"])
        return routes.workflows({**body, **extra})

    def pending(self, options=None, *, asset=None, report=False):
        flow = self.act("save", title="CIE", spec=graph(options, report=report))
        run = self.act("start", template=flow["id"], asset=asset or self.a)
        checked = self.act("step", run)
        self.assertEqual(set(checked["state"]["done"]), {"quality"})
        self.assertFalse(checked["state"]["done"]["quality"]["warnings"])
        run = self.act("step", checked)
        self.assertEqual(set(run["state"]["done"]), {"quality"})
        self.assertIn("color_review", run["state"])
        return run

    def check_review(self, review, project, asset, options, path):
        record = self.db.asset(project, asset)
        expected = dict(options, channel=1, channel_label=json.loads(record["metadata"])["channels"][1],
                        source_sha256=sha256(record["content"]).hexdigest(), path_mm=path)
        self.assertEqual({k:review[k] for k in expected}, expected)
        self.assertIsInstance(review["token"], str)
        self.assertTrue(review["token"])
        self.assertIsNot(review.get("confirmed"), True)

    def check_direct(self, project, asset, result, run, options, path):
        # Compare against the existing direct calculator, including its reference
        # table versions, wavelength grid, integration terms and numerical warnings.
        params, data = cie.calculate(self.db.asset(project, asset),
                                     dict(options, channel=1, path_mm=path, confirmed=True))
        record = self.db.result(project, result)
        self.assertEqual(record["asset"], asset)
        self.assertEqual(record["operation"], cie.OP)
        self.assertEqual(record["data"], data)
        self.assertEqual({k:record["params"][k] for k in params}, params)
        proof = record["params"]["provenance"]
        self.assertEqual(proof["reference_library"], params["references"])
        self.assertEqual(proof["workflow"]["node"], cie.OP)
        self.assertEqual(proof["workflow"]["run"], run)
        self.assertEqual(proof["inputs"][0]["id"], asset)
        self.assertEqual(proof["output_sha256"], sha256(pack(data).encode()).hexdigest())
        return record

    def test_closed_template_options_and_edges(self):
        for lamp, observer, unit, span in product(("A","D50","D65"), ("2","10"),
                                                  ("percent","fraction"), ("full","visible")):
            options = dict(illuminant=lamp, observer=observer, unit=unit, range=span)
            raw = graph(options)
            self.assertEqual(self.act("validate", spec=raw)["spec"], raw)
        illegal = []
        for field in OPTIONS:
            missing = OPTIONS.copy()
            del missing[field]
            illegal.append(graph(missing))
            illegal.extend(graph({**OPTIONS, field:v}) for v in (None, False, [], {}, 2, "", "unknown"))
        for field, value in (("confirmed",True),("confirmed",False),("path_mm",2.5),
                             ("channel",1),("references",[]),("token","cached")):
            illegal.append(graph({**OPTIONS,field:value}))
        for kind in ("raman","ir","xrd","gem","structure","table"):
            illegal.append(spec(kind,node(cie.OP,**OPTIONS)))
        for upstream, params in (("preprocess",{}),("peaks",{}),("absorption",dict(unit="percent"))):
            illegal.append(spec("uvvis",node(upstream,**params),node(cie.OP,upstream,**OPTIONS)))
        for raw in illegal:
            with self.subTest(spec=raw), self.assertRaises(ValueError):
                self.act("save", title="invalid", spec=raw)
        self.assertEqual(self.act("list")["templates"], [])

    def test_single_requires_current_token_explicit_confirmation_and_consistent_path(self):
        run = self.pending()
        review = run["state"]["color_review"]
        self.check_review(review, self.p, self.a, OPTIONS, 2.5)
        good = confirm(review, 2.5)
        failed = [{}, {"color_confirmation": None},
                  *({"color_confirmation": {k:v for k,v in good.items() if k!=field}} for field in good)]
        for field, value in (("token","wrong"),("confirmed",False),("confirmed",1),
                             ("path_mm",2.7),("path_mm",True),("path_mm","2.5"),
                             ("path_mm",float("nan")),("path_mm",float("inf"))):
            failed.append({"color_confirmation": {**good,field:value}})
        for body in failed:
            with self.subTest(body=body):
                with self.assertRaises(ValueError):
                    self.act("step",run,**body)
                self.assertEqual(self.act("status",run),run)
                self.assertEqual(self.db.overview(self.p)["results"],[])
        done = self.act("step",run,color_confirmation=good)
        self.assertFalse(done["state"].get("color_review"))
        key = done["state"]["done"][cie.OP]["id"]
        self.check_direct(self.p,self.a,key,run["id"],OPTIONS,2.5)
        with self.assertRaises(ValueError):
            self.act("step",run,color_confirmation=good)
        self.assertEqual(len(self.db.overview(self.p)["results"]),1)
        self.assertEqual(self.act("list")["templates"][0]["spec"],graph())

    def test_unrecorded_path_fraction_and_visible_range_after_pause_and_restore(self):
        options = dict(illuminant="A", observer="10", unit="fraction", range="visible")
        asset = self.source(self.p,fraction=True)
        run = self.pending(options,asset=asset)
        review = run["state"]["color_review"]
        self.check_review(review,self.p,asset,options,None)
        paused = self.act("pause",run)
        with self.assertRaises(ValueError):
            self.act("step",paused,color_confirmation=confirm(review,1.25))
        path = Path(archive.backup(self.db,self.root)["path"])
        self.db = Projects(Path(archive.restore(path,self.root)["path"])/"项目"/"projects.sqlite3")
        self.assertEqual(self.act("status",paused),paused)
        run = self.act("resume",paused)
        current = run["state"]["color_review"]
        self.check_review(current,self.p,asset,options,None)
        for path in (None,0,-1,True,"1.25",1e6):
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.act("step",run,color_confirmation=confirm(current,path))
        self.assertFalse(self.db.overview(self.p)["results"])
        done = self.act("step",run,color_confirmation=confirm(current,1.25))
        key = done["state"]["done"][cie.OP]["id"]
        result = self.check_direct(self.p,asset,key,run["id"],options,1.25)
        self.assertEqual(result["data"]["metrics"]["积分点数"],401)
        self.assertIn("截断估算",result["data"]["summary"])
        self.assertIsNone(json.loads(self.db.asset(self.p,asset)["metadata"])["conditions"].get("path_mm"))

    def test_revision_invalidates_old_review_without_discarding_quality(self):
        run = self.pending()
        old = run["state"]["color_review"]
        changed = dict(OPTIONS,illuminant="D50")
        new = self.act("save",title="CIE",base=run["template"],spec=graph(changed))
        run = self.act("revise",run,template=new["id"])
        self.assertFalse(run["state"].get("color_review"))
        self.assertEqual(set(run["state"]["done"]),{"quality"})
        run = self.act("step",run)
        fresh = run["state"]["color_review"]
        self.check_review(fresh,self.p,self.a,changed,2.5)
        self.assertNotEqual(fresh["token"],old["token"])
        with self.assertRaises(ValueError):
            self.act("step",run,color_confirmation=confirm(old,2.5))
        self.assertFalse(self.db.overview(self.p)["results"])
        done = self.act("step",run,color_confirmation=confirm(fresh,2.5))
        self.check_direct(self.p,self.a,done["state"]["done"][cie.OP]["id"],run["id"],changed,2.5)

    def test_group_confirms_each_run_even_for_identical_file_hashes(self):
        q = self.db.create("second")["id"]
        b = self.source(q)
        flow = self.act("save",title="group",spec=graph())
        group = routes.workflow_groups(dict(action="start",project=self.p,asset=self.a,
            template=flow["id"],items=[dict(project=self.p,asset=self.a),dict(project=q,asset=b)]))
        def act(row=None, **extra):
            body = dict(project=self.p,group=group["id"],action="step" if row else "status")
            if row:
                body.update(run=row["run"],revision=row["revision"])
            return routes.workflow_groups({**body,**extra})
        first,second = [act(act(row)) for row in group["items"]]
        for row,path in ((first,2.5),(second,None)):
            self.assertEqual(row["status"],"review")
            self.check_review(row["color_review"],row["project"],row["asset"],OPTIONS,path)
        a_review, b_review = first["color_review"],second["color_review"]
        self.assertEqual(a_review["source_sha256"], b_review["source_sha256"])
        self.assertNotEqual(a_review["token"],b_review["token"])
        with self.assertRaises(ValueError):
            act(second,color_confirmation=confirm(a_review,1.5))
        with self.assertRaises(ValueError):
            act(first,color_confirmation=confirm(a_review,1.5))
        self.assertFalse(self.db.overview(self.p)["results"])
        self.assertFalse(self.db.overview(q)["results"])
        finished = act(first,color_confirmation=confirm(a_review,2.5))
        self.assertEqual(finished["status"],"done")
        self.check_direct(self.p,self.a,finished["results"][cie.OP],first["run"],OPTIONS,2.5)
        pending = act()["items"][1]
        self.assertEqual(pending["status"],"review")
        self.assertEqual(pending["color_review"],b_review)
        self.assertFalse(self.db.overview(q)["results"])
        finished = act(pending,color_confirmation=confirm(b_review,1.5))
        self.assertEqual([v["status"] for v in act()["items"]],["done","done"])
        self.check_direct(q,b,finished["results"][cie.OP],second["run"],OPTIONS,1.5)

    def test_report_uses_archived_colorimetry_record_and_integration_table(self):
        run = self.pending(report=True)
        run = self.act("step",run,color_confirmation=confirm(run["state"]["color_review"],2.5))
        result = run["state"]["done"][cie.OP]["id"]
        args = dict(project=self.p,single=run["id"])
        summary = routes.workflow_groups(dict(args,action="summary"))
        self.assertEqual(summary["operation"],cie.OP)
        row = summary["rows"][0]
        self.assertEqual(row["结果"],result)
        self.assertEqual((row["光源"],row["观察者"],row["光程 (mm)"]),("D65","2°",2.5))
        self.assertEqual(summary["n"],0)
        actual = self.db.result(self.p,result)["data"]["colorimetry"]
        self.assertEqual([row[k] for k in ("X","Y","Z")],actual["xyz"])
        self.assertEqual([row[k] for k in ("L*","a*","b*")],actual["lab"])
        out = routes.workflow_groups(dict(args,action="export",token=summary["token"]))
        with ZipFile(out["path"]) as bundle:
            self.assertIn("D65",bundle.read("report.html").decode())
            with ZipFile(BytesIO(bundle.read("0001.zip"))) as package:
                self.assertEqual(json.loads(package.read("record.json"))["id"],result)
                self.assertEqual(len(package.read("cie-integration.csv").splitlines()),472)
