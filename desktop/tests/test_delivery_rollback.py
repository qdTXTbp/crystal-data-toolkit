"""Real deferred SQLite COMMIT failures, with synthetic files only."""
from contextlib import contextmanager
from hashlib import sha256
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from server import export_destination as destinations, figure_delivery
from workbench import outputs
from test_spectrum_workspace import WorkspaceCase
import test_workflow_delivery as workflow


@contextmanager
def reject_commit(store, root, target, change=None):
    """Run both publications first. Only SQLite's COMMIT raises the failure."""
    connect = store.connect
    with connect() as db:
        db.executescript("""
            CREATE TABLE invalid_delivery(
                output TEXT, sample TEXT REFERENCES projects(id) DEFERRABLE INITIALLY DEFERRED);
            CREATE TRIGGER reject_delivery AFTER INSERT ON outputs BEGIN
                INSERT INTO invalid_delivery VALUES (NEW.id, 'missing-test-project');
            END;
        """)
    observed = {}

    @contextmanager
    def instrumented():
        try:
            with connect() as db:
                yield db
                if db.in_transaction:
                    row = db.execute("""SELECT id, filename, sha256 FROM outputs
                                        JOIN invalid_delivery ON output = id""").fetchone()
                    if row:
                        internal = root / "分析结果" / row["filename"]
                        with target.open("rb") as copy, internal.open("rb") as registered:
                            observed["same_bytes"] = outputs.digest(copy) == row["sha256"] == outputs.digest(registered)
                        observed.update(key=row["id"], internal=internal)
                        if change is not None:
                            change(target, internal)
        except sqlite3.IntegrityError as exc:
            observed["error"] = exc.sqlite_errorname
            raise

    try:
        with patch.object(store, "connect", instrumented):
            yield observed
    finally:
        with connect() as db:
            db.executescript("DROP TRIGGER reject_delivery; DROP TABLE invalid_delivery;")


def assert_rejected(case, db, project, root, observed):
    case.assertEqual(observed.get("error"), "SQLITE_CONSTRAINT_FOREIGNKEY", observed)
    case.assertTrue(observed["same_bytes"])
    case.assertEqual(destinations.external_status(root, observed["key"]), "unknown")
    case.assertFalse(outputs.history(db, project)["items"])
    with db.connect() as connection:
        case.assertEqual(connection.execute(
            "SELECT count(*) FROM output_results WHERE output=?", (observed["key"],)).fetchone()[0], 0)


class ProofCommit(WorkspaceCase):
    def setUp(self):
        super().setUp()
        self.folder = self.root / "保存位置"
        self.folder.mkdir()
        self.target = self.folder / "report.html"
        result = self.archive(self.preview("peaks", [400, 600]))
        self.spec = dict(kind="report", project=self.project, results=[result["result"]],
                         options=dict(figures=False))
        self.proof = figure_delivery.handle(self.db, self.root, dict(self.spec, action="preview"))

    def save(self):
        choose = {key: self.proof[key] for key in ("kind", "project", "revision")}
        with destinations.destination(self.target):
            ticket = figure_delivery.handle(self.db, self.root, dict(choose, action="choose"))
        return figure_delivery.handle(self.db, self.root, dict(
            self.spec, action="save", ticket=ticket["ticket"], revision=ticket["revision"]))

    def test_real_commit_failure_then_retry_same_name(self):
        previous = self.root / "分析结果" / f"样品报告_{self.proof['revision'][:12]}.html"
        previous.parent.mkdir(exist_ok=True)
        previous.write_bytes(b"pre-existing internal file")
        with reject_commit(self.db, self.root, self.target) as log:
            with self.assertRaises(sqlite3.IntegrityError):
                self.save()
        assert_rejected(self, self.db, self.project, self.root, log)
        self.assertNotEqual(log["internal"], previous)
        self.assertFalse(log["internal"].exists())
        self.assertFalse(list(self.folder.iterdir()))
        self.assertEqual(previous.read_bytes(), b"pre-existing internal file")
        saved = self.save()
        self.assertEqual(destinations.external_status(self.root, saved["output"]), "present")
        self.assertEqual(Path(saved["path"]), self.target)
        self.assertEqual(len(outputs.history(self.db, self.project)["items"]), 1)

    def test_replaced_same_bytes_and_timestamp_survives(self):
        def replace(path, internal):
            original = path.stat()
            other = self.folder / "changed"
            other.write_bytes(path.read_bytes())
            os.utime(other, ns=(original.st_atime_ns, original.st_mtime_ns))
            other.replace(path)
            self.assertFalse(os.path.samestat(original, path.stat()))

        with reject_commit(self.db, self.root, self.target, replace) as log:
            with self.assertRaisesRegex(ValueError, "未删除"):
                self.save()
        assert_rejected(self, self.db, self.project, self.root, log)
        self.assertTrue(self.target.is_file())
        self.assertFalse(log["internal"].exists())
        with self.assertRaises(FileExistsError):
            self.save()

    def test_in_place_edits_with_same_identity_length_and_timestamp_survive(self):
        def edit(*paths):
            for path in paths:
                original = path.stat()
                with path.open("r+b") as stream:
                    stream.write(b"edited")
                os.utime(path, ns=(original.st_atime_ns, original.st_mtime_ns))
                self.assertTrue(os.path.samestat(original, path.stat()))
                self.assertEqual(path.stat().st_mtime_ns, original.st_mtime_ns)
                self.assertEqual(path.stat().st_size, original.st_size)

        with reject_commit(self.db, self.root, self.target, edit) as log:
            with self.assertRaisesRegex(ValueError, "未删除"):
                self.save()
        assert_rejected(self, self.db, self.project, self.root, log)
        for path in (self.target, log["internal"]):
            self.assertTrue(path.read_bytes().startswith(b"edited"))

    @skipUnless(os.name == "nt", "Windows exclusive rollback handle")
    def test_external_file_in_use_is_not_forcibly_deleted(self):
        def pin(path, internal):
            self.enterContext(path.open("rb"))

        with reject_commit(self.db, self.root, self.target, pin) as log:
            with self.assertRaisesRegex(ValueError, "未删除"):
                self.save()
        assert_rejected(self, self.db, self.project, self.root, log)
        self.assertTrue(self.target.exists())
        self.assertFalse(log["internal"].exists())


class Contents(TestCase):
    def test_bounded_reads_and_change_after_first_megabyte(self):
        from core.output import discard_created

        with TemporaryDirectory(dir=Path(__file__).parent) as temp:
            path = Path(temp) / "large.zip"
            chunk = 1024 * 1024
            original = b"x" * (2 * chunk + 17)
            original_hash = sha256(original).hexdigest()
            path.write_bytes(original)
            stamp = path.stat()
            with path.open("r+b") as f:
                f.seek(-1, os.SEEK_END)
                f.write(b"y")
            os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
            with patch.object(os, "read", wraps=os.read) as reader:
                discard_created(path, stamp, complete=True, checksum=original_hash)
            self.assertTrue(path.exists())
            self.assertGreaterEqual(reader.call_count, 3)
            self.assertTrue(all(0 < call.args[1] <= chunk for call in reader.call_args_list))
            verified = sha256(path.read_bytes()).hexdigest()
            self.assertNotEqual(verified, original_hash)
            discard_created(path, path.stat(), complete=True, checksum=verified)
            self.assertFalse(path.exists())


class AsyncCommit(TestCase):
    def test_workflow_commit_failure_rolls_back_both_files_and_can_retry(self):
        runner = workflow.Delivery()
        self.addCleanup(runner.doCleanups)
        runner.setUp()
        fixture = runner.f
        with reject_commit(fixture.db, fixture.root, runner.target) as log:
            status = runner.deliver()
        self.assertEqual(status["status"], "failed", status)
        assert_rejected(self, fixture.db, fixture.p, fixture.root, log)
        self.assertFalse(runner.target.exists())
        self.assertFalse(log["internal"].exists())
        retry = runner.deliver()
        self.assertEqual(retry["status"], "done", retry)
        self.assertEqual(destinations.external_status(fixture.root, retry["result"]["output"]), "present")
