"""Same-project workflow groups reuse a frozen calibration once per reviewed batch."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from workbench import pls_model, quantitation, quantitation_lab, workflow_groups, workflows
from workbench.store import Projects


FIXTURES = Path(__file__).resolve().parents[1] / "docs" / "示例工程" / "外标复用"
CONDITIONS = dict(laser_nm=532, integration_s=1, instrument="合成教学", intensity_unit="counts", power_mw=1)


class WorkflowQuantitation(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.store = Projects(Path(tmp.name) / "groups.sqlite")
        self.project = self.store.create("定量教学")["id"]
        nodes = [{"op": "quality", "from": "source", "options": {}},
                 {"op": "peaks", "from": "quality", "options": {"distance": 1}}]
        self.flow = workflows.handle(self.store, dict(action="save", title="实测拉曼",
            spec=dict(schema=1, kind="raman", channel=0, nodes=nodes)))
        self.common = dict(analyte="X", unit="mg/L", signal="counts", channel=0, lo=460, hi=468,
                           tolerance_pct=10, confirmed=True)

    def add(self, name, raw):
        return self.store.import_file(self.project, name, "raman", raw, conditions=CONDITIONS)["id"]

    def linear(self, *names):
        # The archived model is anchored to a previous unknown, not a training item.
        old_unknown = quantitation_lab.create(self.store, self.project)
        source_ids = quantitation_lab.sources(self.store, self.project)
        training = []
        for key, role, ref in zip(source_ids, ("blank", "standard", "standard", "standard", "qc", "unknown"),
                                  (None, 1, 3, 6, 4, None), strict=True):
            sample = dict(asset=key, role=role)
            if ref is not None:
                sample["concentration"] = ref
            training.append(sample)
        model = self.store.calculate(self.project, old_unknown, "quantitation",
            dict(self.common, feature="height", baseline="linear", samples=training))
        selected = []
        for name in names:
            file = FIXTURES / (name + ".csv")
            key = self.add(file.name, file.read_bytes())
            selected.append(dict(asset=key, role="qc", concentration=4) if name.startswith("qc_")
                            else dict(asset=key, role="unknown"))
        return model, selected

    def act(self, action, group, **options):
        return workflow_groups.handle(self.store, dict(action=action, project=self.project,
                                                        group=group["id"], **options))

    def begin(self, samples, *, finish=True):
        items = [dict(project=self.project, asset=s["asset"]) for s in samples]
        group = workflow_groups.handle(self.store, dict(action="start", project=self.project,
            template=self.flow["id"], asset=items[0]["asset"], items=items))
        if not finish:
            return group
        for row in group["items"]:
            for _ in range(3):  # Quality, optional review, peak detection
                if row["status"] == "done":
                    break
                self.assertIn(row["status"], ("pending", "review"), row.get("error"))
                action = "review" if row["status"] == "review" else "step"
                row = self.act(action, group, run=row["run"], revision=row["revision"])
            self.assertEqual(row["status"], "done", row.get("error"))
        return self.act("status", group)

    def preview(self, group, model, samples):
        return self.act("quant_preview", group, source_result=model["id"], confirmed=True, samples=samples)

    def save(self, group, model, samples, token):
        return self.act("quant_save", group, source_result=model["id"], confirmed=True,
                        samples=samples, review_sha256=token)

    def test_one_control_for_multiple_unknowns_and_no_refit(self):
        model, samples = self.linear("qc_A", "u_A", "u_high")
        group = self.begin(samples)
        catalog = self.act("quant_catalog", group)
        self.assertIn(model["id"], [record["id"] for record in catalog["models"]])
        self.assertEqual(catalog["saved"], [])
        with patch.object(quantitation.speclib, "linear_calibration", side_effect=AssertionError("refit")):
            preview = self.preview(group, model, samples)
            self.assertEqual(self.act("quant_catalog", group)["saved"], [])
            saved = self.save(group, model, samples, preview["review_sha256"])
        self.assertEqual(preview["rows"], saved["rows"])
        self.assertEqual(saved["qc_status"], "pass")
        self.assertEqual(saved["model_sha256"], model["data"]["quantitation"]["model_sha256"])
        rows = {r["name"]: r for r in saved["rows"]}
        self.assertEqual(set(rows), {"qc_A.csv", "u_A.csv", "u_high.csv"})
        self.assertAlmostEqual(rows["qc_A.csv"]["recovery_pct"], 105)
        self.assertAlmostEqual(rows["u_A.csv"]["predicted"], 2.5)
        self.assertIsNone(rows["u_high.csv"]["predicted"])
        result = self.store.result(self.project, saved["id"])
        params = result["params"]
        self.assertEqual(params["source_result"], model["id"])
        self.assertNotIn(model["asset"], {s["asset"] for s in params["samples"]})
        self.assertEqual(sum(s["role"] in ("standard", "blank") for s in params["samples"]), 4)
        trace = params["provenance"]["quant_group"]
        self.assertEqual(trace["group"], group["id"])
        self.assertEqual(trace["template"], self.flow["id"])
        self.assertEqual([m["results"] for m in trace["members"]], [i["results"] for i in group["items"]])
        self.assertEqual([r["id"] for r in self.act("quant_catalog", group)["saved"]], [saved["id"]])
        with self.assertRaises(ValueError):
            self.save(group, model, samples, preview["review_sha256"])
        # The previous batch's control scan cannot be recounted in a new group.
        again = self.begin(samples[:2])
        with self.assertRaises(ValueError):
            self.preview(again, model, samples[:2])

    def test_one_failed_control_blocks_every_unknown(self):
        model, samples = self.linear("qc_A", "qc_B", "u_A", "u_B")
        group = self.begin(samples)
        preview = self.preview(group, model, samples)
        saved = self.save(group, model, samples, preview["review_sha256"])
        self.assertEqual(saved["qc_status"], "fail")
        self.assertEqual([r["predicted"] for r in saved["rows"] if r["role"] == "unknown"], [None, None])
        self.assertTrue(saved["warnings"])

    def test_completed_membership_and_independent_roles_are_required(self):
        model, samples = self.linear("qc_A", "u_A", "u_B")
        unfinished = self.begin(samples, finish=False)
        with self.assertRaises(ValueError):
            self.preview(unfinished, model, samples)
        group = self.begin(samples)
        for bad in (samples[:-1], [samples[0], samples[0], samples[1]],
                    [dict(asset=s["asset"], role="unknown") for s in samples],
                    [dict(asset=s["asset"], role="qc", concentration=4) for s in samples],
                    [samples[0], samples[1], dict(asset=model["asset"], role="unknown")]):
            with self.subTest(samples=bad), self.assertRaises(ValueError):
                self.preview(group, model, bad)

    def test_preview_cannot_be_replayed_after_control_or_run_changes(self):
        model, samples = self.linear("qc_A", "u_A")
        group = self.begin(samples)
        token = self.preview(group, model, samples)["review_sha256"]
        with self.assertRaises(ValueError):
            self.save(group, model, [dict(samples[0], concentration=3), samples[1]], token)
        with self.assertRaises(ValueError):
            self.save(group, model, samples, "0" * 64)
        with self.store.connect() as db:
            db.execute("UPDATE workflow_runs SET revision=revision+1 WHERE id=?", (group["items"][0]["run"],))
        with self.assertRaises(ValueError):
            self.save(group, model, samples, token)
        with self.store.connect() as db:
            count = db.execute("SELECT count(*) FROM results WHERE project=? AND operation='quantitation'",
                               (self.project,)).fetchone()[0]
        self.assertEqual(count, 1)

    def test_pls_preserves_external_test_groups_and_locked_coefficients(self):
        # The synthetic profile varies linearly in a single independent component.
        def sample(group, role, level):
            raw = ["Raman shift (cm-1),counts"]
            for i in range(9):
                raw.append(f"{460+i},{10+i/2+level*(5-abs(i-4))}")
            key = self.add(group+".csv", "\n".join(raw).encode())
            row = dict(asset=key, group=group, role=role)
            if role != "unknown":
                row["concentration"] = level
            return row

        retained = [sample(f"S{x}", "standard", x) for x in (1, 3, 5, 7)]
        retained.extend(sample(f"T{x}", "test", x) for x in (2, 4))
        model = self.store.calculate(self.project, retained[0]["asset"], "pls",
            dict(self.common, scale=False, transform="none", points=9, components=1, folds=2,
                 max_rmsep=0.1, samples=retained))
        samples = [sample("Q", "qc", 6), sample("U", "unknown", 3.5)]
        group = self.begin(samples)
        with self.assertRaises(ValueError):
            self.preview(group, model, [dict(samples[0], group="T2"), samples[1]])
        with patch.object(pls_model, "train", side_effect=AssertionError("refit")):
            preview = self.preview(group, model, samples)
            saved = self.save(group, model, samples, preview["review_sha256"])
        self.assertEqual(saved["operation"], "pls")
        self.assertEqual(saved["qc_status"], "pass")
        self.assertEqual(len(saved["rows"]), 2)
        self.assertAlmostEqual(next(r["predicted"] for r in saved["rows"] if r["role"] == "unknown"), 3.5)
        result = self.store.result(self.project, saved["id"])
        self.assertEqual(result["data"]["pls"]["model"], model["data"]["pls"]["model"])
        self.assertEqual(result["data"]["pls"]["test_status"], "pass")
        self.assertEqual([s for s in result["params"]["samples"] if s["role"] == "test"], retained[-2:])
