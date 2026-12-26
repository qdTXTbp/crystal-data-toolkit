"""Synthetic jobs only. No external files, network or installed desktop data."""
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile
from threading import Event
import time
import unittest
from unittest.mock import patch

from server import routes_desktop as routes
from workbench import spectrum_jobs as jobs, outputs
from workbench.store import Projects


class SpectrumJobs(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=Path(__file__).parent)))
        self.db = Projects(self.root / "project.sqlite3")
        self.enterContext(patch.object(routes, "store", return_value=self.db))
        self.enterContext(patch.object(routes, "project_path", return_value=self.db.path))
        self.enterContext(patch.object(routes.settings, "data_root", return_value=self.root))
        self.project = self.db.create("Synthetic")["id"]
        self.path = self.root / "多通道.csv"
        self.raw = ("Shift,A,B\n" + "".join(f"{i},{2 if i != 42 else 8},1\n" for i in range(150001))).encode()
        self.path.write_bytes(self.raw)
        self.digest = sha256(self.raw).hexdigest()
        self.source = dict(project=self.project, kind="raman", background=True)
        self.asset = self.db.import_file(self.project, self.path.name, "raman", self.raw)["id"]
        self.window = dict(project=self.project, asset=self.asset, background=True, sha256=self.digest,
                           channel=0, compare=[1], lo=40, hi=46)
        self.keys = []
        self.addCleanup(self.clear_jobs)

    def clear_jobs(self):
        for key in self.keys:
            job = jobs._jobs.get(key)
            if job:
                job.cancel()
                limit = time.monotonic() + 10
                while job.state not in jobs._FINISHED and time.monotonic() < limit:
                    time.sleep(.01)
                jobs._forget(key)

    def request(self, first, *, file=False):
        self.keys.append(first["job"])
        query = dict(project=self.project, job=first["job"], action="job_status")
        if not file:
            query["asset"] = self.asset
        return query

    def wait(self, query, expected="done"):
        limit = time.monotonic() + 30
        while time.monotonic() < limit:
            reply = routes.spectrum_window(query)
            if reply["state"] in jobs._FINISHED:
                self.assertEqual(reply["state"], expected, reply["message"])
                return reply.get("result")
            time.sleep(.01)
        self.fail("background operation did not terminate")

    def start(self, action, **values):
        return self.request(routes.spectrum_window(dict(self.window, action=action, **values)))

    def test_read_import_probe_and_worker_reuse(self):
        small = self.root / "tiny.csv"
        small.write_bytes(b"1,1\n2,3\n3,1\n")
        check = routes.project_check(dict(self.source, path=str(small)))
        self.assertNotIn("job", check)
        self.assertNotIn("job", routes.project_add(dict(self.source, paths=[str(small)])))
        checked = self.wait(self.request(routes.project_check(dict(self.source, path=str(self.path))), file=True))
        self.assertTrue(checked["large"])
        self.assertEqual(checked["name"], self.path.name)
        worker = jobs._worker
        second = self.root / "second.csv"
        second.write_bytes(self.raw)
        added = self.wait(self.request(routes.project_add(dict(self.source, paths=[str(second)],
            checked_path=str(second), sha256=checked["sha256"], mapping=checked["mapping"])), file=True))
        self.assertFalse(added["errors"])
        self.assertEqual(len(added["added"]), 1)
        query = self.start("preview")
        with self.assertRaises(ValueError):
            routes.spectrum_window(dict(query, project=self.db.create("Other")["id"]))
        with self.assertRaises(ValueError):
            routes.spectrum_window(dict(query, asset=added["added"][0]["id"], action="job_cancel"))
        with self.assertRaises(ValueError):
            jobs.status(self.db.path, self.root/"other", query)
        view = self.wait(query)
        self.assertEqual(view, routes.spectrum_window(dict(self.window, action="preview", background=False)))
        self.assertEqual(self.wait(self.start("probe", target=42.2))["x"], 42)
        self.assertIs(worker, jobs._worker)
        self.assertEqual(self.db.overview(self.project)["results"], [])

    def test_concurrent_derive_export_and_late_cancel(self):
        first, second = self.start("derive"), self.start("export")
        derived, saved = self.wait(first), self.wait(second)
        versions = [item["record"]["params"]["provenance"]["version"] for item in (saved, derived)]
        self.assertEqual(sorted(versions), [1, 2])
        self.assertEqual(self.wait(dict(second, action="job_cancel")), saved)
        asset = self.db.asset(self.project, derived["asset"])
        self.assertEqual(json.loads(asset["metadata"])["derivation"]["result"], derived["record"]["id"])
        self.assertEqual(asset["content"], Path(saved["path"]).read_bytes())
        unlinked = outputs.inspect(self.db, self.project, saved["output"], self.root/"分析结果")
        self.assertEqual(unlinked["status"], "verified")
        self.assertNotIn("spectrum", unlinked)
        self.assertEqual(outputs.inspect(self.db, self.project, saved["output"], self.root/"分析结果",
                                        saved["record"]["id"])["status"], "verified")
        self.assertEqual(sha256(self.path.read_bytes()).hexdigest(), self.digest)

    def test_cancel_in_flight_and_during_derive_transaction(self):
        for action, method in (("export", "_exchange"), ("derive", "committing")):
            ready, leave = Event(), Event()
            module = jobs if action == "export" else jobs.Job
            original = getattr(module, method)

            def gate(*args, **kwargs):
                ready.set()
                self.assertTrue(leave.wait(10))
                return original(*args, **kwargs)

            with patch.object(module, method, gate):
                query = self.start(action)
                try:
                    self.assertTrue(ready.wait(10))
                    self.assertEqual(routes.spectrum_window(dict(query, action="job_cancel"))["state"], "cancelling")
                finally:
                    leave.set()
                self.wait(query, "cancelled")
        info = self.db.overview(self.project)
        self.assertFalse(info["results"])
        self.assertEqual(len(info["assets"]), 1)
        self.assertFalse(list((self.root/"分析结果").iterdir()))

    def test_cancel_batch_keeps_earlier_commit_only(self):
        small = self.root / "kept.csv"
        small.write_bytes(b"1,1\n2,3\n3,1\n")
        later = self.root / "never.csv"
        later.write_bytes(self.raw)
        ready, leave = Event(), Event()
        original = jobs.import_text

        def gate(*args):
            ready.set()
            self.assertTrue(leave.wait(10))
            return original(*args)

        with patch.object(jobs, "import_text", gate):
            body = dict(self.source, paths=[str(small), str(later)])
            query = self.request(routes.project_add(body), file=True)
            try:
                self.assertTrue(ready.wait(10))
                routes.spectrum_window(dict(query, action="job_cancel"))
            finally:
                leave.set()
            reply = self.wait(query, "cancelled")
        self.assertTrue(reply["cancelled"])
        self.assertEqual([row["name"] for row in reply["added"]], [small.name])
        self.assertEqual([row["name"] for row in self.db.overview(self.project)["assets"]],
                         [self.path.name, small.name])

    def test_timeout_and_failed_issue_report_preserve_batch_receipt(self):
        first = self.root / "first.csv"
        first.write_bytes(b"1,1\n2,3\n3,1\n")
        later = self.root / "later.csv"
        later.write_bytes(first.read_bytes())

        def timeout(job, *_):
            job.timed_out = True
            raise ValueError("模拟超时")

        with patch.object(jobs, "import_text", timeout), patch.object(routes, "save_version", side_effect=OSError):
            paths = list(map(str, (first, self.path, later)))
            reply = self.wait(self.request(routes.project_add(dict(self.source, paths=paths)), file=True))
        self.assertEqual([row["name"] for row in reply["added"]], [first.name])
        self.assertNotIn("issues", reply)
        self.assertIn(self.path.name, reply["errors"][0])
        self.assertIn(later.name, reply["errors"][1])
        self.assertIn("未导入", reply["errors"][1])
        self.assertIn("未能写入", reply["errors"][2])
        self.assertEqual({a["name"] for a in self.db.overview(self.project)["assets"]},
                         {self.path.name, first.name})

    def test_root_switch_blocked_during_batch_and_issues_stay_with_project(self):
        ready, leave = Event(), Event()
        other = self.root / "other"
        other.mkdir()

        def gate(*_):
            ready.set()
            self.assertTrue(leave.wait(10))
            raise ValueError("模拟导入错误")

        with patch.object(jobs, "import_text", gate), patch.dict(os.environ, CRYSTAL_DATA_ROOT=""), \
             patch.object(routes.settings, "set_data_root", return_value=True) as change, \
             patch.object(routes, "reload_session"):
            query = self.request(routes.project_add(dict(self.source, paths=[str(self.path)])), file=True)
            try:
                self.assertTrue(ready.wait(10))
                with self.assertRaisesRegex(ValueError, "谱图任务"):
                    routes.set_data_root(dict(path=str(other)))
                change.assert_not_called()
            finally:
                leave.set()
            reply = self.wait(query)
            self.assertEqual(Path(reply["issues"]).parent, self.root / "导入检查")
            self.assertFalse((other / "导入检查").exists())
            routes.set_data_root(dict(path=str(other)))
            change.assert_called_once_with(str(other), create=False)

    def test_reject_stale_and_roll_back_failed_registration(self):
        self.wait(self.start("derive", sha256="0"*64), "failed")
        with patch.object(outputs, "register_created", side_effect=OSError):
            self.wait(self.start("export"), "failed")
        self.assertFalse(list((self.root/"分析结果").iterdir()))
        self.assertFalse(self.db.overview(self.project)["results"])

    def test_timeout_and_restart(self):
        with patch.object(jobs, "TIMEOUT", .05), patch.object(jobs, "_exchange", side_effect=lambda *a: time.sleep(.15)):
            query = self.start("export")
            self.wait(query, "failed")
        self.assertIn("超时", routes.spectrum_window(query)["message"])
        self.assertFalse(list((self.root/"分析结果").iterdir()))
        self.assertEqual(self.wait(self.start("preview"))["total"], 150001)

    def test_frozen_mode_worker_is_distinct_from_http(self):
        import server_main
        from workbench import spectrum_worker
        with patch.object(jobs.sys, "frozen", True, create=True), patch.object(jobs.subprocess, "Popen") as launch:
            jobs._spawn()
            self.assertEqual(launch.call_args.args[0], [jobs.sys.executable, "--spectrum-worker"])
            self.assertNotIn("CRYSTAL_DESKTOP_TOKEN", launch.call_args.kwargs["env"])
            with patch.object(spectrum_worker, "main", return_value=7):
                self.assertEqual(server_main.main(["--spectrum-worker"]), 7)
