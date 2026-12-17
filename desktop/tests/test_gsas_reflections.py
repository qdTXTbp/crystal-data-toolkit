"""Synthetic CSV fixtures for the two GSAS-II powder exports, no live GSAS-II."""
import csv
import io
from pathlib import Path
import unittest
from zipfile import ZipFile

from server import routes_desktop as routes
from workbench import gsas_exchange as adapter, publication
if __package__:
    from . import test_gsas_exchange as original
else:
    import test_gsas_exchange as original

CSV = original.CSV
REFL = b'''"Histogram","PWDR synthetic.xye"

"Phase name","phase #"
"Alpha",0
"Beta, B",1

"h","k","l","d-sp","2-theta","F_obs","F_calc","phase","mult","sig","gam","FWHM","Prfo","phase #"
1,0,0,4.41414,20.10000,23.200,28.500,0.00,4,0.03200,0.00400,0.07750,1.0000,0
-1,1,0,4.27731,20.75000,12.100,11.700,10.00,4,0.03200,0.00400,0.07750,1.0000,0
"h","k","l","d-sp","2-theta","F_obs","F_calc","phase","mult","sig","gam","FWHM","Prfo","phase #"
2,1,0,4.18752,21.20000,-0.050,0.000,90.00,4,0.03200,0.00400,0.07750,1.0000,1
2,1,1,3.78262,23.50000,5.100,6.700,10.00,4,0.03200,0.00400,0.07750,1.0000,1
'''


class MultiPhase(unittest.TestCase):
    setUp = original.Exchange.setUp
    table = original.Exchange.table

    def preview(self, **changes):
        return routes.gsas_exchange(dict(self.body, action="preview", options={
            **self.opt, "table": self.table(CSV), "reflections": self.table(REFL), **changes}))

    def test_preview_save_replay_export(self):
        preview = self.preview()
        self.assertTrue(preview["plot"])
        self.assertFalse(self.db.overview(self.p)["results"])
        self.assertEqual(len(preview["params"]["phase_summary"]), 2)
        body = dict(self.body, operation=adapter.OP)
        rec = routes.project_analyze(dict(body, options=preview["params"]))
        inputs = rec["params"]["provenance"]["inputs"]
        self.assertEqual([rec["params"][key + "_sha256"] for key in ("source", "table", "reflections")],
                         [v["sha256"] for v in inputs])
        data = rec["data"]
        from workbench.assistant import method_text
        self.assertIn("2 相刻线", method_text(rec,"xrd"))
        self.assertEqual(data["metrics"]["反射数"], 4)
        self.assertEqual(data["metrics"]["谱内反射数"], 3)
        self.assertEqual([p["相名"] for p in data["rows"]], ["Alpha", "Beta, B"])
        self.assertEqual(data["rows"][1]["谱内反射数"], 1)
        self.assertEqual(data["gsas_reflections"][2]["phase_deg"], 90)
        self.assertEqual(data["gsas_reflections"][2]["phase_id"], 1)
        self.assertEqual(data, routes.project_analyze(dict(body, parent=rec["id"]))["data"])
        with ZipFile(io.BytesIO(publication.build(rec, "test", {}))) as package:
            self.assertIn("gsas-profile.csv", package.namelist())
            text = package.read("gsas-reflections.csv").decode("utf-8-sig")
            rows = list(csv.DictReader(io.StringIO(text)))
            self.assertEqual(len(rows), 4)
            self.assertEqual(rows[1]["h"], "-1")
            self.assertEqual(rows[2]["phase_name"], "Beta, B")
            self.assertEqual(rows[3]["two_theta_deg"], "23.5")
            self.assertIn("相号", package.read("figure.svg").decode())

    def test_wrong_source_or_preview(self):
        options = self.preview()["params"]
        for key in ("source_sha256", "table_sha256", "reflections_sha256"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.db.calculate(self.p, self.a, adapter.OP, {**options, key: "old"})
        other = self.db.create("other")["id"]
        other_id = self.db.import_file(other, "hkl.csv", "table", REFL)["id"]
        with self.assertRaises(LookupError):
            self.db.calculate(self.p, self.a, adapter.OP, dict(options, reflections=other_id))
        for key in (None, "", options["table"]):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.db.calculate(self.p, self.a, adapter.OP, dict(options, reflections=key))
        self.assertFalse(self.db.overview(self.p)["results"])

    def test_q_zero_and_geometry(self):
        old_csv = Path(__file__).with_name("gsas_synthetic.csv").read_bytes()
        for raw in (old_csv, CSV.replace(b"1.45145", b"14.5145"), CSV.replace(b"0.000000", b"0.03")):
            with self.assertRaisesRegex(ValueError, "Q "):
                self.preview(table=self.table(raw))
        # Nonzero zero-point, the same measured x and shifted physical d values.
        shifted = CSV.replace(b"0.000000", b"0.030000")
        values = b"1.41431 1.43183 1.44935 1.46686 1.48436 1.50185 1.51934 1.53682 1.5543 1.57176 1.58922 1.60667"
        for line, value in zip(CSV.splitlines()[-12:], values.split(), strict=True):
            shifted = shifted.replace(line, line.rsplit(b",", 1)[0] + b"," + value)
        corrected = REFL
        for old, new in zip(b"4.41414 4.27731 4.18752 3.78262".split(),
                            b"4.42067 4.28343 4.19339 3.78739".split()):
            corrected = corrected.replace(old, new)
        with self.assertRaisesRegex(ValueError, "零点"):
            self.preview(table=self.table(shifted))
        ok = self.preview(table=self.table(shifted), reflections=self.table(corrected))
        self.assertIn("2 相", ok["summary"])

    def test_malformed_reflections(self):
        powder = self.table(CSV)
        for old, new in [
            (b"synthetic", b"another"), (b"Alpha", b"Beta, B"), (b'B",1', b'B",2'),
            (b"2-theta", b"TOF"), (b'"d-sp"', b'"m","d-sp"'),
            (b"1,0,0,4.", b"0,0,0,4."), (b"4.41414", b"0.44141"),
            (b"20.10000", b"0.35081"), (b"1.0000,0", b"1.0000,1"),
            (b"0.03200", b"nan"), (b"0.07750", b"-0.00100"), (b"0.00400", b"4.00000"),
            (b"23.200", b""), (b"0.00,4,", b"0.00,0,")
        ]:
            self.assertIn(old, REFL)
            with self.subTest(change=new), self.assertRaises(ValueError):
                self.db.calculate(self.p, self.a, adapter.OP,
                                  dict(self.opt, table=powder, reflections=self.table(REFL.replace(old, new, 1))))
        for bad in (REFL + REFL, REFL[:REFL.rfind(b'"h","k"')], CSV):
            with self.assertRaises(ValueError):
                self.preview(reflections=self.table(bad))
        self.assertFalse(self.db.overview(self.p)["results"])

    def test_phase_names_and_empty_blocks(self):
        raw = REFL.replace(b'"Alpha"', b'"=2+2"')
        raw = b"\n".join(line for line in raw.splitlines() if not line.startswith((b"1,0,", b"-1,1,")))
        params = self.preview(reflections=self.table(raw))["params"]
        data = self.db.calculate(self.p, self.a, adapter.OP, params)["data"]
        self.assertEqual(data["rows"][0]["反射数"], 0)
        self.assertIsNone(data["rows"][0]["谱内最小 2θ (°)"])
        self.assertEqual(data["rows"][0]["相名"], "'=2+2")
        self.assertEqual(data["gsas_reflections"][0]["phase_id"], 1)
        with self.assertRaisesRegex(ValueError, "没有落入"):
            self.preview(reflections=self.table(raw.replace(b"4.18752,21.20000", b"3.78262,23.50000")))

    def test_units_or_wrong_column(self):
        missing = self.raw.replace(b",100,", b",,")
        key = self.db.import_file(self.p, "missing.csv", "xrd", missing,
                                  mapping={"missing_policy": "mask"})["id"]
        with self.assertRaisesRegex(ValueError, "删点"):
            adapter.export_xye(self.db.asset(self.p, key), dict(self.opt, weights="counts"))
        for axis in [b"Q", b"d (A)", b"theta", b"2theta (rad)", b"TOF"]:
            key = self.db.import_file(self.p, "bad.csv", "xrd", self.raw.replace(b"2theta", axis))["id"]
            with self.subTest(axis=axis), self.assertRaisesRegex(ValueError, "2θ"):
                adapter.export_xye(self.db.asset(self.p, key), dict(self.opt, weights="counts"))
        with self.assertRaisesRegex(ValueError, "观测强度"):
            adapter.export_xye(self.db.asset(self.p, self.a), dict(self.opt, channel=1, weights="counts"))
        key = self.db.import_file(self.p, "rate.csv", "xrd", self.raw.replace(b"counts", b"cps"))["id"]
        with self.assertRaisesRegex(ValueError, "每秒计数"):
            adapter.export_xye(self.db.asset(self.p, key), dict(self.opt, weights="counts"))
        self.assertEqual(adapter.export_xye(self.db.asset(self.p, key),
                                           dict(self.opt, weights="sigma", sigma_channel=1))[1], 12)
