"""Kill only an explicitly blocked child, using disposable, synthetic SQLite data."""
from hashlib import sha256
import os
from pathlib import Path
from random import Random
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch
from uuid import UUID
from zipfile import ZipFile


HERE = Path(__file__).resolve().parent
LIBRARY = Path("项目") / "projects.sqlite3"
if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parent))
    if sys.argv[1:2] == ["--child"]:
        from core import settings
        settings.app_dir = settings._app_dir = lambda: os.environ["CRYSTAL_DATA_ROOT"]

from workbench import archive, outputs, project_package, protection, workflow_groups
from workbench.store import Projects


def child(mode, key):
    root = Path(os.environ["CRYSTAL_DATA_ROOT"]).resolve()
    if root.parent != HERE or not root.name.startswith("interrupt-") or not (root / LIBRARY).is_file():
        raise RuntimeError("Not an isolated test library")

    def barrier():
        # The parent keeps stdin open and never sends data. An early parent
        # exit causes EOF and an exception instead of allowing publication.
        (root / "ready").touch(exist_ok=False)
        sys.stdin.buffer.read(1)
        raise RuntimeError("Parent disappeared")

    if mode == "backup":
        class PauseBeforeManifest(ZipFile):
            def writestr(self, name, *args, **kwargs):
                if name == "manifest.json":
                    self.fp.flush()
                    os.fsync(self.fp.fileno())
                    barrier()
                return super().writestr(name, *args, **kwargs)

        with patch.object(archive, "ZipFile", PauseBeforeManifest):
            archive.backup(Projects(root / LIBRARY), root)
    elif mode == "restore":
        verify = workflow_groups.verify_groups

        def before_commit(db):
            verify(db)
            if db.in_transaction and db.execute("SELECT count(*) FROM results").fetchone()[0]:
                barrier()

        with patch.object(workflow_groups, "verify_groups", before_commit):
            archive.restore(root / "备份" / key, root)
    elif mode == "snapshot":
        write = protection.Incremental.write

        def after_new_blocks(sink, data):
            if not sink.logical:
                # Force a journal-backed spill without depending on SQLite build defaults.
                sink.db.execute("PRAGMA cache_size=32")
            write(sink, data)
            if sink.db.in_transaction and sink.added >= project_package.CHUNK:
                barrier()

        with patch.object(protection.Incremental, "write", after_new_blocks):
            protection.handle(root / LIBRARY, root, dict(action="tick"))
    elif mode == "recover":
        unpack = project_package.unpack

        def before_publish(bundle, target):
            unpack(bundle, target)
            barrier()

        with patch.object(project_package, "unpack", before_publish):
            protection.handle(root / LIBRARY, root, dict(action="recover", id=key))
    raise RuntimeError("Did not reach the requested barrier")


class RecoveryInterruption(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=HERE, prefix="interrupt-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = Projects(self.root / LIBRARY)
        self.project = self.store.create("合成样品 Ω")["id"]
        self.raw = ("x,y\n" + "".join(f"{x},{1+max(0,9-abs(x-20))}\n" for x in range(41))).encode()
        self.asset = self.store.import_file(self.project, "原谱.csv", "raman", self.raw)["id"]
        self.result = self.store.calculate(self.project, self.asset, "peaks", dict(distance=1))
        self.copies = self.root / "恢复副本"
        self.folder = self.root / "备份"

    def interrupt(self, mode, key="-"):
        env = dict(os.environ, CRYSTAL_PROJECT_DB=str(self.store.path), MPLBACKEND="Agg")
        for name in ("CRYSTAL_DATA_ROOT", "TEMP", "TMP", "TMPDIR", "MPLCONFIGDIR", "APPDATA", "LOCALAPPDATA"):
            env[name] = str(self.root)
        cmd = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()), "--child", mode, key]
        log = self.root / "child.log"
        with log.open("xb") as stream, subprocess.Popen(
                cmd, cwd=HERE.parent, env=env, stdin=subprocess.PIPE, stdout=stream,
                stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
            try:
                deadline = time.monotonic() + 60
                while not (self.root / "ready").is_file():
                    if proc.poll() is not None or time.monotonic() >= deadline:
                        self.fail(f"{mode} barrier failed: {log.read_text(encoding='utf8', errors='replace')}")
                    time.sleep(.025)
                self.assertIsNone(proc.poll())
            finally:
                if proc.poll() is None:
                    proc.kill()
                proc.wait(timeout=15)
            self.assertNotEqual(proc.returncode, 0)

    def act(self, action, **values):
        return protection.handle(self.store.path, self.root, dict(action=action, **values))

    def check_copy(self, root, count=1):
        path = Path(root) / LIBRARY
        self.assertTrue(path.is_file())  # Projects would otherwise create a new empty database.
        store = Projects(path)
        self.assertEqual(len(store.list()), count)
        self.assertEqual(store.asset(self.project, self.asset)["content"], self.raw)
        self.assertEqual(store.result(self.project, self.result["id"]), self.result)
        with store.connect() as db:
            self.check_integrity(db)

    def check_integrity(self, db):
        self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.assertIsNone(db.execute("PRAGMA foreign_key_check").fetchone())

    def check_restore(self, restore, mode, key):
        previous = Path(restore()["path"])
        before = (previous / LIBRARY).read_bytes()
        self.store.create("恢复点之后的样品")
        current = self.store.path.read_bytes()
        self.interrupt(mode, key)
        self.assertEqual(list(self.copies.glob("*/项目/projects.sqlite3")), [previous / LIBRARY])
        self.check_copy(self.root, 2)
        retry = Path(restore()["path"])
        self.assertEqual(retry.parent, self.copies)
        self.assertNotEqual(previous, retry)
        self.assertEqual((previous / LIBRARY).read_bytes(), before)
        self.assertEqual(self.store.path.read_bytes(), current)
        self.check_copy(previous)
        self.check_copy(retry)
        self.check_copy(self.root, 2)

    def test_backup_before_manifest(self):
        original = Path(archive.backup(self.store, self.root)["path"])
        before = original.read_bytes()
        self.store.create("尚未备份的样品")
        self.interrupt("backup")
        self.assertEqual(list(self.folder.glob("*.crystalbackup")), [original])
        partial, = self.folder.glob("*.partial")
        self.assertGreater(partial.stat().st_size, 0)
        with self.assertRaises(ValueError):
            archive.restore(partial, self.root)
        retry = Path(archive.backup(Projects(self.store.path), self.root)["path"])
        self.assertNotEqual(original, retry)
        self.assertEqual(original.read_bytes(), before)
        self.check_copy(archive.restore(original, self.root)["path"])
        self.check_copy(archive.restore(retry, self.root)["path"], 2)
        self.check_copy(self.root, 2)

    def test_existing_partial_and_final_are_never_replaced(self):
        key = UUID(int=1234)
        review = self.act("preview", project=self.project)["review"]
        for module, folder, filename, save in (
            (archive, self.folder, "样品库-000000000000.crystalbackup",
             lambda: archive.backup(self.store, self.root)),
            (project_package, self.root / "项目包", "科研项目-000000000000.crystalproject",
             lambda: self.act("export", project=self.project, review=review, confirmed=True)),
        ):
            folder.mkdir(exist_ok=True)
            final = folder / filename
            pending = final.with_suffix(".partial")
            with self.subTest(module=module.__name__), patch.object(module, "uuid4", return_value=key):
                pending.write_bytes(b"unrelated work in progress")
                with self.assertRaises(FileExistsError):
                    save()
                self.assertEqual(pending.read_bytes(), b"unrelated work in progress")
                self.assertFalse(final.exists())
                pending.rename(final)
                with self.assertRaises(FileExistsError):
                    save()
                self.assertEqual(final.read_bytes(), b"unrelated work in progress")
                self.assertFalse(pending.exists())

    def test_final_appearing_during_write_survives(self):
        path = self.root / "parallel.crystalbackup"
        with self.assertRaises(FileExistsError):
            with archive.new_bundle(path) as bundle:
                bundle.writestr("record", b"new")
                path.write_bytes(b"parallel")
        self.assertEqual(path.read_bytes(), b"parallel")
        self.assertFalse(path.with_suffix(".partial").exists())

    def test_failed_publish_keeps_foreign_or_modified_pending(self):
        for action in ("replace", "modify"):
            path = self.root / f"{action}.crystalbackup"
            pending = path.with_suffix(".partial")

            def fail(source, destination, **kwargs):
                self.assertEqual((source, destination), (pending, path))
                if action == "replace":
                    other = self.root / "another-file"
                    other.write_bytes(b"external")
                    other.replace(source)
                else:
                    source.write_bytes(b"external")
                raise PermissionError("publication denied")

            hook = patch.object(Path, "rename", fail) if os.name == "nt" else patch.object(os, "link", fail)
            with self.subTest(action=action), hook:
                with self.assertRaises(PermissionError):
                    with archive.new_bundle(path) as bundle:
                        bundle.writestr("record", b"new")
                self.assertEqual(pending.read_bytes(), b"external")
                self.assertFalse(path.exists())

    def test_portable_restore_before_sqlite_commit(self):
        backup = Path(archive.backup(self.store, self.root)["path"])
        self.check_restore(lambda: archive.restore(backup, self.root), "restore", backup.name)
        pending, = self.copies.glob("*/项目/projects.partial")
        self.assertFalse(pending.with_suffix(".sqlite3").exists())

    def test_incremental_rollback_after_disk_spill(self):
        point = self.act("snapshot")["id"]
        before = self.act("catalog")
        path = Path(before["folder"]) / "recovery.sqlite3"
        original_size = path.stat().st_size
        # Use distinct, poorly compressible blocks, so rollback must reclaim disk pages.
        output = self.root / "分析结果" / "合成.jsonl"
        output.parent.mkdir()
        payload = b'"' + Random(47).randbytes(project_package.CHUNK).hex().encode() + b'"\n'
        output.write_bytes(payload)
        outputs.register(self.store, self.project, "extension", output, [(self.result["id"], None)])
        self.interrupt("snapshot")
        self.assertGreater(path.stat().st_size, original_size)
        self.assertGreater(Path(str(path) + "-journal").stat().st_size, 0)
        after = self.act("catalog")
        self.assertFalse(Path(str(path) + "-journal").exists())
        self.assertEqual(after["points"], before["points"])
        self.assertEqual(after["compressed"], before["compressed"])
        with protection.vault(self.root) as db:
            self.check_integrity(db)
            self.assertIsNone(db.execute("SELECT 1 FROM blocks b WHERE NOT EXISTS "
                                         "(SELECT 1 FROM entries e WHERE e.hash=b.hash)").fetchone())
        self.assertTrue(self.act("verify", id=point)["verified"])
        retry = self.act("tick")
        self.assertEqual(retry["counts"]["outputs"], 1)
        self.assertEqual(len(self.act("catalog")["points"]), 2)
        restored = Path(self.act("recover", id=retry["id"])["path"])
        self.check_copy(restored)
        self.assertEqual(sha256((restored / "分析结果" / output.name).read_bytes()).digest(),
                         sha256(payload).digest())
        self.check_copy(self.root)

    def test_snapshot_recovery_before_publication(self):
        point = self.act("snapshot")["id"]
        folder = Path(self.act("catalog")["folder"])
        other = folder / "tmp-old" / "recovery.crystalproject"
        other.parent.mkdir()
        other.write_bytes(b"not owned by this run")
        before = set(folder.rglob("*"))
        self.check_restore(lambda: self.act("recover", id=point), "recover", point)
        self.assertEqual(set(folder.rglob("*")), before)
        self.assertEqual([r["id"] for r in self.act("catalog")["points"]], [point])
        self.assertTrue(self.act("verify", id=point)["verified"])
        self.assertEqual(other.read_bytes(), b"not owned by this run")
        self.assertEqual(set(folder.rglob("*")), before)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--child"]:
        child(*sys.argv[2:])
    else:
        unittest.main()
