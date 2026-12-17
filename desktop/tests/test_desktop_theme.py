"""Theme settings round trip without touching the host preference file."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from core import settings
from server import core, routes_analysis


class DesktopTheme(TestCase):
    def test_settings_round_trip_and_preserve_other_keys(self):
        with TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            isolated = Path(tmp, "settings.ini")
            isolated.write_text("lang=en\n", encoding="utf-8")
            with patch.object(settings, "_settings_path", return_value=isolated), \
                    patch.dict(core.STATE, theme="light"):
                for key, name in (("theme", "dark"), ("name", "light")):
                    self.assertEqual(routes_analysis.theme({key: name}), {"theme": name})
                    self.assertEqual(core.STATE["theme"], name)
                    self.assertEqual(core._initial_theme(), name)
                    self.assertEqual(settings._load_settings()["lang"], "en")

    def test_unreadable_settings_never_replaced_by_theme_only(self):
        with patch.dict(core.STATE, theme="light"), \
                patch.object(routes_analysis.J, "_load_settings", side_effect=PermissionError) as read, \
                patch.object(routes_analysis.J, "_save_settings") as write:
            with self.assertRaisesRegex(ValueError, "无法读取现有设置"):
                routes_analysis.theme({"theme": "dark"})
            read.assert_called_once_with(strict=True)
            write.assert_not_called()
            self.assertEqual(core.STATE["theme"], "light")

    def test_write_failure_is_not_reported_as_success(self):
        with patch.dict(core.STATE, theme="light"), \
                patch.object(routes_analysis.J, "_load_settings", return_value={}), \
                patch.object(routes_analysis.J, "_save_settings", return_value=False):
            with self.assertRaisesRegex(ValueError, "无法保存主题"):
                routes_analysis.theme({"theme": "dark"})
            self.assertEqual(core.STATE["theme"], "light")
