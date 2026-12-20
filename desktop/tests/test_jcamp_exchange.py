"""Golden numbers for JCAMP single spectra, LINK selection and portable output."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from workbench import analysis, batches, jcamp, jcamp_codec as codec
from workbench.store import Projects, input_record

FILES = Path(__file__).resolve().parents[1] / "docs" / "示例工程"
LINK = (FILES / "JCAMP-三谱块.jdx").read_bytes()
DUP = (FILES / "JCAMP-差分重复.dx").read_bytes()
HEIGHTS = [10, 12, 14, 16, 14, 12, 10, 10, 10, 9, 8, 7, 6]


class Encoding(unittest.TestCase):
    def test_same_axis_and_signal_for_sqz_dif_and_dup(self):
        nodes = codec.blocks(LINK.decode())
        for item, mode in zip([*nodes[:2], codec.blocks(DUP.decode())[0]],
                              ("SQZ", "SQZ/DIF", "SQZ/DIF/DUP"), strict=True):
            xs, ys, actual, warnings = codec.decode(item, 150000)
            self.assertEqual(actual, mode)
            self.assertFalse(warnings)
            self.assertEqual(xs, list(range(1200, 1079, -10)))
            self.assertEqual(ys, [v*.01 for v in HEIGHTS])

    def test_legacy_and_standard_have_different_line_prefixes(self):
        base = "##FIRSTX=5\n##LASTX=7\n##NPOINTS=3\n##XFACTOR=0.1\n##YFACTOR=2\n"
        for text in ("##X++(Y..Y)\n2 4 6", "##XYDATA=(X++(Y..Y))\n50+2+4\n70+6",
                     "##XYDATA= (X++(Y..Y))\n50 2 4 6 $$ comment"):
            xs, ys, _ = codec.single(base+text+"\n##END=")
            self.assertEqual(xs, [5, 6, 7])
            self.assertEqual(ys, [4, 8, 12])

    def test_negative_dif_and_repetition_of_absolute_values(self):
        base = "##FIRSTX=0\n##DELTAX=1\n##NPOINTS=5\n##XYDATA=(X++(Y..Y))\n"
        self.assertEqual(codec.single(base+"0bUJj\n4b\n##END=")[1], [-2, -2, -2, -1, -2])
        self.assertEqual(codec.single(base+"0aJ%TJ\n4A\n##END=")[1], [-1, 0, 0, 0, 1])

    def test_corrupt_records_do_not_produce_partial_curves(self):
        for old, replacement in ((b"1080F", b"1080G"), (b"1080F", b"1090F"),
                                 (b"KUkU", b"KUkT"), (b"jV", b"jV0000000"),
                                 (b"1200A0", b"1200?"), (b"NPOINTS=13", b"NPOINTS=12")):
            with self.subTest(case=replacement), self.assertRaises(ValueError):
                codec.single(DUP.replace(old, replacement).decode())
        for raw in (LINK.replace(b"BLOCKS=3", b"BLOCKS=2"), LINK.rsplit(b"##END=", 1)[0]):
            with self.assertRaises(ValueError):
                jcamp.preview(raw, "ir")
        with self.assertRaises(ValueError):
            codec.single(LINK.decode())

    def test_writer_preserves_grid_and_non_integer_signals(self):
        for grid, table in (([10, 9, 8], "##XYDATA="), ([400, 410.25, 415], "##XYPOINTS=")):
            ys = [2.456789123456, -4.3e-10, 1000000.00002]
            text = codec.encode(grid, ys, title="a\n##END=", dtype="SPECTRUM",
                                xunits="?", yunits="?", per_line=1)
            self.assertIn(table, text)
            self.assertEqual(text.count("##END="), 1)
            self.assertEqual(codec.single(text)[:2], (grid, ys))


class Selection(unittest.TestCase):
    def test_units_and_order_are_local_to_the_selected_block(self):
        blocks = jcamp.preview(LINK, "uvvis")["blocks"]
        self.assertEqual([s["available"] for s in blocks], [False, False, True])
        selected = dict(block="b3", sha256=sha256(LINK).hexdigest())
        with self.assertRaises(ValueError):
            jcamp.mapping_for(LINK, None)
        with self.assertRaises(ValueError):
            jcamp.mapping_for(LINK+b"\n", selected)
        asset = dict(kind="uvvis", content=LINK, suffix=".jdx", mapping=jcamp.mapping_for(LINK, selected))
        self.assertEqual(analysis.instrument_signal(asset, 0), "%T")
        self.assertEqual(analysis.instrument_axis(asset), "nm")
        self.assertEqual(analysis.selected_series(asset, {})[:2],
                         ([400, 415, 427.5, 476.5, 501], [75, 70, 59, 61, 80]))

    def test_same_raw_file_distinct_archives_and_native_export(self):
        with TemporaryDirectory(dir=Path.cwd()) as folder:
            db = Projects(Path(folder) / "teaching.sqlite")
            project = db.create("教学")["id"]
            items = []
            for block in ("b1", "b2"):
                entry = db.import_file(project, "same.jdx", "ir", LINK, mapping={"jcamp_block":block})
                items.append(db.asset(project, entry["id"]))
            a, b = items
            self.assertNotEqual(a["id"], b["id"])
            self.assertEqual(a["sha256"], b["sha256"])
            self.assertNotEqual(batches.jcamp_signature(json.loads(a["metadata"])),
                                batches.jcamp_signature(json.loads(b["metadata"])))
            self.assertEqual(input_record(b)["jcamp"]["id"], "b2")
            self.assertEqual(analysis.selected_series(b, {})[0], list(range(1080, 1201, 10)))
            result = jcamp.export_block(db, project, b["id"], Path(folder))
            with ZipFile(BytesIO(Path(result["path"]).read_bytes())) as package:
                manifest = json.loads(package.read("block.json"))
                self.assertEqual(manifest["selected"]["id"], "b2")
                for path, digest in manifest["sha256"].items():
                    self.assertEqual(sha256(package.read(path)).hexdigest(), digest)
                xs, ys, headers = codec.single(package.read("spectrum.jdx").decode())
                self.assertEqual(xs[0], 1200)
                self.assertEqual(len(ys), 13)
                self.assertEqual(headers["YUNITS"], "ABSORBANCE")
                self.assertNotIn(b"UV C", package.read("block.json"))
            b["mapping"] = {"jcamp_block":"b1"}
            with self.assertRaises(ValueError):
                analysis.read_series(b)
