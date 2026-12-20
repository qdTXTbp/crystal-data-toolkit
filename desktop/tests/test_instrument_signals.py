"""Synthetic instrument headers and compatibility with pre-unit archives."""

import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from unittest import TestCase

from workbench import analysis, archive
from workbench.store import Projects, pack


def jcamp(headers, suffix=".jdx"):
    content = (headers + "\r##XYPOINTS=(XY..XY)\r500 80\r501 70\r502 60\r##END=").encode("utf-8-sig")
    return {"kind": "uvvis", "suffix": suffix, "content": content}


def spc(code, labels=b""):
    blob = bytearray(556)
    struct.pack_into("<4BIddI2B", blob, 0, 0x20 if labels else 0, 0x4B, 0, 128,
                     3, 500., 502., 1, 3, code)
    blob[218:218 + len(labels)] = labels
    struct.pack_into("<3f", blob, 544, 80., 70., 60.)
    return {"kind": "uvvis", "suffix": ".spc", "content": bytes(blob)}


def jws():
    # Minimal compound file using ordinary sectors for both streams.
    free, end = 0xffffffff, 0xfffffffe
    blob = bytearray(512 * 5)
    blob[:8] = bytes.fromhex("D0CF11E0A1B11AE1")
    struct.pack_into("<HH", blob, 30, 9, 6)
    struct.pack_into("<III", blob, 56, 0, end, 0)
    struct.pack_into("<109I", blob, 76, 1, *([free] * 108))
    struct.pack_into("<128I", blob, 1024, end, 0xfffffffd, end, end, *([free] * 124))

    def directory(i, name, sector, size, right=free):
        text = (name + "\0").encode("utf-16le")
        offset = 512 + i * 128
        blob[offset:offset + len(text)] = text
        struct.pack_into("<HBBIII", blob, offset + 64, len(text), 2 if i else 5, 1,
                         free, right, free if i else 1)
        struct.pack_into("<IQ", blob, offset + 116, sector, size)

    directory(0, "Root Entry", end, 0)
    directory(1, "DataInfo", 2, 64, 2)
    directory(2, "Y-Data", 3, 36)
    struct.pack_into("<III3d4I", blob, 1536 + 12, 3, 0, 3, 500., 502., 1.,
                     268435715, 3, 14, 12345678)
    struct.pack_into("<9f", blob, 2048, *range(9))
    return {"kind": "uvvis", "suffix": ".jws", "content": bytes(blob)}


class InstrumentSignals(TestCase):
    def test_jws_full_native_exchange(self):
        from hashlib import sha256
        from zipfile import ZipFile
        from workbench import jws_exchange
        expected = {"up":"point_index,x,channel_1,channel_2,channel_3\n1,500.0,0.0,3.0,6.0\n2,501.0,1.0,4.0,7.0\n3,502.0,2.0,5.0,8.0","down":"point_index,x,channel_1,channel_2,channel_3\n1,502.0,0.0,3.0,6.0\n2,501.0,1.0,4.0,7.0\n3,500.0,2.0,5.0,8.0"}
        with TemporaryDirectory(dir=Path.cwd()) as folder:
            root = Path(folder)
            db = Projects(root / "jws.sqlite")
            project = db.create("合成仪器交换")["id"]
            for order in ("up", "down"):
                data = bytearray(jws()["content"])
                if order == "down":
                    struct.pack_into("<3d", data, 1536+24, 502., 500., -1.)
                asset = db.import_file(project, order+".jws", "uvvis", bytes(data))
                result = jws_exchange.export(db, project, asset["id"], root)
                with ZipFile(result["path"]) as archive:
                    manifest = json.loads(archive.read("signals.json"))
                    self.assertEqual(archive.read("points.csv").decode("utf-8-sig").strip().splitlines(),
                                     expected[order].splitlines())
                    self.assertEqual([c["signal"] for c in manifest["channels"]],
                                     ["ABSORBANCE", "FLUORESCENCE", "?"])
                    self.assertEqual(manifest["source"]["sha256"], sha256(data).hexdigest())
                    self.assertEqual(set(manifest["sha256"]), {"points.csv", "channel_1.jdx",
                                                               "channel_2.jdx", "channel_3.jdx"})
                    for name, digest in manifest["sha256"].items():
                        self.assertEqual(sha256(archive.read(name)).hexdigest(), digest)
                    self.assertIn(b"##YUNITS=?", archive.read("channel_3.jdx"))
                    self.assertTrue(result["warnings"])

    def test_jcamp_reads_units_without_renaming_series_or_rescaling(self):
        for suffix in (".jdx", ".dx"):
            asset = jcamp("##xunits=nm\r##Y Units = <%R>  $$ mirror\r##YFACTOR=0.1", suffix)
            self.assertEqual(analysis.instrument_axis(asset), "nm")
            self.assertEqual(analysis.instrument_signal(asset, 0), "%R")
            self.assertEqual(analysis.instrument_signal(asset, 1), "")
            self.assertEqual(analysis.inspect(asset)["source_axis"], "nm")
            self.assertEqual(analysis.selected_series(asset, {}),
                             ([500., 501., 502.], [8., 7., 6.], "JCAMP-DX", 0))

    def test_instrument_axis_conflict(self):
        for axis, expected, wrong in (("1/CM", "ir", "uvvis"), ("NANOMETERS", "uvvis", "ir")):
            analysis.validate_axis(expected, axis, 1)
            with self.assertRaises(ValueError):
                analysis.validate_axis(wrong, axis, 1)

    def test_unknown_units_are_not_guessed(self):
        for header in ("##TITLE=%T", "$$ ##YUNITS=REFLECTANCE", "##YUNITS=UNKNOWN", "##YUNITS= $$ %T"):
            asset = jcamp(header)
            self.assertEqual(analysis.instrument_signal(asset, 0), "")
            self.assertEqual(analysis.instrument_axis(asset), "")
            self.assertEqual(analysis.inspect(asset)["source_axis"], "")
            self.assertIn("未声明横轴单位", analysis.inspect(asset)["jcamp"]["warnings"][0])
        for suffix in (".jws", ".spc", ".csv", ".xlsx", ".dat"):
            self.assertEqual(analysis.instrument_signal({"suffix": suffix, "content": b"%R"}, 0), "")

    def test_conflicting_headers_never_silently_take_the_last_unit(self):
        asset = jcamp("##YUNITS=REFLECTANCE\n##YUNITS=TRANSMITTANCE")
        with self.assertRaisesRegex(ValueError, "YUNITS"):
            analysis.instrument_signal(asset, 0)
        self.assertEqual(analysis.instrument_signal(jcamp("##YUNITS=A\r\n##yunits=a"), 0), "A")

    def test_spc_code_and_custom_axis(self):
        for code, expected in ((2, "ABSORBANCE"), (4, "COUNTS"), (128, "TRANSMISSION"),
                               (129, "REFLECTANCE"), (250, "")):
            asset = spc(code)
            self.assertEqual(analysis.instrument_signal(asset, 0), expected)
            self.assertEqual(analysis.instrument_signal(asset, 1), "")
            self.assertEqual(analysis.inspect(asset)["channels"], ["SPC[float32]"])
        self.assertEqual(analysis.instrument_signal(spc(0, b"nm\0%R\0"), 0), "%R")
        self.assertEqual(analysis.instrument_signal(spc(2, b"nm\0\0"), 0), "ABSORBANCE")

    def test_jws_multichannel_preserves_legacy_labels(self):
        asset = jws()
        self.assertEqual(analysis.inspect(asset)["channels"], ["通道1", "通道2", "通道3"])
        self.assertEqual([analysis.instrument_signal(asset, c) for c in (0, 1, 2, 3, -1)],
                         ["ABSORBANCE", "FLUORESCENCE", "", "", ""])

    def test_jws_metadata_and_channel_order(self):
        from workbench import batches
        original = jws()
        meta = analysis.inspect(original)
        self.assertEqual([v["signal"] for v in meta["jws"]["signals"]],
                         ["ABSORBANCE", "FLUORESCENCE", ""])
        spec = dict(kind="uvvis", axis=meta["axis"], channels=meta["channels"], unit=None,
                    mapping=None, operation="peaks", jws_types=[268435715, 3, 14, 12345678])
        self.assertEqual(batches.mismatch(spec, "uvvis", meta), "")
        changed = bytearray(original["content"])
        struct.pack_into("<II", changed, 1536 + 52, 14, 3)
        other = analysis.inspect(dict(original, content=bytes(changed)))
        self.assertEqual(meta["channels"], other["channels"])
        self.assertIn("JWS", batches.mismatch(spec, "uvvis", other))

    def test_jws_no_flattening_or_axis_guess(self):
        original = jws()
        for position, fmt, value in ((12, "I", 0), (20, "I", 9), (40, "d", -1)):
            changed = bytearray(original["content"])
            struct.pack_into("<" + fmt, changed, 1536 + position, value)
            with self.subTest(position=position), self.assertRaisesRegex(ValueError, "JWS"):
                analysis.inspect(dict(original, content=bytes(changed)))
        with self.assertRaisesRegex(ValueError, "波长"):
            analysis.inspect(dict(original, kind="ir"))
        changed = bytearray(original["content"])
        struct.pack_into("<d", changed, 1536 + 40, 0)
        header = analysis.inspect(dict(original, content=bytes(changed)))["jws"]
        self.assertTrue(header["derived_step"])
        self.assertEqual(header["step"], 1.)

    def test_optical_calculations_use_the_embedded_signal(self):
        with TemporaryDirectory(dir=Path.cwd()) as folder:
            db = Projects(Path(folder) / "test.sqlite")
            project = db.create("synthetic")["id"]
            options = dict(path_mm=1, illuminant="D65", observer="2", unit="percent",
                           range="full", confirmed=True)
            for name, data in (("sample.jdx", jcamp("##XUNITS=nm\r##YUNITS=%R")),
                               ("sample.spc", spc(129))):
                key = db.import_file(project, name, "uvvis", data["content"])["id"]
                for op, params in (("absorption", {"unit": "percent"}), ("colorimetry", options)):
                    with self.subTest(name=name, operation=op), self.assertRaisesRegex(ValueError, "反射"):
                        db.calculate(project, key, op, params)
            raw = jcamp("##XUNITS=nm\r##YUNITS=%T")
            key = db.import_file(project, "transmission.dx", "uvvis", raw["content"])["id"]
            with self.assertRaisesRegex(ValueError, "单位"):
                db.calculate(project, key, "absorption", {"unit": "fraction"})
            result = db.calculate(project, key, "absorption", {"unit": "percent"})
            self.assertAlmostEqual(result["data"]["rows"][0]["absorbance"], 0.096910013, places=8)

    def test_restore_and_duplicate_import_preserve_old_metadata(self):
        with TemporaryDirectory(dir=Path.cwd()) as folder:
            root = Path(folder)
            db = Projects(root / "test.sqlite")
            project = db.create("synthetic")["id"]
            content = jcamp("##XUNITS=NM\r##YUNITS=REFLECTANCE")["content"]
            key = db.import_file(project, "test.jdx", "uvvis", content)["id"]
            old = json.loads(db.asset(project, key)["metadata"])
            self.assertEqual(old["source_axis"], "NM")
            old["source_axis"] = "Raman shift (cm-1)"
            with db.connect() as conn:
                conn.execute("UPDATE assets SET metadata=? WHERE id=?", (pack(old), key))
            saved = archive.backup(db, root)
            restored = archive.restore(Path(saved["path"]), root)
            copy = Projects(Path(restored["path"]) / "项目" / "projects.sqlite3")
            self.assertEqual(copy.import_file(project, "test.jdx", "uvvis", content)["id"], key)
            item = copy.asset(project, key)
            self.assertEqual(item["metadata"], pack(old))
            self.assertEqual(item["content"], content)
            self.assertEqual(analysis.instrument_axis(item), "NM")
            self.assertEqual(analysis.instrument_signal(item, 0), "REFLECTANCE")
