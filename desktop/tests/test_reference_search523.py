"""Offline reference-search route checks. Never open the user's data root."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from unittest import TestCase
from unittest.mock import Mock, patch
from zipfile import ZipFile

import jws2csv as engine
from server import routes_online as rod, routes_rruff as rruff
from workbench import first_run


def synthetic_zip():
    buf = BytesIO()
    with ZipFile(buf, "w") as z:
        z.writestr("Quartz__R001234__demo.txt", "##NAMES=Quartz\n##RRUFFID=R001234\n"
                   "##RAMAN WAVELENGTH=532\n100,10\n101,20\n102,14\n103,11")
    return buf.getvalue()


def response(data):
    stream = BytesIO(data)
    stream.headers = {"Content-Length": str(len(data)), "Content-Type": "application/zip"}
    return stream


class ReferenceSearch(TestCase):
    key = "fair_oriented"

    def setUp(self):
        tmp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.archive = self.root / "RRUFF数据包" / (self.key + ".zip")
        self.index = self.archive.with_suffix(".index.csv")
        self.archive.parent.mkdir()
        self.network = Mock(side_effect=AssertionError("network forbidden"))
        self.get = Mock(side_effect=AssertionError("unexpected ROD request"))
        self.opener = Mock(side_effect=AssertionError("unexpected RRUFF request"))
        self.wizard = first_run.Installer(self.opener)
        for layer in (
            patch("socket.create_connection", self.network),
            patch.object(engine, "data_root", return_value=str(self.root)),
            patch.object(first_run.settings, "data_root", return_value=str(self.root)),
            patch.object(first_run, "installer", self.wizard),
            patch.object(engine, "_http_get", self.get),
        ):
            layer.start()
            self.addCleanup(layer.stop)
        self.addCleanup(self.network.assert_not_called)

    def package(self, op="download"):
        return rruff.ROUTES["GET", "/api/rruff/packs"]({"op": [op], "key": [self.key]})

    def test_new_zip_is_searchable_immediately_and_a_repeat_never_downloads(self):
        payload = synthetic_zip()
        self.opener.side_effect = lambda _: response(payload)
        result = self.package()
        self.assertEqual((result["outcome"], result["indexed"], result["count"]), ("installed", True, 1))
        self.assertEqual(self.archive.read_bytes(), payload)
        self.assertEqual(self.index.read_text("utf-8-sig").split(",")[:3], ["Quartz", "R001234", "532"])
        saved = self.archive.stat(), self.index.stat()
        for q in ("quartz", "r001234"):
            hit = rruff.ROUTES["GET", "/api/rruff"]({"q": [q]})
            self.assertEqual((hit["count"], hit["rows"][0]["id"]), (1, "R001234"))
        self.assertEqual(self.package()["outcome"], "ready")
        self.opener.assert_called_once()
        self.assertEqual([s.st_mtime_ns for s in saved],
                         [self.archive.stat().st_mtime_ns, self.index.stat().st_mtime_ns])
        listing = self.package("list")
        row = next(r for r in listing["packages"] if r["key"] == self.key)
        self.assertTrue(row["downloaded"] and row["indexed"])

    def test_existing_zip_repairs_missing_index_offline(self):
        self.archive.write_bytes(synthetic_zip())
        content, stamp = self.archive.read_bytes(), self.archive.stat().st_mtime_ns
        result = self.package()
        self.assertEqual(result["outcome"], "repaired")
        self.assertEqual(rruff.rruff({"q": ["R001234"]})["count"], 1)
        self.assertEqual((self.archive.read_bytes(), self.archive.stat().st_mtime_ns), (content, stamp))
        self.opener.assert_not_called()

    def test_corrupt_local_zip_is_kept_without_fallback_download(self):
        self.archive.write_bytes(b"not a ZIP")
        with self.assertRaisesRegex(ValueError, "保留原件"):
            self.package()
        self.assertEqual(self.archive.read_bytes(), b"not a ZIP")
        self.assertFalse(self.index.exists())
        self.opener.assert_not_called()

    def test_failed_transfer_never_publishes_a_success_or_a_partial_index(self):
        self.opener.side_effect = lambda _: response(b"invalid")
        with self.assertRaisesRegex(ValueError, "失败"):
            self.package()
        self.assertEqual(list(self.archive.parent.iterdir()), [])

    def test_orphan_empty_or_stale_index_is_not_silently_replaced(self):
        self.index.write_bytes(b"old")
        with self.assertRaisesRegex(ValueError, "仅有索引"):
            self.package()
        self.archive.write_bytes(synthetic_zip())
        for bad in (b"", b"Other,R998877,532,Processed,other.txt\n"):
            self.index.write_bytes(bad)
            with self.assertRaisesRegex(ValueError, "索引"):
                self.package()
            self.assertEqual(self.index.read_bytes(), bad)
        self.opener.assert_not_called()

    def test_failed_rebuild_keeps_existing_index_and_counts_only_successes(self):
        self.archive.write_bytes(synthetic_zip())
        self.index.write_bytes(b"bad index")
        other = self.archive.parent / "poor_unoriented.zip"
        other.write_bytes(b"not a ZIP")
        prior = other.with_suffix(".index.csv")
        prior.write_bytes(b"old annotation")
        reply = self.package("rebuild")
        self.assertEqual(reply["count"], 1)
        self.assertEqual(reply["packages"], [self.key])
        self.assertEqual(reply["failed"], ["poor_unoriented"])
        self.assertEqual(prior.read_bytes(), b"old annotation")
        found = rruff.rruff({"q": ["R001234"]})
        self.assertEqual((found["count"], found["unindexed"]), (1, 1))
        self.opener.assert_not_called()

    def test_parallel_download_is_not_started_twice(self):
        started, release = Event(), Event()
        def wait_for_download(_):
            started.set()
            if not release.wait(10):
                raise TimeoutError
            return response(synthetic_zip())
        self.opener.side_effect = wait_for_download
        result = []
        worker = Thread(target=lambda: result.append(self.package()))
        worker.start()
        try:
            self.assertTrue(started.wait(8))
            with self.assertRaisesRegex(ValueError, "正在处理"):
                self.package()
            self.assertFalse(self.index.exists())
        finally:
            release.set()
            worker.join(10)
        self.assertFalse(worker.is_alive())
        self.assertEqual(result[0]["outcome"], "installed")
        self.opener.assert_called_once()

    def test_rod_file_is_the_download_number_and_csv_is_the_only_saved_value(self):
        self.get.side_effect = [
            '[{"file":"0100143","id":23,"mineral":"Quartz","wavelength":532},'
            '{"rod_id":123,"chemname":"SiO2"},{"id":"R050034"}]',
            '[{"mineral":"Quartz","wavelength":532}]',
            "##TITLE=synthetic\n##JCAMP-DX=5.01\n##DATA TYPE=RAMAN SPECTRUM\n"
            "##XUNITS=1/CM\n##NPOINTS=4\n##XYPOINTS=(XY..XY)\n"
            "100 20\n101 30\n102 42\n103 21\n##END=\n",
        ]
        rows = rod.rod_search({"q": ["Quartz"]})["rows"]
        self.assertEqual([r["id"] for r in rows], ["0100143", "123", "R050034"])
        self.assertEqual(rows[1]["name"], "SiO2")
        saved = rod.rod_download({"id": rows[0]["id"]})
        self.assertEqual(set(saved), {"id", "saved"})
        self.assertIsInstance(saved["saved"], str)
        self.assertEqual(Path(saved["saved"]), self.root / "参考谱库" / "Quartz_0100143_532nm.csv")
        self.assertEqual(len(Path(saved["saved"]).read_text("utf-8-sig").splitlines()), 5)
        self.assertTrue(self.get.call_args.args[0].endswith("/0100143.jdx"))

    def test_bad_rod_number_cannot_trigger_a_download_or_metadata_request(self):
        for value in ("", "../123", "1/2", "5?test", "1"*33, None, True, 2.3):
            with self.assertRaisesRegex(ValueError, "ROD 编号"):
                rod.rod_download({"id": value})
            with self.assertRaisesRegex(ValueError, "ROD 编号"):
                rod.rod_meta({"id": [value]})
        self.get.assert_not_called()

    def test_missing_or_empty_rod_csv_cannot_be_reported_saved(self):
        csv = self.root / "missing.csv"
        with patch.object(engine, "db_download", return_value=(csv, {"TITLE": "synthetic"})):
            with self.assertRaisesRegex(ValueError, "没有找到"):
                rod.rod_download({"id": "100143"})
            csv.touch()
            with self.assertRaisesRegex(ValueError, "没有找到"):
                rod.rod_download({"id": "100143"})
