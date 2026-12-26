"""Reviewed batch plans, retry sub-sets and non-destructive resume across restarts."""
import json
from unittest.mock import patch

from test_spectrum_workspace import WorkspaceCase, recipe, synthetic
from workbench.store import Projects, pack


class BatchPlans(WorkspaceCase):
    def setUp(self):
        super().setUp()
        self.second = self.db.import_file(self.project, "乙.csv", "uvvis", synthetic(3))["id"]
        self.third = self.db.import_file(self.project, "丙.csv", "uvvis", synthetic(7))["id"]
        base = self.db.calculate(self.project, self.asset, "peaks", {})
        self.template = self.request("save", result=base["id"], title="峰表")["id"]

    def request(self, action, **fields):
        body = dict(project=self.project, action=action)
        body.update(fields)
        return json.loads(pack(self.routes.project_batch(body)))

    def plan(self, assets, **updates):
        return self.request("plan", **{"template": self.template, "assets": assets, **updates})

    def submit(self, plan, **overrides):
        payload = {k: plan[k] for k in ("intent", "template", "from_job", "review_sha256")}
        payload["assets"] = [item["id"] for item in plan["items"]]
        return self.request("submit", **{**payload, **overrides})

    def step(self, job, plan, n=0):
        row = plan["items"][n]
        fields = {k: row[k] for k in ("id", "proof_sha256")}
        return self.request("step", job=job["id"], intent=plan["intent"],
                            from_job=plan["from_job"], reviewed_item=fields)

    def change(self, asset, key, value):
        obj = self.db.asset(self.project, asset)
        info = json.loads(obj["metadata"])
        info["conditions"][key] = value
        with self.db.connect() as db:
            db.execute("UPDATE assets SET metadata=? WHERE id=?", (pack(info), asset))

    def test_exact_order_units_and_no_write_without_matching_review(self):
        with patch("shutil.disk_usage", side_effect=OSError("unknown")):
            plan = self.plan([self.third, self.second])
        self.assertIsNone(plan["free_bytes"])
        self.assertEqual(plan["expected_records"], 2)
        self.assertEqual([r["name"] for r in plan["items"]], ["丙.csv", "乙.csv"])
        for item in plan["items"]:
            self.assertEqual(item["range"], [300, 800])
            self.assertEqual(item["channel"], 0)
            self.assertEqual(item["sha256"], self.db.asset(self.project, item["id"])["sha256"])
        for ids in ([], [self.third], [self.third, self.third], [self.second, self.third]):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                self.submit(plan, assets=ids)
        with self.assertRaises(ValueError):
            self.submit(plan, review_sha256=None)
        self.change(self.third, "point", "P2")
        with self.assertRaisesRegex(ValueError, "发生变化"):
            self.submit(plan)
        self.assertEqual(self.request("list")["jobs"], [])

    def test_retry_one_preserves_failed_and_successful_items(self):
        plan = self.plan([self.third, self.asset, self.second])
        job = self.submit(plan)
        with patch.object(self.db, "calculate", side_effect=ValueError("过载 · 模拟失败")):
            self.step(job, plan)
            self.step(job, plan, 1)
        original = self.step(job, plan, 2)
        self.assertEqual([v["status"] for v in original["items"]], ["failed", "failed", "done"])
        with self.assertRaisesRegex(ValueError, "成功项"):
            self.plan([self.second], intent="retry", from_job=job["id"])
        retry = self.plan([self.third], intent="retry", from_job=job["id"])
        self.assertIn("模拟失败", retry["items"][0]["previous"]["error"])
        fresh = self.submit(retry)
        self.assertNotEqual(fresh["id"], job["id"])
        done = self.step(fresh, retry)
        self.assertEqual(len(done["items"]), 1)
        self.assertEqual(done["items"][0]["status"], "done", done)
        row = self.db.result(self.project, done["items"][0]["result"])
        proof = row["params"]["provenance"]["batch"]
        self.assertEqual(proof["source"]["job"], job["id"])
        self.assertEqual(proof["source"]["status"], "failed")
        self.assertEqual(proof["proof_sha256"], retry["items"][0]["proof_sha256"])
        self.assertEqual(self.request("status", job=job["id"]), original)
        catalog = self.request("list")
        self.assertEqual(catalog["plan_protocol"], 1)
        self.assertEqual([r["failed"] for r in catalog["jobs"]], [0, 2])
        self.assertEqual([r["done"] for r in catalog["jobs"]], [1, 1])

    def test_cancel_pending_copy_and_resume_after_reopen(self):
        plan = self.plan([self.asset, self.second, self.third])
        job = self.submit(plan)
        self.step(job, plan)
        with patch.object(self.routes, "store", return_value=Projects(self.db.path)):
            with self.assertRaisesRegex(ValueError, "剩余"):
                self.plan([self.third], intent="resume", from_job=job["id"])
            resume = self.plan([self.second, self.third], intent="resume", from_job=job["id"])
            reopened = self.submit(resume)
            self.assertEqual(job["id"], reopened["id"])
            with self.assertRaisesRegex(ValueError, "次序"):
                self.step(job, resume, 1)
            self.step(job, resume)
            final = self.request("cancel", job=job["id"])
            self.assertEqual([v["status"] for v in final["items"]], ["done", "done", "cancelled"])
            self.step(job, resume, 1)
            self.assertEqual(self.request("status", job=job["id"]), final)
            copy = self.plan([self.asset, self.third], intent="copy", from_job=job["id"])
            new = self.submit(copy)
            self.assertNotEqual(new["id"], final["id"])
            self.assertEqual([r["asset"] for r in new["items"]], [self.asset, self.third])
            self.assertEqual(len(self.db.overview(self.project)["results"]), 3)

    def test_scoped_two_stage_freezes_exact_method_and_raw_units(self):
        prep = self.preview("preprocess", [380, 630], dict(baseline="linear", normalize="max", spikes="none"))
        origin = self.archive(self.preview("peaks", [400, 600], preparation=recipe(prep)))
        key = self.request("save", result=origin["result"], title="带基线的选区")["id"]
        plan = self.plan([self.second], template=key)
        item, = plan["items"]
        self.assertEqual((item["range"], item["preparation_range"]), ([400, 600], [380, 630]))
        self.assertEqual((item["x_unit"], item["y_unit"]), ("nm", "counts"))
        self.assertEqual(plan["expected_records"], 2)
        job = self.submit(plan)
        done = self.step(job, plan)
        self.assertEqual(done["items"][0]["status"], "done", done)
        result = self.db.result(self.project, done["items"][0]["result"])
        self.assertEqual(result["params"]["workspace"]["range"], [400, 600])
        trace = result["params"]["provenance"]
        self.assertEqual(trace["batch"]["method_sha256"], plan["method_sha256"])
        parent = self.db.result(self.project, trace["parent"])
        self.assertEqual(parent["params"]["workspace"]["range"], [380, 630])
        self.assertEqual([r["x"] for r in result["data"]["rows"]], [453, 553])

    def test_post_submission_and_inflight_input_changes_fail_without_inserting(self):
        plan = self.plan([self.second, self.third])
        job = self.submit(plan)
        self.change(self.second, "point", "Changed after review")
        first = self.step(job, plan)
        self.assertEqual(first["items"][0]["status"], "failed")
        calculate = self.db.calculate
        def changed(*args, **kw):
            self.change(self.third, "point", "Changed during analysis")
            return calculate(*args, **kw)
        with patch.object(self.db, "calculate", side_effect=changed):
            second = self.step(job, plan, 1)
        self.assertEqual(second["items"][1]["status"], "failed", second)
        self.assertEqual(len(self.db.overview(self.project)["results"]), 1)

    def test_mismatched_project_template_or_subset_refused(self):
        plan = self.plan([self.second])
        job = self.submit(plan)
        second = self.db.create("另一样品")["id"]
        with self.assertRaises((LookupError, ValueError)):
            self.plan([self.second], project=second, intent="copy", from_job=job["id"])
        with self.assertRaisesRegex(ValueError, "不在来源"):
            self.plan([self.third], intent="copy", from_job=job["id"])
        with self.assertRaisesRegex(ValueError, "隐含"):
            self.plan([self.second], from_job=job["id"])
        result = self.db.overview(self.project)["results"][0]
        other = self.request("save", title="峰表", result=result["id"])["id"]
        with self.assertRaisesRegex(ValueError, "模板版本"):
            self.plan([self.second], template=other, intent="copy", from_job=job["id"])
        self.assertEqual(len(self.request("list")["jobs"]), 1)


    def test_job_details_are_read_only_and_not_an_implicit_calculation(self):
        plan = self.plan([self.asset, self.second])
        job = self.submit(plan)
        complete = self.step(job, plan)
        with patch.object(self.db, "calculate", side_effect=AssertionError("Unexpected compute")):
            detail = self.request("status", job=job["id"], details=True)
        self.assertNotIn("spec", complete)
        self.assertEqual(detail["spec"]["operation"], "peaks")
        self.assertEqual(detail["items"][0]["method_sha256"], plan["method_sha256"])
        self.assertTrue(detail["items"][0]["output_sha256"])
        self.assertEqual(self.request("status", job=job["id"]), complete)
        with self.db.connect() as conn:
            conn.execute("UPDATE method_templates SET spec='broken' WHERE id=?", (self.template,))
        self.assertIsNone(self.request("list")["jobs"][0]["operation"])
        self.assertEqual(self.request("status", job=job["id"]), complete)

