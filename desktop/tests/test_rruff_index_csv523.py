"""Synthetic, isolated RRUFF index round trips. No public archive or network."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
from zipfile import ZIP_DEFLATED, ZipFile
import csv

import jws2csv as engine
from server import routes_rruff
from workbench import first_run, raman_references, reference_desk523


class RruffIndexCsv(TestCase):
    key = "fair_oriented"
    member = "group/record,part,1.txt"
    fields = ['石英, "Synthetic"', "SYN,27", "532,1", 'Raman, "Processed"', member]

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory(dir=Path(__file__).parent)))
        self.network = Mock(side_effect=AssertionError("network forbidden"))
        self.service = first_run.Installer(self.network)
        for guard in (patch("socket.create_connection", self.network),
                      patch("socket.getaddrinfo", self.network),
                      patch.object(engine, "_http_get", self.network),
                      patch.object(engine, "data_root", return_value=str(self.root)),
                      patch.object(first_run.settings, "data_root", return_value=str(self.root)),
                      patch.object(first_run, "installer", self.service)):
            self.enterContext(guard)
        self.addCleanup(self.network.assert_not_called)
        self.archive = self.root / "RRUFF数据包" / (self.key + ".zip")
        self.archive.parent.mkdir()
        self.index = self.archive.with_suffix(".index.csv")

    def make_zip(self, row):
        name, ident, wave, kind, member = row
        body = (f"##NAMES={name}\n##RRUFFID={ident}\n##RAMAN WAVELENGTH={wave}\n"
                f"##FILETYPE={kind}\n##XUNITS=cm-1\n" +
                "".join(f"{i},{200-(i-110)**2}\n" for i in range(100, 121)))
        with ZipFile(self.archive, "w", compression=ZIP_DEFLATED) as z:
            z.writestr(member, body)

    def test_full_route_from_crc_to_search_desk_and_raman(self):
        self.make_zip(self.fields)
        original = self.archive.read_bytes()
        self.service.verify(self.archive, self.index)
        encoded = self.index.read_bytes()
        self.assertEqual(list(csv.reader(encoded.decode("utf-8-sig").splitlines())), [self.fields])
        self.assertTrue(routes_rruff._indexed(self.index))
        self.assertEqual(engine._read_index(self.key), [self.fields])
        self.assertEqual(engine.rruff_index(self.key, rebuild=True), [self.fields])
        self.assertEqual(self.index.read_bytes(), encoded)
        source = routes_rruff.rruff_packs({"op": ["download"], "key": [self.key]})
        self.assertEqual((source["outcome"], source["count"]), ("ready", 1))
        matches = routes_rruff.rruff({"q": ["syn,27"]})
        self.assertEqual(matches["count"], 1)
        hit, = matches["rows"]
        self.assertEqual([hit[k] for k in ("name", "id", "wavelength", "type")], self.fields[:4])
        self.assertEqual(hit["member_sha256"], sha256(self.member.encode()).hexdigest())
        cards, more, missing, total = reference_desk523._packages("石英,", 0, 20)
        self.assertEqual((more, missing, total), (None, 0, 1))
        self.assertEqual(cards[0]["title"], self.fields[0])
        self.assertEqual([cards[0]["fields"][k] for k in ("编号", "激光波长", "记录类型")],
                         self.fields[1:4])
        warnings = []
        record, = raman_references.references("syn,27", warnings)
        self.assertEqual([record[k] for k in ("name", "id", "wavelength", "type", "entry")], self.fields)
        self.assertEqual(warnings, [])
        self.assertEqual(self.archive.read_bytes(), original)

    def test_legacy_comma_in_filename_stays_byte_identical_without_inflation(self):
        row = ["Quartz", "SYN1", "", "Raman", self.member]
        self.make_zip(row)
        self.service.verify(self.archive, self.index)
        self.assertEqual(self.index.read_bytes(), (",".join(row) + "\n").encode("utf-8-sig"))
        self.index.write_bytes((",".join(row) + "\r\n").encode("utf-8-sig"))
        with patch.object(ZipFile, "open", side_effect=AssertionError("do not inflate")):
            self.assertEqual(engine._read_index(self.key), [row])
            with ZipFile(self.archive) as z:
                files = list(raman_references._select(z, self.key, "syn1"))
                self.assertEqual([f.filename for f in files], [self.member])

    def test_legacy_shift_requires_explicit_offline_rebuild(self):
        row = ["Quartz", "SYN1", "532", "Raman, Processed", "sample.txt"]
        self.make_zip(row)
        old = (",".join(row) + "\n").encode("utf-8-sig")
        self.index.write_bytes(old)
        with self.assertRaisesRegex(ValueError, "重建索引"):
            routes_rruff.rruff({"q": ["SYN1"]})
        with self.assertRaisesRegex(ValueError, "重建索引"):
            list(raman_references.references("syn1", []))
        self.assertEqual(self.index.read_bytes(), old)
        result = routes_rruff.rruff_packs({"op": ["rebuild"]})
        self.assertEqual((result["packages"], result["failed"]), ([self.key], []))
        self.assertEqual(engine._read_index(self.key), [row])

    def test_mixed_rows_preserve_order_and_open_the_directory_only_once(self):
        rows = [["Quartz", "SYN1", "", "", "a/plain,1.txt"],
                ["Calcite, Aragonite", "SYN2", "", "Raman", "b/quoted.txt"],
                ["Quartz", "SYN3", "", "", "c/plain,2.txt"],
                ["Fluorite", "SYN4", "", "", "d/plain.txt"]]
        with ZipFile(self.archive, "w") as z:
            for name, ident, _, kind, member in reversed(rows):
                z.writestr(member, f"##NAMES={name}\n##RRUFFID={ident}\n##FILETYPE={kind}\n")
        self.service.verify(self.archive, self.index)
        with patch("zipfile.ZipFile", wraps=ZipFile) as opened, \
                patch.object(ZipFile, "open", side_effect=AssertionError("do not inflate")):
            self.assertEqual(engine._read_index(self.key), rows)
            opened.assert_called_once_with(str(self.archive))
        self.archive.write_bytes(b"damaged synthetic ZIP")
        with self.assertRaisesRegex(ValueError, "重建索引"):
            engine._read_index(self.key)
        self.archive.unlink()
        self.assertEqual(engine._read_index(self.key), rows)

    def test_invalid_newlines_nulls_or_malformed_records_never_shift_the_columns(self):
        for token in ("\n", "\r", "\x00", "\u2028", "\u2029", None):
            for pos in range(5):
                row = self.fields.copy()
                row[pos] = token
                with self.subTest(pos=pos, token=token), self.assertRaises(ValueError):
                    engine.rruff_index_line(row)
        for line in (None, "", "A,,B,C", "A,,B,C,", ",,,,x.txt", '""",","b","","","a.txt',
                     '"A,B","x","","","a.txt","more"', "A,B,,X\nN,y.txt", "A,,B,C,\x00x.txt"):
            with self.subTest(line=line), self.assertRaises(ValueError):
                engine.rruff_index_row(line)
        for row in (["A", "", "", "", "f.txt"], ["", "B", "", "", "f.txt"],
                    ['A,"""', "B,2", "", "", 'dir/"field",1.txt']):
            self.assertEqual(engine.rruff_index_row(engine.rruff_index_line(row)), row)

    def test_invalid_header_does_not_publish_or_truncate_an_existing_index(self):
        self.make_zip(["Quartz\x00Injected", "SYN1", "532", "Raman", "record.txt"])
        with self.assertRaisesRegex(ValueError, "索引"):
            self.service.verify(self.archive, self.index)
        self.assertFalse(self.index.exists())
        self.index.write_bytes(b"previous")
        with self.assertRaisesRegex(ValueError, "索引"):
            engine.rruff_index(self.key, rebuild=True)
        self.assertEqual(self.index.read_bytes(), b"previous")
