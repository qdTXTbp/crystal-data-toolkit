"""Optical measurement boundaries across direct, archived, and derived inputs."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from server import routes_desktop as routes
from test_workflows import node, spec
from workbench import analysis, archive, batches, large_spectrum, optical_units
from workbench.store import Projects

CIE = dict(unit="percent", range="full", illuminant="D65", observer="2")
CONFIRMED = dict(CIE, path_mm=1, confirmed=True)


class OpticalUnits(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = Projects(self.root/"test.db")
        self.p = self.db.create("optical")["id"]
        for mock in (patch.object(routes, "store", side_effect=lambda: self.db),
                     patch.object(routes.settings, "data_root", return_value=self.root)):
            mock.start()
            self.addCleanup(mock.stop)

    def source(self, project, **kwargs):
        raw = ("nm,R (%),%T\n" + "".join(f"{x},{20+(x-300)/10},{70-(x-300)/10}\n"
                                         for x in range(300, 901))).encode()
        return self.db.import_file(project, "optics.csv", "uvvis", raw, **kwargs)["id"]

    def check_pair(self, asset, good, bad):
        for op, opts in (("absorption", dict(unit="percent")), ("colorimetry", CONFIRMED)):
            with self.subTest(op=op):
                with self.assertRaisesRegex(ValueError, "反射"):
                    self.db.calculate(self.p, asset, op, dict(opts, channel=bad))
                result = self.db.calculate(self.p, asset, op, dict(opts, channel=good))
                self.assertEqual(result["params"]["channel"], good)
        with self.assertRaisesRegex(ValueError, "反射"):
            routes.colorimetry_preview(dict(project=self.p, asset=asset, options=dict(CONFIRMED, channel=bad)))

    def test_declared_signal_variants(self):
        cases = json.loads(Path(__file__).with_name("optical_signals.json").read_text("utf8"))
        self.assertEqual(len(cases), 18)
        optical_units.check_signal("R", "%T", "percent")
        with self.assertRaisesRegex(ValueError, "反射"):
            optical_units.check_signal("Y", "R", "percent")
        for header, declared, unit, allowed in cases:
            with self.subTest(header=header, declared=declared, unit=unit):
                if allowed:
                    optical_units.check_signal(header, declared, unit)
                else:
                    with self.assertRaises(ValueError):
                        optical_units.check_signal(header, declared, unit)

    def test_instrument_types_are_not_transmission_or_absorbance(self):
        for signal in ("EMISSION", "FLUORESCENCE", "KUBELKA-MUNK", "CD", "HT VOLTAGE",
                       "LOG(1/R)", "INTERFEROGRAM", "SINGLE BEAM"):
            for unit in ("percent", "absorbance"):
                with self.subTest(signal=signal, unit=unit), self.assertRaises(ValueError):
                    optical_units.check_signal("Channel", signal, unit)

    def test_separate_channels_and_batch(self):
        a = self.source(self.p)
        self.check_pair(a, 1, 0)
        meta = json.loads(self.db.asset(self.p, a)["metadata"])
        template = dict(kind="uvvis", axis=meta["axis"], unit=None, channels=meta["channels"],
                        operation="absorption", mapping=analysis.effective_mapping(meta),
                        options=dict(channel=0, unit="percent"))
        self.assertIn("反射", batches.mismatch(template, "uvvis", meta))
        template["options"]["channel"] = 1
        self.assertFalse(batches.mismatch(template, "uvvis", meta))

    def test_safe_headings_do_not_erase_original_units(self):
        with patch.object(analysis, "MAX_POINTS", 500):
            a = self.source(self.p)
            sha = self.db.asset(self.p, a)["sha256"]
            derived = large_spectrum.handle(self.db, self.root, dict(
                project=self.p, asset=a, action="derive", lo=360, hi=830,
                sha256=sha, channel=1, compare=[0]))["asset"]
            item = self.db.asset(self.p, derived)
            self.assertIn(b"Intensity_CH2,Intensity_CH1", item["content"])
            self.check_pair(derived, 0, 1)
            origin = json.loads(item["metadata"])["derivation"]
            changed = item["content"].replace(b"64.0,", b"63.9,", 1)
            self.assertNotEqual(changed, item["content"])
            altered = self.db.import_file(self.p, "tamper.csv", "uvvis", changed, derivation=origin)["id"]
            with self.assertRaisesRegex(ValueError, "不一致"):
                self.db.calculate(self.p, altered, "absorption", dict(unit="percent"))

    def test_unverified_transforms_do_not_create_measurements(self):
        a = self.source(self.p, derivation=dict(method="plugin"))
        for op, opts in (("absorption", dict(unit="percent")), ("colorimetry", CONFIRMED)):
            with self.assertRaisesRegex(ValueError, "派生"):
                self.db.calculate(self.p, a, op, dict(opts, channel=1))

    def test_historical_absorbance_can_be_read_but_not_reused(self):
        a = self.source(self.p)
        with patch.object(optical_units, "check_signal"):
            legacy = self.db.calculate(self.p, a, "absorption", dict(unit="percent"))
        self.assertEqual(self.db.result(self.p, legacy["id"])["data"], legacy["data"])
        with self.assertRaisesRegex(ValueError, "反射"):
            self.db.calculate(self.p, a, "absorption_bands", dict(auto=True), legacy["id"])

    def test_restore_legacy_group_with_pending_reflectance_review(self):
        q = self.db.create("second")["id"]
        items = [dict(project=p, asset=self.source(p)) for p in (self.p, q)]
        flow = routes.workflows(dict(action="save", project=self.p, title="legacy",
                                     spec=spec("uvvis", node("colorimetry", **CIE))))
        with patch.object(optical_units, "check_signal"):
            group = routes.workflow_groups(dict(action="start", template=flow["id"], items=items, **items[0]))
            key = dict(project=self.p, group=group["id"])
            row = group["items"][0]
            for _ in range(2):
                row = routes.workflow_groups(dict(key, action="step", run=row["run"], revision=row["revision"]))
            review = row["color_review"]
        backup = Path(archive.backup(self.db, self.root)["path"])
        self.db = Projects(Path(archive.restore(backup, self.root)["path"])/"项目"/"projects.sqlite3")
        restored = routes.workflow_groups(dict(key, action="status"))["items"][0]
        self.assertEqual(restored["color_review"], review)
        failed = routes.workflow_groups(dict(key, action="step", run=row["run"], revision=row["revision"],
            color_confirmation=dict(confirmed=True, token=review["token"], path_mm=1)))
        self.assertEqual(failed["status"], "failed")
        self.assertIn("反射", str(failed))
        self.assertEqual(self.db.overview(self.p)["results"], [])
