"""XRD display metadata does not change unannotated method records."""
import hashlib
import json
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase

from test_crystal_views import cif
from workbench import comparison, xrd_phases
from workbench.store import Projects, pack


class DiffractionDisplayTests(TestCase):
    def test_radiation_is_optional_and_not_inferred(self):
        profile = dict(name="synthetic", wavelength=1.5406, zero=0., fwhm=.12, eta=.5)
        before = pack(profile)
        for extra in ({}, {"radiation": None}, {"radiation": ""}):
            after = pack(xrd_phases.instrument({**profile, **extra}))
            self.assertEqual(before, after)
        self.assertEqual(xrd_phases.instrument(dict(profile, radiation=" Cu Kα "))["radiation"], "Cu Kα")
        for invalid in (["Cu"], 42, "Cu\nK", "a"*61):
            with self.assertRaises(ValueError):
                xrd_phases.instrument(dict(profile, radiation=invalid))

    def test_catalog_distinguishes_same_names_and_keeps_raw_files(self):
        with TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            store = Projects(Path(tmp) / "workspace.sqlite3")
            expected = {}
            for a in (4, 6):
                p = store.create(f"sample {a}")["id"]
                raw = cif(a)
                source = store.import_file(p, "same.cif", "structure", raw)
                expected[source["id"]] = (p, a, hashlib.sha256(raw).hexdigest())
            xrd = b"2theta,I\n" + b"".join(f"{i},{1+i}\n".encode() for i in range(5, 50))
            measured = store.import_file(p, "measured.csv", "xrd", xrd)
            items = comparison.catalog(store)["items"]
            for asset, (sample, length, digest) in expected.items():
                row, = [r for r in items if r["id"] == asset]
                self.assertEqual((row["name"], row["project"], row["cell"][0], row["sha256"]),
                                 ("same.cif", sample, length, digest))
                self.assertEqual(row["space_group"], "P 1")
                self.assertEqual(hashlib.sha256(store.asset(sample, asset)["content"]).hexdigest(), digest)
            row, = [r for r in items if r["id"] == measured["id"]]
            self.assertEqual(row["points"], 45)
            self.assertEqual(row["range"], [5, 49])
            self.assertNotIn("content", json.dumps(row))
