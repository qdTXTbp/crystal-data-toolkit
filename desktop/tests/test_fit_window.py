"""Verify the exact data used to place seeds before any fit is archived."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from server import routes_desktop as routes
from workbench.store import Projects


class SeedWindow(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.db = Projects(Path(tmp.name)/"fit.db")
        self.project = self.db.create("test")["id"]
        mocked = patch.object(routes, "store", return_value=self.db)
        mocked.start()
        self.addCleanup(mocked.stop)
        self.xs = [i for i in range(6001) if i not in (11, 12, 5012)]
        raw = ("x,A,B\n" + "".join(f"{x},{x},{x+3}\n" for x in reversed(self.xs))).encode()
        self.key = self.db.import_file(self.project, "channels.csv", "raman", raw)["id"]

    def query(self, **options):
        return routes.project_fit_source(dict(project=self.project, asset=self.key, **options))

    def test_uneven_window_matches_input_and_solver_limits(self):
        cases = json.loads(Path(__file__).with_name("fit_window_cases.json").read_text("utf8"))
        self.assertEqual(len(cases), 16)
        overview = self.query(channel=1)
        self.assertEqual(overview["samples"], self.xs)
        self.assertLess(len(overview["series"][0]["y"]), len(self.xs))
        for lo, hi, count in cases:
            selected = [x for x in self.xs if lo <= x <= hi]
            with self.subTest(lo=lo, hi=hi):
                ok = 0 <= lo < hi <= 6000 and 10 <= len(selected) <= 5000
                self.assertEqual(count, len(selected) if ok else None)
                if not ok:
                    with self.assertRaises(ValueError):
                        self.query(channel=1, peakWindow=[lo, hi])
                    continue
                result = self.query(channel=1, peakWindow=[lo, hi])
                self.assertEqual(result["channel"], 1)
                self.assertEqual(result["peakWindow"], [lo, hi])
                line, = result["series"]
                self.assertEqual(line["x"], selected)
                self.assertEqual(line["y"], [x+3 for x in selected])
        self.assertEqual(self.db.overview(self.project)["results"], [])

    def test_reject_malformed(self):
        for value in (None, 3, [True, 100], ["1", 100], [2], [0, 12, 13], [0, float("nan")]):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.query(peakWindow=value)

    def test_processed_window_and_integrity(self):
        rec = self.db.calculate(self.project, self.key, "preprocess",
                                dict(channel=1, step=.5, normalize="max", spikes="none"))
        query = dict(processedResult=rec["id"], peakWindow=[10, 21])
        result = self.query(channel=1, **query)
        line, = result["series"]
        rows = [r for r in rec["data"]["rows"] if 10 <= r["x"] <= 21]
        self.assertEqual(line["x"], [r["x"] for r in rows])
        self.assertEqual(line["y"], [r["processed"] for r in rows])
        self.assertEqual(len(line["x"]), 23)
        with self.assertRaisesRegex(ValueError, "通道"):
            self.query(channel=0, **query)
        with self.db.connect() as db:
            db.execute("UPDATE results SET data='{}' WHERE id=?", (rec["id"],))
        with self.assertRaisesRegex(ValueError, "校验"):
            self.query(**query)

    def test_handbook_doublet_exercise(self):
        with patch.object(routes.settings, "data_root", return_value=self.db.path.parent):
            ctx = routes.learning_center(dict(action="start", lesson="fit"))
            project, key = ctx["project"], ctx["asset"]
            line, = routes.project_fit_source(dict(project=project, asset=key, peakWindow=[400, 660]))["series"]
            self.assertEqual(len(line["x"]), 521)
            peaks = [dict(center=x, height=line["y"][line["x"].index(x)]-min(line["y"]),
                          fwhm=(line["x"][-1]-line["x"][0])/10, fixed=False) for x in (464, 608)]
            fit = self.db.calculate(project, key, "fit", dict(lo=400, hi=660, max_peaks=2,
                initial_peaks=peaks, channel=0, shape="gaussian", background="linear"))
            self.assertEqual(fit["data"]["metrics"]["收敛"], "是")
            self.assertTrue(routes.learning_center(dict(action="verify", lesson="fit", result=fit["id"]))["ok"])

    def test_measured_raman_seeds_fit_and_archive_as_new_versions(self):
        path = Path(__file__).parent/"gem_reference"/"Quartz_Raman.dat"
        raw = path.read_bytes()
        self.key = self.db.import_file(self.project, path.name, "raman", raw)["id"]
        line, = self.query(peakWindow=[444, 484])["series"]
        i = line["y"].index(max(line["y"]))
        center = line["x"][i]
        self.assertAlmostEqual(center, 464.08)
        seed = dict(center=center, height=line["y"][i]-min(line["y"]),
                    fwhm=(line["x"][-1]-line["x"][0])/10, fixed=False)
        options = dict(lo=444, hi=484, channel=0, initial_peaks=[seed], shape="split_gaussian",
                       background="linear", max_peaks=1)
        first = self.db.calculate(self.project, self.key, "fit", options)
        self.assertAlmostEqual(first["data"]["rows"][0]["center"], 464, delta=2)
        moved = dict(seed, center=line["x"][i+1])
        second = self.db.calculate(self.project, self.key, "fit", dict(options, initial_peaks=[moved]),
                                   first["id"])
        self.assertEqual(second["params"]["provenance"]["parent"], first["id"])
        self.assertEqual(second["params"]["initial_peaks"], [moved])
        self.assertEqual(self.db.result(self.project, first["id"])["params"]["initial_peaks"], [seed])
        self.assertEqual(self.db.asset(self.project, self.key)["sha256"], sha256(raw).hexdigest())
