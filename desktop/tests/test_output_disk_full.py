"""Synthetic, project-local failures only. Never fill a filesystem or use an installed workspace."""
from contextlib import contextmanager
import errno
from hashlib import sha256
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

from server import routes_desktop as routes
from workbench import outputs, project_package
from workbench.store import Projects


def full():
    return OSError(errno.ENOSPC, "simulated full volume")


class OutputDiskFull(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path(__file__).parent, prefix="disk-full-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root/"分析结果"
        self.packages = self.root/"项目包"
        self.db = Projects(self.root/"项目"/"projects.sqlite3")
        self.project = self.db.create("合成测试")["id"]
        self.asset = self.db.import_file(self.project, "s.csv", "raman", b"X,Y\n1,2\n2,4\n3,2")["id"]
        self.result = self.db.calculate(self.project, self.asset, "peaks", {})["id"]
        self.query = {"id":[self.project], "result":[self.result]}
        for hook in (patch.object(routes, "project_path", return_value=self.db.path),
                     patch.object(routes.settings, "data_root", return_value=self.root)):
            hook.start()
            self.addCleanup(hook.stop)

    def state(self):
        db = Projects(self.db.path)
        tree = {p.relative_to(self.root):sha256(p.read_bytes()).hexdigest() if p.is_file() else None
                for directory in (self.folder, self.packages) for p in directory.rglob("*")}
        with db.connect() as conn:
            links = [tuple(row) for row in conn.execute("SELECT * FROM output_results ORDER BY rowid")]
        return (outputs.history(db, self.project), links, db.overview(self.project),
                db.asset(self.project, self.asset), db.result(self.project, self.result), tree)

    def check_recovery(self, first, second):
        old = Path(first["path"])
        new = Path(second["path"])
        self.assertEqual(new, old.with_stem(old.stem+"_v2"))
        self.assertEqual([r["id"] for r in outputs.history(self.db, self.project)["items"]],
                         [second["output"], first["output"]])
        for key in (first["output"], second["output"]):
            self.assertEqual(outputs.inspect(self.db, self.project, key, self.folder)["status"], "verified")

    @contextmanager
    def full_during_registration(self):
        # Preserve real SQLite transactions. Inject SQLITE_FULL while linking the
        # existing result, after the new output row has actually been inserted.
        connect = sqlite3.connect
        attempts = []

        class FullConnection(sqlite3.Connection):
            def execute(self, sql, *args, **kwargs):
                if sql.lstrip().upper().startswith("INSERT INTO OUTPUT_RESULTS"):
                    attempts.append(self.in_transaction)
                    error = sqlite3.OperationalError("database or disk is full")
                    error.sqlite_errorcode = sqlite3.SQLITE_FULL
                    raise error
                return super().execute(sql, *args, **kwargs)

        def isolated(path, *args, **kwargs):
            if Path(path) == self.db.path:
                kwargs["factory"] = FullConnection
            return connect(path, *args, **kwargs)

        with patch.object(sqlite3, "connect", isolated):
            yield
        self.assertEqual(attempts, [True])

    def test_streamed_window_failure_keeps_the_analysis_and_retries_filename(self):
        from workbench import analysis, large_spectrum
        with patch.object(analysis, "MAX_POINTS", 50):
            raw = ("X,Y\n" + "".join(f"{x},{x % 17}\n" for x in range(101))).encode()
            asset = self.db.import_file(self.project, "long.csv", "raman", raw)["id"]
            req = dict(action="export", project=self.project, asset=asset, channel=0,
                       lo=5, hi=90, sha256=sha256(raw).hexdigest())
            with self.full_during_registration(), self.assertRaises(sqlite3.OperationalError):
                large_spectrum.handle(self.db, self.root, req)
            self.assertFalse(list(self.folder.glob("*.csv")))
            self.assertEqual(outputs.history(self.db, self.project)["items"], [])
            self.assertEqual(self.db.overview(self.project)["results"][0]["operation"], "spectrum_window")
            retry = large_spectrum.handle(self.db, self.root, req)
            self.assertTrue(retry["path"].endswith("_1.csv"))
            self.assertEqual(outputs.inspect(self.db, self.project, retry["output"], self.folder)["status"],
                             "verified")

    def test_publication_registration_failure(self):
        first = routes.project_publication(self.query)
        before = self.state()
        with self.full_during_registration():
            with self.assertRaises(sqlite3.OperationalError):
                routes.project_publication(self.query)
        self.assertEqual(self.state(), before)
        self.check_recovery(first, routes.project_publication(self.query))

    def test_package_partial_zip_and_rename_failure(self):
        first = routes.project_csv(self.query)
        review = routes.project_protection(dict(action="preview", project=self.project))["review"]
        args = dict(action="export", project=self.project, confirmed=True, review=review)
        previous = Path(routes.project_protection(args)["path"])
        before = self.state()
        original = ZipFile.open
        writes = []

        @contextmanager
        def interrupt(entry):
            with entry:
                def write(chunk):
                    writes.append(entry.write(chunk[:5]))
                    raise full()
                yield Mock(write=write)

        def entry_open(bundle, name, mode="r", *a, **kw):
            entry = original(bundle, name, mode, *a, **kw)
            if mode == "w" and name == "outputs/"+first["output"]:
                return interrupt(entry)
            return entry

        with patch.object(project_package.ZipFile, "open", entry_open):
            with self.assertRaises(OSError) as caught:
                routes.project_protection(args)
        self.assertEqual(caught.exception.errno, errno.ENOSPC)
        self.assertEqual(writes, [5])
        self.assertEqual(self.state(), before)
        rename = Path.rename

        def move(source, destination):
            if source.parent == self.packages and source.suffix == ".partial":
                raise full()
            return rename(source, destination)

        with patch.object(Path, "rename", move):
            with self.assertRaises(OSError) as caught:
                routes.project_protection(args)
        self.assertEqual(caught.exception.errno, errno.ENOSPC)
        self.assertEqual(self.state(), before)
        retry = Path(routes.project_protection(args)["path"])
        self.assertNotEqual(retry, previous)
        for package in (previous, retry):
            with ZipFile(package) as archive:
                self.assertIsNone(archive.testzip())
                self.assertEqual(archive.read("outputs/"+first["output"]), Path(first["path"]).read_bytes())
        self.assertEqual(set(self.packages.iterdir()), {previous, retry})

    def test_publication_partial_write_and_close_failure(self):
        first = routes.project_publication(self.query)
        before = self.state()
        original = Path.open
        attempts = []

        class Writer:
            def __init__(self, stream, phase):
                self.stream = stream
                self.phase = phase

            def __enter__(self):
                return self

            def fileno(self):
                return self.stream.fileno()

            def write(self, chunk):
                if self.phase == "write":
                    self.stream.write(chunk[:11])
                    attempts.append(self.phase)
                    raise full()
                return self.stream.write(chunk)

            def __exit__(self, exc, *_):
                self.stream.close()
                if not exc and self.phase == "close":
                    attempts.append(self.phase)
                    raise full()

        def opened(path, mode="r", *args, **kwargs):
            stream = original(path, mode, *args, **kwargs)
            if path.parent == self.folder and mode == "xb":
                return Writer(stream, phase)
            return stream

        for phase in ("write", "close"):
            with patch.object(Path, "open", opened):
                with self.assertRaises(OSError) as caught:
                    routes.project_publication(self.query)
            self.assertEqual(caught.exception.errno, errno.ENOSPC)
            self.assertEqual(self.state(), before)
        self.assertEqual(attempts, ["write", "close"])
        self.check_recovery(first, routes.project_publication(self.query))

    def test_batch_registration_failure(self):
        from workbench import batches

        def run(action, **params):
            return batches.handle(self.db, dict(action=action, project=self.project, **params))

        spec = run("save", title="合成峰表", result=self.result)
        job = run("create", template=spec["id"], assets=[self.asset])["id"]
        self.assertEqual(run("step", job=job)["items"][0]["status"], "done")
        args = (self.db, self.project, job, self.folder)
        previous = batches.export_completed(*args)
        before = self.state()
        with self.full_during_registration():
            with self.assertRaises(sqlite3.OperationalError):
                batches.export_completed(*args)
        self.assertEqual(self.state(), before)
        retry = batches.export_completed(*args)
        self.assertNotEqual(retry["path"], previous["path"])
        self.assertEqual(outputs.inspect(self.db, self.project, retry["output"], self.folder)["status"], "verified")

    def test_external_replacement_survives_registration_failure(self):
        first = routes.project_csv(self.query)
        history = outputs.history(self.db, self.project)
        old = Path(first["path"])
        candidate = old.with_stem(old.stem+"_v2")

        def fail(store, project, kind, path, links, payload=None):
            self.assertEqual(path, candidate)
            replacement = self.root/"replacement"
            replacement.write_bytes(path.read_bytes())
            replacement.replace(path)
            raise full()

        with patch.object(outputs, "register", fail):
            with self.assertRaises(OSError) as caught:
                routes.project_csv(self.query)
        self.assertEqual(caught.exception.errno, errno.ENOSPC)
        self.assertEqual(candidate.read_bytes(), old.read_bytes())
        self.assertEqual(outputs.history(self.db, self.project), history)

    def test_simple_exports_rollback_without_losing_existing_links(self):
        for export in (routes.project_csv, routes.project_json, routes.project_report):
            with self.subTest(export=export.__name__):
                previous = export(self.query)
                before = self.state()
                with self.full_during_registration():
                    with self.assertRaises(sqlite3.OperationalError):
                        export(self.query)
                self.assertEqual(self.state(), before)
                retry = export(self.query)
                path = Path(previous["path"])
                self.assertEqual(Path(retry["path"]), path.with_stem(path.stem+"_v2"))
                self.assertEqual(outputs.inspect(self.db, self.project, retry["output"],
                                                 self.folder)["status"], "verified")

    def test_replaced_on_failed_close_is_not_removed(self):
        from core.output import save_version
        path = self.root/"test.csv"
        original = Path.open

        @contextmanager
        def failed_close(candidate, mode):
            with original(candidate, mode) as handle:
                yield handle
            other = self.root/"other.csv"
            with original(other, "xb") as external:
                external.write(b"external")
            other.replace(candidate)
            raise full()

        with patch.object(Path, "open", failed_close):
            with self.assertRaises(OSError) as caught:
                save_version(path, b"mine")
        self.assertEqual(caught.exception.errno, errno.ENOSPC)
        self.assertEqual(path.read_bytes(), b"external")
        self.assertEqual(save_version(path, b"mine"), self.root/"test_v2.csv")

    def test_replaced_before_registration_is_not_adopted(self):
        from core import output
        save = output.save_version
        replacement = self.root/"replacement"
        replacement.write_bytes(b"keep me")

        def swap(*args, **kwargs):
            path, owner = save(*args, **kwargs)
            replacement.replace(path)
            return path, owner

        with patch.object(output, "save_version", swap):
            with self.assertRaises(OSError):
                routes.project_json(self.query)
        self.assertEqual(outputs.history(self.db, self.project)["items"], [])
        self.assertEqual([p.read_bytes() for p in self.folder.iterdir()], [b"keep me"])
