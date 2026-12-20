"""A saved PLS1 attachment must be re-established from local spectra and reviewed."""
from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from server import routes_desktop as routes
from workbench import pls_plot, pls_transfer
from workbench.store import Projects


CONDITIONS = dict(laser_nm=532, integration_s=1, instrument="教学拉曼", intensity_unit="counts", power_mw=1)
METHOD = dict(analyte="模拟组分", unit="mg/L", signal="counts", channel=0, lo=460, hi=468,
              tolerance_pct=10, scale=False, transform="none", points=9, components=1,
              folds=2, max_rmsep=0.1)
RETAINED = [("standard", n) for n in (1, 3, 5, 7)] + [("test", n) for n in (2, 4)]


def encode(payload):
    return b64encode(json.dumps(payload, ensure_ascii=False, allow_nan=False).encode()).decode("ascii")


def spectrum(level):
    # Exactly one linearly varying component on a fixed background.
    lines = ["Raman shift (cm-1),counts"]
    lines.extend(f"{460+i},{10+i/2+level*(5-abs(i-4))}" for i in range(9))
    return "\n".join(lines).encode()


class PlsTransfer(TestCase):
    def setUp(self):
        folder = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(folder.cleanup)
        self.db = Projects(Path(folder.name)/"transfer.sqlite")
        mock = patch.object(routes, "store", return_value=self.db)
        mock.start()
        self.addCleanup(mock.stop)
        source = self.db.create("训练项目")["id"]
        samples = [self.add(source, role, n, f"S{n}") for role, n in RETAINED]
        samples.append(self.add(source, "qc", 6, "old-QC"))
        samples.append(self.add(source, "unknown", 3.75, "old-U"))
        self.record = self.db.calculate(source, samples[0]["asset"], "pls",
                                        dict(METHOD, samples=samples, confirmed=True))
        self.payload = pls_plot.attachment(self.record)
        self.transfer = encode(self.payload)
        self.dest = self.db.create("转入项目")["id"]
        # Reverse order and change filenames. Only the contents and conditions match.
        self.local = [self.add(self.dest, role, n, f"S{n}", filename=f"copy-{n}.csv")
                      for role, n in reversed(RETAINED)]
        self.anchor = self.db.asset(self.dest, self.local[-1]["asset"])
        self.qc = self.add(self.dest, "qc", 5.75, "new-QC")
        self.unknown = self.add(self.dest, "unknown", 3.5, "new-U")

    def add(self, project, role, level, group, *, filename=None, conditions=CONDITIONS):
        key = self.db.import_file(project, filename or group+".csv", "raman",
                                  spectrum(level), conditions=conditions)["id"]
        item = dict(asset=key, group=group, role=role)
        if role != "unknown":
            item["concentration"] = level
        return item

    def options(self, transfer=None):
        transfer = self.transfer if transfer is None else transfer
        prepared = pls_transfer.prepare(self.db, self.anchor, transfer)
        opts = deepcopy(prepared["params"])
        opts.update(confirmed=True, transfer=transfer)
        opts["samples"].extend([self.qc, self.unknown])
        return opts

    def preview(self, opts):
        return routes.pls_preview(dict(project=self.dest, asset=self.anchor["id"], options=opts))

    def save(self, opts, digest=None):
        return routes.project_analyze(dict(project=self.dest, asset=self.anchor["id"],
                                           operation="pls", options=opts, review_sha256=digest))

    def test_cross_project_rebuild_only_local_sources_and_fresh_controls(self):
        prepared = pls_transfer.prepare(self.db, self.anchor, self.transfer)
        raw = json.dumps(self.payload, ensure_ascii=False, allow_nan=False).encode()
        self.assertEqual(prepared["sha256"], sha256(raw).hexdigest())
        self.assertEqual(prepared["model_sha256"], self.record["data"]["pls"]["model_sha256"])
        self.assertEqual(prepared["result"], self.record["id"])
        self.assertEqual(prepared["version"], self.record["params"]["provenance"]["version"])
        self.assertCountEqual(prepared["params"]["samples"], self.local)
        opts = self.options()
        preview = self.preview(opts)
        self.assertFalse(self.db.overview(self.dest)["results"])
        saved = self.save(opts, preview["review_sha256"])
        rebuilt = saved["data"]["pls"]
        self.assertEqual(rebuilt["reconstruction"]["sha256"], prepared["sha256"])
        self.assertEqual(rebuilt["model_sha256"], prepared["model_sha256"])
        self.assertEqual((rebuilt["test_status"], rebuilt["qc_status"]), ("pass", "pass"))
        self.assertEqual(saved["data"]["rows"], preview["rows"])
        unknown, = [r for r in saved["data"]["rows"] if r["role"]=="unknown"]
        self.assertAlmostEqual(unknown["predicted"], 3.5)
        ids = {v["id"] for v in saved["params"]["provenance"]["inputs"]}
        self.assertEqual(ids, {s["asset"] for s in self.local + [self.qc, self.unknown]})
        self.assertTrue(ids.isdisjoint({v["id"] for v in self.payload["inputs"]}))

    def test_missing_or_changed_local_test_spectrum_is_not_replaced_by_name(self):
        for change in ("missing", "different spectrum", "different conditions"):
            with self.subTest(change=change):
                target = self.db.create(change)["id"]
                sources = [self.add(target, role, n, f"S{n}") for role, n in RETAINED[:-1]]
                if change == "different spectrum":
                    self.add(target, "test", 4.1, "S4")
                if change == "different conditions":
                    self.add(target, "test", 4, "S4", conditions=dict(CONDITIONS, laser_nm=785))
                anchor = self.db.asset(target, sources[0]["asset"])
                with self.assertRaises(ValueError):
                    pls_transfer.prepare(self.db, anchor, self.transfer)
                self.assertFalse(self.db.overview(target)["results"])

    def test_untrusted_coefficient_or_source_changes_cannot_be_used(self):
        for key in ("coefficient", "training digest", "training concentration", "test reference"):
            altered = deepcopy(self.payload)
            if key == "coefficient":
                # The model digest identifies the calibration inputs, not arbitrary coefficients.
                altered["model"]["coefficients"][0] += .125
            elif key == "training digest":
                altered["model_sha256"] = "a"*64
            elif key == "training concentration":
                altered["samples"][0]["concentration"] = 1.25
            else:
                next(s for s in altered["samples"] if s["role"]=="test")["concentration"] += .5
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.preview(self.options(encode(altered)))
        self.assertFalse(self.db.overview(self.dest)["results"])

    def test_explicit_review_method_lock_and_independent_qc(self):
        opts = self.options()
        old = self.add(self.dest, "qc", 6, "renamed-old-QC")
        retained = opts["samples"][:-2]
        for changes in [dict(confirmed=False), dict(max_rmsep=5), dict(samples=retained+[self.unknown]),
                        dict(samples=retained+[old, self.unknown]),
                        dict(samples=[s for s in opts["samples"] if s["role"]!="test"])]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.preview({**opts, **changes})
        token = self.preview(opts)["review_sha256"]
        for stale in (None, "0"*64):
            with self.subTest(stale=stale), self.assertRaises(ValueError):
                self.save(opts, stale)
        changed = self.add(self.dest, "unknown", 4.5, "changed-U")
        with self.assertRaises(ValueError):
            self.save(dict(opts, samples=retained+[self.qc, changed]), token)
        self.assertFalse(self.db.overview(self.dest)["results"])

    def test_outside_calibration_range_is_not_reported(self):
        opts = self.options()
        opts["samples"].append(self.add(self.dest, "unknown", 9, "high"))
        preview = self.preview(opts)
        self.assertEqual(preview["pls"]["qc_status"], "pass")
        rows = {r["group"]:r for r in preview["rows"]}
        self.assertAlmostEqual(rows["new-U"]["predicted"], 3.5)
        self.assertIsNone(rows["high"]["predicted"])
        self.assertIn("范围", rows["high"]["status"])

    def reuse_request(self, *batch, source=None, anchor=None):
        origin = source or self.record
        fixed = [s for s in origin["params"]["samples"] if s["role"] in ("standard", "test")]
        return dict(project=origin["project"], asset=anchor or origin["asset"], operation="pls",
                    options=dict(METHOD, samples=fixed+list(batch), source_result=origin["id"], confirmed=True))

    def test_reuse_requires_fresh_control_across_versions_and_after_reencoding(self):
        project = self.record["project"]
        old = self.record["params"]["samples"][-2]
        unknown = self.add(project, "unknown", 3.5, "U")
        copied = self.db.import_file(project, "new-label.csv", "raman",
                                     spectrum(6).replace(b"\n", b"\r\n"), conditions=CONDITIONS)
        for qc in (old, dict(old, asset=copied["id"])):
            with self.subTest(asset=qc["asset"]), self.assertRaisesRegex(ValueError, "质控"):
                routes.pls_preview(self.reuse_request(qc, unknown))
        no_control = routes.pls_preview(self.reuse_request(unknown))
        self.assertIsNone(no_control["rows"][-1]["predicted"])
        self.assertEqual(no_control["pls"]["qc_status"], "missing")
        fresh = self.add(project, "qc", 5.5, "new-QC")
        body = self.reuse_request(fresh, unknown)
        preview = routes.pls_preview(body)
        self.assertAlmostEqual(preview["rows"][-1]["predicted"], 3.5)
        self.assertEqual(preview["pls"]["model"], self.record["data"]["pls"]["model"])
        for invalid in ({}, dict(review_sha256="0"*64)):
            with self.assertRaises(ValueError):
                routes.project_analyze(dict(body, **invalid))
        saved = routes.project_analyze(dict(body, parent=self.record["id"], review_sha256=preview["review_sha256"]))
        self.assertEqual(saved["data"]["rows"], preview["rows"])
        for src in (self.record, saved):
            with self.subTest(source=src["id"]), self.assertRaisesRegex(ValueError, "质控"):
                routes.pls_preview(self.reuse_request(fresh, unknown, source=src))
        with self.assertRaisesRegex(ValueError, "用途|实物组"):
            routes.pls_preview(self.reuse_request(dict(unknown, group="renamed")))
        self.assertEqual(len(self.db.overview(project)["results"]), 2)

    def test_fresh_qc_on_model_originally_attached_to_an_old_control(self):
        project = self.record["project"]
        original = self.record["params"]["samples"]
        prior = self.db.calculate(project, original[-2]["asset"], "pls",
                                  dict(METHOD, samples=original, confirmed=True))
        batch = [self.add(project, "qc", 5.25, "second-QC"), self.add(project, "unknown", 3.25, "second-U")]
        body = self.reuse_request(*batch, source=prior, anchor=original[0]["asset"])
        preview = routes.pls_preview(body)
        saved = routes.project_analyze(dict(body, review_sha256=preview["review_sha256"]))
        self.assertEqual(saved["asset"], original[0]["asset"])
        self.assertEqual(saved["data"]["pls"]["source"]["result"], prior["id"])
        self.assertNotIn(prior["asset"], [p["id"] for p in saved["params"]["provenance"]["inputs"]])
        self.assertAlmostEqual(saved["data"]["rows"][-1]["predicted"], 3.25)

    def test_concurrent_reuse_saves_cannot_claim_one_control_twice(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from workbench import pls

        project = self.record["project"]
        body = self.reuse_request(self.add(project, "qc", 5.125, "QC"),
                                  self.add(project, "unknown", 3.125, "U"))
        body["review_sha256"] = routes.pls_preview(body)["review_sha256"]
        calculate = pls.calculate
        barrier = Barrier(2, timeout=15)

        def synchronized(*args, **kwargs):
            out = calculate(*args, **kwargs)
            barrier.wait()
            return out

        def save(_):
            try:
                return routes.project_analyze(body)["id"]
            except ValueError as exc:
                return str(exc)

        with patch.object(pls, "calculate", synchronized), ThreadPoolExecutor(2) as pool:
            outcomes = list(pool.map(save, range(2)))
        self.assertEqual(sum("质控" in x for x in outcomes), 1, outcomes)
        self.assertEqual(len(self.db.overview(project)["results"]), 2)

    def test_refit_preserves_the_original_batch_but_does_not_clear_an_old_qc_for_new_unknowns(self):
        historic = self.record["params"]["samples"]
        same = self.reuse_request(*historic[-2:])
        same["options"].pop("source_result")
        rerun = routes.project_analyze(dict(same, parent=self.record["id"]))
        self.assertEqual(rerun["data"]["rows"], self.record["data"]["rows"])
        fresh = self.add(self.record["project"], "unknown", 3.0625, "new-batch")
        for samples in (historic + [fresh], historic[:-1] + [fresh]):
            changed = dict(same, options=dict(same["options"], samples=samples))
            with self.assertRaisesRegex(ValueError, "质控"):
                routes.pls_preview(changed)
            with self.assertRaisesRegex(ValueError, "质控"):
                routes.project_analyze(dict(changed, parent=self.record["id"]))
        self.assertEqual(len(self.db.overview(self.record["project"])["results"]), 2)

    def test_rebuilt_pls_appears_in_workflow_catalog_and_vendor_comparison(self):
        from workbench import workflow_quantitation

        opts = self.options()
        saved = self.save(opts, self.preview(opts)["review_sha256"])
        with self.db.connect() as db:
            catalog = workflow_quantitation._catalog(db, self.dest, dict(kind="raman", channel=0, members=[1, 2]))
        self.assertEqual([m["id"] for m in catalog], [saved["id"]])
        self.assertEqual(catalog[0]["retained"], len(RETAINED))
        path = self.db.path.parent / "vendor.csv"
        path.write_text("sample,analyte,value,unit,status\nnew-QC.csv,模拟组分,5.75,mg/L,OK\n"
                        "new-U.csv,模拟组分,3.55,mg/L,OK\n", encoding="utf-8")
        args = dict(project=self.dest, result=saved["id"], path=str(path),
                    vendor="bruker", software="synthetic", title="synthetic", absolute=.1, relative_pct=0)
        hint = routes.vendor_comparison(dict(args, action="inspect"))
        preview = routes.vendor_comparison(dict(args, action="preview", sha256=hint["sha256"], mapping=hint["mapping"]))
        self.assertEqual(preview["metrics"]["paired"], 2)
        self.assertEqual(preview["by_role"]["test"]["total"], 2)
        self.assertEqual(preview["by_role"]["test"]["paired"], 0)
        self.assertAlmostEqual(preview["by_role"]["unknown"]["bias"], -.05)

    def test_local_rebuild_cannot_reissue_used_controls(self):
        opts = self.options()
        self.save(opts, self.preview(opts)["review_sha256"])
        with self.assertRaisesRegex(ValueError, "质控"):
            self.preview(opts)
