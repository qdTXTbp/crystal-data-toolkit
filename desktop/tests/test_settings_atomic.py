"""Exercise the INI and data-root cache with a synthetic app directory only."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from core import settings


class DataRootSettings(TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory(dir=Path(__file__).parent, prefix="设置 测试-"))
        self.app = Path(folder)
        self.old = self.app / "原库"
        self.new = self.app / "新库 μm"
        self.old.mkdir()
        self.new.mkdir()
        self.enterContext(patch.object(settings, "_app_dir", return_value=str(self.app)))
        self.enterContext(patch.object(settings, "_DATA_ROOT_CACHE", [str(self.old)]))
        self.enterContext(patch.dict(os.environ, CRYSTAL_DATA_ROOT=""))
        self.ini = self.app / "工具设置.ini"
        self.original = f"# synthetic\r\nlang=en\r\ntheme=dark\r\ndata_dir={self.old}\r\n".encode()
        self.ini.write_bytes(self.original)

    def assert_no_temp_files(self):
        self.assertEqual(set(self.app.iterdir()), {self.old, self.new, self.ini})

    def assert_unchanged(self):
        self.assertEqual(self.ini.read_bytes(), self.original)
        self.assertEqual(settings._DATA_ROOT_CACHE, [str(self.old)])
        self.assertEqual(settings.data_root(), str(self.old))
        self.assert_no_temp_files()

    def test_commit_publishes_only_after_replace_and_survives_restart(self):
        replace = os.replace

        def inspect_before_replace(source, target):
            self.assertEqual(Path(source).parent, self.app)
            self.assertEqual(Path(target), self.ini)
            self.assertEqual(self.ini.read_bytes(), self.original)
            self.assertEqual(settings.data_root(), str(self.old))
            self.assertIn(f"data_dir={self.new}", Path(source).read_text(encoding="utf-8"))
            replace(source, target)

        with patch.object(os, "replace", side_effect=inspect_before_replace) as commit:
            self.assertTrue(settings.set_data_root(self.new))
            commit.assert_called_once()
        self.assertEqual(settings._load_settings(), dict(lang="en", theme="dark", data_dir=str(self.new)))
        self.assertEqual(settings._DATA_ROOT_CACHE, [str(self.new)])
        settings._DATA_ROOT_CACHE[0] = None
        self.assertEqual(settings.data_root(), str(self.new))
        self.assert_no_temp_files()

    def test_failed_flush_and_replace_preserve_previous_file_and_cache(self):
        for name in ("fsync", "replace"):
            with self.subTest(step=name), patch.object(os, name, side_effect=OSError("synthetic")):
                self.assertFalse(settings.set_data_root(self.new))
                self.assert_unchanged()

    def test_cannot_create_temp_file(self):
        with patch.object(settings.tempfile, "NamedTemporaryFile", side_effect=PermissionError):
            self.assertFalse(settings.set_data_root(self.new))
        self.assert_unchanged()

    def test_cannot_read_existing_file(self):
        with patch("builtins.open", side_effect=PermissionError), patch.object(os, "replace") as commit:
            self.assertFalse(settings.set_data_root(self.new))
            commit.assert_not_called()
        self.assert_unchanged()

    def test_first_save_failure_then_retry(self):
        self.ini.unlink()
        settings._DATA_ROOT_CACHE[0] = None
        with patch.object(os, "replace", side_effect=PermissionError):
            self.assertFalse(settings.set_data_root(self.new))
        self.assertIsNone(settings._DATA_ROOT_CACHE[0])
        self.assertEqual(set(self.app.iterdir()), {self.old, self.new})
        self.assertTrue(settings.set_data_root(self.new))
        self.assertEqual(settings._load_settings(), {"data_dir": str(self.new)})
        self.assert_no_temp_files()
