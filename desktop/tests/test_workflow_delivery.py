"""Two-phase delivery of an async report uses the reviewed native target."""
from hashlib import sha256
from pathlib import Path
from time import monotonic, sleep
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

import test_workflow_groups as workflows
from server import export_destination, routes_desktop as routes
from workbench import outputs, report_jobs, workflow_groups


class Delivery(TestCase):
    def setUp(self):
        f = self.f = workflows.GroupTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        group = f.finish(f.begin())
        self.config = dict(group=group["id"], operation="peaks", kind="supplement", formats=["html"])
        self.folder = f.root / "分析结果"
        self.target = f.root / "已核对.zip"
        args = dict(self.config, project=f.p, action="summary", review_delivery=True)
        self.summary = workflow_groups.handle(f.db, args, self.folder)
        self.review = self.summary["delivery_review"]

    def request(self, action, **options):
        path = "/api/desktop/figures/proof"
        args = dict(action=action, project=self.f.p, kind="workflow",
                    revision=self.summary["token"], **options)
        return export_destination.run_interactive("POST", path, routes.ROUTES["POST", path], args)

    def choose(self):
        with patch("server.export_prompt.ask", return_value=self.target) as popup:
            response = self.request("choose")
        self.assertEqual(Path(popup.call_args.args[0].name).suffix, ".zip")
        self.assertEqual(response["path"], str(self.target))
        self.assertFalse(self.target.exists())
        return response["ticket"]

    def deliver(self, **changes):
        f = self.f
        ticket = self.choose()
        status = self.request("save", ticket=ticket, options={**self.config, **changes})
        query = dict(project=f.p, action="export_status", job=status["job"])
        deadline = monotonic() + 60
        while status["status"] not in report_jobs._TERMINAL:
            self.assertLess(monotonic(), deadline)
            sleep(.02)
            status = workflow_groups.handle(f.db, query, self.folder)
        with self.assertRaises(ValueError):
            self.request("save", ticket=ticket, options=self.config)
        return status

    def test_review_distinguishes_projects_with_equal_input_names(self):
        f = self.f
        self.assertEqual(self.review["samples"], 2)
        self.assertEqual(self.review["assets"], 2)
        self.assertEqual(self.review["skipped"], 0)
        self.assertEqual(self.review["revision"], self.summary["token"])
        self.assertEqual({r["project"] for r in self.review["results"]}, {f.p, f.q})
        self.assertEqual(len({r["file"] for r in self.review["results"]}), 2)
        status = self.deliver()
        self.assertEqual(status["status"], "done", status)
        self.assertEqual(Path(status["result"]["path"]), self.target)
        with ZipFile(self.target) as z:
            self.assertIsNone(z.testzip())
            self.assertTrue(any(p.endswith(".html") for p in z.namelist()))
        registered = outputs.history(f.db, f.p)["items"]
        self.assertEqual(len(registered), 1)
        self.assertEqual(registered[0]["sha256"], sha256(self.target.read_bytes()).hexdigest())

    def test_cancel_and_modified_settings_do_not_create_a_registered_archive(self):
        ticket = self.choose()
        self.request("discard", ticket=ticket)
        with self.assertRaises(ValueError):
            self.request("save", ticket=ticket, options=self.config)
        status = self.deliver(formats=["docx"])
        self.assertEqual(status["status"], "failed", status)
        self.assertFalse(self.target.exists())
        self.assertEqual(outputs.history(self.f.db, self.f.p)["items"], [])

    def test_failed_native_copy_is_not_registered_as_success(self):
        with patch("server.figure_delivery.delivery", return_value=lambda info: self.write_error()):
            status = self.deliver()
        self.assertEqual(status["status"], "failed", status)
        self.assertFalse(self.target.exists())
        self.assertEqual(outputs.history(self.f.db, self.f.p)["items"], [])
        self.assertFalse(list(self.folder.glob("*.zip")))

    @staticmethod
    def write_error():
        raise OSError("synthetic unavailable destination")
