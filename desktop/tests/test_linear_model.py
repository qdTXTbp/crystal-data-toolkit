"""Locked external-standard predictions. All inputs are synthetic teaching spectra."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from workbench import calibration_drift, linear_model, quantitation, quantitation_lab
from workbench.store import Projects, pack

FIXTURES = Path(__file__).resolve().parents[1] / "docs" / "示例工程" / "外标复用"


class SavedLine(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(tmp.cleanup)
        self.store = Projects(Path(tmp.name) / "research.sqlite3")
        self.project = self.store.create("合成教学")["id"]
        primary = quantitation_lab.create(self.store, self.project)
        ids = quantitation_lab.sources(self.store, self.project)
        self.samples = []
        for key, role, x in zip(ids, ("blank", "standard", "standard", "standard", "qc", "unknown"),
                                (None, 1, 3, 6, 4, None), strict=True):
            item = dict(role=role, asset=key)
            if x is not None:
                item["concentration"] = x
            self.samples.append(item)
        self.method = dict(analyte="X", unit="mg/L", signal="counts", channel=0,
                           lo=460, hi=468, feature="height", baseline="linear", tolerance_pct=10,
                           confirmed=True)
        self.model = self.store.calculate(self.project, primary, "quantitation",
                                          dict(self.method, samples=self.samples))
        self.key = ids[1]
        self.anchor = self.store.asset(self.project, self.key)
        self.files = {}
        for path in FIXTURES.glob("*.csv"):
            self.files[path.stem] = self.store.import_file(
                self.project, path.name, "raman", path.read_bytes(),
                conditions=dict(laser_nm=532, integration_s=1, instrument="合成教学",
                                intensity_unit="counts", power_mw=1))["id"]

    def options(self, qc="qc_A", unknown="u_A", source=None):
        selected = deepcopy(self.samples[:4][::-1])
        if qc:
            selected.append(dict(asset=self.files[qc], role="qc", concentration=4))
        if unknown:
            selected.append(dict(asset=self.files[unknown], role="unknown"))
        return dict(self.method, samples=selected, source_result=(source or self.model)["id"])

    def preview(self, opts):
        params, data, inputs = quantitation.calculate(self.store, self.anchor, opts)
        return quantitation.review_digest(self.anchor, params, data, inputs)

    def save(self, opts, token=None):
        return self.store.calculate(self.project, self.key, "quantitation", opts,
                                    review_sha256=token or self.preview(opts))

    def test_frozen_coefficients_new_primary_and_multiple_batches(self):
        with patch.object(quantitation.speclib, "linear_calibration", side_effect=AssertionError("refit")):
            a = self.save(self.options())
            b = self.save(self.options("qc_B", "u_B", a))
            c = self.save(self.options("qc_edge", "u_high", b))
        self.assertEqual(a["asset"], self.key)
        self.assertEqual(a["data"]["metrics"], self.model["data"]["metrics"])
        self.assertAlmostEqual(a["data"]["rows"][-2]["recovery_pct"], 105)
        self.assertAlmostEqual(a["data"]["rows"][-1]["predicted"], 2.5)
        self.assertEqual(b["data"]["quantitation"]["qc_status"], "fail")
        self.assertIsNone(b["data"]["rows"][-1]["predicted"])
        self.assertEqual(c["data"]["quantitation"]["qc_status"], "pass")
        self.assertIn("不外推", c["data"]["rows"][-1]["status"])
        self.assertIsNone(c["data"]["rows"][-1]["predicted"])
        self.assertEqual(c["data"]["quantitation"]["source"]["origin"], self.model["id"])
        self.assertEqual(c["data"]["quantitation"]["source"]["result"], b["id"])
        linear_model.verify_source(self.store, c)
        self.assertEqual(len(calibration_drift.history(self.store, self.project, c["id"])["rows"]), 4)

    def test_refitting_original_batch_is_allowed_but_not_adding_new_unknowns_to_its_qc(self):
        original = dict(self.method, samples=self.samples)
        self.assertEqual(self.save(original)["data"]["rows"], self.model["data"]["rows"])
        selected = self.samples[:-1] + [dict(asset=self.files["u_A"], role="unknown")]
        with self.assertRaisesRegex(ValueError, "质控"):
            self.preview(dict(self.method, samples=selected))

    def test_qc_cannot_cross_branches_or_change_role(self):
        opts = self.options()
        old_preview = self.preview(opts)
        self.save(opts)
        with self.assertRaises(ValueError):
            self.save(opts, old_preview)
        with self.assertRaises(ValueError):
            self.preview(self.options(None, "qc_A"))
        with self.assertRaises(ValueError):
            self.preview(self.options("u_A", "u_B"))
        missing = self.save(self.options(None, "u_A"))
        self.assertEqual(missing["data"]["quantitation"]["qc_status"], "missing")
        self.assertIsNone(missing["data"]["rows"][-1]["predicted"])

    def test_source_and_review_are_pinned(self):
        opts = self.options()
        with self.assertRaises(ValueError):
            self.store.calculate(self.project, self.key, "quantitation", opts)
        with self.assertRaises(ValueError):
            self.save(self.options("qc_B"), self.preview(opts))
        with self.assertRaises(ValueError):
            self.preview(dict(opts, tolerance_pct=25))
        with self.assertRaises(ValueError):
            self.preview(dict(opts, samples=[s for s in opts["samples"] if s["role"] != "blank"]))
        opts["samples"][0]["concentration"] += 0.2
        with self.assertRaises(ValueError):
            self.preview(opts)
        self.assertEqual(len(self.store.overview(self.project)["results"]), 1)

    def test_recover_old_moments_and_detect_changed_ancestor(self):
        prior = self.model
        q = prior["data"]["quantitation"]
        stats = q.pop("inverse_stats")
        def replace():
            text = pack(prior["data"])
            prior["params"]["provenance"]["output_sha256"] = sha256(text.encode()).hexdigest()
            with self.store.connect() as db:
                db.execute("UPDATE results SET data=?,params=? WHERE id=?",
                           (text, pack(prior["params"]), prior["id"]))
        replace()
        saved = self.save(self.options())
        self.assertEqual(saved["data"]["quantitation"]["inverse_stats"], stats)
        prior["data"]["metrics"]["slope"] += 1
        replace()
        with self.assertRaises(ValueError):
            linear_model.verify_source(self.store, saved)
