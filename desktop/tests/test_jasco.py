"""Fixed headers and nonuniform acquisition grids. No real instrument data included."""
from hashlib import sha256
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

from core import jasco
import jws2csv
from test_instrument_signals import jws
from workbench import analysis, jws_exchange, optical_units
from workbench.store import Projects, input_record, pack


def modern(**changes):
    fields = dict(magic="L~S ", container="SPECIRM", version="R2.0.0", model="V-730",
                  axis=jasco.WAVELENGTH, signal=3, count=3, length=12, append=0,
                  first=102, last=100, step=-1, y=3.25)
    fields.update(changes)
    raw = bytearray(1856 + 12 + fields["append"])
    for key, offset in (("magic", 0), ("container", 8), ("version", 32), ("model", 320)):
        value = fields[key].encode("ascii")
        raw[offset:offset+len(value)] = value
    struct.pack_into("<I3dII", raw, 132, *(fields[k] for k in ("count", "first", "last", "step", "axis", "signal")))
    struct.pack_into("<I", raw, 200, fields["length"])
    struct.pack_into("<3f", raw, 1856, 1, 2, float(fields["y"]))
    return bytes(raw)


def native(xs=(502, 500.625, 500), *, x_size=12):
    raw = bytearray(jws()["content"])
    raw.extend(bytes(512))
    # A fourth directory entry and a fifth data sector for the per-pixel calibration.
    struct.pack_into("<I", raw, 1024 + 4*4, 0xfffffffe)
    y_dir = 512 + 2*128
    struct.pack_into("<I", raw, y_dir+72, 3)
    struct.pack_into("<Q", raw, y_dir+120, 12)
    x_dir = y_dir+128
    name = "X-Data\0".encode("utf-16le")
    raw[x_dir:x_dir+len(name)] = name
    struct.pack_into("<HBBIII", raw, x_dir+64, len(name), 2, 1, *([0xffffffff]*3))
    struct.pack_into("<IQ", raw, x_dir+116, 4, x_size)
    struct.pack_into("<III3dII", raw, 1536+12, 1, 0, 3, 502, 500, 0, jasco.RAMAN, 14)
    struct.pack_into("<3f", raw, 2560, *xs)
    return dict(kind="raman", suffix=".jws", content=bytes(raw))


class Jasco(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory(dir=Path(__file__).parent)))
        self.db = Projects(self.root/"test.sqlite")
        self.project = self.db.create("合成仪器")["id"]

    def test_fourteen_invalid_records_do_not_create_assets(self):
        cases = json.loads(Path(__file__).with_name("jasco_grid_cases.json").read_text("utf-8"))
        self.assertEqual([row["id"] for row in cases], [f"G{i:02}" for i in range(1, 15)])
        for row in cases:
            raw = modern(**{row["field"]: row["value"]})
            with self.subTest(case=row["id"], label=row["zh"]):
                with self.assertRaises(jasco.FormatError) as exc:
                    self.db.import_file(self.project, row["id"]+".jrs", "uvvis", raw)
                self.assertEqual(exc.exception.code, row["reason"])
        self.assertEqual(self.db.overview(self.project)["assets"], [])

    def test_container_selection_and_real_units(self):
        for suffix, kind in ((".jws", "SPECMAN"), (".jrs", "SPECIRM")):
            data = modern(container=kind)
            asset = dict(kind="uvvis", content=data, suffix=suffix)
            meta = analysis.inspect(asset)
            self.assertEqual(meta["jws"]["container"], kind)
            self.assertEqual(meta["jws"]["instrument"], "V-730")
            self.assertEqual(analysis.read_series(asset),
                             ("WAVELENGTH", [100,101,102], [("ABSORBANCE",[3.25,2,1])]))
            self.assertEqual(analysis.instrument_signal(asset, 0), "ABSORBANCE")
            self.assertEqual(analysis.instrument_signal(asset, 1), "")
            with self.assertRaisesRegex(ValueError,"技术"):
                analysis.inspect(dict(asset, kind="ir"))
            path = self.root / ("光谱"+suffix)
            path.write_bytes(data)
            spec = jws2csv.Spectrum(path)
            self.assertEqual(spec.x_values(), [102, 101, 100])
            self.assertEqual(spec.y, [1, 2, 3.25])
            self.assertEqual(spec.y_names(), ["ABSORBANCE"])
            self.assertEqual(path.read_bytes(), data)
        for raw in (modern()[:123], modern()[:-4]):
            with self.assertRaises(jasco.FormatError):
                jasco.modern_header(raw)
        with self.assertRaisesRegex(ValueError, "标识"):
            analysis.inspect(dict(jws(), suffix=".jrs"))

    def test_single_beam_and_reflectance_cannot_be_declared_as_optical_density(self):
        for mode in (2, 8, 9, 10):
            added = self.db.import_file(self.project, f"{mode}.jrs", "uvvis", modern(signal=mode))
            asset = self.db.asset(self.project, added["id"])
            for unit in ("absorbance", "fraction", "percent"):
                with self.subTest(mode=mode, unit=unit), self.assertRaisesRegex(ValueError, "强度|反射"):
                    optical_units.check_measurement(asset, 0, None, unit, self.db)
        optical_units.check_signal("Intensity", None, "fraction")

    def test_nonuniform_grid_stays_paired_in_both_directions(self):
        source = native()
        header = analysis.inspect(source)["jws"]
        self.assertEqual(header["grid"], "X-Data")
        self.assertEqual(header["x_sha256"], sha256(source["content"][2560:2572]).hexdigest())
        self.assertIsNone(header["step"])
        self.assertFalse(header["derived_step"])
        self.assertEqual(analysis.read_series(source),
                         ("RAMAN SHIFT", [500,500.625,502], [("INTENSITY", [2,1,0])]))
        path = self.root/"原件.jws"
        path.write_bytes(source["content"])
        spec = jws2csv.Spectrum(path)
        self.assertEqual(spec.x_value(1), 500.625)
        self.assertEqual(spec.x_values(), [502, 500.625, 500])
        with self.assertRaisesRegex(ValueError, "拉曼"):
            analysis.inspect(dict(source, kind="ir"))

    def test_unidentified_source_does_not_inherit_editable_csv_defaults(self):
        raw = bytearray(native()["content"])
        struct.pack_into("<II", raw, 1536+48, 9876543, 1234567)
        added = self.db.import_file(self.project, "unassigned.jws", "uvvis", bytes(raw))
        current = self.db.asset(self.project, added["id"])
        meta = json.loads(current["metadata"])
        self.assertEqual((meta["source_axis"], meta["channels"]), ("", ["通道1"]))
        self.assertFalse(analysis.jws_metadata.needs_review(meta))
        for old in (dict(meta, source_axis="Raman shift (cm-1)"), dict(meta, channels=["Intensity"])):
            self.assertTrue(analysis.jws_metadata.needs_review(old))
        result = jws_exchange.export(self.db, self.project, added["id"], self.root)
        with ZipFile(result["path"]) as bundle:
            manifest = json.loads(bundle.read("signals.json"))
            self.assertEqual((manifest["axis"], manifest["channels"][0]["signal"]), ("?", "?"))
            self.assertEqual(len(manifest["warnings"]), 2)
            dx = bundle.read("channel_1.jdx")
            self.assertIn(b"##XUNITS=?", dx)
            self.assertIn(b"##YUNITS=?", dx)

    def test_malformed_x_data_cannot_fall_back_to_a_line(self):
        for source in (native(x_size=8), native((502, 500, 500)), native((502, float("nan"), 500)),
                       native((502, 503, 500)), native((504, 501, 500))):
            with self.assertRaisesRegex(ValueError,"X-Data"):
                analysis.inspect(source)
        data = bytearray(native()["content"])
        struct.pack_into("<I", data, 512 + 2*128 + 72, 0xffffffff)
        with self.assertRaisesRegex(ValueError, "X-Data"):
            analysis.inspect(dict(native(), content=bytes(data)))

    def test_legacy_reinterpretation_is_linked_idempotent_and_never_overwrites(self):
        data = native()["content"]
        db, project = self.db, self.project
        key = db.import_file(project, "old.jws", "raman", data, conditions={"laser_nm":532})["id"]
        raw = db.asset(project, key)
        old = json.loads(raw["metadata"])
        old["jws"].update(axis="", step=-1, derived_step=True)
        del old["jws"]["grid"], old["jws"]["x_sha256"]
        old["jws"]["signals"][0]["signal"] = "FLUORESCENCE"
        old["channels"] = ["FLUORESCENCE"]
        with db.connect() as conn:
            conn.execute("UPDATE assets SET metadata=? WHERE id=?", (pack(old), key))
        before = db.asset(project, key)
        self.assertTrue(analysis.jws_metadata.needs_review(old))
        with self.assertRaisesRegex(ValueError,"重读"):
            analysis.read_series(before)
        opts = dict(project=project, asset=key, sha256=raw["sha256"], confirm=True)
        for override in (dict(confirm=False),dict(sha256="0"*64)):
            with self.assertRaises(ValueError):
                jws_exchange.reread(db, dict(opts, **override))
        a = jws_exchange.reread(db, opts)
        self.assertEqual(a, jws_exchange.reread(db, opts))
        self.assertNotEqual(a["asset"], key)
        reread = db.asset(project, a["asset"])
        self.assertEqual(reread["content"], data)
        self.assertEqual(input_record(reread)["jws_reading"]["source"], key)
        self.assertEqual(input_record(reread)["conditions"]["laser_nm"], 532)
        self.assertEqual(analysis.read_series(reread)[1], [500, 500.625, 502])
        result = jws_exchange.export(db, project, a["asset"], self.root)
        with ZipFile(result["path"]) as output:
            self.assertIn(b"##XYPOINTS", output.read("channel_1.jdx"))
            manifest = json.loads(output.read("signals.json"))
            self.assertEqual(manifest["grid"], "X-Data")
            self.assertIsNone(manifest["step"])
            self.assertEqual(manifest["source"]["jws_reading"]["source"], key)
        self.assertEqual(db.asset(project, key), before)
        self.assertEqual(len(db.overview(project)["assets"]), 2)
