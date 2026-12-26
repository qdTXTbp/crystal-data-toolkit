"""Read only project-supplied teaching spectra and verify the two distinct exchange scopes."""
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from zipfile import ZipFile

from workbench import analysis, jcamp, jws_exchange, spc_export, text_exchange
from test_spectrum_workspace import WorkspaceCase


SAMPLES = Path(__file__).resolve().parents[1] / "docs" / "示例工程"


class WorkspaceFormats(WorkspaceCase):
    def ingest(self, name, kind, mapping=None):
        raw = (SAMPLES / name).read_bytes()
        item = self.db.import_file(self.project, name, kind, raw, mapping=mapping)
        self.assertEqual(self.db.asset(self.project, item["id"])["sha256"], sha256(raw).hexdigest())
        return item["id"]

    def scope(self, key, channel, direction):
        raw = self.call("read", asset=key, channel=channel)
        source = raw["source"]
        self.assertEqual(source["direction"], direction)
        self.assertEqual(source["channel"], channel)
        trace, = raw["series"]
        self.assertEqual(trace["x"], sorted(trace["x"]))
        saved = self.export(raw, "csv", asset=key)
        self.assertIsNone(saved["params_sha256"])
        self.assertIsNone(saved["options_sha256"])
        _, x, series = analysis.parse_curve(Path(saved["path"]).read_bytes()).values()
        self.assertEqual((trace["x"], trace["y"]), (x, series[0][1]))
        return trace

    def test_series_spc_and_opus_native_order_all_frames_vs_selected_channel(self):
        for name, kind, mapping, export, direction, total, position, pair in (
            ("SPC-吸收变化.spc", "uvvis", dict(spc_indices=[4, 0]), spc_export.export_series,
             "ascending", 60, 460, (.61, .13)),
            ("OPUS-间隔采集.0", "ir", dict(opus_block="b1", opus_indices=[3, 0]), spc_export.export_opus,
             "descending", 90, 1100, (.38, .08)),
        ):
            with self.subTest(name=name):
                item = self.ingest(name, kind, mapping)
                packet = export(self.db, self.project, item, self.root / "分析结果")
                with ZipFile(packet["path"]) as z:
                    manifest = json.loads(z.read("series.json"))
                    table = list(csv.DictReader(StringIO(z.read("traces.csv").decode("utf-8-sig"))))
                self.assertEqual(len(table), total)
                self.assertEqual(manifest["order"], "native")
                self.assertEqual(manifest["source"]["sha256"], sha256((SAMPLES / name).read_bytes()).hexdigest())
                if kind == "ir":
                    self.assertEqual([t["run"] for t in manifest["traces"]], [1, 2, 3, 6, 7, 8])
                for channel, expected in enumerate(pair):
                    trace = self.scope(item, channel, direction)
                    self.assertAlmostEqual(trace["y"][trace["x"].index(position)], expected, places=6)
                    native = [row for row in table if row["selected_channel"] == str(channel)]
                    if direction == "descending":
                        native.reverse()
                    self.assertEqual([float(row["x"]) for row in native], trace["x"])
                    self.assertEqual([float(row["y"]) for row in native], trace["y"])

    def test_jcamp_link_selected_block_and_difference_codes(self):
        for name, block, kind in (("JCAMP-差分重复.dx", None, "ir"), ("JCAMP-三谱块.jdx", "b1", "ir"),
                                  ("JCAMP-三谱块.jdx", "b2", "ir"), ("JCAMP-三谱块.jdx", "b3", "uvvis")):
            with self.subTest(block=block):
                item = self.ingest(name, kind, dict(jcamp_block=block) if block else None)
                trace = self.scope(item, 0, "descending" if kind == "ir" else "ascending")
                if kind == "ir":
                    self.assertEqual(trace["x"], list(range(1080, 1201, 10)))
                    self.assertAlmostEqual(trace["y"][9], .16)
                else:
                    self.assertEqual(trace["x"], [400, 415, 427.5, 476.5, 501])
                    self.assertEqual(trace["y"], [75, 70, 59, 61, 80])
                packet = jcamp.export_block(self.db, self.project, item, self.root / "分析结果")
                with ZipFile(packet["path"]) as z:
                    content = z.read("spectrum.jdx")
                    self.assertEqual(sha256(content).hexdigest(), json.loads(z.read("block.json"))["sha256"]["spectrum.jdx"])
                imported = self.db.import_file(self.project, "readback.jdx", kind, content)
                self.assertEqual(trace, self.call("read", asset=imported["id"])["series"][0])

    def test_jasco_sample_reference_and_textual_sources(self):
        for name, kind, exporter, n, peaks in (
            ("JASCO-合成样品.jws", "uvvis", jws_exchange.export, 41, [500]),
            ("JASCO-合成参考.jrs", "uvvis", jws_exchange.export, 41, [500]),
            ("XYDATA-双通道.csv", "uvvis", text_exchange.export, 17, [560, 555]),
            ("红外-数据点表.dpt", "ir", text_exchange.export, 13, [1170]),
        ):
            with self.subTest(name=name):
                key = self.ingest(name, kind)
                packet = exporter(self.db, self.project, key, self.root / "分析结果")
                with ZipFile(packet["path"]) as z:
                    info = json.loads(z.read("signals.json"))
                    records = list(csv.reader(StringIO(z.read("points.csv").decode("utf-8-sig"))))
                    self.assertEqual(len(records), n + 1)
                    for file, expected in info["sha256"].items():
                        self.assertEqual(sha256(z.read(file)).hexdigest(), expected)
                    members = [file for file in z.namelist() if file.endswith(".jdx")]
                    self.assertEqual(len(members), len(peaks))
                    for i, x in enumerate(peaks):
                        trace = self.scope(key, i, "descending")
                        self.assertEqual(len(trace["x"]), n)
                        self.assertEqual(trace["x"][trace["y"].index(max(trace["y"]))], x)
                        if name.endswith(".dpt"):
                            self.assertEqual(trace["unit"], "")
                            continue
                        imported = self.db.import_file(self.project, members[i], kind, z.read(members[i]))
                        other = self.call("read", asset=imported["id"])["series"][0]
                        self.assertEqual((other["x"], other["y"]), (trace["x"], trace["y"]))
