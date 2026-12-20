"""Async delivery happens once, on the server, after the registered copy exists."""
from hashlib import sha256
from pathlib import Path
from threading import current_thread, main_thread
from time import monotonic, sleep
from unittest import TestCase
from unittest.mock import Mock, patch

import test_spectrum_jobs as spectra
import test_workflow_groups as workflows
from workbench import outputs, report_jobs, spectrum_jobs, workflow_groups


class AsyncExports(TestCase):
    def fixture(self, kind):
        f = kind()
        self.addCleanup(f.doCleanups)
        f.setUp()
        return f

    def delivery(self, f, project, *, fail=False):
        def deliver(result):
            self.assertIsNot(current_thread(), main_thread())
            original = Path(result["path"])
            self.assertEqual(original.parent, f.root / "分析结果")
            # A separate connection must already see the archive and its checksum.
            items = outputs.history(f.db, project)["items"]
            self.assertEqual(items[0]["id"], result["output"])
            self.assertEqual(items[0]["filename"], original.name)
            payload = original.read_bytes()
            self.assertEqual(sha256(payload).hexdigest(), items[0]["sha256"])
            if fail:
                raise PermissionError("simulated read-only destination")
            destination = f.root / ("另存" + original.suffix)
            destination.write_bytes(payload)
            return dict(result, path=str(destination))
        return Mock(side_effect=deliver)

    def check_archive(self, deliver, f, project, status, field, *, failed=False):
        deliver.assert_called_once()
        original = deliver.call_args.args[0]
        path = Path(original["path"])
        latest = outputs.history(f.db, project)["items"][0]
        self.assertEqual(latest["id"], original["output"])
        self.assertEqual(sha256(path.read_bytes()).hexdigest(), latest["sha256"])
        if failed:
            self.assertEqual(status[field], "failed", status)
            self.assertIn("内部副本已保留", status["message"])
            self.assertNotIn("result", status)
        else:
            self.assertEqual(status[field], "done", status)
            external = f.root / ("另存" + path.suffix)
            self.assertEqual(status["result"], dict(original, path=str(external)))
            self.assertEqual(path.read_bytes(), external.read_bytes())

    def report(self, f, body, deliver):
        folder = f.root / "分析结果"
        status = workflow_groups.handle(f.db, body, folder, deliver=deliver)
        query = dict(project=f.p, job=status["job"], action="export_status")
        deadline = monotonic() + 45
        while status["status"] not in report_jobs._TERMINAL:
            self.assertLess(monotonic(), deadline)
            sleep(.01)
            status = workflow_groups.handle(f.db, query, folder, deliver=deliver)
        for action in ("export_status", "export_cancel"):
            self.assertEqual(workflow_groups.handle(f.db, dict(query, action=action), folder,
                                                    deliver=deliver), status)
        return status

    def test_report_delivery_and_failed_copy_keep_archive(self):
        f = self.fixture(workflows.GroupTests)
        g = f.finish(f.begin())
        opts = dict(operation="peaks", kind="supplement", formats=["html"])
        spec = dict(project=f.p, group=g["id"], **opts)
        for fail in (False, True):
            with self.subTest(failed=fail):
                deliver = self.delivery(f, f.p, fail=fail)
                preview = workflow_groups.handle(f.db, dict(spec, action="summary"),
                                                 f.root / "分析结果", deliver=deliver)
                deliver.assert_not_called()
                body = dict(spec, action="export_start", token=preview["token"])
                status = self.report(f, body, deliver)
                self.check_archive(deliver, f, f.p, status, "status", failed=fail)
        self.assertEqual(len(outputs.history(f.db, f.p)["items"]), 2)

    def test_report_skips_sync_cancel_and_failed_generation(self):
        f = self.fixture(workflows.GroupTests)
        body = dict(project=f.p, group=f.finish(f.begin())["id"], token="checked")
        deliver = Mock()
        with patch.object(workflow_groups, "report", return_value={"ok": True}):
            self.assertEqual(workflow_groups.handle(f.db, dict(body, action="export"), f.root,
                                                    deliver=deliver), {"ok": True})
        for exc, expected in ((report_jobs.Cancelled(), "cancelled"), (ValueError("bad"), "failed")):
            with patch.object(workflow_groups, "report", side_effect=exc):
                status = self.report(f, dict(body, action="export_start"), deliver)
                self.assertEqual(status["status"], expected)
        deliver.assert_not_called()

    def window(self, f, action, deliver):
        body = dict(f.window, action=action)
        started = spectrum_jobs.window(f.db, f.root, body, deliver=deliver)
        query = f.request(started)
        deadline = monotonic() + 30
        while True:
            status = spectrum_jobs.status(f.db.path, f.root, query)
            if status["state"] in spectrum_jobs._FINISHED:
                break
            self.assertLess(monotonic(), deadline)
            sleep(.01)
        self.assertEqual(spectrum_jobs.status(f.db.path, f.root, dict(query, action="job_cancel")), status)
        return status

    def test_spectrum_delivery_and_failed_copy_keep_archive(self):
        f = self.fixture(spectra.SpectrumJobs)
        for fail in (False, True):
            with self.subTest(failed=fail):
                deliver = self.delivery(f, f.project, fail=fail)
                status = self.window(f, "export", deliver)
                self.check_archive(deliver, f, f.project, status, "state", failed=fail)
        self.assertEqual(len(outputs.history(f.db, f.project)["items"]), 2)
        self.assertEqual(len(f.db.overview(f.project)["results"]), 2)

    def test_spectrum_skips_other_actions_and_early_termination(self):
        f = self.fixture(spectra.SpectrumJobs)
        deliver = Mock()
        with patch.object(spectrum_jobs, "_window", return_value={"ok": True}):
            for op in ("preview", "probe", "derive"):
                self.assertEqual(self.window(f, op, deliver)["result"], {"ok": True})
        for exc, expected in ((spectrum_jobs.Stopped(), "cancelled"), (ValueError("bad"), "failed")):
            with patch.object(spectrum_jobs, "_window", side_effect=exc):
                self.assertEqual(self.window(f, "export", deliver)["state"], expected)
        deliver.assert_not_called()
