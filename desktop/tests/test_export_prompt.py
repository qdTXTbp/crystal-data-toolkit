"""No interactive dialogs, historical data or exported files."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

# Load the pure policy directly; importing server itself would initialize a desktop session.
with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "server"), *sys.path]):
    import export_prompt as prompt


class ExportPlans(TestCase):
    def test_single_file_routes_and_exact_formats(self):
        cases = [
            ("GET", "report", {}, ".html"),
            ("GET", "export", {"fmt": ["peaks"]}, ".csv"),
            ("GET", "export", {"fmt": ["xlsx"]}, ".xlsx"),
            ("GET", "chart/export", {"fmt": ["svg"]}, ".svg"),
            ("GET", "chart/export", {}, ".png"),
            ("GET", "structure/export", {"save": ["1"]}, ".cif"),
            ("GET", "structure/export", {"fmt": ["html"], "save": ["yes"]}, ".html"),
            ("GET", "structure/figure", {}, ".png"),
            ("GET", "structure/anim", {}, ".gif"),
            ("GET", "structure/panels", {}, ".png"),
            ("POST", "structure/view-export", {"three": True}, ".png"),
            ("GET", "molecule", {"fmt": ["svg"], "save": ["true"]}, ".svg"),
            ("GET", "molecule", {"save": ["1"]}, ".png"),
            ("GET", "desktop/project/publication", {"preview": ["0"]}, ".zip"),
            ("GET", "desktop/project/csv", {}, ".csv"),
            ("GET", "desktop/project/json", {}, ".json"),
            ("GET", "desktop/project/report", {}, ".html"),
            ("POST", "desktop/project/issues", {"path": "synthetic.csv"}, ".csv"),
            ("POST", "desktop/project/archive", {"action": "backup"}, ".crystalbackup"),
            ("POST", "desktop/project/archive", {"action": "diagnostics"}, ".json"),
            ("POST", "desktop/project/protection", {"action": "export", "confirmed": True}, ".crystalproject"),
            ("POST", "desktop/project/batch", {"action": "export"}, ".zip"),
            ("POST", "desktop/figures", {"action": "export"}, ".zip"),
            ("POST", "desktop/learning", {"action": "export"}, ".html"),
            ("POST", "desktop/workflows/groups", {"action": "export"}, ".zip"),
            ("POST", "desktop/crystallography/gsas", {"action": "export"}, ".xye"),
            ("POST", "desktop/spectroscopy/drift", {"export": True}, ".csv"),
            ("POST", "desktop/spectroscopy/window", {"action": "export"}, ".csv"),
            ("POST", "desktop/instruments/method/export", {"format": "json"}, ".json"),
            ("POST", "desktop/extensions", {"action": "materialize", "kind": "export", "format": "xy"}, ".xy"),
        ]
        cases += [("GET", "export", {"save": ["1"], "fmt": [fmt]}, "." + fmt)
                  for fmt in ("csv", "png", "svg", "pdf")]
        cases += [("POST", f"desktop/project/{kind}/export", {}, ".zip")
                  for kind in ("jws", "text", "opus", "jcamp", "spc")]
        for method, route, arg, expected in cases:
            with self.subTest(route=route, arg=arg):
                before = deepcopy(arg)
                plan = prompt.plan_for(method, "/api/" + route, arg)
                self.assertFalse(plan.folder)
                self.assertEqual(Path(plan.name).suffix, expected)
                self.assertEqual(arg, before)

    def test_batch_async_and_unknown_attachment_extensions(self):
        for path, body in [
            ("batch/start", {"formats": ["csv", "png"]}),
            ("desktop/workflows/groups", {"action": "export_start"}),
            ("desktop/spectroscopy/window", {"action": "export", "background": True}),
            ("desktop/instruments/compare", {"action": "original"}),
            ("desktop/instruments/method/export", {"format": "original"}),
            ("desktop/extensions", {"action": "materialize", "kind": "export"}),
        ]:
            with self.subTest(path=path):
                self.assertTrue(prompt.plan_for("POST", "/api/" + path, body).folder)

    def test_no_prompt_for_previews_state_or_intermediate_outputs(self):
        for path, args in [
            ("export", {"fmt": ["png"]}), ("chart", {}), ("structure/export", {"save": ["0"]}),
            ("molecule", {"fmt": ["svg"]}), ("table/export", {"fmt": ["csv"]}),
            ("desktop/project/publication", {"preview": ["1"]}), ("batch/status", {}),
            ("rruff", {"export": ["1"]}), ("openfolder", {"which": ["export"]}),
        ]:
            with self.subTest(path=path):
                self.assertIsNone(prompt.plan_for("GET", "/api/" + path, args))
        for path, actions in {
            "project/archive": ("restore",), "project/protection": ("tick", "snapshot", "preview", "import"),
            "project/import": ("import",), "project/outputs": ("list", "verify"),
            "project/open": ("open",), "project/presets": ("save",),
            "workflows/groups": ("export_cancel", "export_status", "statistics", "summary"),
            "workflows/report-template": ("export",), "figures": ("preview",),
            "spectroscopy/window": ("preview", "probe", "derive", "job_status", "job_cancel"),
            "instruments/compare": ("save", "preview"), "gemology/report": ("preview",),
            "spectroscopy/drift": ("history",), "extensions": ("materialize", "install"),
        }.items():
            for action in actions:
                with self.subTest(path=path, action=action):
                    self.assertIsNone(prompt.plan_for("POST", "/api/desktop/" + path,
                                                      {"action": action, "kind": "algorithm"}))

    def test_suggestions_keep_source_not_parent_path(self):
        data = {"expected": [r"C:\synthetic\石英.532.csv"], "fmt": ["peaks"]}
        self.assertEqual(prompt.plan_for("GET", "/api/export", data).name, "石英.532_峰表.csv")
        self.assertEqual(prompt.plan_for("GET", "/api/report",
                                        {"_source_name": "红外.jws"}).name, "红外_分析报告.html")
        for name in ("CON", "NUL.txt", "..", r'..\invalid:bad|"<>*', "μm" * 180):
            plan = prompt.plan_for("GET", "/api/chart/export", {"title": [name]})
            self.assertEqual(plan.name, Path(plan.name).name)
            self.assertIsNone(prompt._INVALID.search(plan.name))
            self.assertFalse(prompt._reserved(plan.name))
            self.assertLess(len(plan.name), 120)


class NativeSelector(TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory(dir=Path(__file__).parent)))
        self.files, self.message, self.root = Mock(), Mock(), Mock()
        tk = SimpleNamespace(Tk=Mock(return_value=self.root), TclError=RuntimeError,
                             filedialog=self.files, messagebox=self.message)
        self.enterContext(patch.dict(sys.modules, {"tkinter": tk}))
        self.plan = prompt.Plan(False, "导出.csv")

    def test_no_overwrite_wrong_suffix_and_native_cancel(self):
        existing = self.folder / "原件.csv"
        existing.write_bytes(b"unchanged")
        new = self.folder / "派生.CSV"
        self.files.asksaveasfilename.side_effect = [str(existing), str(self.folder / "bad.exe"), str(new)]
        self.message.askretrycancel.return_value = True
        self.assertEqual(prompt.ask(self.plan), new)
        self.assertEqual(self.message.askretrycancel.call_count, 2)
        options = self.files.asksaveasfilename.call_args.kwargs
        self.assertEqual(options["defaultextension"], ".csv")
        self.assertEqual(options["initialfile"], self.plan.name)
        self.assertFalse(options["confirmoverwrite"])
        self.assertEqual(existing.read_bytes(), b"unchanged")
        self.assertFalse(new.exists())
        self.root.destroy.assert_called_once()

    def test_cancel_and_folder_dialog(self):
        self.files.asksaveasfilename.return_value = ""
        self.assertIsNone(prompt.ask(self.plan))
        self.files.askdirectory.side_effect = ["", str(self.folder / "missing"), str(self.folder)]
        self.assertIsNone(prompt.ask(prompt.Plan(True)))
        self.message.askretrycancel.return_value = False
        self.assertIsNone(prompt.ask(prompt.Plan(True)))
        self.assertEqual(prompt.ask(prompt.Plan(True)), self.folder)
        self.assertEqual(self.root.destroy.call_count, 4)
        self.assertFalse((self.folder / "missing").exists())

    def test_reject_windows_aliases_streams_and_traversal(self):
        invalid = ["con.csv", "COM¹.csv", "Lpt9.csv", "prn.tmp.csv", "NUL .csv", "AUX.csv",
                   "bad:name.csv", "bad*.csv", "bad\x01.csv", "bad?.csv", "folder. /x.csv",
                   "../original.csv", "x.csv ", "x.csv.", "conin$.csv", "a" * 260 + ".csv"]
        candidates = [str(self.folder / name) for name in invalid]
        candidates.extend([r"\\?\C:\x.csv", r"\\.\CON", r"\\host\share\x.csv", r"C:relative.csv", "x.csv"])
        for value in candidates:
            with self.subTest(value=value), self.assertRaises(ValueError):
                prompt._validate(value, self.plan)
