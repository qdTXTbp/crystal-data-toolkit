"""Synthetic probes only. No instrument data or live project database."""
import hashlib
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import numpy as np
from server import routes_desktop as routes
from workbench import large_spectrum as large, outputs
from workbench.store import Projects

HERE = Path(__file__).parent


class LargeSpectrum(unittest.TestCase):
    def test_closed_ranges(self):
        x = np.array([0., 1., 3., 7., 8., 10.])
        y = np.array([0., 2., 0., 4., -2., 0.])
        cases = json.loads((HERE/"large_spectrum_bounds.json").read_text(encoding="utf8"))
        self.assertEqual(len(cases), 12)
        for case in cases:
            with self.subTest(**case):
                if case["n"]:
                    r = large.window(x, case["lo"], case["hi"])
                    self.assertEqual(len(x[r]), case["n"])
                    self.assertEqual(large.statistics(x[r], y[r])["area"], case["area"])
                else:
                    with self.assertRaises(ValueError):
                        large.window(x, case["lo"], case["hi"])

    def test_origin_effect_is_limited_to_linear_background(self):
        from workbench.fit_diagnostics import _origin_effect
        fit = {"keys":[("bg","c0"), ("bg","c1"), (0,"center")]}
        cov = np.array([[10001.,-100.,0.],[-100.,1.,0.],[0.,0.,1.]])
        corr = cov / np.sqrt(np.outer(cov.diagonal(),cov.diagonal()))
        self.assertTrue(_origin_effect(fit,cov,corr,100.))
        self.assertFalse(_origin_effect(fit,cov,corr,0.))
        corr[2,1] = corr[1,2] = .995
        self.assertFalse(_origin_effect(fit,cov,corr,100.))

    def test_plateau_keeps_measured_apex(self):
        from core.peaks import find_peaks
        xs = list(range(41))
        for shape in ([10], [10, 3, 1], [1, 10, 3], [3, 1, 10], [10,10,10]):
            ys = [0]*19+list(shape)+[0]*(22-len(shape))
            expected = 20 if len(set(shape))==1 and len(shape)>1 else 19+shape.index(10)
            self.assertEqual(find_peaks(xs,ys)[0]["x"], expected)
            self.assertEqual(find_peaks(xs[::-1],ys[::-1])[0]["x"], expected)
        self.assertEqual(find_peaks(xs,[1]*len(xs)), [])

    def test_multilevel(self):
        for n in (63, 64, 65, 1024, 4097, 1000000):
            y = np.zeros(n)
            y[30:32] = [-8, 22]
            y[-2] = -22
            ids, step = large.envelope(y, 64)
            self.assertLessEqual(len(ids), 64)
            self.assertTrue({0, 30, 31, n-2, n-1} <= set(ids))
            self.assertTrue(np.all(np.diff(ids) > 0))
            self.assertEqual(step == 1, n <= 64)

    def test_descending_and_validation(self):
        raw = "B;波数;A\r\n".encode("gb18030")+b"".join(
            f"{i+1};{i};{i-1}\r\n".encode() for i in range(150001, 0, -1))
        mapping = dict(x_column=2, y_columns=[3, 1])
        spectrum = large.read(raw, "ir", mapping)
        self.assertEqual(spectrum.curve.metadata()["direction"], "descending")
        self.assertEqual(large.preview(spectrum, 1, 1, 3)["y"], [2,3,4])
        self.assertEqual(large.preview(spectrum, 0, 1, 3)["y"], [0,1,2])
        self.assertEqual(large.read(raw, "ir", dict(x_column=2, y_columns=[1])).curve.ys, [0])
        with self.assertRaises(ValueError):
            large.read(raw, "xrd", mapping)
        with self.assertRaises(ValueError):
            large.read(raw+b"1;1;3\n", "ir", mapping)
        with self.assertRaises(ValueError):
            large.preview(spectrum, True)
        self.assertIsNone(large.read(raw+b"1;0;NaN\n", "ir", mapping))
        self.assertIsNone(large.read(raw, "ir", dict(mapping, missing_policy="mask")))
        self.assertIsNone(large.read(b"x,y\n1,2\n2,3\n3,4\n", "ir"))

    def test_million_project_and_export(self):
        with tempfile.TemporaryDirectory(dir=HERE) as tmp:
            root = Path(tmp)
            path = root/"模拟.csv"
            with path.open("wb") as f:
                f.write("拉曼位移,A,B\n".encode("utf-8-sig"))
                for base in range(0, 1000000, 10000):
                    f.write("".join(f"{i},{60 if i==333333 else 2},{i%3}\n"
                                    for i in range(base, base+10000)).encode())
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            db = Projects(root/"demo.sqlite3")
            project = db.create("Synthetic")["id"]
            with patch.object(routes, "store", return_value=db), patch.object(routes.settings, "data_root", return_value=root):
                start = time.perf_counter()
                checked = routes.project_check(dict(kind="raman", path=str(path)))
                self.assertTrue(checked["large"])
                self.assertEqual(checked["quality"]["points"], 1000000)
                added = routes.project_add(dict(project=project, kind="raman", paths=[str(path)],
                    conditions=dict(laser_nm=532), checked_path=str(path), sha256=checked["sha256"], mapping=checked["mapping"]))
                self.assertEqual(added["errors"], [])
                body = dict(project=project, asset=added["added"][0]["id"], action="preview", channel=0)
                whole = routes.spectrum_window(dict(body,budget=256))
                print(f"million synthetic check + import + first backend view: {time.perf_counter()-start:.3f}s")
                self.assertLessEqual(len(whole["x"]), 256)
                self.assertIn(333333, whole["x"])
                self.assertEqual(whole["stats"]["area"], 2*999999+58)
                self.assertEqual(whole["stats"]["peak_x"], 333333)
                linked = routes.spectrum_window(dict(body,budget=256,compare=[1]))
                self.assertEqual(linked["stats"],whole["stats"])
                self.assertLessEqual(len(linked["comparisons"][0]["x"]),256)
                self.assertEqual(linked["comparisons"][0]["stats"]["area"],999999)
                locked = routes.spectrum_window(dict(body,action="probe",compare=[1],sha256=digest,
                                                    lo=0,hi=999999,target=333333.25))
                self.assertEqual([v["y"] for v in locked["values"]],[60,0])
                self.assertEqual(locked["sample"],333334)
                detail = routes.spectrum_window(dict(body, lo=333331.8, hi=333334))
                self.assertEqual(detail["y"], [2,60,2])
                self.assertEqual(detail["step"], 1)
                self.assertEqual(detail["stats"]["area"], 62)
                self.assertEqual(routes.spectrum_window(dict(body,budget=4096))["stats"],whole["stats"])
                export = dict(body,action="export",lo=0,hi=999999,sha256=digest)
                with self.assertRaises(ValueError):
                    routes.spectrum_window(dict(export, sha256="a"*64))
                self.assertEqual(db.overview(project)["results"], [])
                with self.assertRaises(ValueError):
                    routes.spectrum_window(dict(export,action="derive"))
                self.assertEqual(db.overview(project)["results"], [])
                derived = routes.spectrum_window(dict(export, action="derive", lo=330000, hi=340000))
                segment = db.asset(project, derived["asset"])
                meta = json.loads(segment["metadata"])
                self.assertEqual(meta["points"],10001)
                self.assertEqual(meta["conditions"]["laser_nm"],532)
                self.assertEqual(meta["derivation"]["source_sha256"],digest)
                self.assertEqual(meta["derivation"]["result"],derived["record"]["id"])
                query = dict(project=project,asset=derived["asset"])
                self.assertIn("原谱派生区间",routes.project_source(query)["note"])
                peaks = routes.project_analyze(dict(query,operation="peaks"))
                self.assertEqual(peaks["data"]["rows"][0]["x"],333333)
                self.assertEqual(peaks["data"]["rows"][0]["raw_y"],60)
                self.assertIn("单点",peaks["data"]["warnings"][0])
                self.assertEqual(peaks["params"]["provenance"]["inputs"][0]["derivation"]["source"],body["asset"])
                saved = routes.spectrum_window(export)
                with Path(saved["path"]).open(encoding="utf-8-sig") as f:
                    self.assertIn("Intensity",next(f))
                    for n, line in enumerate(f):
                        if n == 333333:
                            self.assertEqual(line.strip(),"333333.0,60.0")
                    self.assertEqual(n,999999)
                self.assertEqual(outputs.inspect(db,project,saved["output"],root/"分析结果",
                                 saved["record"]["id"])["status"],"verified")
                repeat = routes.project_analyze(dict(body, operation="spectrum_window", parent=saved["record"]["id"]))
                self.assertEqual(repeat["data"],saved["record"]["data"])
                self.assertEqual(saved["record"]["params"]["provenance"]["inputs"][0]["sha256"],digest)
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
                with self.assertRaises(ValueError):
                    large.read(path.read_bytes()+b"1000000,2,1\n", "raman")
