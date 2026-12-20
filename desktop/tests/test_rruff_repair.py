"""Offline, consent-only component recovery, including synthetic Windows link cases."""
import json
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
from zipfile import ZipFile

from workbench import first_run as wizard


class Repair(TestCase):
    key = "unrated_unoriented"

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory(dir=Path(__file__).parent)))
        self.enterContext(patch.object(wizard.settings, "data_root", return_value=self.root))
        self.opener = Mock(side_effect=AssertionError("network"))
        self.service = wizard.Installer(self.opener)
        self.archive, self.index = wizard.targets(self.root)[self.key]
        self.archive.parent.mkdir()

    def catalog(self):
        return next(x for x in self.service.handle({"action":"catalog"})["items"] if x["key"] == self.key)

    def create(self):
        with ZipFile(self.archive,"x") as z:
            z.writestr("Quartz.txt", "##NAMES=Quartz\n##RRUFFID=SYN001\n100,15\n101,18\n")

    def run_repair(self, consent=True, **extra):
        start = self.service.handle(dict(action="repair_index",key=self.key,confirm=consent,**extra))
        self.assertEqual(start["action"],"repair_index")
        self.service.worker.join(10)
        self.assertFalse(self.service.worker.is_alive())
        return self.service.handle({"action":"status"})

    def test_recovery_cases(self):
        cases = json.loads(Path(__file__).with_name("rruff_repair_cases.json").read_bytes())
        self.assertEqual([c["id"] for c in cases], [f"R{i:02}" for i in range(1,9)])
        for case in cases:
            with self.subTest(case=case["id"], intent=case["zh"]):
                self.index.unlink(missing_ok=True)
                self.archive.unlink(missing_ok=True)
                if case["zip"] in ("good","link"):
                    self.create()
                elif case["zip"] == "corrupt":
                    self.archive.write_bytes(b"truncated")
                if case["index"] != "missing":
                    self.index.write_bytes(b"preserve index")
                prior = {p:p.read_bytes() for p in self.archive.parent.iterdir()}
                links = {p for p,k in [(self.index,"index"), (self.archive,"zip")] if case[k]=="link"}
                # Exercise the reparse flag even without symlink privileges.
                original = Path.lstat
                def lstat(p):
                    st = original(p)
                    if p in links:
                        return SimpleNamespace(st_mode=st.st_mode, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
                    return st
                with patch.object(Path, "lstat", lstat):
                    row = self.catalog()
                    self.assertEqual(row["repairable"],case["id"] in ("R01","R02","R06"))
                    expected = case["outcome"]
                    if expected == "refused":
                        with self.assertRaises(ValueError):
                            self.run_repair(case["consent"])
                    elif expected == "invalid":
                        self.assertEqual(self.run_repair()["failed"][0]["key"], self.key)
                    else:
                        self.assertEqual(self.run_repair()["done"],[self.key])
                        self.assertEqual(self.catalog()["state"],"ready")
                        self.assertIn("Quartz,SYN001,", self.index.read_text("utf-8-sig"))
                        prior[self.index] = self.index.read_bytes()
                self.assertEqual({p:p.read_bytes() for p in self.archive.parent.iterdir()},prior)
                self.opener.assert_not_called()

    def test_concurrent_index_and_cancel(self):
        self.create()
        original = self.service.verify
        def write_elsewhere(stream, target):
            original(stream,target)
            self.index.write_bytes(b"another writer")
        with patch.object(self.service, "verify", side_effect=write_elsewhere):
            self.assertEqual(self.run_repair()["failed"][0]["key"], self.key)
        self.assertEqual(self.index.read_bytes(), b"another writer")
        self.index.unlink()
        def cancel(stream,target):
            original(stream,target)
            self.service.handle({"action":"cancel"})
        with patch.object(self.service, "verify", side_effect=cancel):
            self.assertEqual(self.run_repair()["state"],"cancelled")
        self.assertFalse(self.index.exists())
        self.assertEqual(self.run_repair()["done"], [self.key])
        self.opener.assert_not_called()

    def test_no_remote_or_path_arguments(self):
        self.create()
        for arg in (dict(online=True),dict(path="other.zip"),dict(local={}),dict(keys=["guide"])):
            with self.assertRaises(ValueError):
                self.run_repair(**arg)
        self.opener.assert_not_called()
