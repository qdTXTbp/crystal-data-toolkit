"""Missing data directories are blocking and recoverable without writing to a different library."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from core import settings
from server import core, routes_desktop, routes_files, routes_health


class DataRecovery(TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory(dir=Path(__file__).parent, prefix="恢复目录-"))
        self.app = Path(folder).resolve()
        self.root = self.app / "可移动盘 μm" / "晶体项目"
        self.default = self.app / "工具数据"
        self.settings = self.app / "工具设置.ini"
        self.enterContext(patch.object(settings, "_app_dir", return_value=str(self.app)))
        self.enterContext(patch.object(settings, "_DATA_ROOT_CACHE", [None]))
        self.enterContext(patch.object(routes_desktop, "ROOT", self.app))
        self.enterContext(patch.dict(os.environ, CRYSTAL_DATA_ROOT="", CRYSTAL_PROJECT_DB="",
                                     LOCALAPPDATA=str(self.app / "Local")))
        self.enterContext(patch.dict(core.STATE, files=[], active=None, edit_undo=["old"]))
        self.enterContext(patch.object(core, "_waiting_for_root", False))
        self.ini = f"theme=dark\ndata_dir={self.root}\n"
        self.settings.write_text(self.ini, encoding="utf-8-sig")

    def connect(self, root):
        root.mkdir(parents=True)
        sample = root / "合成谱.csv"
        sample.write_text("nm,T\n500,1\n501,1\n502,1\n", encoding="utf-8")
        (root / "会话.json").write_text(json.dumps(dict(files=[str(sample)], active=str(sample))), encoding="utf-8")
        return str(sample)

    def test_saved_drive_does_not_fall_back_to_another_database(self):
        self.default.mkdir()
        existing = self.default / "会话.json"
        existing.write_bytes(b"keep")
        core.reload_session()
        state = routes_files.get_state({})
        self.assertEqual(state["files"], [])
        self.assertIsNone(state["active"])
        issue = state["data_issue"]
        self.assertEqual(issue, routes_desktop.data_root({}))
        self.assertEqual(issue["code"], "missing")
        self.assertTrue(issue["can_change"])
        self.assertEqual(issue["path"], str(self.root))
        self.assertFalse(routes_health.health({})["writable"])
        with self.assertRaises(settings.DataRootUnavailable):
            routes_desktop.store()
        core.save_session()
        self.assertEqual(existing.read_bytes(), b"keep")
        self.assertFalse(self.root.parent.exists())
        self.assertFalse((self.app / "data").exists())
        sample = self.connect(self.root)
        restored = routes_files.get_state({})
        self.assertNotIn("data_issue", restored)
        self.assertEqual(restored["active"], sample)
        self.assertEqual(routes_desktop.project_path(), self.root/"项目"/"projects.sqlite3")
        self.assertEqual(self.settings.read_text(encoding="utf-8-sig"), self.ini)

    def test_environment_override_never_falls_back_or_accepts_switch(self):
        self.default.mkdir()
        self.settings.write_bytes(b"\xff")
        os.environ["CRYSTAL_DATA_ROOT"] = str(self.root)
        issue = routes_files.get_state({})["data_issue"]
        self.assertTrue(issue["override"])
        self.assertFalse(issue["can_change"])
        with self.assertRaises(ValueError):
            routes_desktop.set_data_root(dict(path=str(self.default)))
        self.assertFalse(settings.set_data_root(str(self.default)))
        self.assertFalse(self.root.parent.exists())
        self.root.mkdir(parents=True)
        self.assertTrue(routes_desktop.data_root({})["available"])
        self.assertEqual(self.settings.read_bytes(), b"\xff")

    def test_invalid_settings_never_replaced(self):
        self.default.mkdir()
        for raw in (b"\xff", b"data_dir=", b"data_dir broken", b"data_dir=x\ndata_dir=y"):
            with self.subTest(raw=raw):
                self.settings.write_bytes(raw)
                issue = routes_desktop.data_root({})
                self.assertEqual(issue["code"], "settings")
                self.assertFalse(issue["can_change"])
                with self.assertRaises(ValueError):
                    routes_desktop.set_data_root(dict(path=str(self.default)))
                with self.assertRaises(settings.DataRootUnavailable):
                    routes_desktop.project_path()
                self.assertEqual(raw, self.settings.read_bytes())

    def test_cached_drive_disconnect_does_not_recreate_user_folder(self):
        self.root.mkdir(parents=True)
        settings.data_root()
        self.root.rmdir()
        with self.assertRaises(settings.DataRootUnavailable):
            settings.data_root()
        self.assertEqual(routes_desktop.data_root({})["code"], "missing")
        self.assertFalse(self.root.exists())
        self.assertFalse(self.default.exists())
        self.root.mkdir()
        self.assertEqual(settings.data_root(), str(self.root))

    def test_switch_recovers_new_session_and_keeps_settings(self):
        other = self.app / "备选库"
        core.reload_session()
        sample = self.connect(other)
        result = routes_desktop.set_data_root(dict(path=str(other)))
        self.assertEqual(result["path"], str(other))
        self.assertTrue(result["available"])
        self.assertEqual(core.STATE["edit_undo"], [])
        self.assertEqual(routes_files.get_state({})["active"], sample)
        self.assertEqual(settings._load_settings(), dict(data_dir=str(other), theme="dark"))
        self.assertFalse(self.root.exists())
        self.assertFalse(self.default.exists())

    def test_unwritable_saved_or_default_root_never_uses_empty_fallback(self):
        for explicit in (True, False):
            with self.subTest(explicit=explicit), patch.object(settings, "_can_write", return_value=False):
                if not explicit:
                    self.settings.unlink()
                folder = self.root if explicit else self.default
                folder.mkdir(parents=True)
                issue = routes_desktop.data_root({})
                self.assertEqual(issue["code"], "unwritable")
                self.assertEqual(issue["path"], str(folder))
                self.assertFalse((self.app / "Local").exists())
                self.assertIsNone(settings._DATA_ROOT_CACHE[0])

    def test_read_only_lookup_and_health_do_not_clobber_files(self):
        self.settings.unlink()
        self.assertEqual(settings.data_root(create=False), str(self.default))
        self.assertFalse(self.default.exists())
        self.assertIsNone(settings._DATA_ROOT_CACHE[0])
        self.default.mkdir()
        marker = self.default / "._write_test"
        marker.write_bytes(b"preserve")
        self.assertTrue(routes_health.health({})["writable"])
        self.assertEqual(marker.read_bytes(), b"preserve")
        self.assertFalse(list(self.default.glob(".write-*.tmp")))

    def test_real_service_import_with_disconnected_override(self):
        # Do not patch imports in this check. A module-level filesystem access can
        # prevent the recovery page from ever receiving the first /api/state.
        run = subprocess.run([sys.executable, "-B", "-c",
            "import webhost; from server import routes_files as api; "
            "s=api.get_state({}); assert s['data_issue']['code']=='missing' and not s['files']"],
            cwd=Path(__file__).resolve().parents[1], capture_output=True, timeout=60,
            env=dict(os.environ, CRYSTAL_DATA_ROOT=str(self.root), CRYSTAL_PROJECT_DB=""))
        self.assertEqual(run.returncode, 0, run.stderr.decode("utf-8","replace")[-700:])
        self.assertFalse(self.root.exists())
