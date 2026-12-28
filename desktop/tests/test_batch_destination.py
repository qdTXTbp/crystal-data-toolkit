"""Synthetic batch files only. Request-local selection must survive worker dispatch."""
from contextlib import nullcontext
import csv
from hashlib import sha256
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch


class BatchDestination(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)))
        self.enterContext(patch.dict(os.environ, CRYSTAL_DATA_ROOT=str(self.root),
                                     CRYSTAL_PROJECT_DB=str(self.root / "synthetic.db")))
        from server import routes_batch, export_destination
        self.batch = routes_batch
        self.destination = export_destination.destination
        self.enterContext(patch.object(routes_batch, "STATE", {"files": []}))
        self.enterContext(patch.object(routes_batch, "BATCH", {**routes_batch.BATCH, "running": False}))
        self.enterContext(patch.object(routes_batch.J, "data_root", return_value=str(self.root)))

    def sample(self, relative, intensity):
        file = self.root / relative
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(f"Shift,Signal\n100,0\n101,{intensity}\n102,0\n", encoding="utf8")
        return file

    def run_batch(self, files, selection=None, **kwargs):
        previous = [sha256(path.read_bytes()).digest() for path in files]
        with (self.destination(selection, folder=True) if selection else nullcontext()):
            initial = self.batch.batch_start(dict(paths=[str(p) for p in files], **kwargs))
        self.assertTrue(initial["running"])
        limit = time.monotonic() + 10
        while (status := self.batch.batch_status({}))["running"]:
            if time.monotonic() >= limit:
                self.fail("Batch did not finish")
            time.sleep(.01)
        self.assertEqual(previous, [sha256(path.read_bytes()).digest() for path in files])
        self.assertEqual(initial["out"], status["out"])
        return Path(status["out"]), status["results"]

    def test_stop_completes_active_file_only_and_repeated_stop_is_idempotent(self):
        first, second = self.sample("one.csv", 2), self.sample("two.csv", 4)
        original = self.batch._export_any
        notices = []

        def stop_now(*args, **kwargs):
            notices.extend([self.batch.batch_cancel({}), self.batch.batch_cancel({})])
            return original(*args, **kwargs)

        with patch.object(self.batch, "_export_any", side_effect=stop_now):
            folder, rows = self.run_batch([first, second], self.root)
        self.assertEqual(len(notices), 2)
        self.assertTrue(notices[0]["running"] and notices[0]["cancel"])
        self.assertEqual(notices[0]["current"], first.name)
        self.assertEqual(notices[0]["log"], notices[1]["log"])
        self.assertEqual([r["path"] for r in rows], [str(first)])
        self.assertTrue((folder/first.name).is_file())
        self.assertFalse((folder/second.name).exists())
        state = self.batch.batch_status({})
        self.assertTrue(state["cancel"])
        self.assertIn("未处理 1 份", state["log"][-1])
        more, rows = self.run_batch([second], self.root)
        self.assertNotEqual(more, folder)
        self.assertTrue(rows[0]["ok"])
        self.assertFalse(self.batch.batch_status({})["cancel"])

    def test_stop_during_last_file_reports_completion_and_counts_failures(self):
        source = self.sample("末项.csv", 3)
        original = self.batch._export_any
        for fail in (False, True):
            notices = []

            def stop_last(*args, **kwargs):
                notices.append(self.batch.batch_cancel({}))
                if fail:
                    raise ValueError("合成失败")
                return original(*args, **kwargs)

            with self.subTest(fail=fail), patch.object(self.batch, "_export_any", side_effect=stop_last):
                folder, rows = self.run_batch([source], self.root)
                self.assertIn("最后一份", notices[0]["log"][-1])
                self.assertTrue(notices[0]["cancel"])
                final = self.batch.batch_cancel({})
                self.assertFalse(final["cancel"] or final["running"])
                self.assertEqual((final["done"], final["failed"]), (int(not fail), int(fail)))
                self.assertIn("批次已完成", final["log"][-1])
                self.assertEqual(rows[0]["ok"], not fail)
                self.assertEqual((folder/source.name).exists(), not fail)

    def test_stop_before_first_file_never_calls_exporter(self):
        worker = self.batch._worker

        def stop_first(*args):
            self.batch.batch_cancel({})
            worker(*args)

        with patch.object(self.batch, "_worker", side_effect=stop_first), \
             patch.object(self.batch, "_export_any") as exporter:
            folder, rows = self.run_batch([self.sample("waiting.csv", 1)], self.root)
        exporter.assert_not_called()
        self.assertEqual(rows, [])
        self.assertFalse(list(folder.iterdir()))
        self.assertTrue(self.batch.batch_status({})["cancel"])

    def test_same_source_folder_ignores_body_and_never_reuses_batch(self):
        file = self.sample("石英.csv", 20)
        ignored = self.root / "not-selected"
        first, rows = self.run_batch([file], self.root, out=str(ignored))
        second, more = self.run_batch([file], self.root, skip_existing=True)
        self.assertNotEqual(first, second)
        for folder, record in ((first, rows[0]), (second, more[0])):
            self.assertEqual(folder.parent, self.root)
            self.assertTrue(folder.name.startswith("批量输出_"))
            self.assertTrue(record["ok"], record)
            self.assertFalse(record["skipped"])
            self.assertEqual(Path(record["out"]), folder / file.name)
            self.assertTrue(Path(record["out"]).is_file())
        self.assertFalse(ignored.exists())

    def test_case_insensitive_equal_stems_preserve_distinct_measurements(self):
        files = [self.sample("one/Quartz.csv", 21), self.sample("two/quartz.txt", 59)]
        folder, rows = self.run_batch(files, self.root, skip_existing=True)
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(row["ok"] and not row["skipped"] for row in rows), rows)
        paths = [Path(row["out"]) for row in rows]
        self.assertNotEqual(paths[0].parent, paths[1].parent)
        for file, expected in zip(paths, [21., 59.]):
            self.assertTrue(file.is_relative_to(folder))
            with file.open(encoding="utf-8-sig", newline="") as stream:
                self.assertEqual(float(list(csv.reader(stream))[2][1]), expected)

    def test_jws_companion_file_cannot_hide_another_input(self):
        def convert(path, out_dir, **kwargs):
            base = Path(path).stem
            dest = Path(out_dir) / (base + ".csv")
            if dest.exists() and kwargs["skip_existing"]:
                return str(dest), None, True
            dest.write_text("main")
            dest.with_stem(base + "_peaks").write_text("peaks")
            return str(dest), None, False

        files = [self.sample("Q.jws", 2), self.sample("Q_peaks.jrs", 4), self.sample("two/Q.jws", 9)]
        with patch.object(self.batch.J, "convert_file", side_effect=convert):
            folder, rows = self.run_batch(files, self.root, formats=["csv", "peaks"], skip_existing=True)
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(r["ok"] and not r["skipped"] for r in rows), rows)
        self.assertEqual(len(list(folder.rglob("*.csv"))), 6)
        self.assertEqual((folder / "Q_peaks.csv").read_text(), "peaks")

    def test_legacy_out_default_and_same_source(self):
        file = self.sample("source/sample.csv", 3)
        for out in (self.root / "explicit", None):
            folder, rows = self.run_batch([file], out=str(out) if out else None)
            self.assertEqual(folder, out or self.root / "批量输出")
            self.assertEqual(Path(rows[0]["out"]), folder / file.name)
        folder, rows = self.run_batch([file], out=str(file.parent))
        self.assertNotEqual(Path(rows[0]["out"]), file)
        self.assertEqual(folder, file.parent)

    def test_validation_and_busy_rejection_leave_no_folders(self):
        with self.destination(self.root, folder=True):
            for body in ({"paths": []}, {"paths": [None]}, {"paths": ["a.jws"], "formats": ["exe"]}):
                with self.assertRaises(ValueError):
                    self.batch.batch_start(body)
            with patch.dict(self.batch.BATCH, running=True), self.assertRaisesRegex(ValueError, "已有批次"):
                self.batch.batch_start({"paths": ["valid.csv"]})
        self.assertFalse([item for item in self.root.iterdir() if item.name.startswith("批量输出_")])

    def test_unsupported_text_conversion_is_not_a_success(self):
        file = self.sample("unsupported.csv", 2)
        _, rows = self.run_batch([file], self.root, formats=["xlsx", "peaks"])
        self.assertFalse(rows[0]["ok"])
        self.assertIn("CSV", rows[0]["error"])
        self.assertNotIn("out", rows[0])
        _, rows = self.run_batch([file], self.root, formats=["csv", "xlsx"])
        self.assertTrue(rows[0]["ok"])
        self.assertTrue(Path(rows[0]["out"]).is_file())
        self.assertIn("不支持 XLSX", self.batch.batch_status({})["log"][-2])
