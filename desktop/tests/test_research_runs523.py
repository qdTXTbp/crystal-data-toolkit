"""Request-level volume cancellation, SQLite and file commit barriers."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch
from zipfile import ZipFile
import tempfile
import unittest

from server import figure_delivery as paper, routes_desktop as api
from server.export_destination import destination
from workbench import research_runs as runs, volume_grid
from workbench.store import Projects

ROOT = Path(__file__).resolve().parents[1]


class Volumes(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=ROOT / "tests")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.db = Projects(self.root / "x.sqlite3")
        project = self.db.create("取消与重试")["id"]
        name = "倒易强度.csv"
        data = (ROOT / "docs" / "示例工程" / "科研制图" / "体数据" / name).read_bytes()
        asset = self.db.import_file(project, name, "table", data)["id"]
        self.target = dict(project=project, asset=asset, operation="reciprocal_volume")
        self.options = dict(x="h", y="k", z="l", intensity="I", unit="counts", h0=0, k0=3, l0=2)
        for attr, value in (("store", self.db), ("project_path", self.db.path)):
            hook = patch.object(api, attr, return_value=value)
            hook.start()
            self.addCleanup(hook.stop)

    def reserve(self, intent="preview", result=None):
        return api.research_preview(dict(self.target, intent=intent, result=result, action="reserve"))["run_id"]

    def cancel(self, token):
        return api.research_preview(dict(self.target, action="cancel", run_id=token))["status"]

    def preview(self, token):
        return api.research_preview(dict(self.target, action="preview", options=self.options, run_id=token))

    def test_order_ownership_expiry_replay(self):
        one, two = self.reserve(), self.reserve()
        with self.assertRaisesRegex(ValueError, "不符"):
            api.research_preview(dict(self.target, action="cancel", run_id=one, asset="different"))
        with self.assertRaisesRegex(ValueError, "不符"):
            with runs.active(self.db, dict(self.target, run_id=one), "archive"):
                self.fail()
        with runs.active(self.db, dict(self.target, run_id=two), "preview"):
            self.assertEqual(self.cancel(one), "cancelled")
            volume_grid.check_cancel()
            runs.seal()
            self.assertEqual(self.cancel(two), "finishing")
        for old in (one, two):
            with self.assertRaisesRegex(ValueError, "已结束"):
                self.preview(old)
            self.assertEqual(self.cancel(old), "finished")
        stale = self.reserve()
        with patch.object(runs.time, "monotonic", return_value=10**14):
            with self.assertRaisesRegex(ValueError, "已结束"):
                self.preview(stale)
            self.assertEqual(self.cancel(stale), "finished")

    def test_stop_worker_during_render(self):
        token = self.reserve()
        ready, resume = Event(), Event()

        def rendering(*args):
            ready.set()
            self.assertTrue(resume.wait(15))
            volume_grid.check_cancel()
            self.fail("cancel event missing in render thread")

        with patch("workbench.publication.render", side_effect=rendering):
            with ThreadPoolExecutor(1) as pool:
                pending = pool.submit(self.preview, token)
                try:
                    self.assertTrue(ready.wait(15))
                    self.assertEqual(self.cancel(token), "cancelling")
                    self.assertFalse(pending.done())
                finally:
                    resume.set()
                with self.assertRaises(volume_grid.VolumeCancelled):
                    pending.result(timeout=15)
        self.assertEqual(self.cancel(token), "finished")
        self.assertTrue(self.preview(self.reserve())["review_sha256"])

    def test_abort_before_sql_commit_then_cancel_delivery_and_retry(self):
        preview = self.preview(self.reserve())
        token = self.reserve("archive")
        insert = self.db.insert_result

        def hook(*args):
            insert(*args)
            self.assertEqual(self.cancel(token), "cancelling")

        body = dict(self.target, options=preview["options"], review_sha256=preview["review_sha256"])
        with patch.object(self.db, "insert_result", side_effect=hook):
            with self.assertRaises(volume_grid.VolumeCancelled):
                api.project_analyze(dict(body, run_id=token))
        with self.db.connect() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM results").fetchone()[0], 0)
        record = api.project_analyze(dict(body, run_id=self.reserve("archive")))
        rid = record["id"]
        ctx = dict(project=self.target["project"], kind="publication")
        opts = dict(ctx, results=[rid], options=dict(width=85, dpi=300))

        def call(**kw):
            return paper.handle(self.db, self.root, kw)

        wrong = self.reserve("proof", "different-result")
        with self.assertRaisesRegex(ValueError, "不符"):
            call(**opts, action="preview", run_id=wrong)
        self.assertEqual(self.cancel(wrong), "cancelled")
        proof = call(**opts, action="preview", run_id=self.reserve("proof", rid))
        ctx["revision"] = proof["revision"]
        save = self.root / "out"
        save.mkdir()
        target = save / "result.zip"

        def choose():
            with destination(target):
                return call(**ctx, action="choose")["ticket"]

        ticket = choose()
        stop = self.reserve("export", rid)

        def cancel_after_render(*args):
            self.assertEqual(self.cancel(stop), "cancelling")
            return b"must not be delivered"

        with patch.object(paper.Proof, "render", side_effect=cancel_after_render):
            with self.assertRaises(volume_grid.VolumeCancelled):
                call(**opts, action="save", ticket=ticket, revision=proof["revision"], run_id=stop)
        self.assertEqual(list(save.iterdir()), [])
        self.assertFalse((self.root / "分析结果").exists())
        with self.assertRaisesRegex(ValueError, "失效"):
            call(**opts, action="save", ticket=ticket, revision=proof["revision"])
        sent = call(**opts, action="save", ticket=choose(), revision=proof["revision"],
                    run_id=self.reserve("export", rid))
        self.assertEqual(sent["bytes"], target.stat().st_size)
        with ZipFile(target) as archive:
            self.assertIsNone(archive.testzip())
            self.assertIn("figure.png", archive.namelist())
