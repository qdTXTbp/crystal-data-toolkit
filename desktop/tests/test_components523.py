"""Offline component integrity tests. Never run a downloaded executable here."""
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Event, Timer
import time
import tarfile
import tempfile
from unittest import TestCase
from unittest.mock import patch
import zipfile

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from workbench import components523 as app
from workbench import components523_fetch as fetch
from workbench import components523_manifest as kit


def tar_bytes(files):
    data = BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as archive:
        for name, raw in files.items():
            info = tarfile.TarInfo(name)
            if raw is None:
                info.type = tarfile.SYMTYPE
                info.linkname = "not-a-library"
                archive.addfile(info)
            else:
                info.size = len(raw)
                archive.addfile(info, BytesIO(raw))
    return data.getvalue()


def zip_bytes(files):
    data = BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        for name, raw in files.items():
            archive.writestr(name, raw)
    return data.getvalue()


def digest(raw):
    return sha256(raw).hexdigest()


def package(kind, raw):
    return kit.Package("Sample " + kind, kind, "https://github.com/never-called", digest(raw), len(raw))


class Offline(TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name).resolve()
        self.root = self.home / "本机 组件"
        self.manager = app.ComponentManager(self.root)
        self.patch(app, "_supported", return_value=True)
        self.locations = self.patch(app, "_locations", return_value=[])
        self.probe = self.patch(app, "_probe")
        self.patch(kit, "SCRIPT_SHA256", digest(b"known script"))
        self.patch(kit, "VERSIONS", {digest(b"known version"): kit.VERSION})
        self.packages = {}
        source = f"GSAS-II-{kit.COMMIT}/"
        for kind, raw in (
            ("source", zip_bytes({source + "LICENSE": b"keep",
                                  source + "GSASII/GSASIIscriptable.py": b"known script",
                                  source + "GSASII/git_verinfo.py": b"known version",
                                  source + "docs/ignore": b"unused"})),
            ("binary", tar_bytes({"pyspg.cp312-win_amd64.pyd": b"test",
                                  "pypowder.cp312-win_amd64.pyd": b"native"})),
            ("python", tar_bytes({"python/python.exe": b"dummy offline fixture"})),
            ("wheel", zip_bytes({"numpy/__init__.py": b"# fixture", "numpy.dist-info/LICENSE": b"license"})),
        ):
            self.packages[package(kind, raw)] = raw
        self.patch(kit, "PACKAGES", tuple(self.packages))
        self.opened = self.patch(fetch, "_open", side_effect=lambda p, cancel: BytesIO(self.packages[p]))

    def patch(self, module, name, *args, **kwargs):
        p = patch.object(module, name, *args, **kwargs)
        self.addCleanup(p.stop)
        return p.start()

    def installed(self):
        return self.manager.run("install", confirmed=True)

    def external(self):
        root = self.home / "local"
        (root / "GSASII").mkdir(parents=True)
        python = root / "python.exe"
        python.write_bytes(b"dummy external")
        (root / "GSASII/GSASIIscriptable.py").write_bytes(b"known script")
        (root / "GSASII/git_verinfo.py").write_bytes(b"known version")
        self.locations.return_value = [(python, root, False)]
        return next(item["id"] for item in self.manager.status()["candidates"] if not item["managed"])

    def test_pure_discovery_then_explicit_association(self):
        candidate = self.external()
        before = self.manager.status()
        self.assertFalse(self.root.exists())
        self.assertFalse(before["ready"])
        self.probe.assert_not_called()
        self.opened.assert_not_called()
        for value in (None, False, 1, "true"):
            with self.assertRaisesRegex(ValueError, "确认"):
                self.manager.run("link", candidate=candidate, confirmed=value)
        state = self.manager.run("link", candidate=candidate, confirmed=True)
        self.assertTrue(state["ready"])
        runtime = self.manager.runtime()
        self.assertEqual(Path(runtime["root"]), self.home / "local")
        self.assertNotIn(str(self.home), self.manager.state.read_text(encoding="utf-8"))
        self.assertFalse(self.manager.run("unlink")["linked"])
        self.assertTrue(Path(runtime["python"]).is_file())
        self.assertTrue(Path(runtime["root"]).is_dir())
        with self.assertRaisesRegex(ValueError, "自检"):
            self.manager.runtime()
        self.opened.assert_not_called()

    def test_invalid_request_and_bad_fingerprint_never_start_program(self):
        candidate = self.external()
        for action, key in (("link", str(self.home / "local/python.exe")), ("install", "x"),
                            ("check", candidate), ("link", 2), ("uninstall", "")):
            with self.assertRaises(ValueError):
                self.manager.run(action, candidate=key, confirmed=True)
        (self.home / "local/python.exe").write_bytes(b"replaced")
        with self.assertRaisesRegex(ValueError, "检测结果"):
            self.manager.run("link", candidate=candidate, confirmed=True)
        (self.home / "local/GSASII/GSASIIscriptable.py").write_bytes(b"changed")
        self.assertEqual(self.manager.status()["candidates"], [])
        self.probe.assert_not_called()
        self.opened.assert_not_called()

    def test_kit_install_reopen_reuse_and_shutdown(self):
        events = []
        state = self.manager.run("install", confirmed=True,
                                 progress=lambda percent, label: events.append(percent))
        self.assertEqual(events, sorted(events))
        self.assertTrue(state["active"]["managed"])
        self.assertTrue(state["ready"])
        self.assertFalse(state["can_rollback"])
        self.assertEqual(self.opened.call_count, 4)
        runtime = app.ComponentManager(self.root).runtime()
        self.assertEqual(runtime["version"], kit.VERSION)
        self.assertTrue((Path(runtime["root"]) / "LICENSE").is_file())
        self.assertFalse((Path(runtime["root"]) / "docs").exists())
        wheel = Path(runtime["python"]).parent / "Lib/site-packages/numpy/__init__.py"
        self.assertEqual(wheel.read_bytes(), b"# fixture")
        self.assertFalse(self.manager.run("unlink")["ready"])
        self.assertTrue(self.installed()["ready"])
        self.assertEqual(self.opened.call_count, 4)
        self.assertEqual(len(list(self.root.glob("gsas-*"))), 1)

    def test_mutated_library_blocks_refinement_and_repair_keeps_old_copy(self):
        self.installed()
        path = Path(self.manager.runtime()["root"]) / "GSASII/pyspg.cp312-win_amd64.pyd"
        path.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "组件文件"):
            self.manager.runtime()
        with self.assertRaisesRegex(ValueError, "摘要"):
            self.manager.run("check")
        self.assertFalse(self.manager.status()["ready"])
        self.probe.assert_called_once()
        self.assertTrue(self.installed()["ready"])
        self.assertEqual(path.read_bytes(), b"changed")
        self.assertNotEqual(path.parent.parent, Path(self.manager.runtime()["root"]))

    def test_cancel_during_download_or_probe_keeps_original(self):
        candidate = self.external()
        self.manager.run("link", candidate=candidate, confirmed=True)
        original = self.manager.state.read_bytes()
        for stop_at in (0, 80, 90, 98):
            cancel = Event()
            with self.assertRaises(InterruptedError):
                self.manager.run("install", confirmed=True, cancel=cancel,
                                 progress=lambda p, _: cancel.set() if p >= stop_at else None)
            self.assertEqual(self.manager.state.read_bytes(), original)
            self.assertEqual(list(self.root.glob("gsas-*")), [])
        self.assertTrue(self.manager.status()["ready"])

    def test_failed_activation_rechecks_old_engine(self):
        previous = self.external()
        self.manager.run("link", candidate=previous, confirmed=True)
        checks = []

        def probe(engine, folder, cancel):
            checks.append(engine.id)
            if engine.slot:
                raise ValueError("测试自检失败。")

        self.probe.side_effect = probe
        before = self.manager.state.read_bytes()
        with self.assertRaisesRegex(ValueError, "上一版本复验通过"):
            self.installed()
        self.assertEqual(len(checks), 2)
        self.assertEqual(checks[-1], previous)
        self.assertEqual(self.manager.state.read_bytes(), before)
        self.assertEqual(self.manager.status()["active"]["id"], previous)
        self.assertEqual(list(self.root.glob("gsas-*")), [])

    def test_explicit_rollback_revalidates(self):
        previous = self.external()
        self.manager.run("link", candidate=previous, confirmed=True)
        now = self.installed()
        self.assertTrue(now["can_rollback"])
        with self.assertRaisesRegex(ValueError, "确认"):
            self.manager.run("rollback")
        restored = self.manager.run("rollback", confirmed=True)
        self.assertEqual(restored["active"]["id"], previous)
        self.assertEqual(restored["previous"]["id"], now["active"]["id"])
        self.assertEqual(self.probe.call_count, 3)
        self.assertTrue(Path(self.manager.runtime()["python"]).is_file())

    def test_blocked_replace_does_not_lose_previous_state(self):
        candidate = self.external()
        self.manager.run("link", candidate=candidate, confirmed=True)
        original = self.manager.state.read_bytes()
        with patch.object(Path, "replace", side_effect=PermissionError):
            with self.assertRaisesRegex(ValueError, "权限"):
                self.installed()
        self.assertEqual(self.manager.state.read_bytes(), original)
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ["gsas.json", "gsas.lock"])

    def test_bad_previous_is_not_invoked_on_rollback(self):
        candidate = self.external()
        self.manager.run("link", candidate=candidate, confirmed=True)
        active = self.installed()["active"]
        (self.home / "local/GSASII/another.py").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "摘要"):
            self.manager.run("rollback", confirmed=True)
        self.assertEqual(self.manager.status()["active"], active)
        self.assertEqual(self.probe.call_count, 2)

    def test_failure_of_active_engine_allows_verifying_last_good(self):
        candidate = self.external()
        self.manager.run("link", candidate=candidate, confirmed=True)
        self.installed()
        self.probe.side_effect = [ValueError("失败"), None]
        with self.assertRaisesRegex(ValueError, "可选择回退"):
            self.manager.run("check")
        self.assertFalse(self.manager.status()["ready"])
        self.probe.side_effect = None
        restored = self.manager.run("rollback", confirmed=True)
        self.assertEqual(restored["active"]["id"], candidate)
        self.assertTrue(restored["ready"])

    def test_corrupt_and_interrupted_transfer_never_extract(self):
        first = next(iter(self.packages))
        raw = self.packages[first]
        for data, reason in ((raw[:-1], "下载中断"), (raw + b"x", "大小"), (b"_" + raw[1:], "SHA-256")):
            self.packages[first] = data
            with self.assertRaisesRegex(ValueError, reason):
                self.installed()
            self.assertFalse(self.manager.state.exists())
            self.assertEqual(list(self.root.glob("gsas-*")), [])
        self.probe.assert_not_called()

    def test_slots_and_state_are_not_paths_from_project(self):
        self.root.mkdir()
        for bad in ("..", "gsas-../../local", r"C:\temp", "gsas-foo", "https://localhost"):
            record = dict(id="1" * 64, fingerprint="a" * 64, slot=bad)
            self.manager.state.write_text(json.dumps(dict(app._empty(), owned=[record])), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "记录损坏"):
                self.manager.status()
        self.probe.assert_not_called()

    def test_link_and_install_are_mutually_exclusive(self):
        with self.manager._exclusive():
            with self.assertRaisesRegex(ValueError, "正在运行"):
                self.installed()
        self.opened.assert_not_called()
        self.assertFalse(self.manager.status()["linked"])

    def test_archive_traversal_and_links(self):
        self.root.mkdir()
        for path in ("../escaped", "/escaped", r"C:\evil", "con.txt", "AUX", "LPT2.py",
                     "folder/trailing.", "folder /evil", "folder:stream", r"folder\bad"):
            with self.subTest(path=path):
                # The Windows ZIP writer normalizes backslashes. Encode the
                # adversarial name in the two raw filename fields explicitly.
                name = path.replace("\\", "/")
                raw = zip_bytes({name: b"bad"}).replace(name.encode(), path.encode())
                with self.assertRaises(ValueError):
                    fetch._Extract(self.root, None).unpack("wheel", BytesIO(raw))
        with self.assertRaisesRegex(ValueError, "链接"):
            fetch._Extract(self.root, None).unpack("python", BytesIO(tar_bytes({"python/link": None})))
        self.assertEqual(list(self.root.iterdir()), [])
        self.assertFalse((self.root.parent / "escaped").exists())

    def test_pinned_binary_omits_unused_utilities_without_allowing_other_executables(self):
        self.root.mkdir()
        sample = tar_bytes({"convcell.exe": b"unused", "LATTIC.exe": b"unused",
                            "pyspg.cp312-win_amd64.pyd": b"needed"})
        fetch._Extract(self.root, None).unpack("binary", BytesIO(sample))
        files = [p.relative_to(self.root).as_posix() for p in self.root.rglob("*") if p.is_file()]
        self.assertEqual(files, ["engine/GSASII/pyspg.cp312-win_amd64.pyd"])
        for entry in ({"other.exe": b"bad"}, {"sub/convcell.exe": b"bad"}, {"LATTIC.exe": None}):
            with self.subTest(entry=entry), self.assertRaises(ValueError):
                fetch._Extract(self.root, None).unpack("binary", BytesIO(tar_bytes(entry)))

    def test_no_startup_hooks_size_limit_or_cdn_escape(self):
        self.root.mkdir()
        with self.assertRaisesRegex(ValueError, "启动项"):
            fetch._Extract(self.root, None).unpack("wheel", BytesIO(zip_bytes({"site.pth": b"bad"})))
        with patch.object(fetch, "EXPANDED_LIMIT", 2):
            with self.assertRaisesRegex(ValueError, "展开大小"):
                fetch._Extract(self.root, None).unpack("wheel", BytesIO(zip_bytes({"big": b"large"})))
        allowed = "https://release-assets.githubusercontent.com/example"
        fetch._redirect("https://github.com/repo", allowed)
        for target in ("http://release-assets.githubusercontent.com/example",
                       "https://release-assets.githubusercontent.com.example.invalid/",
                       "https://user@release-assets.githubusercontent.com/", "file:///tmp"):
            with self.assertRaises(ValueError):
                fetch._redirect("https://github.com/repo", target)
        with self.assertRaises(ValueError):
            fetch._redirect("https://files.pythonhosted.org/packages", allowed)


    def removable(self):
        active = self.installed()["active"]
        self.assertFalse(active["removable"])
        state = self.manager.run("unlink")
        candidate = next(v for v in state["candidates"] if v["id"] == active["id"])
        self.assertTrue(candidate["removable"])
        return candidate["id"], Path(candidate["path"])

    def test_remove_only_confirmed_inactive_owned_slot(self):
        external = self.external()
        with self.assertRaises(ValueError):
            self.manager.run("remove", candidate=external, confirmed=True)
        self.assertFalse(self.root.exists())
        active = self.installed()["active"]
        with self.assertRaisesRegex(ValueError, "正在使用"):
            self.manager.run("remove", candidate=active["id"], confirmed=True)
        self.manager.run("unlink")
        for candidate, confirm in ((active["id"], 1), (active["id"], False), ("", True),
                                   (active["path"], True), (external, True), ("0"*64, True)):
            with self.assertRaises(ValueError):
                self.manager.run("remove", candidate=candidate, confirmed=confirm)
        status = self.manager.run("remove", candidate=active["id"], confirmed=True)
        self.assertFalse(Path(active["path"]).exists())
        self.assertEqual([r["id"] for r in status["candidates"]], [external])
        self.assertFalse(status["candidates"][0]["removable"])
        self.assertTrue((self.home/"local"/"python.exe").is_file())
        self.assertEqual(self.manager._read()["owned"], [])
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ["gsas.json", "gsas.lock"])
        self.assertEqual(self.probe.call_count, 1)

    def test_previous_may_only_be_removed_if_current_still_verified(self):
        old = self.installed()["active"]
        candidate = self.external()
        linked = self.manager.run("link", candidate=candidate, confirmed=True)
        self.assertTrue(linked["can_rollback"])
        now = self.home/"local"/"GSASII"/"extra.txt"
        now.write_text("changed", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "组件文件"):
            self.manager.run("remove", candidate=old["id"], confirmed=True)
        self.assertTrue(self.manager.status()["can_rollback"])
        self.assertTrue(Path(old["path"]).is_dir())
        now.unlink()
        after = self.manager.run("remove", candidate=old["id"], confirmed=True)
        self.assertFalse(after["can_rollback"])
        self.assertEqual(after["active"]["id"], candidate)
        self.assertTrue(after["ready"])
        self.assertIsNone(self.manager._read()["previous"])
        self.assertEqual(self.manager.runtime()["version"], kit.VERSION)

    def test_content_changes_unknown_empty_directories_and_links_block_removal(self):
        key, folder = self.removable()
        original = self.manager.state.read_bytes()
        core = folder/"engine"/"GSASII"/"pyspg.cp312-win_amd64.pyd"
        prior = core.read_bytes()
        for mode in ("file", "directory", "modification", "hardlink", "receipt"):
            with self.subTest(mode=mode):
                extra = folder/"extra"
                marker = folder/".crystal-component.json"
                before = marker.read_bytes()
                if mode == "file":
                    extra.write_bytes(b"a user file")
                elif mode == "directory":
                    extra.mkdir()
                elif mode == "hardlink":
                    extra.hardlink_to(core)
                elif mode == "receipt":
                    marker.write_bytes(b"{}")
                    self.assertEqual(self.manager.status()["candidates"], [])
                else:
                    core.write_bytes(b"a different library")
                with self.assertRaises(ValueError):
                    self.manager.run("remove", candidate=key, confirmed=True)
                self.assertEqual(self.manager.state.read_bytes(), original)
                self.assertTrue(folder.is_dir())
                if mode == "file":
                    self.assertEqual(extra.read_bytes(), b"a user file")
                if mode == "directory":
                    extra.rmdir()
                elif mode == "modification":
                    self.assertEqual(core.read_bytes(), b"a different library")
                    core.write_bytes(prior)
                elif mode == "receipt":
                    marker.write_bytes(before)
                else:
                    extra.unlink()
        if os.name == "nt":
            hidden = Path(str(core)+":SampleData")
            hidden.write_bytes(b"untracked")
            with self.assertRaisesRegex(ValueError, "数据流"):
                self.manager.run("remove", candidate=key, confirmed=True)
            self.assertEqual(hidden.read_bytes(), b"untracked")

    def test_manifest_change_refuses_an_existing_owned_tree(self):
        key, folder = self.removable()
        with patch.object(kit, "PACKAGES", kit.PACKAGES[:-1]):
            self.assertFalse(self.manager.status()["candidates"])
            with self.assertRaisesRegex(ValueError, "托管"):
                self.manager.run("remove", candidate=key, confirmed=True)
        self.assertTrue(folder.is_dir())
        self.assertTrue(self.manager.status()["candidates"][0]["removable"])

    def test_cancellation_restores_same_slot_files_and_rollback_state(self):
        key, folder = self.removable()
        original = self.manager.state.read_bytes()
        inventory = self.manager._read()["owned"][0]["fingerprint"]
        for stop_at in (5, 66, 82, 98):
            with self.subTest(stop_at=stop_at):
                stop = Event()
                with self.assertRaises(InterruptedError):
                    self.manager.run("remove", candidate=key, confirmed=True, cancel=stop,
                                     progress=lambda p, _: stop.set() if p >= stop_at else None)
                self.assertTrue(folder.is_dir())
                self.assertEqual(original, self.manager.state.read_bytes())
                self.assertEqual(app.removal.inventory(folder, key, None).fingerprint, inventory)
                self.assertFalse(list(self.root.glob(".retire-*")))
        self.assertTrue(self.manager.run("link", candidate=key, confirmed=True)["ready"])

    def test_removed_files_restored_on_state_error_and_midway_failure(self):
        key, folder = self.removable()
        original = self.manager.state.read_bytes()
        inventory = self.manager._read()["owned"][0]["fingerprint"]
        unlink = Path.unlink

        def blocked(path, *args, **kwargs):
            if path.name == "pyspg.cp312-win_amd64.pyd":
                raise PermissionError("blocked file")
            return unlink(path, *args, **kwargs)

        for context in (patch.object(self.manager, "_write", side_effect=PermissionError("registry in use")),
                        patch.object(Path, "unlink", blocked)):
            with context, self.assertRaisesRegex(ValueError, "权限"):
                self.manager.run("remove", candidate=key, confirmed=True)
            self.assertEqual(self.manager.state.read_bytes(), original)
            self.assertFalse(list(self.root.glob(".retire-*")))
            self.assertEqual(app.removal.inventory(folder, key, None).fingerprint, inventory)

    def test_untracked_file_appearing_during_removal_is_retained(self):
        key, folder = self.removable()
        original = self.manager.state.read_bytes()

        def unexpected(progress, _):
            if progress == 82:
                scratch = next(self.root.glob(".retire-*"))
                (scratch/folder.name/"user.txt").write_bytes(b"preserve")

        with self.assertRaises(ValueError):
            self.manager.run("remove", candidate=key, confirmed=True, progress=unexpected)
        self.assertEqual((folder/"user.txt").read_bytes(), b"preserve")
        self.assertEqual(self.manager.state.read_bytes(), original)
        self.assertTrue((folder/"python/python.exe").is_file())

    def test_computation_holds_component_lock(self):
        candidate = self.installed()["active"]["id"]
        other = app.ComponentManager(self.root)
        with self.manager.computation() as runtime:
            self.assertEqual(runtime["version"], kit.VERSION)
            with self.assertRaisesRegex(ValueError, "另一个组件操作"):
                other.run("unlink")
            with self.assertRaisesRegex(ValueError, "另一个组件操作"):
                other.run("remove", candidate=candidate, confirmed=True)
            if os.name == "nt":
                # A second service process owns a different Python lock. The OS
                # lock must still keep this computation's environment intact.
                code = """
import sys
sys.path.insert(0, sys.argv[1])
from workbench.components523 import ComponentManager
try:
    with ComponentManager(sys.argv[2])._exclusive():
        sys.exit(5)
except ValueError as exc:
    sys.exit(0 if '其他工作台' in str(exc) else 6)
"""
                cwd = Path(__file__).resolve().parents[1]
                child = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", "-c", code, str(cwd), str(self.root)],
                                       cwd=cwd, timeout=30, stdin=subprocess.DEVNULL, capture_output=True,
                                       creationflags=subprocess.CREATE_NO_WINDOW)
                self.assertEqual(child.returncode, 0, child.stderr[-1024:])
        self.assertFalse(other.run("unlink")["linked"])


class WheelRanges(TestCase):
    """Exercise the production path using only the synthetic registered wheel."""

    def setUp(self):
        self.raw = bytes(range(233))
        self.p = kit.Package("synthetic", "wheel", "https://files.pythonhosted.org/unit.whl",
                             sha256(self.raw).hexdigest(), len(self.raw))
        self.calls = []
        self.stop = Event()
        self.out = BytesIO(b"must be truncated")
        self.changes = []
        self.effect = lambda r, a, b: None
        for owner, name, value in ((kit, "PACKAGES", (self.p,)), (fetch, "_WHEEL_MIN", 128),
                                   (fetch, "_PART", 64), (fetch, "build_opener", lambda _: self)):
            handle = patch.object(owner, name, value)
            handle.start()
            self.addCleanup(handle.stop)

    def open(self, request, *, timeout):
        self.assertEqual(request.full_url, self.p.url)
        a, b = map(int, request.get_header("Range")[6:].split("-"))
        self.calls.append((a, b, request.get_header("If-range")))
        r = BytesIO(self.raw[a:b+1])
        r.status = 206
        r.geturl = lambda: self.p.url
        r.headers = {"Content-Length": str(b+1-a), "Content-Range": f"bytes {a}-{b}/{len(self.raw)}",
                     "ETag": '"fixed"'}
        self.effect(r, a, b)
        return r

    def run_case(self):
        fetch._download(self.p, self.out, self.stop, self.changes.append)
        self.assertEqual(self.out.tell(), 0)
        self.assertEqual(self.out.read(), self.raw)

    def test_order_hash_progress_and_final_short_part(self):
        self.run_case()
        self.assertEqual(sorted(self.calls), [(0,63,None),(64,127,'"fixed"'),
                                              (128,191,'"fixed"'),(192,232,'"fixed"')])
        self.assertEqual(self.changes, [64,128,192,233])

    def test_resume_at_next_byte(self):
        def short(r, a, b):
            if a in (0, 128):
                r.truncate(17)
        self.effect = short
        self.run_case()
        self.assertIn((17,63,'"fixed"'), self.calls)
        self.assertIn((145,191,'"fixed"'), self.calls)

    def test_unsupported_or_changed_falls_back_without_mixing(self):
        for status, etag, pos in [(200, '"fixed"', 0), (206, 'W/"weak"', 0), (206, '"changed"', 64)]:
            def unsupported(r, a, b):
                if a == pos:
                    r.status = status
                    r.headers["ETag"] = etag
            self.effect = unsupported
            with patch.object(fetch, "_open", return_value=BytesIO(self.raw)) as normal:
                self.run_case()
                normal.assert_called_once_with(self.p, self.stop)

    def test_chunked_without_length_restarts_from_zero(self):
        def chunked(r, a, b):
            if a == 64:
                del r.headers["Content-Length"]
                r.headers["Transfer-Encoding"] = "chunked"
        self.effect = chunked
        with patch.object(fetch, "_open", return_value=BytesIO(self.raw)) as normal:
            self.run_case()
            normal.assert_called_once_with(self.p, self.stop)
        self.assertEqual(self.changes, [64, len(self.raw)])

    def test_bad_headers_wrong_content_and_source(self):
        with patch.object(fetch, "_open", side_effect=AssertionError("no bypass")):
            for name, value in (("Content-Range","bytes 0-64/233"),("Content-Encoding","gzip"),
                                ("Content-Length","63"),("Transfer-Encoding","chunked")):
                self.effect = lambda r,a,b: r.headers.update({name:value})
                with self.assertRaises(ValueError):
                    self.run_case()
            def corrupt(r,a,b):
                if a == 128:
                    r.write(b"XX")
                    r.seek(0)
            self.effect = corrupt
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                self.run_case()
            with self.assertRaisesRegex(ValueError, "未登记"):
                fetch._download(self.p._replace(url=self.p.url+"2"), self.out, self.stop, self.changes.append)

    def test_cancel_does_not_retry(self):
        self.effect = lambda r,a,b: self.stop.set()
        with patch.object(fetch, "_open", side_effect=AssertionError("no fallback")):
            with self.assertRaises(InterruptedError):
                self.run_case()
        self.assertEqual(len(self.calls), 1)


class Manifest(TestCase):
    def test_status_contains_per_package_license_and_destination(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as temp:
            home = Path(temp)/"组件"
            with patch.object(app, "_locations", return_value=[]):
                status = app.ComponentManager(home).status()
            self.assertFalse(home.exists())
            self.assertEqual(status["install_root"], str(home.absolute()))
            self.assertEqual(status["required_bytes"], fetch.DOWNLOAD_LIMIT+fetch.EXPANDED_LIMIT)
            sources = status["sources"]
            self.assertEqual(len(sources), 19)
            self.assertEqual({p.name for p in kit.PACKAGES if p.kind == "wheel"}, set(kit._WHEEL_LICENSES))
            for source, package in zip(sources, kit.PACKAGES, strict=True):
                self.assertTrue(source["url"].startswith("https://"))
                self.assertTrue(source["license_url"].startswith("https://"))
                self.assertTrue(source["license_name"])
                self.assertEqual(source["sha256"], package.sha256)
                self.assertEqual(source["bytes"], package.size or None)

    def test_real_manifest_rejects_unregistered_transfers(self):
        self.assertEqual(len(kit.PACKAGES), 19)
        self.assertEqual(len({v.url for v in kit.PACKAGES}), len(kit.PACKAGES))
        self.assertEqual(fetch.DOWNLOAD_LIMIT, 128730757)
        for item in kit.PACKAGES:
            self.assertRegex(item.url, "^https://(github.com|codeload.github.com|files.pythonhosted.org)/")
            self.assertRegex(item.sha256, "^[0-9a-f]{64}$")
            self.assertTrue(item.size > 0 or item.kind == "source")
            with self.assertRaisesRegex(ValueError, "未登记"):
                fetch._open(item._replace(url="https://example.invalid/changed"), None)

    def test_real_private_worker_stops_on_cancel_or_timeout(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as scratch:
            base = Path(scratch)
            engine = app._Engine(Path(sys.executable), base, kit.VERSION, "1" * 64, "")
            cancel = Event()
            signal = Timer(.4, cancel.set)
            with patch.object(app, "_PROBE", "import time; time.sleep(15)"):
                started = time.monotonic()
                signal.start()
                try:
                    with self.assertRaises(InterruptedError):
                        app._probe(engine, base, cancel, timeout=10)
                finally:
                    signal.cancel()
                    signal.join()
                with self.assertRaisesRegex(ValueError, "超时"):
                    app._probe(engine, base, None, timeout=.3)
                self.assertLess(time.monotonic() - started, 10)
                self.assertEqual(list(base.iterdir()), [])

    def test_lab_disabled_by_default(self):
        manager = app.ComponentManager(Path(__file__).parent / "never-created")
        before = os.environ.copy()
        with patch.object(app.subprocess, "Popen", side_effect=AssertionError("no process")):
            self.assertNotIn(app._LAB, str(manager.status()["candidates"]))
        self.assertEqual(os.environ.copy(), before)


def check_lab():
    """Explicit local check only. No fallback to PATH and no network lookups."""
    tests = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(dir=tests, prefix="gsas-check-") as folder:
        live = app.ComponentManager(Path(folder) / "本机 组件", allow_lab=True)
        options = [row for row in live.status()["candidates"]
                   if Path(row["path"]).name == app._LAB]
        if len(options) != 1:
            raise ValueError("未检测到唯一的本机 GSAS-II 验证环境。")
        activated = live.run("link", candidate=options[0]["id"], confirmed=True)
        runtime = live.runtime()
        # The managed scripting kit omits requests. Check that no optional online
        # dependency is needed by the APIs exercised by the actual startup probe.
        with patch.object(app, "_PROBE", "import sys; sys.modules['requests'] = None\n" + app._PROBE):
            verified = live.run("check")
        if not activated["ready"] or not verified["ready"] or live.run("unlink")["linked"]:
            raise AssertionError("GSAS-II link / check / unlink")
        try:
            live.runtime()
        except ValueError:
            pass
        else:
            raise AssertionError("Unlinked engine is still trusted")
        print(runtime["version"], "link / offline self-check / unlink passed")


if __name__ == "__main__" and sys.argv[1:] == ["--local-lab"]:
    check_lab()
