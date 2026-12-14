"""Run with python -m unittest discover -s tests -p test_curve_import.py."""
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from core.curve_import import CurveError
from server import core, routes_desktop as api, routes_export
from workbench import analysis


class ImportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.file = self.root / "原始测量.csv"
        for context in (patch.dict(os.environ, CRYSTAL_PROJECT_DB=str(self.root / "db.sqlite3")),
                        patch.object(api.settings, "data_root", return_value=str(self.root)),
                        patch.object(core.J, "data_root", return_value=str(self.root)),
                        patch.dict(core.STATE, files=[], active=None),
                        patch.object(api, "save_session"), patch("server.routes_files.save_session")):
            context.start()
            self.addCleanup(context.stop)

    def test_both_entries(self):
        count = 0
        for sep, suffix in [(",", ".csv"), (";", ".csv"), ("\t", ".tsv"), (" ", ".xy")]:
            for encoding in ("utf-8-sig", "gb18030"):
                for descending in (False, True):
                    for comment in (False, True):
                        with self.subTest(sep=sep, encoding=encoding, descending=descending, comment=comment):
                            path = self.file.with_suffix(suffix)
                            header = ["X", "A", "备注", "B"] if comment else ["X", "A", "B"]
                            if sep != " ":
                                header[-1] = '"B, raw"'
                            xs = list(range(10))[::(-1 if descending else 1)]
                            raw = [sep.join(header)] + [sep.join([str(x), str(x+1)] +
                                   (["样品"] if comment else []) + [str(x+2)]) for x in xs]
                            content = "\n".join(raw).encode(encoding)
                            path.write_bytes(content)
                            axis, rows = core.series(path, strict=True)
                            self.assertEqual(axis, "X")
                            self.assertEqual(rows[-1][:3], (header[-1].strip('"'), xs, [x+2 for x in xs]))
                            self.assertEqual(analysis.numeric_table(content, suffix),
                                             (axis, xs, [(a, y) for a, _, y, _ in rows]))
                            count += 1
        self.assertEqual(count, 32)

    def test_error_location(self):
        for raw, code, line, col in [
            ("1,4\n2,\n3,4", "missing", 3, 2),
            ("1,4\n2,NaN\n3,4", "finite", 3, 2),
            ("1,4\n1,5\n3,4", "duplicate", 3, 1),
            ("1,4\n3,5\n2,4", "order", 4, 1),
            ("1,4\n2,5,6\n3,4", "width", 3, 3),
            ("1,4\n2,bad\n3,4", "numeric", 3, 2),
        ]:
            content = ("X,Y\n" + raw).encode()
            self.file.write_bytes(content)
            for action in [lambda: core.series(self.file), lambda: analysis.numeric_table(content, ".csv")]:
                with self.assertRaises(CurveError) as caught:
                    action()
                error = caught.exception
                self.assertEqual((error.code, error.line, error.column), (code, line, col))

    def test_invalid_current_file_never_exports_another_sample(self):
        self.file.write_text("Index,Y\n1,2\n2,3\n3,4")
        core.STATE.update(active=str(self.file), files=[str(Path("示例数据/demo.csv").resolve())])
        with self.assertRaisesRegex(CurveError, "index"):
            routes_export.export({"fmt": ["csv"], "save": ["1"]})
        self.assertFalse((self.root / "导出").exists())

    def test_mapping_reopen_and_identity(self):
        project = api.project_create({"name": "A"})["id"]
        raw = "ID,波数,A,备注,B\nS,900,1,abc,6\nS,800,2,def,7\nS,700,3,ghi,8".encode()
        self.file.write_bytes(raw)
        body = {"kind": "ir", "path": str(self.file), "mapping": {"x_column": 2, "y_columns": [5]}}
        check = api.project_check(body)
        self.assertEqual(check["quality"]["direction"], "descending")
        self.assertEqual(api.store().overview(project)["assets"], [])
        body.update(project=project, paths=[str(self.file)], mapping=check["mapping"],
                    checked_path=str(self.file), sha256=check["sha256"])
        self.file.write_bytes(raw + b"\n")
        self.assertTrue(api.project_add(body)["errors"])
        self.file.write_bytes(raw)
        result = api.project_add(body)
        self.assertEqual(result["errors"], [])
        key = result["added"][0]["id"]
        asset = api.store().asset(project, key)
        self.assertEqual(hashlib.sha256(raw).hexdigest(), asset["sha256"])
        self.assertEqual(analysis.read_series(asset)[2], [("B", [8, 7, 6])])
        path = api.project_open({"project": project, "asset": key})["active"]
        self.assertEqual(core.series(path)[1][0][:3], ("B", [900, 800, 700], [6, 7, 8]))
        Path(path).write_bytes(raw + b"\n")
        with self.assertRaisesRegex(ValueError, "快照"):
            core.series(path)

    def test_unit_and_header_change(self):
        self.file.write_text("Raman shift,A\n1,2\n2,3\n3,4")
        self.assertIn("unit", api.project_check({"path": str(self.file), "kind": "xrd"})["error"])
        with self.assertRaisesRegex(CurveError, "schema"):
            analysis.parse_curve(self.file.read_bytes(), {"header": ["X", "Y"]})

    def test_ten_projects_reopen_repeat_and_export(self):
        source = Path(__file__).resolve().parents[2] / "examples" / "raman-demo.csv"
        original = hashlib.sha256(source.read_bytes()).hexdigest()
        for i in range(10):
            project = api.project_create({"name": f"样品-{i}"})["id"]
            reply = api.project_add({"project": project, "paths": [str(source)], "kind": "raman",
                                     "conditions": {"point": f"P{i}", "laser_nm": 532}})
            asset = reply["added"][0]["id"]
            body = {"project": project, "asset": asset, "operation": "peaks"}
            first = api.project_analyze(body)
            repeat = api.project_analyze(dict(body, parent=first["id"]))
            trace = repeat["params"]["provenance"]
            self.assertEqual(trace["version"], 2)
            self.assertEqual(trace["parent"], first["id"])
            self.assertEqual(trace["output_sha256"], first["params"]["provenance"]["output_sha256"])
            self.assertEqual(trace["inputs"][0]["sha256"], original)
            self.assertEqual(trace["inputs"][0]["conditions"]["laser_nm"], 532)
            self.assertIsNone(trace["inputs"][0]["conditions"]["power_mw"])
            changed = api.project_analyze(dict(body, parent=first["id"], options={"baseline": "linear"}))
            self.assertEqual(changed["params"]["baseline"], "linear")
            self.assertEqual(api.store().result(project, first["id"]), first)
            q = {"id": [project], "result": [first["id"]]}
            for save in (api.project_csv, api.project_json, api.project_report):
                files = [Path(save(q)["path"]) for _ in range(3)]
                self.assertEqual(len(set(files)), 3)
                self.assertEqual(len({f.read_bytes() for f in files}), 1)
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), original)

    def test_switching_identical_filenames_and_export(self):
        from server import routes_analysis, routes_plot
        paths = []
        for i in range(2):
            folder = self.root / str(i)
            folder.mkdir()
            file = folder / "sample.csv"
            file.write_text("X,Y\n" + "".join(f"{n},{n+i+1}\n" for n in range(10)))
            paths.append(str(file))
        outputs = set()
        with patch.object(routes_export, "_stamp", return_value="fixed"):
            for i in range(20):
                active = paths[i % 2]
                core.STATE.update(active=active, files=paths)
                stale = {"expected": [paths[1-i%2]], "fmt": ["csv"], "save": ["1"]}
                for method in [routes_analysis.peaks, routes_analysis.fit, routes_plot._preview, routes_export.export]:
                    with self.assertRaisesRegex(ValueError, "切换"):
                        method(stale)
                output = routes_export.export(dict(stale, expected=[active]))["path"]
                self.assertEqual(core.series(output)[1][0][2][0], i%2 + 1)
                outputs.add(output)
        self.assertEqual(len(outputs), 20)
