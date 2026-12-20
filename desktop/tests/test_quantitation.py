"""Synthetic linear standards from an independent fixture. No vendor samples."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from workbench import quantitation
from workbench.store import Projects


CASES = json.loads(Path(__file__).with_name("quantitation_cases.json").read_text("utf-8"))


def prepare(db, case, *, transmittance=False):
    project = db.create(case["id"])["id"]
    samples = []

    def put(role, response, x=None):
        values = [0., response / 2, response, response / 2, 0.]
        if transmittance:
            values = [100 * 10 ** (-v / 100) for v in values]
        label = "%T" if transmittance else "counts"
        rows = [f"nm,{label}"] + [f"{500 + i},{v}" for i, v in reversed(list(enumerate(values)))]
        file = db.import_file(project, f"{role}-{len(samples)}.csv", "uvvis",
                              "\n".join(rows).encode(), conditions={"path_mm": 10, "instrument": "fixture"})
        sample = dict(role=role, asset=file["id"])
        if x is not None:
            sample["concentration"] = x
        samples.append(sample)

    put("blank", case["blank"])
    for x, y in case["standards"]:
        put("standard", y, x)
    put("qc", case["qc"][1], case["qc"][0])
    put("unknown", case["unknown"])
    return dict(project=project, asset=samples[-1]["asset"], operation="quantitation",
                options=dict(analyte="synthetic", unit="mg/L", feature="height", baseline="linear",
                             lo=500., hi=504., channel=0, signal="percent" if transmittance else "counts",
                             samples=samples, tolerance_pct=10., confirmed=True))


class Calibration(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(tmp.cleanup)
        self.db = Projects(Path(tmp.name) / "samples.sqlite3")

    def run_case(self, request, parent=None):
        return self.db.calculate(request["project"], request["asset"], request["operation"],
                                 request["options"], parent=parent)

    def test_recovery_and_extrapolation(self):
        for case in CASES:
            with self.subTest(case=case["id"]):
                request = prepare(self.db, case)
                record = self.run_case(request)
                data = record["data"]
                q = data["quantitation"]
                self.assertEqual(q["qc_status"], "pass" if case["qc_pass"] else "fail")
                self.assertEqual(q["blank_mean"], case["blank"])
                self.assertEqual(data["metrics"]["n"], len(case["standards"]))
                self.assertEqual(len(record["params"]["provenance"]["inputs"]), len(data["rows"]))
                actual = data["rows"][-1]["predicted"]
                if case["prediction"] is None:
                    self.assertIsNone(actual)
                else:
                    self.assertAlmostEqual(actual, case["prediction"])

    def test_absorbance_before_area_and_revision(self):
        request = prepare(self.db, CASES[0], transmittance=True)
        a = self.run_case(request)
        request["options"]["feature"] = "area"
        b = self.run_case(request, a["id"])
        self.assertAlmostEqual(b["data"]["metrics"]["slope"], .06)
        self.assertAlmostEqual(b["data"]["rows"][-1]["predicted"], 5)
        self.assertEqual(b["data"]["quantitation"]["response_unit"], "A·nm")
        self.assertNotEqual(a["data"]["quantitation"]["model_sha256"], b["data"]["quantitation"]["model_sha256"])
        self.assertEqual(b["params"]["provenance"]["parent"], a["id"])
        self.assertEqual(self.db.result(request["project"], a["id"]), a)

    def test_missing_control_and_repeat(self):
        request = prepare(self.db, CASES[0])
        a = self.run_case(request)
        request["options"]["samples"].pop(-2)
        b = self.run_case(request)
        self.assertEqual(a["data"]["quantitation"]["model_sha256"], b["data"]["quantitation"]["model_sha256"])
        self.assertIsNone(b["data"]["rows"][-1]["predicted"])
        self.assertEqual(b["data"]["quantitation"]["qc_status"], "missing")
        request["options"]["samples"].append(request["options"]["samples"][0])
        with self.assertRaises(ValueError):
            self.run_case(request)

    def test_wrong_units_window_and_tampered_source(self):
        request = prepare(self.db, CASES[0])
        options = request["options"]
        for patch in ({"signal": "absorbance"}, {"lo": 490}, {"confirmed": False},
                      {"channel": True}, {"tolerance_pct": 0}, {"signal": "intensity"}):
            with self.subTest(change=patch), self.assertRaises(ValueError):
                self.run_case(dict(request, options={**options, **patch}))
        with self.db.connect() as conn:
            conn.execute("UPDATE assets SET content=? WHERE id=?", (b"bad", options["samples"][1]["asset"]))
        with self.assertRaisesRegex(ValueError, "校验"):
            self.run_case(request)

    def test_unknown_cannot_control_fit(self):
        request = prepare(self.db, CASES[0])
        request["options"]["samples"][-1]["concentration"] = 7
        with self.assertRaises(ValueError):
            self.run_case(request)
        self.assertEqual(self.db.overview(request["project"])["results"], [])
