"""Native Windows launcher tests with inert PE resources and no actual app."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT/"packaging"), str(ROOT/"tests"), *sys.path]):
    import branding
    import verify_candidate as verifier
    import workspace_launcher as native
    from test_verify_offline import version_fixture


@unittest.skipUnless(os.name == "nt", "requires the Windows release toolchain")
class NativeLauncher(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory(prefix="启动 μ ", dir=ROOT/"tests")
        cls.addClassCleanup(tmp.cleanup)
        root = Path(tmp.name)
        cls.candidate = "candidate-v5.0.2-abcd1234"
        cls.target = root / "compiled"
        cls.version = b"name: example\nversion: 5.0.2\n"
        source = root / "manifest.yaml"
        source.write_bytes(cls.version)
        cls.data = {name: b"synthetic" for name in native.FILES}
        cls.data[native.PROGRAM] = version_fixture(major=5, minor=0, patch=2)
        cls.data[native.MANIFEST] = cls.version
        for name, content in cls.data.items():
            path = cls.target / "_desktop_build" / cls.candidate / "CrystalDataToolkit" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        cls.launcher, cls.receipt = native.build(cls.target, cls.candidate, source)

    def setUp(self):
        tmp = TemporaryDirectory(dir=self.target.parent)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.stage = self.root / "_desktop_build"
        self.app = self.stage / self.candidate / "CrystalDataToolkit"
        for name, data in self.data.items():
            p = self.app / name
            p.parent.mkdir(exist_ok=True, parents=True)
            p.write_bytes(data)
        self.exe = self.root / "Start.exe"
        self.record = self.stage / self.receipt.name
        self.source = self.root / "desktop/flutter_ui/pubspec.yaml"
        self.source.parent.mkdir(parents=True)
        self.source.write_bytes(self.version)
        shutil.copyfile(self.launcher, self.exe)
        shutil.copyfile(self.receipt, self.record)

    def probe(self, code, option="--check-only"):
        system = Path(os.environ["SystemRoot"])
        result = subprocess.run([self.exe, option], cwd=self.app.parent, capture_output=True,
            timeout=10, env=dict(SystemRoot=str(system), WINDIR=str(system), PATH=""))
        self.assertEqual(result.returncode, code, result.stderr)
        expected = str(self.app / native.PROGRAM) if code == 0 else ""
        self.assertEqual(result.stdout.decode("utf8").strip(), expected)

    def test_native_x64_gui_and_current_icons(self):
        import pefile
        with pefile.PE(str(self.exe)) as pe:
            self.assertEqual(pe.OPTIONAL_HEADER.Subsystem, 2)  # WINDOWS_GUI, no terminal
            self.assertEqual(pe.FILE_HEADER.Machine, 0x8664)
            self.assertFalse(pe.is_dll())
            self.assertLessEqual({lib.dll.decode().lower() for lib in pe.DIRECTORY_ENTRY_IMPORT},
                                 {"bcrypt.dll", "kernel32.dll", "user32.dll", "version.dll"})
        verifier.verify_pe(self.exe, "5.0.2.0")
        branding.verify_pe_icon(self.exe, branding.verify_sources()[1], 101)
        self.probe(0)
        self.probe(0, "-CheckOnly")
        self.probe(2, "--arbitrary-path")

    def test_source_manifest_cases(self):
        cases = json.loads((ROOT/"tests/launcher_versions.json").read_bytes())
        self.assertEqual(len({c["id"] for c in cases}), 10)
        self.assertEqual(sum(c["ok"] for c in cases), 3)
        for case in cases:
            with self.subTest(name=case["id"]):
                self.source.write_bytes(case["manifest"].encode("utf8"))
                self.probe(0 if case["ok"] else 11)
        for extra in (b"version: 5.0.2+0\n", b"version: 5.0.2\x00", b"\xff\nversion: 5.0.2"):
            self.source.write_bytes(extra)
            self.probe(11)

    def test_no_fallback_to_another_receipt_or_target(self):
        old = self.stage / "verified-v5.0.1.json"
        self.record.rename(old)
        self.probe(10)
        original = json.loads(old.read_bytes())
        for name in ("candidate-v5.0.1-abcd1234", "../other", "candidate-v5.0.2-abcdefgh"):
            self.record.write_text(json.dumps(dict(original, candidate=name)), encoding="ascii")
            self.probe(12)
        self.record.write_text(json.dumps(dict(original, version="5.0.1.0")), encoding="ascii")
        self.probe(12)
        self.assertEqual(json.loads(old.read_bytes()), original)

    def test_each_protected_file_and_updated_receipt_are_checked(self):
        for key, raw in self.data.items():
            with self.subTest(key=key):
                path = self.app / key
                path.write_bytes(raw+b"changed")
                self.probe(13)
                forged = native.record_for(self.app, self.candidate, ("5.0.2", "5.0.2.0"))
                self.record.write_text(json.dumps(forged, sort_keys=True), encoding="ascii")
                self.probe(12)
                path.write_bytes(raw)
                shutil.copyfile(self.receipt, self.record)
        self.probe(0)

    def test_matching_hashes_cannot_approve_old_pe_or_server_metadata(self):
        for key, invalid in ((native.PROGRAM, version_fixture(patch=1)),
                             (native.MANIFEST, b"name: example\nversion: 5.0.1\n")):
            with self.subTest(key=key), TemporaryDirectory(dir=self.root) as work:
                root = Path(work)
                app = root / "_desktop_build" / self.candidate / "CrystalDataToolkit"
                shutil.copytree(self.app, app)
                (app / key).write_bytes(invalid)
                launcher, _ = native.build(root, self.candidate, self.source)
                probe = subprocess.run([launcher, "--check-only"], cwd=root, timeout=10,
                                       capture_output=True)
                self.assertEqual(probe.returncode, 11, probe.stderr)
                self.assertFalse(probe.stdout)

    def test_hard_links_do_not_redirect_program_files(self):
        copy = self.root / "linked"
        os.link(self.app / native.PROGRAM, copy)
        self.probe(10)

    def test_no_overwrite_of_unknown_executable_or_unchecked_receipt(self):
        protected = b"unrelated"
        self.exe.write_bytes(protected)
        with self.assertRaisesRegex(ValueError, "未识别"):
            native.activate(self.launcher, self.receipt, self.app)
        self.assertEqual(self.exe.read_bytes(), protected)
        self.assertFalse((self.stage / native.STAMP).exists())
        (self.app / native.MANIFEST).write_bytes(b"version: 5.0.1")
        with self.assertRaisesRegex(ValueError, "文件发生变化"):
            native.activate(self.launcher, self.receipt, self.app)

    def test_activation_rolls_back_if_final_probe_fails(self):
        scratch = self.root / "staging"
        scratch.mkdir()
        exe = scratch / self.exe.name
        info = scratch / self.record.name
        shutil.copyfile(self.launcher, exe)
        shutil.copyfile(self.receipt, info)
        stamp = self.stage / native.STAMP
        self.exe.write_bytes(b"mock earlier launcher")
        stamp.write_text(native.digest(self.exe), encoding="ascii")
        self.record.write_bytes(b"mock older receipt")
        before = {p: p.read_bytes() for p in (self.exe, self.record, stamp)}
        with patch.object(native, "check", side_effect=ValueError("stale")):
            with self.assertRaisesRegex(ValueError, "stale"):
                native.activate(exe, info, self.app)
        self.assertTrue(all(p.read_bytes() == data for p, data in before.items()))
        self.assertTrue(exe.is_file() and info.is_file())
        native.activate(exe, info, self.app)
        self.assertEqual(stamp.read_text(), native.digest(self.exe))
        self.probe(0)
