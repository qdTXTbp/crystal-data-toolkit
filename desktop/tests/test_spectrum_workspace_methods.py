"""Method transfer, old entry points and package round-trips with synthetic project copies."""
from collections import OrderedDict
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from threading import Event, Thread
from unittest.mock import patch
from zipfile import ZipFile

from workbench import batches, joint_fit, outputs, peak_library
from workbench import spectrum_jobs as jobs, spectrum_workspace as workspace
from workbench.store import Projects, pack
from test_spectrum_workspace import WorkspaceCase, recipe, synthetic


class Methods(WorkspaceCase):
    def setUp(self):
        super().setUp()
        self.second = self.db.create("确认目标样品")["id"]
        self.other = self.db.import_file(self.second, "乙.csv", "uvvis", synthetic(5, True))["id"]
        self.target = dict(project=self.second, asset=self.other)
        self.target["source"] = self.call("read", **self.target)["source"]

    def make_method(self, op="peaks"):
        prep = self.preview("preprocess", [380, 630], dict(baseline="linear", normalize="max", spikes="none"))
        if op == "preprocess":
            trial = prep
        else:
            trial = self.preview(op, [400, 600] if op == "peaks" else [420, 490],
                                 {} if op == "peaks" else dict(shape="gaussian", max_peaks=1),
                                 preparation=recipe(prep))
        record = self.archive(trial)
        return dict(project=self.project, result=record["result"])

    def test_preview_confirm_apply_replay_and_cross_project_provenance(self):
        origin = self.make_method("fit")
        plan = self.call("method", origin=origin, **self.target)
        self.assertEqual(plan["preparation"]["range"], [380, 630])
        self.assertEqual(plan["range"], [420, 490])
        self.assertEqual(plan["operation"], "fit")
        self.assertTrue(any("扫描方向" in w for w in plan["warnings"]))
        self.assertFalse(self.db.overview(self.second)["results"])
        with self.assertRaisesRegex(ValueError, "确认"):
            self.call("preview", origin=origin, method_sha256="1"*64, **self.target)
        with self.assertRaisesRegex(ValueError, "覆盖"):
            self.call("preview", origin=origin, method_sha256=plan["method_sha256"], options={}, **self.target)
        trial = self.call("preview", origin=origin, method_sha256=plan["method_sha256"], **self.target)
        self.assertEqual(trial["preparation"], recipe(trial["preparation_preview"]))
        self.assertAlmostEqual(trial["rows"][0]["center"], 455, places=4)
        self.assertFalse(self.db.overview(self.second)["results"])
        altered = self.preview("fit", [421, 490], trial["options"], preparation=trial["preparation"], **self.target)
        with self.assertRaisesRegex(ValueError, "参数"):
            self.archive(altered, method=trial["method"], **self.target)
        new = self.archive(trial, method=trial["method"], **self.target)
        self.assertEqual(len(self.db.overview(self.second)["results"]), 2)
        self.assertEqual(new["source"]["sha256"], self.target["source"]["sha256"])
        saved = self.db.result(self.second, new["result"])
        self.assertEqual(saved["params"]["workspace"]["method"]["result"], origin["result"])
        self.assertEqual(saved["params"]["workspace"]["method"]["output_sha256"], plan["origin_sha256"])
        with patch("workbench.preprocessing.calculate", side_effect=AssertionError("whole scan replay")):
            block = joint_fit.load(self.db, dict(project=self.second, id=new["result"]), "uvvis")
        self.assertEqual(block["unit"], "1")
        self.assertEqual(block["y"].tolist(), trial["series"][0]["y"])
        with self.assertRaisesRegex(ValueError, "工作区"):
            self.db.calculate(self.second, self.other, "fit", dict(range=trial["range"]), new["result"])

    def test_incompatible_signal_channel_and_insufficient_range(self):
        origin = self.make_method("preprocess")
        for wrong, match in ((synthetic().replace(b"counts", b"cps"), "单位"),
                             (synthetic().replace(b" (counts)", b""), "单位"),
                             (b"\n".join(synthetic().splitlines()[:201]), "范围")):
            with self.subTest(match=match):
                item = self.db.import_file(self.second, "不同条件.csv", "uvvis", wrong)["id"]
                identity = self.call("read", project=self.second, asset=item)["source"]
                with self.assertRaisesRegex(ValueError, match):
                    self.call("method", project=self.second, asset=item, source=identity, origin=origin)
        channel = self.call("read", project=self.second, asset=self.other, channel=1)["source"]
        with self.assertRaisesRegex(ValueError, "通道"):
            self.call("method", project=self.second, asset=self.other, source=channel, origin=origin)
        self.assertFalse(self.db.overview(self.second)["results"])

    def test_workspace_batch_with_frozen_parent_exact_window_and_reference(self):
        origin = self.make_method()
        template = batches.save(self.db, dict(origin, title="380–630 预处理，400–600 找峰"))
        third = self.db.import_file(self.second, "丙.csv", "uvvis", synthetic(10))["id"]
        bad = self.db.import_file(self.second, "不覆盖.csv", "uvvis",
                                  b"\n".join(synthetic().splitlines()[:201]))["id"]
        body = dict(project=self.second, template=template["id"])
        preview = batches.handle(self.db, dict(body, action="preview"))
        self.assertEqual(preview["spec"]["options"]["range"], [400, 600])
        self.assertEqual(preview["spec"]["options"]["preparation"]["range"], [380, 630])
        reasons = {v["id"]: v["reason"] for v in preview["items"]}
        self.assertTrue(reasons[bad])
        self.assertEqual(reasons[third], "")
        with self.assertRaisesRegex(ValueError, "不兼容"):
            batches.handle(self.db, dict(body, action="create", assets=[self.other, bad]))
        job = batches.handle(self.db, dict(body, action="create", assets=[self.other, third]))["id"]
        for _ in range(2):
            status = batches.handle(self.db, dict(body, action="step", job=job))
        self.assertEqual([row["status"] for row in status["items"]], ["done", "done"], status["items"])
        self.assertEqual(len(self.db.overview(self.second)["results"]), 4)
        for item, expected in zip(status["items"], ([455, 555], [460, 560])):
            result = self.db.result(self.second, item["result"])
            self.assertEqual([v["x"] for v in result["data"]["rows"]], expected)
            self.assertEqual(result["params"]["workspace"]["points"], 201)
            self.assertEqual(result["params"]["workspace"]["source"]["y_unit"], "1")
            self.assertEqual(result["params"]["provenance"]["batch"]["job"], job)
        summary = batches.handle(self.db, dict(body, action="summary", job=job, window=[390, 490]))
        self.assertTrue(all(row["统计"] == "未覆盖全窗" for row in summary["rows"]))
        self.assertTrue(all(row["选区下限"] == 400 and row["采样点数"] == 201 for row in summary["rows"]))
        entry = peak_library.handle(self.db, dict(action="save", entry=dict(
            title="合成参考", kind="uvvis", positions=[395, 460, 610], conditions="模拟", citation="合成数据")))
        matched = self.db.calculate(self.second, third, "peak_match",
                                    dict(library_id=entry["id"], library_version=1, tolerance=1), item["result"])
        self.assertEqual(matched["params"]["window"], [400, 600])
        self.assertEqual(sum(v["匹配状态"] == "范围外" for v in matched["data"]["rows"]), 2)
        archive = batches.export_completed(self.db, self.second, job, self.root / "分析结果")
        with ZipFile(archive["path"]) as bundle, ZipFile(BytesIO(bundle.read("0001.zip"))) as inner:
            manifest = json.loads(inner.read("manifest.json"))
            self.assertEqual(manifest["workspace"]["range"], [400, 600])
            self.assertEqual(manifest["workspace"]["output_unit"], "1")
            self.assertEqual(len(json.loads(inner.read("record.json"))["data"]["series"][0]["x"]), 201)
        with self.db.connect() as conn:
            conn.execute("UPDATE method_templates SET spec=json_set(spec,'$.options.range[0]',385)")
        with self.assertRaisesRegex(ValueError, "模板"):
            batches.describe(self.db, self.second, template["id"])
        with self.db.connect() as conn:
            conn.execute("UPDATE method_templates SET spec=json_remove(spec,'$.workspace_method','$.options.range')")
        with self.assertRaisesRegex(ValueError, "模板缺少"):
            batches.describe(self.db, self.second, template["id"])

    def test_export_selected_workspace_records_and_restore_isolated_project_copy(self):
        origin = self.make_method()
        plan = self.call("method", origin=origin, **self.target)
        trial = self.call("preview", origin=origin, method_sha256=plan["method_sha256"], **self.target)
        item = self.archive(trial, method=trial["method"], **self.target)
        output = self.export(item, "svg", project=self.second, asset=self.other)
        prior = self.db.result(self.second, item["result"])
        with patch.object(self.routes, "project_path", return_value=self.db.path):
            review = self.routes.project_protection(dict(action="preview", project=self.second))
            created = self.routes.project_protection(dict(action="export", project=self.second, confirmed=True,
                                                           review=review["review"]))
            copied = self.routes.project_protection(dict(action="import", path=created["path"]))
        folder = Path(copied["path"])
        self.assertTrue(folder.is_relative_to(self.root))
        copy = Projects(folder / "项目" / "projects.sqlite3")
        self.assertEqual(copy.result(self.second, item["result"]), prior)
        self.assertEqual(outputs.inspect(copy, self.second, output["output"], folder / "分析结果")["status"], "verified")
        self.assertEqual({v["id"] for v in copy.list()}, {self.project, self.second})
        args = dict(action="restore", project=self.second, asset=self.other, result=item["result"],
                    request_id="restored-archive")
        view = workspace.request(copy, folder, args)()
        self.assertEqual(view["series"], trial["series"])
        self.assertEqual(view["method"], trial["method"])
        self.assertEqual(view["range"], [400, 600])
        self.assertEqual(self.db.asset(self.project, self.asset)["content"], self.original)


    def test_concurrent_trials_run_once_and_cancel_a_waiter(self):
        original = jobs._compute
        ready, leave, wait = Event(), Event(), Event()
        results, failed = {}, []

        def gate(*args, **kw):
            ready.set()
            self.assertTrue(leave.wait(15))
            return original(*args, **kw)

        def compute(token):
            try:
                results[token] = self.preview("peaks", [410, 580], request_id=token)
            except Exception as exc:
                failed.append(exc)

        with patch.object(jobs, "_compute", side_effect=gate) as worker:
            threads = [Thread(target=compute, args=(token,)) for token in ("first", "second", "third")]
            threads[0].start()
            self.assertTrue(ready.wait(15))
            try:
                for t in threads[1:]:
                    t.start()
                for _ in range(150):
                    if "等待" in self.call("status", target_id="third")["message"]:
                        break
                    wait.wait(.02)
                self.assertTrue(self.call("cancel", target_id="third")["cancelled"])
            finally:
                leave.set()
                for t in threads:
                    t.join(20)
        self.assertEqual(worker.call_count, 1)
        self.assertFalse(failed, failed)
        self.assertTrue(results["third"]["cancelled"])
        self.assertEqual(results["first"]["review_sha256"], results["second"]["review_sha256"])
        self.assertEqual(results["second"]["points"], 171)
        self.assertFalse(workspace._computing)
        self.assertFalse(self.db.overview(self.project)["results"])

    def test_old_display_envelopes_are_read_only_even_on_mismatched_grids(self):
        original = ("Raman shift (cm-1),counts\n" +
                    "".join(f"{i},{1+(i-3100)**2/1e7+(i % 32==0)*4}\n" for i in range(1, 6202))).encode()
        item = self.db.import_file(self.project, "legacy.csv", "raman", original)["id"]
        result = self.db.calculate(self.project, item, "peaks", dict(baseline="linear"))
        params, data = result["params"], result["data"]
        for curve in data["series"]:
            self.assertEqual(curve.pop("native_points"), 6201)
            curve.pop("native")
        # Emulate pre-native results whose independent envelopes retain different samples.
        for field in ("x", "y"):
            del data["series"][1][field][1]
        params["provenance"]["output_sha256"] = sha256(pack(data).encode()).hexdigest()
        with self.db.connect() as conn:
            conn.execute("UPDATE results SET params=?,data=? WHERE id=?",
                         (pack(params), pack(data), result["id"]))
        old = self.call("restore", asset=item, result=result["id"])
        self.assertTrue(old["legacy"] and old["read_only"])
        self.assertFalse(old["exportable"])
        self.assertEqual([c["x"] for c in old["series"]], [c["x"] for c in data["series"]])
        for fmt in ("csv", "svg"):
            with self.assertRaisesRegex(ValueError, "完整"):
                self.export(old, fmt, asset=item)

    def test_draft_is_reproducible_after_eviction_and_standard_export_checks_scope(self):
        from workbench.app import verify_calibration
        from workbench.spectrum_output import caption_lines
        draft = self.preview("preprocess", [400, 600], dict(
            baseline="anchors", anchors=[[400, 2], [510, 2], [600, 2]], normalize="max", spikes="none"))
        trial = self.preview("fit", [420.25, 490.5], dict(shape="gaussian", max_peaks=1),
                             preparation=recipe(draft))
        with patch.object(workspace, "_trials", OrderedDict()):
            stored = self.archive(trial)
        self.assertEqual(trial["rows"], stored["rows"])
        record = self.db.result(self.project, stored["result"])
        verify_calibration(self.db, record)
        self.assertIn("420.25–490.5 nm", caption_lines(record)[0])
        scope = record["params"]["workspace"]
        expected = workspace.digest({k: v for k, v in record["params"].items()
                                     if k not in ("provenance", "workspace")})
        self.assertEqual(scope["params_sha256"], expected)
        for packet in (stored, self.call("restore", result=stored["result"]),
                       self.export(stored, "csv"), self.export(stored, "svg")):
            self.assertEqual(packet["params_sha256"], expected)
            self.assertEqual(packet["options_sha256"], workspace.digest(stored["options"]))
            self.assertNotEqual(packet["params_sha256"], packet["options_sha256"])
        record["params"]["workspace"]["range"][0] = 300
        with self.assertRaisesRegex(ValueError, "选区"):
            verify_calibration(self.db, record)

