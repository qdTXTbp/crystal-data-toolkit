"""Archived, full-resolution same-source processing comparisons."""
from io import BytesIO
from pathlib import Path
import csv
import json
import tempfile
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from server import routes_desktop as routes
from workbench import publication
from workbench.store import Projects, pack


class CompareMethods(TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        self.db = Projects(Path(temp.name)/"methods.db")
        self.p = self.db.create("demo")["id"]
        self.raw = ("shift,y,z\n"+"".join(f"{i},{3+i*.2+(90 if i==20 else 0)},{100+i}\n" for i in range(3201))).encode()
        self.a = self.db.import_file(self.p, "spectrum.csv", "raman", self.raw,
                                     conditions={"intensity_unit": "counts"})["id"]
        mock = patch.object(routes, "store", return_value=self.db)
        mock.start()
        self.addCleanup(mock.stop)
        self.first = self.prep(baseline="linear")
        self.second = self.prep(step=2, smooth="mean", window=5)
        self.body = dict(project=self.p, asset=self.a, operation="spectral_stats")

    def prep(self, asset=None, **kw):
        out = self.db.calculate(self.p, asset or self.a, "preprocess", dict(spikes="mark", **kw))
        proof = out["params"]["provenance"]
        return dict(id=out["id"], version=proof["version"], output_sha256=proof["output_sha256"])

    def compare(self, *refs, display="native"):
        opts=dict(mode="methods", channel=0, display=display, versions=list(refs))
        return routes.project_analyze(dict(self.body, options=opts))

    def test_real_grid_hash_replay_and_package(self):
        rec = self.compare(self.first, self.second)
        data = rec["data"]
        info = data["spectral_stats"]
        a, b = info["profiles"]
        self.assertEqual(len(info["raw_x"]), 3201)
        self.assertEqual((len(a["x"]), len(b["x"])), (3201, 1601))
        self.assertAlmostEqual(a["processed"][20], 90)
        self.assertAlmostEqual(a["background"][20], 7)
        self.assertAlmostEqual(a["removed"][20], 7)
        self.assertAlmostEqual(b["grid_raw"][10], 97)
        self.assertAlmostEqual(b["removed"][10], b["grid_raw"][10] - b["corrected"][10])
        self.assertEqual(data["rows"][1]["输出 SHA-256"], self.second["output_sha256"])
        self.assertTrue(any("未跨网格" in s for s in data["warnings"]))
        self.assertEqual(rec["params"]["versions"], rec["params"]["provenance"]["inputs"][0]["prepared_versions"])
        repeated = routes.project_analyze(dict(self.body, parent=rec["id"]))
        self.assertEqual(repeated["data"],data)
        self.assertEqual(self.db.asset(self.p,self.a)["content"], self.raw)
        with ZipFile(BytesIO(publication.build(rec, "test", {"width":85,"reverse":True,"mono":True}))) as z:
            self.assertIn("处理差值",z.read("figure.svg").decode())
            self.assertEqual(len(z.read("spectrum-original.csv").splitlines()),3202)
            self.assertEqual(len(z.read("preprocess-v1.csv").splitlines()),3202)
            self.assertEqual(len(z.read("preprocess-v2.csv").splitlines()),1602)
            method=json.loads(z.read("preprocess-methods.json"))
            self.assertEqual(method["methods"][0]["settings"]["baseline"], "linear")
            self.assertEqual(method["methods"][1]["settings"]["step"],2)
            self.assertEqual(method["methods"][1]["output_sha256"],self.second["output_sha256"])
            self.assertEqual(method["source_sha256"],self.db.asset(self.p,self.a)["sha256"])

    def test_units_and_shape_scaling(self):
        norm = self.prep(normalize="max")
        deriv = self.prep(derivative=1)
        with self.assertRaisesRegex(ValueError,"归一化"):
            self.compare(self.first,norm)
        with self.assertRaisesRegex(ValueError,"导数"):
            self.compare(self.first,deriv,display="shape")
        rec = self.compare(self.first,norm,display="shape")
        a,b = rec["data"]["spectral_stats"]["profiles"]
        self.assertAlmostEqual(a["divisor"], 90)
        self.assertAlmostEqual(b["divisor"], 1)
        self.assertAlmostEqual(a["processed"][20], 90)
        with ZipFile(BytesIO(publication.build(rec,"shape",{}))) as z:
            rows = list(csv.DictReader(z.read("preprocess-v1.csv").decode("utf-8-sig").splitlines()))
            self.assertAlmostEqual(float(rows[20]["processed"]),90)

    def test_conditions_and_integrity(self):
        other = self.db.import_file(self.p, "other.csv", "raman", self.raw.replace(b"y,z",b"y,w"))["id"]
        for ref in [self.first, dict(self.second,version=13), dict(self.second,id="unknown"),
                    dict(self.second,output_sha256="stale"), self.prep(channel=1), self.prep(asset=other)]:
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                self.compare(self.first,ref)
        saved = self.compare(self.first,self.second)
        with self.db.connect() as conn:
            prior = self.db.result(self.p,self.first["id"])
            prior["params"]["step"] = 3
            conn.execute("UPDATE results SET params=? WHERE id=?", (pack(prior["params"]),self.first["id"]))
        with self.assertRaisesRegex(ValueError,"参数"):
            routes.project_analyze(dict(self.body,parent=saved["id"]))
        with self.db.connect() as conn:
            conn.execute("UPDATE results SET data='{}' WHERE id=?", (self.second["id"],))
        with self.assertRaisesRegex(ValueError,"摘要"):
            self.compare(self.first,self.second)
