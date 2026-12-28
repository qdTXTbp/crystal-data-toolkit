"""Offline fixture and receipt checks. No Windows messages or app launches."""
from pathlib import Path
import sqlite3
import struct
import unittest
from unittest.mock import Mock, mock_open, patch

import observe52_drop as drop


class DropExercise(unittest.TestCase):
    stage = Path(__file__).resolve().parents[1]/"flutter_ui/build/observe52-virtual_"

    def test_utf16_packet(self):
        for route,n in [("drop",1),("drop-multi",2)]:
            with self.subTest(route=route):
                inputs = drop.fixtures(self.stage/route)
                self.assertEqual(len(set(inputs.values())),n)
                payload = drop.packet(inputs)
                self.assertEqual(struct.unpack("<IiiII",payload[:20]),(20,100,100,0,1))
                self.assertEqual(payload[20:].decode("utf-16-le").split("\0"),
                                 [*map(str,inputs),"",""])

    def test_only_dedicated_fixtures(self):
        for folder in [self.stage/"native",self.stage.parent/"drop",self.stage/"drop"/"drop"]:
            with self.subTest(folder=folder), self.assertRaises(ValueError):
                drop.fixtures(folder)

    def test_review_and_cancel(self):
        for name in ("drop", "drop-multi"):
            folder = self.stage/name
            files = drop.fixtures(folder)
            sequence = [["打开拉曼示例"],["核对拖入的文件",drop.FIXTURE,"选择测量技术与实际单位",
                                         "原始文件预览","取消"]]
            if len(files)>1:
                sequence[-1].append("完整文件清单")
                sequence.append([*map(str,files),"取消"])
            sequence.append(["打开拉曼示例"])
            reader, click, guard = Mock(), Mock(), Mock()
            reader.read.side_effect = [[(s,101,54) for s in states] for states in sequence]
            trace = {}
            with patch.object(Path,"open",mock_open()), patch.object(drop,"deliver") as deliver:
                drop.exercise(None, None, reader, guard, folder/"store", trace,
                              iter(range(20)).__next__, click)
            deliver.assert_called_once_with(None, None, guard, *files)
            reads = [call.kwargs["allowed_values"] for call in reader.read.call_args_list]
            self.assertEqual(reads, [(), (drop.FIXTURE,), (drop.FIXTURE,)] if len(files) == 1
                             else [(), (), tuple(map(str, files)), ()])
            self.assertTrue(trace["cancelled"])
            self.assertEqual(click.call_count,len(files))
            self.assertEqual(click.call_args.args[0][0],"取消")
            if len(files)>1:
                self.assertEqual(trace["list_checked"],[p.name for p in files])

    def test_reject_mutation(self):
        folder = self.stage/"drop-multi"
        for changed in ("unchanged","source","library"):
            db = sqlite3.connect(":memory:")
            for name in ("projects","assets","results","outputs"):
                db.execute(f"CREATE TABLE {name} (id INTEGER)")
            if changed=="library":
                db.execute("INSERT INTO assets VALUES (1)")
            sources = drop.fixtures(folder)
            if changed=="source":
                sources[folder/drop.OTHER] = b"edited"
            with patch.object(sqlite3,"connect",return_value=db), patch.object(
                    Path,"read_bytes",lambda p:sources[p]):
                if changed=="unchanged":
                    result = drop.verify_empty(folder/"store")
                    self.assertEqual(len(result["files"]),2)
                    self.assertFalse(any(result["records"].values()))
                else:
                    with self.assertRaises(AssertionError):
                        drop.verify_empty(folder/"store")


if __name__ == "__main__":
    unittest.main()
