"""Verify the evidence gate without starting a GUI or producing a score file."""
import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import measure_windows_interaction as perf


class InteractionProbe(TestCase):
    def test_synthetic_thresholds_are_not_rounded(self):
        cases=json.loads(Path(__file__).with_name("performance_threshold_cases.json").read_bytes())
        self.assertEqual(len(cases),6)
        for case in cases:
            with self.subTest(case=case):
                row=dict(atoms=1000,rasterized_frames=case["frames"],animation_callbacks=720,
                         elapsed_us=case["us"],fps=case["frames"]*1e6/case["us"],
                         meets_30fps=case["rotation_ok"])
                report=dict(mode="profile",spectrum_trials=[
                    dict(probe_x=500000,probe_y=11,interactive_ms=x) for x in case["ms"]],
                    median_ms=case["median"],meets_3s=case["latency_ok"],
                    crystal_sync=dict(row,bonds=0),ball_stick=dict(row,bonds=2700))
                self.assertEqual(perf.verify(report),report)
                with self.assertRaises(ValueError):
                    perf.verify(dict(report,meets_3s=not case["latency_ok"]))
                with self.assertRaises(ValueError):
                    perf.verify(dict(report,ball_stick=dict(row,bonds=2700,meets_30fps=not case["rotation_ok"])))
                report["spectrum_trials"][2]["probe_y"]=1
                with self.assertRaises(ValueError):
                    perf.verify(report)

    def test_source_isolation(self):
        with TemporaryDirectory(dir=Path(__file__).parent) as root:
            isolated=Path(root)/"probe"
            hashes=perf.stage(isolated)
            self.assertEqual(len(hashes),len(perf.FILES))
            self.assertEqual((isolated/"lib/main.dart").read_bytes(),
                             (perf.UI/"test/windows_performance.dart").read_bytes())
            self.assertFalse((isolated/".dart_tool").exists())
            self.assertFalse((isolated/"build").exists())
            self.assertFalse((isolated/"windows/flutter/ephemeral").exists())

    def test_validate_results_and_reject_invalid_evidence(self):
        row=dict(atoms=1000,rasterized_frames=360,animation_callbacks=375,
                 elapsed_us=12_000_000,fps=30,meets_30fps=True)
        report=dict(mode="profile",spectrum_trials=[dict(probe_x=500000,probe_y=11,interactive_ms=x)
                    for x in [100,3100,1000,4200,3000]],median_ms=3000,meets_3s=True,
                    crystal_sync=dict(row,bonds=0),ball_stick=dict(row,bonds=2700))
        self.assertEqual(perf.verify(report),report)
        for change in (dict(mode="debug"),dict(median_ms=2999),dict(meets_3s=False),
                       dict(spectrum_trials=[]),dict(ball_stick=dict(row,bonds=0))):
            with self.assertRaises(ValueError):
                perf.verify({**report,**change})
        for change in (dict(atoms=999),dict(fps=31),dict(animation_callbacks=359),
                       dict(rasterized_frames=0),dict(meets_30fps=False)):
            with self.assertRaises(ValueError):
                perf.verify({**report,"crystal_sync":dict(row,bonds=0,**change)})
        slow=deepcopy(report)
        slow["crystal_sync"].update(rasterized_frames=348,fps=29,meets_30fps=False)
        self.assertFalse(perf.verify(slow)["crystal_sync"]["meets_30fps"])
