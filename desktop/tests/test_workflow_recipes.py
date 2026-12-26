"""Workflow input, history and failed-node regression on isolated synthetic spectra."""
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from test_spectrum_workspace import WorkspaceCase, recipe, synthetic
from workbench import archive, batches, workflows
from workbench.store import Projects


class RecipeTests(WorkspaceCase):
    def wf(self, action, run=None, **kw):
        body = dict(project=self.project, asset=self.asset, asset_sha256=self.source["sha256"], action=action)
        if run:
            body.update(run=run["id"], revision=run["revision"])
        return self.routes.workflows({**body, **kw})

    def by_result(self, key):
        record = self.db.result(self.project, key)
        p = record["params"]["provenance"]
        return dict(result=key, result_sha256=p["output_sha256"], version=p["version"])

    def start(self, template):
        run = self.wf("step", self.wf("start", template=template["id"]))
        if run["state"]["done"]["quality"]["warnings"]:
            run = self.wf("review", run)
        return run

    def test_frozen_fit_with_preparation_stays_scoped_and_requires_explicit_run(self):
        prep = self.preview("preprocess", [300, 800], dict(spikes="none", baseline="linear"))
        trial = self.preview("fit", [420, 490], dict(shape="gaussian", max_peaks=1), preparation=recipe(prep))
        key = self.archive(trial)["result"]
        before = self.db.overview(self.project)
        request = self.by_result(key)
        plan = self.wf("draft_method", **request)
        self.assertEqual(plan["target"]["sha256"], self.source["sha256"])
        self.assertEqual(plan["spec"]["basis"]["limits"], [300, 800])
        self.assertEqual(plan["spec"]["basis"]["result_sha256"], request["result_sha256"])
        self.assertEqual(plan["nodes"][-1], dict(op="fit", parent="preprocess", limits=[420, 490], points=71))
        self.assertEqual(plan["planned_results"], 2)
        self.assertEqual(self.wf("preflight", spec=plan["spec"])["nodes"], plan["nodes"])
        self.assertFalse(self.wf("list")["runs"])
        self.assertEqual(before, self.db.overview(self.project))
        for args in [dict(request, result_sha256="a" * 64), dict(request, version=9),
                     dict(request, asset_sha256="b" * 64)]:
            with self.assertRaises(ValueError):
                self.wf("draft_method", **args)
        flow = self.wf("save", title="fit", spec=plan["spec"])
        run = self.start(flow)
        run = self.wf("step", self.wf("step", run))
        item = run["state"]["done"]["fit"]
        record = self.db.result(self.project, item["id"])
        self.assertAlmostEqual(record["data"]["rows"][0]["center"], 450, delta=.1)
        self.assertEqual(record["params"]["provenance"]["parent"], run["state"]["done"]["preprocess"]["id"])
        self.assertEqual([record["params"][k] for k in ["lo", "hi"]], [420, 490])
        self.assertNotEqual(item["id"], key)
        self.assertEqual(self.db.asset(self.project, self.asset)["content"], self.original)

    def test_method_template_and_partial_input_rejection(self):
        full = self.archive(self.preview("peaks", [300, 800], dict(baseline="linear")))
        saved = batches.save(self.db, dict(project=self.project, result=full["result"], title="peaks"))
        self.assertEqual(self.wf("method_catalog")["methods"][0]["id"], saved["id"])
        draft = self.wf("draft_method", template=saved["id"])
        self.assertEqual(draft["spec"]["nodes"][-1]["options"]["baseline"], "linear")
        self.assertEqual(draft["target"]["points"], 501)
        for op in ["preprocess", "peaks"]:
            partial = self.archive(self.preview(op, [400, 600]))
            for args in [self.by_result(partial["result"]), dict(template=batches.save(
                    self.db, dict(project=self.project, result=partial["result"], title=op))["id"])]:
                with self.assertRaisesRegex(ValueError, "选区"):
                    self.wf("draft_method", **args)
        flow = self.wf("save", title="full", spec=draft["spec"])
        bad = self.db.import_file(self.project, "different.csv", "uvvis", synthetic().replace(b"counts", b"cps"))
        with self.assertRaisesRegex(ValueError, "通道|单位|映射"):
            self.wf("start", template=flow["id"], asset=bad["id"],
                    asset_sha256=self.db.asset(self.project, bad["id"])["sha256"])
        altered = deepcopy(draft["spec"])
        altered["channel"] = 1
        with self.assertRaisesRegex(ValueError, "通道"):
            self.wf("save", title="wrong", spec=altered)
        self.assertFalse(self.wf("list")["runs"])

    def test_template_reuse_on_second_scan_checks_the_unit_and_stays_read_only(self):
        prep = self.archive(self.preview("preprocess", [300, 800], dict(spikes="none", smooth="sg", window=7)))
        saved = batches.save(self.db, dict(project=self.project, title="smooth", result=prep["result"]))
        second = self.db.create("second")["id"]
        def transfer(raw):
            item = self.db.import_file(second, "B.csv", "uvvis", raw)
            return self.wf("draft_method", template=saved["id"], project=second, asset=item["id"],
                           asset_sha256=self.db.asset(second, item["id"])["sha256"])
        draft = transfer(synthetic(10))
        self.assertEqual(draft["target"]["unit"], "counts")
        self.assertEqual(draft["target"]["project"], second)
        self.assertNotEqual(draft["target"]["sha256"], draft["spec"]["basis"]["source_sha256"])
        for raw in [synthetic(10).replace(b"counts", b"cps"), synthetic(10).replace(b" (counts)", b""),
                    b"\n".join(synthetic(10).splitlines()[:201])]:
            with self.assertRaises(ValueError):
                transfer(raw)
        self.assertEqual(self.db.overview(second)["results"], [])
        self.assertFalse(self.wf("list", project=second)["runs"])

    def test_failure_retries_exact_step_keeps_upstream_and_compares_runs(self):
        record = self.db.calculate(self.project, self.asset, "preprocess", dict(spikes="none"))
        spec = self.wf("draft_method", **self.by_result(record["id"]))["spec"]
        spec["nodes"].append({"op": "peaks", "from": "preprocess", "options": {"distance": 9}})
        flow = self.wf("save", title="workflow", spec=spec)
        run = self.wf("step", self.start(flow))
        first = run["state"]["done"]["preprocess"]["id"]
        with patch.object(self.db, "calculate", side_effect=ValueError("synthetic interruption")):
            failed = self.wf("step", run)
        self.assertEqual(failed["state"]["error"]["op"], "peaks")
        self.assertEqual(self.wf("list")["runs"][0]["failed"], "peaks")
        self.assertEqual(failed["state"]["failures"][0]["upstream"]["preprocess"], first)
        for args in [dict(node="fit"), dict(node="peaks", revision=1), dict(node="peaks", asset_sha256="x")]:
            with self.assertRaises(ValueError):
                self.wf("retry", failed, **args)
        self.assertEqual(self.wf("status", failed), failed)
        cancelled = self.wf("cancel", failed)
        with self.assertRaises(ValueError):
            self.wf("retry", cancelled, node="peaks")
        resumed = self.wf("resume", cancelled)
        retry = self.wf("retry", resumed, node="peaks")
        self.assertNotIn("error", retry["state"])
        self.assertEqual(retry["state"]["done"]["preprocess"]["id"], first)
        self.assertEqual(len(retry["state"]["failures"]), 1)
        with self.assertRaises(ValueError):
            self.wf("retry", retry, node="peaks")
        other = self.start(flow)
        self.assertEqual(set(other["state"]["done"]), {"quality"})
        history = self.wf("inspect_runs", runs=[run["id"], other["id"]])["records"]
        self.assertEqual(history[0]["attempts"][0]["options"], dict(distance=9))
        self.assertEqual(history[0]["versions"]["preprocess"]["result"], first)
        self.assertEqual(history[0]["unit"], "counts")
        self.assertIn("counts", history[0]["channel_name"])
        self.assertFalse(history[1]["versions"])
        with self.assertRaises(ValueError):
            self.wf("inspect_runs", runs=[other["id"], other["id"]])
        wrong = self.db.create("other")["id"]
        with self.assertRaises(ValueError):
            self.wf("inspect_runs", project=wrong, runs=[other["id"]])
        original_backup = Path(archive.backup(self.db, self.root)["path"])
        recovered = Projects(Path(archive.restore(original_backup, self.root)["path"]) / "项目" / "projects.sqlite3")
        restored = workflows.handle(recovered, dict(action="inspect_runs", project=self.project,
                                                    runs=[run["id"], other["id"]]))
        self.assertEqual(restored["records"], history)
        self.assertEqual(recovered.asset(self.project, self.asset)["content"], self.original)
        altered = deepcopy(retry)
        altered["state"]["failures"][0]["upstream"]["preprocess"] = "missing"
        with self.db.connect() as db, self.assertRaisesRegex(ValueError, "上游"):
            workflows.verify_state(db, altered)

    def test_checked_group_manifest_uses_only_selected_sources_and_rejects_stale_rows(self):
        result = self.db.calculate(self.project, self.asset, "preprocess", dict(spikes="none"))
        spec = self.wf("draft_method", **self.by_result(result["id"]))["spec"]
        flow = self.wf("save", title="group", spec=spec)
        second = self.db.import_file(self.project, "other.csv", "uvvis", synthetic(10))["id"]
        third = self.db.import_file(self.project, "unused.csv", "uvvis", synthetic(5))["id"]
        def group(action, **options):
            return self.routes.workflow_groups(dict(project=self.project, asset=self.asset,
                                                     template=flow["id"], action=action, **options))
        listing = group("catalog")
        self.assertEqual(listing["review"], "source-v1")
        self.assertEqual(len(listing["items"]), 3)
        self.assertTrue(all(not row["reason"] and row["unit"] == "counts" for row in listing["items"]))
        picked = [{k: row[k] for k in ["asset", "project", "review"]} for row in listing["items"]
                  if row["asset"] != third]
        stale = deepcopy(picked)
        stale[-1]["review"] = picked[0]["review"]
        with self.assertRaisesRegex(ValueError, "核对后"):
            group("start", items=stale, review=listing["review"])
        self.assertEqual(group("list")["groups"], [])
        batch = group("start", items=picked, review=listing["review"])
        self.assertEqual([r["asset"] for r in batch["items"]], [self.asset, second])
        self.assertTrue(all(r["steps"] == 0 for r in batch["items"]))
        self.assertNotIn(third, [r["asset"] for r in batch["items"]])

    def legacy_failure(self):
        spec = dict(schema=1, kind="uvvis", channel=0, nodes=[
            {"op": "quality", "from": "source", "options": {}},
            {"op": "preprocess", "from": "quality", "options": {"spikes": "none"}},
            {"op": "peaks", "from": "preprocess", "options": {"distance": 550}},
        ])
        flow = self.wf("save", title="legacy", spec=spec)
        run = self.wf("step", self.start(flow))
        failed = self.wf("step", run)
        self.assertEqual(failed["state"]["error"]["op"], "peaks")
        # Reconstruct a v5.1 task without a failure log in the isolated DB.
        with self.db.connect() as db:
            db.execute("UPDATE workflow_runs SET state=json_remove(state,'$.failures') WHERE id=?", (failed["id"],))
        return flow, spec, failed

    def test_legacy_retry_records_both_failures_without_writing_during_inspection(self):
        _, _, failed = self.legacy_failure()
        attempts = self.wf("inspect_runs", runs=[failed["id"]])["records"][0]["attempts"]
        self.assertEqual(len(attempts), 1)
        self.assertEqual(attempts[0]["updated"], failed["updated"])
        with self.db.connect() as db:
            stored = workflows.read(db, self.project, failed["id"])
            self.assertNotIn("failures", stored["state"])
            self.assertEqual(stored["revision"], failed["revision"])
        retry = self.wf("retry", failed, node="peaks")
        attempts = retry["state"]["failures"]
        self.assertEqual([a["revision"] for a in attempts], [failed["revision"] - 1, failed["revision"]])
        self.assertEqual(attempts[0]["upstream"], attempts[1]["upstream"])

    def test_legacy_revision_keeps_and_checks_original_upstream_even_after_replacing_it(self):
        flow, spec, failed = self.legacy_failure()
        original = failed["state"]["done"]["preprocess"]["id"]
        spec["nodes"][1]["options"]["baseline"] = "linear"
        spec["nodes"][2]["options"]["distance"] = 10
        fixed = self.wf("save", base=flow["id"], title="legacy", spec=spec)
        revised = self.wf("revise", failed, template=fixed["id"])
        self.assertNotIn("preprocess", revised["state"]["done"])
        self.assertEqual(revised["state"]["failures"][0]["upstream"], {"preprocess": original})
        resumed = self.wf("step", revised)
        record = self.wf("inspect_runs", runs=[resumed["id"]])["records"][0]
        self.assertNotEqual(record["versions"]["preprocess"]["result"], original)
        self.assertEqual(record["attempts"][0]["upstream"]["preprocess"], original)
        missing = deepcopy(resumed)
        missing["state"]["failures"][0]["upstream"] = {}
        with self.db.connect() as db, self.assertRaisesRegex(ValueError, "上游"):
            workflows.verify_state(db, missing)
        with self.db.connect() as db:
            db.execute("UPDATE results SET data='{}' WHERE id=?", (original,))
        with self.assertRaisesRegex(ValueError, "上游归档内容已改变"):
            self.wf("inspect_runs", runs=[resumed["id"]])

    def test_revision_preserves_failed_options_and_only_invalidates_changed_branch(self):
        raw = dict(schema=1, kind="uvvis", channel=0, nodes=[
            {"op": "quality", "from": "source", "options": {}},
            {"op": "preprocess", "from": "quality", "options": {}},
            {"op": "peaks", "from": "preprocess", "options": {"distance": 550}},
        ])
        with self.assertRaisesRegex(ValueError, "间距"):
            self.wf("preflight", spec=raw)
        template = self.wf("save", title="correct", spec=raw)
        run = self.wf("step", self.start(template))
        upstream = run["state"]["done"]["preprocess"]
        run = self.wf("step", run)
        self.assertIn("error", run["state"])
        raw = deepcopy(raw)
        raw["nodes"][-1]["options"]["distance"] = 10
        fixed = self.wf("save", base=template["id"], title="correct", spec=raw)
        revised = self.wf("revise", run, template=fixed["id"])
        self.assertEqual(revised["state"]["done"]["preprocess"], upstream)
        self.assertNotIn("error", revised["state"])
        completed = self.wf("step", revised)
        self.assertEqual(completed["state"]["done"]["preprocess"], upstream)
        self.assertEqual(len(completed["state"]["done"]), 3)
        audit = self.wf("inspect_runs", runs=[completed["id"]])["records"][0]
        self.assertEqual(audit["attempts"][0]["options"]["distance"], 550)
        self.assertEqual(audit["run"]["flow"]["spec"]["nodes"][-1]["options"]["distance"], 10)


if __name__ == "__main__":
    import unittest
    unittest.main(verbosity=2)
