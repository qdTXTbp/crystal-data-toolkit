"""Instrument and isolated-transient flags at the original-channel quality gate."""
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from workbench import batches, preprocessing, workflows
from workbench.store import Projects


def screen(values, *, xs=None, kind="raman", **meta):
    asset = dict(kind=kind, metadata=json.dumps(meta))
    return preprocessing.quality(asset, values, xs=xs)["flags"]


class RawQuality(TestCase):
    def test_import_notes_survive_and_are_not_duplicated(self):
        values = list(range(31))
        flags = screen(values, warnings=["缺少单位"],
                       jcamp={"warnings": ["缺少单位", "步长已校核"]},
                       quality={"corrections": [{"line": 4}]})
        self.assertEqual(flags.count("缺少单位"), 1)
        self.assertIn("步长已校核", flags)
        self.assertTrue(any("缺值" in s for s in flags))
        for field in ("instrument_text", "spc", "jws", "opus"):
            with self.subTest(field=field):
                self.assertIn("避免重复预处理", screen(values, **{field: {"warnings": ["避免重复预处理"]}}))
        for unit in ("TRANSMITTANCE", "REFLECTANCE"):
            flags = screen(values, opus={"unit": unit})
            self.assertTrue(any("百分数" in s for s in flags))
        self.assertFalse(screen(values, opus={"unit": "ABSORBANCE"}))
        self.assertEqual(screen(values, opus={"unit":"TRANSMITTANCE",
                         "series":{"warnings":["核实百分数或比例", "测次不连续"]}}),
                         ["核实百分数或比例", "测次不连续"])

    def test_only_conservative_candidates_without_repair(self):
        xs = list(range(100, 221))
        for kind in ("raman", "ir", "uvvis"):
            values = [0.] * len(xs)
            values[30] = 200
            values[90:92] = [-300, -299]
            original = values.copy()
            flags = screen(values, xs=xs, kind=kind)
            message, = [s for s in flags if "孤立尖峰" in s]
            self.assertIn("2 处", message)
            self.assertIn("130", message)
            self.assertIn("190–191", message)
            self.assertEqual(values, original)

    def test_no_spike_flag_for_resolved_peaks_gaps_and_short_records(self):
        xs = list(range(91))
        smooth = [math.exp(-((x - 47)/3)**2) for x in xs]
        sharp = [100 if i == 46 else 0 for i in xs]
        cases = [(smooth, xs, "raman"), (sharp, xs, "xrd"), (sharp, xs[:46]+list(range(100,145)), "ir"),
                 (sharp[43:49], xs[43:49], "raman"), ([99., 0.] + [0.]*89, xs, "uvvis"),
                 ([0.] * 45 + [100.]*46, xs, "ir")]
        for values, axis, kind in cases:
            self.assertFalse(any("孤立尖峰" in s for s in screen(values, xs=axis, kind=kind)))

    def test_direct_peak_workflow_and_batch_share_instrument_warning(self):
        temp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        db = Projects(Path(temp.name)/"quality.db")
        project = db.create("原谱质检")["id"]
        # No YUNITS. A positive narrow excursion is recorded on a descending axis.
        points = "".join(f"{x},{500 if x == 132 else 1}\n" for x in range(180, 99, -1))
        raw = ("##TITLE=synthetic\n##JCAMP-DX=5.01\n##DATA TYPE=RAMAN SPECTRUM\n"
               "##XUNITS=1/CM\n##NPOINTS=81\n##XYPOINTS=(XY..XY)\n"+points+"##END=\n").encode()
        key = db.import_file(project, "synthetic.jdx", "raman", raw)["id"]
        spec = dict(schema=1, kind="raman", channel=0, nodes=[
            {"op": "quality", "from": "source", "options": {}},
            {"op": "peaks", "from": "quality", "options": {"distance": 1}}])

        def action(name, run=None, **kwargs):
            if run:
                kwargs.update(run=run["id"], revision=run["revision"])
            return workflows.handle(db, dict(project=project, action=name, **kwargs))

        flow = action("save", title="寻峰", spec=spec)
        run = action("step", action("start", template=flow["id"], asset=key))
        warnings = run["state"]["done"]["quality"]["warnings"]
        self.assertEqual(sum("未声明信号单位" in s for s in warnings), 1)
        self.assertTrue(any("孤立尖峰" in s and "132" in s for s in warnings))
        with self.assertRaisesRegex(ValueError, "复核"):
            action("step", run)
        saved = action("step", action("review", run))["state"]["done"]["peaks"]
        template = batches.save(db, dict(project=project, result=saved["id"], title="批处理"))
        job = batches.handle(db, dict(project=project, action="create", template=template["id"], assets=[key]))
        item = batches.handle(db, dict(project=project, action="step", job=job["id"]))["items"][0]
        self.assertEqual(item["status"], "done", item["error"])
        self.assertTrue(set(warnings).issubset(item["review"]))
        self.assertEqual(db.asset(project, key)["content"], raw)
