"""Local reconstruction from archived public parameters and synthetic Raman spectra."""
from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from workbench import instrument_methods, linear_model, method_reconstruction, quantitation, quantitation_lab
from workbench.store import Projects, pack

FIXTURES = Path(__file__).resolve().parents[1] / "docs" / "示例工程" / "外标复用"
LINE = dict(schema="crystal.linear/1", technique="raman", axis="cm-1", analyte="X",
            unit="mg/L", signal="counts", channel=1, lo=460, hi=468, feature="height",
            baseline="linear", tolerance_pct=10, blank="mean", blank_mean=4, low=1,
            high=6, slope=3, intercept=2, max_delta=0.05, equation="response=m*c+b")


class ReconstructedLine(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.db = Projects(self.folder / "study.sqlite3")
        self.project = self.db.create("重建外标练习")["id"]
        quantitation_lab.create(self.db, self.project)
        ids = quantitation_lab.sources(self.db, self.project)
        self.anchor = self.db.asset(self.project, ids[1])
        self.samples = []
        for key, role, value in zip(ids, ("blank", "standard", "standard", "standard", "qc", "unknown"),
                                    (None, 1, 3, 6, 4, None), strict=True):
            item = dict(asset=key, role=role)
            if value is not None:
                item["concentration"] = value
            self.samples.append(item)
        self.opts = dict(analyte="X", unit="mg/L", signal="counts", channel=0, lo=460, hi=468,
                         feature="height", baseline="linear", tolerance_pct=10, confirmed=True,
                         samples=self.samples)

    def archive(self, suffix=".csv", **changes):
        fields = dict(LINE, **changes)
        rows = [f"linear,{key},{value}" for key, value in fields.items() if value is not None]
        path = self.folder / ("reference" + suffix)
        path.write_text("section,parameter,value\n" + "\n".join(rows), encoding="utf-8")
        args = dict(project=self.project, asset=self.anchor["id"], path=str(path),
                    title="合成参考", vendor="other")
        token = instrument_methods.handle(self.db, args)["review_sha256"]
        result = instrument_methods.handle(self.db, dict(args, save=True, review_sha256=token))
        path.unlink()  # Subsequent reconstruction must use the archived copy.
        return result["id"]

    def recipe(self, key):
        return method_reconstruction.recipe(self.db, dict(project=self.project, result=key))

    def preview(self, opts):
        params, data, inputs = quantitation.calculate(self.db, self.anchor, opts)
        return quantitation.review_digest(self.anchor, params, data, inputs)

    def save(self, opts, token=None):
        return self.db.calculate(self.project, self.anchor["id"], "quantitation", opts,
                                 review_sha256=token or self.preview(opts))

    def reuse(self, result):
        samples = deepcopy(self.samples[:4])
        for filename, role in (("qc_A.csv", "qc"), ("u_A.csv", "unknown")):
            key = self.db.import_file(self.project, filename, "raman", (FIXTURES / filename).read_bytes(),
                                      conditions=dict(laser_nm=532, integration_s=1, instrument="合成教学",
                                                      intensity_unit="counts", power_mw=1))["id"]
            item = dict(asset=key, role=role)
            if role == "qc":
                item["concentration"] = 4
            samples.append(item)
        return dict(self.opts, samples=samples, source_result=result["id"])

    def test_rebuild_then_reuse_with_fresh_control(self):
        key = self.archive()
        recipe = self.recipe(key)
        self.assertEqual(recipe["channel"], 0)
        self.assertEqual(recipe["asset"], self.anchor["id"])
        self.assertEqual(recipe["method_result"], key)
        self.assertEqual(recipe["sha256"], self.db.result(self.project, key)["data"]["method"]["sha256"])
        first = self.save(dict(self.opts, method_result=key))
        proof = first["data"]["quantitation"]["reconstruction"]
        self.assertEqual(proof["method_result"], key)
        self.assertEqual(proof["status"], "pass")
        self.assertAlmostEqual(proof["worst_delta"], 0)
        self.assertAlmostEqual(first["data"]["rows"][-1]["predicted"], 5)
        child = self.save(self.reuse(first))
        self.assertEqual(child["data"]["quantitation"]["reconstruction"], proof)
        self.assertAlmostEqual(child["data"]["rows"][-1]["predicted"], 2.5)
        linear_model.verify_source(self.db, child)

    def test_curve_disagreement_blocks_unknown_and_reuse_even_when_qc_passes(self):
        result = self.save(dict(self.opts, method_result=self.archive(intercept=2.6)))
        q = result["data"]["quantitation"]
        proof = q["reconstruction"]
        self.assertEqual(q["qc_status"], "pass")
        self.assertEqual(proof["status"], "fail")
        self.assertAlmostEqual(proof["delta_low"], -0.2)
        self.assertAlmostEqual(proof["delta_high"], -0.2)
        self.assertAlmostEqual(proof["worst_delta"], 0.2)
        row = result["data"]["rows"][-1]
        self.assertIsNone(row["predicted"])
        self.assertIsNone(row["uncertainty"])
        opts = self.reuse(result)
        with self.assertRaises(ValueError):
            self.preview(opts)

    def test_compare_absolute_response_at_both_ends(self):
        # On the common raw scale y=3x+6. Reference y=3.1x+5.9 agrees only at x=1.
        key = self.archive(slope=3.1, intercept=2.9, blank_mean=3)
        data = self.save(dict(self.opts, method_result=key))["data"]
        proof = data["quantitation"]["reconstruction"]
        self.assertAlmostEqual(proof["delta_low"], 0)
        self.assertAlmostEqual(proof["delta_high"], -0.5 / 3.1)
        self.assertAlmostEqual(proof["worst_delta"], 0.5 / 3.1)
        self.assertEqual(proof["status"], "fail")

    def test_invalid_or_opaque_method_is_not_an_executable_recipe(self):
        for change in (dict(suffix=".xpm"), dict(schema=None), dict(equation="c=m*response+b"),
                       dict(technique="ir"), dict(axis="nm"), dict(channel=0), dict(slope=0),
                       dict(blank="none"), dict(max_delta=-1), dict(intercept="NaN")):
            with self.subTest(change=change):
                key = self.archive(**change)
                with self.assertRaises(ValueError):
                    self.recipe(key)

    def test_parameters_and_preview_are_locked(self):
        opts = dict(self.opts, method_result=self.archive())
        other = dict(opts, method_result=self.archive())
        token = self.preview(opts)
        with self.assertRaises(ValueError):
            self.db.calculate(self.project, self.anchor["id"], "quantitation", opts)
        with self.assertRaises(ValueError):
            self.save(other, token)
        shifted = deepcopy(self.samples)
        shifted[1]["concentration"] = 0.9
        for change in (dict(feature="area"), dict(unit="ppm"), dict(tolerance_pct=20),
                       dict(samples=shifted), dict(samples=self.samples[1:]),
                       dict(samples=[s for s in self.samples if s["role"] != "qc"]),
                       dict(source_result=other["method_result"])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.preview(dict(opts, **change))

    def test_changed_attachment_breaks_model_chain_despite_updated_outer_digest(self):
        key = self.archive()
        first = self.save(dict(self.opts, method_result=key))
        child = self.save(self.reuse(first))
        archived = self.db.result(self.project, key)
        archived["data"]["_instrument_attachment"] = b64encode(b"changed").decode("ascii")
        text = pack(archived["data"])
        archived["params"]["provenance"]["output_sha256"] = sha256(text.encode()).hexdigest()
        with self.db.connect() as conn:
            conn.execute("UPDATE results SET data=?,params=? WHERE id=?",
                         (text, pack(archived["params"]), key))
        with self.assertRaises(ValueError):
            self.recipe(key)
        with self.assertRaises(ValueError):
            linear_model.verify_source(self.db, child)

    def test_quantitative_table_keeps_uncertainty_and_rejects_mixed_analytes(self):
        first = self.save(dict(self.opts, method_result=self.archive()))
        other = self.save(dict(self.opts, analyte="Y"))
        args = dict(mode="bracket", fields=[dict(key="name"),dict(key="predicted")])
        with self.assertRaises(ValueError):
            self.db.calculate(self.project, self.anchor["id"], "paper_table",
                              dict(args, sources=[first["id"],other["id"]]))
        table = self.db.calculate(self.project,self.anchor["id"],"paper_table",
                                  dict(args, sources=[first["id"]]))
        data = table["data"]["paper_table"]
        self.assertEqual(data["combined"]["predicted"],"uncertainty")
        self.assertEqual(data["sources"][0]["calibration"]["analyte"],"X")

    def test_original_calibration_without_method_remains_reusable(self):
        first = self.db.calculate(self.project, self.anchor["id"], "quantitation", self.opts)
        child = self.save(self.reuse(first))
        self.assertNotIn("reconstruction", child["data"]["quantitation"])
        self.assertAlmostEqual(child["data"]["rows"][-1]["predicted"], 2.5)
        linear_model.verify_source(self.db, child)

    def test_matching_curve_cannot_override_failed_control(self):
        samples = deepcopy(self.samples)
        samples[-2]["concentration"] = 3
        result = self.save(dict(self.opts, samples=samples, method_result=self.archive()))
        q = result["data"]["quantitation"]
        self.assertEqual(q["reconstruction"]["status"], "pass")
        self.assertEqual(q["qc_status"], "fail")
        self.assertIsNone(result["data"]["rows"][-1]["predicted"])
