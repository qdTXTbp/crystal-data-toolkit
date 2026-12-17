"""The bundled plain-text references and the built-in texts share one source."""

import codecs
from contextlib import redirect_stdout
import io
from pathlib import Path
from unittest import TestCase

import jws2csv as classic


ROOT = Path(__file__).resolve().parents[1]


class ClassicManual(TestCase):
    def test_bundled_guides_match_the_in_app_references(self):
        for lang, filename in (("zh", "使用说明.txt"), ("en", "User_Guide.txt")):
            with self.subTest(lang=lang):
                text = classic.manual_text(lang)
                self.assertEqual((ROOT / filename).read_bytes(), codecs.BOM_UTF8 + text.encode())
                self.assertEqual(len(classic.manual_sections(lang)), 22)
                self.assertIn("晶体数据处理工具.exe", classic.manual_sections(lang)[0][1])
                self.assertIn("经典工具完整说明书", text)
                self.assertIn("python jws2csv.py --help", text)
                self.assertNotIn("CrystalDataToolkit.exe", text)
                self.assertNotIn("启动晶体数据处理工具.bat", text)
                for ext in ("html", "pdf"):
                    self.assertIn(f"docs/说明书与实操课程.{ext}", text[:1200])
        english = classic.manual_text("en")
        self.assertIn("Historical appendix for v4.1 only", english)
        labels = (ROOT / "flutter_ui/lib/ui/desktop_language.dart").read_text("utf8")
        self.assertIn('"开始批处理": "Start batch"', labels)
        self.assertIn("search for Start batch.", english)
        self.assertNotIn("search for 开始批处理", english)
        self.assertEqual(english.count("What is new in v4.1"), 1)

    def test_cli_usage_distinguishes_source_commands_from_desktop_launch(self):
        self.addCleanup(classic.set_lang, classic.ui_lang())
        for lang in ("zh", "en"):
            with self.subTest(lang=lang):
                classic.set_lang(lang)
                output = io.StringIO()
                with redirect_stdout(output):
                    self.assertEqual(classic._print_usage(), 0)
                text = output.getvalue()
                self.assertIn("晶体数据处理工具.exe", text)
                self.assertIn("python jws2csv.py --manual", text)
                self.assertNotIn("启动晶体数据处理工具.bat", text)
                self.assertNotIn("CrystalDataToolkit.exe", text)
