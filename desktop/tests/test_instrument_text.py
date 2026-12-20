"""Synthetic instrument exports. Line numbers refer to the immutable source."""

import json
from unittest import TestCase

from core import curve_import
from workbench import analysis


IR = b"""TITLE,IR example
DATA TYPE,INFRARED SPECTRUM
XUNITS,1/CM
YUNITS,ABSORBANCE,%T
NPOINTS,3
XYDATA
1200,1,50
1190,2,55
1180,3,65

##### Extended Information
Resolution,4 cm-1
Operator,PRIVATE_OPERATOR
File Name,PRIVATE_FILE
"""
UV = ("TITLE\tUV example\r\nDATA TYPE\t\r\nXUNITS\tNANOMETERS\r\n"
      "YUNITS\tABSORBANCE\r\nNPOINTS\t3\r\nXYDATA\r\n"
      "500\t0.12\r\n510\t0.07\r\n520\t0.10\r\n").encode("utf-8-sig")


class InstrumentText(TestCase):
    def test_original_grid_and_measurement_settings(self):
        curve = curve_import.parse(IR)
        self.assertEqual(curve.header, ["1/CM", "ABSORBANCE", "%T"])
        self.assertEqual(curve.columns, [[1, 2, 3], [50, 55, 65]])
        info = curve.instrument_text
        self.assertEqual((info["format"], info["points"], info["first"], info["last"]),
                         ("XYDATA", 3, 1200, 1180))
        self.assertEqual((info["start_line"], info["end_line"]), (7, 9))
        self.assertIn(("Resolution", "4 cm-1", 12, "extended"),
                      [(v["label"], v["value"], v["line"], v["section"]) for v in info["fields"]])
        self.assertNotIn("PRIVATE_", json.dumps(info))

    def test_reordered_selection_keeps_physical_channel_identity(self):
        asset = dict(kind="ir", suffix=".csv", content=IR, mapping={"y_columns": [3, 2]})
        meta = analysis.inspect(asset)
        self.assertEqual(meta["instrument_text"]["signals"], ["ABSORBANCE", "%T"])
        self.assertEqual([c["column"] for c in meta["quality"]["channels"]], [3, 2])
        asset["metadata"] = json.dumps(meta)
        self.assertEqual(analysis.instrument_signal(asset, 0), "%T")
        self.assertEqual(analysis.instrument_signal(asset, 1), "ABSORBANCE")
        self.assertEqual(analysis.selected_series(asset, {})[:2], ([1180, 1190, 1200], [65, 55, 50]))

    def test_tab_delimited_uv_blank_type(self):
        asset = dict(kind="uvvis", suffix=".txt", content=UV)
        info = analysis.inspect(asset)["instrument_text"]
        self.assertEqual((info["axis"], info["data_type"]), ("NANOMETERS", ""))
        self.assertEqual((info["start_line"], info["end_line"]), (7, 9))
        self.assertEqual(analysis.selected_series(asset, {})[1], [0.12, 0.07, 0.10])

    def test_missing_correction_refers_to_original_line(self):
        raw = IR.replace(b"1190,2,55", b"1190,,55")
        with self.assertRaises(curve_import.CurveError) as error:
            curve_import.parse(raw)
        self.assertEqual((error.exception.line, error.exception.column), (8, 2))
        curve = curve_import.parse(raw, mapping={"missing_policy": "interpolate"})
        self.assertEqual(curve.columns[0], [1, 2, 3])
        self.assertEqual(curve.corrections[0]["line"], 8)

    def test_conflicting_header_or_another_scan_cannot_be_ignored(self):
        for source in (IR.replace(b"NPOINTS,3", b"NPOINTS,4"),
                       IR.replace(b"XUNITS,", b"XUNITS,nm\nXUNITS,"),
                       IR.replace(b"YUNITS,", b"YUNITS,INTENSITY,%T\nYUNITS,"),
                       IR + b"XYDATA\n1170,4,70\n1160,5,75\n1150,6,80\n"):
            with self.subTest(source=source), self.assertRaises(ValueError):
                curve_import.parse(source)

    def test_wrong_technique_even_with_same_axis(self):
        for kind, raw in (("ir", UV), ("raman", IR)):
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                analysis.inspect(dict(kind=kind, suffix=".txt", content=raw))

    def test_ordinary_column_names_do_not_trigger_instrument_mode(self):
        curve = curve_import.parse(b"x,XYDATA\n1,0\n2,8\n3,5\n")
        self.assertIsNone(curve.instrument_text)
        self.assertEqual(curve.columns, [[0, 8, 5]])

    def test_exchange_includes_only_selected_ordinates_and_source_lines(self):
        import csv
        from hashlib import sha256
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from zipfile import ZipFile
        from workbench import jcamp_codec, text_exchange
        from workbench.store import Projects

        raw = IR.replace(b"1190,2,55", b"1190,,55")
        with TemporaryDirectory(dir=Path.cwd()) as folder:
            db = Projects(Path(folder) / "test.sqlite")
            project = db.create("XYDATA")["id"]
            item = db.import_file(project, "A.csv", "ir", raw,
                                  dict(y_columns=[2], missing_policy="interpolate"))
            result = text_exchange.export(db, project, item["id"], Path(folder))
            with ZipFile(result["path"]) as archive:
                self.assertEqual(set(archive.namelist()), {"points.csv", "signals.json", "column_2.jdx"})
                manifest = json.loads(archive.read("signals.json"))
                self.assertEqual(manifest["source"]["sha256"], sha256(raw).hexdigest())
                for name, digest in manifest["sha256"].items():
                    self.assertEqual(sha256(archive.read(name)).hexdigest(), digest)
                rows = list(csv.reader(archive.read("points.csv").decode("utf-8-sig").splitlines()))
                self.assertEqual(rows[2], ["8", "1190.0", "2.0", "2"])
                xs, ys, fields = jcamp_codec.single(archive.read("column_2.jdx").decode())
                self.assertEqual(xs, [1200, 1190, 1180])
                self.assertEqual(ys, [1, 2, 3])
                self.assertEqual(fields["YUNITS"], "ABSORBANCE")
                self.assertNotIn("PRIVATE_", str(manifest))

    def test_dpt_has_no_implicit_heading_or_unit(self):
        from pathlib import Path
        data = (Path(__file__).resolve().parents[1] / "docs" / "示例工程" / "红外-数据点表.dpt").read_bytes()
        asset = dict(kind="ir", suffix=".dpt", content=data)
        meta = analysis.inspect(asset)
        self.assertEqual(meta["points"], 13)
        self.assertEqual(meta["source_axis"], "")
        self.assertEqual(analysis.selected_series(asset, {})[0][-1], 1200)

    def test_utf16_footer_and_undeclared_second_signal(self):
        raw = IR.decode().replace("ABSORBANCE,%T", "ABSORBANCE").replace("Resolution", "分辨率")
        raw = raw.replace("##### Extended Information", "[测量信息]").encode("utf-16")
        info = curve_import.parse(raw).instrument_text
        self.assertEqual(info["signals"], ["ABSORBANCE", ""])
        self.assertTrue(info["warnings"])
        self.assertEqual(info["fields"][0]["label"], "分辨率")
