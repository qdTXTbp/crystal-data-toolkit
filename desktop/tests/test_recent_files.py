"""Synthetic UI selections only. No path from the user's INI is used."""
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile


class RecentFiles(TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(TemporaryDirectory(dir=Path(__file__).parent))).resolve()
        self.first, self.second = self.base / "甲", self.base / "乙"
        self.first.mkdir()
        self.second.mkdir()
        self.root = self.first
        import jws2csv as engine
        self.enterContext(patch.object(engine, "data_root", side_effect=lambda: str(self.root)))
        self.old = self.enterContext(patch.object(engine, "_load_settings", return_value={}))
        from server import routes_files, routes_sys, routes_desktop
        self.assertIsNotNone(routes_desktop.PROJECT_LOCK)
        self.old.reset_mock()
        self.files, self.system = routes_files, routes_sys
        self.enterContext(patch.dict(routes_files.STATE, files=[], active=None))
        self.route = routes_files.ROUTES[("POST", "/api/add")]
        self.a = self.make("a.csv")
        self.b = self.make("b.csv")

    def make(self, name):
        file = self.base / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("x,y\n1,2\n3,4\n", encoding="utf8")
        return str(file)

    def recent(self):
        return self.system.recent({})

    def test_history_scoped_to_folder_and_never_uses_legacy_preferences(self):
        self.old.return_value = {"recent_files": '["synthetic-legacy"]'}
        self.route({"paths": [self.a, self.b, self.a]})
        first = self.recent()
        self.assertEqual(first["items"], [self.a, self.b])
        old = self.system._recent_path()
        shutil.copyfile(old, self.second / old.name)
        self.root = self.second
        self.assertEqual(self.recent()["items"], [])
        with self.assertRaisesRegex(ValueError, "已变化"):
            self.route({"paths": [self.a], "recent_revision": first["revision"]})
        self.route({"paths": [self.b]})
        self.assertEqual(self.recent()["items"], [self.b])
        self.root = self.first
        self.assertEqual(self.recent(), first)
        self.old.assert_not_called()

    def test_reopen_activates_existing_or_removed_file_and_rejects_stale_menus(self):
        self.route({"paths": [self.a, self.b]})
        before = self.recent()
        reply = self.route({"paths": [self.b], "recent_revision": before["revision"]})
        self.assertEqual((reply["active"], reply["added"]), (self.b, 0))
        updated = self.recent()
        self.assertEqual(updated["items"], [self.b, self.a])
        with self.assertRaisesRegex(ValueError, "已变化"):
            self.route({"paths": [self.a], "recent_revision": before["revision"]})
        self.files.post_remove({"path": self.b})
        reopened = self.route({"paths": [self.b], "recent_revision": updated["revision"]})
        self.assertEqual((reopened["active"], reopened["added"]), (self.b, 1))
        Path(self.a).unlink()
        with self.assertRaisesRegex(ValueError, "不存在"):
            self.route({"paths": [self.a], "recent_revision": updated["revision"]})
        self.assertEqual(self.files.STATE["active"], self.b)

    def test_project_copies_probes_folders_and_archive_expansion_are_excluded(self):
        archived = self.make("甲/项目/p/s/copy.csv")
        child = self.make("batch/inside.csv")
        archive = self.base / "data.zip"
        with ZipFile(archive, "w") as bundle:
            bundle.writestr("inside.csv", "1,2")
        self.files.post_add({"paths": [self.a, archived]})
        self.route({"paths": [self.b], "remember": False})
        self.route({"paths": [archived, str(Path(child).parent), str(archive)]})
        self.assertEqual(self.recent()["items"], [])
        self.route({"paths": [self.a]})
        self.assertEqual(self.recent()["items"], [self.a])

    def test_history_is_bounded_and_save_failure_keeps_previous_file(self):
        paths = [self.make(f"item{i}.csv") for i in range(18)]
        self.route({"paths": paths})
        self.assertEqual(self.recent()["items"], paths[:15])
        with patch.object(self.system.os, "replace", side_effect=OSError("synthetic failure")):
            self.assertEqual(self.route({"paths": [self.a]})["added"], 1)
        self.assertEqual(self.recent()["items"], paths[:15])
        self.assertEqual(list(self.first.glob(".recent-*.tmp")), [])
