"""Real project imports and export paths with anonymous, synthetic evidence."""
import csv
import json
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from server import routes_desktop as routes
from workbench import publication, tutorial
from workbench.store import Projects


CASES = json.loads(Path(__file__).with_name("gem_band_cases.json").read_bytes())
DEFAULT = dict(kind="raman", lo=460, hi=468, polarity="positive", name="R1")


class BandReport(TestCase):
    def setUp(self):
        folder = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(folder.cleanup)
        self.db = Projects(Path(folder.name)/"test.sqlite3")
        self.project = self.db.create("P")["id"]
        self.seq = 0
        api = patch.object(routes, "store", return_value=self.db)
        api.start()
        self.addCleanup(api.stop)

    def add(self, y, level, kind="raman", reverse=False, mapping=None, axis="x", **conditions):
        self.seq += 1
        lines = [f"{460+i},{v},1" for i,v in enumerate(y)]
        if reverse:
            lines.reverse()
        content = (f"{axis},Y,Z\n"+"\n".join(lines)+"\n").encode()
        conditions = dict(dict(point="P", treatment=level, direction="parallel",
                               instrument="test", intensity_unit="raw", path_mm=1, laser_nm=532),
                          **conditions)
        obj = self.db.import_file(self.project, f"{self.seq}.csv", kind, content,
                                  mapping=mapping, conditions=conditions)
        return dict(id=obj["id"])

    def request(self, items, **options):
        opts = dict(dict(items=items, windows=[DEFAULT], mode="treatment",
                         bands_confirmed=True), **options)
        return dict(project=self.project, asset=items[0]["id"], operation="gem_report", options=opts)

    def run_report(self, items, **options):
        return routes.project_analyze(self.request(items, **options))["data"]

    def test_paired_lesson_keeps_unrecorded_instrument_blank(self):
        tutorial.paired(self.db, self.project)
        assets = self.db.overview(self.project)["assets"]
        items = [dict(id=asset["id"]) for asset in assets]
        result = self.run_report(items, windows=[dict(DEFAULT, lo=458, hi=470)])
        self.assertEqual([v["极值位置"] for v in result["bands"]], [464, 464])
        self.assertEqual([v["半高宽"] for v in result["bands"]], [6, 6])
        self.assertEqual([v["全窗面积"] for v in result["bands"]], [36, 72])
        self.assertIsNone(result["band_shifts"][0]["位置 B − A"])
        self.assertIn("仪器", result["band_shifts"][0]["复核"])

    def test_synthetic_linear_peak_valley_pairs(self):
        self.assertEqual("".join(c["id"] for c in CASES), "abcdefgh")
        for case in CASES:
            with self.subTest(case=case["id"]):
                items = [self.add(case["a"], "A"), self.add(case["b"], "B", reverse=True)]
                data = self.run_report(items, windows=[dict(DEFAULT, polarity=case["polarity"])])
                bands = data["bands"]
                self.assertEqual([row["全窗面积"] for row in bands], [case["area_a"], case["area_b"]])
                self.assertEqual(data["band_shifts"][0]["位置 B − A"], case["shift"])
                for row in bands:
                    self.assertEqual(row["实测点数"], 9)
                    self.assertGreater(row["半高宽"], 0)
                if not case["shift"]:
                    self.assertIn("最大采样间距", data["band_shifts"][0]["复核"])

    def test_three_techniques_reverse_order_replay_and_export(self):
        a, b = CASES[0]["a"], CASES[0]["b"]
        items = [self.add(b,"after"), self.add(a,"before","ir"), self.add(a,"before"),
                 self.add(b,"after","ir"), self.add(b,"after","uvvis"), self.add(a,"before","uvvis")]
        body = self.request(items, windows=[dict(DEFAULT, kind=k) for k in ("raman", "ir", "uvvis")])
        preview = routes.gem_report_preview(body)
        self.assertFalse(self.db.overview(self.project)["results"])
        self.assertNotIn("gem_report", preview["data"])
        saved = routes.project_analyze({**body, "options":preview["params"]})
        data = saved["data"]
        self.assertEqual(preview["data"]["bands"], data["bands"])
        self.assertEqual(len(saved["params"]["provenance"]["inputs"]), 6)
        shifts = data["band_shifts"]
        self.assertEqual([r["位置 B − A"] for r in shifts], [-1]*3)
        self.assertEqual([r["横轴单位"] for r in shifts], ["cm⁻¹", "cm⁻¹", "nm"])
        self.assertEqual([r["A 编号"] for r in shifts], [1,4,5])
        self.assertEqual([r["B 编号"] for r in shifts], [3,2,6])
        self.assertIn("A=after / B=before", data["summary"])
        replay = routes.project_analyze({**body, "parent": saved["id"], "options": {}})
        self.assertEqual(replay["data"], data)
        with ZipFile(BytesIO(publication.build(saved, "test", {"mono":True}))) as z:
            self.assertIn("同技术配对位移", z.read("report.html").decode())
            for name, count in (("gem-bands.csv",6),("gem-band_shifts.csv",3),("gem-trace-05.csv",9)):
                self.assertEqual(len(list(csv.DictReader(StringIO(z.read(name).decode("utf-8-sig"))))), count)

    def test_no_shift_without_matching_conditions_or_confirmation(self):
        a = self.add(CASES[0]["a"],"A")
        b = self.add(CASES[0]["b"],"B")
        for condition in (dict(instrument=None), dict(laser_nm=633), dict(intensity_unit="percent"),
                          dict(temperature_c=10), dict(power_mw=3), dict(polarization="V")):
            with self.subTest(condition=condition):
                other = self.add(CASES[0]["b"],"B",**condition)
                data = self.run_report([a,other])
                self.assertIsNone(data["band_shifts"][0]["位置 B − A"])
                self.assertEqual(len(data["bands"]),2)
        for selection,confirmed in [([a,b],False),([a,b,self.add(CASES[0]["b"],"B")],True),
                                     ([a,self.add(CASES[0]["b"],"B","uvvis")],True)]:
            data = self.run_report(selection, bands_confirmed=confirmed)
            self.assertIsNone(data["band_shifts"][0]["位置 B − A"])
            self.assertTrue(data["band_shifts"][0]["复核"])
        data = self.run_report([a,b], mode="overview", bands_confirmed=False)
        self.assertFalse(data["band_shifts"])
        items = [self.add(CASES[0]["a"],"A","ir"),self.add(CASES[0]["b"],"B","ir",path_mm=2)]
        out = self.run_report(items, windows=[dict(DEFAULT,kind="ir")])
        self.assertEqual(out["band_shifts"][0]["复核"], "光程不同")

    def test_interpolated_masked_and_ambiguous_peaks(self):
        a = self.add(CASES[0]["a"],"A")
        for policy in ("interpolate","mask"):
            b = self.add([1,1,1,4,"",4,1,1,1],"B",mapping={"missing_policy":policy})
            data = self.run_report([a,b])
            self.assertIsNone(data["bands"][1]["全窗面积"])
            self.assertIn("补值", data["band_shifts"][0]["复核"])
        for y in ([1]*9, [0,1,3,3,1,1,1,1,0], [0,1,5,1,0,1,4,1,0]):
            data = self.run_report([a,self.add(y,"B")])
            self.assertIsNone(data["band_shifts"][0]["位置 B − A"])
            self.assertTrue(data["band_shifts"][0]["复核"])

    def test_bad_options_and_old_export(self):
        a = self.add(CASES[0]["a"],"A")
        b = self.add(CASES[0]["b"],"B")
        for windows in [[DEFAULT]*10,[DEFAULT,DEFAULT],[dict(DEFAULT,lo=459)],[dict(DEFAULT,lo=467)],
                        [dict(DEFAULT,polarity="abs")],[dict(DEFAULT,kind="ir")],[dict(DEFAULT,lo=True)],
                        [dict(DEFAULT,name="")],[dict(DEFAULT,baseline="none")]]:
            with self.assertRaises(ValueError):
                self.run_report([a,b],windows=windows)
        with self.assertRaises(ValueError):
            self.run_report([a,b],mode="overview")
        with self.assertRaisesRegex(ValueError,"横轴单位"):
            self.run_report([a,self.add(CASES[0]["b"],"B",axis="um")])
        legacy = routes.project_analyze(self.request([a,b],windows=[],bands_confirmed=False))
        self.assertNotIn("windows", legacy["params"])
        self.assertNotIn("bands", legacy["data"])
        with ZipFile(BytesIO(publication.build(legacy, "legacy", {}))) as z:
            self.assertNotIn("gem-bands.csv",z.namelist())

    def test_large_raw_trace_not_thinned_for_measurement(self):
        text = ("x,y\n"+"".join(f"{i},{100 if i==464 else 0}\n" for i in range(150008,0,-1))).encode()
        item = self.db.import_file(self.project,"large.csv","raman",text)
        other = self.add(CASES[0]["a"],"A")
        data = self.run_report([dict(id=item["id"]), other], mode="overview", bands_confirmed=False)
        self.assertEqual(len(data["gem_report"]["traces"][0]["x"]),150008)
        self.assertEqual(data["bands"][0]["极值位置"],464)
        self.assertEqual(data["bands"][0]["全窗面积"],100)
