"""Synthetic ZIPs only. Run benchmark() explicitly for local timing, never as a CI threshold."""
from collections import Counter
from io import BytesIO
from pathlib import Path
from statistics import median
from struct import pack_into
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest import TestCase
from unittest.mock import Mock, patch
from warnings import catch_warnings, simplefilter
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipExtFile, ZipFile, ZipInfo
import stat

from workbench import first_run

engine = first_run.engine
DATA = b"##NAMES=Quartz\n##RRUFFID=SYN123\n##FILETYPE=Raman\n100,1\n101,2\n"
ROOT = Path(__file__).parent


def _zip(entries, compression=ZIP_DEFLATED):
    buf = BytesIO()
    with ZipFile(buf, "w", compression=compression) as z:
        for member, payload in entries:
            z.writestr(member, payload)
    return buf.getvalue()


def _old_pass(service, source, index):
    """Previous valid-package baseline: drain for CRC, then reopen for headers."""
    with ZipFile(source) as z:
        for info in z.infolist():
            service.check()
            if not info.is_dir():
                with z.open(info) as stream:
                    while stream.read(128 * 1024):
                        service.check()
    rows = engine.rruff_archive_rows(source, lambda *_: service.check())
    with index.open("x", encoding="utf-8-sig", newline="") as dst:
        for row in rows:
            dst.write(",".join(row) + "\n")


class IndexPass(TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory(dir=ROOT)))
        self.source = self.folder / "synthetic.zip"
        self.index = self.folder / "synthetic.index.csv"
        self.service = first_run.Installer(Mock(side_effect=AssertionError("Network access")))

    def tearDown(self):
        self.service.opener.assert_not_called()

    def test_original_columns_order_suffixes_and_header_limit(self):
        same = "Quartz__SYN1__XRD__Raw.txt"
        # Preserve the *byte* boundary, including a split UTF-8 character.
        cutoff = b"##NAMES=" + b"X" * 1991 + "晶\n##RRUFFID=too-late".encode()
        entries = [
            ("z/" + same, b"##NAMES=Different\n##XRAY WAVELENGTH=1.5418\n"),
            ("a/", b""),
            ("a/" + same, b"##RRUFFID=SYN2\n##WAVELENGTH=532\n"),
            ("Dir/Synthetic,1.DX", "##NAMES=石英\r\n##RRUFFID=SYN3\r\n##WAVELENGTH (NM)=633\n100 8"),
            ("Cut__C.DAT", cutoff),
            ("Dip__D__XRD__Raw.dif", DATA),
            ("Entry.JDX", DATA + b"##RAMAN WAVELENGTH=too-late\n"),
            ("Extra__E.png", DATA),
            ("Info.CSV", b"##NAMES=Albite\n##RRUFFID=I\n##INFRARED WAVELENGTH=7\n"),
            ("Red.xy", b"##RRUFFID=R\n##RAMAN WAVELENGTH=785\n##WAVELENGTH=other\n"),
        ]
        expected = [
            ["X" * 1991, "C", "", "", "Cut__C.DAT"],
            ["Dip", "D", "", "XRD/Raw", "Dip__D__XRD__Raw.dif"],
            ["石英", "SYN3", "633", "", "Dir/Synthetic,1.DX"],
            ["Quartz", "SYN123", "", "Raman", "Entry.JDX"],
            ["Extra", "E", "", "", "Extra__E.png"],
            ["Albite", "I", "7", "", "Info.CSV"],
            ["Red", "R", "785", "", "Red.xy"],
            ["Quartz", "SYN2", "532", "XRD/Raw", "a/" + same],
            ["Different", "SYN1", "1.5418", "XRD/Raw", "z/" + same],
        ]
        content = _zip(entries)
        self.source.write_bytes(content)
        progress = []
        rows = engine.rruff_archive_rows(self.source, lambda i, n: progress.append((i, n)))
        self.assertEqual(rows, expected)
        self.assertEqual(progress, [(i, len(rows)) for i in range(len(rows))])
        with self.source.open("rb") as handle:
            self.service.verify(handle, self.index)
            self.assertFalse(handle.closed)
        self.assertEqual(self.index.read_bytes(), "".join(",".join(row) + "\n"
                                                         for row in expected).encode("utf-8-sig"))
        with patch.object(engine, "rruff_index_path", return_value=self.index):
            self.assertEqual(engine._read_index("synthetic"), expected)
        self.assertEqual(self.source.read_bytes(), content)

    def test_opens_archive_once_and_streams_each_member_once(self):
        entries = [("folder/", b""), ("z.txt", DATA * 6000), ("folder/a.txt", DATA),
                   ("file.DIF", DATA), ("extra.png", b"attachment")]
        self.source.write_bytes(_zip(entries))
        original_init, original_open, original_read = ZipFile.__init__, ZipFile.open, ZipExtFile.read
        def count(fn, index):
            archives, names, sizes = [], [], Counter()
            def init(z, *args, **kwargs):
                archives.append(True)
                original_init(z, *args, **kwargs)
            def member(z, ref, *args, **kwargs):
                names.append(ref.filename if isinstance(ref, ZipInfo) else ref)
                return original_open(z, ref, *args, **kwargs)
            def read(stream, n=-1):
                self.assertTrue(0 < n <= 128 * 1024)
                data = original_read(stream, n)
                sizes[stream.name] += len(data)
                return data
            with patch.object(ZipFile, "__init__", init), patch.object(ZipFile, "open", member), \
                    patch.object(ZipExtFile, "read", read):
                fn(self.service, self.source, index)
            return len(archives), names, sizes

        old = self.folder / "baseline.csv"
        self.assertEqual(count(_old_pass, old)[:2],
                         (2, [n for n, _ in entries[1:]] + ["folder/a.txt", "z.txt"]))
        self.assertEqual(count(first_run.Installer.verify, self.index),
                         (1, [n for n, _ in entries[1:]], {n: len(d) for n, d in entries[1:]}))
        self.assertEqual(self.index.read_bytes(), old.read_bytes())

    def test_crc_failure_after_header_even_on_non_spectrum_attachment(self):
        for suffix in ["txt", "png", "dif"]:
            with self.subTest(suffix=suffix):
                late = DATA + b"0" * 300000 + b"DAMAGED-TAIL"
                raw = _zip([("a.txt", DATA), ("corrupt." + suffix, late)], ZIP_STORED)
                self.source.write_bytes(raw.replace(b"DAMAGED-TAIL", b"DAMAGED-FAIL"))
                with self.assertRaises(BadZipFile):
                    self.service.verify(self.source, self.index)
                self.assertFalse(self.index.exists())
        broken = bytearray(_zip([("valid.txt", DATA)]))
        pack_into("<I", broken, broken.index(b"PK\x01\x02") + 16, 0)
        with self.assertRaises(BadZipFile):
            self.service.verify(BytesIO(broken), self.index)
        self.assertFalse(self.index.exists())

    def test_uncompressed_length_mismatch_and_truncation(self):
        raw = _zip([("valid.txt", DATA)])
        bad_size = bytearray(raw)
        pack_into("<I", bad_size, bad_size.index(b"PK\x01\x02") + 24, len(DATA) + 1)
        for body in [bad_size, raw[:-11], b"not a ZIP", b"", _zip([]),
                     _zip([("not-supported.png", DATA)]), _zip([("empty.txt", b"")])]:
            with self.assertRaises((BadZipFile, ValueError)):
                self.service.verify(BytesIO(body), self.index)
            self.assertFalse(self.index.exists())

    def test_rejects_ambiguous_names_links_and_malformed_paths_before_inflating(self):
        alias = ZipInfo("linked.txt")
        alias.create_system = 3
        alias.external_attr = (stat.S_IFLNK | 0o777) << 16
        base = [("good.txt", DATA)]
        with catch_warnings():
            simplefilter("ignore", UserWarning)
            invalid = [_zip(base + [(name, DATA)]) for name in (
                "good.txt", "d/../entry.txt", "x/./entry.txt", "/a.txt", "C:/x.txt",
                "x//entry.txt", "x.txt\nanother", "x\r.txt", alias, "bad-dir/")]
        safe = _zip(base + [("x!name.txt", DATA)])
        invalid.extend(safe.replace(b"x!name", repl) for repl in [b"x\x00name", b"x\\name"])
        encrypted = bytearray(safe)
        encrypted[encrypted.index(b"PK\x01\x02") + 8] |= 1
        invalid.append(encrypted)
        inconsistent = bytearray(_zip(base, ZIP_STORED))
        pack_into("<I", inconsistent, inconsistent.index(b"PK\x01\x02") + 24, len(DATA) - 1)
        invalid.append(inconsistent)
        with self.assertRaises(ValueError):
            engine.rruff_archive_rows(BytesIO(invalid[0]))
        with patch.object(ZipFile, "open", side_effect=AssertionError("read before validation")):
            for i, body in enumerate(invalid):
                with self.subTest(i=i), self.assertRaises(ValueError):
                    self.service.verify(BytesIO(body), self.index)
        self.assertFalse(self.index.exists())

    def test_all_size_limits_before_inflating(self):
        class Huge(BytesIO):
            def tell(self):
                return 512 * 1024**2 + 1

        raw = _zip([(f"s{n}.txt", DATA) for n in range(33)])
        def forged_size(n, size):
            data = bytearray(raw)
            pos = 0
            for _ in range(n):
                pos = data.index(b"PK\x01\x02", pos) + 24
                pack_into("<I", data, pos, size)
            return BytesIO(data)

        with patch.object(ZipFile, "open", side_effect=AssertionError("read before limits")):
            for stream in [Huge(raw), forged_size(1, 64 * 1024**2 + 1),
                           forged_size(33, 64 * 1024**2)]:
                with self.assertRaises(ValueError):
                    self.service.verify(stream, self.index)
            with patch.object(ZipFile, "infolist", return_value=[None] * 100001), \
                    self.assertRaises(ValueError):
                self.service.verify(BytesIO(raw), self.index)
        self.assertFalse(self.index.exists())

    def test_stop_during_member_or_index_keeps_original_and_no_partial_index(self):
        raw = _zip([(f"a{i}.txt", DATA * 5000) for i in range(3)])
        self.source.write_bytes(raw)
        original = self.service.check
        def stop():
            if self.service.status().get("stage") == "index":
                if next(writes) == 3:
                    self.service.stop.set()
            original()
        def read(member, n):
            chunk = original_read(member, n)
            if member.tell() >= 256 * 1024:
                self.service.stop.set()
            return chunk

        original_read = ZipExtFile.read
        writes = iter(range(1, 6))
        for hook in [patch.object(ZipExtFile, "read", read), patch.object(self.service, "check", stop)]:
            self.service.stop.clear()
            with hook, self.assertRaises(first_run.Cancelled):
                self.service.verify(self.source, self.index)
            self.assertEqual(list(self.folder.iterdir()), [self.source])
            self.assertEqual(self.source.read_bytes(), raw)

    def test_existing_or_concurrent_index_is_never_replaced(self):
        self.source.write_bytes(_zip([("good.txt", DATA)]))
        original = first_run.publish
        def race(src, dst):
            self.index.write_bytes(b"other writer")
            original(src, dst)
        with patch.object(first_run, "publish", race), self.assertRaises(FileExistsError):
            self.service.verify(self.source, self.index)
        self.assertEqual(self.index.read_bytes(), b"other writer")
        with self.assertRaises(FileExistsError):
            self.service.verify(self.source, self.index)
        self.assertEqual(self.index.read_bytes(), b"other writer")
        self.assertEqual(set(self.folder.iterdir()), {self.source, self.index})

    def test_only_explicit_rebuild_of_valid_package_replaces_existing_index(self):
        from server import routes_rruff

        raw = _zip([("good.txt", DATA)])
        self.index.write_bytes(b"old,index,,,entry.txt\n")
        self.source.write_bytes(raw[:-10])
        with self.assertRaises(ValueError):
            routes_rruff._existing(self.source, self.index, rebuild=True)
        self.assertEqual(self.index.read_bytes(), b"old,index,,,entry.txt\n")
        self.source.write_bytes(raw)
        with self.assertRaises(ValueError):
            routes_rruff._existing(self.source, self.index)
        self.assertEqual(self.index.read_bytes(), b"old,index,,,entry.txt\n")
        routes_rruff._existing(self.source, self.index, rebuild=True)
        self.assertEqual(self.index.read_bytes(),
                         "Quartz,SYN123,,Raman,good.txt\n".encode("utf-8-sig"))
        routes_rruff._existing(self.source, self.index)
        self.assertEqual(self.source.read_bytes(), raw)


def benchmark(count=3000, points=768, runs=5):
    """Compare the two valid ZIP paths with a warm cache and alternating order."""
    samples = {"two_pass": [], "one_pass": []}
    service = first_run.Installer(Mock(side_effect=AssertionError("Network access")))
    with TemporaryDirectory(dir=ROOT) as directory:
        source = Path(directory) / "rruff.zip"
        with ZipFile(source, "w", compression=ZIP_DEFLATED, compresslevel=3) as z:
            series = "".join(f"{100 + i},{(i * 617) % 1733}\n" for i in range(points))
            for i in reversed(range(count)):
                z.writestr(f"Raman/SiO2__S{i:06}.txt", f"##NAMES=SiO2\n##RRUFFID=S{i:06}\n" + series)
        methods = list(zip(samples, [_old_pass, first_run.Installer.verify]))
        for run in range(runs + 1):
            outputs = []
            for label, method in methods:
                target = Path(directory) / label
                start = perf_counter()
                method(service, source, target)
                elapsed = perf_counter() - start
                if run:
                    samples[label].append(elapsed)
                outputs.append(target.read_bytes())
                target.unlink()
            if outputs[0] != outputs[1]:
                raise AssertionError("Index mismatch")
            methods.reverse()
        return dict(entries=count, points=points, zip_bytes=source.stat().st_size, runs=runs,
                    index_bytes=len(outputs[0]),
                    **{k + "_ms": round(median(v) * 1000, 2) for k, v in samples.items()})
