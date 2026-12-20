"""Portable output settings, no user projects, files or real measurements."""
from hashlib import sha256
import json
from pathlib import Path
from unittest import TestCase

from workbench.report_exchange import handle

SAMPLES = Path(__file__).resolve().parents[1] / "docs" / "示例工程"


def graph(kind="raman", op="peaks", channel=0):
    return dict(schema=1, kind=kind, channel=channel, nodes=[
        {"op": "quality", "from": "source", "options": {}},
        {"op": op, "from": "quality", "options": {"threshold": 12} if op == "peaks" else {}},
    ])


def read(spec, name):
    return handle(dict(action="preview", spec=spec, text=(SAMPLES / name).read_text("utf8")))


class ReportExchange(TestCase):
    def test_public_spectroscopy_and_gem_profiles(self):
        dest = graph()
        profile = read(dest, "报告模板-峰位.csv")
        self.assertEqual(dest, graph())
        a, b, c, d = profile["output"]
        self.assertEqual(a["options"], dict(group_by="direction", window=[460, 468]))
        self.assertEqual(b["options"]["width"], 170)
        self.assertEqual(c["options"], dict(kind="comparison"))
        self.assertEqual(d["options"]["formats"], ["html", "pdf", "docx"])
        self.assertEqual(profile["sha256"], sha256(profile["text"].encode()).hexdigest())
        gem = read(graph("gem", "gem"), "报告模板-宝石.xml")
        self.assertEqual(gem["output"][0]["options"], dict(group_by="point", field="相对密度"))
        self.assertEqual(gem["output"][2]["options"]["kind"], "supplement")

    def test_round_trip_excludes_analysis_and_footnote(self):
        output = read(graph(), "报告模板-峰位.csv")["output"]
        output[1]["options"]["footnote"] = "private sample name"
        spec = dict(graph(), schema=2, output=output)
        profile = handle(dict(action="export", spec=spec))
        self.assertTrue(profile["removed_footnote"])
        self.assertEqual(spec["output"][1]["options"]["footnote"], "private sample name")
        for hidden in ("private sample", "threshold", "confirmed", "footnote"):
            self.assertNotIn(hidden, profile["text"])
        twin = handle(dict(action="preview", spec=graph(), text=profile["text"]))
        self.assertEqual(twin["sha256"], profile["sha256"])
        self.assertFalse(twin["removed_footnote"])

    def test_wrong_destination_or_hidden_permissions(self):
        for spec in (graph("ir"), graph(channel=1), graph(op="preprocess")):
            with self.assertRaises(ValueError):
                read(spec, "报告模板-峰位.csv")
        doc = json.loads(read(graph(), "报告模板-峰位.csv")["text"])
        doc["output"][-1]["options"]["path"] = "local"
        for text in (json.dumps(doc), "x"*65537, '{"schema":"a","schema":"b"}',
                     (SAMPLES/"报告模板-峰位.csv").read_text("utf8")+"\nreport,confirmed,true"):
            with self.assertRaises(ValueError):
                handle(dict(action="preview", spec=graph(), text=text))
